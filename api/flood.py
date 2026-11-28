"""Terrain, waterways and walkable streets around one point, for the flood app (enchentes/).

Used by api/server.py (GET /flood) and from the command line to rebuild the bundled example:
  .venv/bin/python -I api/flood.py --example        # writes enchentes/example.js (Venda Nova, BH)

What a result holds, all in metres east and north of the (rounded) centre:
- hand_dm, elev_dm: N x N grids over a SIDE-metre square, row-major from the north-west corner. Elevation is
  Copernicus DEM GLO-30 (a surface model: roofs and tree tops are in it). HAND is the height above the nearest
  drainage line, computed as scanner/context.py does (pysheds; a line is a cell draining at least 0.25 km2).
- water: standing water as the DEM has it (lakes, wide rivers and the sea are flat in it), one character per cell:
  0 land, 1 water, 2 water away from the shore. HAND there is 0, and around it HAND is the height above that water.
- drains: the DEM's drainage lines as [x1, y1, x2, y2, mapped, valley]. `mapped`: a mapped waterway runs within 60 m.
  `valley`: the ground rises on both sides of the line (VALLEY_M, VALLEY_SIDE_M, RUN_M). Without it the line is
  noise from roofs on flat ground (in Madureira 30% of such segments ran along a railway, 49% along a main road).
  The page draws only valley lines, dotted, and never treats a DEM-only line as water a street crosses: between
  tall buildings a street reads as a valley too (Copacabana).
- waterways, streets: OpenStreetMap, one Overpass query. Streets are the ways a person can walk.

The page does the rest in the browser: where the person is, how high that is, and the walk up to higher ground.
Nothing here is a flood forecast or a hydraulic model: HAND says where water collects, not how deep it gets.
"""
import json
import math
import os
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scanner"))
import context as C  # noqa: E402

V = 2                 # bump when the result changes, so cached results are built again
SIDE = 2200           # metres; the page asks again when the spot has less than 750 m of data on some side
CELL = 25             # metres; the DEM is 30 m, so this adds no detail (the page interpolates between cells)
N = SIDE // CELL
T_DEG = 0.02          # the terrain cache: one DEM + HAND raster per cell of this many degrees (~2.2 km)
T_HALF = 6000         # metres around the cell's centre, so the drainage lines are real ones
T_V = 3               # bump when terrain() changes
WATER_CELLS = 40      # a patch of this many DEM cells at one exact height is standing water (3.6 ha)
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]
UA = {"User-Agent": "radar-prototype/0.1 (hackathon demo; local)"}
WATERWAYS = {"river", "stream", "canal", "drain", "ditch", "tidal_channel"}   # lines of water; not a fairway, dam or lock
VALLEY_M = 5          # a DEM-only line counts where 1 in 4 cells within 90 m is this far above it...
VALLEY_SIDE_M = 4     # ...and the ground rises this much on both sides within 120 m: a valley the relief shows
RUN_M = 200           # ...for at least this many metres in one piece
NEAR_M = 250          # a point this close to the centre of a place already read is answered with that place
NO_WALK = {"motorway", "motorway_link", "construction", "proposed", "raceway", "bus_guideway", "corridor", "elevator", "platform"}
BR_LON, BR_LAT = (-74.1, -34.7), (-33.8, 5.3)
R_EARTH = 6371008.8
CACHE = Path(__file__).resolve().parent / "cache" / "flood"
OSM_DAYS = 14         # raw Overpass answers are kept this long, so a rebuild does not ask again
LOCK = threading.Lock()   # one build at a time: Planetary Computer and Overpass stay unhurried
JOBS = {}                 # key -> dict(stage=..., error=...)


def water_mask(e):
    """Standing water as the DEM has it. Copernicus GLO-30 flattens lakes, wide rivers and the sea, and nothing
    else in it is exactly flat. Returns (core, water): core cells have only equal neighbours; water adds the rim."""
    import cv2
    k = np.ones((3, 3), np.uint8)
    flat = (cv2.dilate(e, k) - cv2.erode(e, k)) < 0.02
    n, lab, stats, _ = cv2.connectedComponentsWithStats(flat.astype(np.uint8), connectivity=8)
    keep = stats[:, cv2.CC_STAT_AREA] >= WATER_CELLS
    keep[0] = False
    core = keep[lab]
    level = cv2.dilate(np.where(core, e, -1e9).astype(np.float32), k)
    return core, core | ((level > -1e8) & (e - level < 0.3))


