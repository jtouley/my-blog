#!/usr/bin/env python3
"""Turn Jekyll posts into unpublished Substack drafts.

Run by hand through .github/workflows/substack-sync.yml. For each post it is given, it
strips the front matter, makes every link and image absolute against the live
site, adds a line naming the canonical blog URL, and then creates a Substack
draft, or updates the draft it made before (``_data/substack_drafts.yml``
holds the mapping).

It never publishes, schedules or sends anything: those calls are disabled on
the client below, so a bug here can't reach a subscriber's inbox.

    python scripts/substack_sync.py --post _posts/2026-12-19-....md --dry-run
    python scripts/substack_sync.py --changed-since <sha>      # no workflow uses this now

Auth comes from the environment, never the command line:
    SUBSTACK_COOKIES          cookie header string, or just the substack.sid value
    SUBSTACK_PUBLICATION_URL  e.g. https://jtouley.substack.com
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urljoin

import yaml

ROOT = Path(__file__).resolve().parent.parent
STATE_PATH = ROOT / "_data" / "substack_drafts.yml"
POSTS_DIR = "_posts"
FRONT_MATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.S)
POST_NAME = re.compile(r"^(\d{4})-(\d{2})-(\d{2})-(.+)\.(md|markdown)$")
SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:|^//|^#")


# --------------------------------------------------------------------------
# GitHub Actions logging helpers. Messages never include secrets.


def notice(msg: str) -> None:
    print(f"::notice::{msg}" if os.getenv("GITHUB_ACTIONS") else f"notice: {msg}")


def warning(msg: str) -> None:
    print(f"::warning::{msg}" if os.getenv("GITHUB_ACTIONS") else f"warning: {msg}")


def error(msg: str) -> None:
    print(f"::error::{msg}" if os.getenv("GITHUB_ACTIONS") else f"error: {msg}")


def summary(line: str) -> None:
    path = os.getenv("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")


# --------------------------------------------------------------------------
# Site and post parsing


def load_config() -> dict:
    with open(ROOT / "_config.yml", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def site_root(config: dict) -> str:
    return (config.get("url") or "").rstrip("/") + (config.get("baseurl") or "").rstrip("/")


def split_front_matter(text: str) -> tuple[dict, str]:
    match = FRONT_MATTER.match(text)
    if not match:
        return {}, text
    return yaml.safe_load(match.group(1)) or {}, text[match.end():]


def categories_of(fm: dict) -> list[str]:
    raw = fm.get("categories", fm.get("category"))
    if raw is None:
        return []
    items = raw.split() if isinstance(raw, str) else [str(c) for c in raw]
    out: list[str] = []
    for item in items:
        item = item.lower()
        if item not in out:
            out.append(item)
    return out


def canonical_url(rel_path: str, fm: dict, config: dict) -> str:
    """The post's URL on the live site, built the way Jekyll builds it."""
    name = Path(rel_path).name
    match = POST_NAME.match(name)
    if not match:
        raise ValueError(f"{rel_path} is not named YYYY-MM-DD-title.md")
    year, month, day, slug, _ = match.groups()
    permalink = fm.get("permalink") or config.get("permalink") or "/:categories/:year/:month/:day/:title.html"
    if permalink in ("date", "pretty", "ordinal", "none"):
        raise ValueError(f"permalink style '{permalink}' isn't handled; set an explicit pattern")
    path = (
        permalink.replace(":categories", "/".join(categories_of(fm)))
        .replace(":year", year)
        .replace(":month", month)
        .replace(":day", day)
        .replace(":title", fm.get("slug") or slug)
    )
    path = "/" + re.sub(r"/+", "/", path).lstrip("/")
    return site_root(config) + path


# --------------------------------------------------------------------------
# Link rewriting


