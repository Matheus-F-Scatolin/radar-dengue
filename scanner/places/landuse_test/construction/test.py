"""Are OSM landuse=construction / landuse=brownfield still building sites / vacant lots?

The scanner lists both as strategic points ("Building site", "Vacant lot"; scan.osm_points()). This test pulls
every such element in Belo Horizonte and Rio de Janeiro (and counts for Sao Paulo), draws a seeded sample,
crops each polygon from imagery and puts the crops on contact sheets for labelling by eye. Labels are in
LABELS below; with them the script writes results.csv and prints the tables in results.md.

Run (from the repo root):
  .venv/bin/python -I scanner/places/landuse_test/construction/test.py fetch   # Overpass, 1 query per city
  .venv/bin/python -I scanner/places/landuse_test/construction/test.py crops   # imagery + contact sheets
  .venv/bin/python -I scanner/places/landuse_test/construction/test.py report  # results.csv + tables

Sources
  OpenStreetMap via Overpass (ODbL), `out center meta geom` minus user fields; cached in images/osm_<city>.json.
  Rio: IPP Mosaico_2024 true orthophoto, 15 cm, flown 1st half 2024, CC BY 4.0, exportImage per site.
  BH: Esri World Imagery tiles via the scanner's tile cache (scanner/cache/esri<z>), at most 100 new tiles in
      total; capture date from Esri's metadata layer per site.
Images and caches stay in images/ (gitignored).
"""
import csv
import datetime as dt
import json
import math
import random
import sys
import time
import urllib.parse
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
SCANNER = HERE.parents[2]
sys.path.insert(0, str(SCANNER))
import scan  # noqa: E402

IMG = HERE / "images"
TODAY = dt.date(2026, 11, 17)  # reference date for "age of last edit"
SEED = 0
CITIES = {  # IBGE municipality code, (n construction, n brownfield) to sample
    "bh": ("3106200", (20, 10)),
    "rio": ("3304557", (25, 15)),
    "sp": ("3550308", (0, 0)),
}
RIO_SERVICE = "https://pgeo3.rio.rj.gov.br/arcgis/rest/services/Imagens/Mosaico_2024/ImageServer/exportImage"
ESRI_TILE_CAP = 100
LABEL_SET = ["active building site", "finished building", "vacant or rubble lot", "other", "unclear"]
GOOD = {"construction": "active building site", "brownfield": "vacant or rubble lot"}


# ---------- 1. OSM ----------

def fetch():
    IMG.mkdir(exist_ok=True)
    for i, (city, (code, _)) in enumerate(CITIES.items()):
        p = IMG / f"osm_{city}.json"
        if p.exists():
            continue
        if i:
            time.sleep(3)
        q = f"""[out:json][timeout:180];
area["IBGE:GEOCODIGO"="{code}"]["admin_level"="8"]->.a;
nwr(area.a)[landuse~"^(construction|brownfield)$"];
out center meta;
out ids geom;"""
        body = urllib.parse.urlencode({"data": q}).encode()
        js = None
        for j, url in enumerate(scan.OVERPASS):
            try:
                js = json.loads(scan.get(url, body, timeout=240))
                break
            except Exception as e:
                print(f"{city}: {url} failed ({e})")
                time.sleep(3)
        if js is None:
            raise RuntimeError(f"Overpass failed for {city}")
        els = {}
        for el in js["elements"]:
            k = (el["type"], el["id"])
            d = els.setdefault(k, {"type": el["type"], "id": el["id"]})
            if "tags" in el:  # the "center meta" copy; user / uid / changeset are dropped here
                d.update(tags=el["tags"], timestamp=el["timestamp"], version=el["version"],
                         center=el.get("center") or {"lat": el.get("lat"), "lon": el.get("lon")})
            else:  # the "ids geom" copy
                d["bounds"] = el.get("bounds")
                if el["type"] == "way":
                    d["rings"] = [el.get("geometry", [])]
                elif el["type"] == "relation":
                    d["rings"] = [m.get("geometry", []) for m in el.get("members", [])
                                  if m.get("type") == "way" and m.get("role") in ("outer", "")]
        out = [d for d in els.values() if "tags" in d]
        p.write_text(json.dumps(dict(fetched=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                                     elements=out)))
        print(city, len(out), "elements")


