"""Ground-truth accuracy of tiling variants on whole UFMG test images (not 512 px tiles), so the window grid matters.

accuracy.py's UFMG check feeds each 512 px test tile as its own mosaic: one window, so a change of overlap, circle
skip or window grid cannot show there. Here each whole resampled test image of scanner/eval/bh_ufmg (1371 x 771 px
at 0.28 m/px; the detector's test split is this split, by whole image) goes through detect() as a mosaic and is
scored against all its objects of the image's class (p-* images label pools, t-* images label water tanks).
Precision and recall at IoU 0.5 over the hits returned, AP50 over their scores; per class.

Run (repo root): .venv/bin/python -I scanner/speed/ufmg_full.py --variant baseline --variant tiling_overlap:...
Each variant is loaded, run and freed in turn. Writes out/tiling_ufmg_full.json (merged with earlier runs).
"""
import argparse
import csv
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
from accuracy import ap_all_points, iou  # noqa: E402

EVAL = common.MAIN_REPO / "scanner" / "eval" / "bh_ufmg"
MPP = 0.28
OUT = common.OUT / "tiling_ufmg_full.json"


def test_images():
    objs = defaultdict(list)
    with open(EVAL / "objects.csv") as f:
        for r in csv.DictReader(f):
            if r["split"] == "test":
                objs[r["image"]].append((r["class"], [float(r[k]) for k in ("x0", "y0", "x1", "y1")]))
    ims = set()
    with open(EVAL / "tiles.csv") as f:
        for r in csv.DictReader(f):
            if r["split"] == "test":
                ims.add(r["image"])
    out = []
    for im in sorted(ims):
        cls = "pool" if im.startswith("p-") else "water_tank"
        out.append((im, cls, [b for c, b in objs[im] if c == cls]))
    return out


def evaluate(v, images):
    acc = {c: dict(tps=[], scores=[], gt=0, pred=0) for c in common.CLASSES}
    secs = 0.0
    for name, cls, gts in images:
        im = cv2.imread(str(EVAL / "images" / "resampled" / f"{name}.jpg"))
        common.mps_sync()
        t0 = time.perf_counter()
        hits = v.detect(im, 0, 0, 19, MPP, center=None, radius=None)
        common.mps_sync()
        secs += time.perf_counter() - t0
        preds = []
        for h in hits:
            if h["kind"] != cls:
                continue
            cx, cy = h["px"] + 0.5, h["py"] + 0.5
            w, hh = h["w_m"] / MPP, h["h_m"] / MPP
            preds.append(([cx - w / 2, cy - hh / 2, cx + w / 2, cy + hh / 2], h["score"]))
        a = acc[cls]
        a["gt"] += len(gts)
        a["pred"] += len(preds)
        used = [False] * len(gts)
        for box, s in sorted(preds, key=lambda p: -p[1]):
            best, bj = 0.5, -1
            for j, g in enumerate(gts):
                if not used[j]:
                    u = iou(box, g)
                    if u >= best:
                        best, bj = u, j
            if bj >= 0:
                used[bj] = True
            a["tps"].append(1 if bj >= 0 else 0)
            a["scores"].append(s)
    res = {}
    for c, a in acc.items():
        tp = sum(a["tps"])
        res[c] = dict(gt=a["gt"], pred=a["pred"], tp=tp,
                      precision=round(tp / a["pred"], 4) if a["pred"] else None,
                      recall=round(tp / a["gt"], 4) if a["gt"] else None,
                      ap50=round(ap_all_points(a["tps"], a["scores"], a["gt"]), 4))
    res["seconds"] = round(secs, 2)
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--variant", action="append", required=True)
    a = ap.parse_args()
    images = test_images()
    print(f"{len(images)} test images: {sum(1 for i in images if i[1] == 'pool')} pool, "
          f"{sum(1 for i in images if i[1] == 'water_tank')} tank; "
          f"objects {sum(len(i[2]) for i in images if i[1] == 'pool')} pools, "
          f"{sum(len(i[2]) for i in images if i[1] == 'water_tank')} tanks", flush=True)
    rec = json.loads(OUT.read_text()) if OUT.exists() else {}
    for spec in a.variant:
        v = common.make_variant(spec)
        rec[spec] = evaluate(v, images)
        print(spec, rec[spec], flush=True)
        common.free_variant(v)
        common.dump(OUT, rec)
    base = rec.get("baseline")
    if base:
        for spec, r in rec.items():
            print(f"{spec:55s} " + "  ".join(
                f"{c} P {r[c]['precision']:.4f} ({r[c]['precision'] - base[c]['precision']:+.4f}) "
                f"R {r[c]['recall']:.4f} ({r[c]['recall'] - base[c]['recall']:+.4f}) AP {r[c]['ap50']:.4f}"
                for c in common.CLASSES))


if __name__ == "__main__":
    main()
