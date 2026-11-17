"""Are El Niño summers worse for dengue outside Belo Horizonte? 27 state capitals, 17 seasons (2009-10 to 2025-26).

Reads raw/<geocode>.json (fetch.py). Season Y-1/Y = reported cases (InfoDengue `casos`) in epi weeks 1-26 of year Y,
the same January-June window as ../build.py; calendar-year totals as a check. El Niño: NOAA ONI Nov-Jan >= +0.5.

Tests (all reported, with how many were run):
  - per region and for all capitals summed: mean log cases in El Niño seasons vs other seasons, permutation p
    (10,000 shuffles of which seasons are El Niño), and Spearman ONI vs log cases;
  - per city: the same Spearman, and whether the El Niño median beats the other-seasons median.
Writes seasons.csv, cities.csv, summary.json.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
from fetch import CAPITALS  # noqa: E402

ONI = {2010: 1.50, 2011: -1.48, 2012: -0.92, 2013: -0.03, 2014: -0.11, 2015: 0.80, 2016: 2.59, 2017: -0.37, 2018: -0.76,
       2019: 1.05, 2020: 0.75, 2021: -1.06, 2022: -0.83, 2023: -0.70, 2024: 1.99, 2025: -0.43, 2026: -0.60}
YEARS = sorted(ONI)
NINO = np.array([ONI[y] >= 0.5 for y in YEARS])
RNG = np.random.default_rng(20261116)


def load(g):
    d = pd.DataFrame(json.loads((HERE / "raw" / f"{g}.json").read_text()))
    d["y"], d["w"] = d["SE"] // 100, d["SE"] % 100
    janjun = d[d["w"] <= 26].groupby("y")["casos"].sum()
    year = d.groupby("y")["casos"].sum()
    return janjun.reindex(YEARS), year.reindex(YEARS)


rows = []
for g, name, uf, region in CAPITALS:
    jj, yr = load(g)
    for y in YEARS:
        rows.append(dict(geocode=g, city=name, uf=uf, region=region, year=y, season=f"{y-1}-{str(y)[2:]}",
                         oni=ONI[y], el_nino=ONI[y] >= 0.5, jan_jun=jj[y], calendar_year=yr[y]))
df = pd.DataFrame(rows)
df.to_csv(HERE / "seasons.csv", index=False)


def test(series):
    """series: cases by year (YEARS order). Returns effect, permutation p and Spearman."""
    v = np.log1p(np.asarray(series, float))
    diff = v[NINO].mean() - v[~NINO].mean()
    perm = np.array([v[p].mean() - v[~p].mean() for p in (RNG.permutation(NINO) for _ in range(10000))])
    p = float((np.abs(perm) >= abs(diff)).mean())
    rho, prho = stats.spearmanr([ONI[y] for y in YEARS], v)
    s = np.asarray(series, float)
    return dict(ratio_geo_mean=round(float(np.exp(diff)), 2), perm_p=round(p, 4),
                median_el_nino=int(np.median(s[NINO])), median_other=int(np.median(s[~NINO])),
                spearman_oni=round(float(rho), 2), spearman_p=round(float(prho), 4))


groups = {"All 27 capitals": df}
for r in ["North", "Northeast", "Southeast", "South", "Center-West"]:
    groups[r] = df[df.region == r]
summary = {}
for label, sub in groups.items():
    for col in ("jan_jun", "calendar_year"):
        tot = sub.groupby("year")[col].sum().reindex(YEARS)
        summary.setdefault(label, {})[col] = dict(test(tot), totals={int(y): int(tot[y]) for y in YEARS})
    # same test without 2024, the record season, to see if one year carries it
    tot = sub.groupby("year")["jan_jun"].sum().reindex(YEARS)
    keep = np.array([y != 2024 for y in YEARS])
    v = np.log1p(tot.to_numpy(float))[keep]
    nn = NINO[keep]
    summary[label]["jan_jun_without_2024_ratio"] = round(float(np.exp(v[nn].mean() - v[~nn].mean())), 2)

# Southeast without Belo Horizonte, so the chart's region is not just the city we started from
se_wo_bh = df[(df.region == "Southeast") & (df.geocode != 3106200)]
tot = se_wo_bh.groupby("year")["jan_jun"].sum().reindex(YEARS)
summary["Southeast without BH"] = {"jan_jun": test(tot)}

cities = []
for (g, name, uf, region), sub in df.groupby(["geocode", "city", "uf", "region"]):
    s = sub.set_index("year")["jan_jun"].reindex(YEARS)
    t = test(s)
    cities.append(dict(city=name, uf=uf, region=region, **{k: t[k] for k in ("ratio_geo_mean", "perm_p", "spearman_oni", "spearman_p")},
                       el_nino_median_higher=t["median_el_nino"] > t["median_other"]))
cities = pd.DataFrame(cities).sort_values(["region", "ratio_geo_mean"], ascending=[True, False])
# Benjamini-Hochberg over the 27 city permutation tests
p = cities["perm_p"].to_numpy()
order = np.argsort(p)
q = np.empty_like(p)
q[order] = np.minimum.accumulate((p[order] * len(p) / (np.arange(len(p)) + 1))[::-1])[::-1]
cities["bh_q"] = np.minimum(q, 1).round(4)
cities.to_csv(HERE / "cities.csv", index=False)
summary["cities"] = dict(
    n=len(cities), el_nino_median_higher=int(cities.el_nino_median_higher.sum()),
    ratio_above_1=int((cities.ratio_geo_mean > 1).sum()), bh_q_below_0_05=int((cities.bh_q < 0.05).sum()),
    by_region={r: dict(n=int(len(c)), ratio_above_1=int((c.ratio_geo_mean > 1).sum()))
               for r, c in cities.groupby("region")})
summary["tests_run"] = ("6 groups x 2 windows (permutation + Spearman each) + 6 without-2024 ratios + Southeast without BH "
                        "+ 27 cities (permutation + Spearman, BH over the 27 permutation tests)")
(HERE / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))

for label in groups:
    s = summary[label]["jan_jun"]
    print(f"{label:16s} ratio x{s['ratio_geo_mean']}  perm p {s['perm_p']}  rho {s['spearman_oni']} (p {s['spearman_p']})"
          f"  median {s['median_el_nino']:,} vs {s['median_other']:,}  | cal-year x{summary[label]['calendar_year']['ratio_geo_mean']}"
          f" p {summary[label]['calendar_year']['perm_p']}  | w/o 2024 x{summary[label]['jan_jun_without_2024_ratio']}")
print("SE w/o BH", summary["Southeast without BH"])
print(cities.to_string(index=False))
print(json.dumps(summary["cities"], indent=1))
