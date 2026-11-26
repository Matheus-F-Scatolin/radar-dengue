"""End-to-end scan timing on the product path, with per-stage wall times.

Run (repo root):
    .venv/bin/python -I scanner/speed/bench_scan.py [--locs ...] [--runs 2] [--scan-only]

What runs: api/server.py build_scan() for a server.Job, exactly as the API runs a scan (scan.scan(lat, lon, 500,
use_context=False, on_mosaic, on_sites), then context.context(), then the API's own build: aerial square, site
crops, heat/low overlays, place name from Nominatim and the walking route from OSRM). --scan-only runs just
scan.scan(..., use_context=False) and context.context(), the two the task brief names.

Models are loaded once per process at start, as the API's warm_models() does; the cold load (import torch, import
rfdetr, both checkpoints) is timed apart. Every location runs once (all first runs, the first one right after the
model load like the first scan after a server start), then again.

Stage times come from wrapping module functions (scan, places, context, the Detector instance, server). Tiles come
from the main checkout's cache only: a tile URL raises instead of fetching; the two partial points use a
cache-only mosaic with black holes. Writes out/bench/scan_<time>.json and outputs in out/scans/<loc>_run<k>/.
"""
import argparse
import datetime as dt
import functools
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script folder
import common  # noqa: E402

CALLS = []      # (label, seconds, depth) in call order for the current run
_depth = [0]


