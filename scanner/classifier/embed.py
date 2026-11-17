"""Embed every eval-set candidate crop with a frozen backbone and cache the vectors.

For each city folder in scanner/eval/ with a candidates.csv, rebuild each neighbourhood window from the
city's own local cache (never fetches: the network budget is 0), crop 24 m around each candidate with
common.crop(mark=False), and embed it. Vectors go to scanner/classifier/cache/<backbone>.npz (gitignored),
keyed by candidate id and position; keys already cached are skipped.

Backbones (frozen, no fine-tuning):
  dinov2      timm vit_base_patch14_dinov2.lvd142m (Meta DINOv2 ViT-B/14), Apache-2.0, CLS token, 224 px
  remoteclip  open_clip ViT-B-32 with RemoteCLIP weights (HF chendelong/RemoteCLIP), Apache-2.0, image tower

    .venv/bin/python scanner/classifier/embed.py [--backbone dinov2 remoteclip] [--cities bh rio ...]
"""
import argparse
import csv
import importlib.util
import sys
from pathlib import Path

import cv2
import numpy as np
import torch

HERE = Path(__file__).resolve().parent
EVAL = HERE.parent / "eval"
CACHE = HERE / "cache"
sys.path.insert(0, str(EVAL))
import common as C  # noqa: E402
import scan  # noqa: E402

CROP_M = 24
R_M = 250  # every city builds 250 m half-side windows (SPEC.md)


