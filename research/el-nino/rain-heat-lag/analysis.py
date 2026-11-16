"""Rain, heat and the seasonal illusion: Belo Horizonte dengue, 2010-2026.

Usage:
  .venv/bin/python research/el-nino/rain-heat-lag/analysis.py [RAW_DIR]

RAW_DIR holds om_daily.json (Open-Meteo archive) and idg.json (InfoDengue
alertcity). Missing files are downloaded with the URLs below.
Writes lag-curves.json, seasons.csv, model.json, lag-curves.svg next to this file.
"""
import json
import os
import sys
import urllib.request

import numpy as np
import pandas as pd
import statsmodels.api as sm

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("RAW_DIR", os.path.join(HERE, "raw"))
OM_URL = ("https://archive-api.open-meteo.com/v1/archive?latitude=-19.92&longitude=-43.94"
          "&start_date=2009-01-01&end_date=2026-11-05&daily=precipitation_sum,temperature_2m_mean,"
          "temperature_2m_min,temperature_2m_max,relative_humidity_2m_mean&timezone=America/Sao_Paulo")
IDG_URL = ("https://info.dengue.mat.br/api/alertcity?geocode=3106200&disease=dengue&format=json"
           "&ew_start=1&ew_end=53&ey_start=2010&ey_end=2026")
LAGS = list(range(0, 25))
NBOOT = 1000
RNG = np.random.default_rng(20261111)
LAST_CASE_WEEK = 202626  # end of the 2025-26 season (Jul-Jun)


def fetch(name, url):
    path = os.path.join(RAW, name)
    if not os.path.exists(path):
        os.makedirs(RAW, exist_ok=True)
        with urllib.request.urlopen(url, timeout=180) as r, open(path, "wb") as f:
            f.write(r.read())
    with open(path) as f:
        return json.load(f)


def epi_week(sunday):
    """MMWR / Brazilian epi week of the week starting on `sunday`."""
    wed = sunday + pd.Timedelta(days=3)
    return wed.year * 100 + (wed.day_of_year - 1) // 7 + 1


def season_of(se):
    """Jul-Jun season label year (the Jan-Jun half): 2024 means Jul 2023 - Jun 2024."""
    y, w = divmod(int(se), 100)
    return y + 1 if w >= 27 else y


# ---------------------------------------------------------------- data
om = pd.DataFrame(fetch("om_daily.json", OM_URL)["daily"])
om["time"] = pd.to_datetime(om["time"])
om = om.set_index("time")
idg = pd.DataFrame(fetch("idg.json", IDG_URL))
idg["start"] = pd.to_datetime(idg["data_iniSE"], unit="ms").dt.normalize()
idg = idg.sort_values("SE")
assert (idg["start"].dt.day_of_week == 6).all(), "data_iniSE should be Sundays"
assert all(epi_week(s) == se for s, se in zip(idg["start"], idg["SE"])), "epi week rule mismatch"

# weekly weather from the first full Sunday-week of the daily file
starts = pd.date_range(om.index[0] + pd.offsets.Week(weekday=6) * 0, om.index[-1] - pd.Timedelta(days=6), freq="W-SUN")
starts = starts[starts >= om.index[0]]
wk = pd.DataFrame({"start": starts})
wk["rain"] = [om.loc[s:s + pd.Timedelta(days=6), "precipitation_sum"].sum() for s in starts]
wk["temp"] = [om.loc[s:s + pd.Timedelta(days=6), "temperature_2m_mean"].mean() for s in starts]
wk["SE"] = [epi_week(s) for s in starts]
wk = wk.merge(idg[["start", "casos", "Rt"]], on="start", how="left")
wk["woy"] = (wk["SE"] % 100).clip(upper=52)
wk["season"] = wk["SE"].map(season_of)
wk["logc"] = np.log1p(wk["casos"])
wk["growth"] = wk["logc"].diff()
wk.loc[wk["SE"] > LAST_CASE_WEEK, ["casos", "logc", "growth"]] = np.nan
wk = wk.reset_index(drop=True)

