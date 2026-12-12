"""The demo's start page: what crawlers and screen readers read, and the bundled example's numbers on it.

Run with the rest: .venv/bin/python -m unittest discover -s tests -t .
Reads demo/index.html, demo/app.js, demo/shared/ and api/server.py as text; no server, no network.
"""
import json
import math
import re
import unittest
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo"
HTML = (DEMO / "index.html").read_text(encoding="utf-8")
APP = (DEMO / "app.js").read_text(encoding="utf-8")
# demo/app.js, groupOf: these kinds are one group, "Lugares listados"
POINT_KINDS = {"tyres", "scrap_yard", "recycling", "cemetery", "landfill", "construction", "brownfield", "car_repair"}


def example():
    s = (DEMO / "shared" / "data.js").read_text(encoding="utf-8")
    return json.loads(s[s.index("=") + 1:s.rindex(";")])


class Tags(HTMLParser):
    """Start tags with their attributes, in order, and the text of each <summary>."""

    def __init__(self):
        super().__init__()
        self.tags, self.summaries, self._in_summary = [], [], False

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag == "summary":
            self._in_summary = True
            self.summaries.append("")

    def handle_endtag(self, tag):
        if tag == "summary":
            self._in_summary = False

    def handle_data(self, data):
        if self._in_summary:
            self.summaries[-1] += data


def parsed():
    p = Tags()
    p.feed(HTML)
    return p


class PersonaText(unittest.TestCase):
    def test_agent_text_hidden_in_the_served_html(self):
        # The page opens as the resident: the agent's words carry `hidden`, so text extractors skip them
        tags = [a for t, a in parsed().tags if "data-for" in a]
        self.assertGreater(len(tags), 6)
        for a in tags:
            self.assertEqual("hidden" in a, a["data-for"] == "agent", a)

    def test_app_toggles_hidden_with_the_persona(self):
        self.assertIn("function syncPersonaText()", APP)
        self.assertRegex(APP, r"app\.setAttribute\('data-persona', p\);\s*syncPersonaText\(\);")


class ExampleCaption(unittest.TestCase):
    def test_counts_match_the_bundled_example(self):
        d = example()
        side = d["image"]["side_m"]
        # demo/app.js, setData: the example keeps the places within 500 m of its centre
        kept = [s for s in d["sites"] if math.hypot(s["x"] - .5, s["y"] - .5) * side <= 500]
        groups = Counter("strategic" if s["kind"] in POINT_KINDS else "tank" if s["kind"] in ("water_tank", "tank")
                         else s["kind"] for s in kept)
        m = re.search(r'id="exampleNote">(.*?)</p>', HTML, re.S)
        self.assertIsNotNone(m)
        note = re.sub(r"<[^>]+>", "", m.group(1))
        self.assertIn(f"{len(kept)} lugares para checar", note)
        self.assertIn(f"{groups['pool']} piscinas", note)
        self.assertIn(f"{groups['tank']} caixas-d'água", note)
        self.assertIn(f"{groups['strategic']} oficinas", note)
        self.assertEqual(len(kept), sum(groups.values()))
        self.assertIn(d["place"]["name"], note)
        self.assertIn(d["image"]["date_label"], note)
        self.assertIn("Esri", note)
        llms = (ROOT / "site" / "llms.txt").read_text(encoding="utf-8")   # says the same for crawlers
        self.assertIn(f"{len(kept)} lugares para checar: {groups['pool']} piscinas", llms)


class Faq(unittest.TestCase):
    def test_json_ld_parses_and_mirrors_the_visible_questions(self):
        blocks = [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', HTML, re.S)]
        faq = [b for b in blocks if b.get("@type") == "FAQPage"]
        self.assertEqual(len(faq), 1)
        names = [q["name"] for q in faq[0]["mainEntity"]]
        self.assertEqual(names, [s.strip() for s in parsed().summaries])
        self.assertTrue(3 <= len(names) <= 4)

    def test_no_focus_claims(self):
        # A detected object is a place to check, never a "foco" (AGENTS.md, Claims and copy)
        self.assertNotRegex(HTML.lower(), r"\bfocos?\b")


class Weight(unittest.TestCase):
    def test_example_has_a_smaller_copy_for_phones(self):
        big = cv2.imread(str(DEMO / "shared" / "aerial.jpg"))
        small = cv2.imread(str(DEMO / "shared" / "aerial-2k.jpg"))
        self.assertIsNotNone(small)
        self.assertEqual(small.shape[0], small.shape[1])                      # square: pins keep their x, y
        self.assertLess(small.shape[0], big.shape[0])
        self.assertLess((DEMO / "shared" / "aerial-2k.jpg").stat().st_size,
                        (DEMO / "shared" / "aerial.jpg").stat().st_size)
        self.assertNotIn("base !== 'shared/'", APP)                          # the example uses it too

    def test_map_tiles_wait_for_the_start_screen_to_close(self):
        self.assertRegex(APP, r"if \(!mapLive\) \{ if \(S\.screen === 'entry'\) return; mapLive = true; \}")

    def test_preconnect_to_esri(self):
        links = [a for t, a in parsed().tags if t == "link" and a.get("rel") == "preconnect"]
        self.assertIn("https://server.arcgisonline.com", [a["href"] for a in links])


class SavedScanVersion(unittest.TestCase):
    def test_page_and_server_agree_on_the_scan_version(self):
        # A saved scan whose version differs is ignored on reload: the two numbers must move together
        server = (ROOT / "api" / "server.py").read_text(encoding="utf-8")
        data_v = re.search(r"^DATA_V = (\d+)", server, re.M).group(1)
        scan_v = re.search(r"var SCAN_V = (\d+);", APP).group(1)
        self.assertEqual(scan_v, data_v)


if __name__ == "__main__":
    unittest.main()
