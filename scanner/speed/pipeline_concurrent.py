"""The API's scan path with independent stages run concurrently, and an A/B bench against the sequential path.

    scan_concurrent(lat, lon, radius, out, ...) -> dict(meta, sites, strategic, out, arrays)

returns what api/server.build_scan gets from `scan.scan(..., use_context=False)` followed by `context.context()`:
the same sites, strategic points, meta (counts, sources, credits) and meta["contexto"], and writes the same
sites.json / sites.csv / sites.kml / map.jpg / gallery.jpg / context.png. What changes is when things run:

    main thread   esri_metadata -> mosaic -> on_mosaic -> colour detect -> detector -> merge -> write
    thread        Sentinel-2 water                      \
    thread        Overpass OSM points                    > started before the mosaic, joined in the product's order
    thread        business registers (places)           /
    thread        context (WorldCover, Landsat heat, DEM low ground)

Results are joined in the product's order (image, sentinel-2, osm, places, then context), so on_sites batches and
the log lines that drive the API's stage keys come in the same order as before. A failing source is caught and
recorded exactly as scan() and build_scan() record it.

Options (all off = only the orchestration changes, every stage function is the product's own):
  fast_s2       fast_sources.sentinel_water_fast (parallel reads, same scene and masks)
  fast_context  fast_sources.context_concurrent with heat_parallel (built || DEM, parallel Landsat reads)
  osm_policy    fast_sources.osm_points_policy (no triple retry of a timed-out Overpass request)
  gdal_env      context.py's GDAL options as process environment (no directory listing on open)

Bench (repo root; tiles from the main checkout's cache only, no tile is fetched):
    .venv/bin/python -I scanner/speed/pipeline_concurrent.py --rounds 2 [--locs ...] [--modes seq,conc,fast]
Each round runs every mode once per location, the order rotated between rounds and locations; GDAL's /vsicurl/
cache is cleared before every run. Writes out/pipeline.json (numbers, equality checks) and out/pipeline/scans/.
"""
import argparse
import concurrent.futures as cf
import copy
import csv
import datetime as dt
import functools
import json
import math
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

scan = common.use_main_cache()
import context  # noqa: E402
import places  # noqa: E402
import fast_sources  # noqa: E402

MODES = {
    "seq": None,                                                   # the API path as it is
    "conc": dict(),                                                # concurrency only
    "fast": dict(fast_s2=True, fast_context=True, osm_policy=True, gdal_env=True),   # concurrency + waste fixes
}


