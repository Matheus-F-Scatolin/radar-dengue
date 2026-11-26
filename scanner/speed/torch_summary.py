"""Collect the torch-track numbers into out/torch.json (scanner/speed/notes/torch.md).

Run (repo root): .venv/bin/python -I scanner/speed/torch_summary.py

For every bench_detector run tagged torch_*: per variant, the paired ratio to the baseline (each repeat and
location has both, run back to back, so a slow phase of the machine cancels), median and quartiles over the pairs,
plus the medians bench_detector itself reports. For every accuracy JSON of a torch_* variant: pooled agreement in
the radius and on the whole mosaic, UFMG deltas and the safe verdict. Also the forward micro-bench files
(out/torch_explore/) and the module profile (out/torch_profile.json).
"""
import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script folder
import common  # noqa: E402


def q(xs, p):
    xs = sorted(xs)
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def bench():
    out = {}
    for p in sorted(common.BENCH.glob("*_torch_*.json")):
        d = json.loads(p.read_text())
        runs = d["runs"]
        base = d["variants"][0]
        bt = {(r["rep"], r["loc"]): r["seconds"] for r in runs if r["variant"] == base}
        rec = dict(tag=d.get("tag"), locs=d["locs"], repeats=d["repeats"], started=d["started"],
                   baseline_median_s={n: d["summary"][base][n]["median"] for n in d["locs"]}, variants={})
        for v in d["variants"]:
            pr = [r["seconds"] / bt[(r["rep"], r["loc"])] for r in runs if r["variant"] == v and (r["rep"], r["loc"]) in bt]
            rec["variants"][v] = dict(
                paired_ratio_median=round(st.median(pr), 3), paired_ratio_q25=round(q(pr, .25), 3),
                paired_ratio_q75=round(q(pr, .75), 3), n_pairs=len(pr),
                speedup_paired=round(1 / st.median(pr), 2),
                total_ratio=d["ratios_vs_first"][v]["total_ratio"],
                median_of_loc_ratios=d["ratios_vs_first"][v]["median_of_loc_ratios"],
                total_median_s=d["ratios_vs_first"][v]["total_median_s"],
                load=d["load"].get(v), warmup_s=(d["warmup"].get(v) or {}).get("seconds"))
        out[p.name] = rec
    return out


def accuracy():
    out = {}
    for p in sorted(common.ACC.glob("torch_*.json")):
        d = json.loads(p.read_text())
        out[d["variant"]] = dict(
            in_radius=(d.get("agreement_in_radius") or {}).get("pooled"),
            whole_mosaic=(d.get("agreement_whole_mosaic") or {}).get("pooled"),
            ufmg={c: {k: v[k] for k in ("precision", "recall", "ap50", "pred", "tp")} for c, v in d.get("ufmg_test", {}).items()},
            ufmg_delta=d.get("ufmg_delta_vs_baseline"), safe=d.get("safe"))
    return out


def explore():
    out = {}
    for p in sorted((common.OUT / "torch_explore").glob("*.json")):
        d = json.loads(p.read_text())
        out[p.name] = dict(batch=d["batch"], n=d["n"], errors=d["errors"], configs={
            c: {k: v for k, v in cc.items() if k != "times"} | {"times_s": cc.get("times")} for c, cc in d["configs"].items()})
    return out


def main():
    prof = common.OUT / "torch_profile.json"
    rec = dict(bench=bench(), accuracy=accuracy(), forward_microbench=explore(),
               module_profile=json.loads(prof.read_text()) if prof.exists() else None)
    common.dump(common.OUT / "torch.json", rec)
    for f, b in rec["bench"].items():
        print(f)
        for v, s in b["variants"].items():
            print(f"  {v:28s} paired ratio {s['paired_ratio_median']:.3f} [{s['paired_ratio_q25']:.3f}-"
                  f"{s['paired_ratio_q75']:.3f}] x{s['speedup_paired']}  total ratio {s['total_ratio']}")
    for v, a in rec["accuracy"].items():
        ir = a["in_radius"] or {}
        print(f"{v:28s} safe {a['safe']['safe']} " + " ".join(
            f"{c}: R {s['recall_vs_base']} P {s['precision_vs_base']} d{s['count_delta']:+d}" for c, s in ir.items()) +
            f" UFMG {a['ufmg_delta']}")
    print("written", common.OUT / "torch.json")


if __name__ == "__main__":
    main()