CLIM_MASK = wk["SE"].between(201001, LAST_CASE_WEEK)


def anom_woy(s, mask=CLIM_MASK):
    clim = s[mask].groupby(wk.loc[mask, "woy"]).mean()
    return s - wk["woy"].map(clim)


def anom_harm(s, k=3, mask=CLIM_MASK):
    """Smoother climatology: k annual harmonics fitted by OLS."""
    t = 2 * np.pi * wk["woy"] / 52.18
    X = np.column_stack([np.ones(len(wk))] + [f(j * t) for j in range(1, k + 1) for f in (np.sin, np.cos)])
    ok = mask & s.notna()
    beta = np.linalg.lstsq(X[ok], s[ok], rcond=None)[0]
    return s - X @ beta


def detrend(s):
    ok = s.notna()
    x = np.arange(len(s), dtype=float)
    b = np.polyfit(x[ok], s[ok], 1)
    return s - np.polyval(b, x)


# ---------------------------------------------------------------- cross-correlation with season bootstrap
def lag_table(x, y, mask):
    """For each lag, per-season sufficient stats of pairs (x[t-L], y[t]) with y-week in mask."""
    out = {}
    seasons = wk["season"]
    for L in LAGS:
        xs = x.shift(L)
        ok = mask & xs.notna() & y.notna()
        d = pd.DataFrame({"x": xs[ok], "y": y[ok], "s": seasons[ok]})
        g = d.groupby("s")
        st = pd.DataFrame({"n": g.size(), "sx": g["x"].sum(), "sy": g["y"].sum(),
                           "sxx": g["x"].apply(lambda v: (v * v).sum()),
                           "syy": g["y"].apply(lambda v: (v * v).sum()),
                           "sxy": g.apply(lambda q: (q["x"] * q["y"]).sum(), include_groups=False)})
        out[L] = st
    return out


def r_from(st, w=None):
    a = st.to_numpy() if w is None else (st.to_numpy() * w[:, None])
    n, sx, sy, sxx, syy, sxy = a.sum(0) if a.ndim == 2 else a
    cov = sxy - sx * sy / n
    return cov / np.sqrt((sxx - sx * sx / n) * (syy - sy * sy / n))


def xcorr(x, y, mask, boot=True):
    tab = lag_table(x, y, mask)
    seas = tab[0].index.to_numpy()
    idx = RNG.integers(0, len(seas), size=(NBOOT, len(seas))) if boot else None
    res = []
    for L in LAGS:
        st = tab[L].reindex(seas).fillna(0)
        r = r_from(st)
        row = {"lag": L, "r": round(float(r), 3), "n": int(st["n"].sum())}
        if boot:
            w = np.stack([np.bincount(i, minlength=len(seas)) for i in idx]).astype(float)
            arr = st.to_numpy()
            tot = w @ arr  # NBOOT x 6
            n, sx, sy, sxx, syy, sxy = tot.T
            rb = (sxy - sx * sy / n) / np.sqrt((sxx - sx * sx / n) * (syy - sy * sy / n))
            row["lo"], row["hi"] = [round(float(v), 3) for v in np.percentile(rb, [2.5, 97.5])]
        res.append(row)
    return res, len(seas)


main_mask = wk["SE"].between(201001, LAST_CASE_WEEK) & wk["casos"].notna()
rain_a, temp_a, logc_a = anom_woy(wk["rain"]), anom_woy(wk["temp"]), anom_woy(wk["logc"])

curves = {}
curves["raw"] = {"rain": xcorr(wk["rain"], wk["logc"], main_mask)[0],
                 "temp": xcorr(wk["temp"], wk["logc"], main_mask)[0]}
curves["deseasonalised"] = {"rain": xcorr(rain_a, logc_a, main_mask)[0],
                            "temp": xcorr(temp_a, logc_a, main_mask)[0]}
