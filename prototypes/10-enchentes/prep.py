"""Builds data.js (window.ENCH) for the flood prototype: the terrain of the bundled example and walking routes
out of its valley.

Run from the repo root (needs the repo's requirements; about a minute, mostly the DEM download):
  .venv/bin/python -I prototypes/10-enchentes/prep.py

What it does, all for the demo's example square (demo/shared/data.js, Venda Nova, BH):
- Terrain: Copernicus DEM GLO-30 and HAND (height above the nearest stream), computed by scanner/context.py,
  resampled to an N x N grid over the aerial image. Streams are the DEM's drainage lines (cells draining at
  least 0.25 km2), not mapped rivers.
- Start: within 380 m of the centre (so the routes stay inside the image), the low cell (HAND under 2 m)
  farthest from any high ground, snapped to a street.
- Ways out: the cells on the edge of high ground (HAND of HIGH_M or more, beside lower ground) within 420 m of
  the start, nearest first and at least 55 m apart, up to 24. Each gets a walking route from the public FOSSGIS
  OSRM (foot profile, OpenStreetMap). A route is measured by whether it crosses the drainage line (the DEM's, and
  the waterway mapped in OpenStreetMap), by the metre at which it leaves low ground (HAND under 5 m) for good, and
  by the metres it walks within 30 m of the line. "go" is the route with no crossing that leaves low ground
  soonest. Two that cross are kept as "avoid": the shortest, and the one that stays low the longest.
- Waterways: one Overpass query for the square. Here they are mostly culverts under the avenues.

GLO-30 is a surface model: roofs and tree tops are in it. Nothing here is a flood forecast or a hydraulic model. HAND says where water collects; it does not say how deep.
"""
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scanner"))
import context as C  # noqa: E402

