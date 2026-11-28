"""Request-level profile of the network stages: Sentinel-2 water (scan.sentinel_water) and the area context
(context.context: WorldCover, Landsat heat, DEM low ground). No Esri tiles, no Overpass.

Run (repo root):
    .venv/bin/python -I scanner/speed/profile_network.py --loc vendanova_bh [--gdal-env]

Every STAC search, token request, raster open and raster read is timed and labelled. --gdal-env sets the GDAL
options context.py uses (GDAL_DISABLE_READDIR_ON_OPEN=EMPTY_DIR and friends) as process environment variables
before anything runs, so sentinel_water's reads (which open rasters without them) get them too.
Writes out/pipeline/netprofile_<loc>[_gdalenv]_<time>.json.
"""
import argparse
import datetime as dt
import functools
import os
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

EVENTS = []
_lock = threading.Lock()
T0 = [time.perf_counter()]


def rec(kind, label, t0, t1, ok=True):
    with _lock:
        EVENTS.append(dict(kind=kind, label=label, start=round(t0 - T0[0], 3), seconds=round(t1 - t0, 3),
                           thread=threading.current_thread().name, ok=ok))


def label_url(url):
    u = str(url).split("?")[0]
    if "/sas/" in u:
        return "token " + u.rsplit("/", 1)[-1]
    if u.endswith("/search"):
        return "stac search"
    for k in ("sentinel2", "landsat", "cop-dem", "esa-worldcover", "esa_worldcover", "copernicus", "worldcover"):
        if k in u.lower():
            return f"{k} {u.rsplit('/', 1)[-1][-24:]}"
    return u[-60:]


def wrap_fn(mod, attr, kind, lab=lambda a, kw: label_url(a[0]) if a else ""):
    f = getattr(mod, attr)

    @functools.wraps(f)
    def w(*a, **kw):
        t0 = time.perf_counter()
        ok = True
        try:
            return f(*a, **kw)
        except Exception:
            ok = False
            raise
        finally:
            rec(kind, lab(a, kw), t0, time.perf_counter(), ok)
    setattr(mod, attr, w)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--loc", default="vendanova_bh")
    ap.add_argument("--gdal-env", action="store_true")
    ap.add_argument("--skip-s2", action="store_true")
    ap.add_argument("--skip-context", action="store_true")
    a = ap.parse_args()
    if a.gdal_env:
        os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MULTIRANGE="YES", VSI_CACHE="TRUE",
                          CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif,.TIF,.tiff")
    import rasterio
    import rasterio.io
    import rasterio.vrt
    scan = common.use_main_cache()
    import context
    lat, lon = common.LOCATIONS[a.loc][:2]

    wrap_fn(scan, "get_json", "http_json")
    wrap_fn(context, "_json", "http_json")
    wrap_fn(context, "_warp", "warp_read")
    real_open = rasterio.open

    def timed_open(fp, *aa, **kw):
        t0 = time.perf_counter()
        try:
            return real_open(fp, *aa, **kw)
        finally:
            rec("open", label_url(fp), t0, time.perf_counter())
    rasterio.open = timed_open
    for cls in (rasterio.io.DatasetReader, rasterio.vrt.WarpedVRT):
        real_read = cls.read

        def read(self, *aa, _r=real_read, _c=cls.__name__, **kw):
            t0 = time.perf_counter()
            try:
                return _r(self, *aa, **kw)
            finally:
                rec("read", f"{_c} {label_url(self.name)}", t0, time.perf_counter())
        cls.read = read

    stages = {}
    T0[0] = time.perf_counter()
    if not a.skip_s2:
        t0 = time.perf_counter()
        try:
            water, meta = scan.sentinel_water(lat, lon, common.RADIUS)
            stages["sentinel_water"] = dict(seconds=round(time.perf_counter() - t0, 2), n=len(water), meta=meta)
        except Exception as ex:
            stages["sentinel_water"] = dict(seconds=round(time.perf_counter() - t0, 2), error=repr(ex)[:300])
    if not a.skip_context:
        for attr in ("built", "heat", "low_ground"):
            f = getattr(context, attr)

            def w(*aa, _f=f, _n=attr, **kw):
                t0 = time.perf_counter()
                try:
                    return _f(*aa, **kw)
                finally:
                    stages[f"context_{_n}"] = dict(seconds=round(time.perf_counter() - t0, 2))
            setattr(context, attr, w)
        t0 = time.perf_counter()
        try:
            res, _ = context.context(lat, lon, common.RADIUS, None, log=lambda m: None)
            stages["context_total"] = dict(seconds=round(time.perf_counter() - t0, 2),
                                           summary={k: v for k, v in res.items() if k != "texto"})
        except Exception as ex:
            stages["context_total"] = dict(seconds=round(time.perf_counter() - t0, 2), error=repr(ex)[:300])

    agg = {}
    for e in EVENTS:
        key = (e["kind"], e["label"].split(" ")[0])
        g = agg.setdefault(f"{key[0]}:{key[1]}", dict(n=0, seconds=0.0))
        g["n"] += 1
        g["seconds"] = round(g["seconds"] + e["seconds"], 2)
    out = dict(loc=a.loc, gdal_env=a.gdal_env, at=dt.datetime.now().isoformat(timespec="seconds"), stages=stages,
               aggregate=agg, events=EVENTS)
    stamp = dt.datetime.now().strftime("%H%M%S")
    path = common.OUT / "pipeline" / f"netprofile_{a.loc}{'_gdalenv' if a.gdal_env else ''}_{stamp}.json"
    common.dump(path, out)
    for k, v in stages.items():
        print(k, {kk: vv for kk, vv in v.items() if kk != "meta"})
    for k, v in sorted(agg.items()):
        print(f"  {k:40s} n={v['n']:3d} sum={v['seconds']:7.2f} s")
    print("written", path)


if __name__ == "__main__":
    main()
