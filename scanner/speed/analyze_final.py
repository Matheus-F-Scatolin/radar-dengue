"""Paired time ratios from the final quiet-machine benches (out/bench/*_final_*.json, bench_detector.py runs).

For every (repeat, location) the variant's seconds are divided by the baseline's seconds of the same repeat and
location (same round-robin pass), and the median and quartiles of those ratios are reported, with the speedup
1 / median ratio. Also the baseline's own median seconds in that group, so drift between groups shows.

Run (repo root): .venv/bin/python -I scanner/speed/analyze_final.py [--glob '*_final_*'] -> out/final/ratios.json
"""
import argparse
import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


def q(v, p):
    v = sorted(v)
    k = (len(v) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--glob", default="*_final_*.json")
    a = ap.parse_args()
    out = {}
    for p in sorted(common.BENCH.glob(a.glob)):
        rec = json.loads(p.read_text())
        ref = rec["variants"][0]
        t = {(r["rep"], r["loc"], r["variant"]): r["seconds"] for r in rec["runs"]}
        base_s = [s for (rep, loc, v), s in t.items() if v == ref]
        grp = dict(file=p.name, tag=rec.get("tag"), mosaics=rec.get("mosaics"), repeats=rec["repeats"],
                   locs=rec["locs"], baseline_median_s=round(st.median(base_s), 3), n_pairs={}, variants={})
        for v in rec["variants"][1:]:
            rs = [t[(rep, loc, v)] / t[(rep, loc, ref)] for (rep, loc, vv) in t if vv == v and (rep, loc, ref) in t]
            vs = [s for (rep, loc, vv), s in t.items() if vv == v]
            grp["variants"][v] = dict(n=len(rs), ratio_median=round(st.median(rs), 3), ratio_q1=round(q(rs, .25), 3),
                                      ratio_q3=round(q(rs, .75), 3), ratio_min=round(min(rs), 3),
                                      ratio_max=round(max(rs), 3), speedup=round(1 / st.median(rs), 2),
                                      median_s=round(st.median(vs), 3), load=rec["load"].get(v),
                                      warmup_s=(rec["warmup"].get(v) or {}).get("seconds"))
        grp["baseline_load"] = rec["load"].get(ref)
        grp["rss_peak_mb"], grp["mps_mb_end"] = rec.get("rss_peak_mb"), rec.get("mps_mb_end")
        out[rec.get("tag") or p.stem] = grp
        print(f"\n{p.name}  baseline median {grp['baseline_median_s']} s ({rec.get('mosaics')})")
        for v, s in grp["variants"].items():
            print(f"  {v:75s} ratio {s['ratio_median']:.3f} [{s['ratio_q1']:.3f}-{s['ratio_q3']:.3f}] "
                  f"x{s['speedup']:.2f}  median {s['median_s']:.2f} s  n={s['n']}")
    common.dump(common.OUT / "final" / "ratios.json", out)


if __name__ == "__main__":
    main()
