"""Shot "cove": low over Botafogo cove between the moored boats. The camera flies ahead of her and looks back:
Corcovado, the statue and the sun behind her."""
from mathutils import Vector


def animate(rig):
    c = rig.place("cove")
    rig.camera(lens=30)
    pts = [Vector((c.x - 330, c.y - 90, 6.5)), Vector((c.x - 120, c.y - 40, 5.0)), Vector((c.x + 90, c.y - 60, 6.0)), Vector((c.x + 300, c.y - 20, 7.5))]
    path = rig.fly(pts, clearance=3)
    rig.follow(path, back=(-0.95, -0.7), up=-0.06, side=(0.28, 0.1), ahead=-4.0, lift=(0.75, 0.6), level=0.2, roll=0.05)