def absolute(target: str, config: dict) -> str:
    """Make one link or image target absolute against the live site."""
    target = target.strip()
    if not target or SCHEME.match(target):
        return target
    base = (config.get("baseurl") or "").rstrip("/")
    url = (config.get("url") or "").rstrip("/")
    if base and (target == base or target.startswith(base + "/")):
        return url + target
    if target.startswith("/"):
        return site_root(config) + target
    # A bare relative path ("assets/images/x.png", "./x", "../x") is read as
    # relative to the site root: that's what every post here means by it.
    return urljoin(site_root(config) + "/", re.sub(r"^(\./|\.\./)+", "", target))


def find_post(name: str) -> Path | None:
    """Resolve a {% post_url %} name, or a --post argument, to a file."""
    candidate = Path(name)
    for path in (ROOT / candidate, ROOT / POSTS_DIR / candidate):
        if path.is_file():
            return path
    matches = sorted((ROOT / POSTS_DIR).glob(f"{candidate.name}*"))
    matches = [m for m in matches if POST_NAME.match(m.name)]
    return matches[0] if len(matches) == 1 else None


def render_liquid(text: str, config: dict) -> str:
    """Resolve the Liquid tags a post body can use for URLs."""

    def url_filter(match: re.Match) -> str:
        value = match.group(2)
        if not value.startswith(("http://", "https://")) and not value.startswith("/"):
            value = "/" + value
        return absolute(value, config)

    # {{ "/path" | relative_url }} and {{ '/path' | absolute_url }}
    text = re.sub(r"\{\{\s*(['\"])(.*?)\1\s*\|\s*(?:relative_url|absolute_url)\s*\}\}",
                  lambda m: url_filter(m), text)

    def post_url(match: re.Match) -> str:
        path = find_post(match.group(1).strip())
        if path is None:
            raise ValueError(f"{{% post_url {match.group(1).strip()} %}} matches no post")
        fm, _ = split_front_matter(path.read_text(encoding="utf-8"))
        return canonical_url(str(path.relative_to(ROOT)), fm, config)

    # Posts write {{ site.baseurl }}{% post_url name %}: on Pages the tag alone leaves out the base path.
    # Resolve the two together, before the site.baseurl rule below, or the site's address goes in twice.
    prefix = r"(?:\{\{\s*site\.url\s*\}\}\s*)?(?:\{\{\s*site\.baseurl\s*\}\})?"
    text = re.sub(prefix + r"\{%\s*post_url\s+(\S+)\s*%\}", post_url, text)

    # {{ site.baseurl }}/path and {{ site.url }}{{ site.baseurl }}/path
    text = re.sub(r"\{\{\s*site\.url\s*\}\}\s*\{\{\s*site\.baseurl\s*\}\}", site_root(config), text)
    text = re.sub(r"\{\{\s*site\.baseurl\s*\}\}", site_root(config), text)
    text = re.sub(r"\{\{\s*site\.url\s*\}\}", (config.get("url") or "").rstrip("/"), text)

    def link_tag(match: re.Match) -> str:
        target = match.group(1).strip()
        if target.startswith(POSTS_DIR + "/"):
            path = ROOT / target
            fm, _ = split_front_matter(path.read_text(encoding="utf-8"))
            return canonical_url(target, fm, config)
        return absolute("/" + re.sub(r"\.(md|markdown)$", ".html", target), config)

    text = re.sub(r"\{%\s*link\s+(\S+)\s*%\}", link_tag, text)
    return text


MD_LINK = re.compile(r"(!?\[(?:[^\[\]]|\[[^\]]*\])*\]\()(\s*<?)([^)\s>]+)(>?(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\))")
REF_DEF = re.compile(r"^( {0,3}\[[^\]]+\]:\s*<?)(\S+?)(>?(\s+.*)?)$", re.M)
HTML_ATTR = re.compile(r"(\b(?:src|href)\s*=\s*)([\"'])(.*?)\2", re.I)
INLINE_CODE = re.compile(r"(`+)(?:.+?)\1", re.S)
IAL_LINE = re.compile(r"^\s*\{:[^}\n]*\}\s*$\n?", re.M)
IAL_INLINE = re.compile(r"\{:\s*[.#][^}\n]*\}")


