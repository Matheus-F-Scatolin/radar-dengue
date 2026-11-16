"""What-if 2026-27 via analogue seasons (Belo Horizonte dengue).

Usage: .venv/bin/python research/el-nino/what-if-2027/analysis.py
Reads ../rain-heat-lag/seasons.csv. Writes grid.json, skill.json, analogues.svg here.
"""
import json
import os

import numpy as np
import pandas as pd
from scipy import stats as ss

HERE = os.path.dirname(os.path.abspath(__file__))
S = pd.read_csv(os.path.join(HERE, "..", "rain-heat-lag", "seasons.csv"), index_col="season")
K = 4
pool = S.dropna(subset=["prior_jan_jun_cases"]).copy()  # 2010-11 .. 2025-26
pool["log_prior"] = np.log(pool["prior_jan_jun_cases"])
DIMS = ["oct_mar_temp_anom_c", "oct_mar_rain_ratio", "log_prior"]
mu, sd = pool[DIMS].mean(), pool[DIMS].std(ddof=1)
lo, hi = pool[DIMS].min(), pool[DIMS].max()
PRIOR_2027 = float(S.loc[2026, "jan_jun_cases"])  # Jan-Jun 2026 cases, the "prior season" for 2026-27
WEIGHTS = {"equal_3d": [1, 1, 1], "temp_only": [1, 0, 0], "temp_prior": [1, 0, 1], "temp_rain": [1, 1, 0]}


def neighbours(target, data, w, k=K):
    z = (data[DIMS] - mu) / sd
    tz = (pd.Series(target, index=DIMS) - mu) / sd
    dist = np.sqrt((((z - tz) ** 2) * np.array(w)).sum(axis=1))
    return dist.sort_values().iloc[:k]


def band(nb):
    c = pool.loc[nb.index, "jan_jun_cases"]
    return {"min": int(c.min()), "median": int(c.median()), "max": int(c.max()),
            "analogues": [{"season": pool.loc[s, "season_label"], "jan_jun_cases": int(pool.loc[s, "jan_jun_cases"]),
                           "temp_anom_c": round(float(pool.loc[s, "oct_mar_temp_anom_c"]), 2),
                           "rain_ratio": round(float(pool.loc[s, "oct_mar_rain_ratio"]), 2),
                           "prior_cases": int(pool.loc[s, "prior_jan_jun_cases"]),
                           "distance": round(float(d), 2)} for s, d in nb.items()]}


# ---------------------------------------------------------------- leave-one-season-out skill
skill = {}
y = np.log(pool["jan_jun_cases"])
for wname, w in WEIGHTS.items():
    pred, inband = [], []
    for s in pool.index:
        rest = pool.drop(index=s)
        nb = neighbours(pool.loc[s, DIMS].to_numpy(dtype=float), rest, w)
        c = rest.loc[nb.index, "jan_jun_cases"]
        pred.append(np.log(c.median()))
        inband.append(c.min() <= pool.loc[s, "jan_jun_cases"] <= c.max())
    pred = np.array(pred)
    naive = np.array([np.log(pool.drop(index=s)["jan_jun_cases"].median()) for s in pool.index])
    skill[wname] = {
        "spearman_pred_vs_actual": [round(float(v), 3) for v in ss.spearmanr(pred, y)],
        "mae_log": round(float(np.mean(np.abs(pred - y))), 3),
        "mae_log_naive_median": round(float(np.mean(np.abs(naive - y))), 3),
        "times_off_median": round(float(np.exp(np.median(np.abs(pred - y)))), 2),
        "band_coverage": f"{sum(inband)}/{len(inband)}",
        "big_seasons_flagged": {pool.loc[s, "season_label"]: int(round(np.exp(p)))
                                for s, p in zip(pool.index, pred) if pool.loc[s, "jan_jun_cases"] > 100000},
    }

