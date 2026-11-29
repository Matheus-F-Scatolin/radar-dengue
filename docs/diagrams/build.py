"""Draws the README's diagrams as SVG files next to this script, in the landing page's palette.

    python3 docs/diagrams/build.py          # needs Pillow, only to check that every label fits its box

Colours carry meaning: orange is compute (the detectors, the renderer), teal is data (imagery, open data, files),
cream is our own code and pages. Numbers in the charts come from docs/decisions.md; each chart names its source.
"""
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import ImageFont

OUT = Path(__file__).resolve().parent

BG, PANEL, LINE, LINE2 = "#0A0908", "#14110E", "#2A251F", "#3A332B"
INK, INK2, MUTED = "#F3EFE8", "#C9C2B6", "#8F897F"
HEAT, HEAT2, WATER, SAND = "#E8501F", "#FF8A3D", "#3FC1C9", "#D9CBB0"
KIND = {"compute": HEAT2, "data": WATER, "code": SAND}

SANS = "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
_F = {}


def font(mono, bold, size):
    k = (mono, bold, size)
    if k not in _F:
        path = ("/System/Library/Fonts/Menlo.ttc" if mono else
                f"/System/Library/Fonts/Supplemental/Arial{' Bold' if bold else ''}.ttf")
        _F[k] = ImageFont.truetype(path, size)
    return _F[k]


def width(text, size, bold=False, mono=False, spacing=0):
    return font(mono, bold, round(size)).getlength(text) + spacing * len(text)


class SVG:
    def __init__(self, w, h):
        self.w, self.h, self.parts = w, h, []

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, s, size=13, fill=INK, bold=False, mono=False, anchor="start", spacing=0, maxw=None,
             opacity=None):
        if maxw is not None:
            got = width(s, size, bold, mono, spacing)
            assert got <= maxw, f"label does not fit ({got:.0f} > {maxw:.0f} px): {s!r}"
        weight = ' font-weight="600"' if bold else ""
        ls = f' letter-spacing="{spacing}"' if spacing else ""
        op = f' opacity="{opacity}"' if opacity is not None else ""
        self.add(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{MONO if mono else SANS}" font-size="{size}"'
                 f'{weight}{ls}{op} fill="{fill}" text-anchor="{anchor}">{escape(s)}</text>')

    def rect(self, x, y, w, h, fill=PANEL, stroke=LINE, rx=12, sw=1, dash=None, opacity=None, extra=""):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        op = f' fill-opacity="{opacity}"' if opacity is not None else ""
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}"{op}'
                 f' stroke="{stroke}" stroke-width="{sw}"{d}{extra}/>')

    def header(self, kicker, title):
        self.text(40, 52, kicker.upper(), 11.5, HEAT2, bold=True, spacing=2.2)
        self.text(40, 84, title, 23, INK, bold=True)

    def caption(self, s):
        self.text(40, self.h - 26, s, 11.5, MUTED, maxw=self.w - 80)

    def group(self, x, y, w, h, label, kind):
        c = KIND[kind]
        self.rect(x, y, w, h, fill=c, stroke=c, rx=18, opacity=0.035, dash="3 5", extra=' stroke-opacity="0.45"')
        self.text(x + 18, y + 26, label.upper(), 10.5, c, bold=True, spacing=1.8, maxw=w - 36)

    def node(self, x, y, w, h, title, sub=(), kind="code", mono=False, sub_mono=False):
        """A card: a coloured dot, a title and up to three grey lines."""
        self.rect(x, y, w, h)
        c = KIND[kind]
        lines = [sub] if isinstance(sub, str) else list(sub)
        block = 19 + 17 * len(lines)
        ty = y + (h - block) / 2 + 14
        self.add(f'<circle cx="{x + 20}" cy="{ty - 5}" r="4.5" fill="{c}"/>')
        self.text(x + 34, ty, title, 15 if not mono else 14, INK, bold=not mono, mono=mono, maxw=w - 48)
        for i, s in enumerate(lines):
            self.text(x + 34, ty + 21 + 17 * i, s, 12.5 if not sub_mono else 12, MUTED, mono=sub_mono, maxw=w - 48)

    def pill(self, x, y, s, fill=BG, color=INK2, size=11.5, stroke=LINE2):
        w = width(s, size) + 20
        self.rect(x - w / 2, y - 11, w, 22, fill=fill, stroke=stroke, rx=11)
        self.text(x, y + 4, s, size, color, anchor="middle")

    def arrow(self, d, color=MUTED, dash=None, label=None, at=None, head=True):
        da = f' stroke-dasharray="{dash}"' if dash else ""
        mk = ' marker-end="url(#ah)"' if head else ""
        self.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.6"{da}{mk}'
                 f' stroke-linecap="round" stroke-linejoin="round"/>')
        if label:
            self.pill(*at, label)

    def save(self, name, title):
        defs = (f'<defs><marker id="ah" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7"'
                f' orient="auto-start-reverse"><path d="M1 1.5 L8.5 5 L1 8.5" fill="none" stroke="{MUTED}"'
                f' stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></marker>'
                f'<pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
                f'<rect width="6" height="6" fill="{HEAT2}" fill-opacity="0.10"/>'
                f'<line x1="0" y1="0" x2="0" y2="6" stroke="{HEAT2}" stroke-opacity="0.55" stroke-width="2"/></pattern>'
                f'</defs>')
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}"'
               f' height="{self.h}" role="img"><title>{escape(title)}</title>{defs}'
               f'<rect width="{self.w}" height="{self.h}" rx="22" fill="{BG}"/>'
               f'<rect x="0.5" y="0.5" width="{self.w - 1}" height="{self.h - 1}" rx="22" fill="none" stroke="{LINE}"/>'
               + "".join(self.parts) + "</svg>\n")
        (OUT / name).write_text(svg, encoding="utf-8")


