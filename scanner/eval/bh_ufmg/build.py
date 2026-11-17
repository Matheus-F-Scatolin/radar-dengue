"""UFMG BH-Pools / BH-WaterTanks in the eval-set format, resampled to the scanner's pixel size.

Google Earth exports, no dataset licence; free use for this project by the owner's decision of 17 Nov 2026.
Images and crops stay in images/ (gitignored). Read README.md and ../SPEC.md first.

    .venv/bin/python -I scanner/eval/bh_ufmg/build.py ROOT --native-mpp 0.10 [--target-mpp 0.28]
        [--test-share 0.2] [--sheets 40]

ROOT is the extracted dataset (untrusted data: pass the path, never run anything from inside it). Every
folder under it that holds images/ and annotation_color/ (any case) is one set, e.g.
BH-DATASET/BH-WATERTANKS/REGION_1; the class comes from its path (pool, piscina -> pool; tank, caixa ->
water_tank). The split comes from a path part named train or test if there is one; BH-DATASET.zip has none
(UFMG did not publish theirs), so a seeded --test-share of each set's images goes to test. Images without a
mask are skipped and listed in build_meta.json.

Writes, next to this file: tiles.csv, candidates.csv (common.TILE_COLS / CANDIDATE_COLS plus split, image,
px, py), objects.csv, build_meta.json; images/resampled/*.jpg; with --sheets N, images/calib/ with 2x2 sheets
of N seeded test-split tank tiles (IDs only, no annotations) for the silver-label calibration.

The images are not georeferenced, so lat and lon are empty; px, py (resampled pixels) locate each row.
"""
import argparse
import json
import random
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True

import cv2
import numpy as np
from scipy import ndimage

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import common  # noqa: E402

CITY, SOURCE, LABELER = "bh_ufmg", "ufmg-google-earth", "ufmg-human"
TILE_M, SEED = 30, 2026
EXTRA = ["split", "image", "px", "py"]
OBJ_COLS = ["id", "image", "neighbourhood", "split", "class", "x0", "y0", "x1", "y1", "w_px", "h_px",
            "side_px", "cx", "cy"]
IMG_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}


def class_of(path):
    """Deepest path part that names one class only (UFMG's notebooks use piscinacaixadaguacolors/wtanks/...)."""
    for part in reversed(Path(path).parts):
        s = part.lower()
        pool, tank = "pool" in s or "piscina" in s, "tank" in s or "caixa" in s
        if pool != tank:
            return "pool" if pool else "water_tank"
    return None


def split_of(path):
    parts = [p.lower() for p in Path(path).parts]
    for k in ("train", "test"):
        if k in parts:
            return k
    return None


def child(d, name):
    """Subfolder of d named `name`, ignoring case (the zip uses IMAGES/, ANNOTATION_COLOR/)."""
    for c in d.iterdir():
        if c.is_dir() and c.name.lower() == name:
            return c
    return None


def find_sets(root):
    sets = []
    for d in sorted({p.parent for p in Path(root).rglob("*") if p.is_dir() and p.name.lower() == "images"}):
        if child(d, "annotation_color"):
            cls = class_of(d.relative_to(root))
            if cls is None:
                sys.exit(f"{d}: cannot tell pool or tank from the path; rename or extend class_of()")
            sets.append((d, cls, split_of(d.relative_to(root))))
    return sets


def pairs(d):
    """(image, mask) for every image that has a mask; images without one are listed apart."""
    ims = sorted(p for p in child(d, "images").iterdir() if p.suffix.lower() in IMG_EXT)
    by_stem = {p.stem: p for p in child(d, "annotation_color").iterdir() if p.suffix.lower() in IMG_EXT}
    return [(p, by_stem[p.stem]) for p in ims if p.stem in by_stem], [p.stem for p in ims if p.stem not in by_stem]


def seeded_split(stems, test_share, seed):
    """UFMG did not publish its split: a seeded test_share of each region's images go to test."""
    stems = sorted(stems, key=lambda x: (len(x), x))
    k = max(1, round(len(stems) * test_share))
    test = set(random.Random(seed).sample(stems, k))
    return {st: "test" if st in test else "train" for st in stems}


