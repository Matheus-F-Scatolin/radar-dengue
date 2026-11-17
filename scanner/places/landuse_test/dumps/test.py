"""Are OSM dumps/landfills and recycling/transfer points right, and does OSM cover irregular dumps at all?

Stages (run in order; each caches its output in images/, which is gitignored):
  osm       one Overpass query per city (BH, SP, Rio): every landuse=landfill, amenity=waste_transfer_station and
            amenity=recycling + recycling_type=centre in the municipality, `out center meta tags` (the same tag
            set scan.osm_points() turns into "landfill" and "recycling"; Overpass keeps the last verbosity
            word, `tags`, so no edit metadata comes back). Also counts tags the scanner ignores
            (amenity=waste_disposal, any *dump* key) as a coverage check. User names/uids are dropped.
  sample    all landfills + a seeded sample (seed 0) of up to 15 recycling/transfer per city; one more
            Overpass call per city for their outline (`out geom`).
  img       one crop per sampled element, outline in yellow, Overpass center as a red cross. SP: GeoSampa
            ORTO_RGB_2020 WMS; Rio: IPP Mosaico_2024 exportImage; BH: Esri World Imagery tiles (cap 100 new
            tiles, cached in scanner/cache). Contact sheets in images/sheet_<city>_<n>.jpg.
  zoom      SP/Rio close-ups (70 m) of the smaller sampled elements.
  official  open official layers of irregular dump points and waste facilities, compared with OSM by distance.
  report    joins the hand labels below into results.csv and prints the tables used in results.md.

Run: .venv/bin/python -I scanner/places/landuse_test/dumps/test.py STAGE
"""
import csv
import json
import math
import random
import sys
import time
import urllib.parse
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
IMG = HERE / "images"
SCANNER = HERE.parents[2]
sys.path.insert(0, str(SCANNER))
sys.path.insert(0, str(SCANNER / "eval"))
import scan  # noqa: E402
import common  # noqa: E402

CITIES = {  # IBGE municipality code
    "bh": ("Belo Horizonte", "3106200"),
    "sp": ("Sao Paulo", "3550308"),
    "rio": ("Rio de Janeiro", "3304557"),
}
SEED, N_REC = 0, 15
ESRI_CAP = 100
GEOSAMPA_WMS = "https://raster.geosampa.prefeitura.sp.gov.br/geoserver/geoportal/wms"
GEOSAMPA_WFS = "https://wfs.geosampa.prefeitura.sp.gov.br/geoserver/ows"
RIO_IMG = "https://pgeo3.rio.rj.gov.br/arcgis/rest/services/Imagens/Mosaico_2024/ImageServer/exportImage"
RIO_ECO = ("https://pgeo3.rio.rj.gov.br/arcgis/rest/services/Hosted/2025_Ecopontos_Inaugurados_DLU_Visualizacao/"
           "FeatureServer/0/query")
BH_WFS = "https://geoservicos.pbh.gov.br/geoserver/wfs"
_last = [0.0]


def fetch(url, sleep=1.0):
    """Municipal servers. certifi's CA bundle: Python's default store fails on the GeoSampa/IPP chains here."""
    import ssl
    import urllib.request
    import certifi
    time.sleep(sleep)
    _n[0] += 1
    req = urllib.request.Request(url, headers=common.UA)
    with urllib.request.urlopen(req, timeout=120, context=ssl.create_default_context(cafile=certifi.where())) as r:
        return r.read(), r.headers.get("Content-Type", "")


_n = [0]


def overpass(q):
    wait = 2.0 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    body = urllib.parse.urlencode({"data": q}).encode()
    for i, url in enumerate(scan.OVERPASS):
        try:
            js = json.loads(scan.get(url, body, timeout=90))
            break
        except Exception as e:
            print("overpass fail", url, e)
            time.sleep(2)
            if i == len(scan.OVERPASS) - 1:
                raise
    _last[0] = time.time()
    return js


def kind_of(t):
    """Same mapping as scan.osm_points() for the tags queried here."""
    if t.get("landuse") == "landfill":
        return "landfill"
    if t.get("amenity") == "waste_transfer_station":
        return "transfer"
    if t.get("amenity") == "recycling" and t.get("recycling_type") == "centre":
        return "recycling"
    return "other"


