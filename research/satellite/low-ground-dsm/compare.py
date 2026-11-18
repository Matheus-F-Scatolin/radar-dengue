"""Is "homes on low ground" an artefact of the Copernicus surface model in high-rise areas?

For a few public points, recomputes the scanner's low-ground share (built cells in a 500 m circle with HAND < 5 m)
on three 30 m DEMs, with the same grid, pysheds steps and stream threshold as `scanner/context.py`:
  glo30   Copernicus DEM GLO-30, a surface model (what the scanner uses)
  fabdem  FABDEM v1-2: GLO-30 with buildings and trees removed (CC BY-NC-SA 4.0)
  anadem  ANADEM v1: GLO-30 with vegetation bias removed, South America (paper CC BY 4.0; data licence not stated)
plus `glo30_20km`: GLO-30 on a 20 km box instead of 10 km (domain-size check).

Checks against mapped data:
  streams    derived stream cells vs OSM waterways (all points) and GeoSampa `drenagem` (SP), within 2 km of the point
  elevation  DEM minus GeoSampa `ponto_cotado` ground spot heights (SP only), within 1.5 km of the point

Run: .venv/bin/python -I research/satellite/low-ground-dsm/compare.py
Writes results.csv, results.json, low-ground-by-dem.png, streams-vila-olimpia.png here; downloads go to raw/ (gitignored).
"""
import csv
import json
import math
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "scanner"))
import context as C  # noqa: E402

RAW = HERE / "raw"
RAW.mkdir(exist_ok=True)
UA = {"User-Agent": "radar-dengue-research/0.1"}

# Public places, picked by hand (never user locations).
POINTS = [
    ("sp_vila_olimpia", "SP Vila Olímpia (high-rise, Pinheiros floodplain)", -23.5945, -46.6890, True),
    ("sp_paulista", "SP Paulista Av. at MASP (high-rise, ridge)", -23.5614, -46.6559, True),
    ("sp_jardim_helena", "SP Jardim Helena (low-rise, Tietê floodplain)", -23.4895, -46.4180, True),
    ("sp_cidade_ademar", "SP Cidade Ademar (low-rise, hilly)", -23.6700, -46.6530, True),
    ("bh_example", "BH example (scanner README)", -19.8165, -43.9555, False),
    ("rio_tijuca", "Rio Tijuca, Praça Saens Peña (mid/high-rise, valley)", -22.9245, -43.2328, False),
]
DEMS = ["glo30", "fabdem", "anadem", "glo30_20km"]
RADIUS = 500
STREAM_R_M = 2000   # stream comparison radius
SPOT_R_M = 1500     # spot-height comparison radius
NEAR_CELLS = 3      # "matches a mapped stream" = within 90 m


def get(url, path, timeout=180):
    """Download once into raw/, then reuse."""
    if not path.exists():
        # curl, not urllib: GeoSampa's certificate chain only validates against the system store
        tmp = path.with_suffix(path.suffix + ".part")
        subprocess.run(["curl", "-sSfL", "--retry", "4", "--retry-delay", "15", "--retry-all-errors", "--max-time", str(timeout), "-A", UA["User-Agent"], "-o", str(tmp), url], check=True)
        tmp.rename(path)
        time.sleep(1)  # throttle
    return path


# ---------- DEMs on the scanner grid ----------

def dem_glo30(lat, lon, g):
    from rasterio.enums import Resampling
    from pyproj import Transformer
    crs, tr, w, h, _ = g
    T = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    lons, lats = T.transform([tr.c, tr.c + w * C.RES], [tr.f - h * C.RES, tr.f])
    items = C._search({"collections": ["cop-dem-glo-30"], "bbox": [min(lons), min(lats), max(lons), max(lats)], "limit": 8})
    tok = C._token("cop-dem-glo-30")
    elev = np.full((h, w), np.nan, np.float32)
    for href in {it["assets"]["data"]["href"] for it in items}:
        a = C._warp(href + "?" + tok, crs, tr, w, h, Resampling.bilinear, -32767).astype(np.float32)
        ok = (a > -1000) & (a != 0)
        elev[ok] = a[ok]
    return elev


def _corners(g):
    from pyproj import Transformer
    crs, tr, w, h, _ = g
    T = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    xs = [tr.c, tr.c + w * C.RES]
    ys = [tr.f - h * C.RES, tr.f]
    return [T.transform(x, y) for x in xs for y in ys]