def rewrite_prose(text: str, config: dict) -> str:
    """Rewrite links in a run of prose, leaving inline code alone."""
    pieces = []
    last = 0
    for code in INLINE_CODE.finditer(text):
        pieces.append(("prose", text[last:code.start()]))
        pieces.append(("code", code.group(0)))
        last = code.end()
    pieces.append(("prose", text[last:]))

    out = []
    for kind, chunk in pieces:
        if kind == "prose":
            chunk = render_liquid(chunk, config)
            chunk = MD_LINK.sub(lambda m: m.group(1) + m.group(2) + absolute(m.group(3), config) + m.group(4), chunk)
            chunk = REF_DEF.sub(lambda m: m.group(1) + absolute(m.group(2), config) + m.group(3), chunk)
            chunk = HTML_ATTR.sub(lambda m: m.group(1) + m.group(2) + absolute(m.group(3), config) + m.group(2), chunk)
            chunk = IAL_LINE.sub("", chunk)
            chunk = IAL_INLINE.sub("", chunk)
        out.append(chunk)
    return "".join(out)


def rewrite_links(body: str, config: dict) -> str:
    """Rewrite every link outside fenced code blocks."""
    out, prose, fence = [], [], None
    for line in body.splitlines(keepends=True):
        stripped = line.lstrip()
        if fence is None and (stripped.startswith("```") or stripped.startswith("~~~")):
            out.append(rewrite_prose("".join(prose), config))
            prose = []
            fence = stripped[:3]
            out.append(line)
        elif fence is not None:
            out.append(line)
            if stripped.startswith(fence):
                fence = None
        else:
            prose.append(line)
    out.append(rewrite_prose("".join(prose), config))
    return "".join(out)


# --------------------------------------------------------------------------
# Building the draft


def build(rel_path: str, config: dict) -> dict:
    text = (ROOT / rel_path).read_text(encoding="utf-8")
    fm, body = split_front_matter(text)
    title = str(fm.get("title") or "").strip()
    if not title:
        raise ValueError(f"{rel_path} has no title in its front matter")
    subtitle = str(fm.get("description") or "").strip()
    url = canonical_url(rel_path, fm, config)
    markdown = rewrite_links(body, config).strip()
    leftover = re.findall(r"\{\{.*?\}\}|\{%.*?%\}", markdown)
    if leftover:
        warning(f"{rel_path}: Liquid left in the Substack copy: {leftover[:3]}")
    markdown += f"\n\n---\n\n*Originally published at [{url}]({url}).*\n"
    digest = hashlib.sha256(json.dumps([title, subtitle, markdown]).encode("utf-8")).hexdigest()
    return {
        "path": rel_path,
        "title": title,
        "subtitle": subtitle,
        "canonical_url": url,
        "markdown": markdown,
        "source_sha256": digest,
        "published": fm.get("published", True) is not False,
    }


def doc_urls(node, out: dict) -> dict:
    """Collect every link and image URL in a rendered ProseMirror document."""
    if isinstance(node, dict):
        attrs = node.get("attrs") or {}
        if node.get("type") in ("image2", "image", "captionedImage") and attrs.get("src"):
            out["images"].append(attrs["src"])
        if node.get("type") == "link" and attrs.get("href"):
            out["links"].append(attrs["href"])
        if attrs.get("href") and node.get("type") in ("image2", "image"):
            out["links"].append(attrs["href"])
        for value in node.values():
            doc_urls(value, out)
    elif isinstance(node, list):
        for item in node:
            doc_urls(item, out)
    return out


def render_body(post: dict) -> dict:
    """Render the Markdown with python-substack, offline (no api: no uploads)."""
    from substack.post import Post

    draft = Post(title=post["title"], subtitle=post["subtitle"], user_id=0)
    draft.from_markdown(post["markdown"], api=None)
    return draft.draft_body


# --------------------------------------------------------------------------
# State