def load(city):
    d = json.loads((IMG / f"osm_{city}.json").read_text())
    for e in d["elements"]:
        e["kind"] = e["tags"]["landuse"]
        e["date"] = dt.date.fromisoformat(e["timestamp"][:10])
        e["age_y"] = (TODAY - e["date"]).days / 365.25
        e["age_bin"] = "<2 y" if e["age_y"] < 2 else ("2-5 y" if e["age_y"] < 5 else ">5 y")
    return d


def sample(city):
    els = load(city)["elements"]
    n_c, n_b = CITIES[city][1]
    out = []
    for kind, n in (("construction", n_c), ("brownfield", n_b)):
        pool = sorted([e for e in els if e["kind"] == kind], key=lambda e: (e["type"], e["id"]))
        out += random.Random(f"{SEED}-{city}-{kind}").sample(pool, min(n, len(pool)))
    return out


def size_m(e):
    b = e.get("bounds")
    if not b:
        return 0.0, 0.0
    lat = (b["minlat"] + b["maxlat"]) / 2
    return ((b["maxlon"] - b["minlon"]) * 111320 * math.cos(math.radians(lat)), (b["maxlat"] - b["minlat"]) * 111320)


def crop_extent(e):
    """Square side in metres: polygon bbox plus 30 % margin, at least 80 m, at most 600 m."""
    w, h = size_m(e)
    return min(600.0, max(80.0, 1.3 * max(w, h) + 20))


# ---------- 2. imagery ----------

def rio_image(e, side, budget):
    c = e["center"]
    s, w, n, ea = scan.bbox(c["lat"], c["lon"], side / 2)
    x0, y0 = merc(w, s)
    x1, y1 = merc(ea, n)
    px = 640
    p = IMG / "cache_rio" / f"{e['type']}{e['id']}_{px}.jpg"
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        q = dict(bbox=f"{x0},{y0},{x1},{y1}", bboxSR=3857, imageSR=3857, size=f"{px},{px}", format="jpg",
                 compressionQuality=90, interpolation="RSP_BilinearInterpolation", f="image")
        time.sleep(0.6)
        budget["n"] += 1
        data = scan.get(f"{RIO_SERVICE}?{urllib.parse.urlencode(q)}", timeout=90)
        if data[:2] != b"\xff\xd8":
            raise RuntimeError(f"exportImage returned {data[:200]!r}")
        p.write_bytes(data)
    im = cv2.imread(str(p))
    to_px = lambda la, lo: (int((merc(lo, la)[0] - x0) / (x1 - x0) * px), int((y1 - merc(lo, la)[1]) / (y1 - y0) * px))
    return im, to_px, dict(source="IPP Mosaico_2024 (CC BY 4.0)", imagery_date="2024-H1", m_per_px=round(side / px, 2))


def merc(lon, lat):
    R = 6378137.0
    return math.radians(lon) * R, math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * R


