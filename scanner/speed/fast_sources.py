"""Faster copies of the network stages, each meant to give the same output as the product function.

Only the I/O pattern changes: independent reads run in threads, in the same order of decision as the product code.
The product modules (scanner/scan.py, scanner/context.py) are imported, never edited; their helpers are reused.

- sentinel_water_fast: scan.sentinel_water with (a) the candidate scenes' B03 + SCL read ahead in parallel, still
  taking the first clear scene in the STAC order, (b) B08 and B11 read together, (c) the one-year history search sent
  at the start, (d) every history month in flight at once (12 threads instead of 6). Same scene, same masks.
- heat_parallel: context.heat with the Landsat scenes read ahead in parallel (lwir11 + qa_pixel), consumed in the
  product's order and stopped at the same 10 clear scenes.
- context_concurrent: context.context with WorldCover and the DEM low ground started together, heat started as soon
  as the built mask exists (heat needs it), optionally heat_parallel.
- overpass_get: a request policy for scan.osm_points (one attempt per instance on a timeout, one quick retry on a fast
  5xx), installed per thread so other threads keep scan.get.
- gdal_env(): context.py's GDAL options (no directory listing on open, multirange, VSI cache) as process environment,
  so sentinel_water's opens get them too.
- clear_gdal_cache(): GDAL's in-process /vsicurl/ cache, cleared between timed runs so a second run of the same place
  does not read from memory.
"""
import concurrent.futures as cf
import ctypes
import datetime as dt
import glob
import os
import sys
import threading
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import context  # noqa: E402
import scan  # noqa: E402

GDAL_ENV = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MULTIRANGE="YES", VSI_CACHE="TRUE",
                CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif,.TIF,.tiff")


def gdal_env(on=True):
    for k, v in GDAL_ENV.items():
        if on:
            os.environ[k] = v
        else:
            os.environ.pop(k, None)


_GDAL = None


def clear_gdal_cache():
    global _GDAL
    try:
        if _GDAL is None:
            import rasterio
            _GDAL = ctypes.CDLL(glob.glob(rasterio.__path__[0] + "/.dylibs/libgdal*")[0])
        _GDAL.VSICurlClearCache()
        return True
    except Exception:
        return False


def _in_order(fn, items, workers, want=None, accept=None):
    """Run fn(item) with up to `workers` in flight, hand results back in item order. accept(item, result) -> bool;
    stop once `want` items were accepted (pending reads are cancelled or left to finish unread). An exception for an
    item is raised when its turn comes, as the sequential loop would raise it."""
    out = []
    with cf.ThreadPoolExecutor(workers) as ex:
        futs = {}
        nxt = 0
        for i, it in enumerate(items):
            while nxt < len(items) and nxt < i + workers:
                futs[nxt] = ex.submit(fn, items[nxt])
                nxt += 1
            res = futs.pop(i).result()
            if accept is None or accept(it, res):
                out.append((it, res))
                if want is not None and len(out) >= want:
                    break
        for f in futs.values():
            f.cancel()
    return out


# ---------- Sentinel-2 ----------

