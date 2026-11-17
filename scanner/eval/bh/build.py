"""Belo Horizonte slice of the detector eval set: windows, candidates, crops, tiles and contact sheets.

Imagery: Esri World Imagery tiles already in scanner/cache/esri19 (common.esri_cached_mosaic). Never fetches.
Only two ~1.15 km blocks of BH are fully cached (zoom 18 elsewhere is a checkerboard, ~0.5 coverage), so all
four windows sit in those blocks at zoom 19. See README.md.

Writes images/ only (gitignored): overviews, crops, contact sheets, and the unlabelled tables
images/candidates_unlabelled.csv and images/tiles_unlabelled.csv. Labels are added by hand afterwards.

    .venv/bin/python -I scanner/eval/bh/build.py
"""
import csv
import random
import sys
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import common as C  # noqa: E402
import scan  # noqa: E402

CITY, SOURCE, Z = "bh", "esri_world_imagery_cache", 19
SEED = 2026
MIN_COV = 0.95
OUT = HERE / "images"

# Fully cached zoom-19 blocks (16 x 16 tiles each), origin tile (x, y).
BLOCK_A = (198121, 291589)  # Venda Nova, around Av. Vilarinho
BLOCK_B = (198078, 291644)  # south shore of Lagoa da Pampulha


def centre(block, px, py):
    return scan.global_ll(block[0] * 256 + px, block[1] * 256 + py, Z)


# slug: (block, pixel centre inside the 4096 x 4096 block, description). Centres sit far enough inside the block
# that esri_cached_mosaic's inclusive tile range does not reach an uncached column or row (coverage stays 1.0).
NBHDS = {
    "vnw":  (BLOCK_A, 890, 890, "Venda Nova west: Av. Vilarinho corridor; warehouses, commerce, dense low-rise houses"),
    "vnsw": (BLOCK_A, 900, 3170, "Venda Nova south-west: dense self-built periphery, a low-rise housing estate, green lot"),
    "vne":  (BLOCK_A, 3206, 890, "Venda Nova east: mixed; mall, warehouses, gated apartment blocks and houses"),
    "pamp": (BLOCK_B, 2048, 3200, "Pampulha south shore: high-income houses with pools, clubs"),
}

CAND_M, TILE_M, N_TILES, MAX_CAND = 24, 30, 30, 60


def main():
    OUT.mkdir(exist_ok=True)
    (OUT / "sheets").mkdir(exist_ok=True)
    cand_rows, tile_rows, wins = [], [], []
    for k, (slug, (block, bx, by, desc)) in enumerate(NBHDS.items()):
        lat, lon = centre(block, bx, by)
        win = C.window(lat, lon, 250, Z)
        im, cov = C.esri_cached_mosaic(win)
        wins.append(dict(slug=slug, lat=round(lat, 5), lon=round(lon, 5), z=Z, mpp=round(win["mpp"], 4),
                         w=win["w"], h=win["h"], coverage=round(cov, 3), desc=desc))
        print(f"{slug}: {lat:.5f},{lon:.5f} z{Z} {win['w']}x{win['h']} coverage {cov:.3f}")
        if cov < MIN_COV:
            print(f"  skipped: coverage under {MIN_COV}")
            continue
        ov = cv2.resize(im, (900, 900 * im.shape[0] // im.shape[1]), interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(OUT / f"overview_{slug}.jpg"), ov, [cv2.IMWRITE_JPEG_QUALITY, 85])

        # Candidates: all detector hits, shuffled with a fixed seed so sheet order does not reveal the kind.
        cands = C.candidates(im, win)
        rng = random.Random(SEED + k)
        cands = rng.sample(cands, MAX_CAND) if len(cands) > MAX_CAND else rng.sample(cands, len(cands))
        crops, ids = [], []
        for i, o in enumerate(cands, 1):
            cid = f"{CITY}-{slug}-c{i:03d}"
            cand_rows.append(dict(id=cid, city=CITY, neighbourhood=slug, source=SOURCE, z=Z, mpp=round(win["mpp"], 4),
                                  lat=o["lat"], lon=o["lon"], det_kind=o["kind"], area_m2=o["area_m2"],
                                  b_r=o.get("b_r", ""), v_mean=o.get("v_mean", ""), passes_filter=o["passes_filter"]))
            crops.append(C.crop(im, o["px"], o["py"], CAND_M, win["mpp"]))
            ids.append(cid)
        for s in range(0, len(crops), 9):
            C.sheet(crops[s:s + 9], ids[s:s + 9], cols=3, path=OUT / "sheets" / f"{slug}_c{s // 9 + 1:02d}.jpg")

        # Tiles: random 30 m squares, no ring, to see what the detector misses.
        pts = C.random_tiles(win, N_TILES, TILE_M, seed=SEED + k, im=im)
        tcrops, tids = [], []
        for i, (px, py) in enumerate(pts, 1):
            tid = f"{CITY}-{slug}-t{i:03d}"
            tlat, tlon = C.px_to_ll(win, px, py)
            tile_rows.append(dict(id=tid, city=CITY, neighbourhood=slug, source=SOURCE, z=Z, mpp=round(win["mpp"], 4),
                                  lat=round(tlat, 6), lon=round(tlon, 6), size_m=TILE_M))
            tcrops.append(C.crop(im, px, py, TILE_M, win["mpp"], out_px=420, mark=False))
            tids.append(tid)
        for s in range(0, len(tcrops), 4):
            C.sheet(tcrops[s:s + 4], tids[s:s + 4], cols=2, path=OUT / "sheets" / f"{slug}_t{s // 4 + 1:02d}.jpg")
        print(f"  {len(cands)} candidates ({sum(r['passes_filter'] for r in cand_rows if r['neighbourhood'] == slug)}"
              f" pass the filter), {len(pts)} tiles")

    C.write_csv(OUT / "candidates_unlabelled.csv", cand_rows, C.CANDIDATE_COLS)
    C.write_csv(OUT / "tiles_unlabelled.csv", tile_rows, C.TILE_COLS)
    with open(OUT / "windows.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(wins[0]))
        w.writeheader()
        w.writerows(wins)


if __name__ == "__main__":
    main()
