---
name: site-design
description: Reviews this blog's design with Playwright whenever the site itself changes. Use for any change to _layouts, _includes, assets, _data/counts.yml, _config.yml, the index or the about page, and for any request to restyle, redesign or "make it look less AI". Not for writing or editing post text.
---

# Site design review

The check finds breakage and the looks people now read as AI-generated. A flag is a reason to look, not a verdict.
Anthropic's own list calls these traits "defaults rather than choices". Swapping one fashionable default for another
isn't a fix: cream to near-black with one bright accent is the same mistake.

## The site's rules

These are the owner's decisions. Don't restyle past them; ask.

- White paper and black ink; neutral greys in dark mode.
- One accent (`--accent`), for evidence only: a failure, a refusal, a changed figure. Never links, buttons or the menu.
- Space separates posts. Rules belong to the header, the footer and tables.
- Each of the top three homepage posts has a picture, drawn from something real in that post and of its own kind.
  Every mark stands for a real thing.
- Archivo for headings, Newsreader for reading, mono for code and real output.
- No cards, badges, eyebrows, gradients, emoji headings, or stock or AI-made images. Plain copy.
- The large 147 and 217 stay: the gap between them is the story.
- Posts keep their own content. A design change doesn't edit them.

## What runs without you

- Every pull request (`site-check.yml`) builds the site as Pages does and opens home, about, 404, the newest three
  posts and any post it changes, future-dated ones too. It checks every page's links to this site, the feed, the menu,
  the keyboard, the sections list and the sign-up form, which it never sends.
- Breakage fails it: a dead link or file, sideways scroll, a script error, missing alt text, a serious accessibility
  violation. The looks below, page weight, layout shift and a missing preview picture only warn. Breakage a pull request
  didn't cause is listed apart and doesn't fail it. A top post without a picture fails only a change to the layouts,
  the includes, the index or the config.
- The published site gets the same check every day and after each deployment (`live-check.yml`). Links to other sites
  are tried on Mondays and only warn.
- Link a post with `{{ site.baseurl }}{% post_url YYYY-MM-DD-name %}`. The tag alone leaves out the base path, and a post
  can't link to one dated later.

## Steps

1. Read the rules above, `assets/site.css` and `_includes/count.html`.
2. Build the site with `bundle exec jekyll build`. The pull request check builds it the way Pages does,
   then again with `--future`.
3. Run the check. It needs the `playwright` and `axe-core` versions pinned in `.github/actions/browser/action.yml`.

   ```sh
   node scripts/design_check.js _site
   ```

   Add a post's file name to include it, or `--all` for every post. The published address works in place
   of `_site`. Exit 1 means something is broken: fix it.
4. Open the images in `_design/screenshots/` yourself: phone (390) and desktop (1280), light and dark, and forced
   colours. Hover and focus aren't measured, so try those in a browser.
5. Judge every flag in `_design/summary.md`: default or choice, and why? "Post content" flags come from older posts;
   leave them and say so. If a flag is a choice worth keeping, add it to `exceptions` in `scripts/design_rules.json`
   with the reason. Never raise a threshold to silence one.
6. Answer what code can't:
   - If you deleted this visual, would the reader lose a fact?
   - Does the accent mean something everywhere it appears?
   - Do two posts look alike?
   - Would this copy fit a competitor's site?
7. Fix, build and run again.
8. In the pull request, list each flag with its verdict, the answers to step 6, and before and after screenshots.

## The tells

| Tell | Rule | Source |
|---|---|---|
| Cream paper, serif, rust or terracotta accent | `tinted-paper`, `accent-not-evidence` | [1], [3], [4] |
| Near-black (#0B0B0B, #111) for black; one bright accent on dark | `tinted-black`, `accent-not-evidence` | [1] |
| Hairline rules everywhere | `hairline` | [1] |
| All-caps label above a heading | `eyebrow` | [1], [2], [3], [5] |
| Middle dots joining meta; arrows on links | `middle-dot`, `arrow-link` | [1] |
| Identical rounded cards with soft shadows | `card` | [1], [5] |
| Cards with a coloured edge | `side-border` | [2], [5] |
| Gradients | `gradient` | [1], [5], [6] |
| One word of a headline set apart | `accented-word` | [1], [5] |
| 01, 02, 03 on things that aren't a sequence | `numbered-marker` | [1], [5] |
| Fade and slide on entry, lift on hover | `animation` | [1] |
| Emoji in headings | `emoji-heading` | [6] |
| Mono for small labels | `font` | [1], [2] |
| Big number over a small label | `big-number` | [1] |

One pattern alone proves nothing, and [5] puts its own false positives at 5 to 10%.

[1]: https://github.com/anthropics/skills/blob/main/skills/frontend-design/SKILL.md
[2]: https://simonwillison.net/2026/dec/7/llm-ui-smells
[3]: https://kylechayka.substack.com/p/the-generic-style-of-ai-web-design
[4]: https://news.ycombinator.com/item?id=50585720
[5]: https://www.adriankrebs.ch/blog/design-slop/
[6]: https://gist.github.com/birep/bb865b2799d3f86d55fde62d7911afbb
