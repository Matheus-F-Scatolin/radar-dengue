"""End-to-end A/B for RESULTS.md: today's API scan path against the recommended one.

    seq    scan.scan(use_context=False) then context.context(), with the product detector (infer.Detector): what
           api/server.build_scan runs today
    best   pipeline_concurrent.scan_concurrent with the read-parallel source changes that kept outputs identical
           (fast_s2, fast_context, gdal_env; not osm_policy) and the best_safe detector (variants/best_safe.py),
           which gets the scan's centre and radius so it can skip windows outside the circle

Both modes use the expiry-aware SAS token cache (fast_sources.install_token_refresh), as in the pipeline bench;
without it a process older than an hour fails every context read. Tiles come from the main checkout's cache only
(a tile fetch raises). Each round runs both modes once per location, alternating which goes first.

Run (repo root): .venv/bin/python -I scanner/speed/e2e_final.py --rounds 2 [--locs ...]
Writes out/final/e2e.json: per run the total, per-stage seconds (thread-aware timers), errors, and a check of the
best run against the seq run of the same round: non-detector sites identical, detector sites matched within 3 m.
"""
import argparse
import datetime as dt
import json
import math
import statistics as st
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
import pipeline_concurrent as pc  # noqa: E402

scan, context, places, fast_sources = pc.scan, pc.context, pc.places, pc.fast_sources
BEST_OPTS = dict(fast_s2=True, fast_context=True, gdal_env=True)
OUT = common.OUT / "final" / "e2e.json"


class CircleAdapter:
    """scan.run_detector calls detect(im, ox, oy, z, mpp) without the scan circle; this passes the current one."""

    def __init__(self, det):
        self.det, self.center, self.radius = det, None, None

    def detect(self, im, ox, oy, z, mpp):
        return self.det.detect(im, ox, oy, z, mpp, center=self.center, radius=self.radius)


def _key(o):
    return (o["kind"], o.get("source"), round(o["lat"], 6), round(o["lon"], 6))