def stage_osm():
    for city, (_, code) in CITIES.items():
        p = IMG / f"osm_{city}.json"
        if p.exists():
            continue
        q = f"""[out:json][timeout:180];
area["IBGE:GEOCODIGO"="{code}"]["admin_level"="8"]->.a;
(
 nwr(area.a)[landuse=landfill];
 nwr(area.a)[amenity=waste_transfer_station];
 nwr(area.a)[amenity=recycling][recycling_type=centre];
 nwr(area.a)[amenity=waste_disposal];
 nwr(area.a)[~"dump"~"."];
);
out center meta tags;"""
        js = overpass(q)
        for el in js["elements"]:
            el.pop("user", None)
            el.pop("uid", None)
        p.write_text(json.dumps(js))
        print(city, len(js["elements"]), Counter(kind_of(e.get("tags", {})) for e in js["elements"]))


def load_osm(city):
    els = json.loads((IMG / f"osm_{city}.json").read_text())["elements"]
    for e in els:
        c = e.get("center") or {"lat": e.get("lat"), "lon": e.get("lon")}
        e["clat"], e["clon"] = c["lat"], c["lon"]
        e["kind"] = kind_of(e.get("tags", {}))
        e["key"] = f"{e['type']}/{e['id']}"
    return els


def sampled(city):
    els = load_osm(city)
    lf = sorted([e for e in els if e["kind"] == "landfill"], key=lambda e: e["key"])
    rec = sorted([e for e in els if e["kind"] in ("recycling", "transfer")], key=lambda e: e["key"])
    rec = random.Random(SEED).sample(rec, min(N_REC, len(rec)))
    return lf + rec


def stage_sample():
    for city in CITIES:
        p = IMG / f"geom_{city}.json"
        if p.exists():
            continue
        s = sampled(city)
        ids = {"way": [], "relation": []}
        for e in s:
            if e["type"] in ids:
                ids[e["type"]].append(str(e["id"]))
        parts = [f"{'way' if t == 'way' else 'rel'}(id:{','.join(v)});" for t, v in ids.items() if v]
        geom = {}
        if parts:
            js = overpass(f"[out:json][timeout:120];({''.join(parts)});out geom;")
            for el in js["elements"]:
                rings = []
                if el["type"] == "way":
                    rings.append([(g["lat"], g["lon"]) for g in el["geometry"]])
                else:
                    for m in el.get("members", []):
                        if m.get("geometry"):
                            rings.append([(g["lat"], g["lon"]) for g in m["geometry"]])
                geom[f"{el['type']}/{el['id']}"] = rings
        p.write_text(json.dumps(geom))
        print(city, len(s), "sampled,", len(geom), "outlines")


# ---------- imagery ----------

def esri_window(lat, lon, half_m, budget):
    """BH: Esri tiles via scan's tile URL and cache dir; pick the zoom so the crop is <= ~640 px wide."""
    z = 18
    while z > 14 and 2 * half_m / common.mpp_at(lat, z) > 640:
        z -= 1
    win = common.window(lat, lon, half_m, z)
    d = scan.CACHE / f"esri{z}"
    d.mkdir(parents=True, exist_ok=True)
    tx0, ty0 = win["ox"] // 256, win["oy"] // 256
    tx1, ty1 = (win["ox"] + win["w"]) // 256, (win["oy"] + win["h"]) // 256
    need = [(x, y) for x in range(tx0, tx1 + 1) for y in range(ty0, ty1 + 1) if not (d / f"{x}_{y}.jpg").exists()]
    if budget["esri"] + len(need) > ESRI_CAP:
        return None, win
    for x, y in need:
        (d / f"{x}_{y}.jpg").write_bytes(scan.get(f"{scan.ESRI}/tile/{z}/{y}/{x}"))
        budget["esri"] += 1
    im, _ = common.esri_cached_mosaic(win)
    return im, win