def sentinel_water_fast(lat, lon, r, days=120, end=None, lookahead=4, history_workers=12):
    """scan.sentinel_water with parallel reads. Same output (see module doc)."""
    import cv2
    import rasterio
    from pyproj import Transformer
    from rasterio.warp import transform_bounds
    from rasterio.windows import from_bounds

    s, w, n, e = scan.bbox(lat, lon, r)
    end = end or dt.date.today()
    body = {"collections": ["sentinel-2-l2a"], "intersects": {"type": "Point", "coordinates": [lon, lat]},
            "datetime": f"{end - dt.timedelta(days=days)}T00:00:00Z/{end}T23:59:59Z",
            "query": {"eo:cloud_cover": {"lt": 40}}, "sortby": [{"field": "datetime", "direction": "desc"}], "limit": 15}
    hbody = {"collections": ["sentinel-2-l2a"], "intersects": {"type": "Point", "coordinates": [lon, lat]},
             "datetime": f"{end - dt.timedelta(days=365)}T00:00:00Z/{end}T23:59:59Z",
             "query": {"eo:cloud_cover": {"lt": 40}}, "sortby": [{"field": "datetime", "direction": "desc"}], "limit": 200}
    pool = cf.ThreadPoolExecutor(3)
    f_items = pool.submit(scan.get_json, f"{scan.STAC}/search", body)
    f_tok = pool.submit(scan.get_json, "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a")
    f_hist = pool.submit(scan.get_json, f"{scan.STAC}/search", hbody)   # needed only when a pond turns up
    items = f_items.result().get("features", [])
    tok = f_tok.result()["token"]

    def read(item, band, shape=None):
        with rasterio.open(item["assets"][band]["href"] + "?" + tok) as ds:
            bb = transform_bounds("EPSG:4326", ds.crs, w, s, e, n)
            win = from_bounds(*bb, ds.transform)
            a = ds.read(1, window=win, out_shape=shape, boundless=True, fill_value=0).astype(float)
            return a, ds.window_transform(win), ds.crs

    def first(item):
        # the product reads B03 for the shape, then SCL at that shape: same here, B03 first in this thread
        b3, tr, crs = read(item, "B03")
        scl = read(item, "SCL", b3.shape)[0]
        return b3, tr, crs, scl

    def clear(item, res):
        scl = res[3]
        return not (float(np.isin(scl, [3, 8, 9, 10]).mean()) > 0.05 or float((scl == 0).mean()) > 0.05)

    try:
        got = _in_order(first, items, lookahead, want=1, accept=clear)
        if not got:
            return [], dict(scene=None, scenes_checked=len(items), note="no clear scene in window")
        it, (b3, tr, crs, scl) = got[0]
        shape = b3.shape
        cloud = float(np.isin(scl, [3, 8, 9, 10]).mean())
        with cf.ThreadPoolExecutor(2) as ex2:
            f8, f11 = ex2.submit(read, it, "B08", shape), ex2.submit(read, it, "B11", shape)
            b8, b11 = f8.result()[0], f11.result()[0]
        water = scan._s2_index_water(b3, b8, b11, scan._s2_offset(it)).astype(np.uint8)
        T = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
        n_, lab, st, cen = cv2.connectedComponentsWithStats(water, connectivity=8)
        H, W = water.shape
        res, masks = [], []
        for i in range(1, n_):
            x, y, ww, hh, a = st[i]
            if a < 3:
                continue
            fill = a / (ww * hh)
            elong = max(ww, hh) / max(1, min(ww, hh))
            edge = x == 0 or y == 0 or x + ww >= W or y + hh >= H
            river = (a >= 15 and fill < 0.25) or elong >= 4 or (edge and fill < 0.35 and a >= 8)
            X, Y = tr * (cen[i][0] + 0.5, cen[i][1] + 0.5)
            plon, plat = T.transform(X, Y)
            res.append(dict(kind="river" if river else "pond", lat=round(plat, 6), lon=round(plon, 6),
                            area_m2=int(a * 100), fill=round(fill, 2), elong=round(elong, 1), edge=bool(edge)))
            masks.append(lab == i)
        meta = dict(scene=it["id"], date=it["properties"]["datetime"][:10], cloud_in_circle=round(cloud, 3),
                    scenes_checked=items.index(it) + 1)
        ponds = [k for k, o in enumerate(res) if o["kind"] == "pond"]
        drop = dict(bright_nir=0, not_persistent=0)
        if ponds:
            off = scan._s2_offset(it)
            for k in ponds:
                res[k]["b08"] = round(float((b8[masks[k]] - off).mean()) / 1e4, 3)
            hist = _s2_history_fast(f_hist.result(), meta["date"], crs, tr, shape, tok, history_workers)
            meta["history_scenes"] = len(hist)
            for k in ponds:
                if hist:
                    res[k]["persist"] = round(float(np.mean([h[masks[k]].mean() >= 1 / 3 for h in hist])), 2)
            keep = []
            for k, o in enumerate(res):
                if o["kind"] == "pond" and o["b08"] >= scan.S2_NIR_MAX:
                    drop["bright_nir"] += 1
                elif o["kind"] == "pond" and o.get("persist", 1) < scan.S2_PERSIST_MIN:
                    drop["not_persistent"] += 1
                else:
                    keep.append(o)
            res = keep
        meta["ponds_dropped"] = drop
        return res, meta
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def _s2_history_fast(search, skip_date, crs, tr, shape, tok, workers, per_month_tries=3):
    """scan._s2_water_history from an already returned search, every month at once."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.vrt import WarpedVRT
    months = {}
    for it in search.get("features", []):
        d = it["properties"]["datetime"][:10]
        if d != skip_date:
            months.setdefault(d[:7], []).append(it)
    H, W = shape

    def band(it, b):
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), rasterio.open(it["assets"][b]["href"] + "?" + tok) as src:
            with WarpedVRT(src, crs=crs, transform=tr, width=W, height=H, resampling=Resampling.nearest,
                           src_nodata=0, nodata=0) as v:
                return v.read(1).astype(float)

    def month(its):
        for it in its[:per_month_tries]:
            try:
                scl = band(it, "SCL")
                if np.isin(scl, [3, 8, 9, 10]).mean() > 0.05 or (scl == 0).mean() > 0.05:
                    continue
                b3, b8, b11 = band(it, "B03"), band(it, "B08"), band(it, "B11")
            except Exception:
                continue
            return scan._s2_index_water(b3, b8, b11, scan._s2_offset(it)) | (scl == 6)
        return None

    with cf.ThreadPoolExecutor(max(1, min(workers, len(months)))) as ex:
        return [m for m in ex.map(month, months.values()) if m is not None]


# ---------- Landsat heat ----------

def heat_parallel(lat, lon, g, built_mask=None, max_scenes=10, log=print, workers=8):
    """context.heat with the scene reads in parallel; same scenes, same order, same median."""
    from rasterio.enums import Resampling
    crs, tr, w, h, _ = g
    end = dt.date.today()
    items = context._search({"collections": ["landsat-c2-l2"], "intersects": {"type": "Point", "coordinates": [lon, lat]},
                             "datetime": f"{end - dt.timedelta(days=540)}T00:00:00Z/{end}T23:59:59Z",
                             "query": {"eo:cloud_cover": {"lt": 60}, "platform": {"in": ["landsat-8", "landsat-9"]}},
                             "sortby": [{"field": "eo:cloud_cover", "direction": "asc"}], "limit": 60})
    hot = (10, 11, 12, 1, 2, 3) if lat < 0 else (4, 5, 6, 7, 8, 9)
    items.sort(key=lambda it: int(it["properties"]["datetime"][5:7]) not in hot)
    tok = context._token("landsat-c2-l2")

    def read(it):
        st = context._warp(it["assets"]["lwir11"]["href"] + "?" + tok, crs, tr, w, h, Resampling.nearest, 0).astype(np.float32)
        qa = context._warp(it["assets"]["qa_pixel"]["href"] + "?" + tok, crs, tr, w, h, Resampling.nearest, 1)
        return st, qa

    def ok(it, r):
        st, qa = r
        bad = (st == 0) | ((qa & 0b11110) > 0) | (qa == 1)
        return (~bad).mean() >= 0.5

    got = _in_order(read, items, workers, want=max_scenes, accept=ok)
    stack, used = [], []
    for it, (st, qa) in got:
        bad = (st == 0) | ((qa & 0b11110) > 0) | (qa == 1)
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


def context_concurrent(lat, lon, radius=500, out=None, log=print, fast_heat=True, timings=None):
    """context.context with built || low_ground, then heat once built is in (copy of its body; same result)."""
    t_start = time.perf_counter()
    half = max(5000, radius + 3000)
    g = context._grid(lat, lon, half)
    crs, tr, w, h, (cx, cy) = g
    yy, xx = np.mgrid[0:h, 0:w]
    circle = (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= (radius / context.RES) ** 2
    heat_fn = heat_parallel if fast_heat else context.heat
    tm = timings if timings is not None else {}

    def timed(name, f, *a, **kw):
        t0 = time.perf_counter()
        try:
            return f(*a, **kw)
        finally:
            tm[name] = round(time.perf_counter() - t0, 2)
            tm[name + "_end"] = round(time.perf_counter() - t_start, 2)

    with cf.ThreadPoolExecutor(2) as ex:
        f_low = ex.submit(timed, "low_ground", context.low_ground, lat, lon, g, log=log)
        b = timed("built", context.built, lat, lon, g)
        inb = circle & b
        res = dict(radius_m=radius, built_cells=int(inb.sum()), grid_m=context.RES)
        anom, hmeta = timed("heat", heat_fn, lat, lon, g, built_mask=b, log=log)
        res["landsat"] = hmeta
        if anom is not None and inb.sum():
            ref = np.sort(anom[b & np.isfinite(anom)])
            v = anom[inb & np.isfinite(anom)]
            pct = float(np.mean(np.searchsorted(ref, v) / len(ref)) * 100)
            res["heat_anom_built_c"] = round(float(np.mean(v)), 2)
            res["heat_percentile"] = round(pct)
            res["heat_level"] = "mais quente que o entorno" if pct >= 60 else ("mais fresco que o entorno" if pct <= 40 else "na média do entorno")
        hand, streams = f_low.result()
    if inb.sum():
        v = float(np.mean(hand[inb] < context.LOW_HAND_M))
        res["low_ground_built_share"] = round(v, 3)
        res["low_ground_level"] = context._pct(v, context.BH_REF["low_ground_built_share"])
        res["hand_built_median_m"] = round(float(np.median(hand[inb])), 1)
    res["bh_reference_p20_p50_p80"] = context.BH_REF
    res["texto"] = context.texto(res)
    arrays = dict(anom=anom, hand=hand, streams=streams, built=b, circle=circle, center=(cx, cy), radius_px=radius / context.RES)
    if out:
        Path(out).mkdir(parents=True, exist_ok=True)
        timed("draw", context.draw, arrays, res, Path(out) / "context.png")
    return res, arrays


# ---------- Overpass request policy ----------

_tl = threading.local()
_REAL_GET = None


def install_get_dispatch():
    """Make scan.get consult a per-thread override. Other threads keep the product get()."""
    global _REAL_GET
    if _REAL_GET is not None:
        return
    _REAL_GET = scan.get

    def get(url, data=None, timeout=60, headers=None):
        f = getattr(_tl, "get", None)
        return (f or _REAL_GET)(url, data, timeout, headers)
    scan.get = get


def overpass_get(url, data=None, timeout=60, headers=None, fast_fail_s=10, backoff_s=3, log=None):
    """One attempt per instance when it times out (retrying a 90 s timeout costs another 90 s); one more try
    after `backoff_s` when the instance answers an error fast (502/504 under load)."""
    for attempt in range(2):
        t0 = time.perf_counter()
        try:
            return _single(url, data, timeout, headers)
        except Exception as ex:
            took = time.perf_counter() - t0
            if log:
                log(f"overpass {url.split('/')[2]} attempt {attempt + 1}: {type(ex).__name__} after {took:.1f} s")
            if attempt == 1 or took > fast_fail_s:
                raise
            time.sleep(backoff_s)


def _single(url, data=None, timeout=60, headers=None):
    import urllib.request
    h = dict(scan.UA, **(headers or {}))
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=timeout) as r:
        return r.read()


def osm_points_policy(lat, lon, r, log=None):
    """scan.osm_points (unchanged parsing) with overpass_get as this thread's request function."""
    install_get_dispatch()
    _tl.get = lambda url, data=None, timeout=60, headers=None: overpass_get(url, data, timeout, headers, log=log)
    try:
        return scan.osm_points(lat, lon, r)
    finally:
        _tl.get = None


# ---------- SAS token refresh ----------
# context._token caches one Planetary Computer SAS token per collection for the life of the process. The tokens
# expire (msft:expiry, under an hour after issue), so a long-running API process starts failing every context read
# with HTTP 403 about an hour after its first scan. This keeps the cache but drops a token 5 minutes before expiry.
_tok_exp = {}
_tok_lock = threading.Lock()


def _token_refreshing(col, margin_s=300):
    now = dt.datetime.now(dt.timezone.utc)
    with _tok_lock:
        exp = _tok_exp.get(col)
        if col in context._tok and exp is not None and (exp - now).total_seconds() > margin_s:
            return context._tok[col]
    js = context._json(f"https://planetarycomputer.microsoft.com/api/sas/v1/token/{col}")
    try:
        exp = dt.datetime.fromisoformat(js["msft:expiry"].replace("Z", "+00:00"))
    except Exception:
        exp = now + dt.timedelta(minutes=10)
    with _tok_lock:
        context._tok[col] = js["token"]
        _tok_exp[col] = exp
    return js["token"]


def install_token_refresh():
    """Replace context._token with the expiry-aware version (all callers look it up through the module)."""
    context._token = _token_refreshing
