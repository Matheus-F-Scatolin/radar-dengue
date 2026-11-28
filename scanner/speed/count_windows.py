"""Windows each tiling variant runs per model on the saved mosaics, without loading any model (rfdetr is stubbed).

Run (repo root): .venv/bin/python -I scanner/speed/count_windows.py [--mosaics out/mosaics580] SPEC [SPEC ...]
Writes out/tiling_windows[_580].json: {spec: {loc: {run: stats}}, totals}.
"""
import argparse
import sys
import types
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

sys.modules["rfdetr"] = types.SimpleNamespace(from_checkpoint=lambda p: None)  # no model is loaded
from variants import _tiling as T  # noqa: E402

scan = common.use_main_cache()


def plan(v, m):
    out = {}
    for _model, meta, run, opt in v.runs:
        s = m["mpp"] / meta["target_mpp"]
        if abs(s - 1) <= 0.02:
            s, img = 1.0, m["im"]
        else:
            img = cv2.resize(m["im"], None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA)
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        m_tile = m["mpp"] / s
        gx, gy = scan.global_px(m["lat"], m["lon"], m["z"])
        circle = ((gx - m["ox"]) * s, (gy - m["oy"]) * s, m["radius"] / m_tile)
        margin = None if v.circle_margin_m is None else v.circle_margin_m / m_tile
        _, st = T.plan_windows(rgb, opt["win"], opt["overlap"], circle, margin, opt.get("uniform_std"),
                               opt.get("hsv"), opt.get("shift", 0))
        st["area_512"] = round(st["run"] * (opt["win"] / 512) ** 2, 2)
        out[run] = st
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("specs", nargs="+")
    ap.add_argument("--mosaics", default=None)
    a = ap.parse_args()
    folder = Path(a.mosaics) if a.mosaics else common.MOSAICS
    locs = common.saved_locations(folder)
    mos = {n: common.load_mosaic(n, folder) for n in locs}
    res = {}
    for spec in a.specs:
        v = common.make_variant("tiling_identity" if spec == "baseline" else spec)
        per = {n: plan(v, mos[n]) for n in locs}
        tot = sum(st["run"] for p in per.values() for st in p.values())
        area = sum(st["area_512"] for p in per.values() for st in p.values())
        res[spec] = dict(per_loc=per, total_windows=tot, total_area_512=round(area, 1))
        print(f"{spec:50s} windows {tot:4d} area {area:7.1f}  " +
              " ".join(f"{n[:8]}:{'/'.join(str(st['run']) for st in p.values())}" for n, p in per.items()), flush=True)
    name = "tiling_windows" + ("_580" if "580" in str(folder) else "") + ".json"
    common.dump(common.OUT / name, res)


if __name__ == "__main__":
    main()
