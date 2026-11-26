"""Time detector variants on the saved mosaics, interleaved round-robin in one process.

Run (repo root):
    .venv/bin/python -I scanner/speed/bench_detector.py --variant baseline --variant mine:batch=16 [--repeats 3]
        [--locs vendanova_bh iraja_rio] [--tag note]

All variants are loaded first (load time and memory after each), then each gets one warm-up detect() on the
first location, then for every repeat and location every variant runs once, in a rotating order so no variant
always goes first. Times are wall seconds with an MPS synchronize before and after. The first --variant is the
reference for the ratios (use baseline). Writes out/bench/<time>_<variants>.json.
"""
import argparse
import datetime as dt
import statistics as st
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script folder
import common  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--variant", action="append", required=True, help="name or name:key=value,...")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--locs", nargs="*", default=None)
    ap.add_argument("--tag", default="")
    ap.add_argument("--no-warmup", action="store_true")
    ap.add_argument("--mosaics", default=None, help="mosaic folder (default out/mosaics; out/mosaics580 for 580 m)")
    a = ap.parse_args()
    locs = a.locs or common.saved_locations(a.mosaics)
    mosaics = {n: common.load_mosaic(n, a.mosaics) for n in locs}
    rec = dict(variants=a.variant, locs=locs, repeats=a.repeats, tag=a.tag, mosaics=a.mosaics or "out/mosaics",
               windows={n: common.window_stats(mosaics[n]["im"]) for n in locs},
               started=dt.datetime.now().isoformat(timespec="seconds"), load={}, warmup={}, runs=[])

    variants = {}
    for spec in a.variant:
        t0 = time.perf_counter()
        variants[spec] = common.make_variant(spec)
        common.mps_sync()
        rec["load"][spec] = dict(seconds=round(time.perf_counter() - t0, 3), rss_peak_mb=common.peak_rss_mb(),
                                 mps_mb=common.mps_mem_mb())
        print(f"load {spec}: {rec['load'][spec]}", flush=True)

    def run(spec, name):
        m = mosaics[name]
        common.mps_sync()
        t0 = time.perf_counter()
        hits = variants[spec].detect(m["im"], m["ox"], m["oy"], m["z"], m["mpp"],
                                     center=(m["lat"], m["lon"]), radius=m["radius"])
        common.mps_sync()
        dt_s = time.perf_counter() - t0
        by = {}
        for h in hits:
            by[h["kind"]] = by.get(h["kind"], 0) + 1
        return dt_s, by

    if not a.no_warmup:
        for spec in a.variant:
            s, by = run(spec, locs[0])
            rec["warmup"][spec] = dict(loc=locs[0], seconds=round(s, 3), hits=by)
            print(f"warm-up {spec} {locs[0]}: {s:.2f} s {by}", flush=True)

    k = 0
    for rep in range(a.repeats):
        for name in locs:
            order = a.variant[k % len(a.variant):] + a.variant[:k % len(a.variant)]
            k += 1
            for spec in order:
                s, by = run(spec, name)
                rec["runs"].append(dict(rep=rep, loc=name, variant=spec, seconds=round(s, 4), hits=by, at=round(time.time(), 1),
                                        order=order.index(spec)))
                print(f"rep {rep} {name:16s} {spec:30s} {s:7.2f} s {by}", flush=True)

    summ = {}
    for spec in a.variant:
        summ[spec] = {}
        for name in locs:
            ts = [r["seconds"] for r in rec["runs"] if r["variant"] == spec and r["loc"] == name]
            summ[spec][name] = dict(median=round(st.median(ts), 3), min=round(min(ts), 3), max=round(max(ts), 3), n=len(ts))
    ref = a.variant[0]
    ratios = {}
    for spec in a.variant:
        per = {n: summ[spec][n]["median"] / summ[ref][n]["median"] for n in locs}
        tot = sum(summ[spec][n]["median"] for n in locs) / sum(summ[ref][n]["median"] for n in locs)
        ratios[spec] = dict(per_loc={n: round(v, 3) for n, v in per.items()}, median_of_loc_ratios=round(st.median(per.values()), 3),
                            total_ratio=round(tot, 3), total_median_s=round(sum(summ[spec][n]["median"] for n in locs), 2))
    rec.update(summary=summ, ratios_vs_first=ratios, rss_peak_mb=common.peak_rss_mb(), mps_mb_end=common.mps_mem_mb(),
               finished=dt.datetime.now().isoformat(timespec="seconds"))
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    slug = "_".join(common.parse_variant(s)[0] for s in a.variant)[:80]
    path = common.BENCH / f"{stamp}_{slug}{('_' + a.tag) if a.tag else ''}.json"
    common.dump(path, rec)
    print()
    print(f"{'variant':30s} " + " ".join(f"{n[:12]:>12s}" for n in locs) + "   total  ratio")
    for spec in a.variant:
        print(f"{spec[:30]:30s} " + " ".join(f"{summ[spec][n]['median']:12.2f}" for n in locs) +
              f"  {ratios[spec]['total_median_s']:6.1f}  {ratios[spec]['total_ratio']:.3f}")
    print(f"peak RSS {rec['rss_peak_mb']} MB, MPS {rec['mps_mb_end']}; written {path}")
    for v in variants.values():
        common.free_variant(v)


if __name__ == "__main__":
    main()
