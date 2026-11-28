"""Shot "christ": round the back of the statue on Corcovado at the height of its arms. The view opens over its
shoulder onto Botafogo, the bay and Sugarloaf."""
import math

from mathutils import Vector

RADIUS = 46.0


def animate(rig):
    c = rig.christ                                # x, y of the statue, z at its arms
    rig.camera(lens=24)
    pts = []
    for deg in (128, 150, 172, 194, 216, 238):     # degrees from east, anticlockwise: north-west round to south-west
        a = math.radians(deg)
        pts.append(Vector((c.x + RADIUS * math.cos(a), c.y + RADIUS * math.sin(a), c.z + 6 + 3 * math.sin(a))))
    path = rig.fly(pts, clearance=None)
    rig.follow(path, back=0.7, up=0.12, yaw=(74, 58), ahead=3.0, lift=(-0.25, -0.05), roll=0.05)

    rig.label("cristo_redentor", "orange", c)
    rig.label("terrain_dem", "green", rig.place("sugarloaf"))
    rig.label("aedes_ct_scan", "pink", "mosquito")
