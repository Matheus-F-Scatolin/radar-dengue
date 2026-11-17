"""Local backend for the Radar Dengue demo: scan any point, walking route by street, place names.

Run:  .venv/bin/python -I api/server.py [--port 8765]
Then open http://localhost:8765/ (the demo is served from demo/).

Endpoints
  GET  /scan?lat=&lon=&radius=500   202 + progress while the scan runs, 200 + the demo JSON when done
  POST /route  {"start": [lat, lon], "stops": [[lat, lon], ...]}   stop order and leg paths along streets
  GET  /geocode?q=                  address search (Nominatim, Brazil only, one request per search)
  GET  /place?lat=&lon=             neighbourhood and city for a point (Nominatim reverse)
  GET  /scans/<key>/<file>          aerial.jpg, heat.png, low.png, crops/<id>.jpg of a finished scan

Privacy: points are rounded to 3 decimals (~110 m) before anything else happens; that rounded point is
what gets scanned, cached on disk and sent to other services. Request logs never include the query string.
"""
import argparse
import hashlib
import json
import math
import re
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scanner"))
import scan as scanner  # noqa: E402  (scanner/scan.py: imported, never modified)
from context import RES, _grid, context  # noqa: E402

DEMO = ROOT / "demo"
CACHE = Path(__file__).resolve().parent / "cache"
UA = {"User-Agent": "radar-dengue-prototype/0.1 (hackathon demo; local)"}
ROUND = 3            # decimals kept from a shared point (~110 m)
AERIAL_PX = 2048
CROP_M = 20          # half side of a site close-up, metres
OSRM = "https://routing.openstreetmap.de/routed-foot"   # FOSSGIS public OSRM, foot profile
OSRM_TRIP_MAX = 100  # OSRM's default trip limit; above it the order stays straight-line
NOMINATIM = "https://nominatim.openstreetmap.org"

# English copy per kind: label, what to check (question first), what to do. Mirrors demo/prep.py.
KINDS = {
    "pool": ("Pool", "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
             "Keep it chlorinated, or cover it if it is not in use."),
    "tank": ("Open water tank", "Does it have a lid? An uncovered water tank is a classic breeding site.",
             "Close it with a tight lid or a fine screen."),
    "water_tank": ("Water tank", "Does it have a lid? An uncovered water tank is a classic breeding site.",
                   "Close it with a tight lid or a fine screen."),
    "tarp": ("Tarp or plastic cover", "Folds in a tarp hold rainwater for days.",
             "Stretch it tight or tilt it so the water runs off."),
    "pond": ("Pond", "Open water rarely breeds Aedes; look at still edges and rubbish around it.",
             "Clear rubbish and containers along the edge."),
    "tyres": ("Tyre shop", "Tyres stored outdoors collect water.", "Store tyres under a roof, drilled or dry."),
    "scrap_yard": ("Scrap yard", "Scrap outdoors holds water in many small containers.", "Cover or drain the scrap."),
    "recycling": ("Recycling depot", "Containers stored outdoors hold rainwater.", "Keep containers under cover or upside down."),
    "cemetery": ("Cemetery", "Flower vases on graves hold water.", "Fill vases with sand."),
    "landfill": ("Dump or landfill", "Exposed rubbish holds rainwater.", "Report it to the city."),
    "construction": ("Building site", "Slabs, drums and materials left outside hold water.", "Drain slabs and cover drums."),
    "brownfield": ("Vacant lot", "Rubble and dumped rubbish hold rainwater.", "Report it to the city."),
    "car_repair": ("Car repair shop", "Tyres and parts kept outdoors hold water.", "Store tyres and parts under a roof."),
}
STAGES = ["image", "pool", "tarp", "pond", "osm", "heat", "low", "build"]


def log(msg):
    """Server log: never coordinates, keys or queries."""
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def round_point(lat, lon):
    return round(float(lat), ROUND), round(float(lon), ROUND)


