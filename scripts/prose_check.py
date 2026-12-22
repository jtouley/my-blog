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
                     no public jtouley repository holds at HEAD now, as text or as a file or folder, nor any pushed
                     branch of a repository the post links. content-engine's repos.drift: commit ids pass, and so do
                     code samples, quoted strings, placeholders (<id>, ..., *), values that aren't names, a call
                     form's parts (X.y() is X and y), a sentence saying the name doesn't exist, and "a single `x`".
                     It runs only when the post links a public jtouley repository (shallow clones); PROSE_CHECK_REPOS=0
                     skips it. A post naming a private repository gets one notice that its names can't be checked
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
(TICKED, SNAKE, ADR, DRIFT_LINK, COMMIT, FENCE, SENTENCE, QUOTED, CALL_ARGS, PLACEHOLDER, NAME_SHAPE, NONEXISTENT,
 HYPOTHETICAL) = (_compiled(DRIFT[k]) for k in ("ticked", "snake", "adr", "link", "commit", "fence", "sentence",
                                                 "quoted", "call_args", "placeholder", "name_shape", "nonexistent",
                                                 "hypothetical"))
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


def public_repos():
    """Every public jtouley repository: GitHub's list (with GITHUB_TOKEN when set), else rules.json's."""
    import urllib.request
    names = {r.split("/")[-1] for r in DRIFT["public_repos"]}
    request = urllib.request.Request("https://api.github.com/users/jtouley/repos?type=owner&per_page=100")
    if os.environ.get("GITHUB_TOKEN"):
        request.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    try:
        with urllib.request.urlopen(request, timeout=20) as answer:
            names |= {r["name"] for r in json.load(answer) if not r.get("private")}
    except (OSError, ValueError):
        pass
    return sorted(names - {"my-blog"})


def clone(name, all_branches=False):
    """A shallow clone of github.com/jtouley/<name> at HEAD (every pushed branch's tip with all_branches), or None."""
    key = (name, all_branches)
    if key not in _CLONES:
        folder = os.path.join(tempfile.mkdtemp(prefix="prose-check-"), name)
        args = ["--no-single-branch"] if all_branches else []
        done = subprocess.run(["git", "clone", "--quiet", "--depth", "1", *args, f"https://github.com/jtouley/{name}",
                               folder], capture_output=True, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
        _CLONES[key] = folder if done.returncode == 0 else None
    return _CLONES[key]


def git(folder, *args):
    return subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True)


def span_names(span):
    """content-engine's repos.span_names: a call form gives its parts, strings and placeholders give none."""
    call = bool(CALL_ARGS.search(span))
    span = QUOTED.sub(" ", CALL_ARGS.sub(" ", span) if call else span).strip().rstrip(":,;")
    if not span or PLACEHOLDER.search(span) or len(span.split()) > DRIFT["ticked_words"] or \
            not NAME_SHAPE.fullmatch(span):
        return []
    return span.replace(".", " ").split() if call else [span]


def sentence_names(sentence):
    """content-engine's repos.sentence_names."""
    if NONEXISTENT.search(sentence):
        return set()
    spans = TICKED.findall(sentence)
    masked = QUOTED.sub(" ", TICKED.sub(lambda m: f"\x00{spans.index(m.group(1))}\x00", sentence))
    found = set()
    for m in re.finditer(r"\x00(\d+)\x00", masked):
        if not HYPOTHETICAL.search(masked[:m.start()]):
            found.update(span_names(spans[int(m.group(1))]))
    return found | set(SNAKE.findall(re.sub(r"\x00\d+\x00", " ", masked)))


def named(body):
    """content-engine's repos.named: backticked spans, snake_case identifiers and decision-record numbers."""
    text = DRIFT_LINK.sub("]", FENCE.sub("\n", body))
    found = set()
    for sentence in SENTENCE.split(text):
        found |= sentence_names(sentence)
    return sorted(found), sorted({int(n) for n in ADR.findall(text)})