n_seasons = xcorr(wk["rain"], wk["logc"], main_mask, boot=False)[1]

# robustness variants (deseasonalised, no bootstrap except where cheap)
variants = {}
scout_mask = wk["SE"].between(201001, 202452) & wk["casos"].notna()
variants["scout_replication_2010_2024"] = (rain_a, temp_a, logc_a, scout_mask)
variants["harmonic_climatology_k3"] = (anom_harm(wk["rain"]), anom_harm(wk["temp"]), anom_harm(wk["logc"]), main_mask)
variants["log_growth"] = (rain_a, temp_a, anom_woy(wk["growth"]), main_mask & wk["growth"].notna())
variants["exclude_2020_2021"] = (rain_a, temp_a, logc_a, main_mask & ~wk["SE"].between(202001, 202153))
variants["detrended"] = (detrend(rain_a), detrend(temp_a), detrend(logc_a), main_mask)
sm_ = wk.loc[main_mask].groupby("season")
within = lambda s: s - wk["season"].map(s[main_mask].groupby(wk.loc[main_mask, "season"]).mean())
variants["within_season_only"] = (within(rain_a), within(temp_a), within(logc_a), main_mask)
rt = np.log(wk["Rt"].where(wk["Rt"] > 0))
variants["log_Rt"] = (rain_a, temp_a, anom_woy(rt), main_mask & rt.notna())

for name, (ra, ta, ya, m) in variants.items():
    curves[name] = {"rain": xcorr(ra, ya, m)[0], "temp": xcorr(ta, ya, m)[0]}


def summ(c):
    def band(series):
        sel = [p for p in series if 12 <= p["lag"] <= 16]
        best = max(series, key=lambda p: abs(p["r"]))
        return {"mean_r_lag12_16": round(np.mean([p["r"] for p in sel]), 3),
                "lag14": next(p for p in series if p["lag"] == 14),
                "max_abs": best}
    return {k: band(v) for k, v in c.items()}


summary = {k: summ(v) for k, v in curves.items()}

# ---------------------------------------------------------------- season table
d = om.copy()
d["season"] = np.where(d.index.month >= 7, d.index.year + 1, d.index.year)
octmar = d[(d.index.month >= 10) | (d.index.month <= 3)]
sea = octmar.groupby("season").agg(oct_mar_rain_mm=("precipitation_sum", "sum"),
                                   oct_mar_tmean=("temperature_2m_mean", "mean"),
                                   ndays=("temperature_2m_mean", "size"))
