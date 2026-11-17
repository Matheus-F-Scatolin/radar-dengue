"""São Paulo slice of the detector eval set (see ../SPEC.md).

Imagery: Prefeitura de São Paulo, GeoSampa, layer ORTO_RGB_2020 (aerial survey flown Jun-Aug 2020, 10 cm),
CC BY-SA 4.0. Requested from GeoSampa's GeoServer WMS directly in EPSG:3857 on the zoom-19 window grid.

Reproduces imagery, candidates, crops and contact sheets. It does not make labels: candidates.csv and tiles.csv
keep whatever label columns they already hold (merged by id), so re-running never wipes the labelling.

    .venv/bin/python -I scanner/eval/sp/build.py
"""
import csv
import json
import random
import ssl
import sys
from pathlib import Path

import certifi
import cv2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import common  # noqa: E402

# The server's chain (Sectigo R46) is valid but missing from this Python's default store; verify with certifi.
ssl._create_default_https_context = lambda: ssl.create_default_context(cafile=certifi.where())

CITY = "sp"
WMS = "https://raster.geosampa.prefeitura.sp.gov.br/geoserver/geoportal/wms"
LAYER = "ORTO_RGB_2020"
SOURCE = "GeoSampa ORTO_RGB_2020 (WMS, EPSG:3857)"
R_M, Z, SEED = 250, 19, 2026
MAX_CAND, N_TILES = 60, 30
CROP_M, TILE_M = 24, 30

# name: (lat, lon, form)
NBHDS = {
    "paraisopolis": (-23.6145, -46.7275, "informal settlement / dense favela (south-west)"),
    "itaimpaulista": (-23.5005, -46.3995, "low-rise self-built periphery (east zone)"),
    "jdeuropa": (-23.5790, -46.6775, "high-income detached houses with pools"),
    "republica": (-23.5440, -46.6420, "vertical central area (centro)"),
}

IMG = HERE / "images"
LABEL_C = ["label", "tank_open", "confidence", "note", "labeler"]
LABEL_T = ["n_pools", "n_water_tanks", "n_open_tanks", "n_tarps", "other_water", "image_ok", "confidence", "note",
           "labeler"]


def old_labels(path, cols):
    if not path.exists():
        return {}
    with open(path) as f:
        return {r["id"]: {c: r.get(c, "") for c in cols} for r in csv.DictReader(f)}


def main():
    IMG.mkdir(exist_ok=True)
    budget = common.Budget(cap=3000, sleep=0.5)
    old_c, old_t = old_labels(HERE / "candidates.csv", LABEL_C), old_labels(HERE / "tiles.csv", LABEL_T)
    cand_rows, tile_rows, meta = [], [], {}
    for nb, (lat, lon, form) in NBHDS.items():
        win = common.window(lat, lon, R_M, Z)
        im = common.wms_mosaic(WMS, LAYER, win, budget, IMG / "cache")
        cv2.imwrite(str(IMG / f"{nb}_mosaic.jpg"), im, [cv2.IMWRITE_JPEG_QUALITY, 90])
        ov = cv2.resize(im, (900, int(900 * im.shape[0] / im.shape[1])), interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(IMG / f"{nb}_overview.jpg"), ov, [cv2.IMWRITE_JPEG_QUALITY, 85])

        cands = common.candidates(im, win)
        n_all = len(cands)
        rng = random.Random(f"{SEED}-{nb}")
        if len(cands) > MAX_CAND:
            cands = rng.sample(cands, MAX_CAND)
        rng.shuffle(cands)  # mix pools and tarps so sheet order says nothing about det_kind
        crops, ids = [], []
        for k, o in enumerate(cands, 1):
            cid = f"{CITY}-{nb}-c{k:03d}"
            c = common.crop(im, o["px"], o["py"], CROP_M, win["mpp"])
            cv2.imwrite(str(IMG / f"{cid}.jpg"), c, [cv2.IMWRITE_JPEG_QUALITY, 92])
            crops.append(c)
            ids.append(cid)
            row = dict(id=cid, city=CITY, neighbourhood=nb, source=SOURCE, z=Z, mpp=round(win["mpp"], 4),
                       lat=o["lat"], lon=o["lon"], det_kind=o["kind"], area_m2=o["area_m2"], b_r=o.get("b_r", ""),
                       v_mean=o.get("v_mean", ""), passes_filter=o["passes_filter"])
            row.update(old_c.get(cid, {c: "" for c in LABEL_C}))
            cand_rows.append(row)
        for s in range(0, len(crops), 9):
            common.sheet(crops[s:s + 9], ids[s:s + 9], cols=3, path=IMG / f"sheet_{nb}_c{s // 9 + 1:02d}.jpg")

        tiles = common.random_tiles(win, N_TILES, TILE_M, seed=SEED, im=im)
        tcrops, tids = [], []
        for k, (px, py) in enumerate(tiles, 1):
            tid = f"{CITY}-{nb}-t{k:03d}"
            t = common.crop(im, px, py, TILE_M, win["mpp"], out_px=384, mark=False)
            cv2.imwrite(str(IMG / f"{tid}.jpg"), t, [cv2.IMWRITE_JPEG_QUALITY, 92])
            tcrops.append(t)
            tids.append(tid)
            la, lo = common.px_to_ll(win, px, py)
            row = dict(id=tid, city=CITY, neighbourhood=nb, source=SOURCE, z=Z, mpp=round(win["mpp"], 4),
                       lat=round(la, 6), lon=round(lo, 6), size_m=TILE_M)
            row.update(old_t.get(tid, {c: "" for c in LABEL_T}))
            tile_rows.append(row)
        for s in range(0, len(tcrops), 4):
            common.sheet(tcrops[s:s + 4], tids[s:s + 4], cols=2, path=IMG / f"sheet_{nb}_t{s // 4 + 1:02d}.jpg")

        meta[nb] = dict(lat=lat, lon=lon, form=form, w=win["w"], h=win["h"], mpp=win["mpp"],
                        detector_hits=n_all, candidates=len(cands), tiles=len(tiles),
                        passes_filter=sum(o["passes_filter"] for o in cands))
        print(nb, meta[nb], "requests so far:", budget.n)

    common.write_csv(HERE / "candidates.csv", cand_rows, common.CANDIDATE_COLS)
    common.write_csv(HERE / "tiles.csv", tile_rows, common.TILE_COLS)
    meta["_requests_this_run"] = budget.n
    (IMG / "build_meta.json").write_text(json.dumps(meta, indent=1))
    print("requests this run (cached chunks are free):", budget.n)


if __name__ == "__main__":
    main()
