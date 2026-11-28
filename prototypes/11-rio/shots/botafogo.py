"""Shot "botafogo": the chase. Close behind her, east and downhill out of the hillside houses and over
Botafogo's towers, Sugarloaf ahead."""
import math

from mathutils import Vector


def animate(rig):
    H = rig.H
    rig.camera(lens=21)
    pts = []
    for k in range(9):
        t = k / 8
        pts.append(Vector((H.x + 4 + 440 * t ** 1.15, H.y - 1 + 38 * math.sin(t * math.pi * 1.5) - 30 * t, H.z + 1.5)))
    path = rig.fly(pts, clearance=16, ease_in=60)
    rig.follow(path, back=lambda t: 0.52 + 0.2 * math.sin(t * math.pi), up=0.16, ahead=2.2)

    rig.label("aedes_ct_scan", "pink", "mosquito")
    rig.label("osm_buildings", "orange", path[70] + Vector((40, 30, -18)))
    rig.label("terrain_dem", "green", rig.place("sugarloaf"))
    rig.label("foliage", "green", path[30] + Vector((30, -60, -15)))
    rig.label("sea", "cyan", rig.place("cove"))
