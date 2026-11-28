"""Prototype 11 ("Rio"): downloads the photographed PBR textures scene/ uses, from Poly Haven (all CC0).

  .venv/bin/python -I prototypes/11-rio/get_textures.py

Colour, normal (OpenGL) and roughness maps as JPG into source/textures/<asset>/ (gitignored: they are a download;
rio.blend points at these files). One request per file, half a second apart. Existing files are kept.
"""
import json
import time
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent / "source" / "textures"
UA = {"User-Agent": "radar-prototype/0.1"}
# asset: resolution. 2k where the camera comes close (the roof, its parapet, the neighbours' walls).
ASSETS = {
    "large_red_bricks": "2k",             # the unplastered wall of a hillside house
    "red_brick_plaster_patch_02": "2k",   # brick showing through patched plaster
    "rough_plaster_brick": "1k",
    "painted_plaster_wall": "1k",         # tower facades
    "concrete_wall_008": "1k",
    "beige_wall_001": "1k",
    "dirty_concrete": "2k",               # the roof slab
    "concrete_floor_worn_001": "1k",      # other roofs
    "clay_roof_tiles_02": "1k",
    "asbestos_sheet": "1k",               # fibre-cement sheets
    "asphalt_02": "1k",
    "rock_face": "2k",                    # the granite of Sugarloaf and Corcovado
    "coast_sand_01": "1k",
    "forrest_ground_01": "1k",
    "leafy_grass": "1k",
    "concrete_pavement": "1k",
}
MAPS = {"Diffuse": "diff", "nor_gl": "nor", "Rough": "rough"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read()


def main():
    for asset, res in ASSETS.items():
        d = OUT / asset
        d.mkdir(parents=True, exist_ok=True)
        if all((d / f"{short}.jpg").exists() for short in MAPS.values()):
            continue
        files = json.loads(get(f"https://api.polyhaven.com/files/{asset}"))
        for key, short in MAPS.items():
            path = d / f"{short}.jpg"
            if path.exists() or key not in files:
                continue
            path.write_bytes(get(files[key][res]["jpg"]["url"]))
            time.sleep(0.5)
        print(asset, sorted(p.name for p in d.iterdir()), flush=True)


if __name__ == "__main__":
    main()