def scan_concurrent(lat, lon, radius=500, out=None, log=print, on_mosaic=None, on_sites=None, use_s2=True,
                    use_osm=True, use_places=True, use_detector=True, use_classifier=True, with_context=True,
                    fast_s2=False, fast_context=False, osm_policy=False, gdal_env=False, timeline=None):
    """Same result as scan.scan(lat, lon, radius, out=out, use_context=False, ...) followed by
    context.context(lat, lon, radius, out) (with meta["contexto"] set as api/server.build_scan sets it).
    timeline, when given, is a dict filled with per-track start/end seconds."""
    t0 = time.perf_counter()
    tl = timeline if timeline is not None else {}
    if gdal_env:
        fast_sources.gdal_env(True)

    def track(name, f, *a, **kw):
        tl[name + "_start"] = round(time.perf_counter() - t0, 2)
        try:
            return f(*a, **kw)
        finally:
            tl[name + "_end"] = round(time.perf_counter() - t0, 2)

    ctx_log = []   # context's lines, released after the scan's own (the API maps log lines to stage keys)
    pool = cf.ThreadPoolExecutor(4, thread_name_prefix="scan")
    try:
        f_s2 = pool.submit(track, "sentinel2", fast_sources.sentinel_water_fast if fast_s2 else scan.sentinel_water,
                           lat, lon, radius) if use_s2 else None
        f_osm = pool.submit(track, "osm", fast_sources.osm_points_policy if osm_policy else scan.osm_points,
                            lat, lon, radius) if use_osm else None
        f_places = pool.submit(track, "places", places.strategic_points, lat, lon, radius) if use_places else None
        out_p = Path(out) if out else scan.HERE / "out" / f"{lat:.5f}_{lon:.5f}_{radius}m"
        out_p.mkdir(parents=True, exist_ok=True)
        if with_context:
            cfn = fast_sources.context_concurrent if fast_context else context.context
            f_ctx = pool.submit(track, "context", cfn, lat, lon, radius, out_p, log=ctx_log.append)
        else:
            f_ctx = None

        # ---------- image track (main thread): copy of scan.scan() up to emit("image") ----------
        meta = dict(center=dict(lat=lat, lon=lon), radius_m=radius, run_at=dt.datetime.now().isoformat(timespec="seconds"))

        def emit(source, pts):
            if on_sites is None:
                return
            near = [dict(kind=o["kind"], lat=o["lat"], lon=o["lon"]) for o in pts
                    if int(round(scan.dist_m(lat, lon, o["lat"], o["lon"]))) <= radius]
            try:
                on_sites(source, near)
            except Exception as ex:
                log(f"on_sites failed: {ex!r}")
        tl["image_start"] = round(time.perf_counter() - t0, 2)
        esri = scan.esri_metadata(lat, lon)
        z = 19 if (esri.get("max_level") or 18) >= 19 else 18
        mpp = 156543.03392 * math.cos(math.radians(lat)) / 2 ** z
        meta["imagery"] = dict(esri, zoom=z, m_per_px=round(mpp, 3))
        log(f"imagery: zoom {z} ({mpp:.2f} m/px), captured {esri.get('date')} by {esri.get('provider')}")
        im, ox, oy, nt = scan.mosaic(lat, lon, radius, z)
        log(f"mosaic {im.shape[1]}x{im.shape[0]} from {nt} tiles")
        if on_mosaic is not None:
            try:
                on_mosaic(im, ox, oy, z, mpp)
            except Exception as ex:
                log(f"on_mosaic failed: {ex!r}")
        blobs = scan.detect(im, ox, oy, z, mpp)
        pools_all = scan.dedupe([o for o in blobs if o["kind"] in ("pool", "tank")], 8)
        pools = [o for o in pools_all if o["b_r"] >= scan.POOL_B_R]
        meta["pools_dropped_not_cyan"] = len(pools_all) - len(pools)
        tarps_all = scan.dedupe([o for o in blobs if o["kind"] == "tarp" and o["area_m2"] <= 150], 8)
        tarps = [o for o in tarps_all if o["v_mean"] >= 100]
        meta["tarps_dropped_dark"] = len(tarps_all) - len(tarps)
        meta["credits"] = []
        det_hits = None
        use_tarps = False
        if use_detector:
            det_hits, meta["detector"] = scan.run_detector(im, ox, oy, z, mpp, log)
            if det_hits is None:
                log(f"detector not used: {meta['detector'].get('error') or meta['detector'].get('skipped')}")
        else:
            meta["detector"] = dict(used=False, skipped="--no-detector; colour pipeline used")
        dropped = []
        if det_hits is not None and not use_tarps:
            meta["classifier"] = dict(used=False, skipped="detectors supply pools and tanks; tarps off (use_tarps)")
        elif use_classifier:
            kept, meta["classifier"] = scan.classify_candidates(im, z, mpp, pools_all, tarps_all, log)
            if kept is not None:
                pools = [o for o in kept if o["kind"] in ("pool", "tank")]
                tarps = [o for o in kept if o["kind"] == "tarp"]
                kept_ids = {id(o) for o in kept}
                dropped = [o for o in pools_all + tarps_all if "classifier" in o and id(o) not in kept_ids]
            else:
                log(f"classifier not used: {meta['classifier'].get('error') or meta['classifier'].get('skipped')}")
        else:
            meta["classifier"] = dict(used=False, skipped="--no-classifier; colour rule used")
        if det_hits is not None:
            meta["credits"].append(scan.DETECTOR_CREDIT)
            colour_pools = pools
            tarps = [o for o in tarps if not scan.near_any(o, det_hits, scan.DETECTOR_SAME_M)]
            meta["detector"]["tarps"] = f"off: {len(tarps)} colour tarp hits not listed (use_tarps / --tarps)"
            tarps = []
            pools = [h for h in det_hits if h["kind"] == "pool"]
            meta["detector"]["colour_pool_hits_dropped"] = len(colour_pools)
            meta["detector"]["colour_pool_hits_matched"] = sum(scan.near_any(o, pools, scan.DETECTOR_SAME_M) for o in colour_pools)
            sites = pools + [h for h in det_hits if h["kind"] == "water_tank"] + tarps
            dropped = [o for o in dropped if o["kind"] == "tarp"]
        else:
            sites = pools
            meta["tarps"] = f"off: {len(tarps)} colour tarp hits not listed (use_tarps / --tarps)"
        emit("image", sites)
        tl["image_end"] = round(time.perf_counter() - t0, 2)

        # ---------- join the network tracks in the product's order ----------
        if f_s2 is not None:
            try:
                water, s2meta = f_s2.result()
                meta["sentinel2"] = dict(s2meta, rivers=sum(1 for w in water if w["kind"] == "river"))
                ponds = [w for w in water if w["kind"] == "pond"]
                ponds = [p for p in ponds if all(scan.dist_m(p["lat"], p["lon"], q["lat"], q["lon"]) > 25 for q in pools)]
                sites += ponds
                emit("sentinel-2", ponds)
                log(f"sentinel-2 {s2meta.get('date')}: {len(ponds)} ponds, {meta['sentinel2']['rivers']} river pieces dropped")
            except Exception as ex:
                meta["sentinel2"] = dict(error=repr(ex)[:300])
                log(f"sentinel-2 failed: {ex!r}")
        osm_pts = []
        if f_osm is not None:
            try:
                osm_pts = f_osm.result()
                meta["osm"] = dict(count=len(osm_pts))
                sites += osm_pts
                emit("osm", osm_pts)
                log(f"osm: {len(osm_pts)} strategic points")
            except Exception as ex:
                meta["osm"] = dict(error=repr(ex)[:300])
                log(f"osm failed: {ex!r}")
        strategic = [dict(o, source="osm") for o in osm_pts]
        if f_places is not None:
            try:
                pts = f_places.result()
                n_osm = len(strategic)
                strategic = places.dedup(strategic, pts)
                emit("places", strategic[n_osm:])
                by = {}
                for o in pts:
                    by[o["source"]] = by.get(o["source"], 0) + 1
                meta["places"] = dict(count=len(pts), by_source=by)
                ext = {f.name.split("-")[0]: f.name for f in sorted((scan.CACHE / "places").glob("*.csv.gz"))}
                if by.get("pbh-atividade-economica"):
                    d = ext.get("pbh", "")[4:12]
                    when = f", {scan.MESES[int(d[4:6]) - 1]} {d[:4]}" if d.isdigit() else ""
                    meta["credits"].append(f"Prefeitura de Belo Horizonte, Atividade Econômica{when} (CC-BY)")
                if by.get("overture"):
                    rel = ext.get("overture", "")[len("overture-"):-len("-br.csv.gz")]
                    meta["credits"].append(f"Overture Maps Foundation, Places {rel} (CDLA-Permissive-2.0)".replace("  ", " "))
                log(f"places: {len(pts)} strategic points {by}")
            except Exception as ex:
                meta["places"] = dict(error=repr(ex)[:300])
                log(f"places failed: {ex!r}")

        # ---------- copy of scan.scan()'s final list and files ----------
        KINDS = scan.KINDS
        for o in strategic:
            o["dist_m"] = int(round(scan.dist_m(lat, lon, o["lat"], o["lon"])))
        strategic = [o for o in strategic if o["dist_m"] <= radius]
        for o in strategic:
            o.update(priority=KINDS[o["kind"]]["prio"], rotulo=KINDS[o["kind"]]["rotulo"], checar=KINDS[o["kind"]]["checar"],
                     google_maps=f"https://www.google.com/maps?q={o['lat']},{o['lon']}&t=k")
            o.pop("name", None)
        strategic.sort(key=lambda o: (o["priority"], o["dist_m"]))
        for i, o in enumerate(strategic, 1):
            o["id"] = f"s{i:02d}"
        for o in sites:
            o["dist_m"] = int(round(scan.dist_m(lat, lon, o["lat"], o["lon"])))
        sites = [o for o in sites if o["dist_m"] <= radius]
        for o in sites:
            o.update(priority=KINDS[o["kind"]]["prio"], rotulo=KINDS[o["kind"]]["rotulo"], checar=KINDS[o["kind"]]["checar"],
                     source=o.get("source") or ("osm" if "osm" in o else ("sentinel-2" if o["kind"] == "pond" else "esri-imagery")),
                     google_maps=f"https://www.google.com/maps?q={o['lat']},{o['lon']}&t=k")
            for k in ("px", "py"):
                o.pop(k, None)
        sites.sort(key=lambda o: (o["priority"], o["dist_m"]))
        for i, o in enumerate(sites, 1):
            o["id"] = f"{i:02d}"
        counts = {}
        for o in sites:
            counts[o["kind"]] = counts.get(o["kind"], 0) + 1
        meta["counts"] = counts
        (out_p / "sites.json").write_text(json.dumps(dict(meta=meta, sites=sites, strategic=strategic), ensure_ascii=False,
                                                     indent=1), encoding="utf-8")
        cols = ["id", "priority", "kind", "rotulo", "dist_m", "lat", "lon", "area_m2", "name", "checar", "source", "score",
                "google_maps", "osm"]
        with open(out_p / "sites.csv", "w", newline="", encoding="utf-8") as f:
            wr = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            wr.writeheader()
            wr.writerows(sites)
        scan.write_kml(sites, out_p / "sites.kml", f"Lugares para checar {lat:.5f}, {lon:.5f} ({radius} m)")
        scan.draw_map(im, ox, oy, z, lat, lon, radius, mpp, sites, out_p / "map.jpg")
        scan.draw_gallery(im, ox, oy, z, mpp, sites, out_p / "gallery.jpg")
        if dropped:
            dd = []
            for o in dropped:
                d = int(round(scan.dist_m(lat, lon, o["lat"], o["lon"])))
                if d <= radius:
                    dd.append(dict(o, kind=f"{o['classifier']['label']} {o['classifier']['p']:.2f}", priority=3, dist_m=d))
            dd.sort(key=lambda o: o["dist_m"])
            for i, o in enumerate(dd, 1):
                o["id"] = f"x{i:02d}"
            scan.draw_gallery(im, ox, oy, z, mpp, dd, out_p / "gallery_dropped.jpg")
        log(f"{len(sites)} sites within {radius} m: {counts} -> {out_p}")
        tl["scan_part_end"] = round(time.perf_counter() - t0, 2)

        # ---------- context, as build_scan() catches it ----------
        arrays = None
        if f_ctx is not None:
            try:
                meta["contexto"], arrays = f_ctx.result()
            except Exception as ex:
                meta["contexto"], arrays = dict(error=repr(ex)[:300]), None
            for line in ctx_log:
                log(line)
        tl["total"] = round(time.perf_counter() - t0, 2)
        return dict(meta=meta, sites=sites, out=str(out_p), strategic=strategic, arrays=arrays)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        if gdal_env:
            fast_sources.gdal_env(False)


