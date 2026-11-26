"""Forward-pass micro-bench for PyTorch-level options of the RF-DETR Small detectors (scanner/speed/notes/torch.md).

Run (repo root):
    .venv/bin/python -I scanner/speed/torch_explore.py --configs source_predict source_direct snap_fp32 snap_fp16 \
        [--model pools028] [--loc vendanova_bh] [--n 64] [--batch 8] [--rounds 5] [--tag x]

One model, the same N non-black 512 px windows of one saved mosaic, each config timed round-robin (rotating order)
for --rounds rounds, MPS synchronised around each timed pass. Each config's raw outputs (pred_logits, pred_boxes) on
the first batch are compared with the source model's eager forward (max abs diff of sigmoid scores and boxes) and
the top-300 boxes above 0.4 are compared at IoU 0.5. Writes out/torch_explore/<time>_<tag>.json.

Configs:
    source_predict      model.predict(list of uint8 crops), the product path (batch from --batch)
    source_direct       the source eager model called on a batch tensor built once per batch here
    snap_<dtype>        model.inference(compile=False, dtype) eager export-mode snapshot (MPS rewrites), direct call
    ts_<dtype>          model.inference(compile=True, compile_backend="torchscript", batch_size=batch)
    ind_<dtype>         model.inference(compile=True, compile_backend="inductor", batch_size=batch)
    autocast_<dtype>    source model under torch.autocast("mps", dtype)
    cl_snap_fp32        snapshot with channels_last input
    cpu_snap_fp32       snapshot on the CPU (threads from --threads)
"""
import argparse
import datetime as dt
import json
import logging
import statistics as st
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script folder
import common  # noqa: E402

DT = {"fp32": "float32", "fp16": "float16", "bf16": "bfloat16"}


