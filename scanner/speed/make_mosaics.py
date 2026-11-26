"""Save each LOCATIONS mosaic (radius 500, zoom 19) to out/mosaics/<name>.npz from the main tile cache only.

Same tile arithmetic as scan.mosaic(); a tile missing from the cache stays black (nothing is fetched). Also
records the Esri capture date (one metadata query per point) and simple image stats in out/locations.json.

Run: .venv/bin/python -I scanner/speed/make_mosaics.py [--synthetic580]

--synthetic580: timing-only mosaics the size the app asks for (demo/app.js scans 580 m, so the mosaic covers
620 m), saved to out/mosaics580/. The radius-580 tiles are not all cached (35 to 114 missing per point, more than
the harness may fetch), so the radius-500 mosaic is reflected outwards to the 580 size. Use them for time only,
never for accuracy.
"""
import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script folder
import common  # noqa: E402

scan = common.use_main_cache()


def cached_mosaic(lat, lon, r, z):
    tiles = common.mosaic_tiles(lat, lon, r, z)
    xs, ys = [t[0] for t in tiles], [t[1] for t in tiles]
    tx0, ty0 = min(xs), min(ys)
    im = np.zeros(((max(ys) - ty0 + 1) * 256, (max(xs) - tx0 + 1) * 256, 3), np.uint8)
    missing = 0
    for x, y in tiles:
        t = cv2.imread(str(common.MAIN_CACHE / f"esri{z}" / f"{x}_{y}.jpg"))
        if t is None:
            missing += 1
            continue
        im[(y - ty0) * 256:(y - ty0 + 1) * 256, (x - tx0) * 256:(x - tx0 + 1) * 256] = t
    return im, tx0 * 256, ty0 * 256, len(tiles), missing


def synthetic580():
    d = common.OUT / "mosaics580"
    d.mkdir(parents=True, exist_ok=True)
    for name, (lat, lon, *_) in common.LOCATIONS.items():
        m = common.load_mosaic(name)
        tiles = common.mosaic_tiles(lat, lon, 580, common.Z)
        xs, ys = [t[0] for t in tiles], [t[1] for t in tiles]
        W, H = (max(xs) - min(xs) + 1) * 256, (max(ys) - min(ys) + 1) * 256
        h, w = m["im"].shape[:2]
        top, left = (H - h) // 2, (W - w) // 2
        im = cv2.copyMakeBorder(m["im"], top, H - h - top, left, W - w - left, cv2.BORDER_REFLECT_101)
        np.savez(d / f"{name}.npz", im=im, ox=m["ox"] - left, oy=m["oy"] - top, z=m["z"], mpp=m["mpp"], lat=lat,
                 lon=lon, radius=580)
        print(name, im.shape, common.window_stats(im))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic580", action="store_true")
    if ap.parse_args().synthetic580:
        return synthetic580()
    common.MOSAICS.mkdir(parents=True, exist_ok=True)
    info = {}
    for name, (lat, lon, doc, what) in common.LOCATIONS.items():
        z, r = common.Z, common.RADIUS
        mpp = common.mpp_at(lat, z)
        im, ox, oy, nt, miss = cached_mosaic(lat, lon, r, z)
        np.savez(common.MOSAICS / f"{name}.npz", im=im, ox=ox, oy=oy, z=z, mpp=mpp, lat=lat, lon=lon, radius=r)
        esri = scan.esri_metadata(lat, lon)
        valid = im.reshape(-1, 3)[im.reshape(-1, 3).sum(1) > 0]
        hsv = cv2.cvtColor(valid.reshape(-1, 1, 3), cv2.COLOR_BGR2HSV).reshape(-1, 3)
        info[name] = dict(lat=lat, lon=lon, documented_in=doc, what=what, w=im.shape[1], h=im.shape[0],
                          tiles=nt, tiles_missing=miss, mpp=round(mpp, 4), imagery_date=esri.get("date"),
                          provider=esri.get("provider"), source_res_m=esri.get("source_res_m"),
                          max_level=esri.get("max_level"),
                          brightness_v_mean=round(float(hsv[:, 2].mean()), 1),
                          saturation_mean=round(float(hsv[:, 1].mean()), 1))
        print(name, info[name])
    common.dump(common.OUT / "locations.json", info)


if __name__ == "__main__":
    main()
