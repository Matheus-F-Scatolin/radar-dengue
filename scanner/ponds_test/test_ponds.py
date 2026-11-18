"""Shadow vs water test for the Sentinel-2 pond layer (scan.py: sentinel_water).

  .venv/bin/python -I scanner/ponds_test/test_ponds.py collect [--rule reflectance|dn]  # features, crops, sheets
  .venv/bin/python -I scanner/ponds_test/test_ponds.py evaluate    # filters against labels.csv
  .venv/bin/python -I scanner/ponds_test/test_ponds.py validate    # scan.sentinel_water as shipped, vs the labels

collect: for every point (the finished scans in api/cache, called "cache scan 1..n", plus public points), every
clear Sentinel-2 L2A scene of the last 12 months is read on one 10 m UTM grid. Candidates are the production
pond rule on two scenes per point: the latest clear one (what a scan picks today) and the latest clear one of
the southern winter (15 Jun - 31 Aug 2026: low sun, long shadows). Each candidate gets band means, the share of
SCL-6-only pixels, how often the same pixels are water in the other scenes, ESA WorldCover 2021 shares, and the
colour of the Esri image on its footprint. Crops with the footprint outlined go to out/ (gitignored).
Cache scans: no coordinates or keys are written anywhere, only offsets from the point.
evaluate: counts kept/dropped per label for each filter.
"""
import argparse
import concurrent.futures as cf
import csv
import datetime as dt
import json
import math
import sys
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scanner"))
import scan  # noqa: E402

OUT = HERE / "out"
# Index rule: "reflectance" (offset removed, what scan.py does since this test) or "dn" (raw digital numbers, what
# scan.py did before: DN / 1e4 = reflectance + 0.1). Set by --rule; each rule has its own features and labels file.
RULE = "reflectance"
FEAT = HERE / "features_reflectance.csv"
LABELS = HERE / "labels_reflectance.csv"
STAC = scan.STAC
TODAY = dt.date(2026, 11, 18)  # fixed so the scene list is reproducible
START = dt.date(2025, 11, 15)
WINTER = (dt.date(2026, 6, 15), dt.date(2026, 8, 31))
RADIUS = 500
CROP_M = 160

PUBLIC = [  # name, lat, lon. Test points of scanner/README.md, then high-rise and urban-lake points.
    ("Pampulha BH", -19.852, -43.985),
    ("Venda Nova BH", -19.8165, -43.9555),
    ("Iraja Rio", -22.8368, -43.3242),
    ("Itaquera SP", -23.5400, -46.4560),
    ("Parque Municipal BH (centre)", -19.9236, -43.9358),
    ("Praca da Republica SP", -23.5435, -46.6425),
    ("Parque da Aclimacao SP", -23.5720, -46.6295),
    ("Ibirapuera / Moema SP", -23.5900, -46.6600),
    ("Paulista SP", -23.5590, -46.6590),
    ("Copacabana Rio", -22.9690, -43.1860),
    ("Quinta da Boa Vista Rio", -22.9060, -43.2240),
    # second batch, added after labelling the first one (too few real ponds and only two high-rise cities)
    ("Parque Villa-Lobos SP", -23.5466, -46.7230),
    ("Parque da Agua Branca SP", -23.5275, -46.6680),
    ("Lagoa do Nado BH", -19.8285, -43.9575),
    ("Jardim Botanico Rio", -22.9670, -43.2240),
    ("Parque Barigui Curitiba", -25.4220, -49.3100),
    ("Parque da Cidade Brasilia", -15.8000, -47.9050),
    ("Balneario Camboriu", -26.9900, -48.6350),
    ("Boa Viagem Recife", -8.1200, -34.9000),
]


def points():
    pts = []
    keys = sorted(p for p in (ROOT / "api" / "cache").glob("*/demo.json"))
    seen = []
    for k in keys:
        d = json.loads(k.read_text())
        c = d["center"]
        # overlapping scans of one place count once (the largest radius wins)
        if any(scan.dist_m(c["lat"], c["lon"], q["lat"], q["lon"]) < 300 for q in seen):
            continue
        same = [json.loads(j.read_text()) for j in keys]
        same = [x for x in same if scan.dist_m(c["lat"], c["lon"], x["center"]["lat"], x["center"]["lon"]) < 300]
        best = max(same, key=lambda x: x["radius_m"])
        seen.append(c)
        pts.append(dict(name=f"cache scan {len(pts) + 1}", lat=best["center"]["lat"], lon=best["center"]["lon"],
                        r=best["radius_m"], private=True, aerial=ROOT / "api" / "cache" / best["key"] / "aerial.jpg",
                        image=best["image"]))
    for name, la, lo in PUBLIC:
        pts.append(dict(name=name, lat=la, lon=lo, r=RADIUS, private=False))
    return pts


