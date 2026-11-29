"""Data for the landing page: writes prototypes/7-tampa/data.js (window.TAMPA = {...}, a classic script).

- seasons: per season, the ONI band and how many of the 27 capitals had a bad dengue year (January to June
  cases in the top quarter of that capital's 17 seasons), from research/el-nino/capitals/seasons.csv
  (InfoDengue and NOAA ONI, our analysis).
- sst: the sea surface temperature anomaly, mean of the last 7 available days, 0.5 deg, from NOAA OISST v2.1
  (PSL OPeNDAP; US government work, public domain), as an 8-bit PNG data URI (value = round((anom + 5) * 25.4),
  clipped; 255 = land or ice).

Run: .venv/bin/python -I prototypes/7-tampa/prep.py RAW_DIR      (RAW_DIR: a scratch folder for the downloads)
     .venv/bin/python -I prototypes/7-tampa/prep.py --keep-sst   (seasons only; keeps the SST already in data.js)
"""
import base64
import datetime as dt
import io
import json
import re
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "data.js"
UA = {"User-Agent": "radar-dengue-prototype"}


def seasons():
    df = pd.read_csv(ROOT / "research" / "el-nino" / "capitals" / "seasons.csv")
    df["bad"] = df["jan_jun"] >= df.groupby("geocode")["jan_jun"].transform(lambda s: s.quantile(0.75))
    oni = df.groupby("season")["oni"].first()
    band = lambda v: "strong" if v >= 1.5 else ("weak_moderate" if v >= 0.5 else "none")  # noqa: E731
    return [dict(season=x, band=band(oni[x]), capitals_bad=int(df[df.season == x].bad.sum()))
            for x in sorted(df.season.unique())]


def sst(raw):
    raw.mkdir(parents=True, exist_ok=True)

    def get(url, path):
        if not path.exists():
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r:
                path.write_bytes(r.read())
        return path

    year = dt.date.today().year
    B = f"https://psl.noaa.gov/thredds/dodsC/Datasets/noaa.oisst.v2.highres/sst.day.anom.{year}.nc"
    dds = urllib.request.urlopen(urllib.request.Request(B + ".dds", headers=UA), timeout=120).read().decode()
    nt = int(dds.split("time[time = ")[1].split("]")[0])
    days, grids = [], []
    for t in range(nt - 7, nt):  # one request per day; the server cuts long responses
        q = f"anom%5B{t}%5D%5B0:2:719%5D%5B0:2:1439%5D"
        txt = get(f"{B}.ascii?{q}", raw / f"oisst_{year}_{t}.txt").read_text()
        rows = [ln.split("], ", 1)[1] for ln in txt.splitlines() if re.match(r"^\[\d+\]\[\d+\], ", ln)]
        if len(rows) != 360:
            sys.exit(f"OISST day {t}: {len(rows)} rows")
        grids.append(np.array([[float(v) for v in r.split(",")] for r in rows], dtype=np.float32))
        tt = get(f"{B}.ascii?time%5B{t}%5D", raw / f"oisst_{year}_{t}_time.txt").read_text()
        days.append(float(tt.strip().splitlines()[-1].split(",")[-1]))
    a = np.stack(grids)                                   # lat -89.875..89.875 (south first), lon 0.125..359.875
    a[(a < -25) | (a > 25)] = np.nan
    anom = np.nanmean(a, axis=0)
    d0 = dt.date(1800, 1, 1)
    dates = [str(d0 + dt.timedelta(days=int(d))) for d in (days[0], days[-1])]
    # Nino 3.4 box (5N-5S, 170W-120W) mean, area-weighted by cos(lat)
    la, lo = np.meshgrid(-89.875 + 0.5 * np.arange(360), 0.125 + 0.5 * np.arange(720), indexing="ij")
    box = (np.abs(la) <= 5) & (lo >= 190) & (lo <= 240)
    w = np.cos(np.radians(la))
    nino34 = float(np.nansum(anom[box] * w[box]) / np.sum(w[box][~np.isnan(anom[box])]))
    anom = np.roll(anom, 360, axis=1)[::-1]               # re-centre to -180..180, north up
    enc = np.where(np.isnan(anom), 255, np.clip(np.round((anom + 5) * 25.4), 0, 254)).astype(np.uint8)
    from PIL import Image
    buf = io.BytesIO()
    Image.fromarray(enc, "L").save(buf, "PNG", optimize=True)
    return {"uri": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(), "w": 720, "h": 360,
            "lon0": -179.875, "lat0": 89.875, "step": 0.5, "scale": 25.4, "offset": -5, "from": dates[0],
            "to": dates[1], "nino34": round(nino34, 2), "source": "NOAA OISST v2.1 (PSL), média diária de anomalia"}


if len(sys.argv) != 2:
    sys.exit(__doc__)
if sys.argv[1] == "--keep-sst":
    s = OUT.read_text()
    sst_field = json.loads(s[s.index("{"):s.rindex("}") + 1])["sst"]
else:
    sst_field = sst(Path(sys.argv[1]))
data = {"sst": sst_field, "seasons": seasons()}
OUT.write_text("// Built by prototypes/7-tampa/prep.py. Do not edit by hand.\nwindow.TAMPA = "
               + json.dumps(data, ensure_ascii=False) + ";\n")
print("wrote", OUT, OUT.stat().st_size, "bytes")
