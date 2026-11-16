# Trees, woods and streams next door: do they go with more dengue in BH?

## Short answer

**No.** No tree, wood, park, stream, marsh or spring feature goes with more dengue once wealth, housing type, catchment size and regional are held fixed.

- **Woods near where people live go with less chronic dengue**, not more.
  - Partial ρ is about −0.26 to −0.29, q 0.03 to 0.05.
  - The sign is negative in 7 of 7 seasons.
- **This is the heat signal under another name.**
  - After controls, "residents within 100 m of a wood" and Landsat heat on built ground correlate at −0.64.
  - Adding heat and low ground halves the woods link to −0.14, and nothing survives BH.
  - Adding woods halves heat from +0.28 to +0.14.
  - It is one gradient, green and cool versus bare and hot. 152 catchments cannot tell which part matters.
- **A stream next door shows nothing.**
  - Open streams have a raw positive link in 2024 (+0.26). This is because they run through poorer areas: raw ρ with literacy is −0.53.
  - After controls that link turns negative (−0.21 on the chronic score).
  - Canalised stream length per km² is the only positive water feature: +0.22, p 0.01, q 0.09.
  - It falls to +0.11 once heat and low ground are in. It reads as the earlier low-ground signal, because canalised streams sit under valley-floor avenues.

Charts:
- `seasons.png`: partial ρ per season for the main features.
- `woods_scatter.png`: the woods link.
- `heat_overlap.png`: woods vs heat.

## Method

**Unit and outcomes**
- 152 PBH health-centre catchments.
- Incidence per 1,000 in 2010, 2013, 2015, 2016, 2019, 2023 and 2024.
- The chronic score (`../history/hotspots.csv`).

**Three specs per feature and outcome**
1. Raw Spearman.
2. Partial Spearman with literacy, house share, log population and regional fixed effects.
3. Spec 2 plus Landsat heat on built ground and the share of houses on low ground by a stream (HAND < 5 m).

**Tests**
- 57 features × 8 outcomes × 3 specs = 1,368 tests.
- BH correction over all of them.
- The 11 main features were fixed before the results were seen.

**Data**
- Trees and woods: ESA WorldCover 2021 (10 m). A wood is a contiguous tree patch of at least 0.5 ha (or 2 ha).
- Residents: IBGE 2022 sector population, spread over the built pixels in each sector.
- Streams, parks, marshes and springs: PBH open data.

**Run order:** `features.py` → `analyse.py` → `confounding.py` → `plots.py`. Each takes about 10 s.

## Main features (chronic score)

| Feature | Raw | Partial (q) | + heat + low ground | Seasons neg/pos |
|---|---|---|---|---|
| Tree cover, whole catchment | −0.20 | −0.21 (0.10) | −0.06 | 6/1 |
| Tree cover within 100 m of residents | −0.24 | −0.26 (0.04) | −0.11 | 7/0 |
| Small trees in the built fabric, 100 m | −0.26 | −0.06 (0.71) | +0.04 | 5/2 |
| Residents ≤ 100 m from a wood ≥ 0.5 ha | −0.22 | −0.28 (0.035) | −0.14 | 7/0 |
| Residents ≤ 100 m from a wood ≥ 2 ha | −0.17 | −0.26 (0.045) | −0.11 | 7/0 |
| Built–wood edge per km² | −0.21 | −0.14 (0.33) | −0.03 | 6/1 |
| Residents ≤ 300 m from a municipal park | −0.27 | −0.06 (0.75) | −0.05 | 5/2 |
| Residents ≤ 100 m from an open stream | +0.14 | −0.21 (0.10) | −0.11 | 7/0 |
| Residents ≤ 100 m from a canalised stream | +0.03 | +0.08 (0.63) | +0.06 | 3/4 |
| Residents ≤ 300 m from a marsh | +0.15 | −0.01 (0.99) | +0.10 | 3/4 |
| Residents ≤ 300 m from a spring | +0.05 | −0.21 (0.10) | −0.10 | 7/0 |

Every distance band (50, 100, 200, 300 m), both patch sizes and the built-pixel versions behave the same. See `summary.csv`.

## Notes

**Trees in the built fabric**
- Street and backyard trees in patches under 0.5 ha are wealth only.
- Raw ρ is −0.26; after controls it is −0.06.
- The woods signal comes from large contiguous patches.

**2023 and 2024**
- Every green feature is null after controls (|ρ| ≤ 0.13).
- This matches the fade of heat and HAND in those seasons.

**Parks**
- Raw link is negative (park share −0.34), but this is mostly wealth and regional.
- After controls it is −0.06 to −0.16, not significant.

## Caveats

**Spatial autocorrelation**
- Moran's I of the chronic-score residuals after controls is 0.04 (p 0.31).
- It is 0.01 to 0.05 with each main feature added.

**Correlated features**
- The many wood variants are one finding counted many times, not many findings.
- BH over 1,368 correlated tests is conservative for any single hypothesis.

**Notification bias**
- Outcomes are SUS health-centre notifications only.
- Greener, better-off areas use more private care.
- Part of "woods go with less dengue" may be less reporting.

**Dates**
- WorldCover is from 2021 and heat from one summer (2023-24). Both are used as stable maps back to 2010.

**Edges**
- PBH layers stop at the municipal border, so edge catchments miss features just across it.
- About 30% of stream segments have no channel type recorded.

## What this means for the tool

- A wood or stream next to a house is not a dengue marker to point at.
- Heat and low ground, now in `scanner/context.py`, already carry what the green gradient carries.
