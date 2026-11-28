"""Area context around one point: surface heat (Landsat) and houses on low ground by a stream (DEM + HAND).

Both were the satellite layers linked to dengue at the same literacy and house share in BH, 2010-2019
(see docs/evidence.md; the analysis code is in the dengue-alert repo). They describe the area, not single breeding sites.

Used by scan.py; can also run alone:
  .venv/bin/python scanner/context.py LAT LON [--radius 500] [--out DIR]

Sources (Microsoft Planetary Computer, anonymous SAS token):
  Landsat 8/9 Collection 2 L2, thermal band (lwir11), last 12 months, cloud masked with QA_PIXEL.
    Hot-season scenes first. Each scene minus the median of the built-up pixels in a ~10 km box, then the per-pixel
    median across scenes: "degrees warmer than the typical built-up area around", which removes the day-to-day
    weather offset. The level is the circle's percentile among those built-up pixels.
  Copernicus DEM GLO-30 -> HAND (height above nearest drainage) with pysheds; streams drain >= 0.25 km2.
  ESA WorldCover 2021 (10 m) for where the built-up area is: both measures are taken on built pixels.
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import json
import math
import threading
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
STAC = "https://planetarycomputer.microsoft.com/api/stac/v1"
RES = 30  # m
LOW_HAND_M = 5  # "low ground": less than 5 m above the nearest stream
STREAM_CELLS = 278  # 0.25 km2 / 900 m2
# BH reference for low ground: the 152 health-centre catchments (dengue-alert repo, analyses/hypotheses/environment/features_env.csv),
# percentiles 20/50/80. Heat is relative to the built-up area around the point instead (season and sensor change the
# absolute contrast, so a fixed BH threshold would not carry over).
BH_REF = {"low_ground_built_share": [0.078, 0.142, 0.217]}
ENV = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="5", GDAL_HTTP_RETRY_DELAY="2",
           CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif,.TIF,.tiff", GDAL_HTTP_MULTIRANGE="YES", VSI_CACHE="TRUE")


def _json(url, body=None):
    import urllib.request
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
                                 headers={"User-Agent": "radar-dengue-prototype/0.1", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)


_tok = {}  # collection -> (token, expiry)
_tok_lock = threading.Lock()


def _token(col, margin_s=300):
    """Planetary Computer SAS token, cached per collection until 5 minutes before its expiry (msft:expiry, under
    an hour after issue). Cached for good, an API process failed every read with HTTP 403 an hour after its first
    scan."""
    now = dt.datetime.now(dt.timezone.utc)
    with _tok_lock:
        tok, exp = _tok.get(col, (None, None))
        if tok and (exp - now).total_seconds() > margin_s:
            return tok
    js = _json(f"https://planetarycomputer.microsoft.com/api/sas/v1/token/{col}")
    try:
        exp = dt.datetime.fromisoformat(js["msft:expiry"].replace("Z", "+00:00"))
    except (KeyError, ValueError):
        exp = now + dt.timedelta(minutes=10)
    with _tok_lock:
        _tok[col] = (js["token"], exp)
    return js["token"]


def read_ahead(fn, items, workers, want=None, accept=None):
    """[(item, fn(item))] in item order with up to `workers` calls in flight, stopping once `want` results passed
    accept(item, result). It replaces loops that read one item at a time and stop at the same place, so the result
    is theirs; an error for an item is raised when its turn comes, as the loop would raise it. Reads started past
    the stop are left to finish unread."""
    out, futs, nxt = [], {}, 0
    ex = cf.ThreadPoolExecutor(max(1, workers), thread_name_prefix="read")
    try:
        for i, it in enumerate(items):
            while nxt < len(items) and nxt < i + workers:
                futs[nxt] = ex.submit(fn, items[nxt])
                nxt += 1
            res = futs.pop(i).result()
            if accept is None or accept(it, res):
                out.append((it, res))
                if want is not None and len(out) >= want:
                    break
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
    return out


def _grid(lat, lon, half):
    """Local UTM grid (crs, transform, w, h) of +-half metres around the point, and the point's pixel."""
    from pyproj import Transformer
    from rasterio.transform import from_origin
    zone = int((lon + 180) // 6) + 1
    crs = f"EPSG:{32700 + zone if lat < 0 else 32600 + zone}"
    x, y = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform(lon, lat)
    x0, y1 = math.floor((x - half) / RES) * RES, math.ceil((y + half) / RES) * RES
    n = int(round(2 * half / RES))
    tr = from_origin(x0, y1, RES, RES)
    return crs, tr, n, n, ((x - x0) / RES, (y1 - y) / RES)


def _warp(href, crs, tr, w, h, resampling, nodata):
    import rasterio
    from rasterio.vrt import WarpedVRT
    with rasterio.Env(**ENV), rasterio.open(href) as src:
        nd = nodata if nodata is not None else src.nodata
        with WarpedVRT(src, crs=crs, transform=tr, width=w, height=h, resampling=resampling,
                       src_nodata=nd, nodata=nd if nd is not None else 0) as v:
            return v.read(1)


def _search(body):
    return _json(f"{STAC}/search", body).get("features", [])


def heat(lat, lon, g, built_mask=None, max_scenes=10, log=print, workers=8):
    from rasterio.enums import Resampling
    crs, tr, w, h, _ = g
    end = dt.date.today()
    items = _search({"collections": ["landsat-c2-l2"], "intersects": {"type": "Point", "coordinates": [lon, lat]},
                     "datetime": f"{end - dt.timedelta(days=540)}T00:00:00Z/{end}T23:59:59Z",
                     "query": {"eo:cloud_cover": {"lt": 60}, "platform": {"in": ["landsat-8", "landsat-9"]}},
                     "sortby": [{"field": "eo:cloud_cover", "direction": "asc"}], "limit": 60})
    # hot season first (Oct-Mar in the south, Apr-Sep in the north): surface contrasts are largest then
    hot = (10, 11, 12, 1, 2, 3) if lat < 0 else (4, 5, 6, 7, 8, 9)
    items.sort(key=lambda it: int(it["properties"]["datetime"][5:7]) not in hot)
    tok = _token("landsat-c2-l2")

    def read(it):
        st = _warp(it["assets"]["lwir11"]["href"] + "?" + tok, crs, tr, w, h, Resampling.nearest, 0).astype(np.float32)
        qa = _warp(it["assets"]["qa_pixel"]["href"] + "?" + tok, crs, tr, w, h, Resampling.nearest, 1)
        bad = (st == 0) | ((qa & 0b11110) > 0) | (qa == 1)  # fill, dilated cloud, cirrus, cloud, shadow
        return st, bad

    # scenes read `workers` at a time, taken in this order until max_scenes are clear (as a one-by-one loop would)
    stack, used = [], []
    for it, (st, bad) in read_ahead(read, items, workers, want=max_scenes, accept=lambda it, r: (~r[1]).mean() >= 0.5):
        c = st * 0.00341802 + 149.0 - 273.15
        c[bad] = np.nan
        stack.append(c - np.nanmedian(c[built_mask]) if built_mask is not None else c - np.nanmedian(c))
        used.append(it["properties"]["datetime"][:10])
    if not stack:
        return None, dict(scenes=0, note="no clear Landsat scene in the last 12 months")
    with np.errstate(all="ignore"):
        anom = np.nanmedian(np.array(stack), 0)
    log(f"landsat: {len(used)} clear scenes ({min(used)} to {max(used)})")
    return anom, dict(scenes=len(used), dates=sorted(used))


def low_ground(lat, lon, g, log=print):
    from rasterio.enums import Resampling
    crs, tr, w, h, _ = g
    items = _search({"collections": ["cop-dem-glo-30"], "intersects": {"type": "Point", "coordinates": [lon, lat]}, "limit": 4})
    # the box can cross a 1-degree tile edge: also take tiles touching the box corners
    from pyproj import Transformer
    T = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    x0, y1 = tr.c, tr.f
    lons, lats = T.transform([x0, x0 + w * RES], [y1 - h * RES, y1])
    items += _search({"collections": ["cop-dem-glo-30"], "bbox": [min(lons), min(lats), max(lons), max(lats)], "limit": 8})
    tok = _token("cop-dem-glo-30")
    elev = np.full((h, w), np.nan, np.float32)
    for href in {it["assets"]["data"]["href"] for it in items}:
        a = _warp(href + "?" + tok, crs, tr, w, h, Resampling.bilinear, -32767).astype(np.float32)
        ok = (a > -1000) & (a != 0)
        elev[ok] = a[ok]
    if not hasattr(np, "in1d"):  # pysheds 0.5 still calls the removed numpy.in1d
        np.in1d = lambda a, b, **k: np.isin(np.ravel(a), b, **k)
    import pyproj
    from pysheds.grid import Grid
    from pysheds.sview import Raster, ViewFinder
    e = np.where(np.isfinite(elev), elev, np.nanmin(elev))
    vf = ViewFinder(affine=tr, shape=e.shape, crs=pyproj.Proj(crs), nodata=np.float32(-9999))
    gr = Grid(viewfinder=vf)
    dem = gr.resolve_flats(gr.fill_depressions(gr.fill_pits(Raster(e, viewfinder=vf))))
    fdir = gr.flowdir(dem)
    acc = gr.accumulation(fdir)
    hand = np.asarray(gr.compute_hand(fdir, dem, acc > STREAM_CELLS), np.float32)
    log("dem: HAND computed")
    return hand, np.asarray(acc, np.float32) > STREAM_CELLS


def built(lat, lon, g):
    from rasterio.enums import Resampling
    crs, tr, w, h, _ = g
    items = _search({"collections": ["esa-worldcover"], "intersects": {"type": "Point", "coordinates": [lon, lat]}, "limit": 4})
    items = [it for it in items if "2021" in it["id"] or it["properties"].get("esa_worldcover:product_version", "").startswith("2")]
    tok = _token("esa-worldcover")
    # read at 10 m on a 3x finer grid, then the built share of each 30 m cell
    from rasterio.transform import Affine
    tr10 = tr * Affine.scale(1 / 3)
    cls = _warp(items[0]["assets"]["map"]["href"] + "?" + tok, crs, tr10, w * 3, h * 3, Resampling.nearest, 0)
    share = (cls == 50).reshape(h, 3, w, 3).mean((1, 3))
    return share >= 0.5


def _pct(v, ref):
    lo, mid, hi = ref
    return "alto" if v >= hi else ("acima da média" if v >= mid else ("abaixo da média" if v >= lo else "baixo"))


def context(lat, lon, radius=500, out=None, log=print):
    """Heat and low-ground summary for the circle. Returns (summary dict, arrays for drawing)."""
    half = max(5000, radius + 3000)
    g = _grid(lat, lon, half)
    crs, tr, w, h, (cx, cy) = g
    yy, xx = np.mgrid[0:h, 0:w]
    circle = (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= (radius / RES) ** 2
    # low ground needs only the DEM: it runs beside WorldCover and heat (heat needs the built mask). Its log line
    # waits for heat's, so the lines keep their old order (the API turns them into progress stages).
    low_log = []
    ex = cf.ThreadPoolExecutor(1, thread_name_prefix="low-ground")
    f_low = ex.submit(low_ground, lat, lon, g, log=low_log.append)
    try:
        return _context(lat, lon, radius, out, log, g, circle, f_low, low_log)
    finally:
        ex.shutdown(wait=True)  # an error in built() or heat() waits for low ground instead of leaving it running


def _context(lat, lon, radius, out, log, g, circle, f_low, low_log):
    cx, cy = g[4]
    b = built(lat, lon, g)
    inb = circle & b
    res = dict(radius_m=radius, built_cells=int(inb.sum()), grid_m=RES)
    anom, hmeta = heat(lat, lon, g, built_mask=b, log=log)
    res["landsat"] = hmeta
    if anom is not None and inb.sum():
        # relative heat: each built pixel's percentile among all built pixels of the ~10 km box, averaged in the circle
        ref = np.sort(anom[b & np.isfinite(anom)])
        v = anom[inb & np.isfinite(anom)]
        pct = float(np.mean(np.searchsorted(ref, v) / len(ref)) * 100)
        res["heat_anom_built_c"] = round(float(np.mean(v)), 2)
        res["heat_percentile"] = round(pct)
        res["heat_level"] = "mais quente que o entorno" if pct >= 60 else ("mais fresco que o entorno" if pct <= 40 else "na média do entorno")
    hand, streams = f_low.result()
    for line in low_log:
        log(line)
    if inb.sum():
        v = float(np.mean(hand[inb] < LOW_HAND_M))
        res["low_ground_built_share"] = round(v, 3)
        res["low_ground_level"] = _pct(v, BH_REF["low_ground_built_share"])
        res["hand_built_median_m"] = round(float(np.median(hand[inb])), 1)
    res["bh_reference_p20_p50_p80"] = BH_REF
    res["texto"] = texto(res)
    arrays = dict(anom=anom, hand=hand, streams=streams, built=b, circle=circle, center=(cx, cy), radius_px=radius / RES)
    if out:
        Path(out).mkdir(parents=True, exist_ok=True)
        draw(arrays, res, Path(out) / "context.png")
    return res, arrays


def texto(r):
    lines = []
    if "heat_anom_built_c" in r:
        lines.append(f"Calor: a área construída no raio está {r['heat_anom_built_c']:+.1f} °C em relação à área construída "
                     f"típica num entorno de ~10 km, mais quente que {r['heat_percentile']}% dela ({r['heat_level']}). "
                     "Em BH, bairros mais quentes tiveram mais dengue mesmo comparando bairros de mesma renda (2010-2019).")
    if "low_ground_built_share" in r:
        lines.append(f"Terreno baixo: {r['low_ground_built_share']:.0%} das casas no raio estão a menos de {LOW_HAND_M} m "
                     f"acima do córrego mais próximo ({r['low_ground_level']} para BH). Fundo de vale junta umidade e água parada "
                     "e, em BH, teve mais dengue nas mesmas condições de renda.")
    return lines


def draw(a, r, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap, TwoSlopeNorm
    cx, cy, rp = *a["center"], a["radius_px"]
    pad = rp * 1.6
    x0, x1, y0, y1 = int(cx - pad), int(cx + pad), int(cy - pad), int(cy + pad)
    fig, axs = plt.subplots(1, 2, figsize=(9, 4.6))
    if a["anom"] is not None:
        an = a["anom"][y0:y1, x0:x1]
        lim = max(1.0, float(np.nanpercentile(np.abs(an), 98)))
        im = axs[0].imshow(an, cmap="RdBu_r", norm=TwoSlopeNorm(0, -lim, lim))
        fig.colorbar(im, ax=axs[0], fraction=0.046, pad=0.02, label="°C vs área construída típica")
    axs[0].set_title("Calor de superfície (Landsat)", fontsize=10, loc="left", color="#0b0b0b")
    low = (a["hand"] < LOW_HAND_M) & a["built"]
    layer = np.zeros(a["hand"].shape, np.uint8)
    layer[a["built"]] = 1
    layer[low] = 2
    layer[a["streams"]] = 3
    axs[1].imshow(layer[y0:y1, x0:x1], cmap=ListedColormap(["#fcfcfb", "#d9d8d4", "#2a78d6", "#104281"]), vmin=0, vmax=3,
                  interpolation="nearest")
    axs[1].set_title(f"Casas a < {LOW_HAND_M} m acima do córrego (azul)", fontsize=10, loc="left", color="#0b0b0b")
    for ax in axs:
        ax.add_patch(plt.Circle((cx - x0, cy - y0), rp, fill=False, color="#0b0b0b", lw=1.4, ls="--"))
        ax.plot(cx - x0, cy - y0, marker="+", color="#0b0b0b", ms=10)
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_visible(False)
    sub = []
    if "heat_anom_built_c" in r:
        sub.append(f"calor: {r['heat_level']} ({r['heat_percentile']}º percentil)")
    if "low_ground_built_share" in r:
        sub.append(f"terreno baixo {r['low_ground_built_share']:.0%} das casas ({r['low_ground_level']})")
    fig.suptitle(f"Contexto do raio de {r['radius_m']} m: " + "; ".join(sub), x=0.02, ha="left", fontsize=10.5, color="#0b0b0b")
    fig.text(0.02, 0.02, "Cinza: área construída (ESA WorldCover). Azul escuro: córregos derivados do relevo (Copernicus DEM). "
             "Pixels de 30 m.", fontsize=7.5, color="#52514e")
    fig.tight_layout(rect=(0, 0.04, 1, 0.93))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("lat", type=float)
    ap.add_argument("lon", type=float)
    ap.add_argument("--radius", type=int, default=500)
    ap.add_argument("--out")
    x = ap.parse_args()
    out = x.out or HERE / "out" / f"{x.lat:.5f}_{x.lon:.5f}_{x.radius}m"
    r, _ = context(x.lat, x.lon, x.radius, out)
    print(json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
