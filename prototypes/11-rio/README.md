# Rio: the mosquito's flight, rendered in Blender

A 35 second film: a female *Aedes aegypti* climbs out of a water tank on a hillside roof in Rio de Janeiro and
flies at sunset over Botafogo, the cove, Sugarloaf, Copacabana and the statue on Corcovado; a 500 m ring then
closes round the roof she was born on. `index.html` plays `rio.mp4` with the copy on top.

Why it is the way it is: `docs/decisions.md`, "Rio film" (27 Nov 2026).

## One command

```bash
python3 prototypes/11-rio/rio.py            # lists the commands
python3 prototypes/11-rio/rio.py all        # world, film, render, compose (about an hour and a half on an M4)
```

| Command | Does | Takes |
|---|---|---|
| `data` | relief (Copernicus DEM) and map (OpenStreetMap) into `data/` | a minute, then cached in `source/` |
| `textures` | 16 CC0 texture sets from Poly Haven into `source/textures/` | a minute |
| `world` | `scene/*.py` into `world.blend` | 20 s |
| `film` | `shots/*.py` onto it: `rio.blend` | 15 s |
| `still <shot> <frame>` | one half-size frame, path printed | 10 s |
| `preview [shot ...]` | every fourth frame at half size: `preview.mp4` | a few minutes |
| `render [shot ...]` | final and clay pass into `frames/`, only what changed | 5 s a frame |
| `compose` | `rio.mp4`, `poster.jpg`, `film.json` | a minute |
| `open` | opens `rio.blend` in Blender | |

Needs Blender 5.2 at `/Applications/Blender.app` (or `BLENDER=/path/to/blender`), ffmpeg, and the repo's `.venv`.

## Where to change what

| To change | Edit | Then run |
|---|---|---|
| a shot's flight or camera | `shots/<name>.py` | `film`, `still <name> 60`, `render <name>`, `compose` |
| the order, length or clay opening of shots | `sequence.py` (`SHOTS`) | `film`, `render`, `compose` |
| add a shot | a new `shots/<name>.py` with `animate(rig)`, a line in `SHOTS` | the same |
| a named place to fly to | `sequence.py` (`PLACES`) | `data`, `world`, `film` |
| how a part of the world looks | `scene/<part>.py` | `world`, `film`, `still ...`, `render`, `compose` |
| sun, frame size, samples, her size | `sequence.py` | `world` if the sun moved, then `film`, `render`, `compose` |
| the words on the page | `index.html` (beats are tied to shots by name) | nothing |

A shot in full:

```python
def animate(rig):
    rig.camera(lens=24)
    path = rig.fly([point, point, point], clearance=12)    # stays 12 m clear of roofs, trees and ground
    rig.follow(path, back=0.6, up=0.15, yaw=(20, -6))      # values: a number, (start, end), or a function of t
    rig.label("terrain_dem", "green", rig.place("sugarloaf"))   # tags of the clay pass
```

`shots/rig.py` documents the rest (`pose` and `shoot` for hand-made moves, as in `shots/roof.py`).

## Layout

```
rio.py            the command
sequence.py       the film as data: shots, places, sun, frame size
prep.py           data/: terrain.npz, osm.json, mask.npy, places.json
get_textures.py   source/textures/
scene/            common.py (data, helpers), nodes.py (materials), then one module per part:
                  sky, terrain, city, trees, traffic, landmarks, hero, ring
build_world.py    scene/ -> world.blend
shots/            rig.py and one file per shot
build_film.py     world.blend + shots/ -> rio.blend
render.py         rio.blend -> frames/<pass>/<shot>/NNNN.png
compose.py        frames/ -> rio.mp4, poster.jpg, film.json
index.html        the page
```

Not in git: `source/`, `frames/`, `frames_preview/`, `world.blend`, `rio.blend`, `data/mask.*`, `data/terrain_raw.npz`.

## Credits

Relief: Copernicus DEM GLO-30 (ESA). Footprints, streets, beaches, green areas, cable car: OpenStreetMap
contributors (ODbL). Textures: Poly Haven (CC0). Mosquito: "Aedes aegypti - Adult female - CT Scan" by
etainproject (CC BY 4.0), via `../7-tampa/mosquito.glb`. No satellite or aerial imagery.