def legend(s, x, y):
    for i, (k, lab) in enumerate((("code", "our code and pages"), ("compute", "compute"), ("data", "data"))):
        s.add(f'<circle cx="{x}" cy="{y - 4}" r="4.5" fill="{KIND[k]}"/>')
        s.text(x + 11, y, lab, 11.5, MUTED)
        x += width(lab, 11.5) + 34


def system():
    s = SVG(1200, 640)
    s.header("How it fits together", "From a shared location to places to check")
    legend(s, 820, 84)
    # Browser
    s.group(40, 124, 260, 456, "Browser", "code")
    s.node(60, 166, 220, 80, "Landing page", ["prototypes/7-tampa", "three.js"])
    s.node(60, 316, 220, 80, "App", ["demo/", "HTML, CSS, one script"])
    s.arrow("M170 246 L170 312", label="Ver os meus 500 m", at=(170, 280))
    s.text(170, 440, "The exact spot never", 12, INK2, anchor="middle")
    s.text(170, 458, "leaves the browser:", 12, INK2, anchor="middle")
    s.text(170, 476, "the server gets a rounded point", 12, INK2, anchor="middle")
    # Cloud Run
    s.group(340, 124, 440, 456, "Google Cloud Run · São Paulo", "code")
    s.node(360, 166, 200, 80, "api/server.py", "Python standard library", mono=True)
    s.node(580, 166, 180, 80, "Scan cache", "Cloud Storage", kind="data")
    s.node(360, 316, 400, 80, "scanner/scan.py", "OpenCV · rasterio · pyproj · pysheds", mono=True)
    s.node(360, 476, 400, 80, "Detectors on the CPU", "PyTorch, 8 vCPU · the fallback", kind="compute")
    s.arrow("M280 356 C 320 356, 310 206, 356 206", label="rounded point", at=(318, 290))
    s.arrow("M460 246 L460 312")
    s.arrow("M562 206 L576 206")
    s.arrow("M560 396 L560 472", dash="4 5", label="if Modal is off or fails", at=(560, 434))
    # Modal
    s.group(820, 124, 340, 150, "Modal", "compute")
    s.node(840, 166, 300, 88, "RF-DETR on a GPU", ["A10G, L4 or T4", "1.3 s for both detectors"], kind="compute")
    s.arrow("M762 340 C 800 340, 800 214, 836 214", label="Esri tiles", at=(800, 286))
    # Open data
    s.group(820, 300, 340, 280, "Imagery and open data", "data")
    rows = [("Esri World Imagery", "aerial photos, zoom 19"),
            ("Planetary Computer", "Sentinel-2, Landsat, DEM, WorldCover"),
            ("OpenStreetMap", "Overpass, Photon, OSRM routes"),
            ("Business registers", "Belo Horizonte, Overture Places"),
            ("Google Maps", "street map and addresses")]
    for i, (a, b) in enumerate(rows):
        y = 338 + 46 * i
        s.add(f'<circle cx="{846}" cy="{y + 8}" r="3.5" fill="{WATER}"/>')
        s.text(860, y + 13, a, 13.5, INK, bold=True, maxw=280)
        s.text(860, y + 30, b, 12, MUTED, maxw=280)
    s.arrow("M762 372 C 790 372, 790 440, 816 440")
    s.caption("One Cloud Run service serves the pages and the API. Detectors run on Modal when it is set up, "
              "and on the instance's own CPU otherwise.")
    s.save("system.svg", "How Radar Dengue fits together")


