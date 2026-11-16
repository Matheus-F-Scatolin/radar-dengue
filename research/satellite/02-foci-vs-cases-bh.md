# Do places with more visible breeding sites have more dengue? (Belo Horizonte, 2024)

**Finding.** No, not once income is accounted for. Catchments with more imagery-detected pools and blue tarps
had *fewer* notified cases (Spearman ρ = −0.46 for pools per 1,000 houses), but that is because pools and tarps
track wealth and dengue notifications track poverty. With literacy and the share of houses (vs apartments) as
controls, the correlation is ρ = −0.03 (p = 0.76). Within the same regional it stays weakly negative
(ρ ≈ −0.19), never positive. Visible foci also do not predict where the season started earlier.

![pools vs incidence](foci-vs-cases-chart.svg)

## Data

| Piece | Source | Unit |
|---|---|---|
| Cases | 2024 SINAN onsets notified by each health centre, matched to the 152 PBH catchments (`../where-it-starts`). 109,371 cases, 52% of the city's total. | catchment |
| Population, houses vs apartments, literacy 15+ | IBGE Censo 2022, 5,167 sectors, joined to catchments by sector centroid (2.31 M people matched). The 2022 sector release has no income table; literacy and house share are the proxies. | sector → catchment |
| Pools, open tanks, blue tarps | `scan_city.py`: the `../foci-scan` detector over half of BH (2,147 checkerboard blocks of ~270 m, 165.7 of 331 km²), Esri imagery at zoom 18, one white balance per capture. Kept after filters: 3,483 pools, 546 tanks, 1,807 tarps. | detection → catchment |

Rates: pools per km² of scanned area, and pools per 1,000 houses (scaled up by the scanned fraction).
Incidence = cases per 1,000 residents.

## Results (n = 152 catchments, Spearman)

| Foci measure vs incidence | Raw | Controls: literacy + house share | Controls + within regional |
|---|---|---|---|
| Pools + tanks per km² | −0.35 | −0.03 (p 0.71) | −0.17 (p 0.04) |
| Pools + tanks per 1,000 houses | −0.46 | −0.03 (p 0.76) | −0.19 (p 0.02) |
| Tarps per km² | −0.30 | −0.01 (p 0.94) | −0.11 (p 0.19) |
| Tarps per 1,000 houses | −0.44 | −0.01 (p 0.90) | −0.14 (p 0.09) |

Why the raw sign is negative:

| | Literacy 15+ | Share of houses | Incidence |
|---|---|---|---|
| Pools per km² | +0.49 | −0.47 | −0.35 |
| Incidence | −0.58 | +0.60 | |

Pools and tarps go together (ρ = +0.76), so both measure the same thing: wealthier, lower-density
neighbourhoods with yards and condos. Incidence is highest in the least literate catchments (median 68 per
1,000 in the bottom third vs 33 in the top third).

By literacy tercile, pools vs incidence is −0.05 (low), 0.00 (middle) and −0.37 (high). The only clear
link is inside the richest third: more pools, fewer notified cases. That is where private care is most used,
so SUS health centres see the smallest share of cases.

**Earliness.** Against the "weeks ahead" metric of `../where-it-starts` (which catchments reached 10% of
their season first), every foci measure is within |ρ| ≤ 0.16 raw and ≤ 0.11 with controls. No signal.

**Regionais (n = 9).** Pools per km² vs LIRAa: ρ = −0.26 (Oct 2023), +0.02 (Oct 2024). Vs incidence: −0.72.
Centro-Sul and Pampulha have the most pools (57 and 49 per km²) and the lowest incidence.

## Checks

- **Imagery capture.** BH is covered by 6 Esri captures in the scanned blocks. 1,539 blocks are on the
  25 Dec 2025, 0.31 m capture; 555 (south Barreiro, the serra, parts of the north) are on two Sep 2025, 0.5 m
  captures that give ~10× fewer pools per block. The sample sheets show those blocks are mostly hillside,
  forest and dense low-income streets, so part of the gap is real, but the coarser sensor will miss small
  tanks. Barreiro's 2.5 pools/km² is not comparable with the rest. Restricting to the 110 catchments with ≥ 90%
  of their scanned area on the Dec 2025 capture: raw −0.59, with controls −0.11 (p 0.25), within regional
  −0.18 (p 0.07). Same conclusion.
- Density of residents per km² is unrelated to incidence (ρ = 0.04), so the pattern is not an area effect.
- p-values assume independent catchments. Neighbouring catchments are alike, so the true uncertainty is
  larger than shown; the within-regional column is the partial guard against that.

## What this means

- **A map of visible pools and tarps is not a dengue risk map for BH.** In aggregate it is a wealth map, and
  dengue (as SUS notifies it) concentrates where people are poorer and live in houses. The containers that
  matter most in the Southeast (LIRAa groups B and D2: plant pots, bottles, rubbish, small tanks) are not
  visible from above, and they are the ones that differ between rich and poor blocks.
- **The pool list still has a use**, as an inspection checklist around a case or a person's location
  (`../foci-scan`). An untreated pool is a productive site; what the city-scale data says is that the
  number of pools does not explain where cases are.
- **Better predictors already at hand:** literacy (ρ = −0.58) and the share of houses (+0.60) from the census
  explain more of the incidence ranking than anything the imagery gave.

## Limits

- **Notification bias.** Cases are those notified by health centres (52% of the city). Wealthy, privately
  insured catchments are undercounted. This could hide a real positive effect of pools in those areas, and
  it could explain the residual negative within-regional correlation. Resolving it needs cases by residence
  address from all notifying units (SINAN with address, under a data agreement).
- One season (2024) and one imagery date (Dec 2025 mostly), almost two years apart. Pools are stable
  over that span; tarps are not.
- Detector quality was checked on two places and 94 labels (`../foci-scan/findings.md`). Sports courts and
  some blue roofs still pass as pools.
- Half the city is sampled (checkerboard). Catchment counts are scaled from that half.
- Esri tiles are used for a prototype; a product needs a licensed source.

## Rerun

```bash
.venv/bin/python analyses/foci-vs-cases/scan_city.py   # ~8,600 tiles, cached in analyses/foci-scan/cache/esri18
.venv/bin/python analyses/foci-vs-cases/census.py      # needs raw/ (IBGE downloads, see the docstring)
.venv/bin/python analyses/foci-vs-cases/analyse.py     # catchments.csv, stats.json
.venv/bin/python analyses/foci-vs-cases/chart.py       # chart.svg
```

`census.py` also needs `openpyxl` (to read the data dictionary). `raw/` and `cache/` are gitignored.
