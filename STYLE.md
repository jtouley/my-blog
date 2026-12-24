<!-- Generated from content-engine (skills/write-with-engine/SKILL.md, craft.md, style.md, catalog/brand.yaml, catalog/prose_rubric.yaml, catalog/visuals_rubric.yaml, catalog/blog/); edit there, not here. -->
# Style

How posts on this blog are written. A positive spec: what a post does, not a list of words it may not use.
scripts/prose_check.py checks the mechanical parts; the rest is the editor's judgment.

## Voice and point of view

- First person, active voice, for what the author did: "I ran the check again", not "the check was run again". The
  passive is for what a system does on its own.
- One pronoun for the author throughout. Write as the person who built it, not as someone reading its docs: state the
  design choice directly instead of "the README says".
- A plain, dry engineering register. Opinions are stated as the point and then defended, not hedged into neutral.
- Idiomatic American English that reads well aloud. Keep what's alive: a deliberate fragment, a dry aside, a
  self-correction. Never sand a sharp sentence into corporate prose.

## Structure

- Start from a problem the reader has; the author's project is the evidence for it. Assume the reader has never
  heard of the project, and introduce it through what it solves.
- Lede: open on a moment, a result or a blunt claim. No paragraph that defines the field before the problem.
- Nut graf: by the third or fourth paragraph, say why this matters and what the post will show.
- One argument per post, and one thesis per H2: every paragraph under a heading proves that heading.
- Headings make a claim or name a step, so the headings alone outline the argument.
- Say what the system doesn't do where it matters, but vary where and how: not the same caveat H2 closing post after
  post, and not one title pattern back to back.
- End on a concrete detail, an open question or the next step. Never a recap of the headings or a moral, and not a
  last line that repeats an earlier one.
- In a series, explain shared background once and bridge to it in one sentence with a link back.

## Evidence

- Every number, file and tool name comes from the cited repository at its HEAD. The pull request lists each hardcoded
  count as a checklist to confirm before the merge; a count that does nothing for the reader is cut.
- Label what kind of evidence it is: a demonstration is called a demonstration, a production result production.
  Nothing disabled, local-only or unshipped is described as live.
- Casual vagueness is voice ("a few of my other projects"). Vagueness that carries the argument ("can take days",
  "most teams") gets its number or its source, or is cut.
- A claim without proof is cut, or goes to the pull request's Needs Jason list. Never an inline marker in the text,
  and never an invented statistic, quote, source or experience.
- Link what a reader would click, once per source: a tool, an earlier post, a repository. Not a commit or a line.

## Rhythm

- Paragraphs are connected prose: one topic each, two to five sentences, joined by transitions. A one-line paragraph
  is a rare exception, never several in a row.
- A paragraph over about 130 words usually holds two topics: split it by topic into connected paragraphs.
  Don't break it into one-liners.
- A sentence over about 45 words usually chains clauses with commas: give the second idea its own sentence.
- Vary sentence and paragraph length; 3 paragraphs in a row cut to one size read as a template.
- Say a thing once, as a direct statement. No "Not X. Y." punchline, no staged "that's the difference between", and a
  short "X, not Y" sentence only when the contrast is real.
- Say what a thing is with is, are or has, not "serves as". No trailing -ing clause that comments on its own sentence.

## LinkedIn and Substack texts

- A LinkedIn post runs at most about 250 words of connected prose, says what's in it for the reader by the
  third sentence, and carries no hashtags.
- Links in LinkedIn and Substack texts are absolute URLs; between posts on this blog, use
  `{{ site.baseurl }}{% post_url %}`.
