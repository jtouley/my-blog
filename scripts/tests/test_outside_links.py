"""Tests for scripts/outside_links.py, against two small servers here. Nothing leaves the machine.

    python3 -m unittest discover -s scripts/tests
"""

import contextlib
import http.server
import io
import os
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import outside_links


def serve(test, answer):
    """answer(method, path) gives a status and a body. Returns the address and the list of requests."""
    asked = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append((self.command, self.path))
            status, body = answer(self.command, self.path)
            self.send_response(status)
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body.encode())

        do_HEAD = do_GET

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)
    return f"http://127.0.0.1:{server.server_port}", asked


class OutsideLinks(unittest.TestCase):
    def test_only_dead_links_are_reported_and_nothing_fails(self):
        codes = {"/fine": 200, "/gone": 404, "/refuses": 403, "/busy": 429, "/down": 503}
        out, asked = serve(self, lambda method, path: (405 if method == "HEAD" else 200, "") if path == "/no-head" else (codes[path], ""))
        links = "".join(f'<a href="{out}{path}">x</a>' for path in [*codes, "/no-head", "/gone"])
        form = f'<form action="{out}/subscribe" method="post"></form>'
        site, _ = serve(self, lambda method, path: (200, links + form if path == "/blog/post.html" else '<a href="/blog/post.html">Post</a>'))
        printed = io.StringIO()
        with mock.patch.object(outside_links, "PAUSE", 0), mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "", "no_proxy": "127.0.0.1"}), contextlib.redirect_stdout(printed):
            self.assertIsNone(outside_links.main(site + "/blog/"))
        warnings = [line for line in printed.getvalue().splitlines() if line.startswith("warning")]
        self.assertEqual(warnings, [f"warning: {out}/gone answers 404. Linked from {site}/blog/post.html"])
        self.assertIn("2 pages, 6 links to other sites, 1 dead", printed.getvalue())
        self.assertEqual({method for method, _ in asked}, {"HEAD", "GET"})
        self.assertNotIn("/subscribe", [path for _, path in asked])

    def test_a_host_that_does_not_answer_is_dead(self):
        with mock.patch.dict(os.environ, {"no_proxy": "127.0.0.1"}):
            self.assertIn("doesn't answer", outside_links.trouble("http://127.0.0.1:1/"))


if __name__ == "__main__":
    unittest.main()