def scan_key(lat, lon, r):
    return f"{lat:.{ROUND}f}_{lon:.{ROUND}f}_{r}m"


KEY_RE = re.compile(r"^-?\d{1,2}\.\d{%d}_-?\d{1,3}\.\d{%d}_\d{3,4}m$" % (ROUND, ROUND))
FILE_RE = re.compile(r"^(aerial\.jpg|heat\.png|low\.png|crops/[0-9A-Za-z_-]{1,12}\.jpg)$")


# ---------- outbound requests: polite, throttled ----------

class Throttle:
    def __init__(self, gap_s):
        self.gap, self.lock, self.last = gap_s, threading.Lock(), 0.0

    def wait(self):
        with self.lock:
            dt = self.last + self.gap - time.monotonic()
            if dt > 0:
                time.sleep(dt)
            self.last = time.monotonic()


NOMI_T, OSRM_T = Throttle(1.1), Throttle(1.0)   # Nominatim policy: max 1 request per second


def http_json(url, throttle, timeout=30):
    throttle.wait()
    req = urllib.request.Request(url, headers=dict(UA, **{"Accept-Language": "en"}))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


# ---------- place names ----------

_place_cache = {}


def place_name(lat, lon):
    k = (lat, lon)
    if k in _place_cache:
        return _place_cache[k]
    q = urllib.parse.urlencode(dict(lat=lat, lon=lon, format="jsonv2", zoom=16, addressdetails=1))
    a = http_json(f"{NOMINATIM}/reverse?{q}", NOMI_T).get("address", {})
    p = dict(name=a.get("suburb") or a.get("neighbourhood") or a.get("quarter") or a.get("city_district")
             or a.get("village") or a.get("town") or a.get("city") or "This area",
             city=a.get("city") or a.get("town") or a.get("municipality") or a.get("village") or "",
             state=(a.get("ISO3166-2-lvl4") or "").replace("BR-", "") or a.get("state", ""))
    _place_cache[k] = p
    return p


_geo_cache = {}


def geocode(q):
    q = " ".join(q.split())[:120]
    if q.lower() in _geo_cache:
        return _geo_cache[q.lower()]
    p = urllib.parse.urlencode(dict(q=q, format="jsonv2", addressdetails=1, limit=5, countrycodes="br"))
    out = []
    for r in http_json(f"{NOMINATIM}/search?{p}", NOMI_T):
        a = r.get("address", {})
        main = r.get("name") or r.get("display_name", "").split(",")[0]
        if a.get("road") and a.get("house_number"):
            main = f"{a['road']}, {a['house_number']}"
        area = a.get("suburb") or a.get("neighbourhood") or a.get("city_district") or ""
        city = a.get("city") or a.get("town") or a.get("municipality") or ""
        st = (a.get("ISO3166-2-lvl4") or "").replace("BR-", "")
        sub = " · ".join(x for x in [area if area != main else "", ", ".join(x for x in [city, st] if x)] if x)
        out.append(dict(lat=float(r["lat"]), lon=float(r["lon"]), main=main, sub=sub))
    _geo_cache[q.lower()] = out
    return out


# ---------- walking route along streets ----------

def _straight_order(start, stops):
    """Nearest neighbour then 2-opt on an open path, in metres (same as the demo's fallback)."""
    pts = [start] + stops
    d = lambda i, j: scanner.dist_m(pts[i][0], pts[i][1], pts[j][0], pts[j][1])  # noqa: E731
    left, path, cur = list(range(1, len(pts))), [0], 0
    while left:
        nxt = min(left, key=lambda j: d(cur, j))
        left.remove(nxt)
        path.append(nxt)
        cur = nxt
    improved, guard = True, 0
    while improved and guard < 50:
        improved, guard = False, guard + 1
        for i in range(1, len(path) - 1):
            for k in range(i + 1, len(path)):
                a, b, c = path[i - 1], path[i], path[k]
                e = path[k + 1] if k + 1 < len(path) else None
                before = d(a, b) + (d(c, e) if e is not None else 0)
                after = d(a, c) + (d(b, e) if e is not None else 0)
                if after < before - 0.5:
                    path[i:k + 1] = path[i:k + 1][::-1]
                    improved = True
    return [i - 1 for i in path[1:]]