# ---------- Sentinel-2 on one grid ----------

def grid(lat, lon, half):
    from pyproj import Transformer
    from rasterio.transform import from_origin
    zone = int((lon + 180) // 6) + 1
    crs = f"EPSG:{32700 + zone if lat < 0 else 32600 + zone}"
    x, y = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform(lon, lat)
    x0, y1 = math.floor((x - half) / 10) * 10, math.ceil((y + half) / 10) * 10
    n = int(round(2 * half / 10))
    return crs, from_origin(x0, y1, 10, 10), n, n, x, y


ENV = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="5", GDAL_HTTP_RETRY_DELAY="2",
           CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif,.TIF,.tiff", GDAL_HTTP_MULTIRANGE="YES", VSI_CACHE="TRUE")


def warp(href, g):
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.vrt import WarpedVRT
    crs, tr, w, h = g[:4]
    for attempt in range(3):
        try:
            with rasterio.Env(**ENV), rasterio.open(href) as src:
                with WarpedVRT(src, crs=crs, transform=tr, width=w, height=h, resampling=Resampling.nearest,
                               src_nodata=0, nodata=0) as v:
                    return v.read(1).astype(float)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2)


_tok = {}


def token(col):
    # Planetary Computer SAS tokens can expire after about 15 minutes: fetch a new one every 10
    if col not in _tok or time.monotonic() - _tok[col][1] > 600:
        _tok[col] = (scan.get_json(f"https://planetarycomputer.microsoft.com/api/sas/v1/token/{col}")["token"], time.monotonic())
    return _tok[col][0]


def scenes(lat, lon, g):
    """Clear scenes (cloud and nodata <= 5% in the box, production rule), one per date, newest first."""
    body = {"collections": ["sentinel-2-l2a"], "intersects": {"type": "Point", "coordinates": [lon, lat]},
            "datetime": f"{START}T00:00:00Z/{TODAY}T23:59:59Z", "query": {"eo:cloud_cover": {"lt": 40}},
            "sortby": [{"field": "datetime", "direction": "desc"}], "limit": 200}
    items = scan.get_json(f"{STAC}/search", body).get("features", [])
    tok = token("sentinel-2-l2a")
    by_date = {}
    for it in items:
        by_date.setdefault(it["properties"]["datetime"][:10], []).append(it)

    def check(date):
        for it in by_date[date]:
            try:
                scl = warp(it["assets"]["SCL"]["href"] + "?" + tok, g)
            except Exception:
                continue
            if np.isin(scl, [3, 8, 9, 10]).mean() <= 0.05 and (scl == 0).mean() <= 0.05:
                return dict(id=it["id"], date=date, item=it, scl=scl)
        return None

    with cf.ThreadPoolExecutor(8) as ex:
        res = [r for r in ex.map(check, sorted(by_date, reverse=True)) if r]
    tok = token("sentinel-2-l2a")

    def bands(s):
        for b in ("B02", "B03", "B04", "B08", "B11"):
            s[b] = (warp(s["item"]["assets"][b]["href"] + "?" + tok, g) - 1000) / 10000  # L2A >= 04.00 offset
        return s

    with cf.ThreadPoolExecutor(8) as ex:
        return list(ex.map(bands, res))


def idx_water(s):
    # "dn": the indices on the raw digital numbers, offset included, as scan.py had it before this test. That
    # makes the 0.05 / 0.1 thresholds stricter than on reflectance; dark lakes then pass only through SCL 6.
    k = 0.1 if RULE == "dn" else 0.0
    b3, b8, b11 = s["B03"] + k, s["B08"] + k, s["B11"] + k
    ndwi = (b3 - b8) / (b3 + b8 + 1e-6)
    mndwi = (b3 - b11) / (b3 + b11 + 1e-6)
    return (ndwi > 0.05) & (mndwi > 0.1), ndwi, mndwi


