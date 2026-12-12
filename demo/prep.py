"""Shared material for the three demo screen prototypes (run once, after a scan of the point exists).

From the Venda Nova (BH) test scan and the local Esri tile cache it writes, in demo/shared/:
- aerial.jpg: clean aerial square around the 500 m circle (Esri imagery: local only, gitignored, never published)
- crops/<id>.jpg: a 40 m close-up of each site (same licence note)
- heat.png, low.png: transparent overlays aligned to aerial.jpg (Landsat surface heat, HAND low ground)
- data.js: window.DEMO = {...}, a classic script so the pages also open from file://

Run: .venv/bin/python -I demo/prep.py   (heat and low ground fetch Landsat, DEM and WorldCover windows: ~1 min)
"""
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scanner"))
from context import RES, context  # noqa: E402
from scan import MOSAIC_MARGIN_M, global_ll, global_px, mosaic  # noqa: E402

OUT = ROOT / "demo" / "shared"
(OUT / "crops").mkdir(parents=True, exist_ok=True)
SCAN = ROOT / "scanner" / "out" / "-19.81650_-43.95550_500m" / "sites.json"
d = json.loads(SCAN.read_text())
meta = d["meta"]
lat, lon, r, z, mpp = meta["center"]["lat"], meta["center"]["lon"], meta["radius_m"], 19, meta["imagery"]["m_per_px"]

# English copy per kind: label, one-line "what to check", what a resident does, what an agent does
KINDS = {
    "pool": ("Pool", "Is the water green, or is it empty with rain in it? An untreated pool can breed mosquitoes.",
             "Keep it chlorinated, or cover it if it is not in use."),
    "tank": ("Tank or small pool", "Is it open, or is the lid loose? Open water in a tank can breed mosquitoes.",
             "Close it with a tight lid or a fine screen."),
    "tarp": ("Tarp or plastic cover", "Is rain sitting in its folds? Folds in a tarp can hold rainwater for days.",
             "Stretch it tight or tilt it so the water runs off."),
    "pond": ("Pond", "Is there rubbish or containers along the edge? Open water rarely breeds Aedes; still edges and rubbish can.",
             "Clear rubbish and containers along the edge."),
    "tyres": ("Tyre shop", "Tyres stored outdoors collect water.", "Store tyres under a roof, drilled or dry."),
    "scrap_yard": ("Scrap yard", "Scrap outdoors holds water in many small containers.", "Cover or drain the scrap."),
    "cemetery": ("Cemetery", "Flower vases on graves hold water.", "Fill vases with sand."),
    "construction": ("Building site", "Slabs, drums and materials left outside hold water.", "Drain slabs and cover drums."),
}

im, ox, oy, _ = mosaic(lat, lon, r, z)
gx_c, gy_c = global_px(lat, lon, z)
half = int((r + MOSAIC_MARGIN_M) / mpp)  # aerial square: 2 x 560 m, inside the mosaic
x0, y0 = int(gx_c - ox - half), int(gy_c - oy - half)
square = im[y0:y0 + 2 * half, x0:x0 + 2 * half]
SIZE = 2048
cv2.imwrite(str(OUT / "aerial.jpg"), cv2.resize(square, (SIZE, SIZE), interpolation=cv2.INTER_AREA),
            [cv2.IMWRITE_JPEG_QUALITY, 80])
side_m = 2 * half * mpp

sites = []
ch = int(20 / mpp)  # 40 m crop
for s in d["sites"]:
    gx, gy = global_px(s["lat"], s["lon"], z)
    px, py = int(gx - ox), int(gy - oy)
    crop = im[max(0, py - ch):py + ch, max(0, px - ch):px + ch]
    cv2.imwrite(str(OUT / "crops" / f"{s['id']}.jpg"), cv2.resize(crop, (360, 360), interpolation=cv2.INTER_CUBIC),
                [cv2.IMWRITE_JPEG_QUALITY, 84])
    x, y = (gx - ox - x0) / (2 * half), (gy - oy - y0) / (2 * half)
    bearing = (math.degrees(math.atan2(x - 0.5, 0.5 - y)) + 360) % 360  # 0 = north, clockwise
    label, check, fix = KINDS.get(s["kind"], (s["kind"], s["checar"], ""))
    sites.append(dict(id=s["id"], kind=s["kind"], label=label, check=check, fix=fix, priority=s["priority"],
                      dist_m=s["dist_m"], area_m2=s.get("area_m2"), lat=s["lat"], lon=s["lon"],
                      x=round(x, 4), y=round(y, 4), bearing=round(bearing, 1), crop=f"crops/{s['id']}.jpg"))

