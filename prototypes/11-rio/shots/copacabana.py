"""Shot "copacabana": down the middle of Copacabana's sand towards Posto 6, low, with the sun over the towers."""
from mathutils import Vector

from scene.common import beach_line


def animate(rig):
    rig.camera(lens=22)
    line = beach_line(-2250, -3650, x_min=-900, x_max=1100, step=175)       # northings: the beach's long middle
    pts = [Vector((p.x, p.y, 11 - 0.4 * k)) for k, p in enumerate(line)]
    path = rig.fly(pts, clearance=5)
    rig.follow(path, back=0.6, up=0.14, yaw=(-30, -16), ahead=2.4, lift=0.22)
