"""Shared material for the landing prototypes (run once): a clean aerial crop of the Santo Antônio (BH) test
scan from the Esri tile cache, the scan's sites in image coordinates, and the 27-capital bad-year matrix.

Writes prototypes/shared/aerial.jpg (Esri imagery: local only, gitignored, never published) and
prototypes/shared/data.js (window.RD = {...}, a classic script so pages work from file://).
Run: .venv/bin/python -I prototypes/prep.py
"""
import json
import sys
from pathlib import Path

import cv2
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scanner"))
from scan import global_px, mosaic  # noqa: E402

OUT = ROOT / "prototypes" / "shared"
SCAN = ROOT / "scanner" / "out" / "-19.81650_-43.95550_500m" / "sites.json"
d = json.loads(SCAN.read_text())
meta = d["meta"]
lat, lon, r, z, mpp = meta["center"]["lat"], meta["center"]["lon"], 500, 19, meta["imagery"]["m_per_px"]

im, ox, oy, _ = mosaic(lat, lon, r, z)
cx, cy = global_px(lat, lon, z)
cx, cy = cx - ox, cy - oy
half = int((r + 60) / mpp)  # square of 2 x 560 m
x0, y0 = int(cx - half), int(cy - half)
crop = im[y0:y0 + 2 * half, x0:x0 + 2 * half]
size = 1600
crop = cv2.resize(crop, (size, size), interpolation=cv2.INTER_AREA)
cv2.imwrite(str(OUT / "aerial.jpg"), crop, [cv2.IMWRITE_JPEG_QUALITY, 82])
side_m = 2 * half * mpp

sites = []
for s in d["sites"]:
    gx, gy = global_px(s["lat"], s["lon"], z)
    sites.append(dict(id=s["id"], kind=s["kind"], dist_m=s["dist_m"], area_m2=s.get("area_m2"),
                      x=round((gx - ox - x0) / (2 * half), 4), y=round((gy - oy - y0) / (2 * half), 4)))

caps = {  # approximate city-centre coordinates
    "Porto Velho": (-8.76, -63.90), "Rio Branco": (-9.97, -67.81), "Manaus": (-3.12, -60.02), "Boa Vista": (2.82, -60.67),
    "Belém": (-1.46, -48.49), "Macapá": (0.03, -51.07), "Palmas": (-10.18, -48.33), "São Luís": (-2.53, -44.30),
    "Teresina": (-5.09, -42.80), "Fortaleza": (-3.72, -38.54), "Natal": (-5.79, -35.21), "João Pessoa": (-7.12, -34.86),
    "Recife": (-8.05, -34.88), "Maceió": (-9.67, -35.74), "Aracaju": (-10.91, -37.07), "Salvador": (-12.97, -38.50),
    "Belo Horizonte": (-19.92, -43.94), "Vitória": (-20.32, -40.34), "Rio de Janeiro": (-22.91, -43.17),
    "São Paulo": (-23.55, -46.63), "Curitiba": (-25.43, -49.27), "Florianópolis": (-27.60, -48.55),
    "Porto Alegre": (-30.03, -51.23), "Campo Grande": (-20.46, -54.62), "Cuiabá": (-15.60, -56.10),
    "Goiânia": (-16.69, -49.26), "Brasília": (-15.79, -47.88),
}
df = pd.read_csv(ROOT / "research" / "el-nino" / "capitals" / "seasons.csv")
df["bad"] = df["jan_jun"] >= df.groupby("geocode")["jan_jun"].transform(lambda s: s.quantile(0.75))
seasons = sorted(df.season.unique())
oni = df.groupby("season")["oni"].first()
band = lambda v: "strong" if v >= 1.5 else ("weak_moderate" if v >= 0.5 else "none")  # noqa: E731
capitals = []
for city, sub in df.groupby("city", sort=False):
    s = sub.set_index("season")
    capitals.append(dict(name=city, uf=s.uf.iloc[0], region=s.region.iloc[0], lat=caps[city][0], lon=caps[city][1],
                         bad=[int(s.loc[x, "bad"]) for x in seasons]))
RD = dict(
    seasons=[dict(season=x, oni=float(oni[x]), band=band(oni[x]), capitals_bad=int(df[df.season == x].bad.sum()))
             for x in seasons],
    capitals=capitals,
    scan=dict(place="Santo Antônio, Belo Horizonte (example)", lat=lat, lon=lon, radius_m=r, image="aerial.jpg",
              image_side_m=round(side_m, 1), image_date=meta["imagery"]["date"], image_source="Esri World Imagery (Vantor)",
              counts=meta["counts"], heat_anom_c=meta["contexto"]["heat_anom_built_c"],
              heat_percentile=meta["contexto"]["heat_percentile"],
              low_ground_share=meta["contexto"]["low_ground_built_share"], sites=sites),
)
(OUT / "data.js").write_text("// Built by prototypes/prep.py. Do not edit by hand.\nwindow.RD = "
                             + json.dumps(RD, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
print(f"aerial {size}px = {side_m:.0f} m; {len(sites)} sites; {len(capitals)} capitals x {len(seasons)} seasons")