def _legs(osrm_legs):
    out = []
    for lg in osrm_legs:
        pts = []
        for st in lg.get("steps", []):
            for lon, lat in st["geometry"]["coordinates"]:
                p = [round(lat, 6), round(lon, 6)]
                if not pts or pts[-1] != p:
                    pts.append(p)
        out.append(dict(distance_m=round(lg["distance"]), duration_s=round(lg["duration"]), path=pts))
    return out


def street_route(start, stops):
    """Order stops along streets with OSRM's trip service (foot); fall back to straight-line order routed along
    streets; raise if OSRM is unreachable (the demo then keeps its own straight-line order)."""
    if not stops:
        return dict(source="none", order=[], legs=[])
    pts = [start] + stops
    coords = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in pts)
    opts = "steps=true&geometries=geojson&overview=false"
    if len(pts) <= OSRM_TRIP_MAX:
        # roundtrip from the start; the last leg (back to the start) is dropped
        r = http_json(f"{OSRM}/trip/v1/foot/{coords}?source=first&roundtrip=true&{opts}", OSRM_T, timeout=60)
        if r.get("code") == "Ok":
            pos = [w["waypoint_index"] for w in r["waypoints"]]
            order = [i - 1 for i in sorted(range(1, len(pts)), key=lambda i: pos[i])]
            return dict(source="osrm-trip-foot", order=order, legs=_legs(r["trips"][0]["legs"][:len(stops)]))
    order = _straight_order(start, stops)
    seq = [start] + [stops[i] for i in order]
    coords = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in seq)
    r = http_json(f"{OSRM}/route/v1/foot/{coords}?{opts}", OSRM_T, timeout=60)
    if r.get("code") != "Ok":
        raise RuntimeError(f"osrm: {r.get('code')}")
    return dict(source="osrm-route-foot", order=order, legs=_legs(r["routes"][0]["legs"]))


_route_cache = {}


def route_cached(start, stops):
    h = hashlib.sha1(json.dumps([start, stops]).encode()).hexdigest()
    if h not in _route_cache:
        _route_cache[h] = street_route(start, stops)
    return _route_cache[h]


# ---------- scan jobs ----------

JOBS, JOBS_LOCK = {}, threading.Lock()
SCAN_LOCK = threading.Lock()   # one scan at a time: Esri, Planetary Computer and Overpass stay unhurried


class Job:
    def __init__(self, key, lat, lon, r):
        self.key, self.lat, self.lon, self.r = key, lat, lon, r
        self.status, self.stage, self.stage_t, self.error, self.t0 = "queued", "image", time.monotonic(), None, time.monotonic()

    def set_stage(self, s):
        self.stage, self.stage_t = s, time.monotonic()

    def on_log(self, msg):
        """scan() and context() progress lines -> stage keys. Nothing is printed."""
        m = str(msg)
        if m.startswith("mosaic"):
            self.set_stage("pool")
        elif m.startswith("sentinel-2"):
            self.set_stage("osm")
        elif m.startswith("osm"):
            self.set_stage("heat")
        elif m.startswith("landsat"):
            self.set_stage("low")

    def progress(self):
        st, dt = self.stage, time.monotonic() - self.stage_t
        # detection logs nothing between the mosaic and Sentinel-2: move the strip along on time
        if st == "pool" and dt > 2.5:
            st = "tarp"
        if st == "pool" and dt > 4.5 or st == "tarp" and dt > 4.5:
            st = "pond"
        return dict(status=self.status, stage=st, elapsed_s=round(time.monotonic() - self.t0))

    def run(self):
        with SCAN_LOCK:
            self.status, self.t0 = "running", time.monotonic()
            self.set_stage("image")
            log("scan started")
            try:
                build_scan(self)
                self.status = "done"
                log(f"scan done in {time.monotonic() - self.t0:.0f} s")
            except Exception as ex:
                self.status, self.error = "error", repr(ex)[:200]
                log("scan failed: " + type(ex).__name__)
                traceback.print_exc(limit=3)


