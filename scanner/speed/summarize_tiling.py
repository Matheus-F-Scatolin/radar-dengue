"""Collect the tiling track's numbers into out/tiling.json: window counts (out/tiling_geometry.json), forward cost
per window size (out/tiling_winsize.json), accuracy (out/accuracy/tiling_*.json, out/accuracy580/*) and timing
ratios from every bench file whose variants include a tiling_* variant (out/bench/*tiling*.json),
window counts (out/tiling_windows*.json) and ground truth on whole UFMG test images (out/tiling_ufmg_full.json).

Run (repo root): .venv/bin/python -I scanner/speed/summarize_tiling.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


def load(p):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return None


def acc_row(rec):
    row = dict(variant=rec["variant"], safe=rec.get("safe"))
    ag = (rec.get("agreement_in_radius") or {}).get("pooled")
    if ag:
        row["vs_baseline_in_radius"] = {c: dict(R=s["recall_vs_base"], P=s["precision_vs_base"], base=s["base"],
                                                var=s["variant"]) for c, s in ag.items()}
    agw = (rec.get("agreement_whole_mosaic") or {}).get("pooled")
    if agw:
        row["vs_baseline_whole_mosaic"] = {c: dict(R=s["recall_vs_base"], P=s["precision_vs_base"])
                                           for c, s in agw.items()}
    if rec.get("ufmg_test"):
        row["ufmg"] = {c: dict(P=s["precision"], R=s["recall"], AP50=s["ap50"]) for c, s in rec["ufmg_test"].items()}
    if rec.get("ufmg_delta_vs_baseline"):
        row["ufmg_delta"] = rec["ufmg_delta_vs_baseline"]
    return row


def main():
    out = dict(geometry=load(common.OUT / "tiling_geometry.json"), winsize=load(common.OUT / "tiling_winsize.json"))
    for key, name in (("windows_500", "tiling_windows.json"), ("windows_580", "tiling_windows_580.json")):
        w = load(common.OUT / name) or {}
        out[key] = {spec: dict(total_windows=r["total_windows"], total_area_512=r["total_area_512"])
                    for spec, r in w.items()}
    gt = load(common.OUT / "tiling_ufmg_full.json") or {}
    base = gt.get("baseline")
    out["ufmg_whole_images"] = gt
    if base:
        out["ufmg_whole_images_delta"] = {
            spec: {c: {k: round(r[c][k] - base[c][k], 4) for k in ("precision", "recall", "ap50")}
                   for c in common.CLASSES} for spec, r in gt.items() if spec != "baseline"}
    out["accuracy_500"] = [acc_row(load(p)) for p in sorted(common.ACC.glob("tiling_*.json"))]
    recs580 = [load(p) for p in sorted((common.OUT / "accuracy580").glob("*.json"))]
    out["accuracy_580_synthetic"] = [acc_row(r) for r in recs580 if r and r.get("variant") != "baseline"]
    benches = []
    for p in sorted(common.BENCH.glob("*.json")):
        b = load(p)
        if not b or not any(v.startswith("tiling_") for v in b.get("variants", [])):
            continue
        benches.append(dict(file=p.name, mosaics=b.get("mosaics"), repeats=b.get("repeats"),
                            ratios={v: dict(total_ratio=r["total_ratio"], median_of_loc_ratios=r["median_of_loc_ratios"],
                                            total_median_s=r["total_median_s"])
                                    for v, r in b["ratios_vs_first"].items()},
                            window_stats=b.get("tiling_window_stats")))
    out["bench"] = benches
    common.dump(common.OUT / "tiling.json", out)
    for r in out["accuracy_500"] + out["accuracy_580_synthetic"]:
        print(r["variant"], r.get("safe"), r.get("vs_baseline_in_radius"), r.get("ufmg_delta"))
    for spec, d in (out.get("ufmg_whole_images_delta") or {}).items():
        print("whole-image delta", spec, d)
    for b in benches:
        print(b["file"], {v: r["total_ratio"] for v, r in b["ratios"].items()})


if __name__ == "__main__":
    main()
