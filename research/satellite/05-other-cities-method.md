# Other cities: shared method

## Goal

For one city, find out whether two kinds of satellite signal go with more dengue within the city.

1. **Area context.** Does the BH pattern repeat?
   - Hotter built ground (Landsat surface temperature).
   - Houses on low ground by a stream (HAND < 5 m).
   - Lower elevation.
2. **Visible objects.** Pools, small open water tanks, blue tarps and bare concrete roof slabs ("lajes") seen in aerial imagery.
   - The question is whether they add anything at the same wealth level, in at least some seasons or some kinds of neighbourhood.
   - In BH, small open water (< 6 m²) leaned positive: ρ +0.14 on the chronic score, significant in 1 of 7 seasons.

The user wants an honest answer. A null is a result. Still, look actively for the cases where imagery helps, for example:
- within low-income units only;
- in a given epidemic year;
- open water tanks in particular.

Label all such subgroup searches as exploratory.

## Unit and outcome

**Unit:** the finest intra-urban unit with dengue cases you can get for several seasons. Examples: distrito administrativo, bairro, health-centre area.
- Aim for at least 40 units; more is better.
- National SINAN public microdata has only the municipality, so this must come from the city.
- Examples: TabNet municipal, dados abertos, an annual epidemiological bulletin with a table by bairro, or a GeoJSON on a city portal.
- Record the exact source URL and the date you downloaded it.

**Outcome:**
- confirmed (or probable) dengue cases by residence, per 1,000 residents (IBGE 2022 population), for each epidemic season you can get;
- a chronic score: the mean within-season percentile rank.

## Controls (same as BH)

Controls come from IBGE Censo 2022 sectors, aggregated to the unit by area overlap or sector centroid.
- **literacy:** literate share aged 15+.
- **house_share:** houses vs apartments.
- **logpop.**
- **Fixed effects:** a coarser region (subprefeitura, AP, RPA, macrozona) if there is one.

National CSVs, already on disk (read only):
- `analyses/foci-vs-cases/raw/ibge-alf/Agregados_por_setores_alfabetizacao_BR.csv`
- `analyses/foci-vs-cases/raw/ibge-basico/Agregados_por_setores_basico_BR.csv`
- `analyses/foci-vs-cases/raw/ibge-dom1/Agregados_por_setores_caracteristicas_domicilio1_BR_20261021.csv`
- Dictionary: `analyses/foci-vs-cases/raw/ibge-dict/dict.xlsx`

**Sector polygons:** `analyses/foci-vs-cases/raw/ibge-setores/<UF>_setores_CD2022.gpkg` (SP, RJ, PE, MG).
- These may still be downloading. Wait until the file without `.part` exists.
- Filter on `CD_MUN`.

See `analyses/foci-vs-cases/census.py` for the columns and joins.

## Statistics

Use `partial(df, x, y, controls, groups)` from `analyses/foci-vs-cases/analyse.py`. It gives Spearman on rank residuals, with optional fixed effects.

For every feature, report:
- the partial ρ for each season and for the chronic score;
- the raw ρ;
- BH q over all tests you ran;
- Moran's I of the residuals, if units are contiguous.

## Area context features

All come from Planetary Computer with an anonymous SAS token. Reuse the code; don't rewrite it.
- `scanner/context.py`:
  - `heat()`: Landsat C2 L2 lwir11, the median of hot-season scenes, as the anomaly vs the median of built pixels;
  - `low_ground()`: pysheds HAND, streams at 0.25 km²;
  - `built()`: WorldCover class 50.
- `analyses/hypotheses/environment/` (`common.py`, `fetch.py`, `features.py`) builds the same layers city-wide and aggregates them per unit, in UTM at 30 m.

Per unit:
- **lst_anom_built:** mean surface heat anomaly over built pixels.
- **hand_low_built_share:** share of built pixels with HAND < 5 m.
- **elev_built_mean:** mean elevation over built pixels, from Copernicus DEM 30 m.

## Visible objects

**Do not download Esri World Imagery or Google tiles.** The Esri terms rule out bulk use.

Look for an openly licensed municipal orthophoto instead. Examples:
- São Paulo: GeoSampa ortofoto.
- Rio: Data.Rio / IPP ortofoto.
- Recife: ESIG ortofoto.
- Campinas: the city geoportal.

Rules for using it:
- Record the licence. If it is not clearly open, skip the objects and say so.
- Fetch via the WMS/WMTS/ArcGIS export at about 0.3 to 0.6 m/px.
- Sample: for example, up to 30 random 250 × 250 m blocks of built ground per unit, with a hard cap of about 3,000 requests per city.
- Throttle to about 2 requests/s and cache to `<city>/cache/` (gitignored).

**Detector:**
- Reuse `detect()` from `scanner/scan.py`. It finds pools, tanks and tarps by colour.
- Its thresholds were tuned on 0.56 m/px Esri imagery, so resample to 0.56 m and check a gallery of hits by eye.
- Tune lightly if the colour balance differs.
- Report the precision of a 40-hit hand check in the draft.

**Lajes (bare concrete slabs):**
- An optional simple rule, e.g. the grey low-saturation share on roofs.
- See `analyses/hypotheses/imagery-texture/features.py`, `classify()`.

**Densities:** per km² of built ground sampled, for pools, tanks, tarps and lajes.

## Outputs

Write everything in `analyses/other-cities/<city>/`, and only there.
- **Scripts:** `fetch_cases.py`, `units.py`, `context_features.py`, `objects.py`, `analyse.py`, `plots.py`.
- **Tables:**
  - `units.geojson`
  - `cases.csv` (unit × season)
  - `features.csv`
  - `results.csv` (every test)
- **Plots** (PNG, matplotlib, palette blue #2a78d6, dark #104281, light #86b6ef, grey text #52514e, ink #0b0b0b, no top/right spines):
  - `seasons.png`: one row per feature, a dot per season with filled dots for p < 0.05, and a diamond for the chronic score.
  - `heat_map.png` or a scatter of the strongest finding.
  - `object_examples.jpg`: crops of detections in the top hotspot units, if objects were run.
- **`findings_draft.txt`** (plain text, English): data source and coverage, the headline, what held, what failed, caveats, and the number of tests.
  - Use the BH files `analyses/hypotheses/findings.md` and `analyses/hypotheses/green-water/findings.md` as style models.

Use `.venv/bin/python` (with `-I` when a script reads downloaded files). Do not commit. Do not write `.md` files.