def _terrain(lat, lon, log=print):
    """Elevation, HAND, drainage lines and standing water on the scanner's 30 m UTM grid, +-T_HALF m around a point.
    HAND is the height above whatever the cell drains to: a drainage line (0.25 km2 of catchment) or standing water."""
    os.environ.update(C.ENV)
    from rasterio.enums import Resampling
    g = C._grid(lat, lon, T_HALF)
    crs, tr, w, h, _ = g
    items = C._search({"collections": ["cop-dem-glo-30"], "intersects": {"type": "Point", "coordinates": [lon, lat]}, "limit": 4})
    from pyproj import Transformer
    T = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    lons, lats = T.transform([tr.c, tr.c + w * C.RES], [tr.f - h * C.RES, tr.f])   # the box can cross a 1-degree tile edge
    items += C._search({"collections": ["cop-dem-glo-30"], "bbox": [min(lons), min(lats), max(lons), max(lats)], "limit": 8})
    elev = np.full((h, w), np.nan, np.float32)
    for href in {it["assets"]["data"]["href"] for it in items}:
        for turn in (0, 1):
            try:
                a = C._warp(href + "?" + C._token("cop-dem-glo-30"), crs, tr, w, h, Resampling.bilinear, -32767).astype(np.float32)
                break
            except Exception:
                if turn:
                    raise
                C._tok.pop("cop-dem-glo-30", None)   # the access token lasts about an hour; a server lives longer
                time.sleep(2)
        ok = (a > -1000) & (a != 0)
        elev[ok] = a[ok]
    if not np.isfinite(elev).any():
        raise RuntimeError("no elevation here")
    if not hasattr(np, "in1d"):  # pysheds 0.5 still calls the removed numpy.in1d
        np.in1d = lambda a, b, **k: np.isin(np.ravel(a), b, **k)
    import pyproj
    from pysheds.grid import Grid
    from pysheds.sview import Raster, ViewFinder
    e = np.where(np.isfinite(elev), elev, 0).astype(np.float32)   # the sea is 0 or missing in the tiles
    core, water = water_mask(e)
    vf = ViewFinder(affine=tr, shape=e.shape, crs=pyproj.Proj(crs), nodata=np.float32(-9999))
    gr = Grid(viewfinder=vf)
    dem = gr.resolve_flats(gr.fill_depressions(gr.fill_pits(Raster(e, viewfinder=vf))))
    fdir = gr.flowdir(dem)
    acc = gr.accumulation(fdir)   # stays a Raster for compute_hand
    lines = np.asarray(acc > C.STREAM_CELLS, bool)
    mask = acc > C.STREAM_CELLS          # a Raster, as compute_hand wants
    mask[water] = True
    hand = np.asarray(gr.compute_hand(fdir, dem, mask), np.float32)
    hand[water] = 0
    # pysheds leaves a few closed hollows without a flow direction, so without HAND. Inside the box (not the cells
    # that drain off its edge) each takes the reference of the lowest cell on its rim.
    import cv2
    n, lab, stats, _ = cv2.connectedComponentsWithStats(np.isnan(hand).astype(np.uint8), connectivity=8)
    for k in range(1, n):
        x, y, bw, bh = stats[k, :4]
        if x == 0 or y == 0 or x + bw == w or y + bh == h:
            continue
        m = lab == k
        rim = cv2.dilate(m.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool) & ~m & np.isfinite(hand)
        if rim.any():
            i = np.argmin(np.where(rim, e, np.inf))
            hand[m] = np.maximum(0, e[m] - (e.flat[i] - hand.flat[i]))
    log("flood: HAND computed")
    return dict(crs=crs, tr=np.array(tr[:6], float), elev=e, hand=hand, lines=lines & ~water, core=core, water=water)


def terrain(lat, lon, log=print):
    """The terrain raster of the coarse cell this point is in, from api/cache/flood/terrain/ when it was read before.
    A nearby point then costs only the Overpass query."""
    from affine import Affine
    clat, clon = round(lat / T_DEG) * T_DEG, round(lon / T_DEG) * T_DEG
    f = CACHE / "terrain" / f"{clat:.2f}_{clon:.2f}_v{T_V}.npz"
    if f.exists():
        try:
            z = np.load(f)
            t = {k: z[k] for k in z.files}
        except Exception:
            t = None
        if t is not None:
            t["crs"], t["tr"] = str(t["crs"]), Affine(*t["tr"])
            return t
    t = _terrain(clat, clon, log)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **t)
    tmp.replace(f)
    for old in f.parent.glob(f"{clat:.2f}_{clon:.2f}_v*.npz"):   # rasters of an earlier T_V
        if old != f:
            old.unlink()
    t["tr"] = Affine(*t["tr"])
    return t