def build_scan(job):
    lat, lon, r = job.lat, job.lon, job.r
    out = CACHE / job.key
    (out / "crops").mkdir(parents=True, exist_ok=True)
    res = scanner.scan(lat, lon, r, out=out, use_context=False, log=job.on_log)
    meta, raw_sites = res["meta"], res["sites"]
    try:
        meta["contexto"], arrays = context(lat, lon, r, out, log=job.on_log)
    except Exception as ex:
        meta["contexto"], arrays = dict(error=repr(ex)[:300]), None
    job.set_stage("build")

    z, mpp = meta["imagery"]["zoom"], meta["imagery"]["m_per_px"]
    im, ox, oy, _ = scanner.mosaic(lat, lon, r, z)   # tiles are cached by the scan: no new requests
    gx_c, gy_c = scanner.global_px(lat, lon, z)
    half = int((r + 60) / mpp)
    x0, y0 = int(gx_c - ox - half), int(gy_c - oy - half)
    square = im[max(0, y0):y0 + 2 * half, max(0, x0):x0 + 2 * half]
    cv2.imwrite(str(out / "aerial.jpg"), cv2.resize(square, (AERIAL_PX, AERIAL_PX), interpolation=cv2.INTER_AREA),
                [cv2.IMWRITE_JPEG_QUALITY, 80])
    side_m = 2 * half * mpp

    sites, ch = [], int(CROP_M / mpp)
    for s in raw_sites:
        gx, gy = scanner.global_px(s["lat"], s["lon"], z)
        px, py = int(gx - ox), int(gy - oy)
        crop = im[max(0, py - ch):py + ch, max(0, px - ch):px + ch]
        if crop.size:
            cv2.imwrite(str(out / "crops" / f"{s['id']}.jpg"), cv2.resize(crop, (360, 360), interpolation=cv2.INTER_CUBIC),
                        [cv2.IMWRITE_JPEG_QUALITY, 84])
        x, y = (gx - ox - x0) / (2 * half), (gy - oy - y0) / (2 * half)
        bearing = (math.degrees(math.atan2(x - 0.5, 0.5 - y)) + 360) % 360
        label, check, fix = KINDS.get(s["kind"], (s["kind"].replace("_", " ").capitalize(),
                                                  "Could water be standing here?", "Empty or cover anything that holds water."))
        sites.append(dict(id=s["id"], kind=s["kind"], label=label, check=check, fix=fix, priority=s["priority"],
                          dist_m=s["dist_m"], area_m2=s.get("area_m2"), name=s.get("name"), source=s.get("source"),
                          lat=s["lat"], lon=s["lon"], x=round(x, 4), y=round(y, 4), bearing=round(bearing, 1),
                          crop=f"crops/{s['id']}.jpg"))

    ctx = meta.get("contexto", {})
    has_heat = arrays is not None and arrays.get("anom") is not None
    if arrays is not None:
        draw_overlays(out, arrays, lat, lon, r, z, ox + x0, oy + y0, 2 * half)

    try:
        place = place_name(lat, lon)
    except Exception:
        place = dict(name="This area", city="", state="")
    try:
        route = route_cached([lat, lon], [[s["lat"], s["lon"]] for s in sites])
    except Exception as ex:
        route = dict(source="error", error=type(ex).__name__)

    s2, img = meta.get("sentinel2", {}), meta["imagery"]
    data = dict(
        key=job.key, place=place, center=dict(lat=lat, lon=lon), radius_m=r,
        image=dict(src="aerial.jpg", side_m=round(side_m, 1), px=AERIAL_PX, date=img.get("date"),
                   source="Esri World Imagery" + (f" ({img['provider']})" if img.get("provider") else ""),
                   m_per_px=round(side_m / AERIAL_PX, 3)),
        overlays=dict(heat="heat.png" if has_heat else None, low="low.png" if arrays is not None else None),
        counts=meta["counts"],
        context=dict(heat_anom_c=ctx.get("heat_anom_built_c"), heat_percentile=ctx.get("heat_percentile"),
                     low_ground_share=ctx.get("low_ground_built_share"), low_ground_level=ctx.get("low_ground_level"),
                     landsat_scenes=(ctx.get("landsat") or {}).get("scenes"), sentinel2_date=s2.get("date"),
                     error=ctx.get("error")),
        sources=dict(sentinel2_error=s2.get("error"), osm_error=(meta.get("osm") or {}).get("error")),
        flight=dict(half_within_m=350, ninety_within_m=500, mean_m=288),
        stages=[
            dict(key="image", label="Fetching the aerial image",
                 detail=f"{img.get('date') or 'date unknown'} · {mpp:.1f} m per pixel"),
            dict(key="pool", label="Looking for pools and open tanks"),
            dict(key="tarp", label="Looking for tarps"),
            dict(key="pond", label="Checking ponds on the latest Sentinel-2 pass", detail=s2.get("date") or ""),
            dict(key="osm", label="Listing tyre shops, scrap yards and building sites"),
            dict(key="heat", label="Measuring surface heat",
                 detail=f"{(ctx.get('landsat') or {}).get('scenes', 0)} Landsat passes"),
            dict(key="low", label="Mapping low ground by streams"),
        ],
        sites=sites,
        route=route,
    )
    tmp = out / "demo.json.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(out / "demo.json")


