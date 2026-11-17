"""Join the city slices: precision of the scanner's filter, real targets it drops, tile-level pool recall.

Usage: .venv/bin/python scanner/eval/summarize.py
"""
import csv
import math
from pathlib import Path

EVAL = Path(__file__).resolve().parent
CITIES = ["bh", "sp", "rio", "recife", "df"]
EXTRA = ["bh_ufmg"]
REAL = {"pool", "water_tank"}


def pool_in_tile(t, rows):
    la, lo, h = float(t["lat"]), float(t["lon"]), float(t["size_m"]) / 2 + 3
    k = 111320 * math.cos(math.radians(la))
    return any(r["passes_filter"] == "True" and r["label"] == "pool"
               and abs((float(r["lat"]) - la) * 111320) <= h and abs((float(r["lon"]) - lo) * k) <= h for r in rows)


def stats(R, T):
    P = [r for r in R if r["passes_filter"] == "True"]
    tp = [t for t in T if int(float(t["n_pools"] or 0)) > 0]
    return dict(cand=len(R), passed=len(P), real=sum(r["label"] in REAL for r in P),
                unsure=sum(r["label"] == "unsure" for r in P),
                dropped_real=sum(r["label"] in REAL for r in R if r["passes_filter"] != "True"),
                tiles=len(T), tiles_pool=len(tp), tiles_pool_hit=sum(pool_in_tile(t, R) for t in tp),
                tanks=sum(int(float(t["n_water_tanks"] or 0)) for t in T),
                open_tanks=sum(int(float(t["n_open_tanks"] or 0)) for t in T))


def main():
    hdr = ["city", "neighbourhood", "cand", "passed", "real", "unsure", "dropped_real", "tiles", "tiles_pool",
           "tiles_pool_hit", "tanks", "open_tanks"]
    print("\t".join(hdr))
    total = {}
    for c in CITIES:
        R = list(csv.DictReader(open(EVAL / c / "candidates.csv")))
        T = list(csv.DictReader(open(EVAL / c / "tiles.csv")))
        for nb in sorted({r["neighbourhood"] for r in R}) + ["ALL"]:
            s = stats([r for r in R if nb == "ALL" or r["neighbourhood"] == nb],
                      [t for t in T if nb == "ALL" or t["neighbourhood"] == nb])
            print("\t".join([c, nb] + [str(s[k]) for k in hdr[2:]]))
            if nb == "ALL":
                for k, v in s.items():
                    total[k] = total.get(k, 0) + v
    print("\t".join(["ALL", "ALL"] + [str(total[k]) for k in hdr[2:]]))
    # Google Earth imagery with human labels: reported apart, never pooled with the cities
    for c in EXTRA:
        if (EVAL / c / "candidates.csv").exists():
            R = list(csv.DictReader(open(EVAL / c / "candidates.csv")))
            T = list(csv.DictReader(open(EVAL / c / "tiles.csv")))
            for split in sorted({r.get("split", "") for r in R + T}):
                s = stats([r for r in R if r.get("split", "") == split], [t for t in T if t.get("split", "") == split])
                print("\t".join([c, f"split={split}"] + [str(s[k]) for k in hdr[2:]]))


if __name__ == "__main__":
    main()
