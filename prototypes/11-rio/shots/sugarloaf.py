"""Shot "sugarloaf": up the cable car's second span, from Morro da Urca to the summit, the bay below."""
from mathutils import Vector

from scene.common import scene


def animate(rig):
    c = list(scene["cables"])
    spans = [(Vector(c[k:k + 3]), Vector(c[k + 3:k + 6])) for k in range(0, len(c), 6)]
    a, b = max(spans, key=lambda s: max(s[0].z, s[1].z))      # the span that reaches the summit
    if a.z > b.z:
        a, b = b, a
    d = (b - a)
    along = Vector((d.x, d.y, 0)).normalized()
    side = Vector((along.y, -along.x, 0))                     # her line runs to the right of the cable
    rig.camera(lens=24)

    def on_cable(t, off, up):
        p = a + d * t
        p.z += -18.0 * 4 * t * (1 - t) + up                   # the cable's sag, as drawn in scene/landmarks.py
        return p + side * off

    pts = [on_cable(0.16, 26, 10), on_cable(0.34, 15, 7), on_cable(0.5, 11, 9), on_cable(0.7, 16, 14), on_cable(0.9, 30, 26),
           b + along * 60 + side * 55 + Vector((0, 0, 42))]
    path = rig.fly(pts, clearance=9)
    rig.follow(path, back=0.62, up=0.15, yaw=(20, -6), ahead=2.4, lift=(0.05, 0.3))

    rig.label("aedes_ct_scan", "pink", "mosquito")
    rig.label("bondinho_osm", "orange", on_cable(0.42, 0, 0))
    rig.label("pao_de_acucar_dem", "green", b)
    rig.label("sea", "cyan", rig.place("cove"))
