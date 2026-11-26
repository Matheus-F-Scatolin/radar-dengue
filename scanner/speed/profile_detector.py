"""Where the baseline detector's time goes on one mosaic, and how it scales with batch size.

Run (repo root):
    .venv/bin/python -I scanner/speed/profile_detector.py [--loc vendanova_bh] [--repeats 3] [--batches 1 2 4 8 16]

1. Phase timers. An instrumented copy of infer.Detector.detect/_run_one (same steps, same order) times: the
   resize to 0.28 m/px, BGR->RGB, cutting windows (slice, black check, padding), rfdetr predict split into its
   _prepare_batch (to tensor, normalise, resize, to MPS), the forward pass (_run_inference_batch) and
   _decode_batch (postprocess, top-k, threshold, to supervision Detections), the edge filter, NMS and the
   conversion to hits. MPS is synchronised around each timed piece, so GPU work lands where it is queued.
   The copy's hits are checked against the unmodified Detector on the same mosaic.
2. cProfile of one unmodified detect() call (top functions by cumulative time).
3. Forward-pass scaling: the same 64 non-black windows through predict() at several batch sizes.
4. First call after load (MPS warm-up) vs later calls, in this process.

Writes out/profile/<loc>.json and out/profile/<loc>_cprofile.txt.
"""
import argparse
import cProfile
import io
import json
import pstats
import statistics as st
import sys
import time
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script folder
import common  # noqa: E402

T = defaultdict(float)
N = defaultdict(int)


def sync():
    common.mps_sync()


class timer:
    def __init__(self, key):
        self.key = key

    def __enter__(self):
        sync()
        self.t0 = time.perf_counter()

    def __exit__(self, *a):
        sync()
        T[self.key] += time.perf_counter() - self.t0
        N[self.key] += 1


def instrument_rfdetr(models):
    from rfdetr._prediction import core
    orig_prep, orig_dec = core._prepare_batch, core._decode_batch

    def prep(*a, **kw):
        with timer("predict_prepare"):
            return orig_prep(*a, **kw)

    def dec(*a, **kw):
        with timer("predict_decode"):
            return orig_dec(*a, **kw)
    core._prepare_batch, core._decode_batch = prep, dec
    for m in models:
        orig_run = m._run_inference_batch

        def run(x, orig_run=orig_run):
            with timer("predict_forward"):
                return orig_run(x)
        m._run_inference_batch = run

    def undo():
        core._prepare_batch, core._decode_batch = orig_prep, orig_dec
        for m in models:
            m.__dict__.pop("_run_inference_batch", None)
    return undo


