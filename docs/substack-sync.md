# Substack sync

`.github/workflows/substack-sync.yml` turns each new or changed post in `_posts/` into an
**unpublished draft** on Substack. It never publishes, schedules or sends email. You open the
draft in Substack, check it, and publish it there.

If the sync is down, [Copy for Substack](#fallback-copy-for-substack) is the manual fallback.

## What it does

1. GitHub Pages builds the site after a push to `main`. When the build finishes (the
   `page_build` event), the workflow starts.
2. It lists the posts added or changed since the last sync (`last_synced_commit` in
   `_data/substack_drafts.yml`).
3. For each post it strips the front matter, uses `title` as the Substack title and
   `description` as the subtitle, makes every link and image absolute against
   `https://jtouley.github.io/my-blog/`, and adds a last line with the post's blog URL.
4. A post with no draft yet gets a new one. A post that already has a draft gets that draft's
   body and subtitle replaced, unless:
   - you've edited the draft in Substack since the last sync (your edits win; the job warns
     and leaves it alone),
   - it's already published (the job warns and leaves it alone).
5. The bot commits the post-to-draft mapping to `_data/substack_drafts.yml` with
   `[skip ci]`, so a rerun updates the same draft instead of creating another.

Old posts are not backfilled: only posts changed after the workflow is set up are synced.
Push an older post by hand (below).

The library's update keeps the draft's title. If you change a post's title after its draft
exists, the job warns and you change the title in Substack.

## One-time setup: the two secrets

In GitHub: **Settings → Secrets and variables → Actions → New repository secret**.

| Secret | Value |
|---|---|
| `SUBSTACK_PUBLICATION_URL` | `https://jtouley.substack.com` |
| `SUBSTACK_COOKIES` | your `substack.sid` cookie (see below) |

Or from a terminal, which prompts for the value so it stays out of your shell history:

```bash
gh secret set SUBSTACK_PUBLICATION_URL --repo jtouley/my-blog
gh secret set SUBSTACK_COOKIES --repo jtouley/my-blog
```

Until both are set, the job prints a notice and exits without error.

### Getting the cookie

1. Sign in at <https://substack.com> in a desktop browser.
2. Open developer tools (Chrome: View → Developer → Developer Tools).
3. **Application** tab (Firefox: **Storage**) → **Cookies** → `https://substack.com`.
4. Copy the **Value** of `substack.sid`. It's a long string, usually starting with `s%3A`.
5. Paste it as `SUBSTACK_COOKIES`.

You can paste either that value alone or a whole `Cookie:` request header copied from the
Network tab (`name=value; name2=value2`); the script accepts both.

The cookie is a full login to your Substack account. Treat it like a password: keep it in the
secret only, and never paste it in an issue, a commit or a chat.

### When the cookie expires

The cookie lasts as long as Substack keeps that browser session. Signing out of Substack in
that browser, or Substack ending the session, breaks it. You'll see the job fail with a 401
or 403 from Substack, or an error that the publication is unavailable.

To rotate it: sign in again, copy the new `substack.sid`, and run
`gh secret set SUBSTACK_COOKIES --repo jtouley/my-blog`. Then rerun the failed job, or push
the post by hand. Rotate it right away if you think the value leaked: signing out of all
sessions in Substack ends the old cookie.

## Running it by hand

To push one post, for example the health-data-registry post that's already live:

**GitHub:** Actions → **Substack drafts** → **Run workflow** → `post`:
`2026-12-19-building-health-data-registry` (a path, file name or unique prefix works). Tick
`dry_run` to print the payload without calling Substack.

**Terminal:**

```bash
gh workflow run substack-sync.yml --repo jtouley/my-blog -f post=2026-12-19-building-health-data-registry
gh workflow run substack-sync.yml --repo jtouley/my-blog -f post=2026-12-19 -f dry_run=true
```

**Locally, without touching Substack:**

```bash
python3 -m venv .venv && .venv/bin/pip install -r scripts/requirements-substack.txt
.venv/bin/python scripts/substack_sync.py --post 2026-12-19 --dry-run
```

The dry run prints the title, subtitle, canonical URL, every image and link URL, the Markdown
and the Substack document body, and fails if any URL is still relative.

If you delete a draft in Substack, delete its entry under `posts:` in
`_data/substack_drafts.yml`; the next sync of that post creates a fresh draft.

## Fallback: Copy for Substack

When the cookie has expired and you can't rotate it right now, or Substack has changed the
private endpoints and the job fails, copy the post by hand instead. This needs no secrets and
no Substack API.

1. Open <https://jtouley.github.io/my-blog/substack-copy/>. It's not in the site nav, the feed
   or search results (`noindex`); bookmark it. Posts are listed newest first.
2. In Substack, start a new post.
3. Click **Copy** next to the title and paste it into Substack's title field. Do the same for the
   subtitle (the post's front-matter `description`; posts without one show none).
4. Click **Copy for Substack** on the post, click into Substack's body and paste.
5. Check the draft, then publish it in Substack as usual.

What the button copies, as `text/html` with a `text/plain` fallback:

- the post body as Jekyll rendered it, without the title (that goes in the title field);
- every `src` and `href` made absolute against the post's URL on
  `https://jtouley.github.io/my-blog/`, so images and links work in Substack;
- code blocks as plain `<pre><code>` with Rouge's highlighting spans removed, and no empty
  paragraphs, since Substack's editor mangles both;
- a last line, *Originally published at* the post's blog URL.

It uses `navigator.clipboard.write`; in a browser without it, it selects a hidden copy of the
post and uses `execCommand('copy')`. The page is `substack-copy.html` at the repo root.

A post copied this way has no entry in `_data/substack_drafts.yml`, so a later sync of the same
post would create a second draft. Delete the extra draft, or don't change that post again until
you've decided which copy to keep.

## Risks

- **Unofficial API.** Substack has no publishing API. This uses
  [python-substack](https://github.com/ma2za/python-substack), which calls the endpoints
  Substack's own editor uses. Substack can change them without notice and the job will
  break until the library catches up. The version is pinned in
  `scripts/requirements-substack.txt`; upgrade it on purpose.
- **Account access.** The cookie can do anything you can do in Substack. The script turns off
  the library's publish, schedule and delete calls before it does anything, so no code path
  here can send a post, but the cookie itself isn't limited.
- **Formatting.** Markdown goes through the library's converter. Headings, lists, links,
  images, code and quotes come through; anything unusual may not. Read the draft before you
  publish it.
- **Images** are sent as their blog URLs, not uploaded by the script. Check in the draft that
  they show; if Substack doesn't copy them, renaming an image on the blog breaks it there too.