N = 64                # output grid over the image square
LOW_M = C.LOW_HAND_M  # 5 m, the same "low ground" as the dengue scan
HIGH_M = 10           # a way out ends on ground at least this far above the stream
OSRM = "https://routing.openstreetmap.de/routed-foot"
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]
R_EARTH = 6378137.0


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "radar-prototype/0.1"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def main():
    s = (ROOT / "demo/shared/data.js").read_text()
    demo = json.loads(s[s.index("{"):s.rindex("}") + 1])
    lat0, lon0, side = demo["center"]["lat"], demo["center"]["lon"], demo["image"]["side_m"]

    os.environ.update(C.ENV)
    from pyproj import Transformer
    from rasterio.enums import Resampling
    g = C._grid(lat0, lon0, 5000)
    crs, tr, w, h, _ = g
    items = C._search({"collections": ["cop-dem-glo-30"], "intersects": {"type": "Point", "coordinates": [lon0, lat0]}, "limit": 4})
    tok = C._token("cop-dem-glo-30")
    elev = np.full((h, w), np.nan, np.float32)
    for href in {it["assets"]["data"]["href"] for it in items}:
        a = C._warp(href + "?" + tok, crs, tr, w, h, Resampling.bilinear, -32767).astype(np.float32)
        ok = (a > -1000) & (a != 0)
        elev[ok] = a[ok]
    hand, streams = C.low_ground(lat0, lon0, g)
    to_utm = Transformer.from_crs("EPSG:4326", crs, always_xy=True)

    # image fraction (x right, y down, 0..1) <-> lat/lon, as demo/app.js does it
    merc = lambda la: math.log(math.tan(math.pi / 4 + math.radians(la) / 2))
    k = math.cos(math.radians(lat0)) * R_EARTH / side

    def to_xy(la, lo):
        return 0.5 + math.radians(lo - lon0) * k, 0.5 - (merc(la) - merc(lat0)) * k

    def to_ll(x, y):
        m = merc(lat0) - (y - 0.5) / k
        return math.degrees(2 * math.atan(math.exp(m)) - math.pi / 2), lon0 + math.degrees((x - 0.5) / k)

    def cell(la, lo):
        ux, uy = to_utm.transform(lo, la)
        return (tr.f - uy) / C.RES, (ux - tr.c) / C.RES          # fractional row, col

    def sample(arr, la, lo):                                     # bilinear
        r, c = cell(la, lo)
        r, c = r - .5, c - .5
        i, j = int(math.floor(r)), int(math.floor(c))
        fr, fc = r - i, c - j
        v = arr[i:i + 2, j:j + 2]
        return float(v[0, 0] * (1 - fr) * (1 - fc) + v[0, 1] * (1 - fr) * fc + v[1, 0] * fr * (1 - fc) + v[1, 1] * fr * fc)

    def on_stream(la, lo):
        r, c = cell(la, lo)
        return bool(streams[int(r), int(c)])

    # the grids the page draws
    G_e, G_h = [], []
    for i in range(N):
        for j in range(N):
            la, lo = to_ll((j + .5) / N, (i + .5) / N)
            G_e.append(round(sample(elev, la, lo) * 10))
            G_h.append(round(max(0, sample(hand, la, lo)) * 10))

    # drainage lines as segments between neighbouring stream cells
    from pyproj import Transformer as T2
    to_ll_utm = T2.from_crs(crs, "EPSG:4326", always_xy=True)

    def cell_xy(i, j):
        lo, la = to_ll_utm.transform(tr.c + (j + .5) * C.RES, tr.f - (i + .5) * C.RES)
        return to_xy(la, lo)

    segs = []
    ii, jj = np.nonzero(streams)
    for i, j in zip(ii.tolist(), jj.tolist()):
        x, y = cell_xy(i, j)
        if not (-.1 < x < 1.1 and -.1 < y < 1.1):
            continue
        for di, dj in ((0, 1), (1, 0), (1, 1), (1, -1)):
            a, b = i + di, j + dj
            if 0 <= a < h and 0 <= b < w and streams[a, b]:
                if di and dj and (streams[i, b] or streams[a, j]):   # a diagonal that a straight step already joins
                    continue
                x2, y2 = cell_xy(a, b)
                segs.append([round(x, 4), round(y, 4), round(x2, 4), round(y2, 4)])

    # start: within 380 m of the centre, the low cell farthest from any high ground, snapped to a street
    high = [((j + .5) / N, (i + .5) / N) for i in range(N) for j in range(N) if G_h[i * N + j] >= HIGH_M * 10]
    best = None
    for i in range(N):
        for j in range(N):
            x, y = (j + .5) / N, (i + .5) / N
            if G_h[i * N + j] < 20 and math.hypot(x - .5, y - .5) < 380 / side:
                d = min(math.hypot(x - hx, y - hy) for hx, hy in high)
                if best is None or d > best[0]:
                    best = (d, x, y)
    la, lo = to_ll(best[1], best[2])
    snap = get(f"{OSRM}/nearest/v1/foot/{lo:.6f},{la:.6f}")["waypoints"][0]["location"]
    o_ll = (snap[1], snap[0])
    origin = dict(zip("xy", map(lambda v: round(v, 4), to_xy(*o_ll))), hand_m=round(sample(hand, *o_ll), 1), elev_m=round(sample(elev, *o_ll)))

    # mapped waterways (OpenStreetMap), to draw beside the DEM line and to test the routes against. One small query.
    la1, lo1 = to_ll(0, 1)
    la2, lo2 = to_ll(1, 0)
    q = f'[out:json][timeout:25];way["waterway"]({la1:.5f},{lo1:.5f},{la2:.5f},{lo2:.5f});out tags geom;'
    waterways = []
    for url in OVERPASS:
        try:
            req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(), headers={"User-Agent": "radar-prototype/0.1"})
            with urllib.request.urlopen(req, timeout=60) as r:
                els = json.loads(r.read())["elements"]
            for e in els:
                t = e.get("tags", {})
                waterways.append(dict(name=t.get("name"), culvert=t.get("tunnel") == "culvert",
                                      pts=[[round(v, 4) for v in to_xy(g["lat"], g["lon"])] for g in e["geometry"]]))
            break
        except Exception as ex:  # the main instance often answers 502/504 under load
            print("overpass:", url, ex)
    osm_segs = [a + b for w_ in waterways for a, b in zip(w_["pts"], w_["pts"][1:])]

    def crosses(p, q, seg):                                       # do segments p-q and seg (x1, y1, x2, y2) intersect
        (x1, y1), (x2, y2), (x3, y3, x4, y4) = p, q, seg
        d = (x2 - x1) * (y4 - y3) - (y2 - y1) * (x4 - x3)
        if abs(d) < 1e-12:
            return False
        t = ((x3 - x1) * (y4 - y3) - (y3 - y1) * (x4 - x3)) / d
        u = ((x3 - x1) * (y2 - y1) - (y3 - y1) * (x2 - x1)) / d
        return 0 <= t <= 1 and 0 <= u <= 1

    def dist_to(p, seg):                                          # metres from point to segment
        (x, y), (x1, y1, x2, y2) = p, seg
        dx, dy = x2 - x1, y2 - y1
        t = 0 if dx == dy == 0 else max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
        return math.hypot(x - x1 - t * dx, y - y1 - t * dy) * side

    # ways out: cells on the edge of high ground (HAND of HIGH_M or more beside lower ground), nearest first, at
    # least 55 m apart, up to 24 of them. Each gets a walking route.
    ox, oy = origin["x"], origin["y"]
    edge = []
    for i in range(1, N - 1):
        for j in range(1, N - 1):
            x, y = (j + .5) / N, (i + .5) / N
            if G_h[i * N + j] >= HIGH_M * 10 and min(G_h[(i + a) * N + j + b] for a, b in ((0, 1), (1, 0), (0, -1), (-1, 0))) < HIGH_M * 10 \
                    and .04 < x < .96 and .04 < y < .96 and math.hypot(x - ox, y - oy) * side <= 420:
                edge.append((math.hypot(x - ox, y - oy), x, y))
    cands = []
    for d, x, y in sorted(edge):
        if all(math.hypot(x - cx_, y - cy_) * side >= 55 for cx_, cy_ in cands):
            cands.append((x, y))
        if len(cands) == 24:
            break

    routes = []
    for x, y in cands:
        dest = to_ll(x, y)
        time.sleep(1.1)
        r = get(f"{OSRM}/route/v1/foot/{o_ll[1]:.6f},{o_ll[0]:.6f};{dest[1]:.6f},{dest[0]:.6f}?overview=full&geometries=geojson")
        if r.get("code") != "Ok":
            continue
        rt = r["routes"][0]
        line = [(p[1], p[0]) for p in rt["geometry"]["coordinates"]]
        xy = [to_xy(*p) for p in line]
        pts, low_m, out_m, near_m, walked = [], 0.0, 0.0, 0.0, 0.0
        for (a1, o1), (a2, o2), p1, p2 in zip(line, line[1:], xy, xy[1:]):
            seg = math.hypot(p2[0] - p1[0], p2[1] - p1[1]) * side
            n = max(1, int(seg // 5))
            for t in range(n):
                la, lo = a1 + (a2 - a1) * t / n, o1 + (o2 - o1) * t / n
                pt = to_xy(la, lo)
                low = sample(hand, la, lo) < LOW_M
                walked += seg / n
                if low:
                    low_m += seg / n
                    out_m = walked
                if min(dist_to(pt, sg) for sg in segs) <= 30:
                    near_m += seg / n
                pts.append([round(pt[0], 4), round(pt[1], 4), 1 if low else 0])
        pts.append([round(xy[-1][0], 4), round(xy[-1][1], 4), 0])
        if not all(-.02 < p[0] < 1.02 and -.02 < p[1] < 1.02 for p in pts):
            continue
        end = line[-1]
        routes.append(dict(
            bearing=round(math.degrees(math.atan2(xy[-1][0] - ox, oy - xy[-1][1])) % 360), pts=pts,
            dist_m=round(rt["distance"]), dur_s=round(rt["duration"]), low_m=round(low_m), out_m=round(out_m), near_m=round(near_m),
            cross=sum(crosses(p, q_, sg) for p, q_ in zip(xy, xy[1:]) for sg in segs),               # the DEM drainage line
            cross_osm=sum(crosses(p, q_, sg) for p, q_ in zip(xy, xy[1:]) for sg in osm_segs),       # the mapped waterway
            end_hand_m=round(sample(hand, *end), 1), climb_m=round(sample(elev, *end) - origin["elev_m"])))
        v = routes[-1]
        print(f"bearing {v['bearing']:3d}: {v['dist_m']} m, {v['dur_s']} s, out of low ground at {v['out_m']} m, crosses {v['cross']} (osm {v['cross_osm']}), "
              f"{v['near_m']} m near the line, ends {v['end_hand_m']} m up")

    # a route that stops short of high ground (the street network did not reach the cell) is not a way out
    ok = [r for r in routes if r["end_hand_m"] >= HIGH_M - 1]
    hit = lambda r: r["cross"] + r["cross_osm"]
    go = min(ok, key=lambda r: (hit(r), r["out_m"], r["dur_s"]))
    go["kind"] = "go"
    apart = lambda a, b: min((a - b) % 360, (b - a) % 360)
    far = lambda r, others: all(apart(r["bearing"], q_["bearing"]) >= 50 for q_ in others)
    rest = [r for r in ok if r is not go and hit(r)]
    short = min((r for r in rest if far(r, [go])), key=lambda r: r["dist_m"])            # the shortest that crosses
    low = max((r for r in rest if far(r, [go, short])), key=lambda r: r["out_m"])        # the one that stays in the valley longest
    avoid = [short, low]
    for r in avoid:
        r["kind"] = "avoid"

    out = dict(
        built=time.strftime("%Y-%m-%d"), place=demo["place"], center=demo["center"], side_m=side, n=N, low_m=LOW_M, high_m=HIGH_M,
        elev_dm=G_e, hand_dm=G_h, streams=segs, waterways=waterways, origin=origin, routes=[go] + avoid, tried=len(routes),
        sources=dict(dem="Copernicus DEM GLO-30", routing="OSRM (FOSSGIS), perfil a pé, sobre OpenStreetMap",
                     waterways="© contribuidores do OpenStreetMap (ODbL)"))
    (HERE / "data.js").write_text("// Built by prep.py. Do not edit by hand.\nwindow.ENCH = " + json.dumps(out, separators=(",", ":"), ensure_ascii=False) + ";\n")
    print("go:", {k: v for k, v in go.items() if k != "pts"})
    for r in avoid:
        print("avoid:", {k: v for k, v in r.items() if k != "pts"})


if __name__ == "__main__":
    main()