def instances(mask_path, min_px=4):
    """Instance id map (0 = background) and boxes [x0, y0, x1, y1] (exclusive) at native resolution.
    UFMG's ANNOTATION_COLOR is an 8-bit instance index (0 = background); a reused value is split into blobs."""
    m = cv2.imread(str(mask_path), cv2.IMREAD_UNCHANGED)
    if m is None:
        raise ValueError(f"cannot read {mask_path}")
    if m.ndim == 3:
        m = m[..., :3].astype(np.int32)
        ids = (m[..., 0] << 16) | (m[..., 1] << 8) | m[..., 2]
    else:
        ids = m.astype(np.int32)
    vals, inv = np.unique(ids, return_inverse=True)
    inv = inv.reshape(ids.shape) + 1  # 1..len(vals), so find_objects sees every value
    lab = np.zeros(ids.shape, np.int32)
    boxes = []
    for vi, sl in enumerate(ndimage.find_objects(inv)):
        if sl is None or vals[vi] == 0:
            continue
        n, cc, st, _ = cv2.connectedComponentsWithStats((inv[sl] == vi + 1).astype(np.uint8), connectivity=8)
        for i in range(1, n):
            x, y, w, h, a = st[i]
            if a < min_px:
                continue
            boxes.append([sl[1].start + x, sl[0].start + y, sl[1].start + x + w, sl[0].start + y + h])
            lab[sl][cc == i] = len(boxes)
    return lab, boxes


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root")
    ap.add_argument("--native-mpp", type=float, required=True, help="measured m/px of the UFMG images")
    ap.add_argument("--target-mpp", type=float, default=0.28)
    ap.add_argument("--test-share", type=float, default=0.2, help="seeded split when the data has none")
    ap.add_argument("--sheets", type=int, default=0)
    a = ap.parse_args()
    root = Path(a.root).resolve()
    sets = find_sets(root)
    if not sets:
        sys.exit(f"no images/ + annotation_color/ folders under {root}")
    if any(sp for _, _, sp in sets):
        sets = [x for x in sets if x[2]]  # prefer UFMG's split crops when present
    unannotated, split_source = [], "folders" if any(sp for _, _, sp in sets) else f"seeded {a.test_share} per region"
    s = a.native_mpp / a.target_mpp
    half = int(round(TILE_M / a.target_mpp / 2))
    out_img = HERE / "images" / "resampled"
    out_img.mkdir(parents=True, exist_ok=True)
    win = dict(ox=0, oy=0, z=19, mpp=a.target_mpp)  # not georeferenced: detect() gets a dummy origin
    tiles, cands, objs, seen = [], [], [], set()
    for si, (d, cls, set_split) in enumerate(sets):
        prs, missing = pairs(d)
        unannotated += [f"{d.relative_to(root)}/{m}" for m in missing]
        splits = seeded_split([ip.stem for ip, _ in prs], a.test_share, SEED + si) if not set_split else {}
        nb = d.name.lower()
        for ip, mp in prs:
            split = set_split or splits[ip.stem]
            img = cv2.imread(str(ip), cv2.IMREAD_COLOR)
            lab, boxes = instances(mp)
            if img is None or img.shape[:2] != lab.shape:
                sys.exit(f"{ip}: unreadable or size differs from its mask")
            stem = f"{'p' if cls == 'pool' else 't'}-{nb}-{ip.stem}"
            if stem in seen:
                sys.exit(f"duplicate image name {stem}")
            seen.add(stem)
            im = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
            labr = cv2.resize(lab, (im.shape[1], im.shape[0]), interpolation=cv2.INTER_NEAREST)
            cv2.imwrite(str(out_img / f"{stem}.jpg"), im, [cv2.IMWRITE_JPEG_QUALITY, 95])
            base = dict(city=CITY, neighbourhood=nb, source=SOURCE, z="", mpp=a.target_mpp, lat="", lon="",
                        labeler=LABELER, split=split, image=stem)
            cnt = "n_pools" if cls == "pool" else "n_water_tanks"
            ob = []
            for j, (x0, y0, x1, y1) in enumerate(boxes, 1):
                b = [round(x0 * s, 1), round(y0 * s, 1), round(x1 * s, 1), round(y1 * s, 1)]
                w, h = b[2] - b[0], b[3] - b[1]
                ob.append(dict(id=f"{CITY}-{stem}-o{j:04d}", image=stem, neighbourhood=nb, split=split,
                               **{"class": cls}, x0=b[0], y0=b[1], x1=b[2], y1=b[3], w_px=round(w, 1),
                               h_px=round(h, 1), side_px=round(min(w, h), 1),
                               cx=round((b[0] + b[2]) / 2, 1), cy=round((b[1] + b[3]) / 2, 1)))
            objs += ob
            # 30 m tiles on a grid centred in the image; an object counts in the tile holding its box centre
            H, W = im.shape[:2]
            nx, ny = W // (2 * half), H // (2 * half)
            mx, my = (W - nx * 2 * half) // 2, (H - ny * 2 * half) // 2
            k = 0
            for ty in range(ny):
                for tx in range(nx):
                    k += 1
                    cx, cy = mx + (2 * tx + 1) * half, my + (2 * ty + 1) * half
                    n = sum(1 for o in ob if abs(o["cx"] - cx) < half and abs(o["cy"] - cy) < half)
                    t = dict(base, id=f"{CITY}-{stem}-t{k:03d}", size_m=TILE_M, n_pools="", n_water_tanks="",
                             n_open_tanks="", n_tarps="", other_water="", image_ok="yes", confidence="high",
                             note="", px=cx, py=cy)
                    t[cnt] = n
                    tiles.append(t)
            # colour-detector hits, labelled from the annotation under (or within 2 px of) the hit
            dil = cv2.dilate((labr > 0).astype(np.uint8), np.ones((5, 5), np.uint8))
            for j, o in enumerate(common.candidates(im, win), 1):
                px, py = int(o["px"]), int(o["py"])
                hit = 0 <= py < H and 0 <= px < W and dil[py, px] > 0
                cands.append(dict(base, id=f"{CITY}-{stem}-c{j:03d}", det_kind=o["kind"], area_m2=o["area_m2"],
                                  b_r=o.get("b_r", ""), v_mean=o.get("v_mean", ""),
                                  passes_filter=o["passes_filter"], label=cls if hit else "",
                                  tank_open="na" if cls == "pool" and hit else "",
                                  confidence="high" if hit else "",
                                  note="" if hit else f"not a {cls}; other class not annotated",
                                  px=px, py=py))
        print(f"{d.relative_to(root)}: {cls}, {len(prs)} annotated images, {len(missing)} without a mask")

    common.write_csv(HERE / "tiles.csv", tiles, common.TILE_COLS + EXTRA)
    common.write_csv(HERE / "candidates.csv", cands, common.CANDIDATE_COLS + EXTRA)
    common.write_csv(HERE / "objects.csv", objs, OBJ_COLS)
    sides = {c: np.array([o["side_px"] for o in objs if o["class"] == c]) for c in ("pool", "water_tank")}
    meta = dict(native_mpp=a.native_mpp, target_mpp=a.target_mpp, scale=round(s, 4), tile_m=TILE_M,
                sets=[dict(path=str(d.relative_to(root)), cls=c) for d, c, _ in sets], split_source=split_source,
                split_seed=SEED, unannotated_images_skipped=unannotated,
                counts=dict(images=len(seen), tiles=len(tiles), candidates=len(cands), objects=len(objs)),
                object_side_px={c: dict(n=int(v.size), median=round(float(np.median(v)), 1) if v.size else None,
                                        share_under_6=round(float((v < 6).mean()), 3) if v.size else None)
                                for c, v in sides.items()},
                created=time.strftime("%Y-%m-%d"))
    (HERE / "build_meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta["counts"]), json.dumps(meta["object_side_px"]))

    if a.sheets:  # blind calibration: test-split tank tiles, IDs only
        pool = [t for t in tiles if t["split"] == "test" and t["n_water_tanks"] != ""]
        pick = random.Random(SEED).sample(pool, min(a.sheets, len(pool)))
        cal = HERE / "images" / "calib"
        cal.mkdir(parents=True, exist_ok=True)
        crops = []
        for t in pick:
            im = cv2.imread(str(out_img / f"{t['image']}.jpg"))
            crops.append(common.crop(im, t["px"], t["py"], TILE_M, a.target_mpp, out_px=420, mark=False))
        ids = [t["id"] for t in pick]
        for i in range(0, len(crops), 4):
            common.sheet(crops[i:i + 4], ids[i:i + 4], cols=2, path=cal / f"calib_{i // 4 + 1:02d}.jpg")
        (cal / "ids.txt").write_text("\n".join(ids) + "\n")
        print(f"{len(pick)} calibration tiles in {cal}")


if __name__ == "__main__":
    main()
