"""Geometry and pre-filter statistics for the tiling track (no model runs): window counts per tiling option on the
saved 500 m and synthetic 580 m mosaics, near-uniform windows, and how an HSV water-blue pre-filter would treat
the pool model's windows (UFMG pools by split, and baseline pool hits on the mosaics).

Run (repo root): .venv/bin/python -I scanner/speed/analyze_tiling.py   -> out/tiling_geometry.json
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script folder
import common  # noqa: E402
from variants import _tiling as T  # noqa: E402

scan = common.use_main_cache()
TARGET = 0.28

HSV_GRID = [  # (name, h_lo, h_hi, s, v, px)
    ("loose_px10", 75, 125, 30, 40, 10),
    ("loose_px30", 75, 125, 30, 40, 30),
    ("mid_px30", 80, 120, 50, 60, 30),
    ("mid_px60", 80, 120, 50, 60, 60),
    ("tight_px30", 85, 115, 80, 80, 30),
    ("tight_px100", 85, 115, 80, 80, 100),
]


def to_model_rgb(m):
    s = m["mpp"] / TARGET
    if abs(s - 1) <= 0.02:
        s, img = 1.0, m["im"]
    else:
        img = cv2.resize(m["im"], None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA)
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    gx, gy = scan.global_px(m["lat"], m["lon"], m["z"])
    m_tile = m["mpp"] / s
    return rgb, ((gx - m["ox"]) * s, (gy - m["oy"]) * s, m["radius"] / m_tile), m_tile, s


def counts(folder):
    res = {}
    for n in common.saved_locations(folder):
        m = common.load_mosaic(n, folder)
        rgb, circ, m_tile, s = to_model_rgb(m)
        r = dict(size=list(rgb.shape[:2]), radius=m["radius"])
        cfgs = {
            "base_512_ov128": dict(win=512, overlap=128),
            "circle_m0": dict(win=512, overlap=128, circle=circ, circle_margin_px=0),
            "circle_m30": dict(win=512, overlap=128, circle=circ, circle_margin_px=30 / m_tile),
            "circle_m60": dict(win=512, overlap=128, circle=circ, circle_margin_px=60 / m_tile),
            "ov96": dict(win=512, overlap=96),
            "ov64": dict(win=512, overlap=64),
            "ov32": dict(win=512, overlap=32),
            "circle_m30_ov64": dict(win=512, overlap=64, circle=circ, circle_margin_px=30 / m_tile),
            "win640_ov128": dict(win=640, overlap=128),
            "win768_ov128": dict(win=768, overlap=128),
            "win1024_ov128": dict(win=1024, overlap=128),
            "win1024_ov64": dict(win=1024, overlap=64),
            "win768_ov128_circle30": dict(win=768, overlap=128, circle=circ, circle_margin_px=30 / m_tile),
            "win1024_ov128_circle30": dict(win=1024, overlap=128, circle=circ, circle_margin_px=30 / m_tile),
            "uniform_std6": dict(win=512, overlap=128, uniform_std=6.0),
            "uniform_std12": dict(win=512, overlap=128, uniform_std=12.0),
        }
        for k, c in cfgs.items():
            win = c["win"]
            _, st = T.plan_windows(rgb, **c)
            st["pixels_run_vs_512"] = round(st["run"] * win * win / 512 ** 2, 1)
            r[k] = st
        # combos as the product would run them: pool model / tank model
        res[n] = r
        print(n, {k: (v["run"] if isinstance(v, dict) else v) for k, v in r.items()}, flush=True)
    return res


def mostly_black(folder):
    out = {}
    for n in common.saved_locations(folder):
        m = common.load_mosaic(n, folder)
        rgb, *_ = to_model_rgb(m)
        H, W = rgb.shape[:2]
        fr = []
        for x0, y0 in T.grid(H, W, 512, 128):
            c = rgb[y0:y0 + 512, x0:x0 + 512]
            fr.append(float((c.max(2) == 0).mean()))
        fr = np.array(fr)
        out[n] = dict(all_black=int((fr == 1).sum()), over_90pct_black=int(((fr > 0.9) & (fr < 1)).sum()),
                      over_50pct_black=int(((fr > 0.5) & (fr < 1)).sum()))
    return out


def hsv_on_ufmg(split):
    """Per HSV setting: share of pool tiles (with >= 1 pool) skipped, pools on skipped tiles, share of all
    tiles (pool and tank sets) skipped."""
    res = {}
    sets = {}
    for ds in ("pools028", "tanks028"):
        d = common.UFMG_DATA / ds / split
        coco = json.loads((d / "_annotations.coco.json").read_text())
        n_pool = {}
        for a in coco["annotations"]:
            n_pool[a["image_id"]] = n_pool.get(a["image_id"], 0) + 1
        ims = []
        for img in coco["images"]:
            rgb = cv2.cvtColor(cv2.imread(str(d / img["file_name"])), cv2.COLOR_BGR2RGB)
            ims.append((rgb, n_pool.get(img["id"], 0)))
        sets[ds] = ims
    for name, hl, hh, s, v, px in HSV_GRID:
        pool_tiles = [(T.hsv_count(rgb, (hl, hh), s, v), k) for rgb, k in sets["pools028"]]
        with_pool = [(c, k) for c, k in pool_tiles if k > 0]
        tank_tiles = [T.hsv_count(rgb, (hl, hh), s, v) for rgb, _ in sets["tanks028"]]
        res[name] = dict(
            pool_set_tiles=len(pool_tiles),
            pool_tiles_with_pools=len(with_pool),
            pool_tiles_with_pools_skipped=sum(1 for c, k in with_pool if c < px),
            pools_on_skipped_tiles=sum(k for c, k in with_pool if c < px),
            pools_total=sum(k for _, k in with_pool),
            pool_set_tiles_skipped=sum(1 for c, _ in pool_tiles if c < px),
            tank_set_tiles_skipped=sum(1 for c in tank_tiles if c < px),
            tank_set_tiles=len(tank_tiles))
    return res


def hsv_on_mosaics(folder):
    """Per HSV setting: pool-model windows skipped on each mosaic, and baseline pool hits whose every containing
    window would be skipped (lost for sure; the edge rule can lose a few more)."""
    res = {}
    for n in common.saved_locations(folder):
        m = common.load_mosaic(n, folder)
        rgb, circ, m_tile, s = to_model_rgb(m)
        H, W = rgb.shape[:2]
        coords = T.grid(H, W, 512, 128)
        crops = [rgb[y0:y0 + 512, x0:x0 + 512] for x0, y0 in coords]
        ref = json.loads((common.REF / f"{n}.json").read_text())["hits"]
        pools = [h for h in ref if h["kind"] == "pool"]
        r = {}
        for name, hl, hh, sat, v, px in HSV_GRID:
            cnt = [T.hsv_count(c, (hl, hh), sat, v) if c.max() > 0 else -1 for c in crops]
            run = [c >= px for c in cnt]
            lost = 0
            for h in pools:
                cx, cy = (h["px"] + 0.5) * s, (h["py"] + 0.5) * s
                hw, hh_ = h["w_m"] / m_tile / 2, h["h_m"] / m_tile / 2
                cont = [i for i, (x0, y0) in enumerate(coords)
                        if x0 <= cx - hw and cx + hw <= x0 + 512 and y0 <= cy - hh_ and cy + hh_ <= y0 + 512]
                if cont and not any(run[i] for i in cont):
                    lost += 1
            r[name] = dict(windows_nonblack=sum(1 for c in cnt if c >= 0),
                           pool_windows_run=sum(run), pool_hits=len(pools), pool_hits_surely_lost=lost)
        res[n] = r
        print(n, {k: (v["pool_windows_run"], v["pool_hits_surely_lost"]) for k, v in r.items()}, flush=True)
    return res


def main():
    out = dict(
        counts_500=counts(common.MOSAICS),
        counts_580_synthetic=counts(common.OUT / "mosaics580"),
        partly_black_500=mostly_black(common.MOSAICS),
        hsv_mosaics_500=hsv_on_mosaics(common.MOSAICS),
        hsv_ufmg_test=hsv_on_ufmg("test"),
        hsv_ufmg_train=hsv_on_ufmg("train"),
    )
    print(json.dumps(out["hsv_ufmg_test"], indent=1))
    print(json.dumps(out["partly_black_500"]))
    common.dump(common.OUT / "tiling_geometry.json", out)


if __name__ == "__main__":
    main()
