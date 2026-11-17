"""Tile labelled imagery to the scanner's grid and fine-tune an RF-DETR detector (pool, water_tank).

Read README.md first.

Two steps:

  prepare  Resample each source image to the target pixel size (default 0.28 m/px, the scanner's Esri zoom 19
           grid), cut it into square tiles, convert the labels to boxes, and write a COCO dataset in the layout
           RF-DETR reads (train/ valid/ test/, each with _annotations.coco.json). The split is by source image
           (or by --group-regex, e.g. neighbourhood), never by tile, so overlapping tiles of one image never
           land in both train and test.

  fit      Fine-tune RF-DETR (Apache 2.0 sizes only) on a prepared dataset.

Sources for prepare (repeatable, mix freely):
  --ufmg ROOT:CLASS:MPP   UFMG BH-Pools / BH-WaterTanks layout, as read by the authors' notebook: ROOT/images/
                          and ROOT/annotation_color/ (one colour per object instance). CLASS is pool or
                          water_tank. MPP is the source ground resolution in m/px; the dataset does not state it
                          (README.md), so measure it before trusting any run.
  --bh-ufmg DIR:CLASS     The converted eval folder scanner/eval/bh_ufmg (build.py there): images already
                          resampled to 0.28 m/px, boxes from objects.csv, and its train/test split kept as is
                          (test images stay test; valid is drawn from its train images). Use this for UFMG: the
                          raw zip has no split and a region layout read_ufmg() does not walk.
  --coco JSON:IMGDIR:MPP  Any COCO detection file (e.g. a CVAT or Roboflow export of our own labels on municipal
                          orthophotos). Category names are mapped with --map NAME=CLASS; names equal to a class
                          map to it; others are dropped.

Run (from the repo root):
  .venv/bin/python -I scanner/detector/train.py prepare \
      --ufmg DATA/BH-WaterTanks:water_tank:0.10 --out scanner/detector/data/tanks028
  .venv/bin/python -I scanner/detector/train.py fit --data scanner/detector/data/tanks028 \
      --model small --epochs 40 --batch 4 --accum 4 --out scanner/detector/runs/tanks028
"""
import argparse
import csv
import datetime as dt
import json
import os
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage

HERE = Path(__file__).resolve().parent
CLASSES = ["pool", "water_tank"]
IMG_EXT = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
MODELS = ["nano", "small", "medium", "large"]  # Apache 2.0. Never the rfdetr[plus] sizes (PML 1.0).


# ---------- readers: each yields dict(path, mpp, group, objects=[dict(cls, box=[x0, y0, x1, y1])]) ----------

def _split_spec(spec, n, what):
    parts = spec.rsplit(":", n - 1)
    if len(parts) != n:
        sys.exit(f"{what} expects {n} colon-separated fields, got {spec!r}")
    return parts


def instances_from_mask(path, cls, min_px=4):
    """Boxes from a colour (or indexed) instance mask: one box per colour, split if a colour is reused for
    separate blobs (a class-colour mask instead of an instance mask)."""
    m = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if m is None:
        raise ValueError(f"cannot read mask {path}")
    if m.ndim == 3:
        m = m[..., :3].astype(np.int32)
        ids = (m[..., 0] << 16) | (m[..., 1] << 8) | m[..., 2]
    else:
        ids = m.astype(np.int32)
    vals, inv = np.unique(ids, return_inverse=True)
    inv = inv.reshape(ids.shape)
    out = []
    for k, sl in enumerate(ndimage.find_objects(inv + 1), start=0):
        if sl is None or vals[k] == 0:
            continue
        sub = (inv[sl] == k).astype(np.uint8)
        n, _, st, _ = cv2.connectedComponentsWithStats(sub, connectivity=8)
        for i in range(1, n):
            x, y, w, h, a = st[i]
            if a < min_px:
                continue
            x0, y0 = sl[1].start + x, sl[0].start + y
            out.append(dict(cls=cls, box=[x0, y0, x0 + w, y0 + h]))
    return out


