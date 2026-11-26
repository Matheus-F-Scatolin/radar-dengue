"""Forward time per window and per 512-equivalent area for bigger windows (pools model, real crops from one mosaic).

Run (repo root): .venv/bin/python -I scanner/speed/probe_winsize.py [--loc vendanova_bh] -> out/tiling_winsize.json
Sizes are interleaved per round so GPU contention hits them alike; median of rounds.
"""
import argparse
import statistics as st
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loc", default="vendanova_bh")
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--pixels", type=int, default=16, help="512-equivalents per call")
    a = ap.parse_args()
    from variants.baseline import infer_module
    import rfdetr
    inf = infer_module()
    ck, meta = inf.load_run(str(common.DETECTOR_RUNS[0]))
    model = rfdetr.from_checkpoint(str(ck))
    rgb = cv2.cvtColor(common.load_mosaic(a.loc)["im"], cv2.COLOR_BGR2RGB)
    cfgs = [(512, 8), (512, 4), (640, 4), (768, 4), (768, 2), (1024, 2), (1024, 1)]
    crops = {}
    for win, b in cfgs:
        n = max(1, round(a.pixels * 512 ** 2 / win ** 2))
        n = int(np.ceil(n / b) * b)
        crops[(win, b)] = [np.ascontiguousarray(rgb[(i * 397) % (rgb.shape[0] - win):][:win, (i * 911) % (rgb.shape[1] - win):][:, :win])
                           for i in range(n)]
    def run(win, b):
        kw = {} if win == 512 else dict(shape=(win, win))
        cs = crops[(win, b)]
        common.mps_sync()
        t0 = time.perf_counter()
        for i in range(0, len(cs), b):
            model.predict(cs[i:i + b], threshold=0.4, **kw)
        common.mps_sync()
        return time.perf_counter() - t0
    for c in cfgs:
        run(*c)  # warm-up per shape
    times = {c: [] for c in cfgs}
    for r in range(a.rounds):
        for c in (cfgs[r % len(cfgs):] + cfgs[:r % len(cfgs)]):
            times[c].append(run(*c))
    res = {}
    for (win, b), ts in times.items():
        n = len(crops[(win, b)])
        med = st.median(ts)
        res[f"{win}_b{b}"] = dict(win=win, batch=b, windows=n, median_s=round(med, 3),
                                  ms_per_window=round(1000 * med / n, 1),
                                  ms_per_512_area=round(1000 * med / n / (win / 512) ** 2, 1))
        print(res[f"{win}_b{win and b}"], flush=True)
    res["mps_mb"] = common.mps_mem_mb()
    res["rss_peak_mb"] = common.peak_rss_mb()
    common.dump(common.OUT / "tiling_winsize.json", res)
    print(res["mps_mb"], res["rss_peak_mb"])


if __name__ == "__main__":
    main()
