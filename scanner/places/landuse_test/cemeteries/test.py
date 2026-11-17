"""Are cemeteries identified correctly? OSM (scan.osm_points' tags) and places.py, against official lists.

Cities: Belo Horizonte, São Paulo, Rio de Janeiro (municipalities). See results.md for method and sources.

    .venv/bin/python -I scanner/places/landuse_test/cemeteries/test.py           # fetch (cached), match, report
    .venv/bin/python -I scanner/places/landuse_test/cemeteries/test.py --images  # also build contact sheets

Downloads are cached in images/raw/ (gitignored); delete a file there to refetch it. Imagery goes in images/.
Labels from looking at the contact sheets are in LABELS below; results.csv is rebuilt from them.
"""
import argparse
import csv
import gzip
import json
import math
import random
import re
import ssl
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

import certifi
import numpy as np
from pyproj import Transformer

HERE = Path(__file__).resolve().parent
SCANNER = HERE.parents[2]
sys.path.insert(0, str(SCANNER))
sys.path.insert(0, str(SCANNER / "eval"))
import scan  # noqa: E402
import places  # noqa: E402

# GeoSampa's chain (Sectigo) is valid but missing from this Python's default store; verify with certifi, as
# scanner/eval/sp/build.py does. Verification stays on.
ssl._create_default_https_context = lambda: ssl.create_default_context(cafile=certifi.where())

RAW = HERE / "images" / "raw"
IMG = HERE / "images"
UA = {"User-Agent": "radar-dengue-eval/0.1"}
MATCH_M = 100          # recall: an OSM cemetery containing or within this distance of the official one
SAMPLE_MAX, SEED = 15, 0
TO_UTM = Transformer.from_crs(4326, 31983, always_xy=True)   # all three cities are in UTM 23S
TO_LL = Transformer.from_crs(31983, 4326, always_xy=True)

CITIES = {
    "bh": dict(name="Belo Horizonte", ibge="3106200"),
    "sp": dict(name="São Paulo", ibge="3550308"),
    "rio": dict(name="Rio de Janeiro", ibge="3304557"),
}

PBH_CKAN = "https://dados.pbh.gov.br/api/3/action/package_show?id="
GEOSAMPA_WFS = ("https://wfs.geosampa.prefeitura.sp.gov.br/geoserver/geoportal/wfs?service=WFS&version=2.0.0"
                "&request=GetFeature&typeNames=geoportal:equipamento_cemiterio&outputFormat=application/json")

# Rio: no official layer with geometry was found (data.rio, pgeo3). The reference is the list of the 13 public
# cemeteries in the municipal price table, Resolução SMIHC nº 34 de 29/12/2020 (Diário Oficial do Município),
# plus the two private cemeteries it names. Names only. An OSM cemetery matches when (a) its folded name matches
# `rx` (and, if `need_b`, its point lies in one of `bairros`), or (b) it has no name and its point lies in one of
# `bairros` (IPP's official bairro polygons). Bairros are where the cemetery's own name or common usage puts it.
# Two were widened after a first run, and results.md says so: Jardim da Saudade Paciência's OSM polygon lies in
# the Santa Cruz bairro (it is on the border), and Murundu (Realengo) is described as "between Bangu and
# Realengo", which is Padre Miguel.
# key: (official name, rx, bairros, need_b, kind)
RIO_OFFICIAL = {
    "sao_joao_batista": ("São João Batista", r"sao joao batista", ["Botafogo"], False, "public"),
    "sao_francisco_xavier": ("São Francisco Xavier (Caju)", r"sao francisco xavier", ["Caju"], False, "public"),
    "inhauma": ("Inhaúma", r"inhauma", ["Inhaúma"], False, "public"),
    "iraja": ("Irajá", r"iraja", ["Irajá"], False, "public"),
    "ilha_governador": ("Ilha do Governador (Cacuia)", r"cacuia|ilha do governador", ["Cacuia"], False, "public"),
    "jacarepagua": ("Jacarepaguá", r"jacarepagua", ["Pechincha", "Taquara", "Tanque", "Freguesia (Jacarepaguá)"], False, "public"),
    "campo_grande": ("Campo Grande", r"campo grande", ["Campo Grande"], False, "public"),
    "paqueta": ("Paquetá", r"paqueta", ["Paquetá"], False, "public"),
    "piabas": ("Piabas", r"piabas", [], False, "public"),
    "ricardo_albuquerque": ("Ricardo de Albuquerque", r"ricardo de albuquerque", ["Ricardo de Albuquerque"], False, "public"),
    "realengo": ("Realengo", r"realengo|murundu", ["Realengo", "Padre Miguel"], False, "public"),
    "santa_cruz": ("Santa Cruz", r"santa cruz", ["Santa Cruz"], False, "public"),
    "guaratiba": ("Guaratiba", r"guaratiba", ["Guaratiba", "Pedra de Guaratiba", "Barra de Guaratiba"], False, "public"),
    "jds_paciencia": ("Jardim da Saudade - Paciência", r"jardim da saudade", ["Paciência", "Santa Cruz"], True, "private"),
    "jds_sulacap": ("Jardim da Saudade - Sulacap", r"jardim da saudade", ["Jardim Sulacap"], True, "private"),
}
RIO_BAIRROS = ("https://pgeo3.rio.rj.gov.br/arcgis/rest/services/Cartografia/Limites_administrativos/MapServer/4/"
               "query?where=1%3D1&outFields=nome&outSR=31983&f=json")


