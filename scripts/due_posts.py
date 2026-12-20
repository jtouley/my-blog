#!/usr/bin/env python3
"""List scheduled posts whose date has come but that aren't on the live site yet.

Jekyll leaves a post dated in the future out of the build, and GitHub Pages only
builds on a push. .github/workflows/scheduled-rebuild.yml runs this each morning
and asks Pages for a build only when it prints something, so a quiet day builds
nothing. Already-live posts are never touched: a rebuild doesn't change their
URLs or dates, and the Substack sync only looks at posts changed since its last
synced commit, which a rebuild doesn't move.

Usage: due_posts.py [--days N] [--today YYYY-MM-DD]
Prints one "path url" line per due post; writes due=true|false to $GITHUB_OUTPUT.
"""
import argparse
import datetime as dt
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from substack_sync import POST_NAME, ROOT, canonical_url, load_config, split_front_matter  # noqa: E402


def post_date(path: Path, fm: dict) -> dt.date:
    value = fm.get("date")
    if isinstance(value, dt.datetime):
        return value.astimezone(dt.timezone.utc).date() if value.tzinfo else value.date()
    if isinstance(value, dt.date):
        return value
    y, m, d, *_ = POST_NAME.match(path.name).groups()
    return dt.date(int(y), int(m), int(d))


def is_live(url: str) -> bool:
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "my-blog-scheduled-rebuild"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status < 400
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return False
        raise


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=int, default=14, help="look back this many days (default 14)")
    parser.add_argument("--today", type=dt.date.fromisoformat, default=dt.datetime.now(dt.timezone.utc).date())
    args = parser.parse_args(argv)
    config = load_config()
    due = []
    for path in sorted((ROOT / "_posts").iterdir()):
        if not POST_NAME.match(path.name):
            continue
        fm, _ = split_front_matter(path.read_text(encoding="utf-8"))
        if fm.get("published") is False:
            continue
        when = post_date(path, fm)
        if not (args.today - dt.timedelta(days=args.days) <= when <= args.today):
            continue
        url = canonical_url(f"_posts/{path.name}", fm, config)
        if not is_live(url):
            due.append((path.name, url))
    for name, url in due:
        print(f"{name} {url}")
    if not due:
        print("no scheduled post is due")
    out = os.getenv("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(f"due={'true' if due else 'false'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
