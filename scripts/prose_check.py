"""Prose checks for posts, the same rules content-engine runs on every draft (engine/domain/deslop.py and the
punchline finding in engine/domain/checks.py; keep the two in step).

Errors (fail the build):
    author_note      a note to the author left in the post: an HTML comment, "[?]", "[NEED: ...]", TODO, FIXME, TK
                     or XXX (content-engine's buffer.check pattern, from scripts/rules.json)
    image            an image the post references that isn't in the repository, an image with empty alt text, or a
                     500px card (assets/images/<prefix>-*, with assets/images/src/<prefix>/) whose prefix is missing
                     from the 500px selector list in assets/main.scss
    aphorism_closer  a tidy wrap-up line opening "Turns out", "The takeaway", "Sometimes the best X is" or
                     "At the end of the day"
    hashtag          any #Tag in the text
    bare_symbol      a standalone "-", "*", "_", "~" or "|" in prose, or a bare 0 read as a symbol ("a 0")
    narrator         the author citing his own artifacts in the third person: "the docs say", "the (admin) README
                     states", "the design doc describes", "its docstring says", "is described as"
Warnings (shown on the pull request for a line edit):
    punchline        a "Not X. Y." punchline: a denial turned by a short line, a staged "that's the difference
                     between" setup, or two clipped parallel sentences closing a paragraph
    owner_pronoun    "the owner" or "the owner's" in a post that also says "I" or "my" (a warning, since the owner
                     can be someone else's: "the owner of a roastery")
    antithesis       a sentence of 16 words or fewer ending ", not Y." or "rather than Y." (often fine: keep a real
                     contrast)
    stock_move       copula_dodge ("serves as", "stands as"), trailing_clause (", highlighting ..."), staged_candor
                     ("let's be honest"), hedge ("it's worth noting"), vague_authority ("studies show"), and in a
                     first-person post agentless_passive for the author's own action ("was asked", "was run")
    long_passage     a prose paragraph over 130 words (split it by topic, never into one-liners) or a sentence over
                     45 words (a comma chain)
    uniform_paragraphs  3 or more paragraphs in a row with the same sentence count (advice)
    text_wall        more than 450 words of prose (headings included) with no image, video, code block or table
    front_matter     a title over 60 characters, or no description
    closing_shape    the post and the post before or after it by date both end on a caveat H2 ("What it doesn't
                     do", "Where it falls short")
    repo_drift       a code name the post uses (a backticked span, a snake_case name, a decision-record number) that
                     no public jtouley repository the post links holds at HEAD now, as text or as a file or folder;
                     commit ids pass. content-engine's repos.drift.
                     It clones each linked repository (shallow, public only) and runs only when the post links one;
                     PROSE_CHECK_REPOS=0 skips it
Never fails:
    numbers          the volatile-number audit: every hardcoded count or threshold in the post's prose, inline code
                     included (`TYPE_OVER = 50`), dates, years, times and versions skipped, printed as a checklist to
                     confirm against the repository's HEAD, and appended to $GITHUB_STEP_SUMMARY when it is set

The narrator, owner_pronoun and numbers rules are the repo-backed post checks (Jason's addition, 2026-12-20, from an
outside review of the control-plane post). The antithesis, stock_move, long_passage and uniform_paragraphs warnings
mirror content-engine's line-edit flags (2026-12-22). Their patterns and thresholds, and those of author_note,
text_wall, front_matter and closing_shape, are read from scripts/rules.json, which content-engine's `engine
blog-guides` generates: change them there, not here.

Usage: python scripts/prose_check.py FILE.md [...]   Prints GitHub annotations; exits 1 on any error.
"""

import json
import os
import re
import subprocess
import sys
import tempfile

APHORISM = re.compile(r"^[*_>\s]*(turns out\b|the takeaway\b|sometimes the best \w+(?: \w+)? is\b|"
                      r"at the end of the day\b)", re.I)
HASHTAG = re.compile(r"(?<![\w&/#{])#[A-Za-z][\w]*")
BARE = re.compile(r"(?<=\S) ([-*_~|]) (?=\S)")
BARE_ZERO = re.compile(r"\b(?:a|the|into a|to a|as a) 0\b(?!\.\d|,\d)", re.I)
NEGATION = re.compile(r"\b(\w+n['\u2019]t|cannot|not|never|no longer|nothing|nobody|none)\b", re.I)
TURN = re.compile(r"^[>*_ ]*(it|it['\u2019]?s|that|that['\u2019]?s|this|this is|they|they['\u2019]?re|instead|rather|"
                  r"only)\b", re.I)
