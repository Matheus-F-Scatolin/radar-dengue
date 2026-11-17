"""Distrito Federal slice of the detector eval set (see ../SPEC.md).

Imagery: GDF aerial orthophoto mosaic, flight 2015 (Geoportal DF / IDE-DF, SEDUH), ArcGIS ImageServer
`Imagens/FOTO_2015`, native 0.24 m in SIRGAS 2000 / UTM 23S. Requested with exportImage in EPSG:3857
(bboxSR = imageSR = 3857) on the zoom-19 window grid, in 1024 px chunks, cached in images/cache/.

Run:  .venv/bin/python -I scanner/eval/df/build.py [--overview]
--overview fetches the windows and writes images/overview_<nbhd>.jpg only.

Writes candidates.csv and tiles.csv with empty label columns; labels already present in those files are kept
(matched by id), so a rerun does not erase them. Labels are added by hand from the contact sheets.
"""
import csv
import random
import sys
import urllib.parse
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import common  # noqa: E402

CITY = "df"
SOURCE = "gdf_foto2015"
SERVICE = "https://www.geoservicos.ide.df.gov.br/arcgis/rest/services/Imagens/FOTO_2015/ImageServer/exportImage"
IMG = HERE / "images"
CACHE = IMG / "cache"
SEED = 19
R_M = 250
CROP_M, TILE_M = 24, 30
N_CAND, N_TILES = 60, 30

# name: (lat, lon, why)
NBHDS = {
    "solnascente": (-15.8225, -48.1340, "informal settlement / dense periphery (Sol Nascente, Ceilândia)"),
    "ceilandia": (-15.8000, -48.1120, "low-rise low/middle-income houses (Ceilândia Norte)"),
    "lagosul": (-15.8600, -47.8650, "high-income houses with pools (Lago Sul)"),
    "asasul": (-15.8115, -47.8985, "vertical modernist superquadra (Asa Sul, SQS 300s)"),
}

LABEL_CAND = ["label", "tank_open", "confidence", "note", "labeler"]
LABEL_TILE = ["n_pools", "n_water_tanks", "n_open_tanks", "n_tarps", "other_water", "image_ok", "confidence",
              "note", "labeler"]


