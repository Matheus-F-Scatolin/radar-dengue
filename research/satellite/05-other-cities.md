# Does the satellite signal hold outside BH? São Paulo, Rio, Recife, Campinas

Method: [05-other-cities-method.md](05-other-cities-method.md). Table across cities: [05-other-cities.png](05-other-cities.png) (`compare.py`, in the dengue-alert repo). Each city's folder holds its scripts, `results.csv` (every test), `seasons.png`, `heat_map.png` and `findings_draft.txt` (full write-up).

Every number below is a partial Spearman ρ with dengue incidence. Each is computed at the same literacy, house share, log population and regional fixed effects. "Chronic" means the mean yearly rank across seasons. BH correction runs over all of a city's tests.

## Short answer

1. **Hotter built ground goes with more dengue, at the same wealth level, in four of five cities.**

   | City | Chronic ρ | q | Seasons positive |
   |---|---|---|---|
   | São Paulo | +0.43 | < 0.001 | 9 of 9 |
   | Recife | +0.47 | < 0.001 | 12 of 13 |
   | Rio | +0.27 | 0.03 | 8 of 10 |
   | BH | +0.28 | | 7 of 7 |
   | Campinas | +0.12 | n.s. | |

   - In Campinas the link exists only between health districts (+0.31 without fixed effects). Its units are guessed Voronoi cells, so the null is weak.
   - Adding heat cuts the leftover spatial clustering. In São Paulo, Moran's I falls from 0.19 to 0.10. In Recife, it falls from 0.10 to 0.01.
   - This is the most robust satellite result we have.
2. **Low ground holds in three of five cities.**

   | City | Low ground (HAND) | Elevation |
   |---|---|---|
   | Recife | +0.25 | −0.28 |
   | Rio | +0.18 | |
   | BH | +0.20 | |
   | São Paulo | 0.00 | −0.20 (p 0.07) |
   | Campinas | null | |

   - No single low-ground or elevation result clears BH on its own. The repeated sign across cities is the evidence.
3. **Visible objects are not a general dengue marker.** Two cities have an openly licensed orthophoto: GeoSampa 2020 for São Paulo and IPP Mosaico 2024 for Rio. In both:
   - **Pools** go with less dengue, because they are wealth left over after the controls: −0.22 in São Paulo, −0.09 in Rio.
   - **Small open water tanks** show nothing: −0.01 and −0.03.
   - **Blue tarps** show nothing: +0.07 and −0.08.

## Where imagery does help (the argument to build on)

1. **Grey concrete slabs (lajes) in São Paulo: +0.38 (q 0.005), positive in 9 of 9 seasons.**
   - About half of this is heat. Slabs and heat correlate +0.47 after controls, and adding heat takes slabs to +0.22 (p 0.04).
   - That is the useful reading. Bare concrete roofs are part of what makes a block hot, and slabs collect standing water.
   - Landsat gives heat at 30 m. The orthophoto shows which roofs make it, at 0.5 m. That is the scale where a field team acts.
   - Two caveats. With subprefeitura fixed effects it falls to +0.04. The class also catches fibre-cement industrial roofs.
2. **Blue tarps in house-dominated São Paulo districts: +0.34 (p 0.03), positive in 8 of 9 seasons.**
   - In 2021 alone it reaches +0.48 (q 0.017), the only subgroup object test that survives BH.
3. **Small open water in Rio's West Zone (AP 5, n = 20): +0.51 (p 0.04), positive in 10 of 10 seasons.**
   - Slabs there are +0.41.
   - AP 5 is the low-rise, fast-growing house fabric, which most resembles BH's hotspots.
   - This was exploratory and does not survive BH.
4. **Across cities, objects lean positive only where houses dominate.**
   - Rio's house-majority half: slabs positive in 10 of 10 seasons, tanks in 9 of 10.
   - BH (all house fabric): small open water +0.14.

The honest framing: at the scale of a whole district, satellite objects do not predict dengue beyond wealth and heat. They are useful in two ways:
- as the visible, actionable form of the heat signal (slabs and bare roofs);
- in low-rise house neighbourhoods, where tanks, tarps and slabs are actual breeding sites a team can visit.

The ecological tests here cannot measure the second use. That would need visit-level data, for example foci found per inspected property.

## City notes

### São Paulo

- **Cases:** 96 distritos, 9 seasons from 2014 to 2025, from COVISA arbovirus bulletins. The municipal TabNet has dropped dengue.
  - 2014 counts cases by place of infection; the other seasons count by residence.
- **Objects:** 2,853 blocks of 250 m from the GeoSampa orthophoto 2020 (CC BY-SA 4.0). The licence page does not name the orthophotos, so confirm before publishing crops.
- **Detector:** a hand check of 40 hits found 68% precision.
  - Pools 15/15, tanks 6/15, tarps 6/10.
  - False hits included helipads, courts, blue roofs and solar panels.
- **Tests:** 327 in total, 34 with q < 0.05.

### Rio de Janeiro

- **Cases:** 151 bairros, TabNet Rio 2007–2025, using the 10 seasons with at least 15,000 cases.
- **Objects:** the IPP Mosaico 2024 orthophoto (CC BY 4.0). A hand check found 88% precision.
  - Its "tanks" are mostly small pools.
- **Heat and forest:** heat on built pixels correlates −0.72 with forest share. Heat still holds with forest share as a control (+0.18).
- **Under-notification:** Maré and other favela complexes rank low, which suggests under-notification.
- **Tests:** 294 in total, 14 with q < 0.05. No positive object result survives.

### Recife

- **Cases:** 84 bairros, 13 seasons from 2013 to 2025, from dados.recife SINAN microdata (ODbL).
  - The heat link fades in 2022–2024. In 2024, 75% of notifications were discarded.
- **Objects:** none. The ESIG orthophotos carry no open licence.
- **Terrain:** the city is flat, and 69% of built ground has HAND < 5 m. Even so, the bairro share still ranges from 0.24 to 0.99.
- **Tests:** 166 in total, 10 with q < 0.05.

### Campinas

- **Cases:** 67 health-centre areas, 11 seasons. They were read by hand from the Prefeitura's Power BI panel, because TabNet was blocked.
- **Units:** there are no official area polygons, so the units are Voronoi cells around CNES coordinates. Unit populations match the panel's own only at ρ 0.73.
- **Objects:** none. The geoportal needs a login.
- **Tests:** 88 in total. No partial test has q < 0.05.

## Caveats

- **Heat dates:** heat is one recent summer per city, treated as a stable map back to the earliest season.
- **Notifications:** notification practice differs by city and year, and better-off areas use private care.
- **Unit:** results are ecological, at district or bairro level, not household level.
- **Test counts:** every city ran many correlated tests. Treat subgroup object results as hypotheses.
