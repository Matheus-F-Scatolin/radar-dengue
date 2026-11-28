"""Prototype 11 ("Rio"): builds world.blend, Rio de Janeiro's Zona Sul at sunset, with nothing animated.

  python3 rio.py world        (or: Blender -b --factory-startup --python build_world.py)

Each part of the world is one module in scene/ with a build function; PARTS below is the order. To change how
something looks, edit its module and run this again (about 20 s), then `python3 rio.py film`.

Reads data/ (prep.py) and source/textures/ (get_textures.py). Reuses ../7-tampa/tampa.glb and mosquito.glb.
What is real: the relief, the coastline, every building footprint, the streets, the cable car line, where the
landmarks stand, the sun's bearing. What is made up: which texture a wall gets, window lights, heights without
a tag, trees, cars, boats, rooftop tanks, the statue's modelling, the sky.
"""
import sys
from pathlib import Path

import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
sys.path.insert(0, str(Path(__file__).resolve().parent))

from scene import city, common, hero, landmarks, ring, sky, terrain, traffic, trees  # noqa: E402


def main():
    scene = common.scene
    sky.build_sky()
    terrain.build_terrain(terrain.mask_image())
    terrain.build_sea()
    h, tanks = city.build_city()
    scene["hero"] = [float(h["c"][0]), float(h["c"][1]), float(h["top"])]
    city.build_tanks(tanks)
    trees.build_trees(h)
    traffic.build_traffic()
    landmarks.build_christ()
    landmarks.build_cable()
    landmarks.build_boats()
    hero.build_hero(h)
    ring.build_ring()
    bpy.ops.wm.save_as_mainfile(filepath=str(common.HERE / "world.blend"))
    print("saved world.blend", flush=True)


main()
