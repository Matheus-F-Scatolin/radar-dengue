"""Forward-pass speed of alternative detector architectures, each interleaved with the product's RF-DETR Small.

Run (repo root):
    .venv/bin/python -I scanner/speed/alt/bench_alt.py                      # every candidate, one process each
    .venv/bin/python -I scanner/speed/alt/bench_alt.py --only dfine_n yolox_s --rounds 10
    .venv/bin/python -I scanner/speed/alt/bench_alt.py --child dfine_n      # one candidate (what the driver runs)

Each candidate runs in its own process next to the reference (RF-DETR Small with the pools028 weights), so only
two models are in memory at a time. Input: 8 real 512 px windows cut from the vendanova_bh mosaic, normalised
(ImageNet mean/std; the cost does not depend on the values), batch 8, fp32, MPS. Warm-up 3 calls each, then
`--rounds` rounds in alternating order (ref first on even rounds). Each call is wrapped in torch.mps.synchronize().
The ratio is per round (ref ms / candidate ms) and its median is reported, so a slow phase of the machine hits
both. If a candidate fails on MPS, both are timed on CPU instead (flagged).

Writes out/alt/bench/<name>.json per candidate and out/alt/bench_summary.json.
"""
import argparse
import json
import statistics as st
import subprocess
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import common  # noqa: E402
import models  # noqa: E402

BENCH = common.OUT / "alt" / "bench"
MEAN = [0.485, 0.456, 0.406]
STD = [0.229, 0.224, 0.225]


def real_batch(n=8, tile=512):
    import cv2
    import numpy as np
    m = common.load_mosaic("vendanova_bh")
    rgb = cv2.cvtColor(m["im"], cv2.COLOR_BGR2RGB)
    crops = []
    for y0 in range(0, rgb.shape[0] - tile + 1, 384):
        for x0 in range(0, rgb.shape[1] - tile + 1, 384):
            c = rgb[y0:y0 + tile, x0:x0 + tile]
            if c.max() > 0:
                crops.append(c)
    idx = np.linspace(0, len(crops) - 1, n).astype(int)
    return np.stack([crops[i] for i in idx])


def to_tensor(batch, res, device):
    import torch
    import torch.nn.functional as F
    x = torch.from_numpy(batch).permute(0, 3, 1, 2).float() / 255
    if x.shape[-1] != res:
        x = F.interpolate(x, size=(res, res), mode="bilinear", antialias=True, align_corners=False)
    x = (x - torch.tensor(MEAN)[:, None, None]) / torch.tensor(STD)[:, None, None]
    return x.contiguous().to(device)


def sync(device):
    import torch
    if str(device) == "mps":
        torch.mps.synchronize()


def timed(fwd, x, device):
    import torch
    sync(device)
    t0 = time.perf_counter()
    with torch.inference_mode():
        fwd(x)
    sync(device)
    return time.perf_counter() - t0


def child(name, rounds, warmup, batch_n):
    import torch
    rec = dict(name=name, batch=batch_n, rounds=rounds, started=time.strftime("%Y-%m-%dT%H:%M:%S"))
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    batch = real_batch(batch_n)
    ref = models.build("rfdetr_small_512_ref", device, num_classes=1)
    xr = to_tensor(batch, 512, device)
    rec["ref"] = dict(params=ref["params"], note=ref["note"])
    rss0 = common.peak_rss_mb()
    mps0 = common.mps_mem_mb()
    for _ in range(warmup):
        timed(ref["forward"], xr, device)
    t0 = time.perf_counter()
    try:
        cand = models.build(name, device)
        sync(device)
        rec["load_s"] = round(time.perf_counter() - t0, 3)
        xc = to_tensor(batch, cand["res"], device)
        for _ in range(warmup):
            timed(cand["forward"], xc, device)
        rec["device"] = device
    except Exception as e:  # MPS lacks an op: retry both on CPU
        rec["mps_error"] = f"{type(e).__name__}: {str(e)[:300]}"
        traceback.print_exc()
        device = "cpu"
        ref = models.build("rfdetr_small_512_ref", device, num_classes=1)
        xr = to_tensor(batch, 512, device)
        t0 = time.perf_counter()
        cand = models.build(name, device)
        rec["load_s"] = round(time.perf_counter() - t0, 3)
        xc = to_tensor(batch, cand["res"], device)
        for _ in range(1):
            timed(ref["forward"], xr, device)
            timed(cand["forward"], xc, device)
        rounds = min(rounds, 3)
        rec["device"] = device
    rec.update(params=cand["params"], res=cand["res"], licence=cand["licence"], note=cand["note"],
               family=cand["family"])
    tr, tc = [], []
    for k in range(rounds):
        if k % 2 == 0:
            tr.append(timed(ref["forward"], xr, device))
            tc.append(timed(cand["forward"], xc, device))
        else:
            tc.append(timed(cand["forward"], xc, device))
            tr.append(timed(ref["forward"], xr, device))
    ratios = [a / b for a, b in zip(tr, tc)]
    rec.update(ref_ms_per_window=round(st.median(tr) / batch_n * 1000, 2),
               cand_ms_per_window=round(st.median(tc) / batch_n * 1000, 2),
               ratio_median=round(st.median(ratios), 3), ratio_min=round(min(ratios), 3),
               ratio_max=round(max(ratios), 3), ref_s=[round(v, 4) for v in tr], cand_s=[round(v, 4) for v in tc],
               rss_peak_mb=common.peak_rss_mb(), rss_after_ref_mb=rss0, mps_mb=common.mps_mem_mb(),
               mps_after_ref_mb=mps0)
    BENCH.mkdir(parents=True, exist_ok=True)
    (BENCH / f"{name}.json").write_text(json.dumps(rec, indent=1))
    print(json.dumps({k: rec[k] for k in ("name", "device", "params", "load_s", "ref_ms_per_window",
                                          "cand_ms_per_window", "ratio_median")}), flush=True)


