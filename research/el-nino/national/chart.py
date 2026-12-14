"""The README's El Niño chart: dengue in Brazil per year, 2008-2025, by three measures, from national.csv.

  three-measures.png     notified cases, SUS hospital admissions, confirmed deaths; bars coloured by El Niño strength
  three-measures-pt.png  the same chart in Portuguese

El Niño: NOAA ONI for Nov-Jan before the season; strong >= +1.5, weak or moderate +0.5 to +1.4 (NOAA's bands).
"Record" ("recorde") is the highest value since 2008, when the admissions series used here starts. Sources: README.md.
Run: .venv/bin/python -I research/el-nino/national/chart.py
"""
from pathlib import Path

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FixedLocator  # noqa: E402

HERE = Path(__file__).resolve().parent
nat = pd.read_csv(HERE / "national.csv").set_index("year")
HEAT, HEAT_SOFT, HEAT_INK, GREY, BG, INK, MUTED, GRID = ("#E8501F", "#F4A57F", "#B93D0C", "#C9C2B6", "#FAF8F4",
                                                         "#16130F", "#52514e", "#E6E1D8")
COL = {"strong": HEAT, "weak_moderate": HEAT_SOFT, "none": GREY}
nat["band"] = ["strong" if o >= 1.5 else "weak_moderate" if o >= 0.5 else "none" for o in nat.oni_ndj]


def br(v, dec=1):
    """Brazilian number words: 10,3 mi, 167 mil, 6.322."""
    if v >= 1e6:
        return f"{v / 1e6:.{dec}f} mi".replace(".", ",")
    if v >= 1e4:
        return f"{v / 1e3:.0f} mil"
    return f"{int(round(v)):,}".replace(",", ".")


def en(v, dec=1):
    """English number words: 10.3M, 167K, 6,322."""
    if v >= 1e6:
        return f"{v / 1e6:.{dec}f}M"
    if v >= 1e4:
        return f"{v / 1e3:.0f}K"
    return f"{int(round(v)):,}"


TEXT = dict(
    pt=dict(num=br, sep=lambda v: f"{int(v):,}".replace(",", "."), record="recorde", file="three-measures-pt.png",
            panels=[("Casos notificados", "milhões"), ("Internações no SUS", "mil"), ("Mortes confirmadas", "")],
            title="Três medidas, o mesmo pico: dengue no Brasil por ano, 2008–2025",
            legend=[(0.07, "■ Verão de El Niño forte"), (0.255, "■ El Niño fraco ou moderado"), (0.475, "■ Sem El Niño")],
            note="Recorde: maior valor desde 2008, o início da série de internações. Internações: SIH/SUS, CID-10 A90–A91, "
                 "por mês de atendimento e local de residência.\n"
                 "El Niño: ONI da NOAA de novembro a janeiro, antes da temporada (forte ≥ +1,5 °C; fraco ou moderado +0,5 a +1,4)."
                 "\nFonte: Ministério da Saúde/Sinan, séries históricas de casos notificados e de óbitos confirmados, 2000–2026 "
                 "(consultadas em 29 nov 2026);\nDATASUS/TabNet, SIH/SUS (consultado em 29 nov 2026); NOAA, Oceanic Niño Index."),
    en=dict(num=en, sep=lambda v: f"{int(v):,}", record="record", file="three-measures.png",
            panels=[("Reported cases", "millions"), ("SUS hospital admissions", "thousands"), ("Confirmed deaths", "")],
            title="Three measures, the same peak: dengue in Brazil by year, 2008–2025",
            legend=[(0.07, "■ Strong El Niño summer"), (0.255, "■ Weak or moderate El Niño"), (0.475, "■ No El Niño")],
            note="Record: highest value since 2008, when the admissions series starts. Admissions: SIH/SUS, ICD-10 A90–A91, "
                 "by month of care and place of residence.\n"
                 "El Niño: NOAA ONI for November to January, before the season (strong ≥ +1.5 °C; weak or moderate +0.5 to +1.4)."
                 "\nSource: Brazil's Ministry of Health/Sinan, historical series of reported cases and confirmed deaths, 2000–2026 "
                 "(accessed Nov 29, 2026);\nDATASUS/TabNet, SIH/SUS (accessed Nov 29, 2026); NOAA, Oceanic Niño Index."),
)


def chart(t):
    series = [(nat.notified_cases, 1.18e7, 1e6), (nat.sus_admissions, 1.92e5, 1e3), (nat.confirmed_deaths, 7.3e3, 1)]
    fig, axs = plt.subplots(1, 3, figsize=(10, 4.7), dpi=160)
    fig.patch.set_facecolor(BG)
    for ax, (title, unit), (s, top, div) in zip(axs, t["panels"], series):
        ax.set_facecolor(BG)
        for sp in ("top", "right", "left"):
            ax.spines[sp].set_visible(False)
        ax.spines["bottom"].set_color(INK)
        ax.tick_params(length=0, labelsize=8.5, colors=MUTED)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.bar(s.index, s, width=0.72, color=[COL[b] for b in nat.band])
        ax.set_ylim(0, top)
        ax.set_xticks([2010, 2016, 2024], ["2010", "2016", "2024"])
        ax.set_xlim(2007.3, 2025.7)
        yt = [v for v in ax.get_yticks() if v <= top * 0.95]
        ax.yaxis.set_major_locator(FixedLocator(yt))
        ax.set_yticklabels([f"{v / div:.0f}" if div > 1 else t["sep"](v) for v in yt])
        ax.set_title(title + (f" ({unit})" if unit else ""), fontsize=9.5, color=INK, loc="left", pad=8)
        prev = s.shift(1).cummax()
        for y in (2010, 2016, 2024):   # the strong El Niño seasons
            lab = t["num"](s[y], 1 if s[y] >= 1e6 else 0) + ("\n" + t["record"] if s[y] > prev[y] else "")
            base = max(s[y], s.get(y - 1, 0), s.get(y + 1, 0))   # clear the neighbouring bars
            ax.text(y, base + top * 0.015, lab, ha="center", va="bottom", fontsize=7.8, color=HEAT_INK, weight="bold",
                    linespacing=1.1)
    fig.text(0.07, 0.945, t["title"], fontsize=11.5, color=INK, weight="bold")
    for (x, lab), c in zip(t["legend"], (HEAT, "#E07F52", "#9C9488")):
        fig.text(x, 0.893, lab, fontsize=9, color=c)
    fig.text(0.07, 0.03, t["note"], fontsize=7.2, color=MUTED, linespacing=1.5)
    fig.subplots_adjust(left=0.07, right=0.985, top=0.78, bottom=0.235, wspace=0.28)
    fig.savefig(HERE / t["file"], facecolor=BG)
    plt.close(fig)


for t in TEXT.values():
    chart(t)
