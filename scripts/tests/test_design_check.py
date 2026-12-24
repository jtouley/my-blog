"""Tests for scripts/design_check.js: one small page per rule that must fire it and nothing else, and clean pages. Then whole
sites: one with everything around the posts broken, and a build with future posts, as a pull request sees it.

    python3 -m unittest discover -s scripts/tests

Needs node with the playwright and axe-core packages (NODE_PATH). Without them the tests are skipped, except in CI.
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
CHECK = SCRIPTS / "design_check.js"

LIVE = "https://jtouley.github.io/my-blog/"  # url and baseurl in _config.yml
CSS = """
*{box-sizing:border-box} body{margin:0;background:#fff;color:#000;font:17px/1.5 Newsreader,serif}
main,header,footer{padding:0 20px} header{border-bottom:1px solid #000} footer{border-top:1px solid #000}
h1,h2,h3{font-family:Archivo,sans-serif} a{color:inherit} input,button{font:inherit} .side{color:#595959} code,.ledger{font-family:ui-monospace,monospace}
i{display:inline-block;width:3px;height:16px;background:#000} .count .open,.tally .open{background:#8a4b1d} table{border-collapse:collapse} td{border-top:1px solid #dcdcdc}
.printed strong{display:block;font-size:80px} .printed p+p strong,.refused{color:#8a4b1d} .prose img{max-width:100%}
@media (prefers-color-scheme:dark){body{background:#1a1a1a;color:#ededed} .side{color:#a8a8a8} i{background:#ededed} .count .open,.tally .open{background:#e0a46e} .printed p+p strong,.refused{color:#e0a46e}}
@media (forced-colors:active){i{forced-color-adjust:none;background:CanvasText} .count .open,.tally .open{background:LinkText}}
"""

TALLY = '<figure class="count"><p>1 failed</p><div class="tally" aria-hidden="true"><i class="open"></i><i></i></div></figure>'
LEDGER = ('<figure class="count"><div class="ledger"><p class="refused">ERROR: append-only</p>'
          "<table><tr><td>1</td><td>approved</td></tr></table></div></figure>")
PRINTED = '<figure class="count"><div class="printed"><p><strong>147</strong>in 2025</p><p><strong>217</strong>in 2026</p></div></figure>'
CARDS = '<div class="c"><p>One short card with a line of words in it.</p></div>'

# page: (rule, extra CSS, page body). Everything else on the page is the clean base, so only the rule may fire.
PAGES = {
    # breakage
    "overflow": ("overflow", "", '<div style="width:2000px">Wide</div>'),
    "script-error": ("script-error", "", "<script>null.x</script>"),
    "missing-asset": ("missing-asset", "", '<p>Text</p><img src="gone.png" alt="A chart">'),
    "image-alt": ("image-alt", "", '<p>Text</p><img src="dot.png" alt="">'),
    "console": ("script-error", "", "<script>console.error('It broke')</script>"),
    "cut-off": ("cut-off", ".cut{overflow:hidden}", '<div class="cut"><table style="width:2000px"><tr><td>Wide</td></tr></table></div>'),
    "sections": ("sections", ".toc a{display:none}", '<details class="toc"><summary>Sections</summary><a href="#end">End</a></details><h2 id="end">End</h2>'),
    "focus": ("focus", ".mute:focus{outline:none}", '<p><a class="mute" href="#main">A link</a></p>'),
    "theme": ("theme", "@media (prefers-color-scheme:dark){body{background:#fff;color:#000} .side{color:#595959}}", ""),
    "video": ("video", "", '<video src="dot.png" aria-label="A demo" muted></video>'),
    "link-base": ("link-base", "", '<p>See <a href="/top-0.html">the post</a></p>'),
    "link-missing": ("link-missing", "", '<p>See <a href="/my-blog/gone.html">the post</a></p>'),
    "link-full": ("link-missing", "", f'<p>See <a href="{LIVE}gone.html">the post</a></p>'),
    "link-fragment": ("link-fragment", "", '<p>See <a href="/my-blog/top-0.html#gone">the part</a></p>'),
    "axe": ("axe", ".pale{color:#ccc} @media (prefers-color-scheme:dark){.pale{color:#333}}", '<p class="pale">Too pale to read</p>'),
    # tells
    "tinted-paper": ("tinted-paper", "@media (prefers-color-scheme:light){body{background:#f6f5f2}}", ""),
    "tinted-black": ("tinted-black", "@media (prefers-color-scheme:dark){body{background:#14110f}}", ""),
    "near-black": ("tinted-black", "@media (prefers-color-scheme:light){body{color:#111}}", ""),
    "accent-link": ("accent-not-evidence", ".prose a{color:#8a4b1d} @media (prefers-color-scheme:dark){.prose a{color:#e0a46e}}", '<p>See <a href="#main">the figures</a></p>'),
    "eyebrow": ("eyebrow", ".up{text-transform:uppercase;letter-spacing:.1em}", '<p class="up">Case study</p><h2>What failed</h2>'),
    "eyebrow-typed": ("eyebrow", "", "<p>CASE STUDY</p><h2>What failed</h2>"),
    "middle-dot": ("middle-dot", "", "<p>Dec 22 · 6 min read</p>"),
    "middle-dot-css": ("middle-dot", '.min::before{content:"·"}', '<p>Dec 22 <span class="min">6 min</span></p>'),
    "arrow-link": ("arrow-link", "", '<p><a href="#main">Read more →</a></p>'),
    "arrow-link-css": ("arrow-link", '.more::after{content:" →"}', '<p><a class="more" href="#main">Read more</a></p>'),
    "card-shadow": ("card", ".c{border-radius:12px;box-shadow:0 1px 4px rgba(0,0,0,.1);padding:20px}", CARDS),
    "card-row": ("card", ".c{border-radius:12px;border:1px solid #808080;padding:20px}", CARDS * 3),
    "gradient": ("gradient", ".g{background-image:linear-gradient(transparent,rgba(128,128,128,.1))}", '<p class="g">Washed</p>'),
    "side-border": ("side-border", ".s{border-left:4px solid #8a4b1d;padding-left:12px}", '<p class="s">Note</p>'),
    "hairline": ("hairline", ".h{border-top:1px solid #dcdcdc}", '<p class="h">Next</p>'),
    "hairline-typed": ("hairline", "hr{border:0;border-top:1px solid #dcdcdc}", "<p>One</p><hr><p>Two</p>"),
    "emoji-heading": ("emoji-heading", "", "<h2>🎯 The goal</h2>"),
    "numbered-marker": ("numbered-marker", "", "<h2>01 Clarity</h2><p>Text</p><h2>02 Ownership</h2>"),
    "animation": ("animation", "@keyframes up{from{transform:translateY(9px)}} .a{animation:up .2s}", '<p class="a">Hello</p>'),
    "animation-hover": ("animation", ".l{transition:transform .2s}", '<p class="l">One</p><p class="l">Two</p><p class="l">Three</p>'),
    "accented-word": ("accented-word", ".w{font-style:italic}", '<h2>Data you can <span class="w">trust</span></h2>'),
    "font": ("font", ".f{font-family:Inter,sans-serif}", '<p class="f">Generic</p>'),
    "font-role": ("font", "h2{font-family:Newsreader,serif}", "<h2>Serif heading</h2>"),
    "font-mono": ("font", ".m{font-family:ui-monospace,monospace}", '<p class="m">6 min</p>'),
    "big-number": ("big-number", ".n{font-size:72px;line-height:1}", '<p class="n">10x</p>'),
    "layout-shift": ("layout-shift", "", '<div id="late"></div><p style="height:600px">Text</p><script>addEventListener("load",()=>requestAnimationFrame(()=>requestAnimationFrame(()=>late.style.height="400px")))</script>'),
    "cover-image": ("cover-image", "", '<p><img src="dot.png" alt="A robot"></p><p>Text</p>'),
    "forced-colors-mark": ("forced-colors-mark", ".plain{display:block;width:40px;height:9px;background:#808080}", '<figure class="count"><p>1 row</p><span class="plain"></span></figure>'),
}
# page: what to take out of its <head>. Named for the rule that must fire.
HEADS = {"page-title": "Page", "description": "What this is", "canonical": "head-canonical.html", "social-image": LIVE + "dot.png"}
# Things that look like a tell and aren't: evidence in the accent, code, tables, a grey quote, dates and links in ink.
CLEAN = {
    "clean": TALLY + LEDGER,
    "clean-code": ('<p>The change is <code>28.0 → 28.3495</code> and <code>A · B</code>, from an API that returns JSON.</p>'
                   '<blockquote style="border-left:1px solid #808080">Quoted</blockquote><h2>What <code>ruff</code> found in 2026</h2>'
                   '<p>One <a href="#main">link</a>, <a href="/my-blog/top-0.html#main">a part</a>, <a href="https://jtouley.github.io/other/">another project</a>.</p>'
                   '<div style="overflow-x:auto" tabindex="0"><table style="width:2000px"><tr><td>Wide</td></tr></table></div>'
                   '<details class="toc"><summary>Sections</summary><a href="#end">End</a></details><h2 id="end">End</h2>'),
}
CREAM = """body{background:#f4f1ea;color:#1b1714;font-family:Newsreader,serif} h1,h2{font-family:Newsreader,serif}
.prose a,.up{color:#d97757} .up{text-transform:uppercase;letter-spacing:.12em;font-size:12px} .row{border-top:1px solid #dcd6cc}"""
CREAM_BODY = '<p class="up">Field notes</p><h2>The <em>quiet</em> pipeline</h2><p class="row">See <a href="#main">the notes →</a></p>'
DOT = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010804000000b51c0c020000000b4944415478da6364f80f00010501012718e3660000000049454e44ae426082")


FORM = ('<form class="signup" action="https://buttondown.com/api/emails/embed-subscribe/jtouley" method="post"><label for="email">Email</label>'
        '<input id="email" type="email" name="email" required><button type="submit">Subscribe</button></form>')
MENU = '<nav aria-label="Main"><a href="/my-blog/">Posts</a> <a href="/my-blog/about/">About</a></nav>'
FEED = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>One</title><link href="{link}"/><published>2026-01-01T00:00:00Z</published>'
        '<content type="html">{content}</content></entry></feed>')
GOOD_FEED = FEED.format(link=LIVE + "top-0.html", content='&lt;a href="https://example.com"&gt;Out&lt;/a&gt;')


def page(css, main):
    """{address} is filled in when the page is written."""
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Page</title><meta name="description" content="What this is">'
            f'<link rel="canonical" href="{LIVE}{{address}}"><meta property="og:image" content="{LIVE}dot.png">'
            f'<meta name="viewport" content="width=device-width"><style>{CSS}{css}</style></head><body><a class="skip" href="#main">Skip</a>'
            f'<header>{MENU}</header><main id="main" tabindex="-1">{main}</main><footer>{FORM}</footer></body></html>')


def post(css, body):
    return page(css, f'<article class="post"><h1 class="title">A post</h1><div class="prose">{body}</div></article>')


def home(pictures, older=()):
    tops = "".join(f'<article class="entry"><h2><a href="top-{i}.html">Post {i}</a></h2>{p}</article>' for i, p in enumerate(pictures))
    rest = "".join(f'<li><a href="{name}.html">{name}</a></li>' for name in older)
    return page("", f'<h1>Notes</h1>{tops}<ul class="old">{rest}</ul>')


def has_packages():
    probe = "require('playwright');require('axe-core')"
    return bool(shutil.which("node")) and subprocess.run(["node", "-e", probe], cwd=SCRIPTS, capture_output=True).returncode == 0


@unittest.skipUnless(os.environ.get("CI") or has_packages(), "needs node with playwright and axe-core")
class DesignCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        posts = {name: post(css, body) for name, (_, css, body) in PAGES.items()}
        posts |= {name: post("", body) for name, body in CLEAN.items()}
        posts |= {"head-" + name: post("", "<p>Text</p>").replace("{address}", f"head-{name}.html").replace(gone, "") for name, gone in HEADS.items()}
        posts["cream"] = post(CREAM, CREAM_BODY)
        cls.run_, cls.findings = cls.check("all", home([TALLY, LEDGER, PRINTED], posts), posts, "--all")

    @classmethod
    def site(cls, name, index, posts, feed=GOOD_FEED):
        site = Path(cls.folder.name, name)
        site.mkdir()
        (site / "dot.png").write_bytes(DOT)
        (site / "feed.xml").write_text(feed, encoding="utf-8")
        extra = {"404": page("", '<h1>Not here</h1><p><a href="/my-blog/">All posts</a></p>'), "about/index": page("", "<h1>About</h1>")}
        tops = {f"top-{i}": post("", "<p>Text</p>") for i in range(3)}
        for stem, html in {"index": index, **extra, **tops, **posts}.items():
            if html is None:
                continue
            address = f"{stem}.html".removesuffix("index.html")
            html = html.replace("{address}", address).replace(f'href="/my-blog/{address}">', f'href="/my-blog/{address}" aria-current="page">')
            (site / f"{stem}.html").parent.mkdir(parents=True, exist_ok=True)
            (site / f"{stem}.html").write_text(html, encoding="utf-8")
        return site

    @classmethod
    def check(cls, name, index, posts, *args, changed=None, **site):
        """changed: what a pull request touched, and the text of each file, or None for a deleted one."""
        out = Path(cls.folder.name, name + "-out")
        repo = Path(cls.folder.name, name + "-repo")
        repo.mkdir()
        if changed is not None:
            for path, text in changed.items():
                if text is not None:
                    (repo / path).parent.mkdir(parents=True, exist_ok=True)
                    (repo / path).write_text(text, encoding="utf-8")
            (repo / "changed").write_text("".join(path + "\0" for path in changed), encoding="utf-8")
            args = (*args, "--changed", "changed")
        run = subprocess.run(["node", CHECK, cls.site(name, index, posts, **site), *args, "--out", out], cwd=repo, capture_output=True, text=True, timeout=300)
        if run.returncode not in (0, 1):
            raise AssertionError(run.stderr)
        return run, json.loads((out / "findings.json").read_text(encoding="utf-8"))

    def fired(self, stem):
        name = "home" if stem == "home" else stem + ".html"
        return {f["rule"] for f in self.findings if name in f["pages"] and "excepted" not in f}

    def test_each_page_fires_its_rule_and_no_other(self):
        for name, (rule, _, _) in PAGES.items():
            with self.subTest(name):
                # A coloured side border is colour on something that isn't evidence, too. A missing picture is a dead address.
                also = {"side-border": {"accent-not-evidence"}, "missing-asset": {"link-missing"}}.get(name, set())
                self.assertEqual(self.fired(name), {rule} | also)
        for rule in HEADS:
            with self.subTest(rule):
                self.assertEqual(self.fired("head-" + rule), {rule} | ({"axe"} if rule == "page-title" else set()))

    def test_clean_pages_fire_nothing(self):
        for name in (*CLEAN, "home", "top-0"):
            with self.subTest(name):
                self.assertEqual(self.fired(name), set())

    def test_the_cream_and_terracotta_look(self):
        self.assertLessEqual({"tinted-paper", "tinted-black", "accent-not-evidence", "eyebrow", "hairline", "accented-word", "arrow-link", "font"}, self.fired("cream"))

    def test_only_breakage_is_an_error(self):
        self.assertEqual({f["rule"] for f in self.findings if f["level"] == "error" and "cream.html" not in f["pages"]},
                         {"overflow", "script-error", "missing-asset", "image-alt", "axe", "link-base", "link-missing", "link-fragment",
                          "cut-off", "sections", "focus", "theme", "video", "page-title", "description", "canonical"})
        self.assertEqual(self.run_.returncode, 1)

    def test_a_posts_own_text_is_kept_apart_from_the_stylesheet(self):
        group = {name: {f["group"] for f in self.findings if f["pages"] == [name + ".html"]} for name in PAGES}
        for name in ("emoji-heading", "numbered-marker", "cover-image", "hairline-typed", "eyebrow-typed"):
            self.assertEqual(group[name], {"post"}, name)
        for name in ("hairline", "gradient", "card-shadow", "eyebrow", "middle-dot-css"):
            self.assertEqual(group[name], {"site"}, name)

    def test_the_two_figures_are_accepted_with_a_reason(self):
        self.assertTrue(any(f["rule"] == "big-number" and f.get("excepted") for f in self.findings))
        self.assertIn("## Accepted on purpose\n\n- **big-number**", self.run_.stdout)

    def test_top_posts_need_a_picture_each_of_its_own_kind(self):
        run, findings = self.check("pictures", home([TALLY, TALLY, ""]), {})
        self.assertEqual({(f["level"], f["rule"]) for f in findings}, {("warning", "same-picture"), ("error", "no-picture")})
        self.assertEqual(run.returncode, 1)

    def test_warnings_alone_pass_and_a_named_post_is_added(self):
        run, findings = self.check("named", home([TALLY, LEDGER, PRINTED], ["emoji", "other"]),
                                   {"emoji": post("", "<h2>🎯 Goal</h2>"), "other": post("", "<h2>🎯 Goal</h2>")}, "_posts/2025-01-02-emoji.md")
        self.assertEqual([f["pages"] for f in findings if f["rule"] == "emoji-heading"], [["emoji.html"]])
        self.assertEqual(run.returncode, 0)

    def test_a_link_error_names_the_page_the_link_and_the_fix(self):
        found = next(f for f in self.findings if f["rule"] == "link-base")
        self.assertEqual((found["pages"], found["selector"]), (["link-base.html"], "/top-0.html"))
        self.assertIn("Write {{ site.baseurl }}/top-0.html", found["value"])

    def test_everything_around_the_posts_broken(self):
        index = (home([TALLY, LEDGER, PRINTED]).replace("/my-blog/about/", "/my-blog/abuot/").replace("embed-subscribe/jtouley", "embed-subscribe/someone")
                 .replace('type="email" name="email" required', 'type="email" name="mail"').replace('id="main"', 'id="mian"'))
        run, findings = self.check("around", index, {"404": None}, feed=FEED.format(link="/my-blog/top-0.html", content='&lt;a href="/my-blog/"&gt;Home&lt;/a&gt;'))
        said = {(f["rule"], f["value"][:22]) for f in findings if f["level"] == "error"}
        for one in (("navigation", "Answers 404"), ("signup", "Sends to post https://"), ("signup", "Needs a required email"), ("skip-link", "Doesn't move focus to t"[:22]),
                    ("not-found", "Doesn't show this site"), ("feed", '"One" links to /my-blo'), ("feed", '"One" has a link that '), ("link-missing", "Nothing in this build ")):
            self.assertIn(one, said)
        self.assertEqual(run.returncode, 1)

    def test_a_feed_that_does_not_parse_and_a_heavy_page(self):
        heavy = post("", '<p>Text</p><img src="big.svg" alt="A map">')
        site = {"big": None, "heavy": heavy}
        feed = "<feed><entry></feed>"
        with unittest.mock.patch.object(type(self), "site", classmethod(lambda cls, *a, _site=type(self).site, **k: self.with_big_file(_site(*a, **k)))):
            run, findings = self.check("heavy", home([TALLY, LEDGER, PRINTED], ["heavy"]), site, "heavy", feed=feed)
        self.assertEqual({(f["level"], f["rule"]) for f in findings if "excepted" not in f}, {("error", "feed"), ("warning", "page-weight")})
        self.assertIn("Not valid XML", run.stdout)

    @staticmethod
    def with_big_file(site):
        (site / "big.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><!--' + "x" * 1_700_000 + "--></svg>", encoding="utf-8")
        return site

    def test_a_pull_request_answers_for_the_future_posts_it_changes(self):
        wide, early, late = "data/2099/03/01/wide", "data/2099/01/14/early", "data/2099/01/21/late"
        posts = {wide: post("", '<div style="width:2000px">Wide</div>'), late: post("", "<p>Text</p>"),
                 early: post("", f'<p><a href="/my-blog/{late}.html">Later</a></p>'), "data/2099/02/02/old-trouble": post("", '<div style="width:2000px">Wide</div>')}
        # The homepage has no pictures, one post was deleted and one is held back: none of them is this check's business.
        run, findings = self.check("future", home(["", "", ""], posts), posts, "--only", changed={
            "_posts/2099-03-01-wide.md": "Text", "_posts/2099-01-02-deleted.md": None, "_posts/2099-01-03-held.md": "---\npublished: false\n---\nText"})
        self.assertEqual({(f["rule"], *f["pages"]) for f in findings if f["level"] == "error"}, {("overflow", wide + ".html"), ("link-ahead", early + ".html")})
        self.assertIn("Goes live 2099-01-21, after this post (2099-01-14)", run.stdout)
        self.assertEqual(run.returncode, 1)

    def test_no_changed_posts_passes_without_opening_a_page(self):
        run, _ = self.check("none", home(["", "", ""]), {}, "--only", changed={"README.md": "Text", "_posts/2099-01-02-deleted.md": None})
        self.assertIn("0 pages, 0 views", run.stdout)
        self.assertEqual(run.returncode, 0)

    def test_a_changed_post_that_jekyll_leaves_out_is_named(self):
        with self.assertRaisesRegex(AssertionError, "Jekyll left out _posts/2099-01-02-lost.md"):
            self.check("lost", home(["", "", ""]), {}, "--only", changed={"_posts/2099-01-02-lost.md": "Text"})

    def test_trouble_a_pull_request_did_not_cause_is_shown_and_does_not_fail_it(self):
        index = home([TALLY, LEDGER, ""]).replace("<h1>Notes</h1>", '<h1>Notes</h1><div style="width:2000px">Wide</div>')
        for name, path, code, elsewhere in (("text", "README.md", 0, {"overflow", "no-picture"}), ("style", "assets/site.css", 1, {"no-picture"}), ("layout", "_layouts/home.html", 1, set())):
            with self.subTest(name):
                run, findings = self.check(name, index, {}, changed={path: "Text"})
                self.assertEqual({f["rule"] for f in findings if f.get("elsewhere")}, elsewhere)
                self.assertEqual("## Broken, but not by this pull request" in run.stdout, bool(elsewhere))
                self.assertEqual(run.returncode, code)

    def test_a_folder_that_is_not_a_site_cannot_be_checked(self):
        run = subprocess.run(["node", CHECK, SCRIPTS], capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 2)
        self.assertIn("Build the site first", run.stderr)


if __name__ == "__main__":
    unittest.main()