# ---------------------------------------------------------------- grid for the two dials
temps = np.round(np.arange(-1.0, 2.0001, 0.25), 2)
rains = np.round(np.arange(0.5, 2.0001, 0.1), 2)
grid = []
for t in temps:
    for r in rains:
        target = np.array([t, r, np.log(PRIOR_2027)])
        clamped = np.clip(target, lo.to_numpy(), hi.to_numpy())
        cell = {"temp_anom_c": float(t), "rain_ratio": float(r),
                "clamped_to": {"temp_anom_c": round(float(clamped[0]), 2), "rain_ratio": round(float(clamped[1]), 2)},
                "is_clamped": bool(not np.allclose(target, clamped))}
        cell.update(band(neighbours(clamped, pool, WEIGHTS["equal_3d"])))
        cell["by_weighting"] = {}
        for wname in ("temp_prior", "temp_only", "temp_rain"):
            alt = band(neighbours(clamped, pool, WEIGHTS[wname]))
            cell["by_weighting"][wname] = {k: alt[k] for k in ("min", "median", "max")} | {
                "analogues": [a["season"] for a in alt["analogues"]]}
        grid.append(cell)


def cell(t, r):
    return next(c for c in grid if c["temp_anom_c"] == t and c["rain_ratio"] == r)


key = {"normal": cell(0.0, 1.0), "+1 °C, +30% rain": cell(1.0, 1.3),
       "+1 °C": cell(1.0, 1.0), "+30% rain": cell(0.0, 1.3),
       "+2 °C (capped)": cell(2.0, 1.0), "-0.5 °C, -30% rain": cell(-0.5, 0.7)}

meta = {
    "what": "Jan-Jun notified dengue cases in Belo Horizonte for the K seasons whose Oct-Mar temperature anomaly, "
            "Oct-Mar rain (ratio to the 2010-26 mean) and log prior-season Jan-Jun cases are nearest the dial setting",
    "must_print": "16 seasons; immunity and serotype not observed; this is a range of history, not a forecast.",
    "k": K, "pool": f"{pool['season_label'].iloc[0]} to {pool['season_label'].iloc[-1]} ({len(pool)} seasons)",
    "prior_season_cases_fixed": int(PRIOR_2027),
    "prior_note": "Jan-Jun 2026 InfoDengue notified cases, held fixed for 2026-27",
    "standardisation": {d: {"mean": round(float(mu[d]), 3), "sd": round(float(sd[d]), 3)} for d in DIMS},
    "observed_range": {"temp_anom_c": [round(float(lo.iloc[0]), 2), round(float(hi.iloc[0]), 2)],
                       "rain_ratio": [round(float(lo.iloc[1]), 2), round(float(hi.iloc[1]), 2)]},
    "rain_ratio_baseline_mm": round(float(S.loc[2010:2026, "oct_mar_rain_mm"].mean()), 0),
    "temp_baseline_c": round(float(S.loc[2010:2026, "oct_mar_tmean"].mean()), 2),
    "main_weights": "equal_3d (brief): top-level min/median/max/analogues; by_weighting holds temp_prior (recommended, drops rain), temp_only, temp_rain",
    "corr_temp_vs_rain_across_seasons": round(float(pool["oct_mar_temp_anom_c"].corr(pool["oct_mar_rain_ratio"])), 3),
    "source": "research/el-nino/rain-heat-lag/seasons.csv (InfoDengue + Open-Meteo ERA5)",
}
with open(os.path.join(HERE, "grid.json"), "w") as f:
    json.dump({"meta": meta, "key_cells": key, "grid": grid}, f, indent=1)
with open(os.path.join(HERE, "skill.json"), "w") as f:
    json.dump(skill, f, indent=1)

