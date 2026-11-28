"""Join the final quiet re-time (out/final/ratios.json) with each variant's accuracy record, for RESULTS.md.

Accuracy comes from out/final/acc_<v>.json when the final queue re-ran it, else from out/accuracy/<file>.json
(written earlier by the same accuracy.py; the detector and the variants are deterministic in fp32, and fp16 runs
were repeated with the same answers). Whole-image UFMG numbers come from out/tiling_ufmg_full.json.

Run (repo root): .venv/bin/python -I scanner/speed/collect_results.py -> out/final/summary.json + a markdown table
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

F = common.OUT / "final"
ACC = common.OUT / "accuracy"

# label, ratios group, ratios variant key, accuracy file (final first, then earlier), whole-image UFMG key
ROWS = [
    ("fp32 snapshot, rfdetr predict()", "final_g1_exact", "torch_snapshot", ["torch_snapshot"], None),
    ("fp32 snapshot, own batch, shared upload", "final_g1_exact", "torch_snapshot_direct",
     ["acc_torch_snapshot_direct", "torch_snapshot_direct"], None),
    ("fp32 source, own batch", "final_g1_exact", "torch_direct", [], None),
    ("fp32 source, own batch, shared upload", "final_g1_exact", "torch_shared", [], None),
    ("fp16 snapshot, rfdetr predict()", "final_g2_fp16", "torch_fp16_predict",
     ["acc_torch_fp16_predict", "torch_fp16_predict"], None),
    ("fp16 snapshot, own batch, b8", "final_g2_fp16", "torch_fp16", ["acc_torch_fp16", "torch_fp16"], "torch_fp16"),
    ("fp16 snapshot, b4", "final_g2_fp16", "torch_fp16:batch=4", ["torch_fp16__batch-4"], None),
    ("fp16 snapshot, b16", "final_g2_fp16", "torch_fp16:batch=16", ["torch_fp16__batch-16"], None),
    ("fp16 snapshot, b32", "final_g2_fp16", "torch_fp16:batch=32", ["torch_fp16__batch-32"], None),
    ("autocast fp16 (source)", "final_g3_misc", "torch_autocast", ["torch_autocast"], None),
    ("bf16 snapshot", "final_g3_misc", "torch_bf16", ["torch_bf16"], None),
    ("fp16 snapshot, channels_last", "final_g3_misc", "torch_channels_last", ["torch_channels_last"], None),
    ("TorchScript fp16, b8", "final_g4a_ts", "torch_ts", ["torch_ts"], None),
    ("torch.compile inductor fp16, b8", "final_g4b_inductor", "torch_inductor", ["torch_inductor"], None),
    ("circle skip, 5 m margin", "final_g5_tiling", "tiling_circle", ["acc_tiling_circle", "tiling_circle"], None),
    ("circle + uniform + HSV pool filter", "final_g5_tiling", "tiling_safe", ["tiling_safe"], "tiling_safe"),
    ("tank overlap 64", "final_g5_tiling", "tiling_overlap", ["tiling_overlap__pool-128_tank-64"],
     "tiling_overlap:pool=128,tank=64"),
    ("circle + tank overlap 64", "final_g5_tiling", "tiling_combo", ["tiling_combo__margin_m-30_pool-128_tank-64"],
     None),
    ("Core ML fp32 b8, GPU", "final_g6_export", "export_coreml:artifact=coreml_float32_b8,units=cpu_and_gpu",
     ["export_coreml__artifact-coreml_float32_b8_units-cpu_and_gpu"], None),
    ("Core ML fp16 b1, GPU", "final_g6_export", "export_coreml:artifact=coreml_float16_b1,units=cpu_and_gpu",
     ["export_coreml__artifact-coreml_float16_b1_units-cpu_and_gpu"], None),
    ("Core ML fp16 ANE b1, threshold 0.39", "final_g6_export",
     "export_coreml:artifact=coreml_float16_ane_b1,units=cpu_and_ne,threshold=0.39",
     ["export_coreml__artifact-coreml_float16_ane_b1_units-cpu_and_ne_threshold-0.39"], None),
    ("best_exact (fp32 snapshot + circle)", "final_g7_stacks500", "best_exact", ["acc_best_exact"], None),
    ("best_safe (fp16 snapshot + circle)", "final_g7_stacks500", "best_safe", ["acc_best_safe"], "best_safe"),
    ("best_tradeoff (best_safe + tank overlap 64)", "final_g7_stacks500", "best_tradeoff", ["acc_best_tradeoff"],
     "best_tradeoff"),
]


def load_acc(names):
    for n in names:
        p = (F / f"{n}.json") if n.startswith("acc") else (ACC / f"{n}.json")
        if p.exists():
            return json.loads(p.read_text()), str(p.relative_to(common.OUT))
    return None, None


def main():
    ratios = json.loads((F / "ratios.json").read_text())
    full = json.loads((common.OUT / "tiling_ufmg_full.json").read_text())
    base_full = full["baseline"]
    out, lines = [], []
    lines.append("| Technique | Speedup (paired ratio [q1-q3]) | Median s | Pool R / P | Tank R / P | "
                 "UFMG tiles dP/dR pool; tank | Safe |")
    lines.append("|---|---|---|---|---|---|---|")
    for label, grp, key, accs, fkey in ROWS:
        g = ratios.get(grp, {}).get("variants", {}).get(key)
        acc, src = load_acc(accs)
        row = dict(label=label, group=grp, variant=key, accuracy_file=src)
        if g:
            row.update(speedup=g["speedup"], ratio=g["ratio_median"], q1=g["ratio_q1"], q3=g["ratio_q3"],
                       median_s=g["median_s"], n=g["n"], baseline_median_s=ratios[grp]["baseline_median_s"])
        if acc:
            pl = acc["agreement_in_radius"]["pooled"]
            row["agree"] = {c: (pl[c]["recall_vs_base"], pl[c]["precision_vs_base"], pl[c]["count_delta"])
                            for c in ("pool", "water_tank")}
            row["ufmg_delta"] = acc.get("ufmg_delta_vs_baseline")
            row["safe"] = acc["safe"]
        if fkey and fkey in full:
            row["ufmg_full_delta"] = {c: {m: round(full[fkey][c][m] - base_full[c][m], 4)
                                          for m in ("precision", "recall", "ap50")} for c in ("pool", "water_tank")}
        out.append(row)
        sp = f"{g['speedup']:.2f}x ({g['ratio_median']:.3f} [{g['ratio_q1']:.3f}-{g['ratio_q3']:.3f}])" if g else "-"
        ms = f"{g['median_s']:.2f}" if g else "-"
        if acc:
            a = row["agree"]
            pr = f"{a['pool'][0]:.4g} / {a['pool'][1]:.4g}"
            tr = f"{a['water_tank'][0]:.4g} / {a['water_tank'][1]:.4g}"
            d = row["ufmg_delta"]
            ud = (f"{d['pool']['precision']:+.4f}/{d['pool']['recall']:+.4f}; "
                  f"{d['water_tank']['precision']:+.4f}/{d['water_tank']['recall']:+.4f}") if d else "skipped"
            sf = "yes" if row["safe"]["safe"] else "no: " + "; ".join(row["safe"]["reasons"])[:80]
        else:
            pr = tr = ud = "identical (fp32, same call)" if key in ("torch_direct", "torch_shared") else "-"
            sf = "yes, exact" if key in ("torch_direct", "torch_shared") else "-"
        lines.append(f"| {label} | {sp} | {ms} | {pr} | {tr} | {ud} | {sf} |")
    for k in ("final_g7_stacks580",):
        if k in ratios:
            lines.append(f"\n580 m ({k}): baseline {ratios[k]['baseline_median_s']} s")
            for v, g in ratios[k]["variants"].items():
                lines.append(f"- {v}: {g['speedup']}x, ratio {g['ratio_median']} [{g['ratio_q1']}-{g['ratio_q3']}], "
                             f"median {g['median_s']} s, n={g['n']}")
    for v in ("best_safe", "best_exact", "best_tradeoff", "tiling_circle"):
        p = F / f"acc580_{v}.json"
        if p.exists():
            a = json.loads(p.read_text())
            pl = a["agreement_in_radius"]["pooled"]
            lines.append(f"- acc580 {v}: pool {pl['pool']['recall_vs_base']}/{pl['pool']['precision_vs_base']} "
                         f"({pl['pool']['base']} base), tank {pl['water_tank']['recall_vs_base']}/"
                         f"{pl['water_tank']['precision_vs_base']} ({pl['water_tank']['base']} base), "
                         f"safe {a['safe']}")
    common.dump(F / "summary.json", out)
    print("\n".join(lines))
    for r in out:
        if "ufmg_full_delta" in r:
            print("whole-image UFMG delta", r["label"], r["ufmg_full_delta"])


if __name__ == "__main__":
    main()
