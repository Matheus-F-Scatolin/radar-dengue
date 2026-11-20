"""Ocean and wind fields for prototype 6 (the globe opening).

- Sea surface temperature anomaly: NOAA OISST v2.1 (PSL OPeNDAP), mean of the last 7 available days, 0.5 deg.
- Surface wind: NOAA GFS 1.0 deg analysis (f000), 10 m U/V, from the NOAA Open Data bucket on AWS.
Both are US government works (public domain).

Writes prototypes/6-mergulho/ocean.js (window.OCEAN = {...}, a classic script so the page works from file://):
the SST anomaly as an 8-bit PNG data URI (value = round((anom + 5) * 25.4), clipped; 255 = land or ice) and the
wind as Int8 base64 (0.5 m/s steps). Raw downloads go to RAW (a scratch dir passed as the first argument).
Run: .venv/bin/python -I prototypes/prep_ocean.py /path/to/scratch/raw
"""
import base64
import datetime as dt
import io
import json
import sys
import urllib.request
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "prototypes" / "6-mergulho" / "ocean.js"
RAW = Path(sys.argv[1])
RAW.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "radar-dengue-prototype"}


def get(url, path, headers=None):
    if not path.exists():
        req = urllib.request.Request(url, headers={**UA, **(headers or {})})
        with urllib.request.urlopen(req, timeout=300) as r:
            path.write_bytes(r.read())
    return path


# ---------- SST anomaly (OISST, last 7 days, every 2nd cell = 0.5 deg) ----------
year = dt.date.today().year
B = f"https://psl.noaa.gov/thredds/dodsC/Datasets/noaa.oisst.v2.highres/sst.day.anom.{year}.nc"
dds = urllib.request.urlopen(urllib.request.Request(B + ".dds", headers=UA), timeout=120).read().decode()
nt = int(dds.split("time[time = ")[1].split("]")[0])
import re  # noqa: E402

days, grids = [], []
for t in range(nt - 7, nt):  # one request per day; the server cuts long responses
    q = f"anom%5B{t}%5D%5B0:2:719%5D%5B0:2:1439%5D"
    txt = get(f"{B}.ascii?{q}", RAW / f"oisst_{year}_{t}.txt").read_text()
    rows = [ln.split("], ", 1)[1] for ln in txt.splitlines() if re.match(r"^\[\d+\]\[\d+\], ", ln)]
    if len(rows) != 360:
        sys.exit(f"OISST day {t}: {len(rows)} rows")
    grids.append(np.array([[float(v) for v in r.split(",")] for r in rows], dtype=np.float32))
    tt = get(f"{B}.ascii?time%5B{t}%5D", RAW / f"oisst_{year}_{t}_time.txt").read_text()
    days.append(float(tt.strip().splitlines()[-1].split(",")[-1]))
a = np.stack(grids)                                   # lat -89.875..89.875 (south first), lon 0.125..359.875
a[(a < -25) | (a > 25)] = np.nan
anom = np.nanmean(a, axis=0)
d0 = dt.date(1800, 1, 1)
dates = [str(d0 + dt.timedelta(days=int(d))) for d in (days[0], days[-1])]

# Nino 3.4 box (5N-5S, 170W-120W) mean, area-weighted by cos(lat)
lat = -89.875 + 0.5 * np.arange(360)
lon = 0.125 + 0.5 * np.arange(720)
la, lo = np.meshgrid(lat, lon, indexing="ij")
box = (np.abs(la) <= 5) & (lo >= 190) & (lo <= 240)
w = np.cos(np.radians(la))
nino34 = float(np.nansum(anom[box] * w[box]) / np.sum(w[box][~np.isnan(anom[box])]))

# re-centre to -180..180, north up, encode
anom = np.roll(anom, 360, axis=1)[::-1]
enc = np.where(np.isnan(anom), 255, np.clip(np.round((anom + 5) * 25.4), 0, 254)).astype(np.uint8)
buf = io.BytesIO()
Image.fromarray(enc, "L").save(buf, "PNG", optimize=True)
sst_uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

# ---------- GFS 10 m wind, analysis of the latest complete 00z run ----------
S3 = "https://noaa-gfs-bdp-pds.s3.amazonaws.com"
wind = None
for back in range(0, 4):
    day = (dt.date.today() - dt.timedelta(days=back)).strftime("%Y%m%d")
    key = f"gfs.{day}/00/atmos/gfs.t00z.pgrb2.1p00.f000"
    try:
        idx = urllib.request.urlopen(urllib.request.Request(f"{S3}/{key}.idx", headers=UA), timeout=60).read().decode()
    except Exception:
        continue
    lines = idx.strip().splitlines()
    parts = []
    for i, ln in enumerate(lines):
        f = ln.split(":")
        if f[3] in ("UGRD", "VGRD") and f[4] == "10 m above ground":
            start, end = int(f[1]), int(lines[i + 1].split(":")[1]) - 1
            p = get(f"{S3}/{key}", RAW / f"gfs_{day}_{f[3]}.grb2", {"Range": f"bytes={start}-{end}"})
            parts.append((f[3], p))
    if len(parts) == 2:
        uv = {}
        for name, p in parts:
            with rasterio.open(p) as src:
                uv[name] = src.read(1).astype(np.float32)   # 181 x 360, lat 90..-90, lon 0..359
        wind = dict(day=f"{day[:4]}-{day[4:6]}-{day[6:]}", u=uv["UGRD"], v=uv["VGRD"])
        break
if wind is None:
    sys.exit("No GFS run found in the last 4 days")


def b64i8(x):
    x = np.roll(x, 180, axis=1)                    # lon -180..179
    return base64.b64encode(np.clip(np.round(x * 2), -127, 127).astype(np.int8).tobytes()).decode()


data = dict(
    sst=dict(uri=sst_uri, w=720, h=360, lon0=-179.875, lat0=89.875, step=0.5, scale=25.4, offset=-5,
             from_=dates[0], to=dates[1], nino34=round(nino34, 2),
             source="NOAA OISST v2.1 (PSL), média diária de anomalia"),
    wind=dict(u=b64i8(wind["u"]), v=b64i8(wind["v"]), w=360, h=181, lon0=-180, lat0=90, step=1, scale=0.5,
              date=wind["day"], source="NOAA GFS 1.0°, análise 00 UTC, vento a 10 m"),
)
js = "// Built by prototypes/prep_ocean.py. Do not edit by hand. NOAA data, public domain.\nwindow.OCEAN = "
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(js + json.dumps(data).replace('"from_"', '"from"') + ";\n")
print(OUT, f"{OUT.stat().st_size/1e3:.0f} kB", "SST", dates, "Nino3.4 ~", round(nino34, 2), "wind", wind["day"])
