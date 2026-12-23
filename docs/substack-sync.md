# Substack sync

**The automatic run is off.** The draft workflow no longer starts by itself. Substack's Cloudflare
protection answers GitHub's servers with a "Just a moment..." challenge (a 403), as it did on both
runs on 2026-12-23 ([after a Pages build](https://github.com/jtouley/my-blog/actions/runs/51448611794)
and [by hand](https://github.com/jtouley/my-blog/actions/runs/51448745755)), so it would fail after
every Pages build. A new cookie doesn't fix that.

- **Drafts are now made outside this repository.**
- **By hand:** use the copy page, <https://jtouley.github.io/my-blog/substack-copy/>
  ([how](#copy-for-substack)).
- **The `SUBSTACK_COOKIES` secret isn't needed and can be deleted.** The dry run and the copy page
  don't use it.

`.github/workflows/substack-sync.yml` can still be started by hand. Its dry run prints the draft a
post would become, without calling Substack. The rest of this page describes that workflow and its
scripts, which are kept.

## What it does

1. You start the workflow and name one post.
2. It strips the front matter, uses `title` as the Substack title and `description` as the
   subtitle, makes every link and image absolute against `https://jtouley.github.io/my-blog/`,
   and adds a last line with the post's blog URL. A dry run prints the result and stops here.
3. A real run then calls Substack, which now answers GitHub's servers with the 403 above. If one
   gets through, a post with no draft gets a new one, and a post that already has a draft gets that
   draft's body and subtitle replaced, unless:
   - you've edited the draft in Substack since the last sync (your edits win; the job warns
     and leaves it alone),
   - it's already published (the job warns and leaves it alone).

   Opening a draft may count as an edit. Seen once, on 2026-12-23: Substack's editor re-saved a
   draft when it was opened, so the sync would treat that draft as edited and leave it alone.
4. After a real run, the bot commits the post-to-draft mapping to `_data/substack_drafts.yml` with
   `[skip ci]`, so a rerun updates the same draft instead of creating another.

The library's update keeps the draft's title. If you change a post's title after its draft
exists, the job warns and you change the title in Substack.

## Setting or renewing the login

You don't need this now: only a real run uses the login, and Substack blocks that. It's kept in case
that changes. A real run reads two repository secrets, and a script sets both:

| Secret | Value |
|---|---|
| `SUBSTACK_PUBLICATION_URL` | `https://jtouley.substack.com` |
| `SUBSTACK_COOKIES` | your Substack session cookie, `substack.sid=<value>` |

If either is missing, a real run prints a notice and exits without error.

On your own computer, with [uv](https://docs.astral.sh/uv/getting-started/installation/) and
[gh](https://cli.github.com) installed and `gh auth login` done, run this from the repository:

```bash
uv run scripts/substack_signin.py
```

1. It checks that `gh` can reach this repository's secrets, and downloads Playwright's Chromium
   the first time.
2. It opens a Chromium window at Substack's sign-in page. Sign in there yourself, with a
   password, a code or an emailed link, and answer any captcha. You have 10 minutes.
3. If Substack emails you a link, **copy it and paste it into that window's address bar**.
   Clicking it in your mail signs in your usual browser instead.
4. It checks that the login is an admin of `jtouley.substack.com`. If you signed in with another
   Substack account, it says so and saves nothing.
5. It closes the window, saves both secrets and tells you when the cookie expires. The window
   uses a temporary profile, which is deleted.

The cookie is a full login to your Substack account. The script never prints it or writes it to
a file, and hands it to `gh` on standard input. Treat it like a password: keep it in the secret
only, and never paste it in an issue, a commit or a chat.

### When the cookie expires

The cookie issued on 2026-12-23 is dated about three months out. Substack can end the session
sooner, and signing out of all sessions ends it too. An ended session shows as a 401 or
403 from Substack, but a 403 whose text says "Just a moment..." is the Cloudflare challenge, and
renewing the cookie won't help.

If you think the value leaked, sign out of all sessions in Substack, which ends the old cookie.

### Fallback: copy the cookie by hand

If the script doesn't work:

1. Sign in at <https://substack.com> in a desktop browser, with the account that owns
   `jtouley.substack.com`.
2. Open developer tools (Chrome: View → Developer → Developer Tools).
3. **Application** tab (Firefox: **Storage**) → **Cookies** → `https://substack.com`.
4. Copy the **Value** of `substack.sid`. It's a long string, usually starting with `s%3A`.
5. Set the secrets in GitHub under **Settings → Secrets and variables → Actions**, or from a
   terminal, which prompts for each value so it stays out of your shell history:

```bash
gh secret set SUBSTACK_PUBLICATION_URL --repo jtouley/my-blog
gh secret set SUBSTACK_COOKIES --repo jtouley/my-blog
```

For `SUBSTACK_COOKIES` you can paste either that value alone or a whole `Cookie:` request header
copied from the Network tab (`name=value; name2=value2`); the sync accepts both. Signing out of
Substack in that browser ends the cookie.

### Changing the script

Its tests fake `gh` and the browser, so they need neither a login nor a network. No workflow runs
them:

```bash
python3 -m unittest discover -s scripts/tests
```

## Running it by hand

To see the draft one post would become, for example the health-data-registry post:

**GitHub:** Actions → **Substack drafts** → **Run workflow** → `post`:
`2026-12-19-building-health-data-registry` (a path, file name or unique prefix works). Tick
`dry_run`: without it the job calls Substack and fails with the 403 (or, with the secrets deleted,
prints a notice and does nothing).

**Terminal:**

```bash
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
`_data/substack_drafts.yml`, so the mapping doesn't point at a draft that's gone.

## Copy for Substack

This is the manual way to get a post into Substack. It needs no secrets and no Substack API.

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

A post copied this way has no entry in `_data/substack_drafts.yml`, so if a draft is
also made for it another way, you'll have two. Delete the extra one.

## Risks

- **Blocked from GitHub.** Cloudflare's challenge stops real runs, as described at the top.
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
