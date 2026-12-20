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
Never fails:
    numbers          the volatile-number audit: every hardcoded count or threshold in the post's prose, inline code
                     included (`TYPE_OVER = 50`), dates, years, times and versions skipped, printed as a checklist to
                     confirm against the repository's HEAD, and appended to $GITHUB_STEP_SUMMARY when it is set

The narrator, owner_pronoun and numbers rules are the repo-backed post checks (Jason's addition, 2026-12-20, from an
outside review of the control-plane post).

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