# ---------------------------------------------------------------- chart
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10.5, "svg.fonttype": "none"})
fig, (a1, a2) = plt.subplots(1, 2, figsize=(8, 5.0), gridspec_kw={"width_ratios": [1.25, 1]})
tgt = cell(1.0, 1.3)
an = {a["season"] for a in tgt["analogues"]}
sizes = 20 + 220 * (np.log(pool["jan_jun_cases"]) - np.log(3000)) / (np.log(400000) - np.log(3000))
a1.scatter(pool["oct_mar_temp_anom_c"], pool["oct_mar_rain_ratio"], s=sizes, color="#9aa5b1", zorder=2)
offs = {"2023-24": (-58, -16), "2015-16": (-12, -24), "2019-20": (-62, 4), "2010-11": (6, -4)}
for s, r in pool.iterrows():
    if r["season_label"] in an:
        x, yv = r["oct_mar_temp_anom_c"], r["oct_mar_rain_ratio"]
        a1.plot([1.0, x], [1.3, yv], color="#c0392b", lw=0.9, zorder=1)
        a1.scatter(x, yv, s=sizes[s], color="#c0392b", zorder=3)
        a1.annotate(f"{r['season_label']}: {r['jan_jun_cases'] / 1000:.0f}k", (x, yv), xytext=offs.get(r["season_label"], (5, 3)),
                    textcoords="offset points", fontsize=8.5, color="#c0392b")
a1.scatter([1.0], [1.3], marker="*", s=240, color="#111", zorder=4)
a1.annotate("dial: +1 °C,\n+30% rain", (1.0, 1.3), xytext=(0, 12), textcoords="offset points", fontsize=8.5, ha="center")
a1.set_xlim(-1.4, 1.75)
a1.set_ylim(0.62, 1.68)
a1.set_xlabel("Oct-Mar temperature vs 2010-26 mean (°C)")
a1.set_ylabel("Oct-Mar rain vs 2010-26 mean (ratio)")
a1.set_title("4 nearest past seasons (red)", loc="left", fontsize=10.5)
a1.grid(color="#e6e6e6", lw=0.6)

labels = list(key.keys())[::-1]
for i, lab in enumerate(labels):
    c = key[lab]
    a2.plot([c["min"] / 1000, c["max"] / 1000], [i, i], color="#c0392b", lw=6, alpha=0.3, solid_capstyle="butt")
    a2.plot([c["median"] / 1000], [i], "o", color="#c0392b")
    a2.text(1.02, i, " ".join(a["season"][2:] for a in c["analogues"]), va="center", fontsize=7.5, color="#555",
            transform=a2.get_yaxis_transform())
a2.text(1.02, len(labels) - 0.4, "analogues", fontsize=7.5, color="#555", transform=a2.get_yaxis_transform())
a2.set_xscale("log")
a2.set_xlim(3, 400)
a2.set_xticks([3, 10, 30, 100, 300])
a2.set_xticklabels(["3", "10", "30", "100", "300"])
a2.minorticks_off()
a2.set_yticks(range(len(labels)))
a2.set_yticklabels(labels, fontsize=8.5)
a2.set_xlabel("Jan-Jun cases (thousands, log)")
a2.set_title("Min, median, max of the 4", loc="left", fontsize=10.5)
a2.grid(axis="x", color="#e6e6e6", lw=0.6)
for ax in (a1, a2):
    for sp_ in ("top", "right"):
        ax.spines[sp_].set_visible(False)
fig.suptitle("If 2026-27 runs warmer or wetter: what similar BH seasons did", x=0.02, ha="left",
             fontsize=12.5, fontweight="bold")
fig.text(0.02, 0.01, f"Distance also uses prior-season cases (Jan-Jun 2026: {int(PRIOR_2027):,}). Dot size = Jan-Jun cases. "
         "16 seasons; immunity and serotype not observed;\nthis is a range of history, not a forecast. Source: InfoDengue notified cases; Open-Meteo ERA5 reanalysis, "
         "one 0.25° cell. Dials clamped to the observed range.", fontsize=8, color="#444")
fig.tight_layout(rect=(0, 0.08, 0.95, 0.94))
fig.savefig(os.path.join(HERE, "analogues.svg"))

print(json.dumps(skill, indent=1))
print(json.dumps(meta["observed_range"]), meta["prior_season_cases_fixed"])
for k_, c in key.items():
    print(k_, c["min"], c["median"], c["max"], [a["season"] for a in c["analogues"]], c["is_clamped"],
          "nearest d", c["analogues"][0]["distance"], "| temp_prior:", c["by_weighting"]["temp_prior"])
print("corr temp-rain", meta["corr_temp_vs_rain_across_seasons"])
