"""Join the alternative-architecture numbers into out/altmodels.json: the forward-pass bench (bench_summary.json),
the two-class set stats (twoclass/stats.json) and the smoke runs' train_meta / detector_meta files.

    .venv/bin/python -I scanner/speed/alt/collect.py
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import common  # noqa: E402

ALT = common.OUT / "alt"


def load(p):
    return json.loads(p.read_text()) if p.exists() else None


def main():
    bench = load(ALT / "bench_summary.json") or {}
    keep = ("params", "res", "licence", "note", "family", "device", "load_s", "ref_ms_per_window", "cand_ms_per_window",
            "ratio_median", "ratio_min", "ratio_max", "rss_peak_mb", "mps_mb", "speedup_per_window_vs_small",
            "speedup_two_class_vs_product", "speedup_two_single_class_vs_product", "windows_native_384_r500",
            "windows_512_r500", "speedup_two_class_native_r500", "windows_native_384_r580", "windows_512_r580",
            "speedup_two_class_native_r580", "speedup_two_class_downscaled", "error")
    smoke = {}
    for d in sorted((ALT / "runs").glob("*")):
        m = load(d / "train_meta.json") or load(d / "detector_meta.json")
        if m:
            smoke[d.name] = m
    out = dict(
        what="Alternative detector architectures for the two RF-DETR Small single-class models. Forward pass only, "
             "batch 8 of 512 px windows (or res x res), MPS, interleaved with the product RF-DETR Small in the same "
             "process; speedup = product ms per window / candidate ms per window (median of rounds). "
             "speedup_two_class_vs_product = 2 x that (one two-class model replaces two models). Candidates are "
             "untrained (random init or COCO head-less), so no agreement is measured. The GPU was shared with other "
             "agents during the bench: absolute ms are inflated (reference 48-120 ms per window vs about 30 quiet), only "
             "ratios mean anything.",
        bench={k: {f: v.get(f) for f in keep if f in v} for k, v in bench.items()},
        twoclass_set=load(ALT / "twoclass" / "stats.json"),
        smoke_runs=smoke,
        smoke_notes="1 epoch on 96 train tiles (valid/test 32), GPU shared with 3-4 other heavy processes. RF-DETR "
                    "Small trained at 2.13 s per tile vs 0.353 s per tile in the product's quiet runs (628 tiles in "
                    "3.7 min): about 6x contention. P/R after one smoke epoch are 0 or near 0, as expected; they say "
                    "nothing about the architecture.",
        train_estimates_quiet=dict(
            rfdetr_small_2cls=dict(min_per_epoch=7.0, epochs=30, hours=3.5,
                                   basis="product runs: 0.353 s per tile (batch 1, accum 16) x 1186 two-class tiles"),
            dfine_n_2cls=dict(min_per_epoch="1.2-2.4", epochs=80, hours="1.6-3.2",
                              basis="smoke 435 s per epoch contended, divided by 3-6"),
            yolox_tiny_2cls=dict(min_per_epoch="0.6-1.1", epochs=150, hours="1.5-2.8",
                                 basis="smoke 203 s per epoch contended (3 timed iters), divided by 3-6"),
        ),
        detector_share_of_scan=dict(detector_s=7, scan_s=105, note="baseline track numbers; a 2x detector saves about "
                                    "3.5 s per scan, a 15x one about 6.5 s"),
    )
    (common.OUT / "altmodels.json").write_text(json.dumps(out, indent=1))
    print(common.OUT / "altmodels.json")


if __name__ == "__main__":
    main()
