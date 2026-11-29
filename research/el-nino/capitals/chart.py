"""Chart: in how many of the 27 state capitals was each season a bad dengue year? Coloured by El Niño strength.

A "bad year" for a city = January-June reported cases at or above that city's own 75th percentile over the 17
seasons (2009-10 to 2025-26), so big and small cities count the same. Strength = NOAA ONI Nov-Jan, NOAA's bands:
strong >= +1.5, weak to moderate +0.5 to +1.4.
Run after analyse.py: .venv/bin/python research/el-nino/capitals/chart.py
"""
import json
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
from scipy import stats

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
df = pd.read_csv(HERE / "seasons.csv")
df["p75"] = df.groupby("geocode")["jan_jun"].transform(lambda s: s.quantile(0.75))
df["bad"] = df["jan_jun"] >= df["p75"]
g = df.groupby(["year", "season", "oni"], as_index=False)["bad"].sum().sort_values("year")
g["band"] = np.select([g.oni >= 1.5, g.oni >= 0.5], ["strong", "weak_moderate"], "other")

strong = g.band.eq("strong").to_numpy()
b = g["bad"].to_numpy()
rng = np.random.default_rng(20261116)
diff = b[strong].mean() - b[~strong].mean()
perm = np.array([b[p].mean() - b[~p].mean() for p in (rng.permutation(strong) for _ in range(20000))])
res = dict(
    definition="bad year = Jan-Jun cases >= the city's own 75th percentile over 17 seasons",
    per_season={r.season: dict(oni=r.oni, band=r.band, capitals_bad=int(r.bad)) for r in g.itertuples()},
    median_bad={k: float(np.median(v["bad"])) for k, v in g.groupby("band")},
    strong_vs_rest_mean_diff=round(float(diff), 2), strong_vs_rest_perm_p=round(float((np.abs(perm) >= abs(diff)).mean()), 4),
    spearman_oni_vs_bad=round(float(stats.spearmanr(g.oni, g["bad"])[0]), 2),
    note="Only 3 strong El Niño seasons (2009-10, 2015-16, 2023-24); the strong/other split uses NOAA's own bands, "
         "fixed before looking, but 3 events is a pattern, not proof.",
)
(HERE / "bad-years.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
print(json.dumps({k: v for k, v in res.items() if k != "per_season"}, indent=1))

TEXT = {
    "bad-years.png": dict(
        title="In how many of Brazil's 27 state capitals was it a bad dengue year?",
        strong="■ Strong El Niño summer", weak="■ Weak or moderate El Niño", none="■ No El Niño", x=(0.255, 0.465),
        note="Bad year: January–June cases in the top quarter of that city's own 17 seasons. El Niño strength: NOAA ONI, "
             "Nov–Jan (strong ≥ +1.5 °C).\nSource: InfoDengue reported cases, 2010–2026; NOAA Oceanic Niño Index."),
    # Portuguese copy for the README (owner, 29 Nov 2026)
    "bad-years-pt.png": dict(
        title="Em quantas das 27 capitais foi um ano ruim de dengue?",
        strong="■ Verão de El Niño forte", weak="■ El Niño fraco ou moderado", none="■ Sem El Niño", x=(0.255, 0.475),
        note="Ano ruim: casos de janeiro a junho no quarto mais alto das 17 temporadas da própria cidade. Força do El Niño: "
             "ONI da NOAA, nov–jan (forte ≥ +1,5 °C).\nFonte: casos notificados do InfoDengue, 2010–2026; Oceanic Niño Index da NOAA."),
}


for out, T in TEXT.items():
    HEAT, HEAT_SOFT, HEAT_INK, GREY, INK, MUTED = "#E8501F", "#F4A57F", "#B93D0C", "#C9C2B6", "#16130F", "#52514e"
    col = {"strong": HEAT, "weak_moderate": HEAT_SOFT, "other": GREY}
    fig, ax = plt.subplots(figsize=(10, 4.8), dpi=160)
    fig.patch.set_facecolor("#FAF8F4")
    ax.set_facecolor("#FAF8F4")
    xs = np.arange(len(g))
    ax.bar(xs, g["bad"], width=0.68, color=[col[x] for x in g.band])
    for i, r in enumerate(g.itertuples()):
        if r.band == "strong":
            ax.text(i, r.bad + 0.4, f"{int(r.bad)}", ha="center", va="bottom", fontsize=9.5, color=HEAT_INK, weight="bold")
    ax.set_xticks(xs, [f"'{s[-2:]}" for s in g.season], fontsize=8.5, color=MUTED)
    ax.set_yticks([0, 9, 18, 27], ["0", "9", "18", "27"], fontsize=8.5, color=MUTED)
    ax.set_ylim(0, 28.5)
    ax.grid(axis="y", color="#E6E1D8", linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(INK)
    ax.tick_params(length=0)
    fig.text(0.07, 0.94, T["title"], fontsize=11.5, color=INK, weight="bold")
    fig.text(0.07, 0.885, T["strong"], fontsize=9, color=HEAT)
    fig.text(T["x"][0], 0.885, T["weak"], fontsize=9, color="#E07F52")
    fig.text(T["x"][1], 0.885, T["none"], fontsize=9, color="#9C9488")
    fig.text(0.07, 0.03, T["note"],
             fontsize=7.5, color=MUTED, linespacing=1.5)
    fig.subplots_adjust(left=0.07, right=0.98, top=0.83, bottom=0.15)
    fig.savefig(HERE / out, facecolor=fig.get_facecolor())
