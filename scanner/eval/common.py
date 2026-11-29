"""Shared helpers for the detector eval set. bh_ufmg/build.py uses them; the five city folders that also did
are in git history at commit ab09525.

All imagery is placed on the Web Mercator pixel grid at zoom Z (default 19, ~0.28 m/px in BH), the grid the
scanner runs on, so scan.detect() works unchanged and municipal orthophotos are compared at product resolution.
"""
import csv
import math
import random
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import cv2
import numpy as np

EVAL = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL.parent))
import scan  # noqa: E402  (scanner/scan.py)

UA = {"User-Agent": "radar-dengue-eval/0.1"}
R = 6378137.0


def mpp_at(lat, z):
    return 156543.03392 * math.cos(math.radians(lat)) / 2 ** z


def window(lat, lon, r_m, z=19):
    """Square window of half-side r_m around a point, on the zoom-z global pixel grid."""
    s, w, n, e = scan.bbox(lat, lon, r_m)
    gx0, gy0 = scan.global_px(n, w, z)
    gx1, gy1 = scan.global_px(s, e, z)
    ox, oy = int(gx0), int(gy0)
    W, H = int(gx1) - ox, int(gy1) - oy
    N = 256 * 2 ** z
    # EPSG:3857 bbox of exactly these pixels
    def merc(gx, gy):
        return gx / N * 2 * math.pi * R - math.pi * R, math.pi * R - gy / N * 2 * math.pi * R
    x0, y1 = merc(ox, oy)
    x1, y0 = merc(ox + W, oy + H)
    return dict(lat=lat, lon=lon, r_m=r_m, z=z, ox=ox, oy=oy, w=W, h=H, mpp=mpp_at(lat, z),
                bbox3857=(x0, y0, x1, y1))


class Budget:
    """Request counter and throttle. AGENTS.md caps municipal sources at about 3,000 requests per city."""
    def __init__(self, cap=3000, sleep=0.5):
        self.n, self.cap, self.sleep = 0, cap, sleep

    def get(self, url, timeout=90):
        if self.n >= self.cap:
            raise RuntimeError(f"request cap {self.cap} reached")
        self.n += 1
        time.sleep(self.sleep)
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
            return r.read(), r.headers.get("Content-Type", "")


