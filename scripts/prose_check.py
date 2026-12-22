"""Prose checks for posts, the same rules content-engine runs on every draft (engine/domain/deslop.py and the
punchline finding in engine/domain/checks.py; keep the two in step).

Errors (fail the build):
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
Never fails:
    numbers          the volatile-number audit: every hardcoded count or threshold in the post's prose, inline code
                     included (`TYPE_OVER = 50`), dates, years, times and versions skipped, printed as a checklist to
                     confirm against the repository's HEAD, and appended to $GITHUB_STEP_SUMMARY when it is set

The narrator, owner_pronoun and numbers rules are the repo-backed post checks (Jason's addition, 2026-12-20, from an
outside review of the control-plane post). The antithesis, stock_move, long_passage and uniform_paragraphs warnings
mirror content-engine's line-edit flags (2026-12-22); their thresholds are catalog/prose_rubric.yaml's there, copied
here because this script runs with no dependencies: change them there first.

Usage: python scripts/prose_check.py FILE.md [...]   Prints GitHub annotations; exits 1 on any error.
"""

import os
import re
import sys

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
# content-engine catalog/prose_rubric.yaml (keep in step)
PARAGRAPH_WORDS, SENTENCE_WORDS, ANTITHESIS_WORDS, UNIFORM_RUN = 130, 45, 16, 3
STOCK_MOVES = dict(   # content-engine engine/domain/checks.py STOCK_MOVES (keep in step)
    copula_dodge=(re.compile(r"\b(?:serves?|served|serving|stands?|stood) as (?:a|an|the)\b", re.I),
                  'Copula avoidance ("serves as", "stands as"): say what it is with is, are or has.'),
    trailing_clause=(re.compile(r"(?:\S+\s+){4,}\S+, (?:highlighting|underscoring|emphasizing|showcasing|reflecting|"
                                r"signaling|cementing|reinforcing|illustrating|demonstrating|paving the way|solidifying|"
                                r"fostering)\b", re.I),
                     "A trailing -ing clause that comments on the sentence: cut it, or give its point a sentence of its "
                     "own with a doer and a fact."),
    staged_candor=(re.compile(r"\b(?:let['\u2019]s be (?:honest|real)|here['\u2019]s the (?:uncomfortable|hard|ugly|simple|"
                              r"honest|brutal) truth|the (?:uncomfortable|hard|ugly|brutal) truth is|truth be told)\b", re.I),
                   "Narrated candor: cut the announcement and say the thing."),
    hedge=(re.compile(r"\bit(?:['\u2019]s| is) (?:important|worth|crucial) (?:to note|noting|mentioning|pointing out)\b|"
                      r"\bneedless to say\b|\bit goes without saying\b", re.I),
           "Hedging filler: cut it and start with the point."),
    vague_authority=(re.compile(r"\b(?:studies|research|experts|surveys) (?:show|shows|suggest|suggests|agree|say)\b|"
                                r"\bindustry leaders\b|\bit is (?:widely|generally|commonly) (?:known|accepted|believed)\b|"
                                r"\bmany (?:experts|developers|engineers|leaders) (?:say|agree|believe)\b", re.I),
                     "An unattributed generality: name the source, or cut the claim. Never invent one."),
)
ANTITHESIS = re.compile(r"(?:, not|\brather than) (?!only\b|yet\b|just\b|even\b|always\b|because\b|necessarily\b)"
                        r"[^,;:!?]{1,40}[.!?][\"'\u201d\u2019*_)]*$", re.I)
AGENTLESS = re.compile(r"\b(?:was|were)\s+(?:\w+ly\s+)?(?:asked|run|rerun|re-run|tried|tested|prompted|told|merged|pushed|"
                       r"committed|reverted|deployed|shipped|switched|rolled back|turned (?:on|off))\b(?!\s+by\b)|"
                       r"\bthe fix went in\b", re.I)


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