def overpass(lat, lon, half):
    """Waterways and streets from OpenStreetMap. The raw answer is kept in api/cache/flood/osm/ for OSM_DAYS."""
    f = CACHE / "osm" / f"{lat:.3f}_{lon:.3f}_{int(half)}.json"
    if f.exists() and time.time() - f.stat().st_mtime < OSM_DAYS * 86400:
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            pass
    dlat = math.degrees(half / R_EARTH)
    dlon = dlat / math.cos(math.radians(lat))
    box = f"{lat - dlat:.5f},{lon - dlon:.5f},{lat + dlat:.5f},{lon + dlon:.5f}"
    q = f'[out:json][timeout:40];(way["waterway"]({box});way["highway"]({box}););out tags geom;'
    err = None
    for turn in range(4):   # the public instances often answer 502/504 or hang under load: a few unhurried turns
        for url in OVERPASS:
            try:
                req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(), headers=UA)
                with urllib.request.urlopen(req, timeout=45 if turn else 20) as r:
                    els = json.loads(r.read())["elements"]
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(json.dumps(els, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                return els
            except Exception as ex:
                err = ex
        time.sleep(4 + 4 * turn)
    raise RuntimeError(f"overpass: {type(err).__name__}")


def _clip(pts, half):
    """The runs of a polyline that lie inside the square of +-half metres, cut at its edge."""
    runs, cur = [], []
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        t0, t1, dx, dy = 0.0, 1.0, bx - ax, by - ay
        for p, q in ((-dx, ax + half), (dx, half - ax), (-dy, ay + half), (dy, half - ay)):
            if p == 0:
                if q < 0:
                    t0 = 2.0
            elif p < 0:
                t0 = max(t0, q / p)
            else:
                t1 = min(t1, q / p)
        if t0 > t1:
            if len(cur) > 1:
                runs.append(cur)
            cur = []
            continue
        a, b = [ax + t0 * dx, ay + t0 * dy], [ax + t1 * dx, ay + t1 * dy]
        if not cur or t0 > 0:
            if len(cur) > 1:
                runs.append(cur)
            cur = [a]
        cur.append(b)
        if t1 < 1:
            runs.append(cur)
            cur = []
    if len(cur) > 1:
        runs.append(cur)
    return [[[round(x, 1), round(y, 1)] for x, y in r] for r in runs]


def build(lat, lon, place=None, log=print, stage=lambda s: None):
    from pyproj import Transformer
    stage("ruas")
    osm = overpass(lat, lon, SIDE / 2 + 80)
    stage("relevo")
    t = terrain(lat, lon, log)
    crs, tr, elev, hand = t["crs"], t["tr"], t["elev"], t["hand"]
    to_utm = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    to_ll = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    kx = math.cos(math.radians(lat)) * R_EARTH * math.pi / 180   # metres per degree of longitude
    ky = R_EARTH * math.pi / 180

    def en(la, lo):   # lat/lon -> metres east, north of the centre
        return (np.asarray(lo) - lon) * kx, (np.asarray(la) - lat) * ky

    # the grids, sampled bilinearly from the 30 m cells
    c = (np.arange(N) + .5) / N * SIDE - SIDE / 2
    E, Nn = np.meshgrid(c, -c)
    ux, uy = to_utm.transform(lon + E / kx, lat + Nn / ky)
    col, row = (ux - tr.c) / C.RES - .5, (tr.f - uy) / C.RES - .5
    j0, i0 = np.floor(col).astype(int), np.floor(row).astype(int)
    fj, fi = col - j0, row - i0

    def bil(a):
        return a[i0, j0] * (1 - fi) * (1 - fj) + a[i0, j0 + 1] * (1 - fi) * fj + a[i0 + 1, j0] * fi * (1 - fj) + a[i0 + 1, j0 + 1] * fi * fj

    G_h = bil(hand)
    G_h = np.where(np.isfinite(G_h), np.round(np.maximum(0, G_h) * 10), -1).astype(int)   # -1: no reading
    G_e = np.round(bil(elev) * 10).astype(int)
    G_w = bil(t["water"].astype(np.float32)) >= .5      # standing water, for the map
    G_c = t["core"][np.rint(row).astype(int), np.rint(col).astype(int)]   # its inside, where a street can only be a bridge
    G_h[G_w] = 0

    # drainage lines: segments between neighbouring line cells
    def cell_en(i, j):
        lo, la = to_ll.transform(tr.c + (j + .5) * C.RES, tr.f - (i + .5) * C.RES)
        x, y = en(la, lo)
        return float(x), float(y)

    lim = SIDE / 2 + 60
    drains = []
    lines = t["lines"]
    h, w = lines.shape
    cx, cy = to_utm.transform(lon, lat)
    jc, ic, m = int((cx - tr.c) / C.RES), int((tr.f - cy) / C.RES), int(lim * 1.5 / C.RES) + 2
    sub = np.zeros_like(lines)
    sub[max(0, ic - m):ic + m, max(0, jc - m):jc + m] = lines[max(0, ic - m):ic + m, max(0, jc - m):jc + m]
    for i, j in zip(*map(np.ndarray.tolist, np.nonzero(sub))):
        x, y = cell_en(i, j)
        if abs(x) > lim or abs(y) > lim:
            continue
        for di, dj in ((0, 1), (1, 0), (1, 1), (1, -1)):
            a, b = i + di, j + dj
            if 0 <= a < h and 0 <= b < w and lines[a, b]:
                if di and dj and (lines[i, b] or lines[a, j]):   # a diagonal that a straight step already joins
                    continue
                x2, y2 = cell_en(a, b)
                drains.append([round(x, 1), round(y, 1), round(x2, 1), round(y2, 1)])

    waterways, streets = [], []
    for e in osm:
        tg = e.get("tags", {})
        xs, ys = en([p["lat"] for p in e["geometry"]], [p["lon"] for p in e["geometry"]])
        pts = [[float(x), float(y)] for x, y in zip(xs, ys)]
        if "waterway" in tg:
            if tg["waterway"] not in WATERWAYS:
                continue
            for run in _clip(pts, lim):
                waterways.append(dict(name=tg.get("name"), kind=tg["waterway"], culvert=tg.get("tunnel") in ("culvert", "yes"), pts=run))
        elif tg.get("highway") not in NO_WALK and tg.get("foot") != "no" and tg.get("access") not in ("private", "no") and tg.get("area") != "yes":
            for run in _clip(pts, SIDE / 2):
                s = dict(pts=run, kind=tg["highway"])
                if tg.get("name"):
                    s["name"] = tg["name"]
                if tg.get("bridge") and tg["bridge"] != "no":
                    s["bridge"] = 1
                if tg.get("tunnel") and tg["tunnel"] not in ("no", "building_passage"):   # a passage through a building is at street level
                    s["tunnel"] = 1
                streets.append(s)

    # a DEM segment with a mapped waterway beside it: the page then trusts the mapped line for crossings
    wpts = np.array([p for wv in waterways for a, b in zip(wv["pts"], wv["pts"][1:])
                     for p in zip(np.linspace(a[0], b[0], 2 + int(math.hypot(b[0] - a[0], b[1] - a[1]) // 15)),
                                  np.linspace(a[1], b[1], 2 + int(math.hypot(b[0] - a[0], b[1] - a[1]) // 15)))] or [[1e9, 1e9]])
    def cell_of(x, y):   # metres east, north -> row, column of the 30 m raster
        u, v = to_utm.transform(lon + x / kx, lat + y / ky)
        return int((tr.f - v) / C.RES), int((u - tr.c) / C.RES)

    for d in drains:
        mx, my = (d[0] + d[2]) / 2, (d[1] + d[3]) / 2
        d.append(1 if float(np.min(np.hypot(wpts[:, 0] - mx, wpts[:, 1] - my))) <= 60 else 0)
        # on flat built ground the DEM's lines follow gaps between roofs; a real one has ground rising beside it
        i, j = cell_of(mx, my)
        win = hand[max(0, i - 3):i + 4, max(0, j - 3):j + 4]
        ln = math.hypot(d[2] - d[0], d[3] - d[1]) or 1
        nx, ny = -(d[3] - d[1]) / ln, (d[2] - d[0]) / ln          # across the line
        sides = [np.nanmax([hand[cell_of(mx + sg * nx * o, my + sg * ny * o)] for o in (60, 90, 120)]) for sg in (1, -1)]
        d.append(1 if np.nanpercentile(win, 75) >= VALLEY_M and min(sides) >= VALLEY_SIDE_M else 0)

    # a valley the relief shows runs on: short stray pieces (under RUN_M of joined segments) are dropped
    ends, group = {}, list(range(len(drains)))

    def find(a):
        while group[a] != a:
            group[a] = group[group[a]]
            a = group[a]
        return a

    for k, d in enumerate(drains):
        if d[5] and not d[4]:
            for pt in ((d[0], d[1]), (d[2], d[3])):
                if pt in ends:
                    group[find(k)] = find(ends[pt])
                ends[pt] = k
    run = {}
    for k, d in enumerate(drains):
        if d[5] and not d[4]:
            run[find(k)] = run.get(find(k), 0) + math.hypot(d[2] - d[0], d[3] - d[1])
    for k, d in enumerate(drains):
        if d[5] and not d[4] and run[find(k)] < RUN_M:
            d[5] = 0

    return dict(
        v=V, built=time.strftime("%Y-%m-%d"), center=dict(lat=lat, lon=lon), place=place, side_m=SIDE, n=N, low_m=C.LOW_HAND_M,
        hand_dm=G_h.ravel().tolist(), elev_dm=G_e.ravel().tolist(),
        water="".join("2" if k else "1" if w_ else "0" for w_, k in zip(G_w.ravel().tolist(), G_c.ravel().tolist())) if G_w.any() else None,
        drains=drains, waterways=waterways, streets=streets,
        sources=dict(dem="Copernicus DEM GLO-30", osm="© contribuidores do OpenStreetMap (ODbL)"))


# ---------- the server's side: cache, one job per point ----------

def _key(lat, lon):
    return f"{lat:.3f}_{lon:.3f}"


def status(lat, lon, place_fn=None, log=print):
    """(http code, body) for GET /flood: 200 with the result, 202 while it is being built, 422/502 otherwise."""
    if not (BR_LAT[0] <= lat <= BR_LAT[1] and BR_LON[0] <= lon <= BR_LON[1]):
        return 422, dict(status="refused", message="Este ponto fica fora do Brasil.")
    key = _key(lat, lon)
    done = CACHE / (key + ".json")
    if done.exists():
        d = json.loads(done.read_text(encoding="utf-8"))
        if d.get("v") == V:
            return 200, d
        done.unlink()
    # a place read before whose centre is close enough still has all the page needs around this point
    best = None
    for f in CACHE.glob("*.json"):
        try:
            la, lo = map(float, f.stem.split("_"))
        except ValueError:
            continue
        dist = math.hypot((la - lat) * 111195, (lo - lon) * 111195 * math.cos(math.radians(lat)))
        if dist <= NEAR_M and (best is None or dist < best[0]):
            best = (dist, f)
    if best:
        d = json.loads(best[1].read_text(encoding="utf-8"))
        if d.get("v") == V:
            return 200, d
    job = JOBS.get(key)
    if job and job.get("error"):
        del JOBS[key]   # report once; the next request starts again
        return 502, dict(status="error", message="Não deu para ler o relevo agora. Tente de novo em um minuto.")
    if not job:
        job = JOBS[key] = dict(stage="fila")

        def run():
            try:
                with LOCK:
                    place = None
                    if place_fn:
                        try:
                            place = place_fn(lat, lon)
                        except Exception:
                            place = None
                    d = build(lat, lon, place=place, log=log, stage=lambda s: job.update(stage=s))
                    CACHE.mkdir(parents=True, exist_ok=True)
                    done.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                JOBS.pop(key, None)
            except Exception as ex:
                log(f"flood failed: {type(ex).__name__}")
                job["error"] = True
        threading.Thread(target=run, daemon=True).start()
    return 202, dict(status="running", stage=job["stage"])


def main():
    if "--example" not in sys.argv:
        sys.exit(__doc__)
    d = build(-19.817, -43.955, log=lambda *a: None, place=dict(name="Venda Nova", city="Belo Horizonte", state="MG"))
    out = ROOT / "enchentes" / "example.js"
    out.parent.mkdir(exist_ok=True)
    out.write_text("// Built by api/flood.py --example. Do not edit by hand.\nwindow.FLOOD_EXAMPLE = " +
                   json.dumps(d, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(out, out.stat().st_size // 1024, "kB;", len(d["streets"]), "streets,", len(d["waterways"]), "waterways,", len(d["drains"]), "drain segments")


if __name__ == "__main__":
    main()