# ---------- labels from imagery (filled in after looking at the contact sheets) ----------
# key: "<city>:<item id>" -> (label, note). label: cemetery / not / unclear. Item ids are the OSM type/id or
# the places.py ref. "center" entries: does the reported point fall inside or at the edge of the cemetery?
LABELS = {
    # BH, Esri World Imagery (z18). All places.py points; no unmatched OSM cemetery in BH.
    "bh:pbh:77738": ("not", "street-front building in a residential/commercial block"),
    "bh:pbh:426328": ("not", "high-rise block; an office, not a cemetery"),
    "bh:pbh:19638": ("not", "house on a residential street; same spot as two Overture points"),
    "bh:pbh:19639": ("cemetery", "entrance roundabout of Cemitério Parque da Colina, at its edge"),
    "bh:overture:f51d47ae-c8a4-4948-aa66-a5297d5c5d62": ("not", "same house as pbh:19638"),
    "bh:overture:f9e7ac8b-3b25-4a41-9c09-3141efc0ea34": ("not", "same house as pbh:19638 (duplicate Overture row)"),
    "bh:overture:e52565be-5647-41cd-a7ca-a89b6001893f": ("unclear", "houses and scrub just outside Bosque da Esperança's lawn"),
    # SP, GeoSampa ORTO_RGB_2020
    "sp:way/790565012": ("not", "unnamed strip of bare ground and scrub between two streets; no graves in 2020"),
    "sp:way/1426904207": ("unclear", "128 m2 garden plot by a church; OSM tags say Lutheran churchyard, no graves visible"),
    "sp:overture:e62f04ac-3900-4bd0-bebf-14b9fb1a04d6": ("cemetery", "chapel building of Memorial Parque das Cerejeiras"),
    "sp:overture:3a70cd53-2873-4375-b0c9-f6af5fa38d4e": ("cemetery", "among graves, Consolação / Protestantes"),
    # Rio, IPP Mosaico 2024. Unmatched OSM (all 8, fewer than 15)
    "rio:relation/7161241": ("cemetery", "graves; Memorial do Carmo, Caju (private)"),
    "rio:way/1023507203": ("unclear", "tree canopy; OSM tags say a tourist attraction (a bird memorial on Paquetá)"),
    "rio:way/142557554": ("cemetery", "graves under trees; Cemitério dos Ingleses, Gamboa (private)"),
    "rio:way/293335977": ("cemetery", "graves; Ordem da Penitência, Caju (private)"),
    "rio:way/293335980": ("cemetery", "graves; Comunal Israelita, Caju (private)"),
    "rio:way/30968597": ("cemetery", "graves; São Francisco de Paula, Catumbi (private)"),
    "rio:way/339922029": ("cemetery", "graves; a section inside São João Batista, drawn again"),
    "rio:way/419265018": ("cemetery", "graves; Israelita, Inhaúma, beside the public cemetery"),
    # Rio matched OSM (names only, so checked on imagery)
    "rio:relation/3986367": ("cemetery", "São João Batista"),
    "rio:relation/7161240": ("cemetery", "São Francisco Xavier"),
    "rio:way/1023507204": ("unclear", "polygon over forest canopy; no graves visible"),
    "rio:way/123770931": ("cemetery", "Jacarepaguá"),
    "rio:way/1391041763": ("cemetery", "Guaratiba"),
    "rio:way/176080626": ("cemetery", "lawn cemetery, Jardim da Saudade Sulacap"),
    "rio:way/23953477": ("cemetery", "Inhaúma"),
    "rio:way/265413263": ("cemetery", "Santa Cruz"),
    "rio:way/31372387": ("cemetery", "Campo Grande"),
    "rio:way/349593042": ("cemetery", "196 m2 chapel building at Irajá cemetery's gate; a second point for one cemetery"),
    "rio:way/38596003": ("cemetery", "Cacuia"),
    "rio:way/38961801": ("cemetery", "Ricardo de Albuquerque"),
    "rio:way/43024705": ("cemetery", "Irajá"),
    "rio:way/440898716": ("cemetery", "lawn cemetery, Jardim da Saudade Paciência"),
    "rio:way/45765771": ("cemetery", "graves; unnamed in OSM, in Padre Miguel (taken as Murundu / Realengo)"),
    "rio:overture:fbd0a1d8-a096-41cd-b3f5-fcd78b77cb0a": ("cemetery", "chapel buildings of Jardim da Saudade Paciência"),
    "rio:overture:4e01fe0b-6e9a-4366-92be-c544cd580ef8": ("cemetery", "among graves, Cacuia"),
}


# ---------- http ----------

