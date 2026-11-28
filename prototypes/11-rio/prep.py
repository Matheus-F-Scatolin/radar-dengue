"""Prototype 11 ("Rio"): downloads the real ground of Rio de Janeiro's Zona Sul for the Blender film.

  .venv/bin/python -I prototypes/11-rio/prep.py

Writes source/ (gitignored raw answers) and data/ (compact files scene/ reads):
- data/terrain.npz   Copernicus DEM GLO-30 (Planetary Computer), a wide grid for the horizon, 30 m cells, UTM 23S.
                     GLO-30 is a surface model: towers and canopy are in it. Under dense low-lying footprints the
                     grid is lowered to the local ground (minimum filter) so the extruded buildings do not stand
                     on their own bumps.
- data/places.json  the named places of sequence.py in metres (peaks snapped to the highest ground nearby).
- data/osm.json      OpenStreetMap (ODbL): building footprints with levels/height where tagged, streets, green
                     areas, beaches, in the core box only. One Overpass query per quarter of the box.

Coordinates in data/ are metres east/north of ORIGIN. No imagery is downloaded.
"""
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "scanner"))
sys.path.insert(0, str(HERE))
import context as ctx  # noqa: E402  (STAC search, SAS token, warp)

SRC, OUT = HERE / "source", HERE / "data"
ORIGIN = (-22.9490, -43.1830)                 # lat, lon: Botafogo, between the hill and the cove
WIDE = (-43.330, -23.060, -43.010, -22.840)   # lon0, lat0, lon1, lat1: horizon terrain (Tijuca to Niteroi)
CORE = (-43.232, -22.992, -43.146, -22.922)   # buildings and streets: Corcovado to Sugarloaf, Flamengo to Copacabana
RES = 30
CRS = "EPSG:32723"
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]


def proj():
    from pyproj import Transformer
    return Transformer.from_crs("EPSG:4326", CRS, always_xy=True)


