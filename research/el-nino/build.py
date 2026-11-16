"""El Niño and dengue in Belo Horizonte: the season table and the bar chart behind the "why now".

Reads rain-heat-lag/seasons.csv (InfoDengue + Open-Meteo ERA5, built by rain-heat-lag/analysis.py), adds NOAA's
Oceanic Niño Index for November to January of each season, and writes:
  el-nino-seasons.json   one row per season: rain, temperature anomaly, Jan-Jun cases, ONI, phase; plus summary numbers
  el-nino-seasons.png    the chart: one bar per season, El Niño summers in heat orange

Run: .venv/bin/python research/el-nino/build.py
"""
import csv
import json
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent

# NOAA Oceanic Niño Index (ONI v5), Nov-Jan (NDJ) of each season, from
# https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt (checked 11 Nov 2026).
# +0.5 or more = El Niño summer, -0.5 or less = La Niña summer.
ONI_NDJ = {'2009-10': 1.50, '2010-11': -1.48, '2011-12': -0.92, '2012-13': -0.03, '2013-14': -0.11, '2014-15': 0.80,
           '2015-16': 2.59, '2016-17': -0.37, '2017-18': -0.76, '2018-19': 1.05, '2019-20': 0.75, '2020-21': -1.06,
           '2021-22': -0.83, '2022-23': -0.70, '2023-24': 1.99, '2024-25': -0.43, '2025-26': -0.60}


def phase(oni):
    return 'el_nino' if oni >= 0.5 else ('la_nina' if oni <= -0.5 else 'neutral')


def spearman(x, y):
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        for k, i in enumerate(order):
            r[i] = k + 1.0
        return r
    rx, ry = ranks(x), ranks(y)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den


rows = []
with open(HERE / 'rain-heat-lag' / 'seasons.csv') as f:
    for r in csv.DictReader(f):
        s = r['season_label']
        rows.append(dict(season=s, oct_mar_rain_mm=float(r['oct_mar_rain_mm']),
                         oct_mar_temp_anom_c=float(r['oct_mar_temp_anom_c']), jan_jun_cases=int(r['jan_jun_cases']),
                         oni_ndj=ONI_NDJ[s], phase=phase(ONI_NDJ[s])))

by = lambda p: [r for r in rows if r['phase'] == p]
top4 = sorted(rows, key=lambda r: -r['jan_jun_cases'])[:4]
wettest = max(rows, key=lambda r: r['oct_mar_rain_mm'])
summary = dict(
    seasons=len(rows),
    el_nino_seasons=len(by('el_nino')),
    la_nina_seasons=len(by('la_nina')),
    top4=[r['season'] for r in top4],
    top4_after_el_nino=sum(r['phase'] == 'el_nino' for r in top4),
    median_cases_el_nino=round(statistics.median(r['jan_jun_cases'] for r in by('el_nino'))),
    median_cases_la_nina=round(statistics.median(r['jan_jun_cases'] for r in by('la_nina'))),
    max_cases_la_nina=max(r['jan_jun_cases'] for r in by('la_nina')),
    mean_temp_anom_el_nino_c=round(statistics.mean(r['oct_mar_temp_anom_c'] for r in by('el_nino')), 2),
    mean_temp_anom_la_nina_c=round(statistics.mean(r['oct_mar_temp_anom_c'] for r in by('la_nina')), 2),
    spearman_temp_vs_cases=round(spearman([r['oct_mar_temp_anom_c'] for r in rows], [r['jan_jun_cases'] for r in rows]), 2),
    spearman_rain_vs_cases=round(spearman([r['oct_mar_rain_mm'] for r in rows], [r['jan_jun_cases'] for r in rows]), 2),
    wettest=dict(season=wettest['season'], rain_mm=wettest['oct_mar_rain_mm'], cases=wettest['jan_jun_cases']),
)

(HERE / 'el-nino-seasons.json').write_text(json.dumps(dict(
    place='Belo Horizonte (IBGE 3106200)',
    sources=dict(
        cases='InfoDengue alertcity, reported dengue cases, January to June of each season',
        weather='Open-Meteo archive, ERA5 reanalysis, one cell at -19.92, -43.94; October to March of each season',
        enso='NOAA Oceanic Niño Index (ONI v5), Nov-Jan of each season: +0.5 °C or more = El Niño, -0.5 °C or less = '
             'La Niña. https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt (checked 11 Nov 2026)'),
    summary=summary, rows=rows), ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps(summary, ensure_ascii=False, indent=1))

# ---- chart ----
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

HEAT, HEAT_INK, GREY, INK, MUTED, WATER_INK = '#E8501F', '#B93D0C', '#C9C2B6', '#16130F', '#52514e', '#14666E'
fig, ax = plt.subplots(figsize=(10, 4.6), dpi=160)
fig.patch.set_facecolor('#FAF8F4')
ax.set_facecolor('#FAF8F4')
xs = range(len(rows))
ax.bar(xs, [r['jan_jun_cases'] for r in rows], width=0.68,
       color=[HEAT if r['phase'] == 'el_nino' else GREY for r in rows])
for i, r in enumerate(rows):
    if r in top4:
        ax.text(i, r['jan_jun_cases'] + 6000, f"{round(r['jan_jun_cases'] / 1000)}k", ha='center', va='bottom', fontsize=9,
                color=HEAT_INK if r['phase'] == 'el_nino' else INK)
    if r is wettest:
        ax.text(i, r['jan_jun_cases'] + 6000, 'wettest\nsummer', ha='center', va='bottom', fontsize=8, color=WATER_INK)
ax.set_xticks(list(xs), [f"'{r['season'][-2:]}" for r in rows], fontsize=8.5, color=MUTED)
ax.set_yticks([100000, 200000, 300000], ['100k', '200k', '300k'], fontsize=8.5, color=MUTED)
ax.set_ylim(0, 360000)
ax.grid(axis='y', color='#E6E1D8', linewidth=0.8)
ax.set_axisbelow(True)
for s in ('top', 'right', 'left'):
    ax.spines[s].set_visible(False)
ax.spines['bottom'].set_color(INK)
ax.tick_params(length=0)
fig.text(0.07, 0.94, 'Dengue cases each season, January to June · Belo Horizonte', fontsize=11.5, color=INK, weight='bold')
fig.text(0.07, 0.885, '■ El Niño summer', fontsize=9, color=HEAT)
fig.text(0.21, 0.885, '■ Other summers', fontsize=9, color='#9C9488')
fig.text(0.07, 0.03, "El Niño: NOAA's Pacific index at +0.5 °C or more in November to January. "
         'Source: InfoDengue reported cases; NOAA ONI; Open-Meteo ERA5.', fontsize=7.5, color=MUTED)
fig.subplots_adjust(left=0.07, right=0.98, top=0.83, bottom=0.12)
fig.savefig(HERE / 'el-nino-seasons.png', facecolor=fig.get_facecolor())
print('wrote el-nino-seasons.json and el-nino-seasons.png')