def dem_fabdem(lat, lon, g):
    """FABDEM v1-2 1-degree tiles from the Hugging Face mirror of the Bristol release (same files, CC BY-NC-SA 4.0)."""
    from rasterio.enums import Resampling
    crs, tr, w, h, _ = g
    tiles = set()
    for lo, la in _corners(g):
        fl, fo = math.floor(la), math.floor(lo)
        name = f"{'S' if fl < 0 else 'N'}{abs(fl):02d}{'W' if fo < 0 else 'E'}{abs(fo):03d}"
        gl, go = math.floor(fl / 10) * 10, math.floor(fo / 10) * 10
        folder = (f"{'S' if gl < 0 else 'N'}{abs(gl):02d}{'W' if go < 0 else 'E'}{abs(go):03d}-"
                  f"{'S' if gl + 10 < 0 else 'N'}{abs(gl + 10):02d}{'W' if go + 10 < 0 else 'E'}{abs(go + 10):03d}_FABDEM_V1-2")
        tiles.add((folder, f"{name}_FABDEM_V1-2.tif"))
    elev = np.full((h, w), np.nan, np.float32)
    (RAW / "fabdem").mkdir(exist_ok=True)
    for folder, fn in tiles:
        p = get(f"https://huggingface.co/datasets/pavelzaitsau/fabdem-v12/resolve/main/tiles/{folder}/{fn}",
                RAW / "fabdem" / fn, timeout=600)
        a = C._warp(str(p), crs, tr, w, h, Resampling.bilinear, -9999).astype(np.float32)
        ok = a > -1000
        elev[ok] = a[ok]
    return elev


def dem_anadem(lat, lon, g):
    """ANADEM v1 MGRS grid-zone tiles (6 x 8 degrees, tiled COG-like GeoTIFF): read by HTTP range, no full download."""
    from rasterio.enums import Resampling
    crs, tr, w, h, _ = g
    bands = "CDEFGHJKLMNPQRSTUVWX"
    tiles = {f"{int((lo + 180) // 6) + 1}{bands[int((la + 80) // 8)]}" for lo, la in _corners(g)}
    elev = np.full((h, w), np.nan, np.float32)
    for t in tiles:
        a = C._warp(f"/vsicurl/https://metadados.snirh.gov.br/files/anadem_v1_tiles/anadem_v1_{t}.tif",
                    crs, tr, w, h, Resampling.bilinear, -9999).astype(np.float32)
        ok = a > -1000
        elev[ok] = a[ok]
    return elev


def hand_of(elev, g):
    """Same steps as scanner/context.py low_ground()."""
    crs, tr, w, h, _ = g
    if not hasattr(np, "in1d"):
        np.in1d = lambda a, b, **k: np.isin(np.ravel(a), b, **k)
    import pyproj
    from pysheds.grid import Grid
    from pysheds.sview import Raster, ViewFinder
    e = np.where(np.isfinite(elev), elev, np.nanmin(elev)).astype(np.float32)
    vf = ViewFinder(affine=tr, shape=e.shape, crs=pyproj.Proj(crs), nodata=np.float32(-9999))
    gr = Grid(viewfinder=vf)
    dem = gr.resolve_flats(gr.fill_depressions(gr.fill_pits(Raster(e, viewfinder=vf))))
    fdir = gr.flowdir(dem)
    acc = gr.accumulation(fdir)
    hand = np.asarray(gr.compute_hand(fdir, dem, acc > C.STREAM_CELLS), np.float32)
    return hand, np.asarray(acc, np.float32) > C.STREAM_CELLS


# ---------- mapped references ----------

def _bbox_ll(lat, lon, half_m):
    dlat = half_m / 111_320
    dlon = half_m / (111_320 * math.cos(math.radians(lat)))
    return lat - dlat, lon - dlon, lat + dlat, lon + dlon


def osm_waterways(key, lat, lon, half_m=3000):
    s, w, n, e = _bbox_ll(lat, lon, half_m)
    q = f'[out:json][timeout:90];way["waterway"~"^(river|stream|canal|drain|ditch|brook)$"]({s},{w},{n},{e});out geom;'
    p = get("https://overpass-api.de/api/interpreter?" + urllib.parse.urlencode({"data": q}), RAW / f"osm_{key}.json")
    els = json.loads(p.read_text())["elements"]
    return [dict(type="LineString", coordinates=[(pt["lon"], pt["lat"]) for pt in el["geometry"]],
                 tunnel=el.get("tags", {}).get("tunnel")) for el in els if el.get("geometry")]


