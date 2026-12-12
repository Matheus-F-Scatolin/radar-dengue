"""Candidate Aedes breeding sites around one point, from imagery and OpenStreetMap.

Run: .venv/bin/python scanner/scan.py LAT LON [--radius 500] [--out DIR]
     [--zoom auto|18|19] [--no-s2] [--no-osm] [--no-context] [--no-classifier] [--no-detector] [--no-places]

Sources, each optional except the first:
  1. Esri World Imagery tiles at the deepest zoom Esri's tilemap has for the square: 19 (~0.28 m/px) where it
     can, else 18 (~0.56 m/px) or less; a tile Esri has no picture for is cut from the nearest level above:
     a. pools and water tanks from two trained RF-DETR detectors (detector/, trained on UFMG's
        BH-Pools / BH-WaterTanks; zoom 19 only);
     b. blue tarps, only with --tarps: colour detection, then a crop classifier (classifier/, RemoteCLIP +
        logistic regression) that keeps tarps; a tarp hit on a detector hit is dropped. Off by default:
        mostly noise in the test scans (README).
     Without the detectors (zoom below 19, --no-detector, or torch / rfdetr / weights missing) pools and open
     tanks come from the colour detection + classifier as before; without the classifier, from the colour
     rule alone. Capture date read from Esri's metadata.
  2. Sentinel-2 L2A, latest scene in the last 120 days with a clear sky over the circle (Microsoft
     Planetary Computer): open water from NDWI/MNDWI, rivers split from ponds by shape.
  3. OpenStreetMap via Overpass: the "pontos estrategicos" the health service visits every 15 days
     (tyre shops, scrap yards, recycling centres, cemeteries, building sites, landfills).
  4. Business registers (places.py): PBH alvarás in Belo Horizonte, Overture Maps Places elsewhere. These
     and the OSM points go under "strategic" in sites.json; the OSM points also stay in "sites".

Plus the area context (context.py): surface heat (Landsat) and houses on low ground by a stream (DEM).

Writes to --out (default scanner/out/<lat>_<lon>_<radius>m/):
  sites.json (everything, plus run metadata and "contexto"), sites.csv, sites.kml, map.jpg, gallery.jpg,
  gallery_dropped.jpg (candidates the classifier dropped), context.png
Tiles are cached in scanner/cache/ and reused across runs.
"""
import argparse
import concurrent.futures as cf
import csv
import datetime as dt
import functools
import json
import math
import os
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
CACHE = HERE / "cache"
UA = {"User-Agent": "radar-dengue-prototype/0.1"}
ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer"
STAC = "https://planetarycomputer.microsoft.com/api/stac/v1"
# Open municipal orthophotos, used instead of Esri where a city publishes one. res_m is what the service returns,
# measured on its pictures: Rio 15 cm; GeoSampa about 40 cm whatever is asked (the survey is 10 cm, its WMS is not),
# and true orthophotos (a roof sits where it is; no building lean). Both were in the detector eval set
# (git history, commit ab09525). bbox is south, west, north, east of the municipality; a point inside it that the
# service does not cover falls back to Esri. RADAR_IMAGERY=esri turns them off.
ORTHO = {
    "geosampa": dict(
        bbox=(-24.01, -46.83, -23.35, -46.36), kind="wms", layer="ORTO_RGB_2020",
        url="https://raster.geosampa.prefeitura.sp.gov.br/geoserver/geoportal/wms",
        date="2020", res_m=0.40, label="Ortofoto 2020, Prefeitura de São Paulo (GeoSampa)",
        credit="Ortofoto 2020 © Prefeitura de São Paulo, GeoSampa (CC BY-SA 4.0)"),
    "ipp-rio": dict(
        bbox=(-23.09, -43.80, -22.74, -43.09), kind="arcgis",
        url="https://pgeo3.rio.rj.gov.br/arcgis/rest/services/Imagens/Mosaico_2024/ImageServer/exportImage",
        date="2024", res_m=0.15, label="Mosaico 2024, Instituto Pereira Passos (Prefeitura do Rio)",
        credit="Mosaico 2024 © Instituto Pereira Passos, Prefeitura do Rio (CC BY 4.0)"),
}
ORTHO_CHUNK = 4      # zoom-z tiles per side of one request: 1024 px at z, asked at twice that and area-averaged
M_WORLD = 2 * math.pi * 6378137.0
# One instance. The fallback overpass.private.coffee never answered in the speed tests (26 Nov 2026), and the old
# policy (3 tries x 90 s on each instance) made a failed OSM lookup cost 274 s (bench in git history, ab09525).
OVERPASS = ["https://overpass-api.de/api/interpreter"]
# Pool colour check: mean blue minus red on the blob core, after a gray-world white balance of the whole
# mosaic (images from different sensors and seasons have different casts). Set on 94 hand-labelled hits
# in two images; see findings.md.
POOL_B_R = 80

# What each kind means for the person who receives the list. priority: 1 high, 2 medium, 3 low.
KINDS = {
    "pool":        dict(prio=1, rotulo="Piscina", checar="Está tratada? Piscina sem cloro ou abandonada vira criadouro grande."),
    "tank":        dict(prio=1, rotulo="Caixa d'água aberta ou piscina pequena", checar="Tem tampa? Caixa d'água destampada é criadouro clássico."),
    "water_tank":  dict(prio=2, rotulo="Caixa d'água", checar="Está tampada? A imagem não mostra se tem tampa; caixa sem tampa ou com tampa quebrada vira criadouro."),
    "tyres":       dict(prio=1, rotulo="Borracharia", checar="Pneus guardados ao ar livre acumulam água."),
    "scrap_yard":  dict(prio=1, rotulo="Ferro-velho / sucata", checar="Sucata ao ar livre acumula água em muitos recipientes."),
    "recycling":   dict(prio=1, rotulo="Depósito de reciclagem ou resíduos", checar="Recipientes ou lixo guardados ao ar livre."),
    "cemetery":    dict(prio=1, rotulo="Cemitério", checar="Vasos de flores com água nos túmulos."),
    "landfill":    dict(prio=1, rotulo="Área de resíduos mapeada", checar="Lixo exposto acumula água."),
    "construction": dict(prio=2, rotulo="Possível obra", checar="Lajes, tonéis e materiais expostos acumulam água; pior se a obra está parada."),
    "brownfield":  dict(prio=2, rotulo="Terreno abandonado", checar="Entulho e lixo descartado."),
    "car_repair":  dict(prio=2, rotulo="Oficina mecânica", checar="Pneus e peças ao ar livre."),
    "tarp":        dict(prio=2, rotulo="Lona azul / cobertura plástica", checar="Dobras da lona prendem água da chuva. Pode ser telhado azul (confirmar)."),
    "pond":        dict(prio=3, rotulo="Lagoa / represa", checar="Água grande e aberta raramente cria Aedes; olhar só margens paradas e entulho em volta."),
}


# ---------- geometry ----------

def global_px(lat, lon, z):
    n = 2 ** z * 256
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def global_ll(x, y, z):
    n = 2 ** z * 256
    lon = x / n * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    return lat, lon


