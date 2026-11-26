"""Where the ~40 s of scan.osm_points goes, and whether the query header changes it.

    .venv/bin/python -I scanner/speed/probe_overpass.py --loc iraja_rio --pairs 3

For each pair, in alternating order: the product query (`[out:json][timeout:40]`) and the same query with a small
declared memory budget (`[maxsize:16777216]`, 16 MiB; the answers are a few KB). Overpass admits queries by their
declared timeout and maxsize when it is busy, so a smaller declaration could be admitted sooner. Each request goes to
overpass-api.de once, with scan.UA, no retry. Also times GET /api/status (no query at all) before each pair: if
that is slow too, the wait is in front of the query engine. Writes out/pipeline/overpass_<time>.json.
"""
import argparse
import datetime as dt
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

URL = "https://overpass-api.de/api/interpreter"


def query(lat, lon, r, header):
    a = f"(around:{r},{lat},{lon})"
    return f"""{header};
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


VARIANTS = {"product": "[out:json][timeout:40]", "maxsize16m": "[out:json][timeout:40][maxsize:16777216]"}


def one(url, data, ua):
    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(url, data=data, headers=ua)
        with urllib.request.urlopen(req, timeout=120) as r:
            b = r.read()
        return dict(ok=True, status=200, seconds=round(time.perf_counter() - t0, 2), body=b)
    except urllib.error.HTTPError as ex:
        return dict(ok=False, status=ex.code, seconds=round(time.perf_counter() - t0, 2))
    except Exception as ex:
        return dict(ok=False, status=type(ex).__name__, seconds=round(time.perf_counter() - t0, 2))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--loc", default="iraja_rio")
    ap.add_argument("--pairs", type=int, default=3)
    a = ap.parse_args()
    scan = common.use_main_cache()
    lat, lon = common.LOCATIONS[a.loc][:2]
    rows = []
    for k in range(a.pairs):
        st = one(URL.replace("interpreter", "status"), None, scan.UA)
        rows.append(dict(pair=k, variant="status", status=st["status"], seconds=st["seconds"]))
        print(rows[-1], flush=True)
        order = list(VARIANTS) if k % 2 == 0 else list(VARIANTS)[::-1]
        for v in order:
            data = urllib.parse.urlencode({"data": query(lat, lon, 500, VARIANTS[v])}).encode()
            r = one(URL, data, scan.UA)
            row = dict(pair=k, variant=v, status=r["status"], seconds=r["seconds"])
            if r["ok"]:
                js = json.loads(r["body"])
                row["elements"] = len(js.get("elements", []))
                row["ids"] = sorted(f"{e['type']}/{e['id']}/{e.get('version')}" for e in js.get("elements", []))
                row["remark"] = js.get("remark")
            rows.append(row)
            print({kk: vv for kk, vv in row.items() if kk != "ids"}, flush=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    common.dump(common.OUT / "pipeline" / f"overpass_{stamp}.json", dict(loc=a.loc, rows=rows))


if __name__ == "__main__":
    main()
