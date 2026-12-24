"""Tests for how scripts/substack_sync.py turns a post's links into addresses. Nothing reaches Substack.

    python3 -m unittest discover -s scripts/tests
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import substack_sync as sync

CONFIG = {"url": "https://example.com", "baseurl": "/blog", "permalink": "/:categories/:year/:month/:day/:title.html"}
POST = "https://example.com/blog/data/2027/01/14/hooks.html"


class Links(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        (root / "_posts").mkdir()
        (root / "_posts" / "2027-01-14-hooks.md").write_text("---\ncategories: data\n---\nText\n", encoding="utf-8")
        patch = mock.patch.object(sync, "ROOT", root)
        patch.start()
        self.addCleanup(patch.stop)

    def link(self, target):
        return sync.rewrite_links(f"See [the post]({target}).", CONFIG)

    def test_a_post_link_is_one_full_address_however_it_is_written(self):
        for prefix in ("{{ site.baseurl }}", "{{site.baseurl}}", "{{ site.url }}{{ site.baseurl }}", ""):
            with self.subTest(prefix):
                self.assertEqual(self.link(prefix + "{% post_url 2027-01-14-hooks %}"), f"See [the post]({POST}).")

    def test_a_link_to_part_of_a_post_keeps_the_part(self):
        self.assertEqual(self.link("{{ site.baseurl }}{% post_url 2027-01-14-hooks %}#why"), f"See [the post]({POST}#why).")

    def test_the_base_path_before_a_file_still_works(self):
        self.assertEqual(self.link("{{ site.baseurl }}/assets/a.png"), "See [the post](https://example.com/blog/assets/a.png).")

    def test_a_post_that_does_not_exist_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "matches no post"):
            self.link("{{ site.baseurl }}{% post_url 2027-01-15-gone %}")


if __name__ == "__main__":
    unittest.main()