SETUP = re.compile(r"\b(is|was|that['\u2019]?s|this is) (really |exactly )?the (whole |real )?(difference|reason|point|"
                   r"secret|trick)\b", re.I)
NARRATOR = re.compile(r"\b(?:the (?:[\w-]+ )?(?:docs|readme|design doc)|its docstring) (?:says?|states?|describes?)\b|"
                      r"\bis described as\b", re.I)
OWNER = re.compile(r"\bthe owner(?:'s|\u2019s)?(?![\w'\u2019])", re.I)
FIRST_PERSON = re.compile(r"\bI\b|\b[Mm]y\b")
NUMBER = re.compile(r"(?<![\w.])(?<![A-Za-z]-)\d[\d,]*(?:\.\d+)?(?![\w]|\.\d)")
NOT_A_COUNT = re.compile(
    r"\b\d{4}-\d{2}-\d{2}(?:[T ][\d:.]+Z?)?\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b|\bv?\d+\.\d+\.\d+[\w.-]*|"
    r"\bv\d+(?:\.\d+)*\b|\b\d{1,2}:\d{2}\b|"
    r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.? \d{1,2}(?:st|nd|rd|th)?\b", re.I)
YEAR = re.compile(r"(?:19|20)\d\d")
CLAUSE = re.compile(r"(?:[^.!?]|[.!?](?![\s\"')\]\u201d]|$))+(?:[.!?]+[\"')\]\u201d]*|$)")   # "v1.2" doesn't end one
SENTENCE = re.compile(r"[^.!?]+(?:[.!?]+[\"')\]\u201d]*|$)")
BLANK = [re.compile(p, re.S) for p in (r"`[^`\n]*`", r"\{%.*?%\}", r"\{\{.*?\}\}", r"https?://[^\s)>\]]+",
                                       r"\]\([^)]*\)", r"<[^>]+>")]
PUNCH_WORDS, CLIPPED_WORDS, DENIAL_WORDS = 14, 8, 8
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _rules():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules.json"), encoding="utf-8") as handle:
        return json.load(handle)


def _compiled(entry):
    flags = 0
    for name in entry["flags"]:
        flags |= getattr(re, name)
    return re.compile(entry["pattern"], flags)


RULES = _rules()     # generated by content-engine (engine blog-guides); edit there
LIMITS = RULES["thresholds"]
PARAGRAPH_WORDS, SENTENCE_WORDS = LIMITS["paragraph_words"], LIMITS["sentence_words"]
ANTITHESIS_WORDS, UNIFORM_RUN = LIMITS["antithesis_words"], LIMITS["uniform_run"]
STOCK_MOVES = {rule: (_compiled(entry), entry["fix"]) for rule, entry in RULES["stock_moves"].items()}
ANTITHESIS, AGENTLESS = _compiled(RULES["antithesis"]), _compiled(RULES["agentless_passive"])
AUTHOR_NOTE = _compiled(RULES["author_note"])
CAVEAT = re.compile(RULES["caveat_heading"])
DRIFT = RULES["repo_drift"]
TICKED, SNAKE = _compiled(DRIFT["ticked"]), _compiled(DRIFT["snake"])
ADR, DRIFT_LINK, COMMIT = _compiled(DRIFT["adr"]), _compiled(DRIFT["link"]), _compiled(DRIFT["commit"])
GITHUB_REPO = re.compile(r"https://github\.com/jtouley/([A-Za-z0-9_.-]+?)(?:\.git)?(?=[/)#?\s\"'>\]]|$)")
IMAGE_MD = re.compile(r"!\[([^\]]*)\]\(\s*<?([^)\s>]+)")
IMAGE_TAG = re.compile(r"<(img|video|source)\b([^>]*)>", re.I)
ATTR = re.compile(r"""\b(src|alt|poster)\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.I)


def paragraphs(text):
    """[(line number, prose)] for each prose paragraph, front matter, code, headings and tables left out."""
    lines = text.split("\n")
    start = 0
    if lines and lines[0].strip() == "---":
        start = next((i + 1 for i, line in enumerate(lines[1:], 1) if line.strip() == "---"), 0)
    out, block, first, fenced = [], [], None, False
    for number, line in enumerate(lines[start:], start + 1):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            line = ""
        if fenced or line.lstrip().startswith(("#", "|")) or re.match(r"\s*([-*+]|\d+\.)\s", line):
            if re.match(r"\s*([-*+]|\d+\.)\s", line) and not fenced:   # a list item is its own paragraph
                if block:
                    out.append((first, " ".join(block)))
                out.append((number, re.sub(r"^\s*([-*+]|\d+\.)\s+", "", line)))
                block, first = [], None
                continue
            line = ""
        if not line.strip():
            if block:
                out.append((first, " ".join(block)))
            block, first = [], None
            continue
        first = first or number
        block.append(line.strip().lstrip(">").strip())
    if block:
        out.append((first, " ".join(block)))
    return out


def plain(text, keep_code=False):
    for pattern in BLANK[1:] if keep_code else BLANK:
        text = pattern.sub(" ", text)
    return text


def numbers(text):
    """[(line number, number, sentence)] for each hardcoded count or threshold in the prose, inline code included."""
    out, seen = [], set()
    for number, para in paragraphs(text):
        prose = plain(para, keep_code=True)
        masked = NOT_A_COUNT.sub(lambda m: " " * len(m.group(0)), prose)
        for sentence in CLAUSE.finditer(prose):
            said = " ".join(sentence.group(0).split())
            for m in NUMBER.finditer(masked, sentence.start(), sentence.end()):
                value = m.group(0).rstrip(",")
                if not YEAR.fullmatch(value) and (value, said) not in seen:
                    seen.add((value, said))
                    out.append((number, value, said))
    return out


def check(text):
    errors, warnings = [], []
    paras = paragraphs(text)
    first_person = any(FIRST_PERSON.search(plain(para)) for _, para in paras)
    for number, para in paras:
        prose = plain(para)
        figure = para.lstrip().startswith("![")   # an image's alt text: the line-edit warnings skip it
        said = [s.strip() for s in SENTENCE.findall(prose) if s.strip()]
        for s in said:
            if NARRATOR.search(s):
                errors.append((number, "narrator", s, "Write as the author, not a repo archaeologist: state the design "
                               "choice or constraint directly instead of citing your own docs in the third person."))
            if first_person and OWNER.search(s):
                warnings.append((number, "owner_pronoun", s, 'Lock the pronoun: the post says "I" or "my", so "the '
                                 'owner" reads as a second person. Use "I" / "my" for yourself (if it means someone '
                                 "else, say whose)."))
            if APHORISM.match(s):
                errors.append((number, "aphorism_closer", s, "Cut the wrap-up line; end on a concrete fact, an open "
                               "tradeoff, or the link."))
            if SETUP.search(s) and ":" not in s:
                warnings.append((number, "punchline", s, "A staged setup: say the point directly."))
            if not figure:
                warnings.extend((number, rule, s, fix) for rule, fix in line_edits(s, first_person))
        size = len(prose.split())
        if not figure and not is_item(number, text) and size > PARAGRAPH_WORDS:
            warnings.append((number, "long_passage", prose.strip()[:160], f"A {size}-word paragraph: if it holds two "
                             "topics, split it by topic into connected paragraphs of two to five sentences. Don't "
                             "break it into one-liners. Keep it if it holds one."))
        for m in HASHTAG.finditer(prose):
            errors.append((number, "hashtag", m.group(0), "Strip hashtags."))
        for pattern in (BARE, BARE_ZERO):
            for m in pattern.finditer(prose):
                errors.append((number, "bare_symbol", prose[max(0, m.start() - 30):m.end() + 30].strip(),
                               'Quote a standalone symbol ("-", "0", "*"), or use an em dash for a dash.'))
        for i, (a, b) in enumerate(zip(said, said[1:])):
            wa, wb = a.split(), b.split()
            closes = i + 2 == len(said)
            if NEGATION.search(" ".join(wa[:DENIAL_WORDS])) and TURN.match(b) and not NEGATION.search(b) and \
                    len(wb) <= PUNCH_WORDS:
                warnings.append((number, "punchline", f"{a} {b}", 'A "Not X. Y." punchline: line-edit it into one '
                                 "direct statement and keep the substance."))
            elif closes and len(wa) <= CLIPPED_WORDS and len(wb) <= CLIPPED_WORDS and wa[0].lower() == wb[0].lower():
                warnings.append((number, "punchline", f"{a} {b}", "Two clipped parallel sentences closing a "
                                 "paragraph: say it once, directly."))
    warnings.extend(uniform_paragraphs(text))
    return errors, warnings


def line_edits(s, first_person):
    """[(rule, fix)] for one sentence: the stock moves, an agentless passive, a short antithesis, a long sentence."""
    out = [("stock_move", f"{fix} ({rule})") for rule, (pattern, fix) in STOCK_MOVES.items() if pattern.search(s)]
    if first_person and AGENTLESS.search(s):
        out.append(("stock_move", 'Agentless passive in a first-person post: if you did it, say "I" did it. '
                    "(agentless_passive)"))
    words = len(s.split())
    if words <= ANTITHESIS_WORDS and ANTITHESIS.search(s):
        out.append(("antithesis", 'A one-sentence antithesis ("X, not Y"): keep it if it carries a real contrast; '
                    "otherwise state X and drop the foil."))
    if words > SENTENCE_WORDS:
        out.append(("long_passage", f"A {words}-word sentence: if it chains clauses with commas, give the second idea "
                    "its own sentence. Keep it if it reads aloud in one breath."))
    return out


def is_item(number, text):
    """Whether the paragraph starting at line number is a list item."""
    return bool(re.match(r"\s*([-*+]|\d+\.)\s", text.split("\n")[number - 1]))


def uniform_paragraphs(text):
    """Advice: UNIFORM_RUN or more prose paragraphs in a row with the same sentence count. A heading, list, table,
    image, rule or code block between them breaks the run."""
    lines, out, run = text.split("\n"), [], []
    counts = {number: len([s for s in SENTENCE.findall(plain(para)) if s.strip()]) for number, para in paragraphs(text)
              if not is_item(number, text) and not lines[number - 1].lstrip().startswith(("!", "---", "***"))}
    for number in sorted(counts) + [None]:
        if run and number is not None and counts[number] == counts[run[0]] and _adjacent(lines, run[-1], number):
            run.append(number)
            continue
        if len(run) >= UNIFORM_RUN:
            out.append((run[0], "uniform_paragraphs", f"{len(run)} paragraphs from line {run[0]}",
                        f"{len(run)} paragraphs in a row of {counts[run[0]]} sentence(s) each: vary them where the "
                        "argument allows. Advice only."))
        run = [number] if number is not None else []
    return out


def _adjacent(lines, a, b):
    """Whether only the rest of paragraph a and blank lines stand between paragraph a's start and b's."""
    between = lines[a - 1:b - 1]
    gaps = [i for i, line in enumerate(between) if not line.strip()]
    return bool(gaps) and all(not line.strip() for line in between[gaps[0]:])


# --- file-level checks: author notes, images, front matter, text walls, the closing section ------------------------

def front_matter(text):
    """({key: value} of the front matter's top-level scalar lines, the body, the body's first line number)."""
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return {}, text, 1
    end = next((i for i, line in enumerate(lines[1:], 1) if line.strip() == "---"), None)
    if end is None:
        return {}, text, 1
    meta = {}
    for line in lines[1:end]:
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if m:
            meta[m.group(1)] = m.group(2).strip().strip("\"'")
    return meta, "\n".join(lines[end + 1:]), end + 2


def line_of(text, at):
    return text.count("\n", 0, at) + 1


def author_notes(text):
    return [(line_of(text, m.start()), "author_note", " ".join(m.group(0).split())[:120],
             "A note to the author is still in the post: resolve it, or move the question to the pull request.")
            for m in AUTHOR_NOTE.finditer(text)]


def local_asset(src):
    """The repository path of an image URL that points into this site's assets/, or None (an outside image)."""
    src = re.sub(r"\{\{[^}]*\}\}", "", src).split("?")[0].split("#")[0]
    if "/assets/" not in "/" + src.lstrip("/"):
        return None
    if src.startswith("http") and "jtouley.github.io" not in src:
        return None
    return "assets/" + ("/" + src.lstrip("/")).split("/assets/", 1)[1]


def images(text):
    """[(line, src, alt or None)] for every Markdown image and <img>/<video>/<source> tag. alt is None for video."""
    out = [(line_of(text, m.start()), m.group(2), m.group(1)) for m in IMAGE_MD.finditer(text)]
    for m in IMAGE_TAG.finditer(text):
        attrs = {a.group(1).lower(): a.group(2) if a.group(2) is not None else a.group(3) for a in ATTR.finditer(m.group(2))}
        for key in ("src", "poster"):
            if attrs.get(key):
                alt = attrs.get("alt", "") if m.group(1).lower() == "img" and key == "src" else None
                out.append((line_of(text, m.start()), attrs[key], alt))
    return out


def card_prefixes(root):
    src = os.path.join(root, "assets", "images", "src")
    return sorted(d for d in os.listdir(src) if os.path.isdir(os.path.join(src, d))) if os.path.isdir(src) else []


def image_errors(text, root=ROOT):
    errors, prefixes = [], card_prefixes(root)
    try:
        with open(os.path.join(root, "assets", "main.scss"), encoding="utf-8") as handle:
            scss = handle.read()
    except OSError:
        scss = ""
    for line, src, alt in images(text):
        if alt is not None and not alt.strip():
            errors.append((line, "image", src, "Give the image alt text that says what it shows."))
        path = local_asset(src)
        if path is None:
            continue
        if not os.path.isfile(os.path.join(root, path)):
            errors.append((line, "image", src, f"The image isn't in the repository: add {path}, or fix the path."))
        name = os.path.basename(path)
        for prefix in prefixes:
            if name.startswith(prefix + "-") and f'img[src*="/{prefix}-"]' not in scss:
                errors.append((line, "image", src, f"A {RULES['card_width']}px card: add .post-content "
                               f'img[src*="/{prefix}-"] to the {RULES["card_width"]}px selector list in assets/main.scss.'))
    return errors


def text_walls(body, first_line):
    """Warnings for each stretch of prose (headings included) over the text-wall ceiling with no image, video, code
    block or table in it: content-engine's rate_visuals ceiling."""
    most, out, words, start, fenced = LIMITS["text_wall_words"], [], 0, None, False
    for number, line in enumerate(body.split("\n"), first_line):
        stripped = line.strip()
        anchor = stripped.startswith(("```", "~~~", "|", "![", "<img", "<video", "<figure", "<picture"))
        if stripped.startswith(("```", "~~~")):
            fenced = not fenced
        if anchor or fenced:
            if words > most:
                out.append((start, "text_wall", f"{words} words from line {start}", f"{words} words of prose with no "
                            f"figure, code block or table (the ceiling is {most}): add a visual that proves a point, "
                            "if one fits, or tighten."))
            words, start = 0, None
            continue
        count = len(plain(stripped).split())
        if count:
            words += count
            start = start or number
    if words > most:
        out.append((start, "text_wall", f"{words} words from line {start}", f"{words} words of prose with no figure, "
                    f"code block or table (the ceiling is {most}): add a visual that proves a point, if one fits, or "
                    "tighten."))
    return out


def front_matter_warnings(meta):
    out, most = [], LIMITS["title_chars"]
    title = meta.get("title", "")
    if len(title) > most:
        out.append((1, "front_matter", title, f"The title runs {len(title)} characters; keep it to {most} or fewer."))
    if not meta.get("description"):
        out.append((1, "front_matter", "description", "Add a description: it's the preview text on the blog, "
                    "Substack and LinkedIn."))
    return out


def last_h2(text):
    found = re.findall(r"(?m)^##\s+(.+?)\s*#*\s*$", re.sub(r"(?ms)^```.*?^```", "", text))
    return found[-1] if found else None


def neighbours(path):
    """The posts just before and after path in its folder, by date (front matter date, else the file name's)."""
    folder = os.path.dirname(os.path.abspath(path))

    def when(name):
        with open(os.path.join(folder, name), encoding="utf-8") as handle:
            meta = front_matter(handle.read())[0]
        return (meta.get("date") or name)[:10], name
    posts = sorted(when(n) for n in os.listdir(folder) if n.endswith((".md", ".markdown")))
    names = [n for _, n in posts]
    at = names.index(os.path.basename(path)) if os.path.basename(path) in names else -1
    return [os.path.join(folder, names[i]) for i in (at - 1, at + 1) if at >= 0 and 0 <= i < len(names)]


def closing_shape(path, text):
    mine = last_h2(text)
    if not mine or not CAVEAT.search(mine):
        return []
    out = []
    for other in neighbours(path):
        with open(other, encoding="utf-8") as handle:
            theirs = last_h2(handle.read())
        if theirs and CAVEAT.search(theirs):
            out.append((1, "closing_shape", f"{mine} | {os.path.basename(other)}: {theirs}", "This post and its "
                        "neighbour both end on a caveat H2. Say what it doesn't do where it matters, but vary where and "
                        "how across the series."))
    return out


_CLONES = {}


def cited_repos(text):
    """The public jtouley repositories the post links, this blog aside."""
    return sorted({m.group(1) for m in GITHUB_REPO.finditer(text)} - {"my-blog"})


def clone(name):
    """A shallow clone of github.com/jtouley/<name> at HEAD, or None (private, missing, or no network)."""
    if name not in _CLONES:
        folder = os.path.join(tempfile.mkdtemp(prefix="prose-check-"), name)
        done = subprocess.run(["git", "clone", "--quiet", "--depth", "1", f"https://github.com/jtouley/{name}", folder],
                              capture_output=True, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
        _CLONES[name] = folder if done.returncode == 0 else None
    return _CLONES[name]


def git(folder, *args):
    return subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True)


def named(body):
    """content-engine's repos.named: backticked spans, snake_case identifiers and decision-record numbers."""
    text = DRIFT_LINK.sub("]", body)
    found = {m.strip() for m in TICKED.findall(text) if len(m.split()) <= DRIFT["ticked_words"]}
    found |= set(SNAKE.findall(TICKED.sub(" ", text)))
    return sorted(found), sorted({int(n) for n in ADR.findall(text)})


def is_path(name, paths):
    """content-engine's repos.is_path: a file or folder in the repositories."""
    name = name.strip().rstrip("/")
    return bool(name) and any(p == name or p.endswith("/" + name) or p.startswith(name + "/") or
                              f"/{name}/" in f"/{p}" for p in paths)


def repo_drift(body, first_line):
    """content-engine's repos.drift against the repositories the post links: each name must appear in one of their
    files at HEAD, and each decision-record number must be a file there."""
    repos = cited_repos(body)
    if not repos or os.environ.get("PROSE_CHECK_REPOS") == "0":
        return []
    clones = [c for c in map(clone, repos) if c]
    if not clones:
        return []
    names, numbers = named(body)
    listed = "\n".join(git(c, "ls-files").stdout for c in clones)
    paths = listed.split()
    out, where = [], ", ".join(os.path.basename(c) for c in clones)
    for name in names:
        if name in repos or COMMIT.fullmatch(name) or is_path(name, paths) or \
                any(git(c, "grep", "-qF", "--", name).returncode == 0 for c in clones):
            continue
        at = body.find(name)
        out.append((first_line + body.count("\n", 0, max(at, 0)), "repo_drift", name, f"`{name}` isn't in {where} at "
                    "HEAD: check the current code, or say it in plain words."))
    for n in numbers:
        if not re.search(DRIFT["adr_file"].replace("{n}", str(n)), listed):
            out.append((first_line, "repo_drift", f"decision record {n}", f"Cites decision record {n}, which {where} "
                        "doesn't hold at HEAD."))
    return out


def file_checks(path, text):
    """(errors, warnings) of the file-level checks."""
    meta, body, first = front_matter(text)
    errors = author_notes(text) + image_errors(text)
    warnings = text_walls(body, first) + front_matter_warnings(meta) + closing_shape(path, text) + \
        repo_drift(body, first)
    return errors, warnings


def escape(text):
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def checklist(path, found):
    """The volatile-number audit as a Markdown checklist: one line per number, to confirm at HEAD or cut."""
    lines = [f"### Volatile numbers in {path}", "",
             "Confirm each against the repository's HEAD, or cut a count that does nothing for the reader.", ""]
    lines += [f"- [ ] **{value}** (line {number}): {sentence[:200]}" for number, value, sentence in found]
    return "\n".join(lines if found else lines[:1] + ["", "No hardcoded counts."]) + "\n"


def main(paths):
    failed, summary = False, os.environ.get("GITHUB_STEP_SUMMARY")
    for path in paths:
        text = open(path, encoding="utf-8").read()
        errors, warnings = check(text)
        more_errors, more_warnings = file_checks(path, text)
        errors, warnings = more_errors + errors, warnings + more_warnings
        for level, found in (("error", errors), ("warning", warnings)):
            for number, rule, passage, fix in found:
                print(f"::{level} file={path},line={number},title={rule}::{escape(fix + ' ' + repr(passage[:160]))}")
        failed = failed or bool(errors)
        print(f"{path}: {len(errors)} error(s), {len(warnings)} warning(s)")
        audit = checklist(path, numbers(text))
        print(audit)
        if summary:
            with open(summary, "a", encoding="utf-8") as handle:
                handle.write(audit + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
