"""Recife slice of the detector eval set: imagery, candidates, crops and contact sheets (labels are separate).

Imagery: PE3D (Pernambuco Tridimensional) 2015 orthophoto, 0.5 m native, served by the Prefeitura do Recife's
ESIG ArcGIS Image Server. exportImage is asked for the window's exact EPSG:3857 bbox at the zoom-19 pixel size,
so the server resamples (bilinear) onto the scanner's grid. One request per window, cached in images/.

    .venv/bin/python scanner/eval/recife/build.py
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

CITY = "recife"
SOURCE = "PE3D 2015 ortho (ESIG Recife ImageServer)"
URL = "https://esigportal2.recife.pe.gov.br/image/rest/services/Planejamento/MDORTOFOTO2015_PE3D/ImageServer/exportImage"
IMG = HERE / "images"
SEED = 19

# name: (lat, lon, why)
NBHD = {
    "brasiliateimosa": (-8.0866, -34.8818, "dense low-income, self-built, fishing community on the reef"),
    "iputinga": (-8.0380, -34.9330, "low-rise middle/lower-middle income houses, west (Várzea, Ibura: no coverage)"),
    "casaforte": (-8.0345, -34.9170, "high-income houses with pools, north"),
    "boaviagem": (-8.1185, -34.8960, "vertical: beachfront towers and condominium pools, south"),
}


def fetch(win, budget):
    """Whole window in one exportImage call (window ~1700 px < server max 15000)."""
    p = IMG / "cache" / f"pe3d2015_{win['z']}_{win['ox']}_{win['oy']}_{win['w']}x{win['h']}.jpg"
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        x0, y0, x1, y1 = win["bbox3857"]
        q = dict(bbox=f"{x0},{y0},{x1},{y1}", bboxSR=3857, imageSR=3857, size=f"{win['w']},{win['h']}",
                 format="jpg", compressionQuality=92, interpolation="RSP_BilinearInterpolation", f="image")
        data, ctype = budget.get(f"{URL}?{urllib.parse.urlencode(q)}", timeout=180)
        if not ctype.startswith("image"):
            raise RuntimeError(f"exportImage returned {ctype}: {data[:300]!r}")
        p.write_bytes(data)
    im = cv2.imdecode(np.frombuffer(p.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
    if im.shape[:2] != (win["h"], win["w"]):
        im = cv2.resize(im, (win["w"], win["h"]), interpolation=cv2.INTER_LINEAR)
    return im, p.stat().st_size


def main():
    budget = common.Budget()
    (IMG / "sheets").mkdir(parents=True, exist_ok=True)
    cand_rows, tile_rows, nbytes = [], [], 0
    for nb, (lat, lon, _) in NBHD.items():
        win = common.window(lat, lon, 250, 19)
        im, sz = fetch(win, budget)
        nbytes += sz
        cv2.imwrite(str(IMG / f"overview_{nb}.jpg"), cv2.resize(im, (850, 850), interpolation=cv2.INTER_AREA))
        cv2.imwrite(str(IMG / f"mosaic_{nb}.jpg"), im, [cv2.IMWRITE_JPEG_QUALITY, 92])

        # candidates: every detector hit, seeded sample of 60 if more
        cands = common.candidates(im, win)
        n_all = len(cands)
        if n_all > 60:
            cands = random.Random(SEED).sample(cands, 60)
        cands.sort(key=lambda o: (o["py"], o["px"]))
        crops, ids = [], []
        for k, o in enumerate(cands, 1):
            cid = f"{CITY}-{nb}-c{k:03d}"
            crops.append(common.crop(im, o["px"], o["py"], 24, win["mpp"]))
            ids.append(cid)
            cand_rows.append(dict(id=cid, city=CITY, neighbourhood=nb, source=SOURCE, z=19, mpp=round(win["mpp"], 4),
                                  lat=o["lat"], lon=o["lon"], det_kind=o["kind"], area_m2=o["area_m2"],
                                  b_r=o.get("b_r", ""), v_mean=o.get("v_mean", ""),
                                  passes_filter=o["passes_filter"]))
        for s in range(0, len(crops), 9):
            common.sheet(crops[s:s + 9], ids[s:s + 9], cols=3, path=IMG / "sheets" / f"cand_{nb}_{s // 9 + 1:02d}.jpg")

        # tiles: 30 random 30 m tiles, no ring
        tiles = common.random_tiles(win, 30, 30, seed=SEED, im=im)
        tcrops, tids = [], []
        for k, (px, py) in enumerate(tiles, 1):
            tid = f"{CITY}-{nb}-t{k:03d}"
            tlat, tlon = common.px_to_ll(win, px, py)
            tcrops.append(common.crop(im, px, py, 30, win["mpp"], out_px=448, mark=False))
            tids.append(tid)
            tile_rows.append(dict(id=tid, city=CITY, neighbourhood=nb, source=SOURCE, z=19, mpp=round(win["mpp"], 4),
                                  lat=round(tlat, 6), lon=round(tlon, 6), size_m=30))
        for s in range(0, len(tcrops), 4):
            common.sheet(tcrops[s:s + 4], tids[s:s + 4], cols=2, path=IMG / "sheets" / f"tile_{nb}_{s // 4 + 1:02d}.jpg")
        print(f"{nb}: {n_all} detector hits, {len(cands)} kept, {len(tiles)} tiles")

    common.write_csv(IMG / "candidates_meta.csv", cand_rows, common.CANDIDATE_COLS)
    common.write_csv(IMG / "tiles_meta.csv", tile_rows, common.TILE_COLS)
    print(f"requests this run: {budget.n}; imagery on disk: {nbytes / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