def export_mosaic(win, budget, chunk=1024):
    """ArcGIS ImageServer exportImage in EPSG:3857, aligned to the window's pixel grid, chunked and cached."""
    CACHE.mkdir(parents=True, exist_ok=True)
    im = np.zeros((win["h"], win["w"], 3), np.uint8)
    x0, y0, x1, y1 = win["bbox3857"]
    sx, sy = (x1 - x0) / win["w"], (y1 - y0) / win["h"]
    for py in range(0, win["h"], chunk):
        for px in range(0, win["w"], chunk):
            cw, ch = min(chunk, win["w"] - px), min(chunk, win["h"] - py)
            p = CACHE / f"foto2015_{win['z']}_{win['ox'] + px}_{win['oy'] + py}_{cw}x{ch}.png"
            if not p.exists():
                bx0, bx1 = x0 + px * sx, x0 + (px + cw) * sx
                by1, by0 = y1 - py * sy, y1 - (py + ch) * sy
                q = dict(bbox=f"{bx0},{by0},{bx1},{by1}", bboxSR=3857, imageSR=3857, size=f"{cw},{ch}",
                         format="png", interpolation="RSP_BilinearInterpolation", f="image")
                data, ctype = budget.get(f"{SERVICE}?{urllib.parse.urlencode(q)}")
                if not ctype.startswith("image"):
                    raise RuntimeError(f"exportImage returned {ctype}: {data[:300]!r}")
                p.write_bytes(data)
            t = cv2.imdecode(np.frombuffer(p.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
            if t is not None:
                im[py:py + ch, px:px + cw] = t[:ch, :cw]
    return im


def merge_labels(path, rows, label_cols):
    """Keep labels already written in an existing CSV for rows with the same id."""
    if path.exists():
        old = {r["id"]: r for r in csv.DictReader(open(path))}
        for r in rows:
            if r["id"] in old:
                for c in label_cols:
                    r[c] = old[r["id"]].get(c, "")
    return rows


def main():
    overview = "--overview" in sys.argv
    IMG.mkdir(exist_ok=True)
    budget = common.Budget()
    cand_rows, tile_rows = [], []
    for nb, (lat, lon, _) in NBHDS.items():
        win = common.window(lat, lon, R_M, 19)
        im = export_mosaic(win, budget)
        cv2.imwrite(str(IMG / f"overview_{nb}.jpg"), cv2.resize(im, (800, 800), interpolation=cv2.INTER_AREA))
        if overview:
            continue
        cv2.imwrite(str(IMG / f"mosaic_{nb}.jpg"), im, [cv2.IMWRITE_JPEG_QUALITY, 92])
        mpp = win["mpp"]
        base = dict(city=CITY, neighbourhood=nb, source=SOURCE, z=win["z"], mpp=round(mpp, 4))

        # candidates: every detector hit, a seeded random 60 if more
        cands = common.candidates(im, win)
        n_all = len(cands)
        if n_all > N_CAND:
            cands = random.Random(SEED).sample(cands, N_CAND)
        cands.sort(key=lambda o: (o["py"], o["px"]))
        crops, ids = [], []
        for i, o in enumerate(cands, 1):
            cid = f"{CITY}-{nb}-c{i:03d}"
            cand_rows.append(dict(base, id=cid, lat=o["lat"], lon=o["lon"], det_kind=o["kind"],
                                  area_m2=o["area_m2"], b_r=o.get("b_r", ""), v_mean=o.get("v_mean", ""),
                                  passes_filter=o["passes_filter"]))
            c = common.crop(im, o["px"], o["py"], CROP_M, mpp)
            cv2.imwrite(str(IMG / f"{cid}.jpg"), c, [cv2.IMWRITE_JPEG_QUALITY, 92])
            crops.append(c)
            ids.append(cid)
        for k in range(0, len(crops), 9):
            common.sheet(crops[k:k + 9], ids[k:k + 9], cols=3, path=IMG / f"sheet_{nb}_c{k // 9 + 1:02d}.jpg")

        # random tiles, no ring
        tiles = common.random_tiles(win, N_TILES, TILE_M, seed=SEED, im=im)
        tcrops, tids = [], []
        for i, (px, py) in enumerate(tiles, 1):
            tid = f"{CITY}-{nb}-t{i:03d}"
            la, lo = common.px_to_ll(win, px, py)
            tile_rows.append(dict(base, id=tid, lat=round(la, 6), lon=round(lo, 6), size_m=TILE_M))
            t = common.crop(im, px, py, TILE_M, mpp, out_px=432, mark=False)
            cv2.imwrite(str(IMG / f"{tid}.jpg"), t, [cv2.IMWRITE_JPEG_QUALITY, 92])
            tcrops.append(t)
            tids.append(tid)
        for k in range(0, len(tcrops), 4):
            common.sheet(tcrops[k:k + 4], tids[k:k + 4], cols=2, path=IMG / f"sheet_{nb}_t{k // 4 + 1:02d}.jpg")
        print(f"{nb}: {n_all} detector hits, {len(cands)} kept, "
              f"{sum(o['passes_filter'] for o in cands)} pass filter; {len(tiles)} tiles")

    print(f"requests this run: {budget.n}")
    if overview:
        return
    common.write_csv(HERE / "candidates.csv", merge_labels(HERE / "candidates.csv", cand_rows, LABEL_CAND),
                     common.CANDIDATE_COLS)
    common.write_csv(HERE / "tiles.csv", merge_labels(HERE / "tiles.csv", tile_rows, LABEL_TILE),
                     common.TILE_COLS)


if __name__ == "__main__":
    main()