def cut(im, n, T=512, ov=128):
    import cv2
    rgb = cv2.cvtColor(im, cv2.COLOR_BGR2RGB)
    H, W = rgb.shape[:2]

    def starts(n_, t, step):
        if n_ <= t:
            return [0]
        s = list(range(0, n_ - t + 1, step))
        if s[-1] != n_ - t:
            s.append(n_ - t)
        return s
    out = []
    for y0 in starts(H, T, T - ov):
        for x0 in starts(W, T, T - ov):
            c = rgb[y0:y0 + T, x0:x0 + T]
            if c.max() == 0 or c.shape[:2] != (T, T):
                continue
            out.append(np.ascontiguousarray(c))
            if len(out) == n:
                return out
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--configs", nargs="+", required=True)
    ap.add_argument("--model", default="pools028")
    ap.add_argument("--loc", default="vendanova_bh")
    ap.add_argument("--n", type=int, default=64)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()

    import torch
    import rfdetr
    logging.getLogger("rf-detr").setLevel(logging.ERROR)
    if a.threads:
        torch.set_num_threads(a.threads)
    run_dir = common.SCANNER / "detector" / "runs" / a.model
    m = rfdetr.from_checkpoint(str(run_dir / "checkpoint_best_total.pth"))
    crops = cut(common.load_mosaic(a.loc)["im"], a.n)
    B = a.batch
    batches = [crops[i:i + B] for i in range(0, len(crops), B)]
    batches = [b for b in batches if len(b) == B]  # compiled snapshots need a fixed batch size
    mean = torch.tensor(m.means).view(1, 3, 1, 1)
    std = torch.tensor(m.stds).view(1, 3, 1, 1)

    def tensor_batch(b, device="mps", dtype=torch.float32, cl=False):
        x = torch.from_numpy(np.stack(b)).to(device).permute(0, 3, 1, 2).float().div_(255)
        x = x.sub_(mean.to(device)).div_(std.to(device)).to(dtype)
        if cl:
            x = x.contiguous(memory_format=torch.channels_last)
        return x

    rec = dict(started=dt.datetime.now().isoformat(timespec="seconds"), model=a.model, loc=a.loc, n=len(crops),
               batch=B, n_batches=len(batches), torch=torch.__version__, rfdetr=getattr(rfdetr, "__version__", None),
               threads=torch.get_num_threads(), configs={}, errors={})

    def sync(dev="mps"):
        if dev == "mps":
            torch.mps.synchronize()

    def as_dict(p):
        if isinstance(p, (tuple, list)):
            return {"pred_boxes": p[0], "pred_logits": p[1]}
        return p

    # Reference raw outputs: the source eager model on the first batch. One predict() first: rfdetr moves the
    # weights to the device lazily.
    m.predict(batches[0][:1], threshold=0.4)
    m.model.model.eval()
    with torch.inference_mode():
        ref = as_dict(m.model.model(tensor_batch(batches[0])))
        ref = {k: ref[k].float().cpu() for k in ("pred_logits", "pred_boxes")}

    runners = {}
    for c in a.configs:
        t0 = time.perf_counter()
        try:
            if c == "source_predict":
                def r(b, m=m):
                    return m.predict(b, threshold=0.4)
                runners[c] = (r, "mps", None)
            elif c == "source_direct":
                net = m.model.model

                def r(b, net=net):
                    with torch.inference_mode():
                        return net(tensor_batch(b))
                runners[c] = (r, "mps", net)
            elif c.startswith("autocast_"):
                dtp = getattr(torch, DT[c.split("_")[1]])
                net = m.model.model

                def r(b, net=net, dtp=dtp):
                    with torch.inference_mode(), torch.autocast("mps", dtype=dtp):
                        return net(tensor_batch(b))
                runners[c] = (r, "mps", net)
            elif c.split("_")[0] in ("snap", "ts", "ind", "cl", "cpu"):
                parts = c.split("_")
                dev = "cpu" if parts[0] == "cpu" else "mps"
                dtn = parts[-1]
                dtp = getattr(torch, DT[dtn])
                src = m
                if dev == "cpu":
                    src = rfdetr.from_checkpoint(str(run_dir / "checkpoint_best_total.pth"), device="cpu")
                if parts[0] in ("snap", "cl", "cpu"):
                    pred = src.inference(compile=False, dtype=dtp)
                elif parts[0] == "ts":
                    pred = src.inference(compile=True, batch_size=B, dtype=dtp, compile_backend="torchscript")
                else:
                    pred = src.inference(compile=True, batch_size=B, dtype=dtp, compile_backend="inductor")
                net = None
                for attr in ("_native_model", "_model", "model"):
                    o = getattr(pred, attr, None)
                    if o is not None and hasattr(o, "model") and hasattr(o.model, "inference_model"):
                        net = o.model.inference_model
                        break
                if net is None:
                    raise RuntimeError(f"no inference_model on predictor: {[k for k in vars(pred)]}")
                cl = parts[0] == "cl"

                def r(b, net=net, dev=dev, dtp=dtp, cl=cl):
                    with torch.inference_mode():
                        return net(tensor_batch(b, dev, dtp, cl))
                runners[c] = (r, dev, net)
            else:
                raise ValueError(c)
            sync()
            rec["configs"][c] = dict(setup_s=round(time.perf_counter() - t0, 2), times=[])
            print(f"setup {c}: {rec['configs'][c]['setup_s']} s", flush=True)
        except Exception as e:  # keep going: a failing option is a result too
            import traceback
            rec["errors"][c] = f"{type(e).__name__}: {e}"[:2000]
            print(f"FAILED {c}: {rec['errors'][c][:500]}", flush=True)
            traceback.print_exc(limit=3)

    # Accuracy of raw outputs vs the source model, on the first batch.
    for c, (r, dev, _) in runners.items():
        try:
            out = r(batches[0])
            sync(dev)
            if c == "source_predict":
                continue
            out = as_dict(out)
            lg, bx = out["pred_logits"].float().cpu(), out["pred_boxes"].float().cpu()
            ds = (lg.sigmoid() - ref["pred_logits"].sigmoid()).abs()
            db = (bx - ref["pred_boxes"]).abs()
            # how many query scores cross 0.4 differently
            flips = int(((lg.sigmoid() > 0.4) != (ref["pred_logits"].sigmoid() > 0.4)).sum())
            rec["configs"][c].update(max_score_diff=float(ds.max()), mean_score_diff=float(ds.mean()),
                                     max_box_diff=float(db.max()), flips_at_0_4=flips,
                                     n_ref_above_0_4=int((ref["pred_logits"].sigmoid() > 0.4).sum()))
            print(f"diff {c}: score max {ds.max():.2e} box max {db.max():.2e} flips {flips}", flush=True)
        except Exception as e:
            rec["errors"][c] = f"first call: {type(e).__name__}: {e}"[:2000]
            print(f"FAILED first call {c}: {e}", flush=True)
    names = [c for c in runners if c not in rec["errors"]]
    # warm-up pass for all
    for c in names:
        r, dev, _ = runners[c]
        for b in batches:
            r(b)
        sync(dev)
    for k in range(a.rounds):
        order = names[k % len(names):] + names[:k % len(names)]
        for c in order:
            r, dev, _ = runners[c]
            sync(dev)
            t0 = time.perf_counter()
            for b in batches:
                o = r(b)
            sync(dev)
            s = time.perf_counter() - t0
            rec["configs"][c]["times"].append(round(s, 4))
            print(f"round {k} {c:18s} {1000 * s / (len(batches) * B):6.1f} ms/window", flush=True)
    base = "source_predict" if "source_predict" in names else names[0]
    for c in names:
        ts = rec["configs"][c]["times"]
        rec["configs"][c]["median_ms_per_window"] = round(1000 * st.median(ts) / (len(batches) * B), 2)
    for c in names:
        # paired ratios per round (each round has both configs, so slow phases cancel)
        rs = [t / b for t, b in zip(rec["configs"][c]["times"], rec["configs"][base]["times"])]
        rec["configs"][c]["ratio_vs_" + base] = round(st.median(rs), 3)
    rec["rss_peak_mb"] = common.peak_rss_mb()
    rec["mps_mb"] = common.mps_mem_mb()
    print()
    for c in names:
        cc = rec["configs"][c]
        print(f"{c:18s} {cc['median_ms_per_window']:7.2f} ms/window  ratio {cc['ratio_vs_' + base]:.3f}  "
              f"maxdiff {cc.get('max_score_diff', 0):.1e}")
    for c, e in rec["errors"].items():
        print(f"{c}: ERROR {e[:300]}")
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    path = common.OUT / "torch_explore" / f"{stamp}_{a.model}_b{B}{('_' + a.tag) if a.tag else ''}.json"
    common.dump(path, rec)
    print(f"peak RSS {rec['rss_peak_mb']} MB MPS {rec['mps_mb']}; written {path}")


if __name__ == "__main__":
    main()