def draw_overlays(out, a, lat, lon, r, z, gx0, gy0, span_px):
    """Heat and low-ground overlays resampled from the 30 m UTM grid onto the aerial square (as demo/prep.py)."""
    from pyproj import Transformer
    crs, tr, *_ = _grid(lat, lon, max(5000, r + 3000))
    ux0, uy1 = tr.c, tr.f
    to_utm = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    N = 256
    ii, jj = np.mgrid[0:N, 0:N]
    gpx, gpy = gx0 + (jj + 0.5) / N * span_px, gy0 + (ii + 0.5) / N * span_px
    lats, lons = np.vectorize(lambda X, Y: scanner.global_ll(X, Y, z))(gpx, gpy)
    ux, uy = to_utm.transform(lons, lats)
    col = np.clip(((ux - ux0) / RES).astype(int), 0, a["hand"].shape[1] - 1)
    row = np.clip(((uy1 - uy) / RES).astype(int), 0, a["hand"].shape[0] - 1)
    if a.get("anom") is not None:
        heat = np.zeros((N, N, 4), np.uint8)
        an = a["anom"][row, col]
        b = a["built"][row, col] & np.isfinite(an)
        t = np.clip(np.nan_to_num(an) / 3.0, 0, 1)
        heat[..., 0], heat[..., 1], heat[..., 2] = 232, (80 + (1 - t) * 90).astype(np.uint8), 31
        heat[..., 3] = np.where(b, np.clip((np.nan_to_num(an) - 0.4) / 2.4, 0, 1) * 190, 0).astype(np.uint8)
        cv2.imwrite(str(out / "heat.png"), cv2.cvtColor(cv2.GaussianBlur(heat, (5, 5), 0), cv2.COLOR_RGBA2BGRA))
    low = np.zeros((N, N, 4), np.uint8)
    hand, stream = a["hand"][row, col], a["streams"][row, col]
    low[..., 0], low[..., 1], low[..., 2] = 31, 138, 148
    low[..., 3] = np.where(stream, 220, np.where(hand < 5, 120, 0)).astype(np.uint8)
    cv2.imwrite(str(out / "low.png"), cv2.cvtColor(cv2.GaussianBlur(low, (5, 5), 0), cv2.COLOR_RGBA2BGRA))