def load_build(city):
    spec = importlib.util.spec_from_file_location(f"build_{city}", EVAL / city / "build.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def window_image(city, b, nb, z):
    """(win, image) for one neighbourhood, from local caches only. A zero-request Budget makes any
    attempt to fetch raise instead of touching the network."""
    no_net = C.Budget(cap=0, sleep=0)
    if city == "bh":
        block, bx, by, _ = b.NBHDS[nb]
        lat, lon = b.centre(block, bx, by)
        win = C.window(lat, lon, R_M, z)
        im, cov = C.esri_cached_mosaic(win)
        return win, im
    nbhds = getattr(b, "NBHDS", None) or getattr(b, "NBHD")
    v = nbhds[nb]
    lat, lon = (v[1], v[2]) if isinstance(v[0], str) else (v[0], v[1])  # rio: (name, lat, lon, why)
    win = C.window(lat, lon, R_M, z)
    try:
        if city == "rio":
            im = b.fetch(win, no_net)
        elif city == "recife":
            im = b.fetch(win, no_net)[0]
        elif city == "df":
            im = b.export_mosaic(win, no_net)
        elif city == "sp":
            im = C.wms_mosaic(b.WMS, b.LAYER, win, no_net, b.IMG / "cache")
        else:
            raise RuntimeError("no cache adapter")
    except RuntimeError:
        # fall back to a saved full-resolution mosaic, if the city wrote one
        for name in (f"mosaic_{nb}.jpg", f"{nb}_mosaic.jpg"):
            p = EVAL / city / "images" / name
            if p.exists():
                im = cv2.imread(str(p))
                break
        else:
            raise
    if im.shape[:2] != (win["h"], win["w"]):
        raise RuntimeError(f"{city}/{nb}: image {im.shape[:2]} does not match window {win['h']}x{win['w']}")
    return win, im


UFMG = "bh_ufmg"
UFMG_TANK_OBJECTS = 300  # seeded sample of annotated tanks per split, crops centred on the box (not detector hits)


def ufmg_rows():
    """UFMG BH-Pools/BH-WaterTanks (scanner/eval/bh_ufmg, gold labels, Google Earth imagery, not georeferenced):
    the labelled colour-detector hits of both splits, plus a seeded sample of annotated water-tank boxes per
    split (`kind` = 'object'). Unlabelled hits are skipped: each image annotates one class only."""
    d = EVAL / UFMG
    rows = []
    for r in csv.DictReader(open(d / "candidates.csv")):
        if r["label"]:
            rows.append(dict(r, kind="hit"))
    objs = [o for o in csv.DictReader(open(d / "objects.csv")) if o["class"] == "water_tank"]
    rng = np.random.default_rng(2026)
    for split in ("train", "test"):
        s = [o for o in objs if o["split"] == split]
        for i in sorted(rng.choice(len(s), min(UFMG_TANK_OBJECTS, len(s)), replace=False)):
            o = s[i]
            rows.append(dict(id=o["id"], city=UFMG, image=o["image"], split=split, label="water_tank",
                             px=o["cx"], py=o["cy"], mpp="0.28", lat="", lon="", kind="object"))
    return rows


def ufmg_crops():
    ims = {}
    for r in ufmg_rows():
        if r["image"] not in ims:
            ims = {r["image"]: cv2.imread(str(EVAL / UFMG / "images" / "resampled" / f"{r['image']}.jpg"))}
        c = C.crop(ims[r["image"]], int(round(float(r["px"]))), int(round(float(r["py"]))), CROP_M,
                   float(r["mpp"]), out_px=224, mark=False)
        yield r, cv2.cvtColor(c, cv2.COLOR_BGR2RGB)


def crops(cities):
    """Yield (row, crop_rgb) for every candidate in the given cities."""
    for city in cities:
        if city == UFMG:
            yield from ufmg_crops()
            continue
        f = EVAL / city / "candidates.csv"
        if not f.exists():
            print(f"{city}: no candidates.csv yet, skipped")
            continue
        rows = list(csv.DictReader(open(f)))
        b = load_build(city)
        groups = {}
        for r in rows:
            groups.setdefault((r["neighbourhood"], int(r["z"])), []).append(r)
        for (nb, z), rs in groups.items():
            win, im = window_image(city, b, nb, z)
            for r in rs:
                gx, gy = scan.global_px(float(r["lat"]), float(r["lon"]), z)
                px, py = int(round(gx - win["ox"])), int(round(gy - win["oy"]))
                c = C.crop(im, px, py, CROP_M, win["mpp"], out_px=224, mark=False)
                yield r, cv2.cvtColor(c, cv2.COLOR_BGR2RGB)


def key(r):
    """Cache key: id plus position, so a city that rebuilds its candidates gets fresh vectors. UFMG rows are
    not georeferenced: image pixels instead."""
    if not r.get("lat") and r.get("image"):
        return f"{r['id']}@{r['image']},{r['px']},{r['py']}"
    return f"{r['id']}@{r['lat']},{r['lon']}"


def device():
    return "mps" if torch.backends.mps.is_available() else "cpu"


def backbone(name):
    """(model, preprocess(list of HxWx3 uint8 RGB) -> tensor)."""
    dev = device()
    if name == "dinov2":
        import timm
        m = timm.create_model("vit_base_patch14_dinov2.lvd142m", pretrained=True, num_classes=0, img_size=224)
        mean, std = m.pretrained_cfg["mean"], m.pretrained_cfg["std"]
    elif name == "remoteclip":
        import open_clip
        from huggingface_hub import hf_hub_download
        ck = hf_hub_download("chendelong/RemoteCLIP", "RemoteCLIP-ViT-B-32.pt")
        m, _, _ = open_clip.create_model_and_transforms("ViT-B-32")
        m.load_state_dict(torch.load(ck, map_location="cpu"))
        mean, std = open_clip.OPENAI_DATASET_MEAN, open_clip.OPENAI_DATASET_STD
    else:
        raise ValueError(name)
    m = m.eval().to(dev)
    mean_t = torch.tensor(mean).view(1, 3, 1, 1)
    std_t = torch.tensor(std).view(1, 3, 1, 1)

    def prep(ims):
        x = torch.from_numpy(np.stack(ims)).permute(0, 3, 1, 2).float() / 255
        return ((x - mean_t) / std_t).to(dev)

    @torch.no_grad()
    def embed(ims):
        x = prep(ims)
        f = m.encode_image(x) if name == "remoteclip" else m(x)
        return f.float().cpu().numpy()

    return embed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backbone", nargs="+", default=["dinov2", "remoteclip"])
    ap.add_argument("--cities", nargs="+", default=sorted(p.name for p in EVAL.iterdir()
                                                          if (p / "build.py").exists()))
    a = ap.parse_args()
    CACHE.mkdir(exist_ok=True)
    data = list(crops(a.cities))
    print(f"{len(data)} candidate crops from {a.cities}")
    for name in a.backbone:
        p = CACHE / f"{name}.npz"
        have = dict(np.load(p, allow_pickle=False)) if p.exists() else {}
        ids, vecs = list(have.get("ids", [])), list(have.get("X", []))
        done = set(ids)
        todo = [(r, c) for r, c in data if key(r) not in done]
        if todo:
            embed = backbone(name)
            for i in range(0, len(todo), 32):
                batch = todo[i:i + 32]
                vecs.extend(embed([c for _, c in batch]))
                ids.extend(key(r) for r, _ in batch)
            np.savez(p, ids=np.array(ids), X=np.stack(vecs))
        print(f"{name}: {len(todo)} new, {len(ids)} cached -> {p.relative_to(HERE.parent.parent)}")


if __name__ == "__main__":
    main()