def terrain():
    from rasterio.enums import Resampling
    from rasterio.transform import from_origin
    from scipy import ndimage as ndi
    T = proj()
    ox, oy = T.transform(ORIGIN[1], ORIGIN[0])
    xs, ys = T.transform([WIDE[0], WIDE[2], WIDE[0], WIDE[2]], [WIDE[1], WIDE[1], WIDE[3], WIDE[3]])
    x0, y1 = math.floor(min(xs) / RES) * RES, math.ceil(max(ys) / RES) * RES
    w, h = int((max(xs) - x0) // RES), int((y1 - min(ys)) // RES)
    tr = from_origin(x0, y1, RES, RES)
    items = ctx._search({"collections": ["cop-dem-glo-30"], "bbox": list(WIDE), "limit": 12})
    tok = ctx._token("cop-dem-glo-30")
    elev = np.zeros((h, w), np.float32)
    for href in sorted({it["assets"]["data"]["href"] for it in items}):
        a = ctx._warp(href + "?" + tok, CRS, tr, w, h, Resampling.cubic, -32767).astype(np.float32)
        ok = a > -1000
        elev[ok] = np.where(elev[ok] == 0, a[ok], elev[ok])
        print("dem tile", href.rsplit("/", 1)[-1], flush=True)
    # water: the sea (0 in GLO-30) and exactly flat patches above it (Lagoa Rodrigo de Freitas)
    gy, gx = np.gradient(elev)
    lab, n = ndi.label(ndi.binary_opening((np.abs(gx) + np.abs(gy)) < 1e-4, iterations=2))
    big = np.flatnonzero(np.bincount(lab.ravel())[1:] > 60) + 1
    flat = ndi.binary_dilation(np.isin(lab, big), iterations=2)
    sea = ndi.binary_opening(elev <= 0.5, iterations=2) | flat
    np.savez_compressed(OUT / "terrain_raw.npz", elev=elev)
    return elev, sea, (x0 - ox, y1 - oy), (ox, oy)


MASK_RES = 3   # m, ground mask over the core box


def ground_mask(o, origin):
    """RGBA mask over the core box: R streets, G green areas, B beach, A footprints. Saved as raw uint8."""
    from rasterio import features
    from rasterio.transform import from_origin
    from scipy import ndimage as ndi
    T = proj()
    xs, ys = T.transform([CORE[0], CORE[2], CORE[0], CORE[2]], [CORE[1], CORE[1], CORE[3], CORE[3]])
    x0, y1 = min(xs) - origin[0], max(ys) - origin[1]
    w, h = int((max(xs) - min(xs)) / MASK_RES), int((max(ys) - min(ys)) / MASK_RES)
    tr = from_origin(x0, y1, MASK_RES, MASK_RES)
    width = {"motorway": 22, "trunk": 20, "primary": 16, "secondary": 13, "tertiary": 10, "residential": 7,
             "unclassified": 7, "living_street": 5, "service": 4, "pedestrian": 5}

    def burn(shapes):
        return features.rasterize(shapes, out_shape=(h, w), transform=tr, fill=0, default_value=255,
                                  dtype="uint8", all_touched=True) if shapes else np.zeros((h, w), np.uint8)

    def polys(items):
        return [{"type": "Polygon", "coordinates": [g["p"]]} for g in items
                if len(g["p"]) > 3 and g["p"][0] == g["p"][-1]]

    roads = np.zeros((h, w), np.uint8)
    for px in sorted({max(1, round(v / MASK_RES)) for v in width.values()}):   # one pass per drawn width
        lines = [{"type": "LineString", "coordinates": r["p"]} for r in o["roads"] if len(r["p"]) > 1 and not r["tn"]
                 and max(1, round(width.get(r["k"].replace("_link", ""), 6) / MASK_RES)) == px]
        if lines:
            core = burn(lines) > 0
            roads[ndi.binary_dilation(core, iterations=px // 2) if px > 1 else core] = 255
    green = burn(polys(o["green"]))
    beach = burn(polys(o["beach"]))
    foot = burn([{"type": "Polygon", "coordinates": [b["p"] + [b["p"][0]]]} for b in o["buildings"]])
    m = np.dstack([roads, green, beach, foot])
    np.save(OUT / "mask.npy", m)
    return (x0, y1, w, h)


def overpass(box):
    lon0, lat0, lon1, lat1 = box
    b = f"{lat0},{lon0},{lat1},{lon1}"
    q = f"""[out:json][timeout:170];
(way["building"]({b});relation["building"]({b});
 way["highway"~"^(motorway|trunk|primary|secondary|tertiary|residential|unclassified|living_street|service|pedestrian|motorway_link|trunk_link|primary_link)$"]({b});
 way["natural"~"^(beach|wood|sand)$"]({b});way["leisure"~"^(park|garden|pitch)$"]({b});way["landuse"~"^(forest|grass)$"]({b});
 way["aerialway"]({b});
);out body geom qt;"""
    name = SRC / ("osm_%s.json" % "_".join(f"{v:.3f}" for v in box))
    if name.exists():
        return json.loads(name.read_text())
    err = None
    for attempt in range(4):
        for url in OVERPASS:
            try:
                req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(),
                                             headers={"User-Agent": "radar-dengue-prototype/0.1"})
                with urllib.request.urlopen(req, timeout=200) as r:
                    raw = r.read()
                d = json.loads(raw)
                name.write_bytes(raw)
                return d
            except Exception as e:  # noqa: BLE001
                err = e
                print("overpass retry:", type(e).__name__, flush=True)
                time.sleep(12)
    raise RuntimeError(f"overpass: {err}")


def beach_relations():
    """Beaches mapped as multipolygon relations (Copacabana, Botafogo): one small query, outer ways stitched
    into rings. The four main queries only ask for beaches drawn as a single way."""
    name = SRC / "osm_beach_relations.json"
    if name.exists():
        d = json.loads(name.read_text())
    else:
        b = f"{CORE[1]},{CORE[0]},{CORE[3]},{CORE[2]}"
        q = f'[out:json][timeout:120];relation["natural"="beach"]({b});out body geom;'
        d = None
        for attempt in range(4):
            for url in OVERPASS:
                try:
                    req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(),
                                                 headers={"User-Agent": "radar-dengue-prototype/0.1"})
                    with urllib.request.urlopen(req, timeout=150) as r:
                        raw = r.read()
                    d = json.loads(raw)
                    name.write_bytes(raw)
                    break
                except Exception as e:  # noqa: BLE001
                    print("overpass retry:", type(e).__name__, flush=True)
                    time.sleep(10)
            if d:
                break
        if not d:
            raise RuntimeError("overpass: beach relations")
    rings = []
    for el in d["elements"]:
        ways = [[(p["lon"], p["lat"]) for p in m["geometry"]] for m in el.get("members", []) if m.get("role") in ("outer", "") and "geometry" in m]
        while ways:
            ring = ways.pop(0)
            grew = True
            while ring[0] != ring[-1] and grew:
                grew = False
                for k, w in enumerate(ways):
                    if w[0] == ring[-1]:
                        ring += w[1:]
                    elif w[-1] == ring[-1]:
                        ring += w[::-1][1:]
                    else:
                        continue
                    ways.pop(k)
                    grew = True
                    break
            if len(ring) > 3 and ring[0] == ring[-1]:
                rings.append(ring)
    return rings


def num(s):
    try:
        return float(str(s).replace(",", ".").split()[0].rstrip("m"))
    except (ValueError, IndexError):
        return None


def osm(origin):
    T = proj()
    ox, oy = origin
    lon0, lat0, lon1, lat1 = CORE
    lm, tm = (lon0 + lon1) / 2, (lat0 + lat1) / 2
    seen, out = set(), {"buildings": [], "roads": [], "green": [], "beach": [], "aerial": []}

    def ring(geom):
        x, y = T.transform([p["lon"] for p in geom], [p["lat"] for p in geom])
        return [[round(a - ox, 2), round(b - oy, 2)] for a, b in zip(x, y)]

    for box in [(lon0, lat0, lm, tm), (lm, lat0, lon1, tm), (lon0, tm, lm, lat1), (lm, tm, lon1, lat1)]:
        d = overpass(box)
        print("osm box", box, len(d["elements"]), flush=True)
        for el in d["elements"]:
            key = (el["type"], el["id"])
            if key in seen:
                continue
            seen.add(key)
            t = el.get("tags", {})
            if "building" in t:
                rings = [el["geometry"]] if el["type"] == "way" else \
                    [m["geometry"] for m in el.get("members", []) if m.get("role") == "outer" and "geometry" in m]
                for g in rings:
                    if len(g) >= 4 and g[0] == g[-1]:
                        out["buildings"].append({"p": ring(g)[:-1], "lv": num(t.get("building:levels")),
                                                 "h": num(t.get("height")), "k": t["building"]})
            elif el["type"] != "way" or "geometry" not in el:
                continue
            elif "highway" in t:
                out["roads"].append({"p": ring(el["geometry"]), "k": t["highway"], "ln": num(t.get("lanes")),
                                     "br": 1 if t.get("bridge") else 0, "tn": 1 if t.get("tunnel") else 0})
            elif "aerialway" in t:
                out["aerial"].append({"p": ring(el["geometry"]), "k": t["aerialway"]})
            elif t.get("natural") in ("beach", "sand"):
                out["beach"].append({"p": ring(el["geometry"])})
            else:
                out["green"].append({"p": ring(el["geometry"]), "k": t.get("natural") or t.get("leisure") or t.get("landuse")})
    for ring in beach_relations():
        x, y = T.transform([p[0] for p in ring], [p[1] for p in ring])
        out["beach"].append({"p": [[round(a - ox, 2), round(b - oy, 2)] for a, b in zip(x, y)]})
    return out


def main():
    SRC.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    from scipy import ndimage as ndi
    elev, sea, nw, origin = terrain()
    o = osm(origin)
    # footprint density on the DEM grid, to find where the surface model carries buildings on flat ground
    h, w = elev.shape
    dens = np.zeros((h, w), np.float32)
    for b in o["buildings"]:
        cx = sum(p[0] for p in b["p"]) / len(b["p"])
        cy = sum(p[1] for p in b["p"]) / len(b["p"])
        j, i = int((cx - nw[0]) / RES), int((nw[1] - cy) / RES)
        if 0 <= i < h and 0 <= j < w:
            dens[i, j] += 1
    built = ndi.gaussian_filter((dens > 0).astype(np.float32), 2) > 0.12
    ground = ndi.gaussian_filter(ndi.minimum_filter(elev, size=7), 1.5)
    slope = np.hypot(*np.gradient(ndi.gaussian_filter(elev, 4), RES))
    flat = built & (slope < 0.12)
    blend = ndi.gaussian_filter(flat.astype(np.float32), 2)
    fixed = elev * (1 - blend) + np.minimum(elev, ground) * blend
    # mapped beaches are land: GLO-30 reads low sand as sea level, which would put it under the water plane
    from rasterio import features
    from rasterio.transform import from_origin
    sand = features.rasterize([{"type": "Polygon", "coordinates": [b["p"]]} for b in o["beach"] if len(b["p"]) > 3 and b["p"][0] == b["p"][-1]],
                              out_shape=(h, w), transform=from_origin(nw[0], nw[1], RES, RES), fill=0, default_value=1, dtype="uint8", all_touched=True) > 0
    sea &= ~sand
    # the sea floor sits under the water plane, so the shore is a clean intersection: shallow at the shore,
    # deep farther out (two surfaces 4 m apart flicker when seen from kilometres away)
    off = ndi.distance_transform_edt(sea)
    fixed[sea] = -np.clip(1.5 + off[sea] * 4.0, 1.5, 40.0)
    fixed = np.where(sea, fixed, np.maximum(fixed, 0.6))
    fixed[sand] = np.maximum(fixed[sand], 1.6)
    # heights: the tag where there is one; otherwise the surface model's height over the lowered ground around
    # the footprint (a 30 m mean, so it reads low for a lone tower), floored by a guess from the footprint area
    over = ndi.maximum_filter(np.clip(elev - fixed, 0, 120), size=3)
    rng = np.random.default_rng(7)
    for b in o["buildings"]:
        p = np.array(b["p"])
        cx, cy = p.mean(0)
        area = 0.5 * abs(np.dot(p[:, 0], np.roll(p[:, 1], 1)) - np.dot(p[:, 1], np.roll(p[:, 0], 1)))
        j, i = int((cx - nw[0]) / RES), int((nw[1] - cy) / RES)
        inside = 0 <= i < h and 0 <= j < w
        dsm = float(over[i, j]) if inside else 0.0
        hill = float(slope[i, j]) if inside else 0.0
        if b["h"]:
            hh = b["h"]
        elif b["lv"]:
            hh = b["lv"] * 3.1 + 1
        else:
            guess = 3.2 * (1 + (area > 45) + (area > 110) * rng.integers(0, 3) + (area > 320) * rng.integers(2, 7))
            hh = max(guess, 1.25 * dsm * (area > 150)) if hill < 0.2 else min(guess, 10.0)
        b["h"] = round(float(np.clip(hh, 3.0, 160.0)), 1)
        b["a"] = round(float(area), 1)
        b["z"] = round(float(fixed[i, j]) if inside else 0.0, 1)
        b["s"] = round(hill, 3)
    box = ground_mask(o, origin)
    np.savez_compressed(OUT / "terrain.npz", elev=fixed.astype(np.float32), sea=sea, nw=np.array(nw), res=RES,
                        built=blend.astype(np.float32), mask_box=np.array(box, np.float64), mask_res=MASK_RES)
    (OUT / "osm.json").write_text(json.dumps(o, separators=(",", ":")))
    # named places (sequence.PLACES) in metres from the origin; peaks snap to the highest ground nearby
    import sequence
    T = proj()
    places = {}
    for name, (lat, lon, snap) in sequence.PLACES.items():
        x, y = T.transform(lon, lat)
        x, y = x - origin[0], y - origin[1]
        if snap:
            j0, i0, r = int((x - nw[0]) / RES), int((nw[1] - y) / RES), int(snap[1] / RES)
            win = fixed[i0 - r:i0 + r + 1, j0 - r:j0 + r + 1]
            di, dj = np.unravel_index(np.argmax(win), win.shape)
            x, y = nw[0] + (j0 - r + dj + 0.5) * RES, nw[1] - (i0 - r + di + 0.5) * RES
        places[name] = [round(float(x), 1), round(float(y), 1)]
    (OUT / "places.json").write_text(json.dumps(places, indent=1))
    print({k: len(v) for k, v in o.items()}, "terrain", elev.shape, "max", float(elev.max()))
    lv = [b for b in o["buildings"] if b["lv"] or b["h"]]
    print("buildings with levels or height:", len(lv))


if __name__ == "__main__":
    main()