def scan():
    s = SVG(1200, 560)
    s.header("One scan, 500 m around a point", "The stages run at the same time: from 105 s to about 43 s")
    x0, x1, tmax = 350, 1150, 110
    X = lambda t: x0 + (x1 - x0) * t / tmax
    stages = [("Aerial image + detectors", "compute", 0.7 + 7.3, 0.7 + 2.1),
              ("Ponds · Sentinel-2", "data", 18.2, 18.2),
              ("Tyre shops, scrap yards · OpenStreetMap", "data", 40.8, 40.8),
              ("Heat and low ground · Landsat, DEM", "data", 32.9, 32.9),
              ("Walking route · OSRM", "code", 2.0, 2.0)]
    # axis
    for t in range(0, 111, 10):
        x = X(t)
        s.add(f'<line x1="{x:.1f}" y1="128" x2="{x:.1f}" y2="{s.h - 66}" stroke="{LINE}" stroke-width="1"/>')
        s.text(x, 122, f"{t} s" if t % 20 == 0 else "", 11, MUTED, anchor="middle")
    # before
    s.text(40, 166, "BEFORE · ONE AFTER ANOTHER", 10.5, MUTED, bold=True, spacing=1.6)
    t = 0
    for name, kind, before, _ in stages:
        x, w = X(t), X(t + before) - X(t)
        s.rect(x + 1, 178, w - 2, 30, fill=KIND[kind], stroke="none", rx=6, opacity=0.85)
        short = {"Aerial image + detectors": "image", "Ponds · Sentinel-2": "Sentinel-2",
                 "Tyre shops, scrap yards · OpenStreetMap": "OpenStreetMap",
                 "Heat and low ground · Landsat, DEM": "heat, low ground", "Walking route · OSRM": ""}[name]
        if short and width(short, 11.5, True) < w - 12:
            s.text(x + w / 2, 197, short, 11.5, BG, bold=True, anchor="middle")
        t += before
    s.text(40, 198, "about 105 s", 15, INK, bold=True)
    s.add(f'<line x1="{X(105.2):.1f}" y1="172" x2="{X(105.2):.1f}" y2="214" stroke="{INK}" stroke-width="2"/>')
    # after
    s.text(40, 256, "NOW · AT THE SAME TIME", 10.5, HEAT2, bold=True, spacing=1.6)
    for i, (name, kind, _, after) in enumerate(stages):
        y = 270 + 40 * i
        start = 40.8 if name.startswith("Walking") else 0
        s.text(40, y + 20, name, 13, INK2, maxw=295)
        x, w = X(start), max(X(start + after) - X(start), 6)
        s.rect(x + 1, y + 4, w - 2, 24, fill=KIND[kind], stroke="none", rx=6, opacity=0.9)
        lab = f"{after:.1f} s".replace(".0 s", " s")
        if w > 60:
            s.text(x + w - 10, y + 21, lab, 11.5, BG, bold=True, anchor="end")
        else:
            s.text(x + w + 8, y + 21, lab, 11.5, MUTED)
    end = X(42.8)
    s.add(f'<line x1="{end:.1f}" y1="262" x2="{end:.1f}" y2="476" stroke="{INK}" stroke-width="2"/>')
    s.pill(end, 488, "about 43 s", fill=INK, color=BG, stroke=INK)
    s.text(X(60), 300, "Overpass (OpenStreetMap) now sets the time;", 12.5, INK2)
    s.text(X(60), 318, "the detectors moved to float16 on the GPU in the same change.", 12.5, INK2)
    s.caption("Stage times: medians of 6 scans on a Mac (scanner speed study, 26 Nov 2026). Through the API, a fresh "
              "point took 43 s after the change, about 110 s before.")
    s.save("scan.svg", "One scan: the stages run at the same time")