def read_ufmg(spec):
    root, cls, mpp = _split_spec(spec, 3, "--ufmg")
    root, mpp = Path(root), float(mpp)
    if cls not in CLASSES:
        sys.exit(f"--ufmg class must be one of {CLASSES}, got {cls!r}")
    img_dir, mask_dir = root / "images", root / "annotation_color"
    if not (img_dir.is_dir() and mask_dir.is_dir()):
        sys.exit(f"{root}: expected images/ and annotation_color/ (the authors' notebook layout). "
                 "Look at the unzipped folder and adapt read_ufmg().")
    masks = {p.stem: p for p in mask_dir.iterdir() if p.suffix.lower() in IMG_EXT}
    for p in sorted(q for q in img_dir.iterdir() if q.suffix.lower() in IMG_EXT):
        m = masks.get(p.stem)
        if m is None:
            print(f"  no mask for {p.name}, skipped", file=sys.stderr)
            continue
        # The two UFMG sets each label one class only: an image from BH-WaterTanks has unlabelled pools.
        yield dict(path=p, mpp=mpp, group=p.stem, objects=instances_from_mask(m, cls), labelled={cls})


def read_bh_ufmg(spec):
    d, cls = _split_spec(spec, 2, "--bh-ufmg")
    d = Path(d)
    if cls not in CLASSES:
        sys.exit(f"--bh-ufmg class must be one of {CLASSES}, got {cls!r}")
    meta = json.loads((d / "build_meta.json").read_text())
    mpp = float(meta["target_mpp"])
    boxes, split = defaultdict(list), {}
    with open(d / "objects.csv") as f:
        for r in csv.DictReader(f):
            if r["class"] == cls:
                boxes[r["image"]].append(dict(cls=cls, box=[float(r[k]) for k in ("x0", "y0", "x1", "y1")]))
    with open(d / "tiles.csv") as f:  # every image, including any without objects
        for r in csv.DictReader(f):
            if r[{"pool": "n_pools", "water_tank": "n_water_tanks"}[cls]] != "":  # images that label cls
                split[r["image"]] = r["split"]
    for im in sorted(split):
        yield dict(path=d / "images" / "resampled" / f"{im}.jpg", mpp=mpp, group=im, objects=boxes[im],
                   labelled={cls}, split=split[im])


def read_coco(spec, name_map):
    jpath, img_dir, mpp = _split_spec(spec, 3, "--coco")
    d = json.loads(Path(jpath).read_text())
    cat = {}
    for c in d["categories"]:
        k = name_map.get(c["name"], c["name"])
        if k in CLASSES:
            cat[c["id"]] = k
    if not cat:
        sys.exit(f"{jpath}: no category maps to {CLASSES}; use --map NAME=CLASS")
    by_img = defaultdict(list)
    for a in d["annotations"]:
        if a["category_id"] in cat and not a.get("iscrowd"):
            x, y, w, h = a["bbox"]
            by_img[a["image_id"]].append(dict(cls=cat[a["category_id"]], box=[x, y, x + w, y + h]))
    for im in d["images"]:
        p = Path(img_dir) / im["file_name"]
        yield dict(path=p, mpp=float(mpp), group=p.stem, objects=by_img.get(im["id"], []),
                   labelled=set(cat.values()))


# ---------- tiling ----------

def starts(n, tile, step):
    if n <= tile:
        return [0]
    s = list(range(0, n - tile + 1, step))
    if s[-1] != n - tile:
        s.append(n - tile)
    return s


def tiles_for(rec, target_mpp, tile, overlap, keep_empty, min_px, rng):
    im = cv2.imread(str(rec["path"]))
    if im is None:
        print(f"  cannot read {rec['path']}, skipped", file=sys.stderr)
        return
    s = rec["mpp"] / target_mpp
    if abs(s - 1) > 0.02:
        im = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    H, W = im.shape[:2]
    boxes = np.array([o["box"] for o in rec["objects"]], float).reshape(-1, 4) * s
    names = [o["cls"] for o in rec["objects"]]
    step = tile - overlap
    for y0 in starts(H, tile, step):
        for x0 in starts(W, tile, step):
            crop = im[y0:y0 + tile, x0:x0 + tile]
            if crop.shape[:2] != (tile, tile):
                crop = cv2.copyMakeBorder(crop, 0, tile - crop.shape[0], 0, tile - crop.shape[1],
                                          cv2.BORDER_CONSTANT, value=0)
            anns = []
            for (bx0, by0, bx1, by1), c in zip(boxes, names):
                cx0, cy0 = max(bx0, x0), max(by0, y0)
                cx1, cy1 = min(bx1, x0 + tile, W), min(by1, y0 + tile, H)
                if cx1 <= cx0 or cy1 <= cy0:
                    continue
                full = (bx1 - bx0) * (by1 - by0)
                if (cx1 - cx0) * (cy1 - cy0) < 0.5 * full:  # mostly outside: the neighbouring tile has it
                    continue
                if min(cx1 - cx0, cy1 - cy0) < min_px:
                    continue
                anns.append((c, [cx0 - x0, cy0 - y0, cx1 - cx0, cy1 - cy0]))
            if not anns and rng.random() > keep_empty:
                continue
            yield crop, anns, x0, y0