def is_path(name, paths):
    """content-engine's repos.is_path: a file or folder in the repositories."""
    name = name.strip().rstrip("/")
    return bool(name) and any(p == name or p.endswith("/" + name) or p.startswith(name + "/") or
                              f"/{name}/" in f"/{p}" for p in paths)


def at_head(names, clones):
    """The names no clone holds at HEAD, as text or as a file or folder."""
    paths = "\n".join(git(c, "ls-files").stdout for c in clones).split()
    return [n for n in names if not is_path(n, paths) and
            not any(git(c, "grep", "-qF", "--", n).returncode == 0 for c in clones)]


_BRANCHES = {}


def branches(c):
    """(refs, paths) of a clone's pushed branches: content-engine's repos.branches and branch_paths."""
    if c not in _BRANCHES:
        refs = [r for r in git(c, "for-each-ref", "--format=%(refname)", "refs/remotes").stdout.split()
                if not r.endswith("/HEAD")]
        _BRANCHES[c] = refs, {p for r in refs for p in git(c, "ls-tree", "-r", "--name-only", r).stdout.split()}
    return _BRANCHES[c]


def on_branch(name, clones):
    """content-engine's repos.on_branch: in a file, or a file, on some pushed branch."""
    for c in clones:
        refs, paths = branches(c)
        if refs and (is_path(name, paths) or git(c, "grep", "-qF", "--", name, *refs).returncode == 0):
            return True
    return False


def repo_drift(body, first_line):
    """(warnings, notices): content-engine's repos.drift. A name must be in a public jtouley repository at HEAD, or on
    a pushed branch of one the post links; a decision-record number must be a file in one the post links."""
    linked = cited_repos(body)
    if not linked or os.environ.get("PROSE_CHECK_REPOS") == "0":
        return [], []
    names, numbers = named(body)
    everyone = public_repos()
    left = [n for n in names if n not in everyone and n not in linked and not COMMIT.fullmatch(n)]
    mine = [c for c in (clone(n, all_branches=True) for n in linked) if c]
    left = at_head(left, mine)
    left = at_head(left, [c for c in (clone(n) for n in everyone if n not in linked and left) if c])
    private = [p for p in DRIFT["private_repos"] if re.search(rf"(?<![\w-]){re.escape(p)}(?![\w-])", body)]
    if not private:
        left = [n for n in left if not on_branch(n, mine)]
    elif left:
        return [], [(first_line, "repo_drift", ", ".join(private), f"Names {', '.join(private)}, a private repository: "
                     f"{len(left)} code name(s) the public repositories don't hold can't be checked.")]
    out = []
    for name in left:
        at = body.find(name)
        out.append((first_line + body.count("\n", 0, max(at, 0)), "repo_drift", name, f"`{name}` isn't in any public "
                    "jtouley repository at HEAD, or on a branch of one the post links: check the current code, or say "
                    "it in plain words."))
    listed = "\n".join(git(c, "ls-files").stdout for c in mine)
    for n in numbers:
        if not re.search(DRIFT["adr_file"].replace("{n}", str(n)), listed):
            out.append((first_line, "repo_drift", f"decision record {n}", f"Cites decision record {n}, which the "
                        "repositories the post links don't hold at HEAD."))
    return out, []


def file_checks(path, text):
    """(errors, warnings, notices) of the file-level checks."""
    meta, body, first = front_matter(text)
    errors = author_notes(text) + image_errors(text)
    drift, notices = repo_drift(body, first)
    warnings = text_walls(body, first) + front_matter_warnings(meta) + closing_shape(path, text) + drift
    return errors, warnings, notices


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
        more_errors, more_warnings, notices = file_checks(path, text)
        errors, warnings = more_errors + errors, warnings + more_warnings
        for level, found in (("error", errors), ("warning", warnings), ("notice", notices)):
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
