"""The landing page (/ = landing/index.html): what crawlers and answer engines read on it, and its numbers.

Run with the rest: .venv/bin/python -m unittest discover -s tests -t .
Reads landing/, demo/index.html and demo/shared/data.js as text; no server, no network.
"""
import html
import json
import math
import re
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "landing" / "index.html").read_text(encoding="utf-8")
APP = (ROOT / "landing" / "app.js").read_text(encoding="utf-8")
DEMO_HTML = (ROOT / "demo" / "index.html").read_text(encoding="utf-8")
# demo/app.js, groupOf: these kinds are one group, "Lugares listados"
POINT_KINDS = {"tyres", "scrap_yard", "recycling", "cemetery", "landfill", "construction", "brownfield", "car_repair"}
MINISTRY = "https://www.gov.br/saude/pt-br/assuntos/saude-de-a-a-z/d/dengue"


def text(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s))).strip()


def faq_ld(page):
    blocks = [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]
    faq = [b for b in blocks if b.get("@type") == "FAQPage"]
    assert len(faq) == 1, len(faq)
    return [(q["name"], q["acceptedAnswer"]["text"]) for q in faq[0]["mainEntity"]]


def example():
    s = (ROOT / "demo" / "shared" / "data.js").read_text(encoding="utf-8")
    d = json.loads(s[s.index("=") + 1:s.rindex(";")])
    # demo/app.js, setData: the example keeps the places within 500 m of its centre
    kept = [x for x in d["sites"] if math.hypot(x["x"] - .5, x["y"] - .5) * d["image"]["side_m"] <= 500]
    return d, kept


def group(kind):
    return "place" if kind in POINT_KINDS else "tank" if kind in ("water_tank", "tank") else kind


class Faq(unittest.TestCase):
    def visible(self):
        block = re.search(r'<div class="faq">(.*?)</div>', HTML, re.S).group(1)
        return [(text(q), text(a)) for q, a in re.findall(r"<h3>(.*?)</h3>\s*<p>(.*?)</p>", block, re.S)]

    def test_json_ld_mirrors_the_visible_questions_and_answers(self):
        self.assertEqual(faq_ld(HTML), self.visible())

    def test_shares_the_demo_answers(self):
        # The first four are the demo's own (demo/index.html, FAQPage JSON-LD), word for word
        self.assertEqual(faq_ld(HTML)[:4], faq_ld(DEMO_HTML))

    def test_location_and_price(self):
        qa = dict(faq_ld(HTML))
        self.assertIn("3 casas decimais, cerca de 110 m", qa["Minha localização fica salva?"])
        self.assertIn("gratuito", qa["Quanto custa?"])

    def test_faq_sits_above_the_footer(self):
        self.assertLess(HTML.index('<div class="faq">'), HTML.index("<footer"))


class Definition(unittest.TestCase):
    def test_plain_definition_in_the_opening_and_the_places_card(self):
        lede = text(re.search(r'<p class="lede">(.*?)</p>', HTML, re.S).group(1))
        self.assertTrue(lede.startswith("O Radar Dengue é um app web gratuito"), lede)
        card = HTML[HTML.index("Lugares para checar</p>"):HTML.index('id="cta"')]
        self.assertIn("O Radar Dengue é um app web gratuito, em português,", text(card))

    def test_no_focus_claims(self):
        # A detected object is a place to check, never a "foco" (AGENTS.md, Claims and copy)
        self.assertNotRegex(text(HTML).lower(), r"\bfocos?\b")


class WhereWeAre(unittest.TestCase):
    def test_field_sentences_as_in_the_deck(self):
        # Word for word as on the slide deck; no names of people or institutions, no usage numbers
        block = re.search(r'<section class="block" id="onde-estamos".*?</section>', HTML, re.S).group(0)
        self.assertIn("Já testamos os roteiros a pé, nós mesmos. Próximo marco: agentes de saúde usando os roteiros "
                      "de janeiro a março.", text(block))
        self.assertIn("Conversamos com especialistas em endemias, pessoas ligadas ao Ministério da Saúde e agentes de "
                      "saúde, que pediram para não ser identificados.", text(block))
        self.assertLess(HTML.index('id="onde-estamos"'), HTML.index("<footer"))