def load_state() -> dict:
    if STATE_PATH.exists():
        data = yaml.safe_load(STATE_PATH.read_text(encoding="utf-8")) or {}
    else:
        data = {}
    data.setdefault("last_synced_commit", None)
    data["posts"] = data.get("posts") or {}
    return data


def save_state(state: dict) -> None:
    header = (
        "# Written by .github/workflows/substack-sync.yml. Maps each post to its\n"
        "# unpublished Substack draft so reruns update that draft instead of making\n"
        "# another. Don't edit by hand unless you deleted a draft in Substack: then\n"
        "# remove its entry and the next sync creates a fresh one.\n"
    )
    body = yaml.safe_dump(state, sort_keys=True, allow_unicode=True, width=1000)
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(header + body, encoding="utf-8")


# --------------------------------------------------------------------------
# Substack


class Refused(RuntimeError):
    pass


def connect():
    """Log in with the cookie secret. Returns None if the secrets are missing."""
    cookies = (os.getenv("SUBSTACK_COOKIES") or "").strip()
    publication = (os.getenv("SUBSTACK_PUBLICATION_URL") or "").strip()
    if not cookies or not publication:
        return None
    if "=" not in cookies:  # just the substack.sid value
        cookies = f"substack.sid={cookies}"
    from substack import Api

    api = Api(cookies_string=cookies, publication_url=publication, timeout=60)

    # This job only ever writes drafts. Disable everything that could make a
    # post visible or send it, so no code path here can.
    def refuse(name):
        def _refused(*_args, **_kwargs):
            raise Refused(f"substack-sync never calls {name}")
        return _refused

    for name in ("publish_draft", "prepublish_draft", "schedule_draft",
                 "unschedule_draft", "delete_draft", "delete_all_drafts"):
        setattr(api, name, refuse(name))
    return api


def revision_of(api, draft_id) -> dict:
    from substack.revision import compute_draft_revision

    return compute_draft_revision(api.get_draft(draft_id))


def sync_one(api, post: dict, state: dict) -> str:
    """Create or update one draft. Returns what happened, in a few words."""
    from substack.exceptions import DraftConflictError

    entry = state["posts"].get(post["path"])
    if entry and entry.get("source_sha256") == post["source_sha256"]:
        return f"unchanged, draft {entry['draft_id']}"

    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    if not entry:
        result = api.create_draft_from_markdown(
            title=post["title"],
            subtitle=post["subtitle"],
            markdown=post["markdown"],
            publish=False,
            prepublish=False,
        )
        draft_id = result["draft"]["id"]
        state["posts"][post["path"]] = {
            "draft_id": draft_id,
            "title": post["title"],
            "canonical_url": post["canonical_url"],
            "source_sha256": post["source_sha256"],
            "revision": revision_of(api, draft_id)["revision"],
            "synced_at": now,
        }
        return f"created draft {draft_id}"

    draft_id = entry["draft_id"]
    remote = api.get_draft(draft_id)
    if remote.get("is_published"):
        warning(f"{post['path']}: Substack post {draft_id} is already published; "
                "not touching it. Update it in Substack by hand.")
        return f"skipped, {draft_id} is published"

    from substack.revision import compute_draft_revision

    current = compute_draft_revision(remote)
    if entry.get("revision") and current["revision"] != entry["revision"]:
        warning(f"{post['path']}: draft {draft_id} was edited in Substack since the last sync; "
                "not overwriting your edits. Update it by hand, or delete its entry in "
                "_data/substack_drafts.yml to get a fresh draft.")
        return f"skipped, {draft_id} edited in Substack"

    try:
        api.update_draft_from_markdown(
            draft_id,
            post["markdown"],
            subtitle=post["subtitle"],
            expected_revision=current,
            allow_image_replacement=True,
        )
    except DraftConflictError as exc:
        warning(f"{post['path']}: Substack refused the update of draft {draft_id} ({exc}); "
                "update it by hand.")
        return f"skipped, conflict on {draft_id}"

    if post["title"] != entry.get("title"):
        warning(f"{post['path']}: the title changed. python-substack's update keeps the "
                f"draft's title, so change it in Substack by hand to: {post['title']}")
    entry.update({
        "canonical_url": post["canonical_url"],
        "source_sha256": post["source_sha256"],
        "revision": revision_of(api, draft_id)["revision"],
        "synced_at": now,
    })
    return f"updated draft {draft_id}"