def components(s):
    """Production rule (scan.sentinel_water): water mask, components >= 3 px, rivers dropped by shape."""
    iw, ndwi, mndwi = idx_water(s)
    water = (iw | (s["scl"] == 6)).astype(np.uint8)
    n_, lab, st, cen = cv2.connectedComponentsWithStats(water, connectivity=8)
    H, W = water.shape
    out = []
    for i in range(1, n_):
        x, y, ww, hh, a = st[i]
        if a < 3:
            continue
        fill = a / (ww * hh)
        elong = max(ww, hh) / max(1, min(ww, hh))
        edge = x == 0 or y == 0 or x + ww >= W or y + hh >= H
        river = (a >= 15 and fill < 0.25) or elong >= 4 or (edge and fill < 0.35 and a >= 8)
        if not river:
            out.append(dict(mask=lab == i, cx=cen[i][0], cy=cen[i][1], area=int(a), fill=fill, elong=elong))
    return out, iw, ndwi, mndwi


# ---------- WorldCover ----------

def worldcover(lat, lon, g):
    items = scan.get_json(f"{STAC}/search", {"collections": ["esa-worldcover"],
                          "intersects": {"type": "Point", "coordinates": [lon, lat]}, "limit": 4}).get("features", [])
    items = [it for it in items if "2021" in it["id"]] or items
    return warp(items[0]["assets"]["map"]["href"] + "?" + token("esa-worldcover"), g)


# ---------- aerial ----------

def esri_crop(lat, lon, span_m, z=18):
    """Crop of span_m around a point from Esri tiles (cached in scanner/cache; only the few tiles it needs)."""
    mpp = 156543.03392 * math.cos(math.radians(lat)) / 2 ** z
    gx, gy = scan.global_px(lat, lon, z)
    half = span_m / 2 / mpp
    tx0, ty0, tx1, ty1 = int((gx - half) // 256), int((gy - half) // 256), int((gx + half) // 256), int((gy + half) // 256)
    d = scan.CACHE / f"esri{z}"
    d.mkdir(parents=True, exist_ok=True)
    im = np.zeros(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256, 3), np.uint8)
    fetched = 0
    for x in range(tx0, tx1 + 1):
        for y in range(ty0, ty1 + 1):
            p = d / f"{x}_{y}.jpg"
            if not p.exists():
                p.write_bytes(scan.get(f"{scan.ESRI}/tile/{z}/{y}/{x}"))
                fetched += 1
                time.sleep(0.05)
            t = cv2.imread(str(p))
            if t is not None:
                im[(y - ty0) * 256:(y - ty0 + 1) * 256, (x - tx0) * 256:(x - tx0 + 1) * 256] = t
    x0, y0 = int(gx - half - tx0 * 256), int(gy - half - ty0 * 256)
    crop = im[y0:y0 + int(2 * half), x0:x0 + int(2 * half)]
    to_px = lambda la, lo: ((scan.global_px(la, lo, z)[0] - gx + half), (scan.global_px(la, lo, z)[1] - gy + half))
    return crop, to_px, fetched


def cache_crop(p, lat, lon, span_m):
    """Crop from a cache scan's aerial.jpg (square centred on the scan point; see api/server.py build_scan)."""
    a = p.setdefault("_aerial", cv2.imread(str(p["aerial"])))
    img = p["image"]
    z = img.get("zoom", 19)  # older demo.json has no zoom; the mapping below does not depend on it
    mpp_z = 156543.03392 * math.cos(math.radians(p["lat"])) / 2 ** z
    side_m, px = img["side_m"], img["px"]
    gxc, gyc = scan.global_px(p["lat"], p["lon"], z)

    def to_full(la, lo):
        gx, gy = scan.global_px(la, lo, z)
        return (0.5 + (gx - gxc) * mpp_z / side_m) * px, (0.5 + (gy - gyc) * mpp_z / side_m) * px
    cx, cy = to_full(lat, lon)
    half = span_m / 2 / (side_m / px)
    x0, y0 = int(round(cx - half)), int(round(cy - half))
    pad = int(half) + 2
    ap = cv2.copyMakeBorder(a, pad, pad, pad, pad, cv2.BORDER_CONSTANT)
    crop = ap[y0 + pad:y0 + pad + int(2 * half), x0 + pad:x0 + pad + int(2 * half)]
    return crop, (lambda la, lo: (to_full(la, lo)[0] - x0, to_full(la, lo)[1] - y0)), 0


# ---------- collect ----------