def api_path_sequential(lat, lon, radius=500, out=None, log=print, on_mosaic=None, on_sites=None, timeline=None):
    """What api/server.build_scan runs before its own drawing: scan(use_context=False), then context()."""
    t0 = time.perf_counter()
    tl = timeline if timeline is not None else {}
    res = scan.scan(lat, lon, radius, out=out, use_context=False, log=log, on_mosaic=on_mosaic, on_sites=on_sites)
    tl["scan_part_end"] = round(time.perf_counter() - t0, 2)
    try:
        res["meta"]["contexto"], arrays = context.context(lat, lon, radius, out, log=log)
    except Exception as ex:
        res["meta"]["contexto"], arrays = dict(error=repr(ex)[:300]), None
    res["arrays"] = arrays
    tl["total"] = round(time.perf_counter() - t0, 2)
    return res


# ---------- comparison ----------

VOLATILE_META = [("run_at",), ("detector", "seconds"), ("detector", "seconds_model_load")]


def canonical(res):
    meta = copy.deepcopy(res["meta"])
    for path in VOLATILE_META:
        d = meta
        for k in path[:-1]:
            d = d.get(k) or {}
        d.pop(path[-1], None)
    return dict(meta=meta, sites=res["sites"], strategic=res["strategic"])


def diff(a, b, path=""):
    """Short list of differences between two canonical results."""
    out = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                out.append(f"{path}/{k}: only in {'b' if k not in a else 'a'}")
            else:
                out += diff(a[k], b[k], f"{path}/{k}")
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append(f"{path}: {len(a)} vs {len(b)} items")
        else:
            for i, (x, y) in enumerate(zip(a, b)):
                out += diff(x, y, f"{path}[{i}]")
    elif a != b and not (isinstance(a, float) and isinstance(b, float) and math.isclose(a, b, rel_tol=0, abs_tol=0)):
        out.append(f"{path}: {str(a)[:60]} vs {str(b)[:60]}")
    return out


