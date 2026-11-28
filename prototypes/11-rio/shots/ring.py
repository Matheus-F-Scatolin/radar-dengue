"""Shot "ring": high over the roof she was born on. A ring of 500 m closes on the ground around it; she drifts
in the foreground. The copy on the page says what the ring means."""
import bpy
from mathutils import Vector

from shots.rig import smooth

DRAW = (10, 70)       # frames inside the shot over which the ring is drawn


def animate(rig):
    H = rig.H
    rig.camera(lens=28)
    aim = Vector((H.x + 420, H.y - 60, H.z - 60))
    for i in range(rig.n):
        s = smooth(rig.t(i))
        pos = Vector((H.x - 760 + 130 * s, H.y + 360 - 80 * s, H.z + 560 - 60 * s))
        pos.z = max(pos.z, rig.below(pos) + 120)
        view = (aim - pos).normalized()
        right = view.cross(Vector((0, 0, 1))).normalized()
        her = pos + view * 0.62 + right * (0.30 - 0.08 * s) + Vector((0, 0, -0.10 + 0.03 * s))
        rig.pose(i, her, view + right * -0.25)
        rig.shoot(i, pos, aim)
    progress = bpy.data.materials["RingLight"].node_tree.nodes["Progress"].outputs[0]
    rig.key(progress, "default_value", [(0, 0.0), (DRAW[0], 0.0), (DRAW[1], 1.0)])
    rig.key(bpy.data.objects["Beam"], "scale", [(0, (1, 1, 0)), (8, (1, 1, 1))])

    rig.label("raio_500m", "cyan", H + Vector((0, -500, 20)))
    rig.label("caixa_dagua", "pink", H)
    rig.label("osm_buildings", "orange", H + Vector((700, 200, 30)))
    rig.label("pao_de_acucar_dem", "green", rig.place("sugarloaf"))
