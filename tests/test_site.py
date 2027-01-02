"""Keeps site/ in step with the plugins, and free of third-party requests.

Run: python3 -m unittest discover tests
"""

import json
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
PAGES = ("index.html", "plugins.html")


class Page(HTMLParser):
    def __init__(self, name):
        super().__init__()
        self.ids, self.links, self.loads, self.copies = [], [], [], []
        self.text = (SITE / name).read_text(encoding="utf-8")
        self.feed(self.text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        if "data-copy" in a:
            self.copies.append(a["data-copy"])
        if tag == "a":
            self.links.append(a["href"])
        elif tag == "link" and not a["href"].startswith("data:"):
            self.loads.append(a["href"])
        self.loads += [a[k] for k in ("src", "srcset") if k in a]


def plugins():
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    for entry in market["plugins"]:
        manifest = ROOT / entry["source"] / ".claude-plugin" / "plugin.json"
        yield entry["name"], json.loads(manifest.read_text(encoding="utf-8"))["version"]


class SiteTest(unittest.TestCase):
    def setUp(self):
        self.pages = {name: Page(name) for name in PAGES}

    def test_plugins_and_versions_match_the_manifests(self):
        text = self.pages["plugins.html"].text
        expected = sorted(plugins())
        panel = re.findall(r'<h2 id="[\w-]+-name">([\w-]+)</h2><span class="v">([\d.]+)</span>', text)
        listed = re.findall(r'<span class="name">([\w-]+)</span> <span class="ver">([\d.]+)</span>', text)
        self.assertEqual(sorted(panel), expected)
        self.assertEqual(sorted(listed), expected)

    def test_home_lists_every_plugin(self):
        links = [h for h in self.pages["index.html"].links if h.startswith("plugins.html#")]
        self.assertEqual(sorted(links), sorted(f"plugins.html#{name}" for name, _ in plugins()))

    def test_local_links_files_and_copy_targets_exist(self):
        for name, page in self.pages.items():
            self.assertEqual(len(page.ids), len(set(page.ids)), f"duplicate id in {name}")
            for target in page.copies:
                self.assertIn(target, page.ids)
            for href in page.links + page.loads:
                if href.startswith("https://"):
                    continue
                path, _, anchor = href.partition("#")
                with self.subTest(page=name, href=href):
                    self.assertFalse(path.startswith("/"), "links must be relative")
                    self.assertTrue((SITE / (path or name)).exists())
                    if anchor:
                        self.assertIn(anchor, self.pages[path or name].ids)

    def test_nothing_loads_from_another_host(self):
        for name, page in self.pages.items():
            self.assertEqual([u for u in page.loads if "//" in u], [], name)
        for css in SITE.glob("*.css"):
            urls = re.findall(r"url\(([^)]+)\)", css.read_text(encoding="utf-8"))
            for url in urls:
                self.assertTrue((SITE / url).exists(), url)


if __name__ == "__main__":
    unittest.main()