WFS = "https://wfs.geosampa.prefeitura.sp.gov.br/geoserver/ows"


def geosampa(layer, key, lat, lon, half_m):
    s, w, n, e = _bbox_ll(lat, lon, half_m)
    qs = dict(service="WFS", version="2.0.0", request="GetFeature", typeNames=f"geoportal:{layer}",
              outputFormat="application/json", srsName="EPSG:4326", count="10000",
              bbox=f"{s},{w},{n},{e},urn:ogc:def:crs:EPSG::4326")
    p = get(WFS + "?" + urllib.parse.urlencode(qs), RAW / f"geosampa_{layer}_{key}.json")
    return json.loads(p.read_text())["features"]


def rasterize_lines(lines, g):
    from pyproj import Transformer
    from rasterio.features import rasterize
    crs, tr, w, h, _ = g
    T = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    shapes = []
    for ln in lines:
        xs, ys = T.transform(*zip(*ln["coordinates"]))
        shapes.append(({"type": "LineString", "coordinates": list(zip(xs, ys))}, 1))
    if not shapes:
        return np.zeros((h, w), bool)
    return rasterize(shapes, out_shape=(h, w), transform=tr, all_touched=True, fill=0).astype(bool)


def stream_match(derived, mapped, zone):
    from scipy.ndimage import distance_transform_edt
    if not mapped[zone].any() or not derived[zone].any():
        return dict(precision=None, recall=None)
    d_to_mapped = distance_transform_edt(~mapped)
    d_to_derived = distance_transform_edt(~derived)
    return dict(precision=float(np.mean(d_to_mapped[derived & zone] <= NEAR_CELLS)),
                recall=float(np.mean(d_to_derived[mapped & zone] <= NEAR_CELLS)))


def sample(elev, g, lonlat):
    from pyproj import Transformer
    crs, tr, w, h, _ = g
    T = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    out = []
    for lo, la in lonlat:
        x, y = T.transform(lo, la)
        c, r = (x - tr.c) / C.RES - 0.5, (tr.f - y) / C.RES - 0.5
        c0, r0 = int(math.floor(c)), int(math.floor(r))
        if 0 <= c0 < w - 1 and 0 <= r0 < h - 1:
            fc, fr = c - c0, r - r0
            v = (elev[r0, c0] * (1 - fc) * (1 - fr) + elev[r0, c0 + 1] * fc * (1 - fr)
                 + elev[r0 + 1, c0] * (1 - fc) * fr + elev[r0 + 1, c0 + 1] * fc * fr)
            out.append(float(v))
        else:
            out.append(np.nan)
    return np.array(out)


# ---------- run ----------

