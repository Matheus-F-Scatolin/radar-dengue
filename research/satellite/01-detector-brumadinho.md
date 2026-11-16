# Standing water in urban Brumadinho from imagery: first run

Run on 16 Nov 2026 from the code in this folder (received as a zip, unchanged except `util.py`,
which pointed at `/home/user/workspace/dengue/meta.txt` and now reads `meta.txt` here).

## What it does

- `dl.py`: 2,115 Esri World Imagery tiles at zoom 18 (~0.56 m/px) for a 6.6 × 6.6 km box
  (lat −20.118 to −20.178, lon −44.238 to −44.178), stitched into an 11,520 × 12,032 mosaic. Imagery is
  WorldView-2 from 2 Jun 2023 (dry season).
- `detect2.py`: HSV colour thresholds for pool cyan and tarp blue, connected components, then lat/lon.
  78 raw blobs.
- `s2.py` + `s2w.py`: one Sentinel-2 L2A scene (27 Sep 2026, Planetary Computer), NDWI/MNDWI water
  mask. 55 water patches.
- `build.py`: dedupe, keep 14 hand-picked water patches by index, write CSV, KML, map and galleries.

## Output

| Layer | Count | Eyeball check of the galleries |
|---|---|---|
| P: pools / open tanks | 51 | About 45 are clearly pools. Some pools are counted twice at clubs (P05/P06, P41/P42). P48 sits on the mosaic edge. Several 2–4 m² hits could be open water tanks or solar water heaters. |
| T: blue tarps | 22 | Weak. Roughly half are blue roofs, solar panels or dark shadows in tree canopy (T03, T06, T07, T18). |
| W: ponds / reservoirs | 14 | Real open water, 200–9,600 m². W01–W03 look like pieces of one long water body. |

The `tone` field marks 24 of 51 pools "greenish", but the rule (`G ≥ B − 5` on a 5×5 patch) also catches
clean light-blue pools, so it does not find neglected pools.

## What this means for dengue

- **Pools are the useful layer.** They are a known productive breeding site (LIRAa group C) and the
  detector finds them well. On their own they are a list of addresses to check, not a list of foci: a
  treated pool is not a breeding site.
- **Ponds (W) are mostly not *Aedes aegypti* habitat.** Large open water holds *Culex*/*Anopheles*;
  *Ae. aegypti* uses small containers. Keep the layer only for edge cases, such as stagnant margins.
- **Tarps need a better classifier** before they are useful. Colour alone cannot separate them from blue
  roofs and solar panels.
- **The imagery is 3.5 years old and from the dry season.** It cannot say whether a pool is neglected
  now. Answering that needs a recent image or a revisit.
- **Containers that matter most in the Southeast (LIRAa groups B and D2: plant pots, bottles, rubbish)
  are invisible at 0.5 m.**

## Before reusing this for "send a location, get candidate sites"

- The bounding box, the Sentinel-2 scene ID and the 14 pond indices are hard-coded. The pond indices
  came from a manual review, so another place needs a STAC date search and an automatic river and pond
  rule instead.
- Bulk downloading of Esri World Imagery tiles is fine for a prototype. A product needs a licensed
  source (Esri's terms restrict caching), the city's own aerial survey or a commercial provider.

## Rerun

```bash
cd analyses/standing-water-brumadinho
../../.venv/bin/python dl.py && ../../.venv/bin/python detect2.py \
  && ../../.venv/bin/python s2.py && ../../.venv/bin/python s2w.py && ../../.venv/bin/python build.py
```

Needs `numpy opencv-python-headless pillow rasterio pyproj` in the project `.venv`. `tiles/`,
`mosaic.png` (229 MB) and `s2.npz` are gitignored and are rebuilt by the first and third steps.
