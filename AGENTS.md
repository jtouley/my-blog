<!-- Generated from content-engine (skills/write-with-engine/SKILL.md, craft.md, style.md, catalog/brand.yaml, catalog/prose_rubric.yaml, catalog/blog/); edit there, not here. -->
# Working on this blog

- Read [STYLE.md](STYLE.md) before drafting or editing anything in `_posts/`.
- Run `python3 scripts/prose_check.py <post>` on every post you add or change. Errors fail the post checks; warnings
  are for a line edit. It mirrors content-engine's `engine/domain/deslop.py` and `engine/domain/checks.py`: change
  the rules there first, then here, with the same thresholds.
- Check every number in a post against the cited repository's HEAD, and list them in the pull request as a checklist.
- Figures are 500px cards with a footer stamped with the commit, the date and the command they came from.
- Link sibling posts with `{% post_url %}`; LinkedIn and Substack texts use absolute URLs.
- Posts go through draft pull requests, and the author's merge is the approval. Never merge one for him.