def split_groups(groups, valid, test, rng):
    g = sorted(groups)
    rng.shuffle(g)
    n = len(g)
    nt = max(1, round(n * test)) if n >= 3 else 0
    nv = max(1, round(n * valid)) if n >= 2 else 0  # RF-DETR needs a non-empty valid split
    if n < 3:
        print(f"  only {n} groups: no test split; numbers from valid are optimistic", file=sys.stderr)
    return {k: ("test" if i < nt else "valid" if i < nt + nv else "train") for i, k in enumerate(g)}


def prepare(a):
    name_map = dict(m.split("=", 1) for m in a.map)
    recs = []
    for spec in a.ufmg:
        recs += list(read_ufmg(spec))
    for spec in a.bh_ufmg:
        recs += list(read_bh_ufmg(spec))
    for spec in a.coco:
        recs += list(read_coco(spec, name_map))
    if not recs:
        sys.exit("no input: pass --ufmg, --bh-ufmg and/or --coco")
    if a.tile % 32:
        sys.exit("--tile must be a multiple of 32 (RF-DETR detection block size)")
    labelled = set().union(*(r["labelled"] for r in recs))
    partial = [r for r in recs if r["labelled"] != labelled]
    if partial and not a.allow_partial:
        sys.exit(f"{len(partial)} images label only some of {sorted(labelled)} (e.g. the two UFMG sets). "
                 "Training one model on them teaches it that the unlabelled class is background. "
                 "Prepare one dataset per class (README.md), or pass --allow-partial if you know why.")
    rx = re.compile(a.group_regex) if a.group_regex else None
    for r in recs:
        if rx:
            m = rx.search(r["path"].stem)
            r["group"] = m.group(1 if m.groups() else 0) if m else r["path"].stem
    rng = random.Random(a.seed)
    free = {r["group"] for r in recs if "split" not in r}
    split = split_groups(free, a.valid, a.test, rng) if free else {}
    fixed_train = sorted({r["group"] for r in recs if r.get("split") == "train"})
    rng.shuffle(fixed_train)
    nv = max(1, round(len(fixed_train) * a.valid)) if fixed_train else 0
    split.update({g: ("valid" if i < nv else "train") for i, g in enumerate(fixed_train)})
    split.update({r["group"]: "test" for r in recs if r.get("split") == "test"})
    classes = [c for c in CLASSES if c in labelled]
    cat_id = {c: i + 1 for i, c in enumerate(classes)}
    out = Path(a.out)
    coco = {s: dict(info=dict(description="radar-dengue detector tiles"), licenses=[], images=[], annotations=[],
                    categories=[dict(id=cat_id[c], name=c, supercategory="breeding_site") for c in classes])
            for s in ("train", "valid", "test")}
    counts = defaultdict(Counter)
    sides = defaultdict(list)
    for r in recs:
        sp = split[r["group"]]
        (out / sp).mkdir(parents=True, exist_ok=True)
        for crop, anns, x0, y0 in tiles_for(r, a.target_mpp, a.tile, a.overlap, a.keep_empty, a.min_px, rng):
            fn = f"{r['path'].stem}_{x0}_{y0}.jpg"
            cv2.imwrite(str(out / sp / fn), crop, [cv2.IMWRITE_JPEG_QUALITY, 95])
            iid = len(coco[sp]["images"]) + 1
            coco[sp]["images"].append(dict(id=iid, file_name=fn, width=a.tile, height=a.tile))
            counts[sp]["tiles"] += 1
            for c, (x, y, w, h) in anns:
                coco[sp]["annotations"].append(dict(id=len(coco[sp]["annotations"]) + 1, image_id=iid,
                                                    category_id=cat_id[c], bbox=[round(v, 1) for v in (x, y, w, h)],
                                                    area=round(w * h, 1), iscrowd=0))
                counts[sp][c] += 1
                sides[c].append(min(w, h))
    for sp, d in coco.items():
        (out / sp).mkdir(parents=True, exist_ok=True)
        (out / sp / "_annotations.coco.json").write_text(json.dumps(d))
    meta = dict(target_mpp=a.target_mpp, tile=a.tile, overlap=a.overlap, classes=classes,
                sources=[Path(s.split(":")[0]).name for s in a.ufmg + a.bh_ufmg + a.coco], seed=a.seed,
                group_regex=a.group_regex, counts={k: dict(v) for k, v in counts.items()},
                median_short_side_px={c: float(np.median(v)) for c, v in sides.items()},
                created=dt.date.today().isoformat())
    (out / "detector_meta.json").write_text(json.dumps(meta, indent=1))
    for sp in ("train", "valid", "test"):
        print(f"{sp:5s} {dict(counts[sp])}")
    for c, v in sides.items():
        print(f"{c}: median short side {np.median(v):.1f} px at {a.target_mpp} m/px "
              f"({np.mean(np.array(v) < 6):.0%} under 6 px)")