def detectors():
    s = SVG(1200, 520)
    s.header("The detectors", "Two RF-DETR models, trained once, run wherever the scan is")
    # training
    s.group(40, 124, 440, 330, "Training · once, on a Mac", "code")
    s.node(60, 166, 400, 72, "UFMG BH-Pools, BH-WaterTanks", "512 px tiles at 0.28 m/px · Belo Horizonte",
           kind="data")
    s.node(60, 266, 400, 72, "RF-DETR Small × 2", "one per class · PyTorch Lightning on Apple MPS",
           kind="compute")
    s.node(60, 366, 190, 72, "Weights", "GitHub release", kind="data")
    s.arrow("M260 238 L260 262")
    s.arrow("M155 338 L155 362")
    for i, (a, b) in enumerate((("Pools", "AP50 0.94"), ("Water tanks", "AP50 0.68"))):
        y = 382 + 30 * i
        s.text(280, y + 4, a, 13, INK2)
        s.text(460, y + 4, b, 13, INK, bold=True, anchor="end")
    s.text(280, 448, "on our UFMG test split", 11, MUTED)
    # chart
    s.group(520, 124, 640, 330, "Both detectors, one 500 m scan", "compute")
    import math
    cx0, cx1, lo, hi = 790, 1060, 0.5, 130
    X = lambda v: cx0 + (cx1 - cx0) * (math.log10(v) - math.log10(lo)) / (math.log10(hi) - math.log10(lo))
    for v, lab in ((1, "1 s"), (10, "10 s"), (100, "100 s")):
        s.add(f'<line x1="{X(v):.1f}" y1="170" x2="{X(v):.1f}" y2="414" stroke="{LINE}"/>')
        s.text(X(v), 432, lab, 11, MUTED, anchor="middle")
    rows = [("Modal GPU · A10G", "float32", 1.3, None, "1.3 s"),
            ("Mac GPU · Apple MPS", "float16", 2.1, None, "2.1 s"),
            ("Mac GPU, before", "float32", 7.4, None, "7.4 s"),
            ("Cloud Run CPU · 8 vCPU", "float32, no GPU in São Paulo", 60, 120, "60 to 120 s")]
    for i, (a, b, v, v2, lab) in enumerate(rows):
        y = 172 + 60 * i
        s.text(540, y + 18, a, 13.5, INK, bold=True, maxw=240)
        s.text(540, y + 36, b, 11.5, MUTED, maxw=240)
        col = MUTED if "before" in a else HEAT2
        if v2:
            s.rect(X(lo), y + 8, X(v) - X(lo), 22, fill=col, stroke="none", rx=5, opacity=0.9)
            s.rect(X(v), y + 8, X(v2) - X(v), 22, fill="url(#hatch)", stroke="none", rx=5)
        else:
            s.rect(X(lo), y + 8, X(v) - X(lo), 22, fill=col, stroke="none", rx=5, opacity=0.9)
        s.text((X(v2) if v2 else X(v)) + 8, y + 24, lab, 12.5, INK, bold=True)
    s.text(X(1.3) + 50, 196, "+ about 15 s to start, during the downloads", 11.5, MUTED)
    s.caption("Mac: 12 runs, 6 places at 2 sizes (26 Nov 2026). Modal: 3 runs on an A10G (27 Nov 2026). "
              "Cloud Run: live scans (26 to 27 Nov 2026). Log scale; hatched: the range.")
    s.save("detectors.svg", "The detectors: training and where they run")