def summarise(names):
    out = {}
    # Windows per model at radius 500 (4096 px mosaic, BH) and at the app's 580 m (about 4608 px).
    for n in names:
        p = BENCH / f"{n}.json"
        if not p.exists():
            out[n] = dict(error="no result")
            continue
        r = json.loads(p.read_text())
        res = r["res"]
        row = dict(r)
        for k in ("ref_s", "cand_s"):
            row.pop(k, None)
        per_window = r["ratio_median"]  # ref / cand, same window count
        row["speedup_per_window_vs_small"] = per_window
        # Product = two single-class Small models. One two-class candidate does one pass.
        row["speedup_two_class_vs_product"] = round(2 * per_window, 3)
        row["speedup_two_single_class_vs_product"] = per_window
        if res != 512:
            ov = round(128 * res / 512)
            for side, tag in ((4096, "r500"), (4608, "r580")):
                w_base = models.windows(side, 512, 128) ** 2
                w_nat = models.windows(side, res, ov) ** 2
                row[f"windows_native_{res}_{tag}"] = w_nat
                row[f"windows_512_{tag}"] = w_base
                # Native: res px windows on 0.28 m/px imagery (more windows). Downscale: 512 windows resized.
                row[f"speedup_two_class_native_{tag}"] = round(2 * per_window * w_base / w_nat, 3)
            row["speedup_two_class_downscaled"] = round(2 * per_window, 3)
        out[n] = row
    (common.OUT / "alt" / "bench_summary.json").write_text(json.dumps(out, indent=1))
    print(f"{'name':22s} {'dev':4s} {'params M':>8s} {'res':>4s} {'ref ms/w':>8s} {'cand ms/w':>9s} {'x/win':>6s} "
          f"{'x 2cls':>6s}")
    for n, r in out.items():
        if "error" in r:
            print(n, r["error"])
            continue
        print(f"{n:22s} {r['device']:4s} {r['params'] / 1e6:8.2f} {r['res']:4d} {r['ref_ms_per_window']:8.2f} "
              f"{r['cand_ms_per_window']:9.2f} {r['ratio_median']:6.2f} {r['speedup_two_class_vs_product']:6.2f}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--child")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--rounds", type=int, default=10)
    ap.add_argument("--warmup", type=int, default=3)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--summary-only", action="store_true")
    a = ap.parse_args()
    if a.child:
        child(a.child, a.rounds, a.warmup, a.batch)
        return
    names = a.only or list(models.CANDIDATES)
    if not a.summary_only:
        for n in names:
            print(f"== {n}", flush=True)
            r = subprocess.run([sys.executable, "-I", __file__, "--child", n, "--rounds", str(a.rounds),
                                "--warmup", str(a.warmup), "--batch", str(a.batch)], capture_output=True, text=True)
            lines = (r.stdout + r.stderr).strip().splitlines()
            print("\n".join(lines[-3:] if r.returncode == 0 else lines[-15:]), flush=True)
    summarise(a.only or [n for n in models.CANDIDATES if (BENCH / f"{n}.json").exists()])


if __name__ == "__main__":
    main()