sea = sea[sea["ndays"] >= 180]  # complete Oct-Mar only (2009-10 .. 2025-26)
cs = idg.assign(y=idg["SE"] // 100, w=idg["SE"] % 100)
janjun = cs[cs["w"] <= 26].groupby("y")["casos"].sum()
fullseason = idg.assign(s=idg["SE"].map(season_of)).groupby("s")["casos"].sum()
sea["jan_jun_cases"] = janjun.reindex(sea.index)
sea["jul_jun_cases"] = fullseason.reindex(sea.index)
sea["prior_jan_jun_cases"] = janjun.reindex(sea.index - 1).to_numpy()
sea.loc[sea.index == 2010, "jul_jun_cases"] = np.nan  # Jul-Dec 2009 not in the API pull
sea = sea[sea["jan_jun_cases"].notna()]
base = sea.loc[2010:2026]
sea["oct_mar_rain_anom_mm"] = sea["oct_mar_rain_mm"] - base["oct_mar_rain_mm"].mean()
sea["oct_mar_rain_ratio"] = sea["oct_mar_rain_mm"] / base["oct_mar_rain_mm"].mean()
sea["oct_mar_temp_anom_c"] = sea["oct_mar_tmean"] - base["oct_mar_tmean"].mean()
sea.insert(0, "season_label", [f"{s-1}-{str(s)[-2:]}" for s in sea.index])
sea.index.name = "season"
sea = sea.drop(columns="ndays")
out = sea.copy()
for c in ["oct_mar_rain_mm", "oct_mar_rain_anom_mm"]:
    out[c] = out[c].round(0)
for c in ["oct_mar_tmean", "oct_mar_temp_anom_c", "oct_mar_rain_ratio"]:
    out[c] = out[c].round(3)
out.to_csv(os.path.join(HERE, "seasons.csv"))

from scipy import stats as ss
sp = sea.dropna(subset=["prior_jan_jun_cases"])
season_corr = {
    "n": int(len(sp)),
    "spearman_rain_vs_cases": [round(v, 3) for v in ss.spearmanr(sp["oct_mar_rain_mm"], sp["jan_jun_cases"])],
    "spearman_temp_vs_cases": [round(v, 3) for v in ss.spearmanr(sp["oct_mar_temp_anom_c"], sp["jan_jun_cases"])],
    "spearman_prior_vs_cases": [round(v, 3) for v in ss.spearmanr(sp["prior_jan_jun_cases"], sp["jan_jun_cases"])],
}

# ---------------------------------------------------------------- distributed-lag model, LOSO
mdl = pd.DataFrame({"y": logc_a, "season": wk["season"], "SE": wk["SE"]})
for L in (8, 12, 16):
    mdl[f"t{L}"] = temp_a.shift(L)
    mdl[f"r{L}"] = rain_a.shift(L)
    mdl[f"t{L}m"] = temp_a.rolling(4, center=True).mean().shift(L)  # 4-week mean around the lag
prior = np.log1p(sea["prior_jan_jun_cases"])
mdl["prior"] = mdl["season"].map(prior)
mdl = mdl[main_mask & mdl["season"].between(2011, 2026)].dropna()


def loso(cols, data=mdl):
    pred = pd.Series(index=data.index, dtype=float)
    for s in data["season"].unique():
        tr, te = data["season"] != s, data["season"] == s
        X = sm.add_constant(data.loc[tr, cols]) if cols else np.ones((tr.sum(), 1))
        fit = sm.OLS(data.loc[tr, "y"], X).fit()
        Xt = sm.add_constant(data.loc[te, cols], has_constant="add") if cols else np.ones((te.sum(), 1))
        pred[te] = fit.predict(Xt)
    y = data["y"]
    return 1 - ((y - pred) ** 2).sum() / ((y - y.mean()) ** 2).sum()


def fit_full(cols, data=mdl):
    X = sm.add_constant(data[cols])
    return sm.OLS(data["y"], X).fit(cov_type="cluster", cov_kwds={"groups": data["season"]})


specs = {
    "intercept_only": [],
    "temp_lags_8_12_16": ["t8", "t12", "t16"],
    "prior_season_cases": ["prior"],
    "temp_lags_plus_prior": ["t8", "t12", "t16", "prior"],
    "temp_4wk_means_plus_prior": ["t8m", "t12m", "t16m", "prior"],
    "rain_lags_plus_prior": ["r8", "r12", "r16", "prior"],
    "temp_and_rain_lags_plus_prior": ["t8", "t12", "t16", "r8", "r12", "r16", "prior"],
}
model = {"n_weeks": int(len(mdl)), "seasons": f"{mdl['season'].min()-1}-{mdl['season'].max()}",
         "n_seasons": int(mdl["season"].nunique()), "specs": {}}
for name, cols in specs.items():
    e = {"loso_r2": round(float(loso(cols)), 3)}
    if cols:
        f = fit_full(cols)
        e["in_sample_r2"] = round(float(f.rsquared), 3)
        e["coef"] = {c: [round(float(f.params[c]), 3), round(float(f.conf_int().loc[c, 0]), 3),
                         round(float(f.conf_int().loc[c, 1]), 3)] for c in cols}
    model["specs"][name] = e
# brief's 15-season window (2010-11 .. 2024-25) for comparison
m15 = mdl[mdl["season"] <= 2025]
model["loso_r2_15_seasons_2010_11_to_2024_25"] = {k: round(float(loso(v, m15)), 3) for k, v in specs.items()}
model["loso_r2_15_seasons_2010_11_to_2024_25"]["note"] = "same specs, brief's original date range"

# effect of a sustained +1 C anomaly over lags 8-16 (sum of the three lag coefficients)
f = fit_full(["t8", "t12", "t16", "prior"])
g = np.array([1, 1, 1, 0.0])
names = ["t8", "t12", "t16", "prior"]
b = float(g @ f.params[names])
se = float(np.sqrt(g @ f.cov_params().loc[names, names].to_numpy() @ g))
# season bootstrap of the same sum
seas_ids = mdl["season"].unique()
bs = []
for _ in range(NBOOT):
    pick = RNG.choice(seas_ids, size=len(seas_ids))
    dd = pd.concat([mdl[mdl["season"] == s] for s in pick])
    p = sm.OLS(dd["y"], sm.add_constant(dd[names])).fit().params
    bs.append(float(p[["t8", "t12", "t16"]].sum()))
lo_b, hi_b = np.percentile(bs, [2.5, 97.5])
model["plus_1C"] = {
    "log_effect": round(b, 3), "cluster_ci": [round(b - 1.96 * se, 3), round(b + 1.96 * se, 3)],
    "bootstrap_ci": [round(lo_b, 3), round(hi_b, 3)],
    "pct_change_weekly_cases": round(100 * (np.exp(b) - 1), 0),
    "pct_ci_cluster": [round(100 * (np.exp(b - 1.96 * se) - 1), 0), round(100 * (np.exp(b + 1.96 * se) - 1), 0)],
    "pct_ci_bootstrap": [round(100 * (np.exp(lo_b) - 1), 0), round(100 * (np.exp(hi_b) - 1), 0)],
    "meaning": "a temperature anomaly of +1 C held at lags 8, 12 and 16 weeks, vs the week-of-year norm, holding prior-season cases fixed",
}
# residual spread: typical out-of-sample miss, in multiplicative terms
resid = mdl["y"] - f.fittedvalues
model["residual_sd_log"] = round(float(resid.std()), 2)
model["season_level_spearman"] = season_corr
res_seas = pd.DataFrame({"y": mdl["y"], "fit": f.fittedvalues, "season": mdl["season"]}).groupby("season").mean()
model["season_mean_anomaly_vs_fit"] = {int(k): [round(float(v.y), 2), round(float(v.fit), 2)] for k, v in res_seas.iterrows()}

with open(os.path.join(HERE, "lag-curves.json"), "w") as fh:
    json.dump({"source": "Open-Meteo archive (ERA5 reanalysis, cell at -19.92,-43.94) + InfoDengue alertcity 3106200",
               "case_weeks": f"2010w01-{LAST_CASE_WEEK // 100}w{LAST_CASE_WEEK % 100:02d}",
               "n_seasons_bootstrap": n_seasons, "n_boot": NBOOT,
               "y": "log1p(weekly notified cases)", "x": "weekly rain sum (mm) or weekly mean 2 m temperature (C), lagged L weeks",
               "deseasonalised": "each series minus its 2010-2026 week-of-year mean",
               "curves": curves, "summary": summary}, fh, indent=1)
with open(os.path.join(HERE, "model.json"), "w") as fh:
    json.dump(model, fh, indent=1)

# ---------------------------------------------------------------- chart
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "svg.fonttype": "none"})
fig, axes = plt.subplots(1, 2, figsize=(8, 4.6), sharey=True)
cols = {"rain": "#2b6cb0", "temp": "#c0392b"}
labels = {"rain": "Rain (weekly total)", "temp": "Temperature (weekly mean)"}
for ax, key, title in [(axes[0], "raw", "Raw series"), (axes[1], "deseasonalised", "Seasonal cycle removed")]:
    for v in ("rain", "temp"):
        c = curves[key][v]
        L = [p["lag"] for p in c]
        ax.fill_between(L, [p["lo"] for p in c], [p["hi"] for p in c], color=cols[v], alpha=0.15, lw=0)
        ax.plot(L, [p["r"] for p in c], color=cols[v], lw=2.2, label=labels[v])
    ax.axhline(0, color="#555", lw=0.8)
    ax.set_title(title, fontsize=12, loc="left")
    ax.set_xlabel("Weather leads cases by (weeks)")
    ax.set_xticks(range(0, 25, 4))
    ax.grid(axis="y", color="#ddd", lw=0.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
axes[0].set_ylabel("Correlation with log weekly cases (r)")
axes[0].set_ylim(-0.4, 0.75)
axes[0].legend(loc="lower center", frameon=False, fontsize=10)
axes[1].annotate("rain: r ≈ 0", xy=(14, summary["deseasonalised"]["rain"]["lag14"]["r"]), xytext=(15, -0.3),
                 color=cols["rain"], fontsize=10, arrowprops=dict(arrowstyle="-", color=cols["rain"], lw=0.8))
fig.suptitle("Belo Horizonte dengue: rain tracks the season, heat tracks the epidemic", x=0.02, ha="left",
             fontsize=13, fontweight="bold")
fig.text(0.02, 0.01, f"Shaded: 95% interval, {NBOOT} bootstrap resamples of {n_seasons} Jul-Jun seasons. "
         "Source: InfoDengue (notified cases, 2010w01-2026w26);\nOpen-Meteo ERA5 reanalysis, one 0.25° cell "
         "(-19.92, -43.94). Not gauge data.", fontsize=8.5, color="#444")
fig.tight_layout(rect=(0, 0.07, 1, 0.94))
fig.savefig(os.path.join(HERE, "lag-curves.svg"))
print(json.dumps({k: {v: summary[k][v]["mean_r_lag12_16"] for v in ("rain", "temp")} for k in summary}, indent=0))
print(json.dumps(model, indent=1)[:4000])

# ---------------------------------------------------------------- season-level model (17 Jan-Jun windows)
sl = sea.copy()
sl["logy"] = np.log(sl["jan_jun_cases"])


def loso_season(cols, data):
    pred = []
    for s in data.index:
        tr = data.drop(index=s)
        X = sm.add_constant(tr[cols]) if cols else np.ones((len(tr), 1))
        fit = sm.OLS(tr["logy"], X).fit()
        xt = np.r_[1.0, data.loc[s, cols].to_numpy(dtype=float)] if cols else np.array([1.0])
        pred.append(float(fit.params.to_numpy() @ xt))
    pred = np.array(pred)
    return 1 - ((data["logy"] - pred) ** 2).sum() / ((data["logy"] - data["logy"].mean()) ** 2).sum()


season_model = {"n": int(len(sl)), "seasons": f"{sl['season_label'].iloc[0]} to {sl['season_label'].iloc[-1]}"}
for name, cc in {"temp": ["oct_mar_temp_anom_c"], "rain": ["oct_mar_rain_ratio"],
                 "temp_plus_rain": ["oct_mar_temp_anom_c", "oct_mar_rain_ratio"]}.items():
    fit = sm.OLS(sl["logy"], sm.add_constant(sl[cc])).fit()
    season_model[name] = {"loso_r2": round(float(loso_season(cc, sl)), 3), "in_sample_r2": round(float(fit.rsquared), 3),
                          "coef": {c: [round(float(fit.params[c]), 3)] + [round(float(v), 3) for v in fit.conf_int().loc[c]] for c in cc}}
bt = []
for _ in range(NBOOT):
    dd = sl.iloc[RNG.integers(0, len(sl), len(sl))]
    bt.append(np.polyfit(dd["oct_mar_temp_anom_c"], dd["logy"], 1)[0])
b1 = season_model["temp"]["coef"]["oct_mar_temp_anom_c"][0]
lo1, hi1 = np.percentile(bt, [2.5, 97.5])
season_model["temp"]["times_per_1C"] = [round(float(np.exp(b1)), 1), round(float(np.exp(lo1)), 1), round(float(np.exp(hi1)), 1)]
season_model["temp"]["note"] = "multiplier on Jan-Jun cases per +1 C Oct-Mar anomaly, bootstrap 95% CI over seasons"
# leave out the two El Nino seasons
sl2 = sl.drop(index=[2016, 2024])
f2 = sm.OLS(sl2["logy"], sm.add_constant(sl2[["oct_mar_temp_anom_c"]])).fit()
season_model["temp_without_2016_2024"] = {"n": int(len(sl2)), "coef": round(float(f2.params.iloc[1]), 3),
                                          "ci": [round(float(v), 3) for v in f2.conf_int().iloc[1]],
                                          "spearman": [round(v, 3) for v in ss.spearmanr(sl2["oct_mar_temp_anom_c"], sl2["jan_jun_cases"])],
                                          "loso_r2": round(float(loso_season(["oct_mar_temp_anom_c"], sl2)), 3)}
season_model["spearman_all17"] = {
    "temp": [round(v, 3) for v in ss.spearmanr(sl["oct_mar_temp_anom_c"], sl["jan_jun_cases"])],
    "rain": [round(v, 3) for v in ss.spearmanr(sl["oct_mar_rain_mm"], sl["jan_jun_cases"])]}
model["season_level"] = season_model
with open(os.path.join(HERE, "model.json"), "w") as fh:
    json.dump(model, fh, indent=1)
print(json.dumps(season_model, indent=1))

# season scatter chart
fig, axes = plt.subplots(1, 2, figsize=(8, 4.4), sharey=True)
for ax, col, xl, colr in [(axes[0], "oct_mar_rain_mm", "Oct-Mar rain (mm)", cols["rain"]),
                          (axes[1], "oct_mar_temp_anom_c", "Oct-Mar temperature vs 2010-26 mean (°C)", cols["temp"])]:
    ax.scatter(sl[col], sl["jan_jun_cases"] / 1000, s=36, color=colr, zorder=3)
    for s, r in sl.iterrows():
        if r["jan_jun_cases"] > 40000 or s in (2022, 2026, 2012):
            ax.annotate(r["season_label"], (r[col], r["jan_jun_cases"] / 1000), xytext=(4, -11 if s == 2013 else 3),
                        textcoords="offset points", fontsize=9, color="#333")
    ax.set_yscale("log")
    ax.set_xlabel(xl)
    ax.grid(color="#e3e3e3", lw=0.6)
    for sp_ in ("top", "right"):
        ax.spines[sp_].set_visible(False)
axes[0].set_ylabel("Jan-Jun notified cases (thousands, log scale)")
axes[0].set_yticks([5, 10, 30, 100, 300])
axes[0].set_yticklabels(["5", "10", "30", "100", "300"])
r_s = season_model["spearman_all17"]
axes[0].set_title(f"Rain: Spearman ρ = {r_s['rain'][0]:.2f}", loc="left", fontsize=11)
axes[1].set_title(f"Heat: Spearman ρ = {r_s['temp'][0]:.2f}", loc="left", fontsize=11)
fig.suptitle("17 dengue seasons in Belo Horizonte: the wettest were quiet, the hottest exploded", x=0.02,
             ha="left", fontsize=12.5, fontweight="bold")
fig.text(0.02, 0.01, "Source: InfoDengue notified cases 2010-2026; Open-Meteo ERA5 reanalysis, one 0.25° cell "
         "(-19.92, -43.94).\nNotifications, not infections. Immunity and serotype not shown.", fontsize=8.5, color="#444")
fig.tight_layout(rect=(0, 0.08, 1, 0.94))
fig.savefig(os.path.join(HERE, "seasons.svg"))