def dist_m(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2
    return 2 * 6371008.8 * math.asin(math.sqrt(a))


def bbox(lat, lon, r):
    dlat = r / 111320
    dlon = r / (111320 * math.cos(math.radians(lat)))
    return lat - dlat, lon - dlon, lat + dlat, lon + dlon


# ---------- http ----------

def get(url, data=None, timeout=60, headers=None, tries=3):
    h = dict(UA, **(headers or {}))
    req = urllib.request.Request(url, data=data, headers=h)
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception:
            if attempt == tries - 1:
                raise


def overpass(body, timeout=90, fast_fail_s=10, backoff_s=3):
    """POST an Overpass query. overpass-api.de answers 502/504 in under a second when busy and takes 31 to 57 s
    when it answers: a fast error is tried once more after backoff_s; a timeout is not retried (another 90 s)."""
    for i, url in enumerate(OVERPASS):
        for attempt in range(2):
            t0 = time.monotonic()
            try:
                return get(url, body, timeout=timeout, tries=1)
            except Exception:
                if attempt == 1 or time.monotonic() - t0 > fast_fail_s:
                    if i == len(OVERPASS) - 1:
                        raise
                    break
                time.sleep(backoff_s)


def get_json(url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    return json.loads(get(url, data, headers={"Content-Type": "application/json"} if body else None))


# ---------- 1. imagery ----------

def esri_metadata(lat, lon):
    """Capture date and resolution of the Esri imagery at this point (layer 10 covers zoom 12-18/19)."""
    q = urllib.parse.urlencode(dict(geometry=f"{lon},{lat}", geometryType="esriGeometryPoint", inSR=4326,
                                    spatialRel="esriSpatialRelIntersects", returnGeometry="false", f="json",
                                    outFields="SRC_DATE2,SRC_RES,NICE_DESC,MaxMapLevel"))
    try:
        feats = get_json(f"{ESRI}/10/query?{q}").get("features", [])
    except Exception:
        return {}
    if not feats:
        return {}
    a = feats[0]["attributes"]
    d = dt.datetime.fromtimestamp(a["SRC_DATE2"] / 1000, dt.timezone.utc).date().isoformat() if a.get("SRC_DATE2") else None
    return dict(date=d, source_res_m=a.get("SRC_RES"), provider=a.get("NICE_DESC"), max_level=a.get("MaxMapLevel"))


# Margin of the mosaic beyond the scan radius, metres. The demo's aerial square (api/server.py aerial_square) is
# (r + MOSAIC_MARGIN_M) each side of the centre, so the mosaic holds all of it and aerial.jpg is never stretched;
# it also covers the gallery crops at the edge.
MOSAIC_MARGIN_M = 60


def tile_range(lat, lon, r, z):
    """Zoom-z tiles (tx0, ty0, tx1, ty1, inclusive) of the mosaic around a point: r plus MOSAIC_MARGIN_M, rounded
    out to whole tiles."""
    s, w, n, e = bbox(lat, lon, r + MOSAIC_MARGIN_M)
    gx0, gy0 = global_px(n, w, z)
    gx1, gy1 = global_px(s, e, z)
    return int(gx0 // 256), int(gy0 // 256), int(gx1 // 256), int(gy1 // 256)


def esri_tilemap(z, tx0, ty0, tx1, ty1):
    """Which zoom-z tiles of the range Esri has a picture for: a (rows, cols) bool array, or None when the tilemap
    does not answer. For the others the tile service sends its grey "Map data not yet available" tile. The demo's
    map reads the same tilemap (demo/app.js, esriHas)."""
    h, w = ty1 - ty0 + 1, tx1 - tx0 + 1
    try:
        j = get_json(f"{ESRI}/tilemap/{z}/{ty0}/{tx0}/{h}/{w}")
        L, data = j["location"], j["data"]
        got = np.array(data, bool).reshape(L["height"], L["width"])
    except Exception:
        return None
    a = np.ones((h, w), bool)   # a tile outside the window it answers for: assumed present, as the app does
    r0, c0 = L["top"] - ty0, L["left"] - tx0
    ra, rb, ca, cb = max(r0, 0), min(r0 + got.shape[0], h), max(c0, 0), min(c0 + got.shape[1], w)
    if ra < rb and ca < cb:
        a[ra:rb, ca:cb] = got[ra - r0:rb - r0, ca - c0:cb - c0]
    return a


def esri_zoom(lat, lon, r, top=19, bottom=16):
    """(zoom, share): the deepest zoom from `top` down at which Esri's tilemap has a picture for at least half of
    the scan's tiles, and that share; `bottom` if none does. (None, None) when the tilemap does not answer.
    Esri's metadata (MaxMapLevel) is not used for this: it is missing in parts of the Northeast where zoom 18 and
    19 exist, and where neither does, and it said 18 over central Fortaleza, which has 19 (30 Nov 2026)."""
    for z in range(top, bottom - 1, -1):
        m = esri_tilemap(z, *tile_range(lat, lon, r, z))
        if m is None:
            return None, None
        if m.mean() >= 0.5 or z == bottom:
            return z, round(float(m.mean()), 3)


def esri_blank(t):
    """Esri's "Map data not yet available" tile: flat light grey (about 205 in each channel, std about 5) with
    faint text. A cloud is brighter; real ground is not that flat and neutral."""
    if t is None:
        return False
    m = t.reshape(-1, 3).mean(0)
    return float(t.std()) < 8 and 195 < float(m.mean()) < 215 and float(np.ptp(m)) < 2


def esri_tile(z, x, y):
    """Path of one Esri tile, fetched once into scanner/cache/esri<z>/."""
    p = CACHE / f"esri{z}" / f"{x}_{y}.jpg"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(f".{threading.get_ident()}.tmp")
        tmp.write_bytes(get(f"{ESRI}/tile/{z}/{y}/{x}"))
        tmp.replace(p)
    return p


def esri_fill(z, x, y, up=3):
    """Zoom-z tile (x, y) cut from the nearest of the `up` levels above that has a picture there, enlarged to
    256 px; None if none has. Each parent is one cached tile shared by its children."""
    for k in range(1, up + 1):
        t = cv2.imread(str(esri_tile(z - k, x >> k, y >> k)))
        if t is None or esri_blank(t):
            continue
        s = 256 >> k
        cx, cy = (x - ((x >> k) << k)) * s, (y - ((y >> k) << k)) * s
        return cv2.resize(t[cy:cy + s, cx:cx + s], (256, 256), interpolation=cv2.INTER_CUBIC)
    return None


def ortho_source(lat, lon):
    """The municipal orthophoto that may cover this point, or None (Esri)."""
    if os.environ.get("RADAR_IMAGERY", "auto").lower() == "esri":
        return None
    for name, o in ORTHO.items():
        s, w, n, e = o["bbox"]
        if s <= lat <= n and w <= lon <= e:
            return name
    return None


_SSL = None


def _ssl_ctx():
    """GeoSampa's chain (Sectigo) is valid but missing from some Python stores: verify with certifi when present."""
    global _SSL
    if _SSL is None:
        try:
            import certifi
            _SSL = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            _SSL = ssl.create_default_context()
    return _SSL


def ortho_image(source, x0, y0, x1, y1, w, h):
    """One picture from a municipal orthophoto service: a Web Mercator box in metres, w x h pixels. BGR array."""
    o = ORTHO[source]
    if o["kind"] == "wms":
        q = dict(SERVICE="WMS", REQUEST="GetMap", VERSION="1.1.1", LAYERS=o["layer"], STYLES="", SRS="EPSG:3857",
                 FORMAT="image/jpeg", WIDTH=w, HEIGHT=h, BBOX=f"{x0},{y0},{x1},{y1}")
    else:
        q = dict(bbox=f"{x0},{y0},{x1},{y1}", bboxSR=3857, imageSR=3857, size=f"{w},{h}", format="jpg", f="image")
    req = urllib.request.Request(o["url"] + "?" + urllib.parse.urlencode(q), headers=UA)
    for attempt in range(2):   # fail soon: a scan falls back to Esri when the city's server does not answer
        try:
            with urllib.request.urlopen(req, timeout=25, context=_ssl_ctx()) as r:
                data = r.read()
            break
        except Exception:
            if attempt == 1:
                raise
            time.sleep(2)
    im = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if im is None:
        raise RuntimeError(f"{source}: the service did not return an image")
    return im, data


def merc_m(lat, lon):
    """Web Mercator metres of a point."""
    return lon / 360 * M_WORLD, math.asinh(math.tan(math.radians(lat))) / (2 * math.pi) * M_WORLD


def ortho_chunk(source, z, cx, cy, fetch=True):
    """Path of one cached request: ORTHO_CHUNK zoom-z tiles a side, at twice the pixels (the zoom z+1 grid).
    Fetched once. Everything shown later (mosaic, close-ups, detail tiles) is cut from these files, so a scan
    costs the city's server about 25 requests and looking at it costs none. fetch=False: None when the chunk
    is not cached, and nothing is asked of the city (the server's detail tiles, whose x/y anyone can choose)."""
    n, c = 2 ** z, ORTHO_CHUNK
    p = CACHE / f"{source}{z}" / f"{cx}_{cy}.jpg"
    if not p.exists():
        if not fetch:
            return None
        with _CHUNK_LOCK:
            if not p.exists():
                p.parent.mkdir(parents=True, exist_ok=True)
                x0, x1 = cx * c / n * M_WORLD - M_WORLD / 2, (cx + 1) * c / n * M_WORLD - M_WORLD / 2
                y1, y0 = M_WORLD / 2 - cy * c / n * M_WORLD, M_WORLD / 2 - (cy + 1) * c / n * M_WORLD
                _, data = ortho_image(source, x0, y0, x1, y1, 512 * c, 512 * c)
                tmp = p.with_suffix(".tmp")
                tmp.write_bytes(data)
                tmp.replace(p)
                time.sleep(0.3)   # unhurried: these are public municipal servers
    return p


_CHUNK_LOCK = threading.Lock()   # one request at a time to an orthophoto service


def _chunk_px(source, z, cx, cy, fetch=True):
    p = ortho_chunk(source, z, cx, cy, fetch)
    return None if p is None else _chunk_read(str(p))   # a missing chunk is not remembered: a scan may fetch it


@functools.lru_cache(maxsize=12)
def _chunk_read(path):
    return cv2.imread(path)


def ortho_cut(source, z, x0, y0, w, h, fetch=True):
    """w x h pixels of the zoom z+1 global pixel grid, from (x0, y0), cut from the cached chunks of zoom z.
    fetch=False: None when a chunk it needs is not cached; never a request to the city."""
    side = 512 * ORTHO_CHUNK
    out = np.zeros((h, w, 3), np.uint8)
    for cx in range(x0 // side, (x0 + w - 1) // side + 1):
        for cy in range(y0 // side, (y0 + h - 1) // side + 1):
            t = _chunk_px(source, z, cx, cy, fetch)
            if t is None:
                if not fetch:
                    return None
                continue
            ax, ay = max(x0, cx * side), max(y0, cy * side)
            bx, by = min(x0 + w, (cx + 1) * side), min(y0 + h, (cy + 1) * side)
            out[ay - y0:by - y0, ax - x0:bx - x0] = t[ay - cy * side:by - cy * side, ax - cx * side:bx - cx * side]
    return out


def ortho_patch(source, lat, lon, half_m, z=19):
    """A close-up from the cached chunks at their own pixel size (half the zoom-z one): (2 * half_m) m of ground."""
    gx, gy = global_px(lat, lon, z + 1)
    r = int(half_m / (156543.03392 * math.cos(math.radians(lat)) / 2 ** (z + 1)))
    im = ortho_cut(source, z, int(gx) - r, int(gy) - r, 2 * r, 2 * r)
    # The services resample by nearest neighbour, which leaves stair-steps on every edge: a very light blur
    # (0.6 px) hides them before the close-up is enlarged. It removes no detail a 14 cm pixel holds.
    if im.size:
        im = cv2.GaussianBlur(im, (0, 0), 0.6)
    return im


def ortho_mosaic(source, tx0, ty0, tx1, ty1, z):
    """The zoom-z tile range from an orthophoto service, on the same pixel grid as the Esri mosaic. Each request
    is ORTHO_CHUNK tiles a side, asked at twice the pixels and area-averaged here (the services resample by
    nearest neighbour). Raises ValueError when the service has no picture for part of the range."""
    c, side = ORTHO_CHUNK, 256 * ORTHO_CHUNK
    chunks = [(cx, cy) for cx in range(tx0 // c, tx1 // c + 1) for cy in range(ty0 // c, ty1 // c + 1)]
    cx0, cy0 = tx0 // c, ty0 // c
    big = np.zeros(((ty1 // c - cy0 + 1) * side, (tx1 // c - cx0 + 1) * side, 3), np.uint8)
    mid, flat = ((tx0 + tx1) // 2 // c, (ty0 + ty1) // 2 // c), 0
    for cx, cy in chunks:
        t = cv2.imread(str(ortho_chunk(source, z, cx, cy)))
        if t is None or float(t.std()) < 3:   # a flat picture: outside the survey, or open sea
            flat += 1
            if (cx, cy) == mid or flat > len(chunks) // 2:
                raise ValueError(f"{source}: no coverage here")
            continue
        big[(cy - cy0) * side:(cy - cy0 + 1) * side, (cx - cx0) * side:(cx - cx0 + 1) * side] = \
            cv2.resize(t, (side, side), interpolation=cv2.INTER_AREA)
    ox, oy = (tx0 - cx0 * c) * 256, (ty0 - cy0 * c) * 256
    return big[oy:oy + (ty1 - ty0 + 1) * 256, ox:ox + (tx1 - tx0 + 1) * 256].copy(), len(chunks)


def mosaic(lat, lon, r, z, source=None):
    """source: None or "esri" for Esri tiles, or a key of ORTHO. An Esri tile with no picture (the grey "Map
    data not yet available" tile) is cut from the nearest level above (esri_fill), or left black."""
    tx0, ty0, tx1, ty1 = tile_range(lat, lon, r, z)
    if source in ORTHO:
        im, nreq = ortho_mosaic(source, tx0, ty0, tx1, ty1, z)
        return im, tx0 * 256, ty0 * 256, nreq

    def fetch(t):
        x, y = t
        im = cv2.imread(str(esri_tile(z, x, y)))
        return esri_fill(z, x, y) if esri_blank(im) else im

    tiles = [(x, y) for x in range(tx0, tx1 + 1) for y in range(ty0, ty1 + 1)]
    with cf.ThreadPoolExecutor(12) as ex:
        got = list(ex.map(fetch, tiles))
    im = np.zeros(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256, 3), np.uint8)
    for (x, y), t in zip(tiles, got):
        if t is not None:
            im[(y - ty0) * 256:(y - ty0 + 1) * 256, (x - tx0) * 256:(x - tx0 + 1) * 256] = t
    return im, tx0 * 256, ty0 * 256, len(tiles)


def gray_world(im):
    """Per-channel gain (BGR) that makes the image's mean colour neutral."""
    valid = im.reshape(-1, 3)[::7].astype(float)
    valid = valid[valid.sum(1) > 0].mean(0)
    return valid.mean() / valid


def detect(im, ox, oy, z, mpp, gain=None):
    """Colour blobs: pool cyan and tarp blue. Thresholds from the Brumadinho run, areas in m2."""
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)
    b, g, r = [c.astype(np.int16) for c in cv2.split(im)]
    pool = ((h >= 84) & (h <= 104) & (s >= 35) & (v >= 105) & (b - r >= 25) & (g - r >= 15)).astype(np.uint8)
    blue = ((h > 104) & (h <= 125) & (s >= 60) & (v >= 70) & (b - r >= 35)).astype(np.uint8)
    px_area = mpp ** 2
    if gain is None:
        gain = gray_world(im)  # white balance; callers scanning many blocks pass one gain per image source
    out = []
    for mask, kind in ((pool, "pool"), (blue, "tarp")):
        m = cv2.morphologyEx(mask * 255, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        n, lab, st, cen = cv2.connectedComponentsWithStats(m)
        for i in range(1, n):
            x, y, w, hh, a = st[i]
            am = a * px_area
            if am < 2.5 or am > 2500 or max(w, hh) / max(1, min(w, hh)) > 6:
                continue
            cx, cy = cen[i]
            lat, lon = global_ll(ox + cx, oy + cy, z)
            o = dict(kind=kind, lat=round(lat, 6), lon=round(lon, 6), area_m2=round(am, 1),
                     px=int(cx), py=int(cy), fill=round(a / (w * hh), 2))
            if kind == "pool":
                # Grey-blue roofs, glass and solar panels pass the per-pixel hue test; pool water is
                # much bluer than red once the image cast is removed.
                R = max(1, int(math.sqrt(am) / mpp / 3))
                core = im[max(0, int(cy) - R):int(cy) + R + 1, max(0, int(cx) - R):int(cx) + R + 1].reshape(-1, 3) * gain
                o["b_r"] = int((core[:, 0] - core[:, 2]).mean())
                if am < 6:
                    o["kind"] = "tank"
            if kind == "tarp":
                # Shadows inside tree canopy and solar panels come out dark blue; real tarps and
                # painted roofs are brighter. In Brumadinho the four canopy false hits had mean V 73-95,
                # the rest 110+.
                o["v_mean"] = int(v[y:y + hh, x:x + w][lab[y:y + hh, x:x + w] == i].mean())
            out.append(o)
    return out


def dedupe(items, min_m):
    items = sorted(items, key=lambda o: -o["area_m2"])
    keep = []
    for o in items:
        if all(dist_m(o["lat"], o["lon"], k["lat"], k["lon"]) > min_m for k in keep):
            keep.append(o)
    return keep


# Second stage: a crop classifier on every colour candidate (scanner/classifier/, README there).
# Trained on zoom-19 crops only; at zoom 18 (0.56 m/px) the scan keeps the colour rule, because the one
# coarse city in the eval set (Recife, 0.5 m native) did not transfer.
CLASS_TO_KIND = {"pool": "pool", "water_tank": "tank", "tarp": "tarp"}
_STAGE2 = None


def classifier_model():
    """classifier/stage2.py, loaded by path once per process. Raises if torch, open_clip or weights are missing."""
    global _STAGE2
    if _STAGE2 is None:
        import importlib.util
        import logging
        logging.getLogger("open_clip").setLevel(logging.ERROR)  # "initialized randomly" before weights load
        spec = importlib.util.spec_from_file_location("radar_stage2", HERE / "classifier" / "stage2.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _STAGE2 = mod.load()
    return _STAGE2


def classify_candidates(im, z, mpp, pools_all, tarps_all, log=print):
    """(kept sites, meta) from every pool/tank and tarp candidate, with no colour cuts. kept is None when the
    classifier cannot run; the caller then keeps the colour rule."""
    import time
    if z < 19:
        return None, dict(used=False, skipped=f"zoom {z}: classifier trained on zoom-19 crops only; colour rule used")
    t0 = time.monotonic()
    try:
        clf = classifier_model()
    except Exception as ex:
        return None, dict(used=False, error=repr(ex)[:300] + "; colour rule used")
    t_load = time.monotonic() - t0
    cands = dedupe(pools_all + tarps_all, 8)  # a blob can pass both hue tests: keep the larger hit
    res = clf.classify(im, [(o["px"], o["py"]) for o in cands], mpp) if cands else []
    kept, by_label, rule_keeps, agree = [], {}, 0, 0
    for o, (label, p, p_target) in zip(cands, res):
        o["det_kind"] = o["kind"]
        o["classifier"] = dict(label=label, p=p, p_target=p_target)
        by_label[label] = by_label.get(label, 0) + 1
        rule = o["b_r"] >= POOL_B_R if "b_r" in o else o["v_mean"] >= 100
        rule_keeps += rule
        agree += rule == (label in CLASS_TO_KIND)
        if label in CLASS_TO_KIND:
            o["kind"] = CLASS_TO_KIND[label]
            kept.append(o)
    info = dict(used=True, model_id=clf.model_id, device=clf.dev, candidates=len(cands), kept=len(kept),
                dropped=len(cands) - len(kept), by_label=by_label, colour_rule_would_keep=rule_keeps,
                agrees_with_colour_rule=agree, seconds=round(time.monotonic() - t0, 1),
                seconds_model_load=round(t_load, 1))
    log(f"classifier {clf.model_id}: kept {len(kept)} of {len(cands)} candidates {by_label} "
        f"(colour rule would keep {rule_keeps}), {info['seconds']} s")
    return kept, info


# Trained detectors (scanner/detector/, README there): RF-DETR Small, one model per class, trained on UFMG's
# BH-Pools / BH-WaterTanks (Google Earth imagery resampled to 0.28 m/px). At zoom 19 they are the source of
# pools and water tanks; the colour detector + classifier then only supplies tarps. Not used at zoom 18.
DETECTOR_RUNS = [HERE / "detector" / "runs" / "pools028", HERE / "detector" / "runs" / "tanks028"]
DETECTOR_THRESHOLD = 0.4  # as in the five-city detector eval (detector/README.md); not tuned
DETECTOR_CREDIT = "Imagens © Google Earth (dados de treino) · UFMG BH-Pools/BH-WaterTanks"
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
DETECTOR_SAME_M = 3  # a colour hit this close to a detector hit is the same object
_DETECTOR = None
_DETECTOR_LOCK = threading.Lock()  # the API's start-up warm-up and a scan may ask at once: load once, the other waits


def detector_model():
    """detector/infer.py's Detector with both runs, loaded once per process. Raises if torch, rfdetr or the
    weights are missing. Thread-safe: a second caller waits for the first one's load."""
    global _DETECTOR
    if _DETECTOR is not None:
        return _DETECTOR
    with _DETECTOR_LOCK:
        if _DETECTOR is not None:
            return _DETECTOR
        import importlib.util
        import logging
        import os
        os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
        for r in DETECTOR_RUNS:
            for f in ("checkpoint_best_total.pth", "detector_meta.json"):
                if not (r / f).exists():
                    raise FileNotFoundError(f"detector weights missing: {r.name}/{f}")
        logging.getLogger("rf-detr").setLevel(logging.ERROR)  # "not optimized for inference" on every load
        spec = importlib.util.spec_from_file_location("radar_detector_infer", HERE / "detector" / "infer.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _DETECTOR = mod.Detector([str(r) for r in DETECTOR_RUNS], threshold=DETECTOR_THRESHOLD)
    return _DETECTOR


# The detectors on a Modal GPU (deploy/modal_detector.py): set RADAR_MODAL_APP to the deployed app's name, with
# MODAL_TOKEN_ID / MODAL_TOKEN_SECRET in the environment. Unset, they run here. Any failure or a reply slower than
# RADAR_MODAL_TIMEOUT seconds runs them here instead, so a scan never depends on Modal.
MODAL_APP = os.environ.get("RADAR_MODAL_APP", "").strip()
MODAL_TIMEOUT_S = float(os.environ.get("RADAR_MODAL_TIMEOUT", "60"))


def _modal_detector():
    import modal
    return modal.Cls.from_name(MODAL_APP, "Detector")()


def modal_warm(log=print):
    """Ask Modal for a GPU container now, so its models load while the mosaic and the other sources download.
    Returns at once; the request runs in a thread and a failure is only logged (run_detector then falls back)."""
    if not MODAL_APP:
        return

    def go():
        try:
            _modal_detector().ping.spawn()
        except Exception as ex:
            log(f"modal warm-up failed: {type(ex).__name__}")
    threading.Thread(target=go, daemon=True, name="modal-warm").start()


def _modal_detect(im, ox, oy, z, mpp, center, radius):
    """The remote detect(): sends the cached Esri tiles the mosaic was built from (scan.mosaic), not the mosaic;
    a blank tile, which the mosaic filled from a level above (esri_fill), goes as that block of the mosaic.
    Raises when a tile is missing from the cache or Modal fails or is too slow."""
    tx0, ty0 = ox // 256, oy // 256
    tiles = []
    d = CACHE / f"esri{z}"
    for row in range(im.shape[0] // 256):
        for col in range(im.shape[1] // 256):
            p = d / f"{tx0 + col}_{ty0 + row}.jpg"
            if not p.exists():
                raise FileNotFoundError(f"tile {p.name} not in the cache")
            data = p.read_bytes()
            if esri_blank(cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)):
                data = cv2.imencode(".jpg", im[row * 256:(row + 1) * 256, col * 256:(col + 1) * 256],
                                    [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tobytes()
            tiles.append((col, row, data))
    call = _modal_detector().detect.spawn(tiles, list(im.shape), ox, oy, z, mpp, center=center, radius=radius,
                                          stop_after=True)
    try:
        return call.get(timeout=MODAL_TIMEOUT_S)
    except BaseException:
        try:
            call.cancel()
        except Exception:
            pass
        raise


def run_detector(im, ox, oy, z, mpp, log=print, center=None, radius=None, on_run=None):
    """(hits, meta). hits is None when the detector cannot run; the caller then keeps the colour pipeline.
    center (lat, lon) and radius (m): windows wholly outside the scan circle are not run (same hits inside it).
    on_run(run, hits): called after each detector run (pools, then water tanks) with that run's hits; with Modal
    both runs report together when the reply comes."""
    import time
    if z < 19:
        return None, dict(used=False, skipped=f"zoom {z}: detectors trained at 0.28 m/px; colour pipeline used")
    t0 = time.monotonic()
    hits, ran_on, remote = None, "here", {}
    if MODAL_APP:
        try:
            r = _modal_detect(im, ox, oy, z, mpp, center, radius)
            hits, ran_on = r["hits"], f"modal {r['gpu']}"
            remote = dict(gpu=r["gpu"], seconds_remote_detect=r["detect_s"], windows=r["windows"])
            if on_run:
                for run in DETECTOR_RUNS:
                    on_run(run.name, [h for h in hits if h["src"] == f"rfdetr:{run.name}"])
        except Exception as ex:
            log(f"modal detector failed after {time.monotonic() - t0:.0f} s ({type(ex).__name__}); running here")
            ran_on = "here (modal failed)"
    t_load = 0.0
    if hits is None:
        try:
            det = detector_model()
        except (Exception, SystemExit) as ex:  # infer.load_run exits on a missing file
            return None, dict(used=False, error=repr(ex)[:300] + "; colour pipeline used")
        t_load = time.monotonic() - t0
        hits = det.detect(im, ox, oy, z, mpp, center=center, radius=radius, **({"on_run": on_run} if on_run else {}))
        remote = dict(windows=getattr(det, "windows", None))
    else:
        det = None
    for h in hits:
        h["source"] = "detector"
        h["detector"] = h.pop("src")
    # Counted within the radius: windows outside the circle are not run, so a count over the mosaic would depend on
    # which corner windows happened to be skipped.
    inside = hits if center is None else [h for h in hits if dist_m(center[0], center[1], h["lat"], h["lon"]) <= radius]
    where = "in the mosaic" if center is None else f"within {radius} m"
    by = {}
    for h in inside:
        by[h["kind"]] = by.get(h["kind"], 0) + 1
    info = dict(used=True, runs=[r.name for r in DETECTOR_RUNS], threshold=DETECTOR_THRESHOLD,
                **{"hits_in_mosaic" if center is None else "hits_in_radius": by},
                dtype=getattr(det, "dtype", "float32"), ran_on=ran_on, **remote,
                seconds=round(time.monotonic() - t0, 1), seconds_model_load=round(t_load, 1), credit=DETECTOR_CREDIT)
    log(f"detector: {by} {where}, {info['seconds']} s ({ran_on})")
    return hits, info


def near_any(o, others, m):
    return any(dist_m(o["lat"], o["lon"], k["lat"], k["lon"]) <= m for k in others)


# ---------- 2. Sentinel-2 open water ----------

# Pond checks set by a pond test (18 Nov 2026; in git history, commit ab09525): in high-rise areas building shadows were listed as ponds.
# The index rule now runs on reflectance (see _s2_index_water) and SCL class 6 is no longer part of the water
# mask (it called most shadows water); a pond must also be water
# (index rule or SCL 6) on a third of its pixels in at least S2_PERSIST_MIN of the other clear scenes of the
# last year, one per month (shadows move with the sun, water stays), and dark in near infrared (bright roofs
# and sand can pass the index rule; water reflects almost no NIR).
S2_PERSIST_MIN = 0.25
S2_NIR_MAX = 0.15  # mean B08 surface reflectance over the pond


def _s2_offset(item):
    """BOA offset of an L2A item: digital numbers carry +1000 from processing baseline 04.00 (Jan 2022)."""
    try:
        return 1000 if float(item["properties"].get("s2:processing_baseline") or "99") >= 4 else 0
    except ValueError:
        return 1000


def _s2_index_water(b3, b8, b11, off):
    """NDWI > 0.05 and MNDWI > 0.1 on surface reflectance. Until 18 Nov 2026 the indices were taken on the raw
    digital numbers, offset included, which made the thresholds stricter: dark lakes (Ibirapuera, Aclimacao) then
    passed only through SCL 6, the class that also takes in building shadows."""
    b3, b8, b11 = b3 - off, b8 - off, b11 - off
    ndwi = (b3 - b8) / (b3 + b8 + 1e-6)
    mndwi = (b3 - b11) / (b3 + b11 + 1e-6)
    return (ndwi > 0.05) & (mndwi > 0.1)


def _s2_history_search(lat, lon, end, days=365):
    body = {"collections": ["sentinel-2-l2a"], "intersects": {"type": "Point", "coordinates": [lon, lat]},
            "datetime": f"{end - dt.timedelta(days=days)}T00:00:00Z/{end}T23:59:59Z",
            "query": {"eo:cloud_cover": {"lt": 40}}, "sortby": [{"field": "datetime", "direction": "desc"}], "limit": 200}
    return get_json(f"{STAC}/search", body)


def _s2_water_history(lat, lon, skip_date, crs, tr, shape, tok, end, days=365, per_month_tries=3, search=None,
                      workers=12):
    """Water masks (index rule or SCL 6) of up to one clear scene per month in the last year, on the grid of the
    scene being read (crs, tr, shape), leaving out skip_date. Clear = the production rule (<= 5 % cloud or nodata).
    search: the STAC search's answer when the caller sent it already. All months are read at once."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.vrt import WarpedVRT
    months = {}
    for it in (search or _s2_history_search(lat, lon, end, days)).get("features", []):
        d = it["properties"]["datetime"][:10]
        if d != skip_date:
            months.setdefault(d[:7], []).append(it)
    H, W = shape

    def band(it, b):
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), rasterio.open(it["assets"][b]["href"] + "?" + tok) as src:
            with WarpedVRT(src, crs=crs, transform=tr, width=W, height=H, resampling=Resampling.nearest,
                           src_nodata=0, nodata=0) as v:
                return v.read(1).astype(float)

    def month(its):
        for it in its[:per_month_tries]:
            try:
                scl = band(it, "SCL")
                if np.isin(scl, [3, 8, 9, 10]).mean() > 0.05 or (scl == 0).mean() > 0.05:
                    continue
                b3, b8, b11 = band(it, "B03"), band(it, "B08"), band(it, "B11")
            except Exception:
                continue
            return _s2_index_water(b3, b8, b11, _s2_offset(it)) | (scl == 6)
        return None

    with cf.ThreadPoolExecutor(max(1, min(workers, len(months)))) as ex:
        return [m for m in ex.map(month, months.values()) if m is not None]


def sentinel_water(lat, lon, r, days=120, end=None, lookahead=4):
    """Open water in the most recent clear Sentinel-2 scene of the last `days`. The scene search, the token and the
    one-year history search (needed only when a pond turns up) are sent together; B03 and SCL of up to `lookahead`
    scenes are read at once, still taking the first clear scene in date order."""
    s, w, n, e = bbox(lat, lon, r)
    end = end or dt.date.today()
    body = {"collections": ["sentinel-2-l2a"], "intersects": {"type": "Point", "coordinates": [lon, lat]},
            "datetime": f"{end - dt.timedelta(days=days)}T00:00:00Z/{end}T23:59:59Z",
            "query": {"eo:cloud_cover": {"lt": 40}}, "sortby": [{"field": "datetime", "direction": "desc"}], "limit": 15}
    pool = cf.ThreadPoolExecutor(3, thread_name_prefix="s2")
    try:
        f_items = pool.submit(get_json, f"{STAC}/search", body)
        f_tok = pool.submit(get_json, "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a")
        f_hist = pool.submit(_s2_history_search, lat, lon, end)
        items = f_items.result().get("features", [])
        tok = f_tok.result()["token"]
        return _sentinel_water(lat, lon, (s, w, n, e), end, items, tok, f_hist, lookahead)
    finally:
        pool.shutdown(wait=True, cancel_futures=True)  # nothing left running once the scan has its answer


def _sentinel_water(lat, lon, box, end, items, tok, f_hist, lookahead):
    import rasterio
    from pyproj import Transformer
    from rasterio.warp import transform_bounds
    from rasterio.windows import from_bounds
    sys.path.insert(0, str(HERE))
    from context import ENV, read_ahead
    s, w, n, e = box

    def read(item, band, shape=None):
        # no directory listing on open, one request for the window's blocks (context.ENV)
        with rasterio.Env(**ENV), rasterio.open(item["assets"][band]["href"] + "?" + tok) as ds:
            bb = transform_bounds("EPSG:4326", ds.crs, w, s, e, n)
            win = from_bounds(*bb, ds.transform)
            a = ds.read(1, window=win, out_shape=shape, boundless=True, fill_value=0).astype(float)
            return a, ds.window_transform(win), ds.crs

    def first(item):
        b3, tr, crs = read(item, "B03")
        return b3, tr, crs, read(item, "SCL", b3.shape)[0]

    def clear(item, res):
        scl = res[3]
        return not (float(np.isin(scl, [3, 8, 9, 10]).mean()) > 0.05 or float((scl == 0).mean()) > 0.05)

    for it, (b3, tr, crs, scl) in read_ahead(first, items, lookahead, want=1, accept=clear):
        shape = b3.shape
        cloud = float(np.isin(scl, [3, 8, 9, 10]).mean())
        with cf.ThreadPoolExecutor(2) as ex:
            f8, f11 = ex.submit(read, it, "B08", shape), ex.submit(read, it, "B11", shape)
            b8, b11 = f8.result()[0], f11.result()[0]
        # index rule only: SCL 6 marks building shadows as water (pond test); it still counts in the history check
        water = _s2_index_water(b3, b8, b11, _s2_offset(it)).astype(np.uint8)
        # transform of the resampled grid (window transform is in the native grid of B03, 10 m)
        T = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
        n_, lab, st, cen = cv2.connectedComponentsWithStats(water, connectivity=8)
        H, W = water.shape
        res, masks = [], []
        for i in range(1, n_):
            x, y, ww, hh, a = st[i]
            if a < 3:  # < 300 m2: too small to trust at 10 m
                continue
            fill = a / (ww * hh)
            elong = max(ww, hh) / max(1, min(ww, hh))
            edge = x == 0 or y == 0 or x + ww >= W or y + hh >= H
            # Rivers: long and thin, or thin and leaving the frame. Ponds: compact.
            river = (a >= 15 and fill < 0.25) or elong >= 4 or (edge and fill < 0.35 and a >= 8)
            X, Y = tr * (cen[i][0] + 0.5, cen[i][1] + 0.5)
            plon, plat = T.transform(X, Y)
            res.append(dict(kind="river" if river else "pond", lat=round(plat, 6), lon=round(plon, 6),
                            area_m2=int(a * 100), fill=round(fill, 2), elong=round(elong, 1), edge=bool(edge)))
            masks.append(lab == i)
        meta = dict(scene=it["id"], date=it["properties"]["datetime"][:10], cloud_in_circle=round(cloud, 3),
                    scenes_checked=items.index(it) + 1)
        # Pond checks (see S2_PERSIST_MIN): dark in NIR, and water in other months too.
        ponds = [k for k, o in enumerate(res) if o["kind"] == "pond"]
        drop = dict(bright_nir=0, not_persistent=0)
        if ponds:
            off = _s2_offset(it)
            for k in ponds:
                res[k]["b08"] = round(float((b8[masks[k]] - off).mean()) / 1e4, 3)
            hist = _s2_water_history(lat, lon, meta["date"], crs, tr, shape, tok, end, search=f_hist.result())
            meta["history_scenes"] = len(hist)
            for k in ponds:
                if hist:
                    res[k]["persist"] = round(float(np.mean([h[masks[k]].mean() >= 1 / 3 for h in hist])), 2)
            keep = []
            for k, o in enumerate(res):
                if o["kind"] == "pond" and o["b08"] >= S2_NIR_MAX:
                    drop["bright_nir"] += 1
                elif o["kind"] == "pond" and o.get("persist", 1) < S2_PERSIST_MIN:
                    drop["not_persistent"] += 1
                else:
                    keep.append(o)
            res = keep
        meta["ponds_dropped"] = drop
        return res, meta
    return [], dict(scene=None, scenes_checked=len(items), note="no clear scene in window")


# ---------- 3. OpenStreetMap strategic points ----------

# Filters set by the land-use tests (17 Nov 2026, BH, SP and Rio on aerial imagery; git history, ab09525).
# Building sites: 9 of 45 were still active; by the age of the last OSM edit <2 y 5/12, 2-5 y 3/13, >5 y 1/20.
CONSTRUCTION_MAX_AGE_Y = 5
# Waste sites: 4 of the 6 real landfills among 15 `landuse=landfill` were closed mounds. OSM has no closed tag,
# so only an explicit lifecycle prefix or a name or note that says so drops one.
CLOSED_WORDS = ("antigo", "desativad", "encerrad", "fechad", "fim de opera", "abandon", "closed", "former", "disused")
# Points of one site: OSM draws large cemeteries and waste yards as several elements (a section, a chapel, a
# node on the gate). Elements of the same family whose boxes touch within MERGE_M become the largest one.
MERGE_FAMILY = {"cemetery": "cemetery", "landfill": "waste", "recycling": "waste"}
MERGE_M = 20


def _osm_age_y(ts, today=None):
    try:
        d = dt.datetime.strptime(ts[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None
    return ((today or dt.date.today()) - d).days / 365.25


def _past(date_str, today=None):
    """True when an OSM date (YYYY, YYYY-MM or YYYY-MM-DD) is before today."""
    parts = (date_str or "").strip()[:10].split("-")
    try:
        y, m, d = int(parts[0]), int(parts[1]) if len(parts) > 1 else 12, int(parts[2]) if len(parts) > 2 else 28
        return dt.date(y, m, d) < (today or dt.date.today())
    except (ValueError, IndexError):
        return False


def _marked(t, words):
    if any(k.split(":")[0] in ("disused", "abandoned", "was", "demolished", "razed") for k in t):
        return True
    text = " ".join(str(t.get(k, "")) for k in ("name", "note", "description", "abandoned", "disused")).lower()
    return any(w in text for w in words)


def _merge_sites(pts):
    """Collapse elements of one cemetery or waste yard into one point (the element with the largest box)."""
    keep, rest = [], []
    for o in pts:
        (rest if o["kind"] in MERGE_FAMILY else keep).append(o)
    rest.sort(key=lambda o: -o["_box_m2"])
    out = []
    for o in rest:
        s, w, n, e = o["_box"]
        hit = False
        for k in out:
            if MERGE_FAMILY[k["kind"]] != MERGE_FAMILY[o["kind"]]:
                continue
            ks, kw, kn, ke = k["_box"]
            pad_lat = MERGE_M / 111_320
            pad_lon = MERGE_M / (111_320 * math.cos(math.radians(o["lat"])))
            if s <= kn + pad_lat and n >= ks - pad_lat and w <= ke + pad_lon and e >= kw - pad_lon:
                hit = True
                break
        if not hit:
            out.append(o)
    return keep + out


def osm_points(lat, lon, r, today=None):
    a = f"(around:{r},{lat},{lon})"
    # `out bb meta`: the box gives the center (Overpass's own center is the box center) and the merge test;
    # meta gives the last-edit date. User fields come back too and are never read or stored.
    q = f"""[out:json][timeout:40];
(
 nwr{a}[shop~"^(tyres|car_repair)$"];
 nwr{a}[craft=car_repair];
 nwr{a}[industrial=scrap_yard];
 nwr{a}[landuse~"^(landfill|construction|brownfield|cemetery)$"];
 nwr{a}[amenity=grave_yard];
 nwr{a}[amenity=recycling][recycling_type=centre];
 nwr{a}[amenity~"^(waste_transfer_station|scrapyard)$"];
);
out bb meta;"""
    body = urllib.parse.urlencode({"data": q}).encode()
    js = json.loads(overpass(body))
    out = []
    for el in js.get("elements", []):
        t = el.get("tags", {})
        bb = el.get("bounds")
        if bb:
            box = (bb["minlat"], bb["minlon"], bb["maxlat"], bb["maxlon"])
        elif el.get("lat") is not None:
            box = (el["lat"], el["lon"], el["lat"], el["lon"])
        else:
            continue
        c = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        lu, shop, am = t.get("landuse"), t.get("shop"), t.get("amenity")
        if shop == "tyres":
            k = "tyres"
        elif shop == "car_repair" or t.get("craft") == "car_repair":
            k = "car_repair"
        elif t.get("industrial") == "scrap_yard" or am == "scrapyard":
            k = "scrap_yard"
        elif lu == "cemetery" or am == "grave_yard":
            k = "cemetery"
        elif am in ("recycling", "waste_transfer_station"):
            k = "recycling"
        elif lu in ("landfill", "construction", "brownfield"):
            k = lu
        else:
            continue
        extra = {}
        if k == "construction":
            age = _osm_age_y(el.get("timestamp"), today)
            stalled = _marked(t, ("abandon", "parad", "embargad"))
            if _past(t.get("opening_date"), today) and not stalled:
                continue  # the building has opened
            if age is not None and age > CONSTRUCTION_MAX_AGE_Y and not stalled:
                continue  # most of these are finished buildings
            extra["mapped_year"] = int(el["timestamp"][:4]) if el.get("timestamp") else None
            extra["stalled"] = stalled
        if k == "landfill" and _marked(t, CLOSED_WORDS):
            continue
        h = (box[2] - box[0]) * 111_320
        w = (box[3] - box[1]) * 111_320 * math.cos(math.radians(c[0]))
        out.append(dict(kind=k, lat=round(c[0], 6), lon=round(c[1], 6), area_m2=None, name=t.get("name"),
                        osm=f"https://www.openstreetmap.org/{el['type']}/{el['id']}", _box=box, _box_m2=h * w, **extra))
    out = _merge_sites(out)
    for o in out:
        o.pop("_box"), o.pop("_box_m2")
    return out


# ---------- drawing ----------

COLOURS = {1: (40, 40, 230), 2: (0, 170, 255), 3: (230, 160, 40)}  # BGR: red, orange, blue


def draw_map(im, ox, oy, z, lat, lon, r, mpp, sites, path):
    cx, cy = global_px(lat, lon, z)
    cx, cy = cx - ox, cy - oy
    rp = r / mpp
    x0, y0 = int(max(0, cx - rp - 20)), int(max(0, cy - rp - 20))
    x1, y1 = int(min(im.shape[1], cx + rp + 20)), int(min(im.shape[0], cy + rp + 20))
    crop = im[y0:y1, x0:x1].copy()
    sc = min(1.0, 1800 / max(crop.shape[:2]))
    crop = cv2.resize(crop, (int(crop.shape[1] * sc), int(crop.shape[0] * sc)), interpolation=cv2.INTER_AREA)
    crop = cv2.addWeighted(crop, 0.75, np.zeros_like(crop), 0.25, 0)

    def P(la, lo):
        gx, gy = global_px(la, lo, z)
        return int((gx - ox - x0) * sc), int((gy - oy - y0) * sc)

    c = P(lat, lon)
    cv2.circle(crop, c, int(rp * sc), (255, 255, 255), 2, cv2.LINE_AA)
    cv2.drawMarker(crop, c, (255, 255, 255), cv2.MARKER_CROSS, 26, 3)
    for o in sorted(sites, key=lambda o: -o["priority"]):
        p = P(o["lat"], o["lon"])
        col = COLOURS[o["priority"]]
        cv2.circle(crop, p, 11, (0, 0, 0), 5, cv2.LINE_AA)
        cv2.circle(crop, p, 11, col, 3, cv2.LINE_AA)
        cv2.putText(crop, o["id"], (p[0] + 12, p[1] - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 4, cv2.LINE_AA)
        cv2.putText(crop, o["id"], (p[0] + 12, p[1] - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.imwrite(str(path), crop, [cv2.IMWRITE_JPEG_QUALITY, 88])


def draw_gallery(im, ox, oy, z, mpp, sites, path, limit=60):
    tiles = []
    for o in sites[:limit]:
        span = {"pond": 120, "water_tank": 25}.get(o["kind"], 50)  # metres shown
        R = int(span / 2 / mpp)
        gx, gy = global_px(o["lat"], o["lon"], z)
        x, y = int(gx - ox), int(gy - oy)
        cr = im[max(0, y - R):y + R, max(0, x - R):x + R]
        cr = cv2.copyMakeBorder(cr, 0, max(0, 2 * R - cr.shape[0]), 0, max(0, 2 * R - cr.shape[1]), cv2.BORDER_CONSTANT)
        cr = cv2.resize(cr, (220, 220), interpolation=cv2.INTER_CUBIC)
        col = COLOURS[o["priority"]]
        if o["kind"] != "pond":
            cv2.circle(cr, (110, 110), 30, col, 2, cv2.LINE_AA)
        cv2.rectangle(cr, (0, 0), (220, 24), (0, 0, 0), -1)
        cv2.putText(cr, f"{o['id']}  {o['kind']}  {o['dist_m']} m", (6, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 1, cv2.LINE_AA)
        tiles.append(cv2.copyMakeBorder(cr, 3, 3, 3, 3, cv2.BORDER_CONSTANT, value=(255, 255, 255)))
    if not tiles:
        return
    ncol = 6
    while len(tiles) % ncol:
        tiles.append(np.full_like(tiles[0], 255))
    g = np.vstack([np.hstack(tiles[i:i + ncol]) for i in range(0, len(tiles), ncol)])
    cv2.imwrite(str(path), g, [cv2.IMWRITE_JPEG_QUALITY, 88])


def write_kml(sites, path, title):
    col = {1: "ff3333ff", 2: "ff00aaff", 3: "ffffaa33"}
    k = ['<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>',
         f"<name>{title}</name>"]
    for p, c in col.items():
        k.append(f'<Style id="p{p}"><IconStyle><color>{c}</color><Icon><href>http://maps.google.com/mapfiles/kml/shapes/placemark_circle.png</href></Icon></IconStyle></Style>')
    for o in sites:
        desc = f"{o['rotulo']} | {o['dist_m']} m | {o['checar']}".replace("&", "e").replace("<", "")
        k.append(f"<Placemark><name>{o['id']}</name><description>{desc}</description><styleUrl>#p{o['priority']}</styleUrl>"
                 f"<Point><coordinates>{o['lon']},{o['lat']},0</coordinates></Point></Placemark>")
    k.append("</Document></kml>")
    Path(path).write_text("".join(k), encoding="utf-8")


# ---------- main ----------

def _places_points(lat, lon, radius):
    sys.path.insert(0, str(HERE))
    import places
    return places.strategic_points(lat, lon, radius)


def _context(lat, lon, radius, out, log):
    sys.path.insert(0, str(HERE))
    from context import context
    return context(lat, lon, radius, out, log=log)


def scan(lat, lon, radius=500, zoom="auto", out=None, use_s2=True, use_osm=True, use_context=True, log=print,
         use_classifier=True, use_detector=True, use_places=True, use_tarps=False, on_mosaic=None, on_sites=None,
         write_files=True):
    """on_mosaic(im, ox, oy, z, mpp): called once the aerial mosaic exists. on_sites(source, sites): called when a
    source is final ("image": pools, water tanks and tarps; "sentinel-2": ponds; "osm"; "places": register points
    OSM does not already have), with only kind, lat and lon of the sites within `radius`. Both are optional and
    for live progress; a callback error is logged and the scan goes on.

    Sentinel-2, Overpass, the business registers and the area context depend neither on the image nor on each
    other: they start in threads at once while the image is read, and their results are taken in the old order
    (image, sentinel-2, osm, places, context), so log lines come in the order they always did; the context's own
    log lines wait until then. on_sites does not wait: OSM and the registers are sent as soon as they are back
    (often before the mosaic), each detector run's hits as soon as it ends (source "detector"), and the "image"
    batch then carries only what the detector batches did not (tarps, or the colour pipeline's pools). on_sites
    may be called from a source's thread, never two calls at once. write_files=False skips the files in `out`
    (sites.json, csv, kml, map.jpg, galleries, context.png): the API builds its own from the returned dict. Returns
    dict(meta, sites, strategic, out, context_arrays)."""
    out = Path(out) if out else HERE / "out" / f"{lat:.5f}_{lon:.5f}_{radius}m"
    out.mkdir(parents=True, exist_ok=True)
    ctx_log = []
    emit = _Emitter(lat, lon, radius, on_sites, log)
    if use_detector:
        modal_warm(log)  # the GPU container boots while the mosaic downloads (no-op without RADAR_MODAL_APP)
    pool =cf.ThreadPoolExecutor(4, thread_name_prefix="scan")
    try:
        jobs = dict(s2=pool.submit(sentinel_water, lat, lon, radius) if use_s2 else None,
                    osm=pool.submit(osm_points, lat, lon, radius) if use_osm else None,
                    places=pool.submit(_places_points, lat, lon, radius) if use_places else None,
                    context=pool.submit(_context, lat, lon, radius, out if write_files else None, ctx_log.append)
                    if use_context else None)
        if on_sites is not None:
            for k in ("osm", "places"):
                if jobs[k] is not None:
                    jobs[k].add_done_callback(lambda _f: _emit_strategic(jobs, emit, log))
        return _scan(lat, lon, radius, zoom, out, jobs, ctx_log, log, use_classifier, use_detector, use_tarps,
                     on_mosaic, emit, write_files)
    except KeyboardInterrupt:
        pool.shutdown(wait=False, cancel_futures=True)
        raise
    finally:
        # On an error in the image track, wait for the sources already running, so the caller (the API's scan lock)
        # still covers them when it sees the error. On success they are all done by now.
        pool.shutdown(wait=True, cancel_futures=True)


class _Emitter:
    """emit(source, pts): on_sites(source, [kind, lat, lon]) with the points within the radius that no earlier
    batch sent (the "image" batch after the detector batches). Two register points can share a spot; both go. emit.once(source, pts) sends a source only the first time. Sources end in their own threads: a
    lock keeps the calls one at a time."""

    def __init__(self, lat, lon, radius, on_sites, log):
        self.lat, self.lon, self.radius, self.on_sites, self.log = lat, lon, radius, on_sites, log
        self.lock, self.sent, self.sources = threading.Lock(), set(), set()

    def __call__(self, source, pts, once=False):
        if self.on_sites is None:
            return
        with self.lock:
            if once and source in self.sources:
                return
            self.sources.add(source)
            near = [dict(kind=o["kind"], lat=o["lat"], lon=o["lon"]) for o in pts
                    if (o["kind"], o["lat"], o["lon"]) not in self.sent   # sent by an earlier batch
                    and int(round(dist_m(self.lat, self.lon, o["lat"], o["lon"]))) <= self.radius]  # the final filter
            self.sent.update((o["kind"], o["lat"], o["lon"]) for o in near)
            try:
                self.on_sites(source, near)
            except Exception as ex:
                self.log(f"on_sites failed: {ex!r}")

    def once(self, source, pts):
        self(source, pts, once=True)


def _strategic_new(osm_pts, places_pts):
    """The register points OSM does not already have, as the final list adds them."""
    import places
    first = [dict(o, source="osm") for o in osm_pts]
    return places.dedup(first, places_pts)[len(first):]


def _emit_strategic(jobs, emit, log):
    """Done-callback of the OSM and register threads: send each as soon as it is back; a failed source sends
    nothing, as in _scan. The registers are deduplicated against OSM when OSM is already back. When Overpass is
    slower (it can take a minute) they go without it: the final list may then drop a register point that OSM also
    has within 40 m, and the app fades out that pin when the scan lands."""
    try:
        o, p = jobs["osm"], jobs["places"]
        osm_ok = o is not None and o.done() and o.exception() is None
        if osm_ok:
            emit.once("osm", o.result())
        if p is not None and p.done() and p.exception() is None:
            emit.once("places", _strategic_new(o.result() if osm_ok else [], p.result()))
    except Exception as ex:
        log(f"on_sites failed: {ex!r}")


def _scan(lat, lon, radius, zoom, out, jobs, ctx_log, log, use_classifier, use_detector, use_tarps, on_mosaic,
          emit, write_files=True):
    meta = dict(center=dict(lat=lat, lon=lon), radius_m=radius, run_at=dt.datetime.now().isoformat(timespec="seconds"))
    # A municipal orthophoto where one covers the point (zoom auto only), else Esri.
    src, got = (ortho_source(lat, lon) if zoom == "auto" else None), None
    if src:
        try:
            got = mosaic(lat, lon, radius, 19, source=src)
        except Exception as ex:
            log(f"imagery: {src} not used ({ex!r}); Esri instead")
            src = None
    if src:
        o, z = ORTHO[src], 19
        mpp = 156543.03392 * math.cos(math.radians(lat)) / 2 ** z
        meta["imagery"] = dict(date=o["date"], source_res_m=o["res_m"], provider=o["label"], max_level=z, source=src,
                               credit=o["credit"], zoom=z, m_per_px=round(mpp, 3))
        log(f"imagery: {src} ({o['res_m']} m/px source, read at {mpp:.2f} m/px), captured {o['date']}")
        im, ox, oy, nt = got
    else:
        esri = esri_metadata(lat, lon)
        z, share = esri_zoom(lat, lon, radius) if zoom == "auto" else (int(zoom), None)
        if z is None:   # no tilemap: the metadata's level, as before (a blank tile is still filled from above)
            z = 19 if (esri.get("max_level") or 18) >= 19 else 18
        mpp = 156543.03392 * math.cos(math.radians(lat)) / 2 ** z
        meta["imagery"] = dict(esri, source="esri", zoom=z, m_per_px=round(mpp, 3))
        log(f"imagery: zoom {z} ({mpp:.2f} m/px"
            + (f", Esri has {share:.0%} of the tiles" if share is not None else "")
            + f"), captured {esri.get('date')} by {esri.get('provider')}")
        im, ox, oy, nt = mosaic(lat, lon, radius, z)
    log(f"mosaic {im.shape[1]}x{im.shape[0]} from {nt} tiles")
    if on_mosaic is not None:
        try:
            on_mosaic(im, ox, oy, z, mpp)
        except Exception as ex:
            log(f"on_mosaic failed: {ex!r}")
    blobs = detect(im, ox, oy, z, mpp)
    pools_all = dedupe([o for o in blobs if o["kind"] in ("pool", "tank")], 8)
    pools = [o for o in pools_all if o["b_r"] >= POOL_B_R]
    meta["pools_dropped_not_cyan"] = len(pools_all) - len(pools)
    tarps_all = dedupe([o for o in blobs if o["kind"] == "tarp" and o["area_m2"] <= 150], 8)
    tarps = [o for o in tarps_all if o["v_mean"] >= 100]
    meta["tarps_dropped_dark"] = len(tarps_all) - len(tarps)
    meta["credits"] = [meta["imagery"]["credit"]] if meta["imagery"].get("credit") else []
    det_hits = None
    if use_detector:
        det_hits, meta["detector"] = run_detector(
            im, ox, oy, z, mpp, log, center=(lat, lon), radius=radius,
            on_run=lambda run, hits: emit("detector", [h for h in hits if h["kind"] in ("pool", "water_tank")]))
        if det_hits is None:
            log(f"detector not used: {meta['detector'].get('error') or meta['detector'].get('skipped')}")
    else:
        meta["detector"] = dict(used=False, skipped="--no-detector; colour pipeline used")
    dropped = []
    if det_hits is not None and not use_tarps:
        meta["classifier"] = dict(used=False, skipped="detectors supply pools and tanks; tarps off (use_tarps)")
    elif use_classifier:
        kept, meta["classifier"] = classify_candidates(im, z, mpp, pools_all, tarps_all, log)
        if kept is not None:
            pools = [o for o in kept if o["kind"] in ("pool", "tank")]
            tarps = [o for o in kept if o["kind"] == "tarp"]
            kept_ids = {id(o) for o in kept}
            dropped = [o for o in pools_all + tarps_all if "classifier" in o and id(o) not in kept_ids]
        else:
            log(f"classifier not used: {meta['classifier'].get('error') or meta['classifier'].get('skipped')}")
    else:
        meta["classifier"] = dict(used=False, skipped="--no-classifier; colour rule used")

    if det_hits is not None:
        # Pools and water tanks from the detectors; the colour pipeline keeps only tarps. A colour hit on the
        # same spot as a detector hit is the detector's object (no duplicates).
        meta["credits"].append(DETECTOR_CREDIT)
        colour_pools = [o for o in pools if dist_m(lat, lon, o["lat"], o["lon"]) <= radius]  # detector covers the circle
        tarps = [o for o in tarps if not near_any(o, det_hits, DETECTOR_SAME_M)]
        if not use_tarps:
            # Colour + classifier tarps were mostly noise in the v2 test scans (6-7 plausible of 28; README).
            meta["detector"]["tarps"] = f"off: {len(tarps)} colour tarp hits not listed (use_tarps / --tarps)"
            tarps = []
        pools = [h for h in det_hits if h["kind"] == "pool"]
        meta["detector"]["colour_pool_hits_dropped"] = len(colour_pools)
        meta["detector"]["colour_pool_hits_matched"] = sum(near_any(o, pools, DETECTOR_SAME_M) for o in colour_pools)
        sites = pools + [h for h in det_hits if h["kind"] == "water_tank"] + tarps
        dropped = [o for o in dropped if o["kind"] == "tarp"]  # the classifier's pool calls no longer matter
    else:
        # Tarps only on request: without the detector (zoom 18, a missing model) the colour tarps were noise too
        # (Recife, 19 Nov 2026: 0 of 13 real).
        sites = pools + (tarps if use_tarps else [])
        if not use_tarps:
            meta["tarps"] = f"off: {len(tarps)} colour tarp hits not listed (use_tarps / --tarps)"
    emit("image", sites)

    if jobs["s2"] is not None:
        try:
            water, s2meta = jobs["s2"].result()
            meta["sentinel2"] = dict(s2meta, rivers=sum(1 for w in water if w["kind"] == "river"))
            ponds = [w for w in water if w["kind"] == "pond"]
            # a big pool can also show up as a few water pixels: keep the imagery detection
            ponds = [p for p in ponds if all(dist_m(p["lat"], p["lon"], q["lat"], q["lon"]) > 25 for q in pools)]
            sites += ponds
            emit("sentinel-2", ponds)
            log(f"sentinel-2 {s2meta.get('date')}: {len(ponds)} ponds, {meta['sentinel2']['rivers']} river pieces dropped")
        except Exception as ex:
            meta["sentinel2"] = dict(error=repr(ex)[:300])
            log(f"sentinel-2 failed: {ex!r}")
    osm_pts = []
    if jobs["osm"] is not None:
        try:
            osm_pts = jobs["osm"].result()
            meta["osm"] = dict(count=len(osm_pts))
            sites += osm_pts
            emit.once("osm", osm_pts)
            log(f"osm: {len(osm_pts)} strategic points")
        except Exception as ex:
            meta["osm"] = dict(error=repr(ex)[:300])
            log(f"osm failed: {ex!r}")
    strategic = [dict(o, source="osm") for o in osm_pts]
    if jobs["places"] is not None:
        # Business registers (places.py, README in places/): PBH alvarás in BH, Overture Maps elsewhere. Kept
        # under their own key; OSM points stay in `sites` as before and are repeated here.
        try:
            pts = jobs["places"].result()
            new = _strategic_new(osm_pts, pts)
            strategic = strategic + new
            emit.once("places", new)
            by = {}
            for o in pts:
                by[o["source"]] = by.get(o["source"], 0) + 1
            meta["places"] = dict(count=len(pts), by_source=by)
            ext = {f.name.split("-")[0]: f.name for f in sorted((CACHE / "places").glob("*.csv.gz"))}
            if by.get("pbh-atividade-economica"):  # CC-BY requires the attribution (places/README.md)
                d = ext.get("pbh", "")[4:12]
                when = f", {MESES[int(d[4:6]) - 1]} {d[:4]}" if d.isdigit() else ""
                meta["credits"].append(f"Prefeitura de Belo Horizonte, Atividade Econômica{when} (CC-BY)")
            if by.get("overture"):
                rel = ext.get("overture", "")[len("overture-"):-len("-br.csv.gz")]
                meta["credits"].append(f"Overture Maps Foundation, Places {rel} (CDLA-Permissive-2.0)".replace("  ", " "))
            log(f"places: {len(pts)} strategic points {by}")
        except Exception as ex:
            meta["places"] = dict(error=repr(ex)[:300])
            log(f"places failed: {ex!r}")
    for o in strategic:
        o["dist_m"] = int(round(dist_m(lat, lon, o["lat"], o["lon"])))
    strategic = [o for o in strategic if o["dist_m"] <= radius]
    for o in strategic:
        o.update(priority=KINDS[o["kind"]]["prio"], rotulo=KINDS[o["kind"]]["rotulo"], checar=KINDS[o["kind"]]["checar"],
                 google_maps=f"https://www.google.com/maps?q={o['lat']},{o['lon']}&t=k")
        o.pop("name", None)  # never a business name (places.py never reads them; OSM names can be people's)
    strategic.sort(key=lambda o: (o["priority"], o["dist_m"]))
    for i, o in enumerate(strategic, 1):
        o["id"] = f"s{i:02d}"

    for o in sites:
        o["dist_m"] = int(round(dist_m(lat, lon, o["lat"], o["lon"])))
    sites = [o for o in sites if o["dist_m"] <= radius]
    for o in sites:
        o.update(priority=KINDS[o["kind"]]["prio"], rotulo=KINDS[o["kind"]]["rotulo"], checar=KINDS[o["kind"]]["checar"],
                 source=o.get("source") or ("osm" if "osm" in o else ("sentinel-2" if o["kind"] == "pond" else (meta["imagery"].get("source") or "esri") + "-imagery")),
                 google_maps=f"https://www.google.com/maps?q={o['lat']},{o['lon']}&t=k")
        for k in ("px", "py"):
            o.pop(k, None)
    sites.sort(key=lambda o: (o["priority"], o["dist_m"]))
    for i, o in enumerate(sites, 1):
        o["id"] = f"{i:02d}"
    counts = {}
    for o in sites:
        counts[o["kind"]] = counts.get(o["kind"], 0) + 1
    meta["counts"] = counts

    context_arrays = None
    if jobs["context"] is not None:
        try:
            meta["contexto"], context_arrays = jobs["context"].result()
            texto = meta["contexto"]["texto"]
        except Exception as ex:
            meta["contexto"], texto = dict(error=repr(ex)[:300]), [f"context failed: {ex!r}"]
        for line in ctx_log + texto:
            log(line)
    if write_files:
        _write_outputs(out, meta, sites, strategic, dropped, im, ox, oy, z, mpp, lat, lon, radius)
    log(f"{len(sites)} sites within {radius} m: {counts} -> {out}")
    return dict(meta=meta, sites=sites, out=str(out), strategic=strategic, context_arrays=context_arrays)


def _write_outputs(out, meta, sites, strategic, dropped, im, ox, oy, z, mpp, lat, lon, radius):
    """The CLI's files: sites.json, csv, kml, map.jpg, gallery.jpg and gallery_dropped.jpg."""
    (out / "sites.json").write_text(json.dumps(dict(meta=meta, sites=sites, strategic=strategic), ensure_ascii=False,
                                               indent=1), encoding="utf-8")
    cols = ["id", "priority", "kind", "rotulo", "dist_m", "lat", "lon", "area_m2", "name", "checar", "source", "score",
            "google_maps", "osm"]
    with open(out / "sites.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        wr.writeheader()
        wr.writerows(sites)
    write_kml(sites, out / "sites.kml", f"Lugares para checar {lat:.5f}, {lon:.5f} ({radius} m)")
    draw_map(im, ox, oy, z, lat, lon, radius, mpp, sites, out / "map.jpg")
    draw_gallery(im, ox, oy, z, mpp, sites, out / "gallery.jpg")
    if dropped:  # what the classifier threw away, for checking it
        dd = []
        for o in dropped:
            d = int(round(dist_m(lat, lon, o["lat"], o["lon"])))
            if d <= radius:
                dd.append(dict(o, kind=f"{o['classifier']['label']} {o['classifier']['p']:.2f}", priority=3, dist_m=d))
        dd.sort(key=lambda o: o["dist_m"])
        for i, o in enumerate(dd, 1):
            o["id"] = f"x{i:02d}"
        draw_gallery(im, ox, oy, z, mpp, dd, out / "gallery_dropped.jpg")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("lat", type=float)
    ap.add_argument("lon", type=float)
    ap.add_argument("--radius", type=int, default=500, help="metres, 100 to 1000 (default 500)")
    ap.add_argument("--zoom", default="auto", choices=["auto", "18", "19"])
    ap.add_argument("--out")
    ap.add_argument("--no-s2", action="store_true")
    ap.add_argument("--no-osm", action="store_true")
    ap.add_argument("--no-context", action="store_true", help="skip the heat and low-ground layers")
    ap.add_argument("--no-classifier", action="store_true",
                    help="keep the colour rule instead of the crop classifier (classifier/)")
    ap.add_argument("--no-detector", action="store_true",
                    help="pools and tanks from the colour pipeline instead of the trained detectors (detector/)")
    ap.add_argument("--no-places", action="store_true", help="skip the business-register strategic points (places.py)")
    ap.add_argument("--tarps", action="store_true",
                    help="with the detectors on, also list colour + classifier tarps (mostly noise in tests)")
    a = ap.parse_args()
    if not 100 <= a.radius <= 1000:
        sys.exit("radius must be between 100 and 1000 m")
    try:
        scan(a.lat, a.lon, a.radius, a.zoom, a.out, not a.no_s2, not a.no_osm, not a.no_context,
             use_classifier=not a.no_classifier, use_detector=not a.no_detector, use_places=not a.no_places,
             use_tarps=a.tarps)
    except KeyboardInterrupt:
        os._exit(130)  # do not wait at exit for the source threads (Overpass can take 90 s)


if __name__ == "__main__":
    main()