# ---------- training ----------

def fit(a):
    data = Path(a.data)
    meta = json.loads((data / "detector_meta.json").read_text())
    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")  # CPU fallback for ops MPS lacks
    import rfdetr  # heavy import, only for fit

    cls = {"nano": rfdetr.RFDETRNano, "small": rfdetr.RFDETRSmall,
           "medium": rfdetr.RFDETRMedium, "large": rfdetr.RFDETRLarge}[a.model]
    model = cls(resolution=meta["tile"])  # tiles are already at the model's input size: no resize
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    kw = dict(dataset_dir=str(data), epochs=a.epochs, batch_size=a.batch, grad_accum_steps=a.accum,
              lr=a.lr, output_dir=str(out), run_test=True, progress_bar="tqdm", num_workers=a.workers,
              # multi-scale upsamples every batch past the tile size: on a 16 GB Mac it swapped at batch 4
              multi_scale="per-batch" if a.multi_scale else "off", expanded_scales=a.multi_scale)
    if a.device:
        kw["device"] = a.device
    started = dt.datetime.now()
    model.train(**kw)
    meta.update(model=a.model, checkpoint="checkpoint_best_total.pth", epochs=a.epochs, batch=a.batch,
                multi_scale=a.multi_scale,
                accum=a.accum, lr=a.lr, rfdetr_version=getattr(rfdetr, "__version__", None),
                train_minutes=round((dt.datetime.now() - started).total_seconds() / 60, 1))
    (out / "detector_meta.json").write_text(json.dumps(meta, indent=1))  # infer.py reads this
    print(f"done in {meta['train_minutes']} min; weights in {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--ufmg", action="append", default=[], metavar="ROOT:CLASS:MPP")
    p.add_argument("--bh-ufmg", action="append", default=[], metavar="DIR:CLASS")
    p.add_argument("--coco", action="append", default=[], metavar="JSON:IMGDIR:MPP")
    p.add_argument("--map", action="append", default=[], metavar="NAME=CLASS")
    p.add_argument("--out", required=True)
    p.add_argument("--target-mpp", type=float, default=0.28,
                   help="0.28 = Esri zoom 19 in Brazil (the scanner). 0.14 trains on 2x upsampled detail.")
    p.add_argument("--tile", type=int, default=512)
    p.add_argument("--overlap", type=int, default=64)
    p.add_argument("--keep-empty", type=float, default=0.2, help="share of tiles without objects to keep")
    p.add_argument("--min-px", type=float, default=2, help="drop boxes thinner than this after resampling")
    p.add_argument("--group-regex", help="split by this group of the file stem (e.g. neighbourhood prefix)")
    p.add_argument("--valid", type=float, default=0.15)
    p.add_argument("--test", type=float, default=0.15)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--allow-partial", action="store_true")
    f = sub.add_parser("fit")
    f.add_argument("--data", required=True)
    f.add_argument("--out", required=True)
    f.add_argument("--model", choices=MODELS, default="small")
    f.add_argument("--epochs", type=int, default=40)
    f.add_argument("--batch", type=int, default=4, help="an integer: batch_size='auto' needs CUDA")
    f.add_argument("--accum", type=int, default=4)
    f.add_argument("--lr", type=float, default=1e-4)
    f.add_argument("--multi-scale", action="store_true", help="RF-DETR's multi-scale training (memory heavy)")
    f.add_argument("--workers", type=int, default=2)
    f.add_argument("--device", choices=["mps", "cpu", "cuda"], help="default: RF-DETR picks (GPU, MPS, CPU)")
    a = ap.parse_args()
    prepare(a) if a.cmd == "prepare" else fit(a)


if __name__ == "__main__":
    main()