def landing():
    s = SVG(1200, 500)
    s.header("The landing page", "Two Blender scripts, one data script, three.js in the browser")
    cols = (40, 360, 640, 880)
    for x, lab in zip(cols, ("Sources", "Build scripts", "Files", "In the browser")):
        s.text(x, 134, lab.upper(), 10.5, MUTED, bold=True, spacing=1.6)
    rows = [(("Micro-CT scan of a female Aedes", "etainproject, CC BY 4.0"), ("build_mosquito.py", "Blender, headless"),
             "mosquito.glb"),
            (("A water tank, its lid, a slab", "modelled in code"), ("build_scene.py", "Blender, headless"),
             "tampa.glb"),
            (("Dengue in 27 capitals, El Niño", "InfoDengue, NOAA ONI, NOAA OISST"), ("prep.py", "Python"),
             "data.js")]
    for i, (src, scr, f) in enumerate(rows):
        y = 150 + 92 * i
        s.node(cols[0], y, 280, 72, src[0], src[1], kind="data")
        s.node(cols[1], y, 230, 72, scr[0], scr[1], mono=True)
        s.node(cols[2], y + 14, 190, 44, f, (), kind="data", mono=True)
        s.arrow(f"M322 {y + 36} L356 {y + 36}")
        s.arrow(f"M592 {y + 36} L636 {y + 36}")
        s.arrow(f"M832 {y + 36} C 856 {y + 36}, 852 {290}, 876 {290}")
    s.rect(880, 150, 280, 256)
    s.add(f'<circle cx="900" cy="181" r="4.5" fill="{SAND}"/>')
    s.text(914, 186, "app.js", 14, INK, mono=True)
    s.text(914, 207, "three.js 0.170, no build step", 12.5, MUTED)
    for j, (a, b) in enumerate((("city.js", "the neighbourhood, procedural"), ("water.js", "the Earth and the water"))):
        y = 232 + 54 * j
        s.rect(900, y, 240, 44, fill=BG, stroke=LINE, rx=9)
        s.text(916, y + 19, a, 12.5, INK, mono=True)
        s.text(916, y + 35, b, 11.5, MUTED, maxw=210)
    s.text(900, 380, "The scroll plays the story:", 12.5, INK2)
    s.text(900, 396, "the lid, the drop, the city, the radar.", 12.5, INK2)
    s.caption("Plain files, served by the same Python server as the app.")
    s.save("landing.svg", "How the landing page is built")


def film():
    s = SVG(1200, 600)
    s.header("The film", "A renderer, a simulation and the sound, written for it; then the demo")
    lanes = (("Picture", 140), ("Sound", 256), ("Overlays", 352), ("Demo", 466))
    for lab, y in lanes:
        s.text(40, y + 40, lab.upper(), 10.5, MUTED, bold=True, spacing=1.6)
    # picture
    nodes = [(150, "world.h", ["the yard, the house,", "the hospital, in code"], "code"),
             (360, "sim.h", ["simulation at 480 Hz:", "cat, mosquito, camera"], "code"),
             (570, "render.metal", ["path tracer on the", "GPU's ray tracing"], "compute"),
             (780, "main.mm", ["denoiser, lens,", "video encoding"], "compute")]
    for x, a, b, k in nodes:
        s.node(x, 140, 190, 72, a, b, kind=k, mono=True)
    for x in (340, 550, 760):
        s.arrow(f"M{x + 2} 176 L{x + 18} 176")
    s.node(150, 256, 400, 64, "audio.py", "every sound synthesised: numpy, scipy", kind="compute", mono=True)
    s.arrow("M455 212 C 455 236, 470 232, 470 252", label="event timeline", at=(520, 234))
    s.node(150, 348, 620, 72, "cards.py, map.py", ["title cards in HTML, shot with Playwright;",
           "the real Esri aerial image with the 500 m ring and the pins, as in the app"], mono=True)
    # ffmpeg
    s.node(990, 200, 170, 120, "ffmpeg", ["Part 1", "77.9 s"], kind="compute", mono=True)
    s.arrow("M972 176 C 984 176, 980 220, 986 224")
    s.arrow("M552 288 C 800 288, 900 280, 986 270")
    s.arrow("M772 384 C 900 384, 940 300, 986 300")
    # demo
    s.node(150, 466, 300, 72, "App recording", "Playwright and Chromium", mono=False)
    s.node(470, 466, 300, 72, "Narration", "ElevenLabs text-to-speech", kind="compute")
    s.node(790, 466, 160, 72, "join.sh", "dissolve, loudness", mono=True)
    s.node(970, 466, 190, 72, "Submission video", "GitHub release film-v1", kind="data")
    s.arrow("M452 502 L466 502")
    s.arrow("M772 502 L786 502")
    s.arrow("M952 502 L966 502")
    s.arrow("M1075 320 C 1075 380, 870 400, 870 462")
    s.caption("macOS with Metal, written on an Apple M5. Rebuild with video/render.sh.")
    s.save("film.svg", "How the film is made")


if __name__ == "__main__":
    for f in (system, scan, detectors, landing, film):
        f()
        print("wrote", f.__name__)