def compare(seq, best):
    """Non-detector sites equal (as sets); detector sites matched within 3 m by kind."""
    sa = [o for o in seq["sites"] if o.get("source") != "detector"]
    sb = [o for o in best["sites"] if o.get("source") != "detector"]
    da = [o for o in seq["sites"] if o.get("source") == "detector"]
    db = [o for o in best["sites"] if o.get("source") == "detector"]
    used, matched = set(), 0
    for o in db:
        for i, p in enumerate(da):
            if i in used or p["kind"] != o["kind"]:
                continue
            dy = (o["lat"] - p["lat"]) * 110574
            dx = (o["lon"] - p["lon"]) * 111320 * math.cos(math.radians(p["lat"]))
            if math.hypot(dx, dy) <= 3:
                used.add(i)
                matched += 1
                break
    ka, kb = sorted(map(_key, sa)), sorted(map(_key, sb))
    ctx_a = {k: v for k, v in (seq["meta"].get("contexto") or {}).items() if k != "error"}
    ctx_b = {k: v for k, v in (best["meta"].get("contexto") or {}).items() if k != "error"}
    return dict(non_detector_equal=ka == kb, non_detector=(len(ka), len(kb)),
                only_seq=[k for k in ka if k not in kb][:5], only_best=[k for k in kb if k not in ka][:5],
                detector_seq=len(da), detector_best=len(db), detector_matched=matched,
                strategic_equal=sorted(map(_key, seq["strategic"])) == sorted(map(_key, best["strategic"])),
                context_equal=ctx_a == ctx_b, osm=(seq["meta"].get("osm"), best["meta"].get("osm")))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--locs", nargs="*", default=None)
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--best", default="best_safe")
    a = ap.parse_args()
    locs = a.locs or list(common.LOCATIONS)
    info = json.loads((common.OUT / "locations.json").read_text())
    rec = dict(started=dt.datetime.now().isoformat(timespec="seconds"), best_variant=a.best, best_opts=BEST_OPTS,
               locs=locs, warm={}, runs=[], checks=[])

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
    pc.install_timers()
    fast_sources.install_token_refresh()

    t0 = time.perf_counter()
    product = scan.detector_model()
    rec["warm"]["product_load_s"] = round(time.perf_counter() - t0, 2)
    t0 = time.perf_counter()
    best = CircleAdapter(common.make_variant(a.best))
    rec["warm"]["best_load_s"] = round(time.perf_counter() - t0, 2)
    m = common.load_mosaic(locs[0])
    for name, d in (("product", product), ("best", best)):
        t0 = time.perf_counter()
        d.detect(m["im"][:1024, :1024], m["ox"], m["oy"], m["z"], m["mpp"])
        rec["warm"][f"{name}_first_call_s"] = round(time.perf_counter() - t0, 2)
    del m
    rec["warm"]["pysheds_jit_s"] = pc.warm_pysheds()
    places.strategic_points(-19.8165, -43.9555, 500)
    print("warm:", rec["warm"], flush=True)

    modes = ["seq", "best"]
    for k in range(a.rounds):
        for li, name in enumerate(locs):
            lat, lon = common.LOCATIONS[name][:2]
            real = info[name]["tiles_missing"] == 0
            order = modes if (k + li) % 2 == 0 else modes[::-1]
            results = {}
            for mode in order:
                scan.mosaic = real_mosaic if real else cache_only_mosaic
                pc.wrap(scan, "mosaic", "mosaic")
                fast_sources.clear_gdal_cache()
                out = common.OUT / "final" / "scans" / f"{name}_{mode}_r{k + 1}"
                out.mkdir(parents=True, exist_ok=True)
                if mode == "seq":
                    scan._DETECTOR = product
                else:
                    best.center, best.radius = (lat, lon), common.RADIUS
                    scan._DETECTOR = best
                logs, tl = [], {}
                pc.CALLS.clear()
                pc._T0[0] = time.perf_counter()
                t0 = time.perf_counter()
                err, res = None, None
                try:
                    if mode == "seq":
                        res = pc.api_path_sequential(lat, lon, common.RADIUS, out, log=logs.append, timeline=tl)
                    else:
                        res = pc.scan_concurrent(lat, lon, common.RADIUS, out, log=logs.append, timeline=tl,
                                                 **BEST_OPTS)
                except Exception as ex:
                    err = repr(ex)[:300]
                total = round(time.perf_counter() - t0, 2)
                meta = (res or {}).get("meta", {})
                stages = {}
                for c in pc.CALLS:
                    stages[c["stage"]] = round(stages.get(c["stage"], 0) + c["seconds"], 2)
                r = dict(loc=name, round=k + 1, mode=mode, position=order.index(mode), total_s=total, error=err,
                         stages=stages, timeline=tl, calls=list(pc.CALLS), osm=meta.get("osm"),
                         counts=meta.get("counts"),
                         detector_s=(meta.get("detector") or {}).get("seconds"),
                         s2=(meta.get("sentinel2") or {}).get("date") or (meta.get("sentinel2") or {}).get("error"),
                         context_error=(meta.get("contexto") or {}).get("error"))
                rec["runs"].append(r)
                if res is not None:
                    results[mode] = res
                print(f"r{k + 1} {name:15s} {mode:4s} total {total:6.1f} s err={err} osm={str(meta.get('osm'))[:60]} "
                      f"ctx_err={r['context_error']} {stages}", flush=True)
                OUT.parent.mkdir(parents=True, exist_ok=True)
                common.dump(OUT, rec)
            if len(results) == 2:
                c = compare(results["seq"], results["best"])
                c.update(loc=name, round=k + 1)
                rec["checks"].append(c)
                print("   check:", c, flush=True)
            common.dump(OUT, rec)
    scan._DETECTOR = product
    rec["finished"] = dt.datetime.now().isoformat(timespec="seconds")
    common.dump(OUT, rec)
    print("written", OUT)


if __name__ == "__main__":
    main()