def http(url, data=None, timeout=180):
    req = urllib.request.Request(url, data=data, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def cached(name, fetch):
    p = RAW / name
    if not p.exists():
        RAW.mkdir(parents=True, exist_ok=True)
        p.write_bytes(fetch())
    return p.read_bytes()


def overpass(city):
    """One query per city: the municipality boundary and every cemetery inside it, as the scanner asks
    (landuse=cemetery, amenity=grave_yard), printed once with `out center tags` (the scanner's point) and
    once with full geometry."""
    code = CITIES[city]["ibge"]
    q = f"""[out:json][timeout:240];
rel["boundary"="administrative"]["admin_level"="8"]["IBGE:GEOCODIGO"="{code}"]->.b;
.b map_to_area->.a;
(nwr(area.a)[landuse=cemetery]; nwr(area.a)[amenity=grave_yard];)->.c;
.c out center tags;
.c out geom;
.b out geom;"""
    body = urllib.parse.urlencode({"data": q}).encode()

    def fetch():
        err = None
        time.sleep(2)  # >= 2 s between Overpass calls
        for url in scan.OVERPASS:
            try:
                b = http(url, body, timeout=300)
                json.loads(b)
                return b
            except Exception as e:  # noqa: BLE001
                err = e
                time.sleep(2)
        raise RuntimeError(f"overpass failed for {city}: {err}")
    return json.loads(cached(f"osm_{city}.json", fetch))


def official_bh():
    feats = []
    for ds, idcol, namecol, kind in (("cemiterio-publico", "ID_UNIDADE", "NOME_UNIDADE", "public"),
                                     ("cemiterio-particular", "ID_CEMITERIO_PARTICULAR",
                                      "NOME_CEMITERIO_PARTICULAR", "private")):
        meta = json.loads(cached(f"pbh_{ds}.json", lambda: http(PBH_CKAN + ds)))["result"]
        res = sorted((r for r in meta["resources"] if r["format"].upper() == "CSV"), key=lambda r: r["name"])[-1]
        txt = cached(f"pbh_{res['name']}.csv", lambda: http(res["url"])).decode("utf-8-sig")
        for r in csv.DictReader(txt.splitlines(), delimiter=";"):
            feats.append(dict(id=f"pbh-{kind}:{r[idcol]}", name=r[namecol], kind=kind,
                              geom=wkt_utm(r["GEOMETRIA"]), source=res["name"]))
    return feats


def official_sp():
    js = json.loads(cached("geosampa_equipamento_cemiterio.json", lambda: http(GEOSAMPA_WFS)))
    by_name = {}
    for f in js["features"]:  # GeoSampa lists two cemeteries twice (two polygons each); merge by name
        p = f["properties"]
        rings = [np.array(r, float) for poly in _polys(f["geometry"]) for r in poly]
        n = p["nm_equipamento"].strip()
        if n in by_name:
            by_name[n]["geom"]["rings"] += rings
            by_name[n]["parts"] += 1
        else:
            by_name[n] = dict(id=f"geosampa:{p['cd_identificador']}", name=n, kind="listed",
                              geom=geom(rings), source="GeoSampa equipamento_cemiterio", parts=1)
    for v in by_name.values():
        v["geom"] = geom(v["geom"]["rings"])
    return list(by_name.values())


def rio_bairros():
    js = json.loads(cached("rio_bairros.json", lambda: http(RIO_BAIRROS)))
    return [(f["attributes"]["nome"].strip(), geom([np.array(r, float) for r in f["geometry"]["rings"]]))
            for f in js["features"]]


def _polys(g):
    return [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]


# ---------- geometry (UTM 23S metres; no shapely in .venv) ----------

def geom(rings, pts=None):
    """rings: closed (n,2) arrays, holes included, even-odd rule. pts: a bare point."""
    allv = np.vstack(rings) if rings else np.array(pts, float).reshape(1, 2)
    return dict(rings=rings, pt=None if rings else np.array(pts, float),
                bbox=(allv[:, 0].min(), allv[:, 1].min(), allv[:, 0].max(), allv[:, 1].max()))


def wkt_utm(w):
    rings = []
    for ring in re.findall(r"\(([^()]+)\)", w):
        rings.append(np.array([[float(a) for a in xy.split()] for xy in ring.split(",")], float))
    return geom(rings)


def ll_to_utm(lon, lat):
    x, y = TO_UTM.transform(lon, lat)
    return np.column_stack([x, y]) if np.ndim(x) else np.array([x, y])


def inside(g, p):
    if not g["rings"]:
        return False
    x, y, c = p[0], p[1], False
    for r in g["rings"]:
        x1, y1, x2, y2 = r[:-1, 0], r[:-1, 1], r[1:, 0], r[1:, 1]
        cross = ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / np.where(y2 == y1, 1e-12, y2 - y1) + x1)
        c ^= bool(cross.sum() % 2)
    return c


def pt_seg_dist(p, r):
    """Distances from points p (n,2) to the segments of ring r (m,2); min per point."""
    a, b = r[:-1], r[1:]
    ab = b - a
    ap = p[:, None, :] - a[None, :, :]
    t = np.clip((ap * ab).sum(2) / np.maximum((ab * ab).sum(1), 1e-12), 0, 1)
    d = np.linalg.norm(ap - t[..., None] * ab[None], axis=2)
    return d.min(1)


