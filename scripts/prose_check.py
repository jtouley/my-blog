"""Prose checks for posts, the same rules content-engine runs on every draft (engine/domain/deslop.py and the
punchline finding in engine/domain/checks.py; keep the two in step).

Errors (fail the build):
    aphorism_closer  a tidy wrap-up line opening "Turns out", "The takeaway", "Sometimes the best X is" or
                     "At the end of the day"
    hashtag          any #Tag in the text
    bare_symbol      a standalone "-", "*", "_", "~" or "|" in prose, or a bare 0 read as a symbol ("a 0")
Warnings (shown on the pull request for a line edit):
    punchline        a "Not X. Y." punchline: a denial turned by a short line, a staged "that's the difference
                     between" setup, or two clipped parallel sentences closing a paragraph

Usage: python scripts/prose_check.py FILE.md [...]   Prints GitHub annotations; exits 1 on any error.
"""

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


def plain(text):
    for pattern in BLANK:
        text = pattern.sub(" ", text)
    return text


def check(text):
    errors, warnings = [], []
    for number, para in paragraphs(text):
        prose = plain(para)
        said = [s.strip() for s in SENTENCE.findall(prose) if s.strip()]
        for s in said:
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


def main(paths):
    failed = False
    for path in paths:
        errors, warnings = check(open(path, encoding="utf-8").read())
        for level, found in (("error", errors), ("warning", warnings)):
            for number, rule, passage, fix in found:
                print(f"::{level} file={path},line={number},title={rule}::{escape(fix + ' ' + repr(passage[:160]))}")
        failed = failed or bool(errors)
        print(f"{path}: {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