def muni_window(city, lat, lon, half_m, budget, z=19):
    """SP/Rio: one request per site, server-resampled to <= 1024 px."""
    while z > 13 and 2 * half_m / common.mpp_at(lat, z) > 1024:
        z -= 1
    win = common.window(lat, lon, half_m, z)
    x0, y0, x1, y1 = win["bbox3857"]
    p = IMG / "cache" / f"{city}_{z}_{win['ox']}_{win['oy']}_{win['w']}x{win['h']}.jpg"
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        if city == "sp":
            q = dict(SERVICE="WMS", REQUEST="GetMap", VERSION="1.3.0", LAYERS="ORTO_RGB_2020", STYLES="",
                     FORMAT="image/jpeg", WIDTH=win["w"], HEIGHT=win["h"], BBOX=f"{x0},{y0},{x1},{y1}", CRS="EPSG:3857")
            url = f"{GEOSAMPA_WMS}?{urllib.parse.urlencode(q)}"
        else:
            q = dict(bbox=f"{x0},{y0},{x1},{y1}", bboxSR=3857, imageSR=3857, size=f"{win['w']},{win['h']}",
                     format="jpg", compressionQuality=90, interpolation="RSP_BilinearInterpolation", f="image")
            url = f"{RIO_IMG}?{urllib.parse.urlencode(q)}"
        data, ctype = fetch(url, 0.5)
        if not ctype.startswith("image"):
            raise RuntimeError(f"{city} imagery returned {ctype}: {data[:200]!r}")
        p.write_bytes(data)
    im = cv2.imdecode(np.frombuffer(p.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
    return im, win


def to_px(win, lat, lon):
    gx, gy = scan.global_px(lat, lon, win["z"])
    return int(round(gx - win["ox"])), int(round(gy - win["oy"]))


def extent_m(rings, lat):
    pts = [p for r in rings for p in r]
    if not pts:
        return 0.0
    la = [p[0] for p in pts]
    lo = [p[1] for p in pts]
    return max((max(la) - min(la)) * 111320, (max(lo) - min(lo)) * 111320 * math.cos(math.radians(lat)))


def point_in_rings(lat, lon, rings):
    """Even-odd rule over all closed rings (outer and inner members of a multipolygon)."""
    inside = False
    for r in rings:
        if len(r) < 3 or r[0] != r[-1]:
            continue
        for (a1, o1), (a2, o2) in zip(r, r[1:]):
            if (a1 > lat) != (a2 > lat) and lon < (o2 - o1) * (lat - a1) / (a2 - a1) + o1:
                inside = not inside
    return inside


def stage_img():
    budget = {"esri": 0}
    for city in CITIES:
        geom = json.loads((IMG / f"geom_{city}.json").read_text())
        cells, ids = [], []
        for i, e in enumerate(sampled(city)):
            rings = geom.get(e["key"], [])
            half = max(80.0, 0.65 * extent_m(rings, e["clat"]))
            if city == "bh":
                im, win = esri_window(e["clat"], e["clon"], half, budget)
                if im is None:
                    print("esri cap reached, skip", e["key"])
                    continue
            else:
                im, win = muni_window(city, e["clat"], e["clon"], half, budget)
            im = im.copy()
            for r in rings:
                pts = np.array([to_px(win, a, o) for a, o in r], np.int32)
                cv2.polylines(im, [pts], r[0] == r[-1], (0, 255, 255), max(1, im.shape[1] // 400), cv2.LINE_AA)
            cx, cy = to_px(win, e["clat"], e["clon"])
            cv2.drawMarker(im, (cx, cy), (0, 0, 255), cv2.MARKER_CROSS, max(12, im.shape[1] // 25), 2)
            im = cv2.resize(im, (420, 420), interpolation=cv2.INTER_AREA)
            cv2.putText(im, f"{2 * half:.0f} m", (6, 410), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
            cells.append(im)
            ids.append(f"{city}{i:02d} {e['kind']} {e['key']}")
        for k in range(0, len(cells), 9):
            common.sheet(cells[k:k + 9], ids[k:k + 9], cols=3, path=IMG / f"sheet_{city}_{k // 9}.jpg")
        print(city, len(cells), "crops")
    print("new Esri tiles:", budget["esri"], "municipal requests:", _n[0])


def stage_zoom():
    """SP/Rio: a 70 m close-up (zoom 20, ~0.14 m/px) of every sampled element under 250 m across, to read what
    is on the ground (bales, scrap, skips, bare waste)."""
    for city in ("sp", "rio"):
        geom = json.loads((IMG / f"geom_{city}.json").read_text())
        cells, ids = [], []
        for i, e in enumerate(sampled(city)):
            rings = geom.get(e["key"], [])
            if extent_m(rings, e["clat"]) > 250:
                continue
            im, win = muni_window(city, e["clat"], e["clon"], 35, {}, z=20)
            im = im.copy()
            for r in rings:
                pts = np.array([to_px(win, a, o) for a, o in r], np.int32)
                cv2.polylines(im, [pts], r[0] == r[-1], (0, 255, 255), 1, cv2.LINE_AA)
            cx, cy = to_px(win, e["clat"], e["clon"])
            cv2.drawMarker(im, (cx, cy), (0, 0, 255), cv2.MARKER_CROSS, 24, 2)
            cells.append(cv2.resize(im, (420, 420), interpolation=cv2.INTER_AREA))
            ids.append(f"{city}{i:02d} {e['kind']} 70 m")
        for k in range(0, len(cells), 9):
            common.sheet(cells[k:k + 9], ids[k:k + 9], cols=3, path=IMG / f"zoom_{city}_{k // 9}.jpg")
        print(city, len(cells), "close-ups")
    print("municipal requests:", _n[0])


# ---------- official layers ----------

def fetch_json(url):
    return json.loads(fetch(url)[0])


def dist_to_nearest(pts, lat, lon):
    return min((scan.dist_m(lat, lon, a, b) for a, b in pts), default=float("inf"))


def stage_official():
    """Fetch a few open official layers (coordinates only, no address fields kept) and compare with OSM."""
    out = {}
    p = IMG / "official.json"
    if p.exists():
        out = json.loads(p.read_text())
    sp_layers = ["geoportal:ponto_revitalizado", "geoportal:ecoponto", "geoportal:estacao_transbordo",
                 "geoportal:aterro_sanitario", "geoportal:aterro_rcc", "geoportal:central_triagem_cooperativa"]
    for lay in sp_layers:
        if lay in out:
            continue
        q = dict(service="WFS", version="2.0.0", request="GetFeature", typeNames=lay, srsName="EPSG:4326",
                 outputFormat="application/json")
        js = fetch_json(f"{GEOSAMPA_WFS}?{urllib.parse.urlencode(q)}")
        feats = []
        for f in js["features"]:
            g = f["geometry"]
            if not g:
                continue
            c = np.array(_coords(g))
            pr = f.get("properties", {})
            st = next((v for k, v in pr.items() if k.startswith("tx_status")), None)
            # facility names only (public sites); ponto_revitalizado keeps no address
            nm = next((v for k, v in pr.items() if k.startswith("nm_") and k[3:] in lay.split(":")[1]), None)
            feats.append(dict(lat=float(c[:, 1].mean()), lon=float(c[:, 0].mean()), geom=g["type"],
                              status=st, date=pr.get("tx_data_referencia"), name=nm))
        out[lay] = dict(city="sp", n=len(feats), feats=feats, fields=sorted(js["features"][0]["properties"]) if js["features"] else [])
        print(lay, len(feats))
    if "rio:ecopontos" not in out:
        q = dict(where="1=1", outFields="*", returnGeometry="true", outSR=4326, f="json")
        js = fetch_json(f"{RIO_ECO}?{urllib.parse.urlencode(q)}")
        feats = [dict(lat=f["geometry"]["y"], lon=f["geometry"]["x"]) for f in js["features"] if f.get("geometry")]
        out["rio:ecopontos"] = dict(city="rio", n=len(feats), feats=feats, fields=[a["name"] for a in js.get("fields", [])])
        print("rio ecopontos", len(feats))
    if "bh:URPV" not in out:
        q = dict(service="WFS", version="2.0.0", request="GetFeature", typeNames="ide_bhgeo:URPV", srsName="EPSG:4326",
                 outputFormat="application/json")
        js = fetch_json(f"{BH_WFS}?{urllib.parse.urlencode(q)}")
        feats = []
        for f in js["features"]:
            c = np.array(_coords(f["geometry"]))
            lat, lon = float(c[:, 1].mean()), float(c[:, 0].mean())
            if abs(lat) > 90:  # axis order flipped
                lat, lon = lon, lat
            feats.append(dict(lat=lat, lon=lon))
        out["bh:URPV"] = dict(city="bh", n=len(feats), feats=feats, fields=sorted(js["features"][0]["properties"]))
        print("bh URPV", len(feats))
    p.write_text(json.dumps(out))
    compare(out)


def _coords(g):
    if g["type"] == "Point":
        return [g["coordinates"][:2]]
    flat = []

    def walk(c):
        if isinstance(c[0], (int, float)):
            flat.append(c[:2])
        else:
            for x in c:
                walk(x)
    walk(g["coordinates"])
    return flat


def compare(out):
    """For each official layer: share of its points with an OSM element (scanner tag set) within 50/100/250 m."""
    rows = []
    osm = {c: [(e["clat"], e["clon"], e["kind"]) for e in load_osm(c) if e["kind"] != "other"] for c in CITIES}
    for lay, d in out.items():
        pts = [(a, b) for a, b, _ in osm[d["city"]]]
        ds = [dist_to_nearest(pts, f["lat"], f["lon"]) for f in d["feats"]]
        n = len(ds)
        rows.append(dict(layer=lay, n=n, **{f"osm_le_{k}m": sum(x <= k for x in ds) for k in (50, 100, 250)}))
        # and the other way: OSM elements with an official point nearby
    for r in rows:
        print(r)
    # OSM -> official facilities
    for city, lays in (("sp", ["geoportal:ecoponto", "geoportal:estacao_transbordo", "geoportal:aterro_sanitario",
                               "geoportal:aterro_rcc", "geoportal:central_triagem_cooperativa", "geoportal:ponto_revitalizado"]),
                       ("rio", ["rio:ecopontos"]), ("bh", ["bh:URPV"])):
        off = [(f["lat"], f["lon"]) for lay in lays for f in out[lay]["feats"]]
        for kind in ("landfill", "recycling", "transfer"):
            ds = [dist_to_nearest(off, a, b) for a, b, k in osm[city] if k == kind]
            if ds:
                print(city, kind, "n", len(ds), "official<=100m", sum(x <= 100 for x in ds), "<=250m", sum(x <= 250 for x in ds))
    # landfill layers: nearest OSM landfill (any kind) by centre distance
    for lay in ("geoportal:aterro_sanitario", "geoportal:aterro_rcc", "geoportal:estacao_transbordo"):
        for f in out[lay]["feats"]:
            dl = dist_to_nearest([(a, b) for a, b, k in osm["sp"] if k == "landfill"], f["lat"], f["lon"])
            da = dist_to_nearest([(a, b) for a, b, k in osm["sp"]], f["lat"], f["lon"])
            print(" ", lay, f["name"], f["status"], f["geom"], f"nearest OSM landfill {dl:.0f} m, any {da:.0f} m")
    print("ponto_revitalizado status:", Counter(f["status"] for f in out["geoportal:ponto_revitalizado"]["feats"]),
          Counter(f["date"] for f in out["geoportal:ponto_revitalizado"]["feats"]))
    # seeded sample of irregular-dump points for an imagery look
    rv = out["geoportal:ponto_revitalizado"]["feats"]
    s = random.Random(SEED).sample(rv, 9)
    budget = {}
    cells, ids = [], []
    for i, f in enumerate(s):
        im, win = muni_window("sp", f["lat"], f["lon"], 40, budget)
        im = im.copy()
        cx, cy = to_px(win, f["lat"], f["lon"])
        cv2.drawMarker(im, (cx, cy), (0, 0, 255), cv2.MARKER_CROSS, 30, 2)
        cells.append(cv2.resize(im, (420, 420), interpolation=cv2.INTER_AREA))
        dn = dist_to_nearest([(a, b) for a, b, _ in osm["sp"]], f["lat"], f["lon"])
        ids.append(f"pv{i} {f['status']} osm {dn:.0f} m")
    common.sheet(cells, ids, cols=3, path=IMG / "sheet_sp_ponto_revitalizado.jpg")


# ---------- labels (filled after looking at the contact sheets) ----------
# key -> (label, center_on_site, note). Labels: active_landfill, closed_landfill, transfer_station,
# recycling_depot, irregular_dump, other, unclear. center_on_site: yes / no / edge / na (no outline, judged by eye).
LABELS = {
    # BH, Esri World Imagery
    "way/28908745": ("closed_landfill", "yes", "BH's old sanitary landfill (CTRS BR-040); terraced, capped benches, some bare earthworks"),
    "way/327005314": ("recycling_depot", "yes", "waste-picker association shed along a rail line; materials and a blue tarp in the yard"),
    "way/660153957": ("recycling_depot", "yes", "warehouse of the same association; roof only, identity from tags"),
    "node/2425615808": ("other", "edge", "state waste education/reference centre; point on a car park beside a large hall"),
    # SP, GeoSampa ORTO_RGB_2020
    "way/1042012983": ("active_landfill", "edge", "named after the old Sitio Sao Joao landfill (closed), but bare benches and haul roads look like the active CTL next door; point on woodland at the edge of the bare area"),
    "way/123656434": ("closed_landfill", "yes", "grassed, terraced mound inside a dense neighbourhood; point near the inner edge of a U-shaped outline"),
    "way/126052474": ("closed_landfill", "yes", "Santo Amaro landfill, wooded over, by the Pinheiros river"),
    "way/573339623": ("unclear", "yes", "named 'Waste Depository'; wooded slope with bare patches, no waste visible in 2020"),
    "way/573355319": ("other", "no", "named 'Waste'; strip over houses along a canalised stream; point on a roof"),
    "way/573355327": ("unclear", "yes", "named 'Waste Depository'; tiny outline on trampled bare ground on a scrub slope; a little rubbish 20 m away"),
    "way/573691031": ("other", "no", "named 'Waste'; scrub slope plus a building; point on the roof; no waste visible"),
    "way/848046911": ("active_landfill", "yes", "construction-waste landfill (UVR Grajau): bare terraced benches"),
    "way/1219761507": ("unclear", "yes", "untagged industrial roof; nothing visible"),
    "way/718956960": ("recycling_depot", "yes", "small yard with piled sacks and material beside a stream"),
    "way/1234160588": ("recycling_depot", "yes", "yard full of big bags of sorted material"),
    "node/11853672621": ("recycling_depot", "edge", "ecoponto; point on the street, the yard with skips is ~15 m away"),
    "node/5746775589": ("recycling_depot", "yes", "ecoponto; small yard with containers"),
    "way/1353509944": ("unclear", "yes", "ecoponto under a viaduct; the deck hides it"),
    "way/1350812998": ("recycling_depot", "yes", "yard with scrap and sorted piles"),
    "way/1231714127": ("recycling_depot", "yes", "ecoponto; small paved yard with a skip"),
    "relation/10474930": ("recycling_depot", "yes", "corner yard with material piles and a small truck"),
    "way/1349780108": ("recycling_depot", "yes", "yard with mixed material piles"),
    "way/1043494326": ("recycling_depot", "yes", "shop roof; a yard with sorted material is next door, outside the outline"),
    "way/1425645711": ("recycling_depot", "yes", "named as a scrap yard (ferro-velho); yard full of scrap"),
    "node/5551459081": ("other", "yes", "organic-waste composting greenhouse on a campus"),
    "way/940186038": ("recycling_depot", "yes", "ecoponto; walled lot, skips at the far end, point on trees"),
    "node/4454975719": ("unclear", "edge", "point on a pavement corner; a yard with material is ~20 m behind"),
    # Rio, IPP Mosaico_2024
    "way/1105254247": ("transfer_station", "yes", "tagged landfill; city cleaning yard with a shed, collection trucks and loose waste on the ground"),
    "way/1378108560": ("irregular_dump", "yes", "local mapper calls it a 'lixao'; mixed waste at a road end in a hillside community (could be an informal drop point the city collects from)"),
    "way/228765389": ("other", "yes", "tagged landfill; walled truck and container parking yard by a highway"),
    "way/286003851": ("recycling_depot", "yes", "tagged landfill; scrap yard by the railway, piles of scrap and mixed waste on bare ground"),
    "way/316533471": ("recycling_depot", "yes", "tagged landfill but named ecoponto; small yard with skips and material"),
    "way/375443215": ("closed_landfill", "yes", "Gericino, closed 2014; grassed mound"),
    "way/1286087089": ("recycling_depot", "yes", "large shed with skips alongside and scrap in the yard"),
    "way/1290922936": ("other", "yes", "local office of the city cleaning company; roof and a tree"),
    "node/11968940882": ("other", "edge", "same office as the way above (duplicate); point on the street edge"),
    "node/12453508850": ("recycling_depot", "yes", "yard with piles of white sacks and mixed material"),
    "way/1015884114": ("other", "yes", "tagged transfer station; garage for collection trucks, no waste piles"),
    "way/1000399055": ("other", "no", "tagged transfer station; outline covers apartment towers"),
    "node/7838324422": ("transfer_station", "yes", "same cleaning yard as way/1105254247 (duplicate)"),
    "way/1559345321": ("irregular_dump", "yes", "tagged transfer station; tiny outline on a canal bank with piled bags and waste around a tent"),
    "way/544008338": ("other", "yes", "tagged transfer station; city cleaning company yard with garages, one truck, no waste visible"),
    "node/12453514131": ("unclear", "no", "point on a roof; scrap in a yard ~30 m away"),
    "node/12448626561": ("recycling_depot", "yes", "yard with piles of white sacks and material"),
    "way/1225805938": ("unclear", "yes", "tagged transfer station; large roofed sheds and parking"),
    "way/290282439": ("recycling_depot", "yes", "large scrap yard"),
    "node/12448626550": ("unclear", "no", "point on a building roof by the street"),
    "way/384460873": ("transfer_station", "yes", "small walled yard with orange skips (could be an ecoponto)"),
}


def stage_report():
    rows = []
    for city in CITIES:
        geom = json.loads((IMG / f"geom_{city}.json").read_text())
        for i, e in enumerate(sampled(city)):
            t = e.get("tags", {})
            rings = geom.get(e["key"], [])
            closed = [r for r in rings if len(r) > 3 and r[0] == r[-1]]
            inside = point_in_rings(e["clat"], e["clon"], closed) if closed else None
            lab, on, note = LABELS.get(e["key"], ("", "", ""))
            rows.append(dict(id=f"{city}{i:02d}", city=city, osm=f"https://www.openstreetmap.org/{e['key']}",
                             osm_type=e["type"], osm_kind=e["kind"], scanner_label=scan.KINDS["landfill" if e["kind"] == "landfill" else "recycling"]["rotulo"],
                             tags=";".join(f"{k}={v}" for k, v in sorted(t.items())
                                           if k in ("landuse", "amenity", "recycling_type", "landfill:type", "operator:type",
                                                    "disused", "abandoned", "end_date", "informal", "waste", "recycling:scrap_metal")),
                             has_name=int(bool(t.get("name"))),
                             lat=round(e["clat"], 6), lon=round(e["clon"], 6), extent_m=round(extent_m(rings, e["clat"])),
                             center_inside_outline={True: "yes", False: "no", None: "not computed" if rings else "no outline"}[inside],
                             label=lab, center_on_site=on, note=note))
    cols = list(rows[0])
    with open(HERE / "results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    for city in CITIES:
        els = load_osm(city)
        print(city, "census", Counter(e["kind"] for e in els))
        other = [e for e in els if e["kind"] == "other"]
        print("  other tags:", Counter(tuple(sorted((k, v) for k, v in e["tags"].items()
                                                     if k in ("amenity", "landuse") or "dump" in k)) for e in other))
    for city in CITIES:
        r = [x for x in rows if x["city"] == city]
        print(city, Counter((x["osm_kind"], x["label"]) for x in r))
        print("  center:", Counter((x["osm_kind"], x["center_on_site"]) for x in r))
        print("  inside outline:", Counter((x["osm_kind"], x["center_inside_outline"]) for x in r))


if __name__ == "__main__":
    {"osm": stage_osm, "sample": stage_sample, "img": stage_img, "zoom": stage_zoom, "official": stage_official,
     "report": stage_report}[sys.argv[1]]()
