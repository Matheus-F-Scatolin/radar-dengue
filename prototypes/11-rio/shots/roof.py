"""Shot "roof": a tank on a hillside roof with its lid pushed aside. She climbs out of the gap and takes off."""
import math

from mathutils import Matrix, Vector

from scene.hero import TANK_YAW
from shots.rig import smooth

CLIMB, SIT, TAKEOFF = 22, 58, 80      # frames: starts climbing, reaches the rim, leaves it


def animate(rig):
    import bpy
    tank = Vector(bpy.data.objects["HeroRoot"].location)
    R = Matrix.Rotation(TANK_YAW, 3, "Z")
    gap_in = tank + R @ Vector((-0.60, 0.0, 0.74))                  # inside, under the lid's edge
    rim = tank + R @ Vector((-0.80, 0.02, 0.905 + 0.34 * 0.13))     # standing on the rim
    away = Vector((-math.cos(TANK_YAW), -math.sin(TANK_YAW), 0))    # out of the gap, towards the camera
    east = Vector((1, 0, 0))
    leave = rig.H + Vector((4, -1, 1.5))                            # where shot "botafogo" picks her up
    cam = rig.camera(lens=40, fstop=4.0)

    def her(i):
        if i < CLIMB:
            return gap_in, away, 0.0
        if i < SIT:
            t = smooth((i - CLIMB) / (SIT - CLIMB))
            p = gap_in.lerp(rim, t)
            p.z += 0.03 * math.sin(t * math.pi)
            return p, away, 0.0
        if i < TAKEOFF:
            return rim, away, 0.0
        t = (i - TAKEOFF) / (rig.n - 1 - TAKEOFF)                   # up, round over the lid, east
        s = smooth(t)
        p = rim.lerp(rim + Vector((0, 0, 0.5)) + away * 0.25, smooth(min(1, t * 3))).lerp(leave, smooth(max(0, (t - 0.2) / 0.8)))
        p += Vector((0, 0.5 * math.sin(s * math.pi), 0.15 * math.sin(s * math.pi)))
        return p, away.lerp(east, smooth(min(1, t * 1.6))) + Vector((0, 0, 0.3 * (1 - s))), min(1.0, (i - TAKEOFF) / 3)

    for i in range(rig.n):
        p, d, fly = her(i)
        rig.pose(i, p, d, fly)
        s = smooth(min(1, rig.t(i) / 0.72))
        pos = rim + away * (1.75 - 0.5 * s) + Vector((0, 0.45 - 0.2 * s, 0.85 - 0.35 * s))     # the roof is small: stay on it
        rig.shoot(i, pos, (rim + Vector((0.5, 0, 0.12))).lerp(p, 0.75 * smooth((i - TAKEOFF - 2) / 26)))

    rig.label("caixa_dagua", "cyan", tank + Vector((0.4, 0.5, 1.0)))
    rig.label("aedes_ct_scan", "pink", rim)
    rig.label("osm_buildings", "orange", rig.H + Vector((60, -30, -8)))
    rig.label("terrain_dem", "green", rig.place("sugarloaf"))
