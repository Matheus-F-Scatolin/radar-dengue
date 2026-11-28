"""Build a two-class (pool, water_tank) COCO set from the two one-class UFMG sets, by pseudo-labelling.

UFMG labels one class per image: pools are unlabelled in BH-WaterTanks tiles and tanks in BH-Pools tiles, so a
two-class model trained on the union would learn that the other class is background. Here the product's other
model fills the gap: tanks028 labels tanks on the pool tiles and pools028 labels pools on the tank tiles, at the
product threshold (0.4). Ground-truth boxes are kept as they are. Each annotation carries "pseudo": true/false and
each image "labelled": the class its humans labelled, so a trainer can mask the pseudo class instead (loss masking)
and evaluation can score each class only on the tiles where it is human-labelled.

Splits follow the source sets (pools028/test stays test, etc.): no tile changes split.

Run (repo root; loads one RF-DETR model at a time, about 75 ms per tile on a quiet M5):
    .venv/bin/python -I scanner/speed/alt/make_twoclass.py [--threshold 0.4] [--limit N]

Writes out/alt/twoclass/{train,valid,test}/_annotations.coco.json with symlinks to the source tiles,
detector_meta.json (the shape train.py fit reads) and stats.json (pseudo-label counts).
"""
import argparse
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import common  # noqa: E402

OUT = common.OUT / "alt" / "twoclass"
SETS = {"pool": "pools028", "water_tank": "tanks028"}
OTHER = {"pool": "water_tank", "water_tank": "pool"}
RUN_FOR = {"pool": "pools028", "water_tank": "tanks028"}
CAT = {"pool": 1, "water_tank": 2}


def pseudo(run, paths, threshold, batch=8):
    """{path: [(x, y, w, h, score)]} from one product model on whole 512 px tiles."""
    import cv2
    import logging
    logging.getLogger("rf-detr").setLevel(logging.ERROR)
    import rfdetr
    import torch
    m = rfdetr.from_checkpoint(str(common.SCANNER / "detector" / "runs" / run / "checkpoint_best_total.pth"))
    out = {}
    t0 = time.perf_counter()
    for i in range(0, len(paths), batch):
        chunk = paths[i:i + batch]
        ims = [cv2.cvtColor(cv2.imread(str(p)), cv2.COLOR_BGR2RGB) for p in chunk]
        dets = m.predict(ims, threshold=threshold)
        dets = dets if isinstance(dets, list) else [dets]
        for p, d in zip(chunk, dets):
            out[p] = [(float(x0), float(y0), float(x1 - x0), float(y1 - y0), float(s))
                      for (x0, y0, x1, y1), s in zip(d.xyxy, d.confidence)]
        if i % 200 == 0:
            print(f"  {run}: {i + len(chunk)}/{len(paths)} tiles, {time.perf_counter() - t0:.0f} s", flush=True)
    del m
    common.free_variant(None)
    if torch.backends.mps.is_available():
        torch.mps.empty_cache()
    return out, time.perf_counter() - t0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--threshold", type=float, default=0.4)
    ap.add_argument("--limit", type=int, help="tiles per source split (smoke test)")
    ap.add_argument("--splits", nargs="*", default=["train", "valid", "test"])
    a = ap.parse_args()
    src = {cls: {sp: json.loads((common.UFMG_DATA / SETS[cls] / sp / "_annotations.coco.json").read_text())
                 for sp in a.splits} for cls in SETS}
    stats = dict(threshold=a.threshold, seconds={}, counts={})
    # Pseudo-labels: the other class's model on each set's tiles (one model in memory at a time).
    pl = {}
    for cls in SETS:
        paths = []
        for sp in a.splits:
            ims = src[cls][sp]["images"][:a.limit] if a.limit else src[cls][sp]["images"]
            paths += [common.UFMG_DATA / SETS[cls] / sp / im["file_name"] for im in ims]
        print(f"{RUN_FOR[OTHER[cls]]} on {len(paths)} {SETS[cls]} tiles", flush=True)
        pl[cls], secs = pseudo(RUN_FOR[OTHER[cls]], paths, a.threshold)
        stats["seconds"][f"{RUN_FOR[OTHER[cls]]}_on_{SETS[cls]}"] = round(secs, 1)
    for sp in a.splits:
        d = OUT / sp
        d.mkdir(parents=True, exist_ok=True)
        coco = dict(info=dict(description="UFMG pools + tanks, other class pseudo-labelled by the product models"),
                    licenses=[], images=[], annotations=[],
                    categories=[dict(id=CAT[c], name=c, supercategory="breeding_site") for c in CAT])
        cnt = Counter()
        for cls in SETS:
            s = src[cls][sp]
            ims = s["images"][:a.limit] if a.limit else s["images"]
            keep = {im["id"] for im in ims}
            by_img = {}
            for an in s["annotations"]:
                if an["image_id"] in keep:
                    by_img.setdefault(an["image_id"], []).append(an)
            for im in ims:
                src_path = common.UFMG_DATA / SETS[cls] / sp / im["file_name"]
                link = d / im["file_name"]
                if not link.exists():
                    os.symlink(src_path, link)
                iid = len(coco["images"]) + 1
                coco["images"].append(dict(id=iid, file_name=im["file_name"], width=im["width"],
                                           height=im["height"], labelled=cls))
                cnt[f"tiles_from_{SETS[cls]}"] += 1
                for an in by_img.get(im["id"], []):
                    coco["annotations"].append(dict(id=len(coco["annotations"]) + 1, image_id=iid,
                                                    category_id=CAT[cls], bbox=an["bbox"], area=an["area"],
                                                    iscrowd=0, pseudo=False))
                    cnt[f"gt_{cls}"] += 1
                for x, y, w, h, sc in pl[cls].get(src_path, []):
                    if min(w, h) < 2:
                        continue
                    coco["annotations"].append(dict(id=len(coco["annotations"]) + 1, image_id=iid,
                                                    category_id=CAT[OTHER[cls]],
                                                    bbox=[round(v, 1) for v in (x, y, w, h)], area=round(w * h, 1),
                                                    iscrowd=0, pseudo=True, score=round(sc, 3)))
                    cnt[f"pseudo_{OTHER[cls]}_on_{SETS[cls]}"] += 1
        (d / "_annotations.coco.json").write_text(json.dumps(coco))
        stats["counts"][sp] = dict(cnt)
        print(sp, dict(cnt), flush=True)
    meta = json.loads((common.UFMG_DATA / "pools028" / "detector_meta.json").read_text())
    meta.update(classes=["pool", "water_tank"], sources=["bh_ufmg pools028", "bh_ufmg tanks028", "pseudo-labels"],
                counts=stats["counts"], pseudo_threshold=a.threshold,
                median_short_side_px={"pool": 19.3, "water_tank": 7.5})
    (OUT / "detector_meta.json").write_text(json.dumps(meta, indent=1))
    (OUT / "stats.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