def wrap(obj, attr, label=None):
    f = getattr(obj, attr)
    label = label or attr

    @functools.wraps(f)
    def w(*a, **kw):
        _depth[0] += 1
        t0 = time.perf_counter()
        try:
            return f(*a, **kw)
        finally:
            if label.startswith("detector"):
                common.mps_sync()
            CALLS.append((label, time.perf_counter() - t0, _depth[0]))
            _depth[0] -= 1
    setattr(obj, attr, w)
    return w


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--locs", nargs="*", default=None)
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--scan-only", action="store_true")
    a = ap.parse_args()
    info = json.loads((common.OUT / "locations.json").read_text())
    locs = a.locs or list(common.LOCATIONS)
    rec = dict(started=dt.datetime.now().isoformat(timespec="seconds"), mode="scan+context" if a.scan_only else "api",
               locs=locs, cold={}, runs=[])

    t0 = time.perf_counter()
    import torch  # noqa: F401
    rec["cold"]["import_torch"] = round(time.perf_counter() - t0, 2)
    t0 = time.perf_counter()
    import rfdetr  # noqa: F401
    rec["cold"]["import_rfdetr"] = round(time.perf_counter() - t0, 2)
    scan = common.use_main_cache()
    import places
    import context
    t0 = time.perf_counter()
    det = scan.detector_model()
    rec["cold"]["detector_model_load"] = round(time.perf_counter() - t0, 2)
    rec["cold"]["rss_mb_after_load"] = common.peak_rss_mb()
    print(f"cold: {rec['cold']}", flush=True)
    server = None
    if not a.scan_only:
        t0 = time.perf_counter()
        sys.path.insert(0, str(common.REPO / "api"))
        import server
        rec["cold"]["import_server"] = round(time.perf_counter() - t0, 2)

    real_get = scan.get

    def guarded_get(url, *aa, **kw):
        if "/tile/" in url:
            raise RuntimeError("tile fetch blocked by bench_scan (cache only)")
        return real_get(url, *aa, **kw)
    scan.get = guarded_get

    import make_mosaics
    real_mosaic = scan.mosaic

    def cache_only_mosaic(lat, lon, r, z):
        im, ox, oy, nt, _ = make_mosaics.cached_mosaic(lat, lon, r, z)
        return im, ox, oy, nt

    for attr, label in [("esri_metadata", None), ("detect", "colour_detect"), ("run_detector", None),
                        ("sentinel_water", None), ("osm_points", None), ("write_kml", None), ("draw_map", None),
                        ("draw_gallery", None), ("scan", "scan_total")]:
        wrap(scan, attr, label)
    wrap(det, "detect", "detector_infer")
    wrap(places, "strategic_points", "places")
    for attr in ("built", "heat", "low_ground", "draw"):
        wrap(context, attr, f"context_{attr}")
    wrap(context, "context", "context_total")
    if server is not None:
        server.context = context.context   # server bound the name at import: point it at the wrapped one
        for attr, label in [("place_name", "api_place_name"), ("route_cached", "api_route"),
                            ("draw_overlays", "api_draw_overlays"), ("write_aerial", "api_write_aerial"),
                            ("build_scan", "api_total")]:
            wrap(server, attr, label)

    for k in range(a.runs):
        for name in locs:
            lat, lon = common.LOCATIONS[name][:2]
            li = info[name]
            scan.mosaic = real_mosaic if li["tiles_missing"] == 0 else cache_only_mosaic
            wrap(scan, "mosaic")
            out = common.SCANS / f"{name}_run{k + 1}"
            out.mkdir(parents=True, exist_ok=True)
            CALLS.clear()
            logs = []
            t0 = time.perf_counter()
            err = None
            try:
                if server is not None:
                    job = server.Job(f"bench-{name}", lat, lon, common.RADIUS)
                    wrap(job, "on_mosaic", "api_on_mosaic")
                    orig_log = job.on_log

                    def on_log(msg, orig_log=orig_log):
                        logs.append(str(msg))
                        orig_log(msg)
                    job.on_log = on_log
                    server.build_scan(job, out=out)
                    meta = json.loads((out / "sites.json").read_text())["meta"] if (out / "sites.json").exists() else {}
                else:
                    res = scan.scan(lat, lon, common.RADIUS, out=out, use_context=False, log=logs.append)
                    meta = res["meta"]
                    context.context(lat, lon, common.RADIUS, out, log=logs.append)
            except Exception as ex:
                err = repr(ex)[:300]
                meta = {}
            total = time.perf_counter() - t0
            stages = {}
            for label, s, d in CALLS:
                st = stages.setdefault(label, dict(seconds=0.0, calls=0))
                st["seconds"] = round(st["seconds"] + s, 3)
                st["calls"] += 1
            detm = meta.get("detector") or {}
            r = dict(loc=name, run=k + 1, first_after_load=(k == 0 and name == locs[0]), total_s=round(total, 2),
                     error=err, stages=stages, calls=[(lb, round(s, 3), d) for lb, s, d in CALLS],
                     detector_meta_seconds=detm.get("seconds"), hits_in_mosaic=detm.get("hits_in_mosaic"),
                     counts_in_radius=meta.get("counts"), osm=meta.get("osm"), sentinel2_date=(meta.get("sentinel2") or {}).get("date"),
                     mosaic=f"{li['w']}x{li['h']}", tiles=li["tiles"], tiles_missing=li["tiles_missing"],
                     windows=None, imagery_date=li["imagery_date"], brightness_v_mean=li["brightness_v_mean"],
                     rss_peak_mb=common.peak_rss_mb(), mps_mb=common.mps_mem_mb(), log=logs[-40:])
            try:
                m = common.load_mosaic(name)
                r["windows"] = common.window_stats(m["im"])
            except Exception:
                pass
            rec["runs"].append(r)
            short = {k2: v["seconds"] for k2, v in stages.items()}
            print(f"run {k + 1} {name:16s} total {total:6.1f} s err={err} {short}", flush=True)
            common.dump(common.BENCH / f"scan_{rec['started'].replace(':', '')}.json", rec)
    rec["finished"] = dt.datetime.now().isoformat(timespec="seconds")
    path = common.BENCH / f"scan_{rec['started'].replace(':', '')}.json"
    common.dump(path, rec)
    print(f"written {path}")


if __name__ == "__main__":
    main()
