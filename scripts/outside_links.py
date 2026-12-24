#!/usr/bin/env python3
"""Reports links from the published site to other sites that no longer work. Warnings only: it never fails a run.

    python3 scripts/outside_links.py https://jtouley.github.io/my-blog/

Reads the homepage and every page it links on the site, then asks each outside address once, about one a second, with
HEAD, and with GET if HEAD isn't allowed. Only "not found", "gone" and a host that doesn't answer count as dead. Many
sites turn away scripts (401, 403, 429, 999), and a server error is often over by the next day.
"""

import os
import re
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import quote, urldefrag, urljoin

AGENT = "Mozilla/5.0 (compatible; link-check/1.0)"
PAUSE = float(os.getenv("LINK_PAUSE", "1"))


class Links(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.found = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        # The form's address isn't a link, and is never asked for.
        if tag == "a" and dict(attrs).get("href"):
            self.found.append(dict(attrs)["href"])


def ask(url, method="GET"):
    request = urllib.request.Request(quote(url, safe="%/:=&?~#+!$,;'@()*[]"), method=method, headers={"User-Agent": AGENT})
    return urllib.request.urlopen(request, timeout=20)


def trouble(url):
    """Why the link is dead, or None."""
    for method in ("HEAD", "GET"):
        try:
            ask(url, method).close()
            return None
        except urllib.error.HTTPError as err:
            if err.code not in (404, 405, 410, 501):
                return None
            why = f"answers {err.code}"
        except (OSError, ValueError) as err:
            why = f"doesn't answer ({getattr(err, 'reason', err)})"
    return None if why in ("answers 405", "answers 501") else why


def main(site):
    def links(page):
        with ask(page) as answer:
            return [urldefrag(urljoin(page, href)).url for href in Links(answer.read().decode("utf-8", "replace")).found]

    pages = [site, *dict.fromkeys(u for u in links(site) if u.startswith(site) and u != site and re.search(r"(/|\.html)$", u))]
    outside = {}
    for page in pages:
        for url in links(page):
            if url.startswith(("http://", "https://")) and not url.startswith(site):
                outside.setdefault(url, []).append(page)
    dead = 0
    for url, where in outside.items():
        time.sleep(PAUSE)
        why = trouble(url)
        if why:
            dead += 1
            line = re.sub(r"[\r\n%]", " ", f"{url} {why}. Linked from {', '.join(dict.fromkeys(where))}")
            print(f"::warning title=Dead link::{line}" if os.getenv("GITHUB_ACTIONS") else f"warning: {line}")
    print(f"{len(pages)} pages, {len(outside)} links to other sites, {dead} dead")


if __name__ == "__main__":
    main(sys.argv[1])