def verts(g):
    return np.vstack(g["rings"]) if g["rings"] else g["pt"].reshape(1, 2)


def dist_pt(g, p):
    """Point to geometry: 0 inside a polygon, else the distance to its boundary (or to the bare point)."""
    if g["rings"]:
        if inside(g, p):
            return 0.0
        return float(min(pt_seg_dist(p.reshape(1, 2), r)[0] for r in g["rings"]))
    return float(np.linalg.norm(g["pt"] - p))


def dist(a, b):
    """Geometry to geometry, 0 if they overlap. Exact enough: vertices are dense on both sides."""
    ax0, ay0, ax1, ay1 = a["bbox"]
    bx0, by0, bx1, by1 = b["bbox"]
    gap = max(bx0 - ax1, ax0 - bx1, by0 - ay1, ay0 - by1, 0)
    if gap > 1000:
        return gap
    va, vb = verts(a), verts(b)
    if any(inside(b, v) for v in va[:: max(1, len(va) // 200)]) or any(inside(a, v) for v in vb[:: max(1, len(vb) // 200)]):
        return 0.0
    d = math.inf
    for r in b["rings"]:
        d = min(d, pt_seg_dist(va, r).min())
    for r in a["rings"]:
        d = min(d, pt_seg_dist(vb, r).min())
    if not a["rings"] and not b["rings"]:
        d = float(np.linalg.norm(a["pt"] - b["pt"]))
    return float(d)


def overlap_share(a, b, n=40):
    """Share of the smaller polygon's area that lies inside the other (grid sample)."""
    if not a["rings"] or not b["rings"]:
        return 0.0
    small, big = (a, b) if poly_area(a) <= poly_area(b) else (b, a)
    x0, y0, x1, y1 = small["bbox"]
    xs, ys = np.meshgrid(np.linspace(x0, x1, n), np.linspace(y0, y1, n))
    pts = [p for p in np.column_stack([xs.ravel(), ys.ravel()]) if inside(small, p)]
    return sum(inside(big, p) for p in pts) / len(pts) if pts else 0.0


def ring_area(r):
    return abs(0.5 * (r[:-1, 0] * r[1:, 1] - r[1:, 0] * r[:-1, 1]).sum())


def poly_area(g):
    """Even-odd area: sum of rings, holes subtracted when contained in another ring."""
    if not g["rings"]:
        return 0.0
    tot = 0.0
    for i, r in enumerate(g["rings"]):
        depth = sum(inside(geom([o]), r[0]) for j, o in enumerate(g["rings"]) if j != i)
        tot += ring_area(r) * (-1 if depth % 2 else 1)
    return tot


def same(a, b):
    return bool(np.all(np.abs(a - b) < 0.01))


def assemble(ways):
    """Join way geometries (lists of (n,2) arrays) into closed rings."""
    segs = [w for w in ways if len(w) >= 2]
    rings = []
    while segs:
        cur = segs.pop(0)
        changed = True
        while not same(cur[0], cur[-1]) and changed:
            changed = False
            for i, s in enumerate(segs):
                if same(cur[-1], s[0]):
                    cur = np.vstack([cur, s[1:]])
                elif same(cur[-1], s[-1]):
                    cur = np.vstack([cur, s[::-1][1:]])
                elif same(cur[0], s[-1]):
                    cur = np.vstack([s, cur[1:]])
                elif same(cur[0], s[0]):
                    cur = np.vstack([s[::-1], cur[1:]])
                else:
                    continue
                segs.pop(i)
                changed = True
                break
        if not same(cur[0], cur[-1]):
            cur = np.vstack([cur, cur[:1]])  # unclosed piece: close it so it still counts
        if len(cur) >= 4:
            rings.append(cur)
    return rings


def osm_geom(el):
    if el["type"] == "node":
        return geom([], ll_to_utm(el["lon"], el["lat"]))
    if el["type"] == "way":
        g = el.get("geometry") or []
        r = ll_to_utm(np.array([p["lon"] for p in g]), np.array([p["lat"] for p in g]))
        if len(r) >= 3 and not same(r[0], r[-1]):
            r = np.vstack([r, r[:1]])
        return geom([r]) if len(r) >= 4 else geom([], r.mean(0))
    ways = []
    for m in el.get("members", []):
        if m["type"] == "way" and m.get("geometry") and m.get("role") in ("outer", "inner", ""):
            g = [p for p in m["geometry"] if p]
            ways.append(ll_to_utm(np.array([p["lon"] for p in g]), np.array([p["lat"] for p in g])))
    rings = assemble(ways)
    return geom(rings) if rings else geom([], ll_to_utm(el["center"]["lon"], el["center"]["lat"]))


# ---------- data ----------

def fold(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def osm_cemeteries(city):
    js = overpass(city)
    centers, geoms, boundary = {}, {}, None
    for el in js["elements"]:
        key = f"{el['type']}/{el['id']}"
        t = el.get("tags", {})
        if t.get("boundary") == "administrative":
            boundary = el
            continue
        if "center" in el or (el["type"] == "node" and "geometry" not in el and "members" not in el and key not in centers):
            c = el.get("center") or {"lat": el["lat"], "lon": el["lon"]}
            centers.setdefault(key, (c["lat"], c["lon"], t))
        if el["type"] == "node" or "geometry" in el or "members" in el:
            geoms[key] = el
    out = []
    for key, (lat, lon, t) in centers.items():
        el = geoms.get(key, {"type": key.split("/")[0], "id": key.split("/")[1], "lat": lat, "lon": lon,
                             "center": {"lat": lat, "lon": lon}})
        el.setdefault("center", {"lat": lat, "lon": lon})
        g = osm_geom(el)
        tag = "landuse=cemetery" if t.get("landuse") == "cemetery" else "amenity=grave_yard"
        if t.get("landuse") == "cemetery" and t.get("amenity") == "grave_yard":
            tag = "both"
        out.append(dict(id=key, lat=lat, lon=lon, p=ll_to_utm(lon, lat), geom=g, tags=tag,
                        name=t.get("name") or "", area_m2=poly_area(g)))
    bring = assemble([ll_to_utm(np.array([p["lon"] for p in m["geometry"]]), np.array([p["lat"] for p in m["geometry"]]))
                      for m in boundary["members"] if m["type"] == "way" and m.get("role") == "outer"])
    return out, geom(bring), js.get("osm3s", {}).get("timestamp_osm_base")


def places_cemeteries(city, boundary):
    """Every cemetery-kind row in places.py's local extracts that falls inside the municipality."""
    out = []
    for source in ("pbh", "overture"):
        for id_, kind, detail, la, lo, conf, x in places._load(source):
            if kind != "cemetery":
                continue
            p = ll_to_utm(lo, la)
            if not inside(boundary, p):
                continue
            if source == "pbh" and not x["fixed"]:
                continue
            ref = f"pbh:{id_}" if source == "pbh" else f"overture:{id_}"
            out.append(dict(id=ref, source=source, lat=la, lon=lo, p=p, geom=geom([], p), detail=detail,
                            main=x.get("main_cnae"), conf=conf))
    return out


# ---------- matching ----------

def evaluate(city):
    osm, boundary, ts = osm_cemeteries(city)
    plc = places_cemeteries(city, boundary)
    if city == "bh":
        off = official_bh()
    elif city == "sp":
        off = official_sp()
    else:
        off = None
    rows = []
    if off is not None:
        for o in off:
            o["near_osm"] = sorted((dist(o["geom"], c["geom"]), c["id"]) for c in osm
                                   if abs(c["p"][0] - o["geom"]["bbox"][0]) < 5000 and abs(c["p"][1] - o["geom"]["bbox"][1]) < 5000)
            o["near_osm"] = [(d, i) for d, i in o["near_osm"] if d <= MATCH_M]
            o["center_near"] = sorted((dist_pt(o["geom"], c["p"]), c["id"]) for c in osm)
            o["center_near"] = [(d, i) for d, i in o["center_near"] if d <= MATCH_M]
            o["near_places"] = [(dist_pt(o["geom"], q["p"]), q["id"]) for q in plc if dist_pt(o["geom"], q["p"]) <= MATCH_M]
        matched_osm = {i for o in off for _, i in o["near_osm"]}
        for c in osm:
            c["matched"] = c["id"] in matched_osm
            c["official"] = "; ".join(o["name"] for o in off if any(i == c["id"] for _, i in o["near_osm"]))
        for q in plc:
            hits = [o["name"] for o in off if any(i == q["id"] for _, i in o["near_places"])]
            q["matched"], q["official"] = bool(hits), "; ".join(hits)
    else:  # Rio: name match
        off = []
        bairros = rio_bairros()
        for c in osm:
            c["bairro"] = next((n for n, g in bairros if inside(g, c["p"])), "")
        for q in plc:
            q["bairro"] = next((n for n, g in bairros if inside(g, q["p"])), "")
        for k, (nm, rx, bs, need_b, kind) in RIO_OFFICIAL.items():
            hits = [c for c in osm if (c["name"] and re.search(rx, fold(c["name"])) and (not need_b or c["bairro"] in bs))
                    or (not c["name"] and c["bairro"] in bs)]
            off.append(dict(id=f"rio:{k}", name=nm, kind=kind, geom=None,
                            near_osm=[(0.0, c["id"]) for c in hits], center_near=[(0.0, c["id"]) for c in hits],
                            near_places=[], source="Resolução SMIHC 34/2020"))
            for c in hits:
                c["official"] = (c.get("official", "") + "; " + nm).strip("; ")
        for c in osm:
            c["matched"] = bool(c.get("official"))
            c.setdefault("official", "")
        osm_by_id = {c["id"]: c for c in osm}
        for o in off:  # places.py points within 100 m of the OSM polygon(s) matched to the official name
            o["near_places"] = [(0.0, q["id"]) for q in plc
                                if any(dist_pt(osm_by_id[i]["geom"], q["p"]) <= MATCH_M for _, i in o["near_osm"])]
        for q in plc:
            hits = [o["name"] for o in off if any(i == q["id"] for _, i in o["near_places"])]
            q["matched"], q["official"] = bool(hits), "; ".join(hits)
    # Is the reported point (the bbox center) inside its own polygon or at its edge?
    for c in osm:
        g = c["geom"]
        c["center_in_own"] = None if not g["rings"] else dist_pt(g, c["p"])
        # OSM cemeteries that overlap another by >= half the smaller one's area (one site drawn twice,
        # or a section inside a larger polygon): the scanner lists both
        c["dup_of"] = ""
    for i, a in enumerate(osm):
        for b in osm[:i]:
            if abs(a["p"][0] - b["p"][0]) < 3000 and abs(a["p"][1] - b["p"][1]) < 3000 and dist(a["geom"], b["geom"]) == 0:
                if overlap_share(a["geom"], b["geom"]) >= 0.5:
                    a["dup_of"] = b["id"]
                    break
    return dict(osm=osm, places=plc, official=off, boundary=boundary, osm_ts=ts)


def sample_unmatched(city, osm):
    un = sorted((c for c in osm if not c["matched"]), key=lambda c: c["id"])
    rng = random.Random(f"{SEED}-{city}")
    return sorted(rng.sample(un, min(SAMPLE_MAX, len(un))), key=lambda c: c["id"])


# ---------- imagery ----------

ESRI_NEW_CAP = 100


class EsriBudget:
    n = 0


def esri_crop(lat, lon, half_m, z):
    """BH only: Esri tiles via scan.py's tile URL and cache folder; counts new tiles against ESRI_NEW_CAP."""
    import cv2
    s, w, n, e = scan.bbox(lat, lon, half_m)
    gx0, gy0 = scan.global_px(n, w, z)
    gx1, gy1 = scan.global_px(s, e, z)
    tx0, ty0, tx1, ty1 = int(gx0 // 256), int(gy0 // 256), int(gx1 // 256), int(gy1 // 256)
    d = scan.CACHE / f"esri{z}"
    d.mkdir(parents=True, exist_ok=True)
    tiles = [(x, y) for x in range(tx0, tx1 + 1) for y in range(ty0, ty1 + 1)]
    new = [t for t in tiles if not (d / f"{t[0]}_{t[1]}.jpg").exists()]
    if EsriBudget.n + len(new) > ESRI_NEW_CAP:
        raise RuntimeError(f"Esri budget: {EsriBudget.n} + {len(new)} > {ESRI_NEW_CAP}")
    for x, y in new:
        (d / f"{x}_{y}.jpg").write_bytes(scan.get(f"{scan.ESRI}/tile/{z}/{y}/{x}"))
        EsriBudget.n += 1
        time.sleep(0.2)
    im = np.zeros(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256, 3), np.uint8)
    for x, y in tiles:
        t = cv2.imread(str(d / f"{x}_{y}.jpg"))
        if t is not None:
            im[(y - ty0) * 256:(y - ty0 + 1) * 256, (x - tx0) * 256:(x - tx0 + 1) * 256] = t
    ox, oy = tx0 * 256, ty0 * 256
    return im[int(gy0) - oy:int(gy1) - oy, int(gx0) - ox:int(gx1) - ox], (int(gx0), int(gy0), z)


def municipal_crop(city, lat, lon, half_m, budget):
    import common
    z = 18 if half_m > 200 else 19
    win = common.window(lat, lon, half_m, z)
    if city == "sp":
        im = common.wms_mosaic("https://raster.geosampa.prefeitura.sp.gov.br/geoserver/geoportal/wms",
                               "ORTO_RGB_2020", win, budget, RAW / "wms_sp")
    else:
        im = rio_export(win, budget)
    return im, (win["ox"], win["oy"], z)


def rio_export(win, budget, chunk=1024):
    import cv2
    url = "https://pgeo3.rio.rj.gov.br/arcgis/rest/services/Imagens/Mosaico_2024/ImageServer/exportImage"
    cdir = RAW / "rio_mosaico2024"
    cdir.mkdir(parents=True, exist_ok=True)
    im = np.zeros((win["h"], win["w"], 3), np.uint8)
    x0, y0, x1, y1 = win["bbox3857"]
    sx, sy = (x1 - x0) / win["w"], (y1 - y0) / win["h"]
    for py in range(0, win["h"], chunk):
        for px in range(0, win["w"], chunk):
            cw, ch = min(chunk, win["w"] - px), min(chunk, win["h"] - py)
            p = cdir / f"{win['z']}_{win['ox'] + px}_{win['oy'] + py}_{cw}x{ch}.jpg"
            if not p.exists():
                bx0, bx1 = x0 + px * sx, x0 + (px + cw) * sx
                by1, by0 = y1 - py * sy, y1 - (py + ch) * sy
                q = dict(bbox=f"{bx0},{by0},{bx1},{by1}", bboxSR=3857, imageSR=3857, size=f"{cw},{ch}",
                         format="jpg", compressionQuality=90, interpolation="RSP_BilinearInterpolation", f="image")
                data, ctype = budget.get(f"{url}?{urllib.parse.urlencode(q)}")
                if not ctype.startswith("image"):
                    raise RuntimeError(f"exportImage returned {ctype}: {data[:200]!r}")
                p.write_bytes(data)
            t = cv2.imdecode(np.frombuffer(p.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
            if t is not None:
                im[py:py + ch, px:px + cw] = t[:ch, :cw]
    return im


def draw_item(city, item, budget, out_px=420):
    """Crop around the item's reported point, its OSM outline in yellow, the point as a red ring."""
    import cv2
    g = item["geom"]
    if g["rings"]:
        x0, y0, x1, y1 = g["bbox"]
        half = max(90, min(450, 0.6 * max(x1 - x0, y1 - y0), ))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        half = max(half, abs(item["p"][0] - cx) + 60, abs(item["p"][1] - cy) + 60)
        half = min(half, 450)
    else:
        half = 90
    lat, lon = item["lat"], item["lon"]
    if city == "bh":
        z = 17 if half > 130 else 18
        im, (ox, oy, z) = esri_crop(lat, lon, half, z)
    else:
        im, (ox, oy, z) = municipal_crop(city, lat, lon, half, budget)
    h, w = im.shape[:2]

    def px(xy):
        lo, la = TO_LL.transform(xy[:, 0], xy[:, 1])
        gx, gy = zip(*[scan.global_px(a, b, z) for a, b in zip(la, lo)])
        return np.column_stack([np.array(gx) - ox, np.array(gy) - oy])
    s = out_px / max(w, h)
    im = cv2.resize(im, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    for r in g["rings"]:
        cv2.polylines(im, [(px(r) * s).astype(np.int32)], True, (0, 230, 255), 1, cv2.LINE_AA)
    c = px(item["p"].reshape(1, 2))[0] * s
    cv2.circle(im, (int(c[0]), int(c[1])), 7, (0, 0, 255), 2, cv2.LINE_AA)
    im = cv2.copyMakeBorder(im, 0, max(0, out_px - im.shape[0]), 0, max(0, out_px - im.shape[1]), cv2.BORDER_CONSTANT)
    cv2.putText(im, f"{2 * half:.0f} m", (6, out_px - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
    return im[:out_px, :out_px]


def build_images(city, res):
    import common
    budget = common.Budget(cap=3000, sleep=0.4)
    groups = {
        "unmatched": sample_unmatched(city, res["osm"]),
        "places": res["places"],
        "matched": sorted((c for c in res["osm"] if c["matched"]), key=lambda c: c["id"]),
    }
    missed = []
    for o in res["official"]:  # official polygons with no OSM cemetery near: what is there?
        if o["geom"] is not None and not o["near_osm"]:
            x0, y0, x1, y1 = o["geom"]["bbox"]
            lo, la = TO_LL.transform((x0 + x1) / 2, (y0 + y1) / 2)
            missed.append(dict(id=o["id"], name=o["name"], lat=la, lon=lo, p=np.array([(x0 + x1) / 2, (y0 + y1) / 2]),
                               geom=o["geom"]))
    groups["missed"] = missed
    groups["outside"] = [c for c in res["osm"] if (c["center_in_own"] or 0) > 25]  # reported point off its polygon
    if city != "rio":  # BH and SP: matched ones are checked against official polygons, not on imagery
        groups["matched"] = []
    for gname, items in groups.items():
        for i in range(0, len(items), 9):
            chunk = items[i:i + 9]
            ims = [draw_item(city, it, budget) for it in chunk]
            ids = [f"{gname[0]}{i + j} {it['id'].replace('overture:', 'ovt:')[:20]} {it.get('name', '')[:22]}"
                   for j, it in enumerate(chunk)]
            common.sheet(ims, ids, cols=3, path=IMG / f"{city}_{gname}_{i // 9}.jpg")
    print(f"{city}: imagery requests {budget.n}, new Esri tiles {EsriBudget.n}")
    return groups


# ---------- report ----------

def pct(a, b):
    return f"{100 * a / b:.0f}%" if b else "n/a"


def wilson(k, n, z=1.96):
    if not n:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (100 * (c - h), 100 * (c + h))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", action="store_true")
    ap.add_argument("--cities", default="bh,sp,rio")
    a = ap.parse_args()
    rows, summary, osm_all = [], {}, {}
    for city in a.cities.split(","):
        res = evaluate(city)
        osm_all[city] = res["osm"]
        if a.images:
            build_images(city, res)
        sample = sample_unmatched(city, res["osm"])
        sample_ids = {c["id"] for c in sample}
        for o in res["official"]:
            rows.append(dict(city=city, role="official", id=o["id"], name=o["name"], kind=o["kind"],
                             matched=bool(o["near_osm"]), osm_match=" ".join(i for _, i in o["near_osm"]),
                             dist_m=round(o["near_osm"][0][0], 1) if o["near_osm"] else "",
                             center_within_100m=bool(o["center_near"]),
                             places_match=" ".join(i for _, i in o["near_places"])))
        for c in res["osm"]:
            lab = LABELS.get(f"{city}:{c['id']}", ("", ""))
            rows.append(dict(city=city, role="osm", id=c["id"], name=c["name"], kind=c["tags"], bairro=c.get("bairro", ""), lat=round(c["lat"], 6),
                             lon=round(c["lon"], 6), area_m2=round(c["area_m2"]), matched=c["matched"],
                             official=c["official"], dup_of=c["dup_of"],
                             center_dist_own_m="" if c["center_in_own"] is None else round(c["center_in_own"], 1),
                             in_sample=c["id"] in sample_ids, label=lab[0], note=lab[1]))
        for q in res["places"]:
            lab = LABELS.get(f"{city}:{q['id']}", ("", ""))
            rows.append(dict(city=city, role=q["source"], id=q["id"], name="", kind=q["detail"], bairro=q.get("bairro", ""), lat=round(q["lat"], 6),
                             lon=round(q["lon"], 6), matched=q["matched"], official=q["official"],
                             in_sample=True, label=lab[0], note=lab[1]))
        # numbers
        off, osm = res["official"], res["osm"]
        n_off = len(off)
        rec = sum(bool(o["near_osm"]) for o in off)
        rec_c = sum(bool(o["center_near"]) for o in off)
        n_osm, n_m = len(osm), sum(c["matched"] for c in osm)
        lab = [LABELS.get(f"{city}:{c['id']}", ("", ""))[0] for c in sample]
        k_yes, k_not, k_unc = lab.count("cemetery"), lab.count("not"), lab.count("unclear")
        n_un = n_osm - n_m
        poly = [c for c in osm if c["center_in_own"] is not None]
        summary[city] = dict(
            osm_ts=res["osm_ts"], n_off=n_off, recall=rec, recall_center=rec_c, n_osm=n_osm,
            n_nodes=sum(c["geom"]["rings"] == [] for c in osm), n_matched=n_m, n_unmatched=n_un,
            n_sample=len(sample), s_yes=k_yes, s_not=k_not, s_unc=k_unc,
            n_dup=sum(bool(c["dup_of"]) for c in osm),
            n_poly=len(poly), c_inside=sum(c["center_in_own"] == 0 for c in poly),
            c_edge=sum(0 < c["center_in_own"] <= 25 for c in poly),
            c_out=[(c["id"], round(c["center_in_own"]), round(c["area_m2"])) for c in poly if c["center_in_own"] > 25],
            places=[(q["id"], q["detail"], q["matched"], q["official"]) for q in res["places"]],
            places_recall=sum(bool(o["near_places"]) for o in off),
            missed=[o["name"] for o in off if not o["near_osm"]],
        )
    cols = ["city", "role", "id", "name", "kind", "bairro", "lat", "lon", "area_m2", "matched", "official", "osm_match", "dist_m",
            "center_within_100m", "places_match", "dup_of", "center_dist_own_m", "in_sample", "label", "note"]
    with open(HERE / "results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    for city, s in summary.items():
        print(f"\n== {city} (OSM base {s['osm_ts']})")
        print(f"official {s['n_off']}: OSM polygon/point within {MATCH_M} m {s['recall']} ({pct(s['recall'], s['n_off'])}),"
              f" OSM reported point within {MATCH_M} m {s['recall_center']}; places.py within {MATCH_M} m {s['places_recall']}")
        print(f"  missed: {s['missed']}")
        print(f"OSM cemeteries {s['n_osm']} ({s['n_nodes']} bare nodes, {s['n_dup']} overlapping another OSM cemetery): "
              f"matched {s['n_matched']}, unmatched {s['n_unmatched']}")
        print(f"  unmatched sample {s['n_sample']}: cemetery {s['s_yes']}, not {s['s_not']}, unclear {s['s_unc']}")
        if s["n_sample"]:
            k = s["s_yes"]
            est = (s["n_matched"] + s["n_unmatched"] * k / s["n_sample"]) / s["n_osm"]
            lo, hi = wilson(k, s["n_sample"])
            print(f"  share of sample that is a cemetery {pct(k, s['n_sample'])} (95% CI {lo:.0f}-{hi:.0f}%);"
                  f" estimated precision {100 * est:.0f}%")
        print(f"  reported point: inside own polygon {s['c_inside']}/{s['n_poly']}, within 25 m of edge {s['c_edge']},"
              f" further out {len(s['c_out'])}: {s['c_out']}")
        if city == "rio":
            labs = [LABELS.get(f"rio:{c['id']}", ("", ""))[0] for c in osm_all["rio"]]
            print(f"  all Rio OSM cemeteries on imagery: cemetery {labs.count('cemetery')}, not {labs.count('not')},"
                  f" unclear {labs.count('unclear')}, unlabelled {labs.count('')}")
        pl = [LABELS.get(f"{city}:{q[0]}", ("", ""))[0] for q in s["places"]]
        print(f"places.py cemetery points {len(s['places'])}: on imagery cemetery {pl.count('cemetery')}, not {pl.count('not')},"
              f" unclear {pl.count('unclear')}; within {MATCH_M} m of an official one {sum(q[2] for q in s['places'])}")
    json.dump(summary, open(RAW / "summary.json", "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