def wms_mosaic(base_url, layer, win, budget, cache_dir, chunk=1024, version="1.3.0", fmt="image/jpeg",
               extra=None):
    """WMS GetMap in EPSG:3857, aligned to the window's pixel grid, fetched in chunks and cached."""
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    im = np.zeros((win["h"], win["w"], 3), np.uint8)
    x0, y0, x1, y1 = win["bbox3857"]
    sx, sy = (x1 - x0) / win["w"], (y1 - y0) / win["h"]
    for py in range(0, win["h"], chunk):
        for px in range(0, win["w"], chunk):
            cw, ch = min(chunk, win["w"] - px), min(chunk, win["h"] - py)
            bx0, bx1 = x0 + px * sx, x0 + (px + cw) * sx
            by1, by0 = y1 - py * sy, y1 - (py + ch) * sy
            p = cache_dir / f"{layer.replace(':', '_').replace('/', '_')}_{win['z']}_{win['ox'] + px}_{win['oy'] + py}_{cw}x{ch}.img"
            if not p.exists():
                q = dict(SERVICE="WMS", REQUEST="GetMap", VERSION=version, LAYERS=layer, STYLES="",
                         FORMAT=fmt, WIDTH=cw, HEIGHT=ch, BBOX=f"{bx0},{by0},{bx1},{by1}",
                         **({"CRS": "EPSG:3857"} if version.startswith("1.3") else {"SRS": "EPSG:3857"}))
                q.update(extra or {})
                data, ctype = budget.get(f"{base_url}{'&' if '?' in base_url else '?'}{urllib.parse.urlencode(q)}")
                if not ctype.startswith("image"):
                    raise RuntimeError(f"WMS returned {ctype}: {data[:300]!r}")
                p.write_bytes(data)
            t = cv2.imdecode(np.frombuffer(p.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
            if t is not None:
                im[py:py + ch, px:px + cw] = t[:ch, :cw]
    return im


def esri_cached_mosaic(win):
    """BH only: build the window from tiles already in scanner/cache. Never fetches. Returns (im, coverage)."""
    z, d = win["z"], scan.CACHE / f"esri{win['z']}"
    im = np.zeros((win["h"], win["w"], 3), np.uint8)
    tx0, ty0 = win["ox"] // 256, win["oy"] // 256
    tx1, ty1 = (win["ox"] + win["w"]) // 256, (win["oy"] + win["h"]) // 256
    have = tot = 0
    for x in range(tx0, tx1 + 1):
        for y in range(ty0, ty1 + 1):
            tot += 1
            p = d / f"{x}_{y}.jpg"
            if not p.exists():
                continue
            t = cv2.imread(str(p))
            if t is None:
                continue
            have += 1
            gx, gy = x * 256 - win["ox"], y * 256 - win["oy"]
            sx0, sy0 = max(0, -gx), max(0, -gy)
            dx0, dy0 = max(0, gx), max(0, gy)
            wv, hv = min(256 - sx0, win["w"] - dx0), min(256 - sy0, win["h"] - dy0)
            if wv > 0 and hv > 0:
                im[dy0:dy0 + hv, dx0:dx0 + wv] = t[sy0:sy0 + hv, sx0:sx0 + wv]
    return im, have / max(1, tot)


def candidates(im, win):
    """Run the scanner's colour detector exactly as scan.scan() does; keep everything, flag what it keeps."""
    blobs = scan.detect(im, win["ox"], win["oy"], win["z"], win["mpp"])
    pools = scan.dedupe([o for o in blobs if o["kind"] in ("pool", "tank")], 8)
    tarps = scan.dedupe([o for o in blobs if o["kind"] == "tarp" and o["area_m2"] <= 150], 8)
    for o in pools:
        o["passes_filter"] = o["b_r"] >= scan.POOL_B_R
    for o in tarps:
        o["passes_filter"] = o["v_mean"] >= 100
    return pools + tarps


def crop(im, px, py, size_m, mpp, out_px=288, mark=True):
    """Square crop of size_m metres centred on (px, py), upscaled for viewing. Optional thin ring at centre."""
    half = int(size_m / mpp / 2)
    y0, x0 = py - half, px - half
    c = im[max(0, y0):py + half, max(0, x0):px + half]
    top, left = max(0, -y0), max(0, -x0)
    c = cv2.copyMakeBorder(c, top, max(0, 2 * half - c.shape[0] - top), left, max(0, 2 * half - c.shape[1] - left),
                           cv2.BORDER_CONSTANT)
    c = cv2.resize(c, (out_px, out_px), interpolation=cv2.INTER_CUBIC)
    if mark:
        cv2.circle(c, (out_px // 2, out_px // 2), out_px // 6, (0, 0, 255), 1, cv2.LINE_AA)
    return c


def random_tiles(win, n, size_m, seed=0, im=None, min_valid=0.95):
    """n random non-overlapping-ish tile centres inside the window (pixel coords), skipping empty imagery."""
    rng = random.Random(seed)
    half = int(size_m / win["mpp"] / 2)
    out, tries = [], 0
    while len(out) < n and tries < n * 50:
        tries += 1
        px, py = rng.randint(half, win["w"] - half - 1), rng.randint(half, win["h"] - half - 1)
        if any(abs(px - a) < 2 * half and abs(py - b) < 2 * half for a, b in out):
            continue
        if im is not None and (im[py - half:py + half, px - half:px + half].sum(2) > 0).mean() < min_valid:
            continue
        out.append((px, py))
    return out


def px_to_ll(win, px, py):
    return scan.global_ll(win["ox"] + px, win["oy"] + py, win["z"])


def sheet(images, ids, cols=3, path=None):
    """Contact sheet with an ID strip over each image. Labelers read these with the Read tool."""
    cells = []
    for im, i in zip(images, ids):
        c = im.copy()
        cv2.rectangle(c, (0, 0), (c.shape[1], 22), (0, 0, 0), -1)
        cv2.putText(c, str(i), (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        cells.append(cv2.copyMakeBorder(c, 3, 3, 3, 3, cv2.BORDER_CONSTANT, value=(255, 255, 255)))
    while len(cells) % cols:
        cells.append(np.full_like(cells[0], 255))
    g = np.vstack([np.hstack(cells[i:i + cols]) for i in range(0, len(cells), cols)])
    if path:
        cv2.imwrite(str(path), g, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return g


CANDIDATE_COLS = ["id", "city", "neighbourhood", "source", "z", "mpp", "lat", "lon", "det_kind", "area_m2",
                  "b_r", "v_mean", "passes_filter", "label", "tank_open", "confidence", "note", "labeler"]
TILE_COLS = ["id", "city", "neighbourhood", "source", "z", "mpp", "lat", "lon", "size_m", "n_pools",
             "n_water_tanks", "n_open_tanks", "n_tarps", "other_water", "image_ok", "confidence", "note", "labeler"]


def write_csv(path, rows, cols):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