def collect_point(p, log=print):
    from pyproj import Transformer
    g = grid(p["lat"], p["lon"], p["r"] + 60)
    crs, tr = g[0], g[1]
    T = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    sc = scenes(p["lat"], p["lon"], g)
    log(f"{p['name']}: {len(sc)} clear scenes")
    if not sc:
        return [], 0
    wc = worldcover(p["lat"], p["lon"], g)
    latest = sc[0]
    winter = next((s for s in sc if WINTER[0] <= dt.date.fromisoformat(s["date"]) <= WINTER[1]), None)
    roles = [("latest", latest)] + ([("winter", winter)] if winter and winter["id"] != latest["id"] else [])
    iw_all = {s["id"]: idx_water(s)[0] for s in sc}
    full_all = {s["id"]: iw_all[s["id"]] | (s["scl"] == 6) for s in sc}
    rows, fetched = [], 0
    yy, xx = np.mgrid[0:g[3], 0:g[2]]
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))  # ~50 m radius
    for role, s in roles:
        comps, iw, ndwi, mndwi = components(s)
        for c in comps:
            m = c["mask"]
            X, Y = tr * (c["cx"] + 0.5, c["cy"] + 0.5)
            lon, lat = T.transform(X, Y)
            if scan.dist_m(lat, lon, p["lat"], p["lon"]) > p["r"]:
                continue  # outside the circle: scan.py lists them too, but the demo shows the circle
            others = [o for o in sc if o["id"] != s["id"]]
            frac_idx = [float(iw_all[o["id"]][m].mean()) for o in others]
            frac_full = [float(full_all[o["id"]][m].mean()) for o in others]
            summer = [f for o, f in zip(others, frac_idx) if dt.date.fromisoformat(o["date"]).month in (11, 12, 1, 2)]
            ring = cv2.dilate(m.astype(np.uint8), k).astype(bool)
            dx, dy = X - g[4], Y - g[5]
            row = dict(point=p["name"], role=role, scene_date=s["date"], scene="" if p["private"] else s["id"],  # tile id = region
                       dx_m=round(dx), dy_m=round(dy),
                       lat="" if p["private"] else round(lat, 6), lon="" if p["private"] else round(lon, 6),
                       area_px=c["area"], fill=round(c["fill"], 2), elong=round(c["elong"], 1),
                       n_idx=int(iw[m].sum()), n_scl6only=int(((s["scl"] == 6) & ~iw)[m].sum()),
                       n_scl6=int((s["scl"] == 6)[m].sum()),
                       **{b: round(float(s[b][m].mean()), 4) for b in ("B02", "B03", "B04", "B08", "B11")},
                       ndwi=round(float(ndwi[m].mean()), 3), mndwi=round(float(mndwi[m].mean()), 3),
                       n_scenes=len(others),
                       persist_idx=round(float(np.mean([f >= 1 / 3 for f in frac_idx])), 3) if others else "",
                       persist_full=round(float(np.mean([f >= 1 / 3 for f in frac_full])), 3) if others else "",
                       persist_summer=round(float(np.mean([f >= 1 / 3 for f in summer])), 3) if summer else "",
                       n_summer=len(summer),
                       wc_water=round(float((wc[m] == 80).mean()), 2), wc_built=round(float((wc[m] == 50).mean()), 2),
                       wc_built_50m=round(float((wc[ring] == 50).mean()), 2))
            # aerial crop with the footprint outlined
            if p["private"]:
                crop, to_px, f = cache_crop(p, lat, lon, CROP_M)
            else:
                crop, to_px, f = esri_crop(lat, lon, CROP_M)
            fetched += f
            fp = np.zeros(crop.shape[:2], np.uint8)
            for (py, px_) in zip(*np.nonzero(m)):
                cs = []
                for ox, oy in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    cx_, cy_ = tr * (px_ + ox, py + oy)
                    lo2, la2 = T.transform(cx_, cy_)
                    cs.append(to_px(la2, lo2))
                cv2.fillPoly(fp, [np.round(np.array(cs)).astype(np.int32)], 255)
            hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
            on = fp > 0
            row.update(aer_v=round(float(hsv[..., 2][on].mean()), 1) if on.any() else "",
                       aer_s=round(float(hsv[..., 1][on].mean()), 1) if on.any() else "",
                       aer_dark=round(float((hsv[..., 2][on] < 50).mean()), 2) if on.any() else "")
            rows.append(row)
            row["_crop"], row["_fp"] = crop, fp
    return rows, fetched