# --------------------------------------------------------------------------
# Choosing posts


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def changed_posts(base: str | None, head: str) -> list[str]:
    ok_base = False
    if base:
        try:
            git("merge-base", "--is-ancestor", base, head)
            ok_base = True
        except subprocess.CalledProcessError:
            warning(f"last synced commit {base[:12]} isn't in main's history; looking at {head[:12]} alone")
    if ok_base:
        out = git("diff", "--name-only", "--diff-filter=AMR", base, head, "--", POSTS_DIR)
    else:
        out = git("diff-tree", "--no-commit-id", "--name-only", "-r", "--diff-filter=AMR",
                  "--root", "-m", "--first-parent", head, "--", POSTS_DIR)
    return sorted({p for p in out.splitlines() if POST_NAME.match(Path(p).name)})


# --------------------------------------------------------------------------


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    pick = parser.add_mutually_exclusive_group(required=True)
    pick.add_argument("--post", help="one post: a path, a file name, or its date-title prefix")
    pick.add_argument("--changed-since", metavar="SHA",
                      help="posts changed between SHA and --head; 'state' reads it from the mapping file")
    parser.add_argument("--head", default="HEAD", help="commit to compare against (default HEAD)")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the payload for each post; never call Substack")
    args = parser.parse_args(argv)

    config = load_config()
    state = load_state()

    if args.post:
        path = find_post(args.post)
        if path is None:
            error(f"no single post matches '{args.post}'")
            return 1
        paths = [str(path.relative_to(ROOT))]
        head = None
    else:
        head = git("rev-parse", args.head)
        base = state["last_synced_commit"] if args.changed_since == "state" else args.changed_since
        paths = changed_posts(base, head)

    if not paths:
        notice("no new or changed posts")
    posts = []
    for path in paths:
        try:
            post = build(path, config)
        except (ValueError, OSError) as exc:
            error(f"{path}: {exc}")
            return 1
        if not post["published"]:
            notice(f"{path}: published: false in front matter, skipping")
            continue
        posts.append(post)

    if args.dry_run:
        bad = 0
        for post in posts:
            body = render_body(post)
            urls = doc_urls(body, {"links": [], "images": []})
            relative = [u for u in urls["links"] + urls["images"] if not re.match(r"^(https?:|mailto:|#)", u)]
            entry = state["posts"].get(post["path"])
            action = ("create" if not entry else
                      "unchanged" if entry.get("source_sha256") == post["source_sha256"] else "update")
            print(json.dumps({
                "path": post["path"],
                "action": action,
                "title": post["title"],
                "subtitle": post["subtitle"],
                "canonical_url": post["canonical_url"],
                "images": urls["images"],
                "links": urls["links"],
                "relative_urls": relative,
                "markdown": post["markdown"],
                "draft_body": body,
            }, indent=2, ensure_ascii=False))
            if relative:
                error(f"{post['path']}: relative URLs left: {relative}")
                bad += 1
        return 1 if bad else 0

    api = connect()
    if api is None:
        notice("SUBSTACK_COOKIES or SUBSTACK_PUBLICATION_URL isn't set; skipping the Substack sync. "
               "See docs/substack-sync.md.")
        return 0

    failures = 0
    for post in posts:
        try:
            outcome = sync_one(api, post, state)
            print(f"{post['path']}: {outcome}")
            summary(f"- `{post['path']}`: {outcome}")
        except Refused:
            raise
        except Exception as exc:  # one bad post shouldn't block the rest
            failures += 1
            error(f"{post['path']}: {type(exc).__name__}: {str(exc)[:300]}")
            summary(f"- `{post['path']}`: failed ({type(exc).__name__})")
    if head and not failures:
        state["last_synced_commit"] = head
    save_state(state)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