# ---------- stage timers (thread-aware) ----------

CALLS = []
_lock = threading.Lock()
_T0 = [0.0]


def wrap(obj, attr, label):
    f = getattr(obj, attr)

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
            t1 = time.perf_counter()
            with _lock:
                CALLS.append(dict(stage=label, start=round(t0 - _T0[0], 2), seconds=round(t1 - t0, 2), ok=ok,
                                  thread=threading.current_thread().name))
    setattr(obj, attr, w)


def install_timers():
    for attr in ("esri_metadata", "mosaic", "detect", "run_detector", "sentinel_water", "osm_points", "draw_map",
                 "draw_gallery"):
        wrap(scan, attr, attr)
    wrap(places, "strategic_points", "places")
    for attr in ("built", "heat", "low_ground", "draw", "context"):
        wrap(context, attr, f"context_{attr}")
    for attr in ("sentinel_water_fast", "heat_parallel", "context_concurrent", "osm_points_policy"):
        wrap(fast_sources, attr, attr)


def warm_pysheds():
    """Compile pysheds' numba kernels on a small synthetic DEM, as a server could at start. Returns seconds."""
    import numpy as np
    import pyproj
    from pysheds.grid import Grid
    from pysheds.sview import Raster, ViewFinder
    from rasterio.transform import from_origin
    if not hasattr(np, "in1d"):
        np.in1d = lambda a, b, **k: np.isin(np.ravel(a), b, **k)
    t0 = time.perf_counter()
    yy, xx = np.mgrid[0:64, 0:64]
    e = (np.abs(xx - 32) * 0.5 + yy * 0.2 + np.random.default_rng(0).random((64, 64))).astype(np.float32)
    vf = ViewFinder(affine=from_origin(0, 64 * 30, 30, 30), shape=e.shape, crs=pyproj.Proj("EPSG:32723"),
                    nodata=np.float32(-9999))
    gr = Grid(viewfinder=vf)
    dem = gr.resolve_flats(gr.fill_depressions(gr.fill_pits(Raster(e, viewfinder=vf))))
    fdir = gr.flowdir(dem)
    acc = gr.accumulation(fdir)
    gr.compute_hand(fdir, dem, acc > 20)
    return round(time.perf_counter() - t0, 2)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--locs", nargs="*", default=None)
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--modes", default="seq,conc,fast")
    ap.add_argument("--out", default=str(common.OUT / "pipeline.json"))
    ap.add_argument("--no-warm-pysheds", action="store_true")
    a = ap.parse_args()
    modes = a.modes.split(",")
    locs = a.locs or list(common.LOCATIONS)
    info = json.loads((common.OUT / "locations.json").read_text())
    rec = dict(started=dt.datetime.now().isoformat(timespec="seconds"), modes={m: MODES[m] for m in modes}, locs=locs,
               warm={}, runs=[], checks=[])

    # tiles from the cache only
    real_get = scan.get

    def guarded_get(url, *aa, **kw):
        if "/tile/" in url:
            raise RuntimeError("tile fetch blocked (cache only)")
        return real_get(url, *aa, **kw)
    scan.get = guarded_get
    import make_mosaics
    real_mosaic = scan.mosaic

    def cache_only_mosaic(lat, lon, r, z):
        im, ox, oy, nt, _ = make_mosaics.cached_mosaic(lat, lon, r, z)
        return im, ox, oy, nt
    install_timers()
    fast_sources.install_token_refresh()   # all modes: the product's token cache expires after <1 h (HTTP 403)

    t0 = time.perf_counter()
    det = scan.detector_model()
    rec["warm"]["detector_load_s"] = round(time.perf_counter() - t0, 2)
    m = common.load_mosaic(locs[0])
    t0 = time.perf_counter()
    det.detect(m["im"][:1024, :1024], m["ox"], m["oy"], m["z"], m["mpp"])
    rec["warm"]["detector_first_call_s"] = round(time.perf_counter() - t0, 2)
    del m
    if not a.no_warm_pysheds:
        rec["warm"]["pysheds_jit_s"] = warm_pysheds()
        rec["warm"]["pysheds_second_s"] = warm_pysheds()
    places.strategic_points(-19.8165, -43.9555, 500)   # the API process has the extracts in memory after one scan
    print("warm:", rec["warm"], flush=True)

    for k in range(a.rounds):
        for li, name in enumerate(locs):
            lat, lon = common.LOCATIONS[name][:2]
            real = info[name]["tiles_missing"] == 0
            order = modes[(k + li) % len(modes):] + modes[:(k + li) % len(modes)]
            results = {}
            for mode in order:
                scan.mosaic = real_mosaic if real else cache_only_mosaic
                wrap(scan, "mosaic", "mosaic")
                fast_sources.clear_gdal_cache()
                out = common.OUT / "pipeline" / "scans" / f"{name}_{mode}_r{k + 1}"
                out.mkdir(parents=True, exist_ok=True)
                logs, batches = [], []
                mosaic_seen = []
                tl = {}
                CALLS.clear()
                _T0[0] = time.perf_counter()
                t0 = time.perf_counter()
                err = None
                res = None
                kw = dict(log=logs.append, on_mosaic=lambda *aa: mosaic_seen.append(round(time.perf_counter() - t0, 2)),
                          on_sites=lambda src, pts: batches.append((src, len(pts), round(time.perf_counter() - t0, 2),
                                                                    bool(mosaic_seen))), timeline=tl)
                try:
                    if MODES[mode] is None:
                        res = api_path_sequential(lat, lon, common.RADIUS, out, **kw)
                    else:
                        res = scan_concurrent(lat, lon, common.RADIUS, out, **kw, **MODES[mode])
                except Exception as ex:
                    err = repr(ex)[:300]
                total = round(time.perf_counter() - t0, 2)
                meta = (res or {}).get("meta", {})
                r = dict(loc=name, round=k + 1, mode=mode, position=order.index(mode), total_s=total, error=err,
                         timeline=tl, calls=list(CALLS), batches=batches, mosaic_at=mosaic_seen,
                         log_stage_lines=[x[:40] for x in logs if x.startswith(("mosaic", "sentinel-2", "places", "landsat", "osm"))],
                         counts=meta.get("counts"), osm=meta.get("osm"),
                         s2=(meta.get("sentinel2") or {}).get("date") or (meta.get("sentinel2") or {}).get("error"),
                         context_error=(meta.get("contexto") or {}).get("error"),
                         landsat=((meta.get("contexto") or {}).get("landsat") or {}).get("scenes"))
                rec["runs"].append(r)
                if res is not None:
                    results[mode] = canonical(res)
                stages = {}
                for c in CALLS:
                    stages[c["stage"]] = round(stages.get(c["stage"], 0) + c["seconds"], 1)
                print(f"r{k + 1} {name:15s} {mode:5s} total {total:6.1f} s err={err} osm={meta.get('osm')} "
                      f"s2={r['s2']} ctx_err={r['context_error']} {stages}", flush=True)
                common.dump(a.out, rec)
            if "seq" in results:
                for mode, can in results.items():
                    if mode == "seq":
                        continue
                    d = diff(results["seq"], can)
                    rec["checks"].append(dict(loc=name, round=k + 1, mode=mode, equal=not d, n_diff=len(d), diff=d[:30]))
                    print(f"   check {mode} vs seq: {'EQUAL' if not d else f'{len(d)} diffs: ' + '; '.join(d[:5])}", flush=True)
            common.dump(a.out, rec)
    rec["finished"] = dt.datetime.now().isoformat(timespec="seconds")
    common.dump(a.out, rec)
    print("written", a.out)


if __name__ == "__main__":
    main()
