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
    def test_served_html_carries_one_text_per_element(self):
        # The page opens as the resident: the HTML holds the resident's words only, the agent's wait in data-agent.
        # Two persona texts side by side made extractors read both glued ("É este o seu ponto? É este o seu ponto
        # de partida?"), so no element carries data-for="resident" any more.
        tags = parsed().tags
        swapped = [a for t, a in tags if "data-agent" in a]
        self.assertGreaterEqual(len(swapped), 7)
        for a in swapped:
            self.assertTrue(a["data-agent"].strip(), a)
            self.assertNotIn("hidden", a)
        only = [a for t, a in tags if "data-for" in a]
        for a in only:   # elements of one persona only, such as #listBtn
            self.assertEqual(a["data-for"], "agent", a)
            self.assertIn("hidden", a)
            self.assertEqual(a.get("aria-hidden"), "true", a)
        for tag in ("h1", "h2", "button", "li"):
            for m in re.finditer(rf"<{tag}\b[^>]*>(.*?)</{tag}>", HTML, re.S):
                self.assertNotIn("data-for=", m.group(1), m.group(0)[:120])

    def test_app_swaps_text_with_the_persona(self):
        self.assertIn("function syncPersonaText()", APP)
        self.assertRegex(APP, r"app\.setAttribute\('data-persona', p\);\s*syncPersonaText\(\);")
        self.assertIn("$$('[data-agent]').forEach(personaText)", APP)
        self.assertIn("getAttribute('data-agent')", APP)
        self.assertIn("el.setAttribute('aria-hidden', 'true')", APP)
        self.assertNotIn('[data-for="resident"]', APP)


class Headings(unittest.TestCase):
    def test_no_heading_is_empty_in_the_served_html(self):
        heads = re.findall(r"<(h[1-6])\b[^>]*>(.*?)</\1>", HTML, re.S)
        self.assertGreater(len(heads), 5)
        for tag, inner in heads:
            self.assertTrue(re.sub(r"<[^>]+>", "", inner).strip(), (tag, inner))

    def test_result_heading_default_is_the_example_count(self):
        d = example()
        side = d["image"]["side_m"]
        kept = sum(1 for s in d["sites"] if math.hypot(s["x"] - .5, s["y"] - .5) * side <= 500)
        m = re.search(r'id="h-result"[^>]*>([^<]+)</h2>', HTML)
        self.assertEqual(m.group(1), f"{kept} lugares para checar")

    def test_every_labelledby_points_at_an_element(self):
        # The bottom sheet's title comes with its content (openSheet); the sheet is hidden until then
        ids = {a["id"] for t, a in parsed().tags if "id" in a} | {"sheetTitle"}
        for t, a in parsed().tags:
            for ref in a.get("aria-labelledby", "").split():
                self.assertIn(ref, ids, a)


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
        button = re.search(r'id="tryExample"[^>]*>(.*?)</button>', HTML, re.S).group(1)
        self.assertIn(f"{d['place']['name']}, BH · {len(kept)} lugares", re.sub(r"<[^>]+>", "", button))

    def test_example_carries_its_build_date(self):
        # api/build_example.py writes it; while the example is open the demo names both of its dates,
        # "Exemplo de Venda Nova, BH · varredura de <built> · imagem de <image date>"
        self.assertRegex(example().get("built", ""), r"^\d{4}-\d\d-\d\d$")
        self.assertIn('"built": datetime.date.today().isoformat()',
                      (ROOT / "api" / "build_example.py").read_text(encoding="utf-8"))
        self.assertIn("'varredura de ' + fmtDate(b)", APP)
        self.assertIn("' · imagem de '", APP)
        self.assertNotIn("salvo em", APP)
        self.assertGreaterEqual(HTML.count("data-ex-label"), 2)              # result and deck

    def test_detector_numbers_on_the_first_screen_match_the_questions(self):
        first = re.search(r'id="entryEval">(.*?)</p>', HTML, re.S).group(1)
        self.assertEqual(HTML.count(first), 2)                                # the same words under "Perguntas"


class StartScreen(unittest.TestCase):
    def test_header_links_to_the_landing_page_at_root(self):
        tags = parsed().tags
        brand = next(a for t, a in tags if a.get("id") == "homeLink")
        about = next(a for t, a in tags if a.get("class") == "about-link")
        self.assertEqual(brand["href"], "/")
        self.assertEqual(about["href"], "/")
        self.assertNotIn("'../landing/index.html#cta'", APP)

    def test_hero_comes_before_the_map_in_the_markup(self):
        # Text extractors and screen readers read the start screen first, not the map's labels and buttons
        self.assertLess(HTML.index('id="h-entry"'), HTML.index('id="map"'))
        self.assertLess(HTML.index('<main class="screens">'), HTML.index('class="map" id="map"'))

    def test_one_primary_action(self):
        group = re.search(r'<div class="entry-analyse" role="group" aria-labelledby="h-analyse">(.*?)\n          </div>',
                          HTML, re.S).group(1)
        for i in ('id="useLoc"', 'id="addrInput"', 'id="pickMap"'):
            self.assertIn(i, group)
        self.assertNotIn('id="tryExample"', group)
        self.assertIn("app web gratuito", HTML.lower())

    def test_dialogs_are_not_headings(self):
        for t in ("lowResTitle", "crashNoteTitle", "locNoteTitle"):
            self.assertRegex(HTML, rf'<p class="lowres-title" id="{t}">')
            self.assertIn(f'aria-labelledby="{t}"', HTML)


class Escaping(unittest.TestCase):
    def test_one_helper_escapes_quotes_too(self):
        self.assertIn("function h(parts)", APP)
        self.assertIn('"\'": \'&#39;\'', APP)
        self.assertEqual(APP.count("function esc("), 1)

    def test_no_dead_name_branch(self):
        self.assertNotIn("s.name", APP)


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
