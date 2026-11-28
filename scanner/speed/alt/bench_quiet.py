"""Quiet-machine re-time of the alternative architectures, against the product in fp32 and in fp16.

alt/bench_alt.py ran while other agents shared the GPU and compared every candidate with the product in fp32. The
detector track found that the product's own fp16 snapshot is about 3x faster, so a candidate now has to beat that.
This child process times four forwards on the same 8 real vendanova_bh windows (batch 8, MPS), rotating their order
each round:

    ref32   product RF-DETR Small (pools028), fp32 source module (today's forward)
    ref16   the same weights through rfdetr's RFDETR.inference(compile=False, dtype=float16) snapshot
    cand32  the candidate, fp32
    cand16  the candidate with weights and input in fp16 (skipped if it fails)

Ratios are per round (ref ms / candidate ms), median over rounds. Writes out/alt/bench_quiet/<name>.json; does not
touch out/alt/bench/.

Run (repo root): .venv/bin/python -I scanner/speed/alt/bench_quiet.py --only dfine_n yolox_tiny_post yolox_nano_post
"""
import argparse
import json
import statistics as st
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import common  # noqa: E402
import models  # noqa: E402
from bench_alt import real_batch, to_tensor, timed  # noqa: E402

OUT = common.OUT / "alt" / "bench_quiet"


def ref16_forward(device):
    import logging
    logging.getLogger("rf-detr").setLevel(logging.ERROR)
    import rfdetr
    import torch
    run = common.SCANNER / "detector" / "runs" / "pools028"
    src = rfdetr.from_checkpoint(str(run / "checkpoint_best_total.pth"), device=device)
    pred = src.inference(compile=False, dtype=torch.float16)
    net = pred._native_model.model.inference_model
    return net, pred


def child(name, rounds, warmup):
    import torch
    device = "mps"
    batch = real_batch(8)
    ref = models.build("rfdetr_small_512_ref", device, num_classes=1)
    net16, keep16 = ref16_forward(device)
    x32 = to_tensor(batch, 512, device)
    x16 = x32.half()
    cand = models.build(name, device)
    xc = to_tensor(batch, cand["res"], device)
    fns = {"ref32": (ref["forward"], x32), "ref16": (net16, x16), "cand32": (cand["forward"], xc)}
    rec = dict(name=name, params=cand["params"], licence=cand["licence"], note=cand["note"], rounds=rounds,
               started=time.strftime("%Y-%m-%dT%H:%M:%S"))
    try:
        import copy
        m16 = copy.deepcopy(cand["module"]).half()
        f16 = cand["forward"]
        if cand["family"] == "hf":
            f16 = lambda x, m=m16: m(pixel_values=x)  # noqa: E731
        elif cand["family"] in ("yolox_post",):
            import types
            f16 = types.FunctionType(cand["forward"].__code__, cand["forward"].__globals__,
                                     closure=cand["forward"].__closure__, argdefs=(m16,))
        else:
            f16 = m16
        xc16 = xc.half()
        for _ in range(warmup):
            timed(f16, xc16, device)
        fns["cand16"] = (f16, xc16)
    except Exception as e:
        rec["cand16_error"] = f"{type(e).__name__}: {str(e)[:300]}"
    for f, x in fns.values():
        for _ in range(warmup):
            timed(f, x, device)
    names = list(fns)
    t = {k: [] for k in names}
    for r in range(rounds):
        order = names[r % len(names):] + names[:r % len(names)]
        for k in order:
            t[k].append(timed(fns[k][0], fns[k][1], device))
    rec["ms_per_window"] = {k: round(st.median(v) / 8 * 1000, 2) for k, v in t.items()}
    rec["ratios"] = {}
    for c in [k for k in names if k.startswith("cand")]:
        for r_ in ("ref32", "ref16"):
            rs = [a / b for a, b in zip(t[r_], t[c])]
            rec["ratios"][f"{r_}/{c}"] = dict(median=round(st.median(rs), 3), min=round(min(rs), 3),
                                              max=round(max(rs), 3))
    rs = [a / b for a, b in zip(t["ref32"], t["ref16"])]
    rec["ratios"]["ref32/ref16"] = dict(median=round(st.median(rs), 3), min=round(min(rs), 3), max=round(max(rs), 3))
    rec["rss_peak_mb"], rec["mps_mb"] = common.peak_rss_mb(), common.mps_mem_mb()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(rec, indent=1))
    print(json.dumps(dict(name=name, ms=rec["ms_per_window"], ratios=rec["ratios"],
                          err=rec.get("cand16_error"))), flush=True)
    del keep16


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--child")
    ap.add_argument("--only", nargs="*", default=["dfine_n", "yolox_tiny_post", "yolox_nano_post"])
    ap.add_argument("--rounds", type=int, default=12)
    ap.add_argument("--warmup", type=int, default=3)
    a = ap.parse_args()
    if a.child:
        child(a.child, a.rounds, a.warmup)
        return
    for n in a.only:
        print(f"== {n}", flush=True)
        r = subprocess.run([sys.executable, "-I", __file__, "--child", n, "--rounds", str(a.rounds),
                            "--warmup", str(a.warmup)], capture_output=True, text=True)
        lines = (r.stdout + r.stderr).strip().splitlines()
        print("\n".join(lines[-2:] if r.returncode == 0 else lines[-15:]), flush=True)


if __name__ == "__main__":
    main()