def run_point(key, label, lat, lon, is_sp, keep):
    rows = []
    g10 = C._grid(lat, lon, max(5000, RADIUS + 3000))
    g20 = C._grid(lat, lon, 10000)
    osm = osm_waterways(key, lat, lon)
    gs_drain = geosampa("drenagem", key, lat, lon, 3000) if is_sp else []
    gs_spots = geosampa("ponto_cotado", key, lat, lon, SPOT_R_M) if is_sp else []
    for dem in DEMS:
        g = g20 if dem == "glo30_20km" else g10
        crs, tr, w, h, (cx, cy) = g
        yy, xx = np.mgrid[0:h, 0:w]
        d2 = (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2
        circle = d2 <= (RADIUS / C.RES) ** 2
        szone = d2 <= (STREAM_R_M / C.RES) ** 2
        b = C.built(lat, lon, g)
        elev = {"glo30": dem_glo30, "glo30_20km": dem_glo30, "fabdem": dem_fabdem, "anadem": dem_anadem}[dem](lat, lon, g)
        hand, streams = hand_of(elev, g)
        inb = circle & b
        row = dict(point=key, label=label, dem=dem, built_cells=int(inb.sum()),
                   low_share=round(float(np.mean(hand[inb] < C.LOW_HAND_M)), 3),
                   hand_median_m=round(float(np.nanmedian(hand[inb])), 1),
                   # NaN = pysheds found no stream downhill inside the box; the scanner counts it as "not low"
                   hand_nan_share=round(float(np.mean(~np.isfinite(hand[inb]))), 3),
                   elev_built_median_m=round(float(np.nanmedian(elev[inb])), 1),
                   stream_km_2km=round(float(streams[szone].sum()) * C.RES / 1000, 1))
        osm_r = rasterize_lines(osm, g)
        m = stream_match(streams, osm_r, szone)
        row.update(osm_precision=m["precision"], osm_recall=m["recall"])
        if is_sp:
            gs_r = rasterize_lines([dict(coordinates=f["geometry"]["coordinates"]) for f in gs_drain
                                    if f["geometry"] and f["geometry"]["type"] == "LineString"], g)
            m = stream_match(streams, gs_r, szone)
            row.update(geosampa_precision=m["precision"], geosampa_recall=m["recall"])
            pts = [(f["geometry"]["coordinates"], f["properties"]["cd_altitude"]) for f in gs_spots
                   if f["geometry"] and f["properties"]["cd_altitude"]]
            z = sample(elev, g, [p for p, _ in pts]) - np.array([a for _, a in pts], float)
            z = z[np.isfinite(z)]
            row.update(spots_n=int(z.size), dem_minus_spot_median_m=round(float(np.median(z)), 1),
                       dem_minus_spot_p90_m=round(float(np.percentile(z, 90)), 1))
        for k, v in row.items():
            if isinstance(v, float) and k.endswith(("precision", "recall")):
                row[k] = round(v, 2)
        print(row, flush=True)
        rows.append(row)
        if keep is not None and dem != "glo30_20km":
            keep[dem] = dict(hand=hand, streams=streams, built=b, osm=osm_r, gs=gs_r if is_sp else None,
                             center=(cx, cy), elev=elev)
    return rows


def sanity(lat, lon):
    """My GLO-30 path must give the scanner's own number."""
    g = C._grid(lat, lon, max(5000, RADIUS + 3000))
    crs, tr, w, h, (cx, cy) = g
    yy, xx = np.mgrid[0:h, 0:w]
    circle = (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= (RADIUS / C.RES) ** 2
    b = C.built(lat, lon, g)
    hand_s, _ = C.low_ground(lat, lon, g, log=lambda *a: None)
    hand_m, _ = hand_of(dem_glo30(lat, lon, g), g)
    return float(np.mean(hand_s[circle & b] < C.LOW_HAND_M)), float(np.mean(hand_m[circle & b] < C.LOW_HAND_M))


COL = {"glo30": "#8a8984", "fabdem": "#2a78d6", "anadem": "#7fb0e8", "glo30_20km": "#d9d8d4"}
NAMES = {"glo30": "Copernicus GLO-30 (surface, scanner)", "fabdem": "FABDEM (buildings and trees removed)",
         "anadem": "ANADEM (vegetation removed)", "glo30_20km": "GLO-30, 20 km box"}


def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)


def chart(rows, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    pts = [p[0] for p in POINTS]
    short = {"sp_vila_olimpia": "SP Vila Olímpia\nhigh-rise, floodplain", "sp_paulista": "SP Paulista\nhigh-rise, ridge",
             "sp_jardim_helena": "SP Jardim Helena\nlow-rise, floodplain", "sp_cidade_ademar": "SP Cidade Ademar\nlow-rise, hilly",
             "bh_example": "BH example\nscanner README", "rio_tijuca": "Rio Tijuca\nvalley"}
    dems = ["glo30", "fabdem", "anadem"]
    fig, ax = plt.subplots(figsize=(9.5, 4.6))
    wbar = 0.26
    for i, d in enumerate(dems):
        vals = [next(r["low_share"] for r in rows if r["point"] == p and r["dem"] == d) * 100 for p in pts]
        xs = np.arange(len(pts)) + (i - 1) * wbar
        ax.bar(xs, vals, wbar * 0.95, color=COL[d], label=NAMES[d])
        for x, v in zip(xs, vals):
            ax.text(x, v + 1, f"{v:.0f}", ha="center", fontsize=7.5, color="#0b0b0b")
    ax.axhline(21.7, color="#0b0b0b", lw=0.8, ls="--", label="BH 80th percentile, 21.7% (scanner's 'high')")
    ax.set_xticks(np.arange(len(pts)), [short[p] for p in pts], fontsize=8)
    ax.set_ylabel("built cells < 5 m above nearest stream (%)", fontsize=8.5)
    ax.set_ylim(0, 100)
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    _style(ax)
    ax.set_title("Homes on low ground, 500 m circle, by elevation model", loc="left", fontsize=10.5)
    fig.text(0.01, 0.01, "Sources: Copernicus DEM GLO-30 (ESA), FABDEM v1-2 (Univ. Bristol, CC BY-NC-SA 4.0), "
             "ANADEM v1 (ANA / IPH-UFRGS), ESA WorldCover 2021. HAND via pysheds, streams drain ≥ 0.25 km².",
             fontsize=6.8, color="#52514e")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def maps(keep, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    dems = ["glo30", "fabdem", "anadem"]
    fig, axs = plt.subplots(1, 3, figsize=(11, 4.3))
    for ax, d in zip(axs, dems):
        k = keep[d]
        cx, cy = k["center"]
        pad = STREAM_R_M / C.RES
        x0, x1, y0, y1 = int(cx - pad), int(cx + pad), int(cy - pad), int(cy + pad)
        layer = np.zeros(k["hand"].shape, np.uint8)
        layer[k["built"]] = 1
        layer[k["built"] & (k["hand"] < C.LOW_HAND_M)] = 2
        layer[k["streams"]] = 3
        ax.imshow(layer[y0:y1, x0:x1], cmap=ListedColormap(["#fcfcfb", "#d9d8d4", "#7fb0e8", "#104281"]),
                  vmin=0, vmax=3, interpolation="nearest")
        ref = k["gs"][y0:y1, x0:x1]
        yy, xx = np.nonzero(ref)
        ax.scatter(xx, yy, s=1.2, color="#0b0b0b", lw=0)
        ax.add_patch(plt.Circle((cx - x0, cy - y0), RADIUS / C.RES, fill=False, color="#0b0b0b", lw=1.2, ls="--"))
        ax.set_title(NAMES[d], fontsize=9, loc="left")
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_visible(False)
    fig.suptitle("SP Vila Olímpia, 4 km box: derived streams (dark blue), built cells < 5 m above them (light blue), "
                 "mapped drainage (black dots)", x=0.01, ha="left", fontsize=9.5)
    fig.text(0.01, 0.02, "Mapped drainage: GeoSampa `drenagem` (open, buried and canalised streams). Dashed circle: 500 m. "
             "Grey: built (ESA WorldCover 2021). 30 m cells.", fontsize=7, color="#52514e")
    fig.tight_layout(rect=(0, 0.04, 1, 0.94))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    if "--chart-only" in sys.argv:  # redraw the bar chart from results.csv
        with open(HERE / "results.csv") as f:
            chart([dict(r, low_share=float(r["low_share"])) for r in csv.DictReader(f)], HERE / "low-ground-by-dem.png")
        return
    if "--maps-only" in sys.argv:  # redraw the Vila Olímpia maps without rerunning every point
        keep = {}
        run_point(*POINTS[0], keep)
        maps(keep, HERE / "streams-vila-olimpia.png")
        return
    s, m = sanity(POINTS[0][2], POINTS[0][3])
    print(f"sanity: scanner low_ground {s:.3f} vs this script {m:.3f}")
    rows, keep = [], {}
    for key, label, lat, lon, is_sp in POINTS:
        rows += run_point(key, label, lat, lon, is_sp, keep if key == "sp_vila_olimpia" else None)
    cols = sorted({k for r in rows for k in r}, key=lambda k: list(rows[0]).index(k) if k in rows[0] else 99)
    for r in rows:
        for k in ("geosampa_precision", "geosampa_recall", "spots_n", "dem_minus_spot_median_m", "dem_minus_spot_p90_m"):
            r.setdefault(k, None)
    cols = list(rows[0].keys())
    for k in ("geosampa_precision", "geosampa_recall", "spots_n", "dem_minus_spot_median_m", "dem_minus_spot_p90_m"):
        if k not in cols:
            cols.append(k)
    with open(HERE / "results.csv", "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=cols)
        wr.writeheader()
        wr.writerows(rows)
    (HERE / "results.json").write_text(json.dumps(dict(sanity=dict(scanner=s, script=m), rows=rows), indent=1,
                                                  ensure_ascii=False))
    chart(rows, HERE / "low-ground-by-dem.png")
    maps(keep, HERE / "streams-vila-olimpia.png")


if __name__ == "__main__":
    main()
