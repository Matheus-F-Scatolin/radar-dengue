"""Forward-pass micro-bench of one exported artifact against the product's torch/MPS model, same windows, one process.

Run (repo root):
    .venv/bin/python -I scanner/speed/runtime_bench.py --run pools028 --artifact coreml_float16_b8 --units cpu_and_gpu
    .venv/bin/python -I scanner/speed/runtime_bench.py --run pools028 --artifact onnx_b8 --runtime onnx --ep coreml

Takes the first --n non-black 512 px windows of a saved mosaic (default vendanova_bh, 64 windows), loads the torch
model (rfdetr.from_checkpoint, MPS, what infer.Detector runs) and the artifact, warms both up, then alternates them
--repeats times. Each call is predict() on all windows (torch in batches of --torch-batch, the artifact in its own
fixed batch). Reports ms per window (median), load and first-call seconds, and per-window agreement of the
detections at threshold 0.4 (box IoU >= 0.5, same class): recall and precision against torch, and score drift.
Appends one record to out/export/runtime_bench.jsonl.
"""
import argparse
import datetime as dt
import json
import statistics as st
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script folder
import common  # noqa: E402
import exportrt  # noqa: E402


def windows(m, n, T=512, ov=128):
    im = cv2.cvtColor(m["im"], cv2.COLOR_BGR2RGB)
    H, W = im.shape[:2]

    def starts(N):
        s = list(range(0, N - T + 1, T - ov))
        if s[-1] != N - T:
            s.append(N - T)
        return s
    out = []
    for y0 in starts(H):
        for x0 in starts(W):
            c = im[y0:y0 + T, x0:x0 + T]
            if c.max() > 0:
                out.append(np.ascontiguousarray(c))
            if len(out) == n:
                return out
    return out


def box_iou(a, b):
    ix = np.maximum(0, np.minimum(a[:, None, 2], b[None, :, 2]) - np.maximum(a[:, None, 0], b[None, :, 0]))
    iy = np.maximum(0, np.minimum(a[:, None, 3], b[None, :, 3]) - np.maximum(a[:, None, 1], b[None, :, 1]))
    inter = ix * iy
    aa = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    bb = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / np.maximum(aa[:, None] + bb[None, :] - inter, 1e-9)