def scan_status(lat, lon, r):
    key = scan_key(lat, lon, r)
    done = CACHE / key / "demo.json"
    if done.exists():
        return 200, json.loads(done.read_text(encoding="utf-8"))
    with JOBS_LOCK:
        job = JOBS.get(key)
        if job and job.status == "error":
            del JOBS[key]   # report once; the next request starts a fresh scan
            return 502, dict(status="error", message="The scan failed. Try again in a minute.")
        if job and job.status == "done" and done.exists():
            return 200, json.loads(done.read_text(encoding="utf-8"))
        if not job or job.status == "done":
            job = JOBS[key] = Job(key, lat, lon, r)
            threading.Thread(target=job.run, daemon=True).start()
        return 202, dict(job.progress(), key=key)


# ---------- HTTP ----------

def _num(qs, name, lo, hi):
    v = float(qs[name][0])
    if not (lo <= v <= hi) or math.isnan(v):
        raise ValueError(name)
    return v


class Handler(SimpleHTTPRequestHandler):
    server_version = "RadarDengue/0.1"

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(DEMO), **kw)

    def log_message(self, fmt, *args):  # path only: the query string can hold a location
        pass

    def log_request(self, code="-", size="-"):
        path = self.path.split("?", 1)[0]
        if path.startswith("/scans/"):
            return
        log(f"{self.command} {path} {int(code) if str(code).isdigit() else code}")

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")   # the demo may also be opened from file://
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        super().end_headers()

    def send_json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        qs = urllib.parse.parse_qs(u.query)
        try:
            if u.path == "/scan":
                lat, lon = round_point(_num(qs, "lat", -60, 60), _num(qs, "lon", -180, 180))
                r = int(_num(qs, "radius", 100, 1000)) if "radius" in qs else 500
                return self.send_json(*scan_status(lat, lon, r))
            if u.path == "/place":
                lat, lon = round_point(_num(qs, "lat", -90, 90), _num(qs, "lon", -180, 180))
                return self.send_json(200, place_name(lat, lon))
            if u.path == "/geocode":
                q = (qs.get("q") or [""])[0].strip()
                return self.send_json(200, dict(results=geocode(q) if len(q) >= 3 else []))
            if u.path == "/health":
                return self.send_json(200, dict(ok=True))
            if u.path.startswith("/scans/"):
                return self.send_scan_file(urllib.parse.unquote(u.path[len("/scans/"):]))
        except (KeyError, ValueError, IndexError):
            return self.send_json(400, dict(status="error", message="Bad parameters."))
        except Exception as ex:
            log(f"{u.path} failed: {type(ex).__name__}")
            return self.send_json(502, dict(status="error", message="An outside service did not answer."))
        return super().do_GET()

    def do_POST(self):
        u = urllib.parse.urlsplit(self.path)
        if u.path != "/route":
            return self.send_json(404, dict(status="error"))
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 200_000:
                raise ValueError("too big")
            body = json.loads(self.rfile.read(n))
            start = [round(float(v), 6) for v in body["start"]][:2]
            stops = [[round(float(p[0]), 6), round(float(p[1]), 6)] for p in body["stops"]][:400]
        except Exception:
            return self.send_json(400, dict(status="error", message="Bad route request."))
        try:
            return self.send_json(200, route_cached(start, stops))
        except Exception as ex:
            log(f"route failed: {type(ex).__name__}")
            return self.send_json(502, dict(status="error", message="The routing service did not answer."))

    def send_scan_file(self, rest):
        key, _, f = rest.partition("/")
        if not KEY_RE.match(key) or not FILE_RE.match(f):
            return self.send_json(404, dict(status="error"))
        p = CACHE / key / f
        if not p.is_file():
            return self.send_json(404, dict(status="error"))
        data = p.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "image/png" if f.endswith(".png") else "image/jpeg")
        self.send_header("Cache-Control", "max-age=86400")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    CACHE.mkdir(exist_ok=True)
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    log(f"Radar Dengue demo on http://localhost:{a.port}/")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