class ExampleNumbers(unittest.TestCase):
    def test_counts_match_the_bundled_example(self):
        d, kept = example()
        g = Counter(group(x["kind"]) for x in kept)
        page = text(HTML)
        self.assertIn(f"Exemplo real em Venda Nova, BH: {len(kept)} lugares para checar (imagem Esri de "
                      f"{d['image']['date_label']})", page)
        self.assertIn(f"Exemplo em Venda Nova, BH: {len(kept)} lugares para checar.", page)
        self.assertIn(f"{len(kept)} lugares para checar em 500 m", page)
        legend = text(re.search(r'<ul class="ex-legend">(.*?)</ul>', HTML, re.S).group(1))
        self.assertIn(f"{g['pool']} piscinas", legend)
        self.assertIn(f"{g['tank']} caixas-d'água", legend)
        self.assertIn(f"{g['place']} oficinas, borracharias e ferros-velhos", legend)
        self.assertIn(f"Esri World Imagery de {d['image']['date_label']}", page)

    def test_preview_pins_are_the_example(self):
        d, kept = example()
        pins = sorted(re.findall(r'<use href="#pv-(\w+)" x="(\d+)" y="(\d+)"/>', HTML))
        want = sorted((group(x["kind"]), str(round(x["x"] * 1000)), str(round(x["y"] * 1000))) for x in kept)
        self.assertEqual(pins, want)
        r = float(re.search(r'class="ex-ring" cx="500" cy="500" r="([\d.]+)"', HTML).group(1))
        self.assertAlmostEqual(r, 500 / d["image"]["side_m"] * 1000, places=1)

    def test_detector_numbers_worded_as_in_the_demo(self):
        sentence = ("Nas imagens de teste do conjunto UFMG BH-Pools e BH-WaterTanks (uma separação nossa, não a da "
                    "UFMG), o detector de piscinas teve precisão 0,90 e recall 0,89, e o de caixas-d'água, precisão "
                    "0,76 e recall 0,66")
        self.assertIn(sentence, text(DEMO_HTML))
        self.assertIn(sentence, text(HTML))

    def test_only_the_committed_example_image(self):
        # Esri pixels in git: only demo/shared/ and the two other exceptions (AGENTS.md); no new screenshot here
        imgs = re.findall(r'<img[^>]+src="([^"]+)"', HTML)
        self.assertEqual(imgs, ["../demo/shared/aerial-entry.jpg"])


class ExtractedText(unittest.TestCase):
    def test_scene_comes_after_the_content(self):
        # Its floating labels ("Aedes aegypti fêmea", "500 m") were the first words text extractors read
        self.assertLess(HTML.index("</footer>"), HTML.index('<div class="stage"'))
        self.assertLess(HTML.index("<h1>"), HTML.index('<div class="stage"'))

    def test_ring_button_reads_as_words(self):
        a = re.search(r'<a class="ringbtn"[^>]*>(.*?)</a>', HTML, re.S)
        self.assertIn("aria-label=", a.group(0))
        self.assertEqual(text(a.group(1)), "Radar Dengue: Veja os seus 500 m. Usar minha localização →")

    def test_chart_labels_are_spaced(self):
        self.assertIn('svg.appendChild(document.createTextNode(" "))', APP)

    def test_ministry_link_is_not_a_call_to_action(self):
        # Kept (health guidance rule) but out of the button rows, so it does not compete with the app's buttons
        self.assertIn(MINISTRY, HTML)
        for row in re.findall(r'<div class="actions[^"]*">(.*?)</div>', HTML, re.S):
            self.assertNotIn(MINISTRY, row)

    def test_software_renderer_skips_the_scene(self):
        # Firecrawl's desktop scrape timed out on a SwiftShader frame loop (docs/decisions.md, 12 Dec 2026)
        self.assertIn("SOFTWARE_GL", APP)
        self.assertLess(APP.index("SOFTWARE_GL.test(name)"), APP.index("new THREE.WebGLRenderer"))


if __name__ == "__main__":
    unittest.main()