# Heat and low-ground overlays, resampled from the 30 m UTM grid onto the aerial square
res, a = context(lat, lon, r, log=lambda *m: None)
zone = int((lon + 180) // 6) + 1
to_utm = Transformer.from_crs("EPSG:4326", f"EPSG:{32700 + zone if lat < 0 else 32600 + zone}", always_xy=True)
# rebuild the grid origin the same way context._grid does
gxu, gyu = to_utm.transform(lon, lat)
hb = max(5000, r + 3000)
ux0, uy1 = math.floor((gxu - hb) / RES) * RES, math.ceil((gyu + hb) / RES) * RES
N = 256
ii, jj = np.mgrid[0:N, 0:N]
gpx = ox + x0 + (jj + 0.5) / N * 2 * half
gpy = oy + y0 + (ii + 0.5) / N * 2 * half
lats, lons = np.vectorize(lambda X, Y: global_ll(X, Y, z))(gpx, gpy)
ux, uy = to_utm.transform(lons, lats)
col = np.clip(((ux - ux0) / RES).astype(int), 0, a["hand"].shape[1] - 1)
row = np.clip(((uy1 - uy) / RES).astype(int), 0, a["hand"].shape[0] - 1)

heat = np.zeros((N, N, 4), np.uint8)
if a["anom"] is not None:
    an = a["anom"][row, col]
    b = a["built"][row, col] & np.isfinite(an)
    t = np.clip(an / 3.0, 0, 1)  # 0 to +3 °C above the area around
    heat[..., 0], heat[..., 1], heat[..., 2] = 232, (80 + (1 - t) * 90).astype(np.uint8), 31  # orange family
    heat[..., 3] = np.where(b, np.clip((an - 0.4) / 2.4, 0, 1) * 190, 0).astype(np.uint8)
cv2.imwrite(str(OUT / "heat.png"), cv2.cvtColor(cv2.GaussianBlur(heat, (5, 5), 0), cv2.COLOR_RGBA2BGRA))

low = np.zeros((N, N, 4), np.uint8)
hand = a["hand"][row, col]
lowm = hand < 5
stream = a["streams"][row, col]
low[..., 0], low[..., 1], low[..., 2] = 31, 138, 148  # teal
low[..., 3] = np.where(stream, 220, np.where(lowm, 120, 0)).astype(np.uint8)
cv2.imwrite(str(OUT / "low.png"), cv2.cvtColor(cv2.GaussianBlur(low, (5, 5), 0), cv2.COLOR_RGBA2BGRA))

ctx = meta["contexto"]
DEMO = dict(
    place=dict(name="Venda Nova", city="Belo Horizonte", state="MG"),
    center=dict(lat=lat, lon=lon), radius_m=r,
    image=dict(src="aerial.jpg", side_m=round(side_m, 1), px=SIZE, date=meta["imagery"]["date"],
               source="Esri World Imagery (Vantor)", m_per_px=round(side_m / SIZE, 3)),
    overlays=dict(heat="heat.png", low="low.png"),
    counts=meta["counts"],
    context=dict(heat_anom_c=ctx["heat_anom_built_c"], heat_percentile=ctx["heat_percentile"],
                 low_ground_share=ctx["low_ground_built_share"], low_ground_level=ctx["low_ground_level"],
                 landsat_scenes=ctx["landsat"]["scenes"], sentinel2_date=meta["sentinel2"]["date"]),
    flight=dict(half_within_m=350, ninety_within_m=500, mean_m=288),
    stages=[
        dict(key="image", label="Fetching the aerial image", detail=f"{meta['imagery']['date']} · 0.3 m per pixel"),
        dict(key="pool", label="Looking for pools and open tanks"),
        dict(key="tarp", label="Looking for tarps"),
        dict(key="pond", label="Checking ponds on the latest Sentinel-2 pass", detail=meta["sentinel2"]["date"]),
        dict(key="osm", label="Listing tyre shops, scrap yards and building sites"),
        dict(key="heat", label="Measuring surface heat", detail=f"{ctx['landsat']['scenes']} Landsat passes"),
        dict(key="low", label="Mapping low ground by streams"),
    ],
    sites=sites,
)
(OUT / "data.js").write_text("// Built by demo/prep.py. Do not edit by hand.\nwindow.DEMO = "
                             + json.dumps(DEMO, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
print(f"aerial {SIZE}px = {side_m:.0f} m; {len(sites)} sites; heat {a['anom'] is not None}; "
      f"low share {res.get('low_ground_built_share')}")
