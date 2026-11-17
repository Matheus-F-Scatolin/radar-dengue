"""Local page to audit the eval set's silver labels by hand. Reads scanner/eval/<city>/*.csv, never writes there.

    .venv/bin/python scanner/eval_review/serve.py            # http://127.0.0.1:8765
    .venv/bin/python scanner/eval_review/serve.py --port 9000

Crops are cut on demand from each city's imagery cache (scanner/eval/<city>/images/cache, or scanner/cache/esri<z>
for BH), so the page can also show a wider context view. If the cache has no pixels for a row it falls back to
scanner/eval/<city>/images/<id>.jpg. Audits are appended to scanner/eval_review/audit.csv.
Binds to 127.0.0.1 only: the crops show private homes.
"""
import argparse
import functools
import json
import math
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sampling as S  # noqa: E402

SCANNER_CACHE = S.HERE.parent / "cache"
CHUNK_RE = re.compile(r"_(\d+)_(\d+)_(\d+)_(\d+)x(\d+)\.\w+$")
ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def global_px(lat, lon, z):  # same as scan.global_px
    n = 2 ** z * 256
    return (lon + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n


@functools.lru_cache(maxsize=1)
def _chunk_index_cached(_stamp):
    idx = {}
    for c in S.cities():
        d = S.EVAL / c / "images" / "cache"
        if not d.is_dir():
            continue
        for p in d.iterdir():
            m = CHUNK_RE.search(p.name)
            if m:
                z, ox, oy, w, h = map(int, m.groups())
                idx.setdefault(c, []).append((z, ox, oy, w, h, p))
    return idx


def chunk_index():
    stamp = tuple((S.EVAL / c / "images" / "cache").stat().st_mtime_ns
                  for c in S.cities() if (S.EVAL / c / "images" / "cache").is_dir())
    return _chunk_index_cached(stamp)


@functools.lru_cache(maxsize=32)
def load(path):
    return cv2.imread(str(path), cv2.IMREAD_COLOR)  # decodes by content, so .img chunks work


def paste(canvas, x0, y0, im, ix, iy):
    """Copy im (top-left at global ix, iy) into canvas (top-left at global x0, y0) where they overlap."""
    H, W = canvas.shape[:2]
    h, w = im.shape[:2]
    ax0, ay0 = max(x0, ix), max(y0, iy)
    ax1, ay1 = min(x0 + W, ix + w), min(y0 + H, iy + h)
    if ax1 > ax0 and ay1 > ay0:
        canvas[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0] = im[ay0 - iy:ay1 - iy, ax0 - ix:ax1 - ix]


def render(row, size_m, mark, out_px=560):
    z = int(row.get("z") or 19)
    lat, lon = float(row["lat"]), float(row["lon"])
    mpp = float(row.get("mpp") or 156543.03392 * math.cos(math.radians(lat)) / 2 ** z)
    gx, gy = global_px(lat, lon, z)
    half = int(size_m / mpp / 2)
    x0, y0 = round(gx) - half, round(gy) - half
    canvas = np.zeros((2 * half, 2 * half, 3), np.uint8)
    for cz, ox, oy, w, h, p in chunk_index().get(row["city"], []):
        if cz == z and ox < x0 + 2 * half and ox + w > x0 and oy < y0 + 2 * half and oy + h > y0:
            im = load(p)
            if im is not None:
                paste(canvas, x0, y0, im, ox, oy)
    if not canvas.any() and "esri" in (row.get("source") or "").lower():
        d = SCANNER_CACHE / f"esri{z}"
        for tx in range(x0 // 256, (x0 + 2 * half) // 256 + 1):
            for ty in range(y0 // 256, (y0 + 2 * half) // 256 + 1):
                p = d / f"{tx}_{ty}.jpg"
                if p.exists():
                    im = load(p)
                    if im is not None:
                        paste(canvas, x0, y0, im, tx * 256, ty * 256)
    if not canvas.any():
        p = S.EVAL / row["city"] / "images" / f"{row['id']}.jpg"
        if not p.exists():
            return None
        canvas = cv2.imread(str(p))
        mark = None  # the saved crop already has its ring, if any
    c = cv2.resize(canvas, (out_px, out_px), interpolation=cv2.INTER_CUBIC)
    k = out_px / size_m  # px per metre on screen
    if mark == "ring":  # same physical ring as common.crop: diameter = 24 m / 3 = 8 m
        cv2.circle(c, (out_px // 2, out_px // 2), int(4 * k), (0, 0, 255), 2, cv2.LINE_AA)
    elif mark and mark.startswith("box"):
        h = int(float(mark[3:]) / 2 * k)
        cv2.rectangle(c, (out_px // 2 - h, out_px // 2 - h), (out_px // 2 + h, out_px // 2 + h), (0, 0, 255), 2)
    ok, buf = cv2.imencode(".jpg", c, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return buf.tobytes() if ok else None


def queue(kind, city):
    rows = S.read_rows()
    audits = S.read_audit()
    smp = S.sample(rows, audits)
    out = []
    for r in smp:
        if r["kind"] != kind or (city != "all" and r["city"] != city):
            continue
        a = audits.get(r["id"])
        out.append(dict(
            id=r["id"], kind=r["kind"], city=r["city"], neighbourhood=r.get("neighbourhood", ""),
            model_label=r["model_label"], confidence=r["confidence"], note=r.get("note", ""),
            tank_open=r.get("tank_open", ""), p=round(r["p"], 3), size_m=r.get("size_m") or "24",
            fields={k: r.get(k, "") for k in S.TILE_FIELDS} if kind == "tile" else None,
            human_label=a["human_label"] if a else None))
    return dict(items=out, cities=S.cities(), classes=S.CLASSES, keys=S.KEYS,
                rows_total=len(rows), sample_total=len(smp))


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "max-age=600" if ctype == "image/jpeg" else "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/":
            return self.send(200, (S.HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if u.path == "/api/queue":
            body = json.dumps(queue(q.get("kind", "candidate"), q.get("city", "all"))).encode()
            return self.send(200, body, "application/json")
        if u.path.startswith("/img/"):
            id_ = u.path[5:]
            if not ID_RE.match(id_):
                return self.send(400, b"bad id", "text/plain")
            row = next((r for r in S.read_rows() if r["id"] == id_), None)
            if row is None:
                return self.send(404, b"no such id", "text/plain")
            wide = q.get("view") == "context"
            if row["kind"] == "candidate":
                size, mark = (60, "ring") if wide else (24, "ring")
            else:
                t = float(row.get("size_m") or 30)
                size, mark = (t * 2.5, f"box{t}") if wide else (t, None)
            img = render(row, size, mark)
            if img is None:
                return self.send(404, b"no imagery for this row", "text/plain")
            return self.send(200, img, "image/jpeg")
        self.send(404, b"not found", "text/plain")

    def do_POST(self):
        if urlparse(self.path).path != "/api/audit":
            return self.send(404, b"not found", "text/plain")
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        except (ValueError, json.JSONDecodeError):
            return self.send(400, b"bad json", "text/plain")
        row = next((r for r in S.sample(S.read_rows(), S.read_audit()) if r["id"] == d.get("id")), None)
        if row is None:
            return self.send(404, b"id not in sample", "text/plain")
        hl = str(d.get("human_label", "")).strip()
        if row["kind"] == "candidate" and hl not in S.CLASSES:
            return self.send(400, b"unknown class", "text/plain")
        if row["kind"] == "tile" and set(S.parse_tile_label(hl)) != set(S.parse_tile_label(row["model_label"])):
            return self.send(400, b"bad tile label", "text/plain")
        saved = S.append_audit(dict(id=row["id"], kind=row["kind"], city=row["city"],
                                    model_label=row["model_label"], model_confidence=row["confidence"],
                                    sample_p=round(row["p"], 4), human_label=hl))
        self.send(200, json.dumps(saved).encode(), "application/json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), H)
    print(f"Audit page: http://127.0.0.1:{a.port}  (audits -> {S.AUDIT})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
