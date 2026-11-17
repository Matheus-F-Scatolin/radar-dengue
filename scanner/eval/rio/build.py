"""Rio de Janeiro slice of the detector eval set (see ../SPEC.md).

Imagery: IPP / Prefeitura do Rio, Mosaico 2024 (true orthophoto, 15 cm, 1st half of 2024), CC BY 4.0,
served by the city's ArcGIS ImageServer. We ask the server for EPSG:3857 pixels on the zoom-19 window grid
(exportImage with bboxSR/imageSR 3857), in 1024 px chunks, cached in images/cache/.

Writes into images/ (gitignored): <nbhd>_overview.jpg, candidate and tile contact sheets, and
candidates_raw.csv / tiles_raw.csv (detector fields, no labels). Labels live only in ../rio/*.csv.

    .venv/bin/python scanner/eval/rio/build.py
"""
import random
import sys
import urllib.parse
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import common  # noqa: E402

CITY = "rio"
SOURCE = "IPP Mosaico_2024"
SERVICE = "https://pgeo3.rio.rj.gov.br/arcgis/rest/services/Imagens/Mosaico_2024/ImageServer/exportImage"
IMG = HERE / "images"
CACHE = IMG / "cache"
Z, R_M, SEED = 19, 250, 0

# key: (name, lat, lon, why)
NBHDS = {
    "rocinha": ("Rocinha", -22.9880, -43.2480, "large hillside favela, dense self-built houses"),
    "iraja": ("Iraja", -22.8368, -43.3242, "low-rise North Zone houses, many rooftop water tanks"),
    "barra": ("Barra da Tijuca (Jardim Oceanico)", -23.0095, -43.3115, "high-income houses with pools"),
    "copacabana": ("Copacabana", -22.9690, -43.1860, "vertical, dense apartment blocks"),
}


def fetch(win, budget, chunk=1024):
    """exportImage in EPSG:3857, aligned to the window's zoom-19 pixel grid, chunked and cached."""
    import numpy as np
    CACHE.mkdir(parents=True, exist_ok=True)
    im = np.zeros((win["h"], win["w"], 3), np.uint8)
    x0, y0, x1, y1 = win["bbox3857"]
    sx, sy = (x1 - x0) / win["w"], (y1 - y0) / win["h"]
    for py in range(0, win["h"], chunk):
        for px in range(0, win["w"], chunk):
            cw, ch = min(chunk, win["w"] - px), min(chunk, win["h"] - py)
            p = CACHE / f"mosaico2024_{win['z']}_{win['ox'] + px}_{win['oy'] + py}_{cw}x{ch}.jpg"
            if not p.exists():
                bx0, bx1 = x0 + px * sx, x0 + (px + cw) * sx
                by1, by0 = y1 - py * sy, y1 - (py + ch) * sy
                q = dict(bbox=f"{bx0},{by0},{bx1},{by1}", bboxSR=3857, imageSR=3857, size=f"{cw},{ch}",
                         format="jpg", compressionQuality=92, interpolation="RSP_BilinearInterpolation",
                         f="image")
                data, ctype = budget.get(f"{SERVICE}?{urllib.parse.urlencode(q)}")
                if not ctype.startswith("image"):
                    raise RuntimeError(f"exportImage returned {ctype}: {data[:300]!r}")
                p.write_bytes(data)
            t = cv2.imdecode(np.frombuffer(p.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
            if t is not None:
                im[py:py + ch, px:px + cw] = t[:ch, :cw]
    return im


def main(only=None):
    IMG.mkdir(exist_ok=True)
    budget = common.Budget(cap=3000, sleep=0.6)
    cand_rows, tile_rows = [], []
    for key, (name, lat, lon, _) in NBHDS.items():
        if only and key not in only:
            continue
        win = common.window(lat, lon, R_M, Z)
        im = fetch(win, budget)
        cv2.imwrite(str(IMG / f"{key}_overview.jpg"), cv2.resize(im, (900, 900), interpolation=cv2.INTER_AREA))
        base = dict(city=CITY, neighbourhood=key, source=SOURCE, z=Z, mpp=round(win["mpp"], 4))

        # candidates: every detector hit, filtered or not; seeded sample of 60 if more
        cands = common.candidates(im, win)
        n_all = len(cands)
        if n_all > 60:
            cands = random.Random(SEED).sample(cands, 60)
        crops, ids = [], []
        for i, o in enumerate(cands, 1):
            cid = f"{CITY}-{key}-c{i:03d}"
            cand_rows.append(dict(base, id=cid, lat=o["lat"], lon=o["lon"], det_kind=o["kind"],
                                  area_m2=o["area_m2"], b_r=o.get("b_r", ""), v_mean=o.get("v_mean", ""),
                                  passes_filter=o["passes_filter"]))
            crops.append(common.crop(im, o["px"], o["py"], 24, win["mpp"]))
            ids.append(cid)
        for s in range(0, len(crops), 9):
            common.sheet(crops[s:s + 9], ids[s:s + 9], cols=3, path=IMG / f"{key}_cand_{s // 9 + 1:02d}.jpg")

        # random tiles: what the detector misses
        tiles = common.random_tiles(win, 30, 30, seed=SEED, im=im)
        crops, ids = [], []
        for i, (px, py) in enumerate(tiles, 1):
            tid = f"{CITY}-{key}-t{i:03d}"
            la, lo = common.px_to_ll(win, px, py)
            tile_rows.append(dict(base, id=tid, lat=round(la, 6), lon=round(lo, 6), size_m=30))
            crops.append(common.crop(im, px, py, 30, win["mpp"], out_px=420, mark=False))
            ids.append(tid)
        for s in range(0, len(crops), 4):
            common.sheet(crops[s:s + 4], ids[s:s + 4], cols=2, path=IMG / f"{key}_tile_{s // 4 + 1:02d}.jpg")
        print(f"{key}: {n_all} detector hits, {len(cands)} kept, {len(tiles)} tiles; requests so far {budget.n}")

    common.write_csv(IMG / "candidates_raw.csv", cand_rows, common.CANDIDATE_COLS)
    common.write_csv(IMG / "tiles_raw.csv", tile_rows, common.TILE_COLS)
    print("requests used this run:", budget.n)


if __name__ == "__main__":
    main(sys.argv[1:] or None)