def sheet(rows, path):
    tiles = []
    for r in rows:
        c = cv2.resize(r["_crop"], (320, 320), interpolation=cv2.INTER_CUBIC)
        fp = cv2.resize(r["_fp"], (320, 320), interpolation=cv2.INTER_NEAREST)
        cnts, _ = cv2.findContours(fp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        raw = c.copy()
        cv2.drawContours(c, cnts, -1, (0, 255, 255), 1)
        t = np.hstack([raw, c])
        cv2.rectangle(t, (0, 0), (639, 22), (0, 0, 0), -1)
        cv2.putText(t, f"{r['id']}  {r['role']} {r['scene_date']}  {r['area_px'] * 100} m2", (4, 16),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        tiles.append(cv2.copyMakeBorder(t, 2, 2, 2, 2, cv2.BORDER_CONSTANT, value=(80, 80, 80)))
    for i in range(0, len(tiles), 6):
        part = tiles[i:i + 6]
        while len(part) % 2:
            part.append(np.zeros_like(part[0]))
        im = np.vstack([np.hstack(part[j:j + 2]) for j in range(0, len(part), 2)])
        cv2.imwrite(str(path).replace(".jpg", f"_{i // 6:02d}.jpg"), im, [cv2.IMWRITE_JPEG_QUALITY, 85])


def collect(only=None):
    OUT.mkdir(exist_ok=True)
    allrows, fetched = [], 0
    for pi, p in enumerate(points()):
        if only and p["name"] not in only:
            continue
        try:
            rows, f = collect_point(p)
        except Exception as ex:
            print(f"{p['name']} failed: {ex!r}")
            continue
        fetched += f
        tag = f"p{pi + 1:02d}"
        for j, r in enumerate(rows):
            r["id"] = f"{tag}_{j + 1:02d}"
        if rows:
            sheet(rows, OUT / f"sheet_{tag}.jpg")
        print(f"  {len(rows)} candidates, {f} tiles fetched")
        allrows += rows
    new = next((r for r in allrows if "_crop" in r), None)
    if only and FEAT.exists():  # replace only the rows of the points run now
        rd = csv.DictReader(open(FEAT))
        old = [r for r in rd if r["point"] not in only]
        cols = rd.fieldnames
        allrows = sorted(old + allrows, key=lambda r: r["id"])
    else:
        cols = [k for k in new if not k.startswith("_")]
    cols = ["id"] + [c for c in cols if c != "id"]
    with open(FEAT, "w", newline="") as fh:
        w = csv.DictWriter(fh, cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(allrows)
    print(f"{len(allrows)} candidate rows -> {FEAT.name}; {fetched} Esri tiles fetched in all")


# ---------- evaluate ----------

def fnum(v):
    return float(v) if v not in ("", None) else float("nan")


def noscl(r):  # the component still has >= 3 px when the SCL-6 pixels are left out of the mask
    return fnum(r["n_idx"]) >= 3


# Each filter returns True = keep. Every threshold tried is listed here and in the README; none is hidden.
FILTERS = {"A. production (no filter)": lambda r: True,
           "B. drop SCL-6-only pixels (index rule alone must give >= 3 px)": noscl}
for t in (0.03, 0.04, 0.05):
    FILTERS[f"C. brightness floor B03 >= {t}"] = (lambda t: lambda r: fnum(r["B03"]) >= t)(t)
FILTERS["D. brightness floor B02+B03+B04 >= 0.18"] = lambda r: fnum(r["B02"]) + fnum(r["B03"]) + fnum(r["B04"]) >= 0.18
for t in (0.25, 0.5):
    FILTERS[f"E. index-rule water in >= {t:.0%} of the other clear scenes"] = (lambda t: lambda r: fnum(r["persist_idx"]) >= t)(t)
for t in (0.25, 0.5):
    FILTERS[f"F. production-rule water in >= {t:.0%} of the other clear scenes"] = (lambda t: lambda r: fnum(r["persist_full"]) >= t)(t)
FILTERS["G. index-rule water in >= 50% of the summer scenes (Nov-Feb)"] = lambda r: fnum(r["persist_summer"]) >= 0.5
for t in (40, 60):
    FILTERS[f"H. aerial brightness V >= {t} on the footprint"] = (lambda t: lambda r: fnum(r["aer_v"]) >= t)(t)
FILTERS["I. aerial saturation S >= 100 on the footprint"] = lambda r: fnum(r["aer_s"]) >= 100
for t in (0.5, 0.8):
    FILTERS[f"J. WorldCover built share within 50 m < {t}"] = (lambda t: lambda r: fnum(r["wc_built_50m"]) < t)(t)
FILTERS["K. WorldCover water on the footprint > 0"] = lambda r: fnum(r["wc_water"]) > 0
FILTERS["L. NIR ceiling B08 < 0.15"] = lambda r: fnum(r["B08"]) < 0.15
# combinations, built after looking at the single filters above
FILTERS["M. B and F(25%)"] = lambda r: noscl(r) and fnum(r["persist_full"]) >= 0.25
FILTERS["N. B and F(25%) and L  <- chosen"] = lambda r: noscl(r) and fnum(r["persist_full"]) >= 0.25 and fnum(r["B08"]) < 0.15
FILTERS["O. B and E(25%) and L"] = lambda r: noscl(r) and fnum(r["persist_idx"]) >= 0.25 and fnum(r["B08"]) < 0.15
FILTERS["P. F(25%) and L, SCL kept"] = lambda r: fnum(r["persist_full"]) >= 0.25 and fnum(r["B08"]) < 0.15 and fnum(r["persist_summer"]) > 0


def body(r):
    """Water rows grouped into water bodies, to see if a filter loses a lake or only one candidate of it."""
    return f"{r['point']}: {r['note']}"


def evaluate():
    feats = {r["id"]: r for r in csv.DictReader(open(FEAT))}
    labels = {r["id"]: r for r in csv.DictReader(open(LABELS))}
    rows = []
    for i in feats:
        if i in labels:
            lab = labels[i]["label"]
            if lab == "water":
                lab = "pool" if "pool" in labels[i]["note"] else "pond"
            rows.append(dict(feats[i], label=lab, note=labels[i]["note"]))
    cats = ["pond", "pool", "shadow", "other", "unsure"]
    tot = {c: sum(r["label"] == c for r in rows) for c in cats}
    ponds = sorted({body(r) for r in rows if r["label"] == "pond"})
    print(f"{len(rows)} labelled rows ({len(feats)} candidates): " + ", ".join(f"{c} {tot[c]}" for c in cats)
          + f"; {len(ponds)} distinct pond/lake bodies; {len(FILTERS) - 1} filters tried (incl. combinations)")
    print(f"\n| Filter | " + " | ".join(f"{c} kept / {tot[c]}" for c in cats) + " | pond bodies kept |")
    print("|---|" + "---|" * (len(cats) + 1))
    for name, f in FILTERS.items():
        kept = {c: sum(1 for r in rows if r["label"] == c and f(r)) for c in cats}
        kb = len({body(r) for r in rows if r["label"] == "pond" and f(r)})
        print(f"| {name} | " + " | ".join(str(kept[c]) for c in cats) + f" | {kb} / {len(ponds)} |")
    print("\npond rows:")
    for r in rows:
        if r["label"] == "pond":
            print(" ", r["id"], r["role"], "n_idx", r["n_idx"], "of", r["area_px"], "persist_full", r["persist_full"],
                  "B08", r["B08"], "|", body(r))
    ch = FILTERS["N. B and F(25%) and L  <- chosen"]
    print("\nnon-water rows kept by the chosen filter:")
    for r in rows:
        if r["label"] not in ("pond", "pool") and ch(r):
            print(" ", r["id"], r["label"], r["note"])
    print("\nper-label medians:")
    for c in cats:
        sub = [r for r in rows if r["label"] == c]
        med = {k: np.nanmedian([fnum(r[k]) for r in sub]) for k in
               ("B03", "B08", "B11", "ndwi", "mndwi", "persist_idx", "persist_full", "aer_v", "wc_built_50m")}
        print(f"  {c}: " + ", ".join(f"{k} {v:.3f}" for k, v in med.items()))


def validate():
    """End to end: run scan.sentinel_water (the filter as shipped) on every point, for the latest scene and for the
    winter window, and match the ponds it keeps to the labelled candidates (same point and scene date, <= 25 m).
    Writes validate.csv: one row per labelled pond candidate of those scenes, kept or not."""
    from pyproj import Transformer
    feats = list(csv.DictReader(open(FEAT)))
    labels = {r["id"]: r for r in csv.DictReader(open(LABELS))}
    out = []
    jobs = [(p, role, end, days) for p in points()
            for role, end, days in (("latest", TODAY, 120), ("winter", WINTER[1], (WINTER[1] - WINTER[0]).days))]

    def run(job):
        p, role, end, days = job
        for attempt in range(4):
            try:
                return scan.sentinel_water(p["lat"], p["lon"], p["r"], days=days, end=end)
            except Exception as ex:  # network; Planetary Computer answers 429 when pushed
                err = ex
                time.sleep(30 * (attempt + 1))
        return err

    with cf.ThreadPoolExecutor(2) as ex:
        results = list(ex.map(run, jobs))
    for (p, role, end, days), rm in zip(jobs, results):
        g = grid(p["lat"], p["lon"], p["r"] + 60)
        T = Transformer.from_crs("EPSG:4326", g[0], always_xy=True)
        if True:
            if isinstance(rm, Exception):
                print(p["name"], role, "failed:", rm)
                continue
            res, meta = rm
            kept = []
            for o in res:
                if o["kind"] != "pond" or scan.dist_m(o["lat"], o["lon"], p["lat"], p["lon"]) > p["r"]:
                    continue
                X, Y = T.transform(o["lon"], o["lat"])
                kept.append((X - g[4], Y - g[5]))
            cand = [r for r in feats if r["point"] == p["name"] and r["scene_date"] == meta.get("date")]
            print(f"{p['name']} {role}: scene {meta.get('date')}, {len(kept)} ponds kept, dropped {meta.get('ponds_dropped')}, "
                  f"history {meta.get('history_scenes')}, {len(cand)} test candidates on that scene")
            used = set()
            done = {o["id"] for o in out}
            for r in cand:
                if r["id"] in done:  # the winter window can end on the latest scene
                    continue
                # a kept pond matches a candidate when its centre is within half the side of the candidate's
                # equivalent square (25 m at least): without SCL 6 a lake can split into pieces
                tol = max(25.0, 5 * math.sqrt(float(r["area_px"])))
                hit = [j for j, (x, y) in enumerate(kept) if math.hypot(float(r["dx_m"]) - x, float(r["dy_m"]) - y) <= tol]
                ok = bool(hit)
                used.update(hit)
                lab = labels.get(r["id"], {}).get("label", "")
                if lab == "water":
                    lab = "pool" if "pool" in labels[r["id"]]["note"] else "pond"
                out.append(dict(id=r["id"], point=p["name"], role=role, scene_date=r["scene_date"], label=lab,
                                kept_by_scan=int(ok)))
            for j, (x, y) in enumerate(kept):
                if j not in used:  # a pond the scan keeps that the test did not list on this scene
                    near = [r for r in feats if r["point"] == p["name"] and math.hypot(float(r["dx_m"]) - x, float(r["dy_m"]) - y)
                            <= max(25.0, 5 * math.sqrt(float(r["area_px"])))]
                    lab = "unlisted"
                    if near:  # on a candidate of the other scene: take its label
                        lab = labels.get(near[0]["id"], {}).get("label", "")
                        lab = "unlisted near " + ("pool" if lab == "water" and "pool" in labels[near[0]["id"]]["note"]
                                                  else "pond" if lab == "water" else lab)
                    out.append(dict(id="", point=p["name"], role=role, scene_date=meta.get("date"), label=lab,
                                    kept_by_scan=1, dx_m=round(x), dy_m=round(y)))
    with open(HERE / "validate.csv", "w", newline="") as f:
        w = csv.DictWriter(f, ["id", "point", "role", "scene_date", "label", "kept_by_scan", "dx_m", "dy_m"])
        w.writeheader()
        w.writerows(out)
    cats = ["pond", "pool", "shadow", "other", "unsure", ""] + sorted({r["label"] for r in out if r["label"].startswith("unlisted")})
    print("\nkept by scan.py / candidates, per label:")
    for c in cats:
        sub = [r for r in out if r["label"] == c]
        if sub:
            print(f"  {c or 'unlabelled'}: {sum(r['kept_by_scan'] for r in sub)} / {len(sub)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["collect", "evaluate", "validate"])
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--rule", choices=["reflectance", "dn"], default="reflectance")
    a = ap.parse_args()
    RULE = a.rule
    FEAT, LABELS = HERE / f"features_{a.rule}.csv", HERE / f"labels_{a.rule}.csv"
    {"collect": lambda: collect(a.only), "evaluate": evaluate, "validate": validate}[a.cmd]()