def compare(ref, var):
    """Detections per window: greedy IoU>=0.5 matching (same class), var in descending score."""
    nR = nV = m = 0
    diffs, ious = [], []
    for r, v in zip(ref, var):
        nR += len(r)
        nV += len(v)
        if not len(r) or not len(v):
            continue
        I = box_iou(np.asarray(v.xyxy), np.asarray(r.xyxy))
        used = np.zeros(len(r), bool)
        for i in np.argsort(-np.asarray(v.confidence)):
            cand = I[i].copy()
            cand[used] = 0
            cand[np.asarray(r.class_id) != v.class_id[i]] = 0
            j = int(np.argmax(cand))
            if cand[j] >= 0.5:
                used[j] = True
                m += 1
                diffs.append(abs(float(v.confidence[i]) - float(r.confidence[j])))
                ious.append(float(cand[j]))
    return dict(ref=nR, var=nV, matched=m, recall=round(m / nR, 4) if nR else None,
                precision=round(m / nV, 4) if nV else None,
                mean_abs_score_diff=round(float(np.mean(diffs)), 4) if diffs else None,
                max_abs_score_diff=round(float(np.max(diffs)), 4) if diffs else None,
                mean_iou=round(float(np.mean(ious)), 4) if ious else None)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", default="pools028")
    ap.add_argument("--artifact", required=True, help="name in out/export/<run>/ without suffix")
    ap.add_argument("--runtime", default=None, help="coreml | onnx (default from the suffix)")
    ap.add_argument("--units", default="auto", help="auto | cpu | cpu_and_gpu | cpu_and_ne")
    ap.add_argument("--ep", default="cpu", help="ONNX: cpu | coreml")
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--ort-format", default="MLProgram", help="ONNX CoreML EP: MLProgram | NeuralNetwork")
    ap.add_argument("--loc", default="vendanova_bh")
    ap.add_argument("--n", type=int, default=64)
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--torch-batch", type=int, default=8)
    ap.add_argument("--no-torch", action="store_true")
    ap.add_argument("--threshold", type=float, default=0.4)
    a = ap.parse_args()
    exportrt._quiet()
    crops = windows(common.load_mosaic(a.loc), a.n)
    path = exportrt.artifact(a.run, a.artifact)
    runtime = a.runtime or ("coreml" if path.suffix == ".mlpackage" else "onnx")
    rec = dict(run=a.run, artifact=a.artifact, runtime=runtime, units=a.units, ep=a.ep if runtime == "onnx" else None,
               threads=a.threads, loc=a.loc, windows=len(crops), started=dt.datetime.now().isoformat(timespec="seconds"))
    label = f"{a.artifact}/{runtime}/{a.ep if runtime == 'onnx' else a.units}" + (f"/t{a.threads}" if a.threads else "")
    rec["label"] = label

    fns = {}
    if not a.no_torch:
        import rfdetr
        from pathlib import Path as P
        t0 = time.perf_counter()
        tm = rfdetr.from_checkpoint(str(P(common.SCANNER / "detector" / "runs" / a.run / "checkpoint_best_total.pth")))
        rec["torch_load_s"] = round(time.perf_counter() - t0, 2)

        def torch_fn():
            out = []
            for i in range(0, len(crops), a.torch_batch):
                d = tm.predict(crops[i:i + a.torch_batch], threshold=a.threshold)
                out += d if isinstance(d, list) else [d]
            return out
        fns["torch_mps"] = torch_fn

    try:
        t0 = time.perf_counter()
        fb = exportrt.FixedBatchModel(path, runtime=runtime, units=a.units, ep=a.ep, threads=a.threads,
                                      ort_format=a.ort_format)
        rec["load_s"] = round(time.perf_counter() - t0, 2)
        rec["batch"] = fb.batch
        rec["providers"] = getattr(fb, "providers", None)
        fns["artifact"] = lambda: fb.predict(crops, threshold=a.threshold)
    except Exception as e:
        rec["error"] = f"load: {type(e).__name__}: {e}"[:1500]
        print(json.dumps(rec), flush=True)
        with open(exportrt.EXPORT / "runtime_bench.jsonl", "a") as f:
            f.write(json.dumps(rec) + "\n")
        return

    res, times = {}, {k: [] for k in fns}
    for k, fn in fns.items():  # first call (includes Core ML / MPS warm-up)
        common.mps_sync()
        t0 = time.perf_counter()
        try:
            res[k] = fn()
        except Exception as e:
            rec["error"] = f"{k} first call: {type(e).__name__}: {e}"[:1500]
            print(json.dumps(rec), flush=True)
            with open(exportrt.EXPORT / "runtime_bench.jsonl", "a") as f:
                f.write(json.dumps(rec) + "\n")
            return
        common.mps_sync()
        rec[f"{k}_first_call_s"] = round(time.perf_counter() - t0, 2)
    keys = list(fns)
    for r in range(a.repeats):
        for k in (keys if r % 2 == 0 else keys[::-1]):
            common.mps_sync()
            t0 = time.perf_counter()
            fns[k]()
            common.mps_sync()
            times[k].append(time.perf_counter() - t0)
    for k in keys:
        rec[f"{k}_ms_per_window"] = round(1000 * st.median(times[k]) / len(crops), 2)
        rec[f"{k}_ms_per_window_all"] = [round(1000 * t / len(crops), 2) for t in times[k]]
    if "torch_mps" in res:
        rec["ratio_torch_over_artifact"] = round(rec["torch_mps_ms_per_window"] / rec["artifact_ms_per_window"], 3)
        rec["agreement_vs_torch"] = compare(res["torch_mps"], res["artifact"])
    rec["rss_peak_mb"] = common.peak_rss_mb()
    rec["mps_mb"] = common.mps_mem_mb()
    print(json.dumps(rec), flush=True)
    with open(exportrt.EXPORT / "runtime_bench.jsonl", "a") as f:
        f.write(json.dumps(rec) + "\n")


if __name__ == "__main__":
    main()
