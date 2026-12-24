"""Tests for scripts/substack_signin.py, with gh and the browser faked. Nothing reaches GitHub or Substack.

    python3 -m unittest discover -s scripts/tests
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import substack_signin as signin

FAKE_COOKIE = "s%3Afake-session-value.fake-signature"
OWNER = {"handle": "owner", "publicationUsers": [{"role": "admin", "publication": {"subdomain": "jtouley"}}]}

# Stands in for gh on PATH: records its arguments and stdin, and fails the command named in fail.txt.
FAKE_GH = """#!{python}
import json, pathlib, sys
here = pathlib.Path({folder!r})
args = sys.argv[1:]
with open(here / "calls.jsonl", "a") as log:
    log.write(json.dumps({{"args": args, "stdin": sys.stdin.read()}}) + "\\n")
fail = here / "fail.txt"
if fail.exists() and " ".join(args).startswith(fail.read_text()):
    sys.exit("gh failed near {cookie}")
"""


class BrowserError(Exception):
    pass


class FakeBrowser:
    """Plays Playwright, the browser and its context. `replies` are the profile statuses, the last one repeating."""

    def __init__(self, profile=OWNER, cookie=True, replies=(200,), expires=1806000000, error=None, closed=False):
        self.profile, self.replies, self.error = profile, list(replies), error
        self.jar = [{"name": "other", "value": "x"}]
        if cookie:
            self.jar.append({"name": "substack.sid", "value": FAKE_COOKIE, "expires": expires})
        self.pages = [] if closed else [self]
        self.launched = self.shut = False
        self.chromium = self.request = self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def launch(self, headless):
        assert headless is False
        self.launched = True
        return self

    def new_context(self):
        return self

    def new_page(self):
        return self

    def goto(self, url):
        self.opened = url

    def cookies(self, _url):
        return self.jar

    def get(self, url):
        assert url == signin.PROFILE_URL
        if self.error:
            raise self.error
        status = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return types.SimpleNamespace(status=status, json=lambda: self.profile)

    def close(self):
        self.shut = True


class SignInTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        gh = self.folder / "gh"
        gh.write_text(FAKE_GH.format(python=sys.executable, folder=folder.name, cookie=FAKE_COOKIE))
        gh.chmod(0o755)

    def run_script(self, browser, path=None, fail=None):
        """Returns (exit code, everything printed, gh calls)."""
        if fail:
            (self.folder / "fail.txt").write_text(fail)
        api = types.ModuleType("playwright.sync_api")
        api.Error, api.sync_playwright = BrowserError, lambda: browser
        clock = iter(range(0, 10**6, 60))  # a minute passes at each look
        printed = io.StringIO()
        with mock.patch.dict(sys.modules, {"playwright": types.ModuleType("playwright"), "playwright.sync_api": api}), \
                mock.patch.dict(os.environ, {"PATH": path or folder_path(self.folder)}), \
                mock.patch.object(signin, "install_chromium"), \
                mock.patch.object(signin.time, "sleep"), \
                mock.patch.object(signin.time, "monotonic", lambda: next(clock)), \
                contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed):
            code = signin.main()
        log = self.folder / "calls.jsonl"
        calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        # True of every run, whatever its outcome.
        self.assertNotIn(FAKE_COOKIE, printed.getvalue())
        self.assertNotIn(FAKE_COOKIE, json.dumps([call["args"] for call in calls]))
        self.assertEqual(browser.shut, browser.launched)
        return code, printed.getvalue(), calls

    def assert_nothing_saved(self, calls):
        self.assertEqual([c for c in calls if c["args"][:2] == ["secret", "set"]], [])

    def test_success_sets_both_secrets_on_stdin(self):
        browser = FakeBrowser()
        code, printed, calls = self.run_script(browser)
        self.assertEqual(code, 0, printed)
        self.assertEqual(browser.opened, "https://substack.com/sign-in")
        self.assertEqual(calls[-2:], [
            {"args": ["secret", "set", "SUBSTACK_PUBLICATION_URL", "--repo", "jtouley/my-blog"],
             "stdin": "https://jtouley.substack.com"},
            {"args": ["secret", "set", "SUBSTACK_COOKIES", "--repo", "jtouley/my-blog"],
             "stdin": f"substack.sid={FAKE_COOKIE}"},
        ])
        self.assertIn("expires on 2027-03-25", printed)
        self.assertIn("paste it into the address bar", printed)

    def test_waits_while_the_cookie_is_not_signed_in(self):
        code, printed, _ = self.run_script(FakeBrowser(replies=(401, 403, 200)))
        self.assertEqual(code, 0, printed)

    def test_cookie_without_an_expiry_date(self):
        _, printed, _ = self.run_script(FakeBrowser(expires=-1))
        self.assertIn("no expiry date", printed)

    def test_wrong_account_saves_nothing(self):
        for users in (
            [{"role": "admin", "publication": {"subdomain": "another"}}],
            [{"role": "contributor", "publication": {"subdomain": "jtouley"}}],
            [{"role": "admin", "publication": None}],
            None,
        ):
            with self.subTest(users=users):
                code, printed, calls = self.run_script(
                    FakeBrowser(profile={"handle": "second", "publicationUsers": users}))
                self.assertEqual(code, 1)
                self.assertIn("Wrong account: you signed in as 'second'", printed)
                self.assert_nothing_saved(calls)

    def test_timeout(self):
        for browser, message in ((FakeBrowser(cookie=False), "No sign-in after 10 minutes"),
                                 (FakeBrowser(replies=(403,)), "still answered 403")):
            with self.subTest(message=message):
                code, printed, calls = self.run_script(browser)
                self.assertEqual(code, 1)
                self.assertIn(message, printed)
                self.assert_nothing_saved(calls)

    def test_closed_window(self):
        browser = FakeBrowser(closed=True)
        code, printed, calls = self.run_script(browser)
        self.assertEqual(code, 1)
        self.assertIn("window was closed", printed)
        self.assert_nothing_saved(calls)

    def test_errors_that_quote_the_cookie_are_not_shown(self):
        for error in (BrowserError(f"cookie: substack.sid={FAKE_COOKIE}"), RuntimeError(FAKE_COOKIE)):
            with self.subTest(error=type(error).__name__):
                code, printed, calls = self.run_script(FakeBrowser(error=error))
                self.assertEqual(code, 1)
                self.assertIn(type(error).__name__, printed)
                self.assert_nothing_saved(calls)

    def test_gh_missing_stops_before_the_browser(self):
        browser = FakeBrowser()
        code, printed, _ = self.run_script(browser, path=str(self.folder / "empty"))
        self.assertEqual(code, 1)
        self.assertIn("isn't installed", printed)
        self.assertFalse(browser.launched)

    def test_gh_not_ready_stops_before_the_browser(self):
        for command, message in (("auth status", "isn't signed in"), ("secret list", "can't read the list")):
            with self.subTest(command=command):
                browser = FakeBrowser()
                code, printed, _ = self.run_script(browser, fail=command)
                self.assertEqual(code, 1)
                self.assertIn(message, printed)
                self.assertFalse(browser.launched)

    def test_gh_failing_to_save_hides_the_cookie(self):
        code, printed, _ = self.run_script(FakeBrowser(), fail="secret set SUBSTACK_COOKIES")
        self.assertEqual(code, 1)
        self.assertIn("gh couldn't set SUBSTACK_COOKIES: gh failed near [hidden]", printed)


def folder_path(folder: Path) -> str:
    return f"{folder}{os.pathsep}{os.environ['PATH']}"


if __name__ == "__main__":
    unittest.main()