def run_one_timed(det, model, meta, rgb, infer):
    """infer.Detector._run_one with timers (same logic)."""
    Ts = meta["tile"]
    ov = min(det.overlap, Ts // 2)
    H, W = rgb.shape[:2]
    coords = [(x0, y0) for y0 in infer.starts(H, Ts, Ts - ov) for x0 in infer.starts(W, Ts, Ts - ov)]
    boxes, scores, names = [], [], []
    for i in range(0, len(coords), det.batch):
        with timer("windows_cut"):
            chunk, crops = [], []
            for x0, y0 in coords[i:i + det.batch]:
                c = rgb[y0:y0 + Ts, x0:x0 + Ts]
                if c.max() == 0:
                    continue
                if c.shape[:2] != (Ts, Ts):
                    c = cv2.copyMakeBorder(c, 0, Ts - c.shape[0], 0, Ts - c.shape[1], cv2.BORDER_CONSTANT, value=0)
                chunk.append((x0, y0))
                crops.append(np.ascontiguousarray(c))
        if not crops:
            continue
        with timer("predict_total"):
            dets = model.predict(crops, threshold=det.threshold)
        N["batches"] += 1
        N["crops"] += len(crops)
        with timer("edge_filter_unpack"):
            dets = dets if isinstance(dets, list) else [dets]
            for (x0, y0), d in zip(chunk, dets):
                cn = d.data.get("class_name") if getattr(d, "data", None) else None
                for j in range(len(d)):
                    bx0, by0, bx1, by1 = (float(v) for v in d.xyxy[j])
                    edge = 1.5
                    if ((bx0 < edge and x0 > 0) or (by0 < edge and y0 > 0) or
                            (bx1 > Ts - edge and x0 + Ts < W) or (by1 > Ts - edge and y0 + Ts < H)):
                        continue
                    name = str(cn[j]) if cn is not None else meta["classes"][0]
                    boxes.append([bx0 + x0, by0 + y0, bx1 + x0, by1 + y0])
                    scores.append(float(d.confidence[j]))
                    names.append(name)
    with timer("nms"):
        keep = []
        for c in set(names):
            idx = [i for i, n in enumerate(names) if n == c]
            xywh = [[boxes[i][0], boxes[i][1], boxes[i][2] - boxes[i][0], boxes[i][3] - boxes[i][1]] for i in idx]
            k = cv2.dnn.NMSBoxes(xywh, [scores[i] for i in idx], det.threshold, det.iou)
            keep += [idx[int(i)] for i in np.array(k).reshape(-1)]
    N["boxes_before_nms"] += len(boxes)
    return [boxes[i] for i in keep], [scores[i] for i in keep], [names[i] for i in keep]


def detect_timed(det, im, ox, oy, z, mpp, infer):
    import scan
    out = []
    for model, meta, run in det.runs:
        s = mpp / meta["target_mpp"]
        with timer("resize"):
            if abs(s - 1) <= 0.02:
                s, img = 1.0, im
            else:
                img = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA)
        with timer("bgr2rgb"):
            rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        with timer(f"model_{run}"):
            boxes, scores, names = run_one_timed(det, model, meta, rgb, infer)
        with timer("to_hits"):
            m_tile = mpp / s
            for (x0, y0, x1, y1), sc, name in zip(boxes, scores, names):
                cx, cy = (x0 + x1) / 2 / s, (y0 + y1) / 2 / s
                lat, lon = scan.global_ll(ox + cx, oy + cy, z)
                w_m, h_m = (x1 - x0) * m_tile, (y1 - y0) * m_tile
                out.append(dict(kind=name, lat=round(lat, 6), lon=round(lon, 6), area_m2=round(w_m * h_m, 1),
                                w_m=round(w_m, 1), h_m=round(h_m, 1), px=int(cx), py=int(cy),
                                score=round(sc, 3), src=f"rfdetr:{run}"))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--loc", default="vendanova_bh")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--batches", type=int, nargs="*", default=[1, 2, 4, 8, 16])
    a = ap.parse_args()
    from variants.baseline import Baseline, infer_module
    infer = infer_module()
    m = common.load_mosaic(a.loc)
    args = (m["im"], m["ox"], m["oy"], m["z"], m["mpp"])
    rec = dict(loc=a.loc, windows=common.window_stats(m["im"]))

    t0 = time.perf_counter()
    b = Baseline()
    rec["load_s"] = round(time.perf_counter() - t0, 2)
    det = b.det
    # 4. warm-up: first call vs the next ones
    calls = []
    for _ in range(3):
        sync()
        t0 = time.perf_counter()
        ref = det.detect(*args)
        sync()
        calls.append(round(time.perf_counter() - t0, 3))
    rec["first_calls_s"] = calls
    print(f"first calls after load: {calls}", flush=True)

    # 1. phase timers
    undo = instrument_rfdetr([mm for mm, _, _ in det.runs])
    phase_runs = []
    for r in range(a.repeats):
        T.clear()
        N.clear()
        sync()
        t0 = time.perf_counter()
        hits = detect_timed(det, *args, infer)
        sync()
        total = time.perf_counter() - t0
        phase_runs.append(dict(total=total, T=dict(T), N=dict(N)))
        print(f"phase run {r}: {total:.2f} s " + ", ".join(f"{k} {v:.2f}" for k, v in sorted(T.items())), flush=True)
    undo()
    same = sorted((h["kind"], h["px"], h["py"], h["score"]) for h in hits) == \
        sorted((h["kind"], h["px"], h["py"], h["score"]) for h in ref)
    keys = sorted(set().union(*[p["T"] for p in phase_runs]))
    med_total = st.median(p["total"] for p in phase_runs)
    rec["phases"] = {k: dict(median_s=round(st.median(p["T"].get(k, 0) for p in phase_runs), 3),
                             share=round(st.median(p["T"].get(k, 0) for p in phase_runs) / med_total, 3),
                             calls=phase_runs[0]["N"].get(k)) for k in keys}
    rec["phase_total_median_s"] = round(med_total, 3)
    rec["counts"] = phase_runs[0]["N"]
    rec["instrumented_matches_baseline"] = same
    print(f"instrumented copy matches baseline: {same}", flush=True)

    # 2. cProfile of one unmodified call
    pr = cProfile.Profile()
    pr.enable()
    det.detect(*args)
    sync()
    pr.disable()
    s = io.StringIO()
    pstats.Stats(pr, stream=s).sort_stats("cumulative").print_stats(45)
    (common.OUT / "profile").mkdir(parents=True, exist_ok=True)
    (common.OUT / "profile" / f"{a.loc}_cprofile.txt").write_text(s.getvalue())
    s2 = io.StringIO()
    pstats.Stats(pr, stream=s2).sort_stats("tottime").print_stats(30)
    (common.OUT / "profile" / f"{a.loc}_cprofile_tottime.txt").write_text(s2.getvalue())

    # 3. batch-size scaling of predict() alone, on 64 real windows of this mosaic (first model = pools)
    im_rgb = cv2.cvtColor(m["im"], cv2.COLOR_BGR2RGB)
    Ts = 512
    coords = [(x0, y0) for y0 in infer.starts(im_rgb.shape[0], Ts, 384) for x0 in infer.starts(im_rgb.shape[1], Ts, 384)]
    crops = [np.ascontiguousarray(im_rgb[y0:y0 + Ts, x0:x0 + Ts]) for x0, y0 in coords
             if im_rgb[y0:y0 + Ts, x0:x0 + Ts].max() > 0 and im_rgb[y0:y0 + Ts, x0:x0 + Ts].shape[:2] == (Ts, Ts)][:64]
    model = det.runs[0][0]
    scal = {}
    for bs in a.batches:
        model.predict(crops[:bs], threshold=0.4)  # warm this shape
        ts = []
        for _ in range(a.repeats):
            sync()
            t0 = time.perf_counter()
            for i in range(0, len(crops), bs):
                model.predict(crops[i:i + bs], threshold=0.4)
            sync()
            ts.append(time.perf_counter() - t0)
        scal[bs] = dict(ms_per_window=round(1000 * st.median(ts) / len(crops), 2), windows=len(crops))
        print(f"batch {bs}: {scal[bs]}", flush=True)
    rec["predict_batch_scaling_pools_model"] = scal
    rec["rss_peak_mb"] = common.peak_rss_mb()
    rec["mps_mb"] = common.mps_mem_mb()
    common.dump(common.OUT / "profile" / f"{a.loc}.json", rec)
    print(json.dumps(rec["phases"], indent=1))


if __name__ == "__main__":
    main()