def esri_tiles(lat, lon, half, z):
    s, w, n, e = scan.bbox(lat, lon, half)
    gx0, gy0 = scan.global_px(n, w, z)
    gx1, gy1 = scan.global_px(s, e, z)
    return [(x, y) for x in range(int(gx0 // 256), int(gx1 // 256) + 1) for y in range(int(gy0 // 256), int(gy1 // 256) + 1)], (gx0, gy0, gx1, gy1)


def bh_image(e, side, budget, per_site):
    """Highest zoom (19..16) whose missing tiles fit this site's share of the 100-tile budget."""
    c = e["center"]
    for z in (19, 18, 17, 16):
        tiles, (gx0, gy0, gx1, gy1) = esri_tiles(c["lat"], c["lon"], side / 2, z)
        missing = [t for t in tiles if not (scan.CACHE / f"esri{z}" / f"{t[0]}_{t[1]}.jpg").exists()]
        if len(missing) <= per_site or z == 16:
            break
    if budget["n"] + len(missing) > ESRI_TILE_CAP:
        raise RuntimeError("Esri tile budget would be exceeded")
    d = scan.CACHE / f"esri{z}"
    d.mkdir(parents=True, exist_ok=True)
    for x, y in missing:
        (d / f"{x}_{y}.jpg").write_bytes(scan.get(f"{scan.ESRI}/tile/{z}/{y}/{x}"))
        budget["n"] += 1
        time.sleep(0.2)
    tx0, ty0 = int(gx0 // 256), int(gy0 // 256)
    tx1, ty1 = int(gx1 // 256), int(gy1 // 256)
    big = np.zeros(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256, 3), np.uint8)
    for x, y in tiles:
        t = cv2.imread(str(d / f"{x}_{y}.jpg"))
        if t is not None:
            big[(y - ty0) * 256:(y - ty0 + 1) * 256, (x - tx0) * 256:(x - tx0 + 1) * 256] = t
    ox, oy = int(gx0) - tx0 * 256, int(gy0) - ty0 * 256
    im = big[oy:oy + int(gy1 - gy0), ox:ox + int(gx1 - gx0)]
    k = 640 / im.shape[1]
    im = cv2.resize(im, (640, int(im.shape[0] * k)), interpolation=cv2.INTER_CUBIC)

    def to_px(la, lo):
        gx, gy = scan.global_px(la, lo, z)
        return int((gx - gx0) * k), int((gy - gy0) * k)
    meta = scan.esri_metadata(c["lat"], c["lon"])
    return im, to_px, dict(source=f"Esri World Imagery z{z} ({meta.get('provider') or '?'})",
                           imagery_date=meta.get("date") or "", m_per_px=round(side / 640, 2))


def panel(im, to_px, e, tag):
    """Raw crop and the same crop with the OSM outline, side by side."""
    a = im.copy()
    for ring in e.get("rings") or []:
        pts = np.array([to_px(p["lat"], p["lon"]) for p in ring if p], np.int32)
        if len(pts) > 1:
            cv2.polylines(a, [pts], False, (0, 0, 255), 2, cv2.LINE_AA)
    if not e.get("rings"):
        cv2.circle(a, to_px(e["center"]["lat"], e["center"]["lon"]), 12, (0, 0, 255), 2, cv2.LINE_AA)
    sep = np.full((im.shape[0], 6, 3), 255, np.uint8)
    p = np.hstack([im, sep, a])
    cv2.rectangle(p, (0, 0), (p.shape[1], 24), (0, 0, 0), -1)
    cv2.putText(p, tag, (6, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    return p


def crops():
    rows = []
    rio_budget, esri_budget = {"n": 0}, {"n": 0}
    for city in ("rio", "bh"):
        s = sample(city)
        for i, e in enumerate(s):
            side = crop_extent(e)
            sid = f"{city}-{e['kind'][:5]}-{i + 1:02d}"
            if city == "rio":
                im, to_px, meta = rio_image(e, side, rio_budget)
            else:
                left = len(s) - i
                per_site = max(1, (ESRI_TILE_CAP - 8 - esri_budget["n"]) // left)
                im, to_px, meta = bh_image(e, side, esri_budget, per_site)
            w, h = size_m(e)
            cv2.imwrite(str(IMG / f"{sid}.jpg"), panel(im, to_px, e, f"{sid}  {int(side)} m wide"),
                        [cv2.IMWRITE_JPEG_QUALITY, 90])
            rows.append(dict(id=sid, city=city, kind=e["kind"], osm=f"{e['type']}/{e['id']}",
                             lat=round(e["center"]["lat"], 6), lon=round(e["center"]["lon"], 6),
                             bbox_w_m=round(w), bbox_h_m=round(h), last_edit=e["timestamp"][:10],
                             version=e["version"], age_y=round(e["age_y"], 2), age_bin=e["age_bin"],
                             crop_m=int(side), **meta))
            print(sid, e["timestamp"][:10], meta["imagery_date"], meta["m_per_px"], "esri tiles", esri_budget["n"])
    (IMG / "sample.json").write_text(json.dumps(rows, indent=1))
    print("Rio exportImage requests:", rio_budget["n"], " new Esri tiles:", esri_budget["n"])


# ---------- 3. labels and report ----------

# Labelled by eye on images/<id>.jpg (left raw, right with the OSM outline): (label, derelict, note).
# derelict = 1: an unfinished or abandoned structure with no sign of work (a stalled site).
LABELS = {
    'rio-const-01': ('active building site', 0, 'tower crane and formwork on a cleared block'),
    'rio-const-02': ('vacant or rubble lot', 0, 'cleared lot, scrub and a container; no works'),
    'rio-const-03': ('other', 0, 'roofed shed beside a stack of concrete pipes; depot or works yard, no building works'),
    'rio-const-04': ('other', 1, 'weathered multi-storey concrete blocks among trees, no activity (OSM also says abandoned=yes)'),
    'rio-const-05': ('other', 1, 'large unfinished concrete structure overgrown, stains of ponded water on the slab'),
    'rio-const-06': ('vacant or rubble lot', 0, 'overgrown lot, no works; OSM edit is after the imagery'),
    'rio-const-07': ('vacant or rubble lot', 0, 'dirt and grass lot, rubbish piles at the edge'),
    'rio-const-08': ('finished building', 0, 'finished apartment towers with pools and courts (opening_date 2022)'),
    'rio-const-09': ('finished building', 0, 'finished apartment building, rooftop pool'),
    'rio-const-10': ('other', 0, 'yard with stacked materials and vehicles, a small old house; no structure started'),
    'rio-const-11': ('active building site', 0, 'cleared and graded earth, site office, materials'),
    'rio-const-12': ('vacant or rubble lot', 0, 'wooded patch in campus grassland; no works'),
    'rio-const-13': ('finished building', 0, 'new finished building with lawn and water tanks'),
    'rio-const-14': ('finished building', 0, "finished building with rooftop solar (named 'em construção' in 2013)"),
    'rio-const-15': ('active building site', 0, 'earthworks and townhouse blocks under construction'),
    'rio-const-16': ('vacant or rubble lot', 0, 'wooded urban lot, no works'),
    'rio-const-17': ('other', 0, 'marsh and woodland, no works'),
    'rio-const-18': ('other', 1, 'long roofless or derelict concrete blocks, overgrown (OSM abandoned=yes)'),
    'rio-const-19': ('finished building', 0, 'dense self-built houses; OSM edit (2026) is two years after the imagery'),
    'rio-const-20': ('active building site', 0, 'demolition and earthworks, excavator on site'),
    'rio-const-21': ('active building site', 0, 'two towers with unfinished top floors'),
    'rio-const-22': ('active building site', 0, 'blocks under construction in 2024; opening_date tag says 2025-06'),
    'rio-const-23': ('active building site', 0, 'structure under construction, rebar and materials yard'),
    'rio-const-24': ('unclear', 0, 'tall roofed blocks in overgrown grounds; finished-but-unused or stalled, cannot tell'),
    'rio-const-25': ('finished building', 0, 'existing office complex; the 2026 edit (residential conversion) postdates the imagery'),
    'rio-brown-26': ('finished building', 0, 'roofed building covering the whole polygon'),
    'rio-brown-27': ('vacant or rubble lot', 0, 'overgrown lot with trees'),
    'rio-brown-28': ('vacant or rubble lot', 0, 'vegetated hillside lot, a bare slab at the south edge'),
    'rio-brown-29': ('vacant or rubble lot', 0, 'cleared lot, scrub, a few skips'),
    'rio-brown-30': ('other', 0, 'house gardens and a rock slope'),
    'rio-brown-31': ('finished building', 0, 'finished apartment building and a tree strip'),
    'rio-brown-32': ('active building site', 0, 'building works in the middle, parking and sheds around'),
    'rio-brown-33': ('vacant or rubble lot', 0, 'overgrown lot with rubble'),
    'rio-brown-34': ('vacant or rubble lot', 0, 'disused paved lot, cracked surface, trees'),
    'rio-brown-35': ('vacant or rubble lot', 0, 'cleared lot, dry grass'),
    'rio-brown-36': ('other', 1, 'huge abandoned concrete structure with trees on the slab and ponds beside it; open ground around'),
    'rio-brown-37': ('vacant or rubble lot', 0, 'overgrown lot with a few small sheds'),
    'rio-brown-38': ('vacant or rubble lot', 0, 'grass lot with one small roofed shed'),
    'rio-brown-39': ('vacant or rubble lot', 0, 'overgrown lot with rubble; outline shifted half onto the next roof'),
    'rio-brown-40': ('vacant or rubble lot', 0, 'overgrown lot'),
    'bh-const-01': ('finished building', 0, 'finished building with pool and gardens'),
    'bh-const-02': ('active building site', 0, 'cathedral works: crane, materials, unfinished dome (relation, point only)'),
    'bh-const-03': ('finished building', 0, 'finished tower with pool and court'),
    'bh-const-04': ('finished building', 0, 'finished building'),
    'bh-const-05': ('finished building', 0, 'finished building'),
    'bh-const-06': ('finished building', 0, 'finished condominium blocks with pools'),
    'bh-const-07': ('other', 1, "abandoned unfinished structure, roof slab with dark ponding marks, overgrown (OSM: 'construção abandonada')"),
    'bh-const-08': ('finished building', 0, 'finished tower'),
    'bh-const-09': ('finished building', 0, 'finished building with red roof'),
    'bh-const-10': ('finished building', 0, 'finished building, white roof'),
    'bh-const-11': ('vacant or rubble lot', 0, 'grass lot with trees'),
    'bh-const-12': ('finished building', 0, 'finished building'),
    'bh-const-13': ('other', 1, 'walled excavation pit with grass and bare soil, no activity (relation, point only)'),
    'bh-const-14': ('finished building', 0, 'finished building, flat roof'),
    'bh-const-15': ('active building site', 0, 'new townhouse rows on an unpaved road; most of the polygon is woodland'),
    'bh-const-16': ('finished building', 0, 'finished student residence blocks (relation, point only)'),
    'bh-const-17': ('finished building', 0, 'finished building, white roof'),
    'bh-const-18': ('vacant or rubble lot', 0, 'grass and trees; old foundation grid at the north edge'),
    'bh-const-19': ('finished building', 0, 'finished buildings'),
    'bh-const-20': ('other', 0, 'completed roofed structure (reservoir or shed) and grass beds; not a building site'),
    'bh-brown-21': ('finished building', 0, 'new building in the middle, grass strips on both sides'),
    'bh-brown-22': ('vacant or rubble lot', 0, 'grass lot'),
}


def wilson(k, n, z=1.96):
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0, c - h), min(1, c + h)


def fisher_two_sided(a, b, c, d):
    """2x2 Fisher exact test, two-sided, by summing tables no more likely than the observed one."""
    n1, n2, m1 = a + b, c + d, a + c
    N = n1 + n2
    lc = lambda n, k: math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
    pr = lambda x: math.exp(lc(n1, x) + lc(n2, m1 - x) - lc(N, m1))
    p0 = pr(a)
    return min(1.0, sum(pr(x) for x in range(max(0, m1 - n2), min(n1, m1) + 1) if pr(x) <= p0 * (1 + 1e-9)))


def report():
    rows = json.loads((IMG / "sample.json").read_text())
    missing = [r["id"] for r in rows if r["id"] not in LABELS]
    assert not missing, f"unlabelled: {missing}"
    for r in rows:
        r["label"], r["derelict"], r["note"] = LABELS[r["id"]]
        assert r["label"] in LABEL_SET, r
        r["still_as_tagged"] = int(r["label"] == GOOD[r["kind"]])
        r["as_tagged_or_derelict"] = int(r["still_as_tagged"] or r["derelict"])
        # imagery taken before the last OSM edit: the photo may show the state the mapper was correcting
        img_end = "2024-06-30" if r["city"] == "rio" else r["imagery_date"]
        r["imagery_before_edit"] = int(r["last_edit"] > img_end)
    cols = ["id", "city", "kind", "osm", "lat", "lon", "bbox_w_m", "bbox_h_m", "last_edit", "version", "age_y",
            "age_bin", "source", "imagery_date", "imagery_before_edit", "m_per_px", "crop_m", "label", "derelict",
            "still_as_tagged", "as_tagged_or_derelict", "note"]
    with open(HERE / "results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    print("## OSM counts (whole municipality), by age of last edit on " + TODAY.isoformat() + "\n")
    print("| city | kind | n | <2 y | 2-5 y | >5 y | median age (y) |\n|---|---|---|---|---|---|---|")
    for city in CITIES:
        els = load(city)["elements"]
        for kind in ("construction", "brownfield"):
            k = [e for e in els if e["kind"] == kind]
            bins = [sum(e["age_bin"] == b for e in k) for b in ("<2 y", "2-5 y", ">5 y")]
            med = sorted(e["age_y"] for e in k)[len(k) // 2] if k else float("nan")
            print(f"| {city} | {kind} | {len(k)} | {bins[0]} | {bins[1]} | {bins[2]} | {med:.1f} |")

    print("\n## Labels\n")
    print("| city | kind | n | " + " | ".join(LABEL_SET) + " | of which derelict |\n|---|---|---|" + "---|" * (len(LABEL_SET) + 1))
    for city in ("rio", "bh"):
        for kind in ("construction", "brownfield"):
            g = [r for r in rows if r["city"] == city and r["kind"] == kind]
            print(f"| {city} | {kind} | {len(g)} | " + " | ".join(str(sum(r['label'] == l for r in g)) for l in LABEL_SET)
                  + f" | {sum(r['derelict'] for r in g)} |")

    def table(field, title, subset=lambda r: True):
        print(f"\n## {title}\n")
        print("| kind | city | age of last edit | n | yes | share | 95 % CI |\n|---|---|---|---|---|---|---|")
        for kind in ("construction", "brownfield"):
            for city in ("rio", "bh", "both"):
                for b in ("<2 y", "2-5 y", ">5 y", "all"):
                    g = [r for r in rows if subset(r) and r["kind"] == kind and (city == "both" or r["city"] == city)
                         and (b == "all" or r["age_bin"] == b)]
                    if not g:
                        continue
                    k = sum(r[field] for r in g)
                    lo, hi = wilson(k, len(g))
                    print(f"| {kind} | {city} | {b} | {len(g)} | {k} | {k / len(g):.0%} | {lo:.0%}-{hi:.0%} |")

    table("still_as_tagged", "Still as tagged (construction: active building site; brownfield: vacant or rubble lot)")
    table("as_tagged_or_derelict", "Still as tagged or derelict (abandoned / unfinished structure counted as a hit)")
    table("still_as_tagged", "Still as tagged, leaving out sites whose last OSM edit is after the imagery",
          lambda r: not r["imagery_before_edit"])

    print("\n## Tests (cities pooled; Fisher exact, two-sided)\n")
    for kind, cut in (("construction", 2), ("construction", 5), ("brownfield", 2)):
        g = [r for r in rows if r["kind"] == kind]
        new = [r for r in g if r["age_y"] < cut]
        old = [r for r in g if r["age_y"] >= cut]
        a, c = sum(r["still_as_tagged"] for r in new), sum(r["still_as_tagged"] for r in old)
        print(f"- {kind}, last edit <{cut} y {a}/{len(new)} vs >={cut} y {c}/{len(old)}: "
              f"p = {fisher_two_sided(a, len(new) - a, c, len(old) - c):.3f}")


if __name__ == "__main__":
    {"fetch": fetch, "crops": crops, "report": report}[sys.argv[1]]()
