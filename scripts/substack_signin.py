# /// script
# requires-python = ">=3.10"
# dependencies = ["playwright==1.66.1"]
# ///
"""Set or renew the Substack login in this repository's secrets. Run it on your own computer:

    uv run scripts/substack_signin.py

It opens a Chromium window at Substack's sign-in page and waits while you sign
in yourself. Then it checks that the login is an admin of the publication and
saves the repository secrets SUBSTACK_COOKIES and SUBSTACK_PUBLICATION_URL with
`gh secret set`. Only a real run of the Substack workflow reads them, and Substack
blocks those from GitHub's servers, so this isn't needed now. See
docs/substack-sync.md.

The cookie is a full login to the account, so this script never prints it,
never writes it to a file and never puts it in a command's arguments. Errors
from Playwright are reported by type alone, because their text can quote
request headers, cookie included.
"""

from __future__ import annotations

import datetime as dt
import os
import shutil
import subprocess
import sys
import time

REPO = "jtouley/my-blog"
SUBDOMAIN = "jtouley"
PUBLICATION_URL = f"https://{SUBDOMAIN}.substack.com"
SITE = "https://substack.com"
SIGN_IN_URL = f"{SITE}/sign-in"
PROFILE_URL = f"{SITE}/api/v1/user/profile/self"
COOKIE = "substack.sid"
TIME_LIMIT = 10 * 60  # seconds to finish signing in
POLL = 3  # seconds between looks at the browser


class Stop(Exception):
    """A problem to report in plain words. The message never holds the cookie."""


def say(message: str = "") -> None:
    print(message, flush=True)


def gh(*args: str, stdin: str | None = None) -> subprocess.CompletedProcess:
    feed = {"stdin": subprocess.DEVNULL} if stdin is None else {"input": stdin}
    return subprocess.run(["gh", *args], capture_output=True, text=True, **feed)


def check_gh() -> None:
    if shutil.which("gh") is None:
        raise Stop("GitHub's command line tool, gh, isn't installed. Install it from https://cli.github.com, "
                   "run `gh auth login`, then run this again.")
    if gh("auth", "status", "--hostname", "github.com").returncode:
        raise Stop("gh isn't signed in to GitHub. Run `gh auth login`, then run this again.")
    if gh("secret", "list", "--repo", REPO).returncode:
        raise Stop(f"gh is signed in, but it can't read the list of secrets in {REPO}. Check with `gh auth status` "
                   "that it's the account that owns the repository and that github.com is reachable.")


def install_chromium() -> None:
    """Playwright's own Chromium. Does nothing when it's already there."""
    if subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"]).returncode:
        raise Stop("Couldn't install Playwright's Chromium (its own message is above).")


def session_cookie(context) -> dict | None:
    for cookie in context.cookies(SITE):
        if cookie["name"] == COOKIE and cookie["value"]:
            return cookie
    return None


def wait_for_login(context) -> tuple[dict, dict]:
    """Wait for the cookie and for Substack to accept it. Returns the cookie and the profile."""
    deadline = time.monotonic() + TIME_LIMIT
    status = None
    while time.monotonic() < deadline:
        if not context.pages:
            raise Stop("The browser window was closed before the sign-in finished. Nothing was saved.")
        cookie = session_cookie(context)
        if cookie:
            # The cookie alone could belong to a visit that isn't signed in yet, so ask Substack who it is.
            response = context.request.get(PROFILE_URL)
            status = response.status
            if status == 200:
                try:
                    profile = response.json()
                except ValueError:
                    profile = None
                if not isinstance(profile, dict):
                    raise Stop("Substack's profile reply wasn't in the expected form, so the account couldn't be "
                               "checked. Nothing was saved.")
                return cookie, profile
        time.sleep(POLL)
    minutes = TIME_LIMIT // 60
    if status is None:
        raise Stop(f"No sign-in after {minutes} minutes. Nothing was saved. Run this again to retry.")
    raise Stop(f"Substack set a cookie, but its profile page still answered {status} after {minutes} minutes, so the "
               "account couldn't be checked. Nothing was saved.")


def is_admin(profile: dict) -> bool:
    return any(
        entry.get("role") == "admin" and (entry.get("publication") or {}).get("subdomain") == SUBDOMAIN
        for entry in profile.get("publicationUsers") or []
    )


def sign_in() -> dict:
    """Open the browser, wait for the person to sign in, and return the checked cookie."""
    from playwright.sync_api import Error, sync_playwright

    try:
        with sync_playwright() as playwright:
            # A fresh temporary profile, which Playwright deletes when the browser closes.
            browser = playwright.chromium.launch(headless=False)
            try:
                context = browser.new_context()
                context.new_page().goto(SIGN_IN_URL)
                cookie, profile = wait_for_login(context)
            finally:
                browser.close()
    except Error as exc:
        # `from None`, and the type alone: the text can quote the request's cookie header.
        raise Stop(f"The browser stopped or couldn't reach Substack ({type(exc).__name__}). Nothing was saved. "
                   "Check your connection, leave the window open and run this again.") from None
    if not is_admin(profile):
        who = profile.get("handle") or profile.get("name") or "unknown"
        raise Stop(f"Wrong account: you signed in as '{who}', which isn't an admin of {SUBDOMAIN}.substack.com. "
                   "Nothing was saved. Run this again and sign in with the account that owns it.")
    return cookie


def set_secret(name: str, value: str, cookie_value: str) -> None:
    result = gh("secret", "set", name, "--repo", REPO, stdin=value)
    if result.returncode:
        reason = result.stderr.replace(cookie_value, "[hidden]").strip()
        raise Stop(f"gh couldn't set {name}: {reason or 'it gave no reason'}. Run this again once that's fixed.")
    say(f"Saved {name}.")


def expiry(cookie: dict) -> str:
    seconds = cookie.get("expires", -1)
    if seconds <= 0:
        return "Substack gave the cookie no expiry date."
    day = dt.datetime.fromtimestamp(seconds, dt.timezone.utc).date()
    return f"The cookie expires on {day}. Substack can end the session sooner."


def run() -> None:
    check_gh()
    install_chromium()
    say(f"\nA browser window is opening at {SIGN_IN_URL}.")
    say(f"Sign in there as the account that owns {SUBDOMAIN}.substack.com.")
    say("If Substack emails you a link, don't click it in your mail: copy it and paste it into the address bar of "
        "that window. A link opened anywhere else signs in the wrong browser.")
    say(f"Waiting up to {TIME_LIMIT // 60} minutes. The window closes by itself.\n")
    cookie = sign_in()
    say(f"Signed in as an admin of {SUBDOMAIN}.substack.com.")
    set_secret("SUBSTACK_PUBLICATION_URL", PUBLICATION_URL, cookie["value"])
    set_secret("SUBSTACK_COOKIES", f"{COOKIE}={cookie['value']}", cookie["value"])
    say(expiry(cookie))


def main() -> int:
    # Debug switches that would make Playwright or gh log requests.
    for name in ("DEBUG", "PWDEBUG", "GH_DEBUG"):
        os.environ.pop(name, None)
    try:
        run()
    except Stop as exc:
        print(f"error: {exc}", file=sys.stderr)
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
    except Exception as exc:  # no traceback or text: either could carry the cookie
        print(f"error: unexpected {type(exc).__name__}. Check the secrets with `gh secret list --repo {REPO}`.",
              file=sys.stderr)
    else:
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
