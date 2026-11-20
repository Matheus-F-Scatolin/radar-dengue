"""Data for prototype 7: writes prototypes/7-tampa/data.js (window.TAMPA = {...}, a classic script).

- sst: the Pacific SST anomaly from prototypes/6-mergulho/ocean.js (NOAA OISST v2.1, public domain; rebuild that
  file with prototypes/prep_ocean.py first). Wind is left out; this page does not draw it.
- seasons: capitals in a bad dengue year per season with the ONI band, from prototypes/shared/data.js
  (InfoDengue and NOAA ONI, our analysis; built by prototypes/prep.py).
Run: python3 -I prototypes/7-tampa/prep.py
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_js(path):
    s = path.read_text()
    return json.loads(s[s.index("{"):s.rindex("}") + 1])


ocean = load_js(HERE.parent / "6-mergulho" / "ocean.js")
rd = load_js(HERE.parent / "shared" / "data.js")
data = {
    "sst": ocean["sst"],
    "seasons": [{k: s[k] for k in ("season", "band", "capitals_bad")} for s in rd["seasons"]],
}
out = HERE / "data.js"
out.write_text("// Built by prototypes/7-tampa/prep.py. Do not edit by hand.\nwindow.TAMPA = "
               + json.dumps(data, ensure_ascii=False) + ";\n")
print("wrote", out, out.stat().st_size, "bytes")
