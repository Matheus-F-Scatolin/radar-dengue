"""Prototype 11 ("Rio"): the rig every shot uses. Runs inside Blender, on world.blend.

A shot is a module shots/<name>.py with `def animate(rig)`. It gets a Rig for its own frames and usually needs
three calls:

    rig.camera(lens=24)
    path = rig.fly([point, point, ...], clearance=12)     # her flight, kept clear of whatever is below
    rig.follow(path, back=0.6, up=0.15, yaw=-15)          # the camera, placed relative to her

Frames inside a shot are counted from 0 (`i`), and `t` runs 0..1 over the shot. Shots do not know about each
other: every one keys the mosquito and its own camera on its own frames, so they can be reordered in sequence.py.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Quaternion, Vector

from scene.common import C_HERO, C_LABELS, SEQ, coll, place, scene, zat  # noqa: F401
from scene.nodes import material

UP = Vector((0, 0, 1))
LABEL_COLORS = {"orange": (1.0, 0.45, 0.05), "cyan": (0.05, 0.65, 0.85), "pink": (0.95, 0.15, 0.45),
                "green": (0.15, 0.75, 0.25), "violet": (0.45, 0.30, 0.95), "white": (0.9, 0.9, 0.9)}


def smooth(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def val(p, t):
    """A shot parameter: a number, a (start, end) pair eased over the shot, or a function of t."""
    if callable(p):
        return p(t)
    if isinstance(p, (tuple, list)):
        return p[0] + (p[1] - p[0]) * smooth(t)
    return p


def spline(points, n):
    """Catmull-Rom through the points, n samples evenly spaced along its length."""
    pts = [Vector(p) for p in points]
    pts = [pts[0] * 2 - pts[1]] + pts + [pts[-1] * 2 - pts[-2]]
    dense = []
    for k in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[k - 1], pts[k], pts[k + 1], pts[k + 2]
        for s in range(40):
            u = s / 40
            dense.append(0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3))
    dense.append(pts[-2])
    d = np.concatenate([[0], np.cumsum([(b - a).length for a, b in zip(dense, dense[1:])])])
    out = []
    for s in np.linspace(0, d[-1], n):
        k = min(int(np.searchsorted(d, s, side="right")) - 1, len(dense) - 2)
        u = (s - d[k]) / max(d[k + 1] - d[k], 1e-9)
        out.append(dense[k].lerp(dense[k + 1], u))
    return out


class Rig:
    LOOKAHEAD = 12      # extra path samples past the last frame, for her heading and the camera's aim

    def __init__(self, name, first, frames):
        self.name, self.first, self.n = name, first, frames
        self.H = Vector(scene["hero"])                    # the roof: x, y and the slab's height
        self.christ = Vector(scene["christ"])
        self.mosq = bpy.data.objects["Mosquito"]
        self.mosq.rotation_mode = "QUATERNION"
        self.wings = [bpy.data.objects["WingL"], bpy.data.objects["WingR"]]
        self.ghosts = [(o, o["wing"], o["phase"]) for o in bpy.data.objects if "phase" in o]
        self.rest = {w.name: tuple(w["rest"]) for w in self.wings}
        self.cam = None
        self.focus = bpy.data.objects["Focus"]
        self._depsgraph = None

    # ---------------- time
    def t(self, i):
        return i / max(1, self.n - 1)

    def frame(self, i):
        return self.first + i

    # ---------------- camera
    def camera(self, lens=24, fstop=None):
        cd = bpy.data.cameras.new("Cam_" + self.name)
        cd.lens, cd.sensor_width = lens, 36
        cd.clip_start, cd.clip_end = 0.05, 90000
        if fstop:
            cd.dof.use_dof, cd.dof.aperture_fstop, cd.dof.focus_object = True, fstop, self.focus
        self.cam = bpy.data.objects.new("Cam_" + self.name, cd)
        self.cam.rotation_mode = "QUATERNION"
        C_HERO.objects.link(self.cam)
        scene.timeline_markers.new(self.name, frame=self.first).camera = self.cam
        return self.cam

    def shoot(self, i, pos, target, roll=0.0):
        """Key the camera on frame i: standing at pos, looking at target."""
        q = (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y")
        if roll:
            q = q @ Quaternion((0, 0, 1), roll)
        self.cam.location, self.cam.rotation_quaternion = pos, q
        self.cam.keyframe_insert("location", frame=self.frame(i))
        self.cam.keyframe_insert("rotation_quaternion", frame=self.frame(i))

    # ---------------- the mosquito
    def pose(self, i, pos, heading, fly=1.0):
        """Key her on frame i: at pos, head towards heading; fly 0 is wings folded, 1 is in flight."""
        f = self.frame(i)
        q = Vector(heading).normalized().to_track_quat("X", "Z")
        if fly > 0:
            q = q @ Quaternion((0, 1, 0), math.radians(-12) * fly)          # nose down a little in flight
            q = q @ Quaternion((1, 0, 0), 0.12 * math.sin(f * 0.4))
        m = self.mosq
        m.location, m.rotation_quaternion, m.scale = pos, q, (SEQ.MOSQ,) * 3
        for path in ("location", "rotation_quaternion", "scale"):
            m.keyframe_insert(path, frame=f)
        for w in self.wings:
            side = -1 if w.name == "WingL" else 1
            w.rotation_euler = (math.radians(48) * math.sin(f * 2.4) * -side, 0, side * math.radians(72)) if fly > 0 else self.rest[w.name]
            w.keyframe_insert("rotation_euler", frame=f)
        for g, wing, phase in self.ghosts:        # two more fans a wing: a beat is faster than a frame
            side = -1 if wing == "WingL" else 1
            g.rotation_euler = (math.radians(48) * math.sin(f * 2.4 + phase * 2.1) * -side, 0, side * math.radians(72))
            g.scale = (1, 1, 1) if fly > 0 else (0, 0, 0)
            g.keyframe_insert("rotation_euler", frame=f)
            g.keyframe_insert("scale", frame=f)
        self.focus.location = pos
        self.focus.keyframe_insert("location", frame=f)

    def absent(self):
        """A shot without her."""
        for i in range(self.n):
            self.mosq.scale = (0, 0, 0)
            self.mosq.keyframe_insert("scale", frame=self.frame(i))

    def below(self, p, reach=600.0):
        """Height of whatever is under a point: ground, roof, tree or boat."""
        if self._depsgraph is None:
            self._depsgraph = bpy.context.evaluated_depsgraph_get()
        hit, loc, *_ = scene.ray_cast(self._depsgraph, Vector((p.x, p.y, p.z + reach)), Vector((0, 0, -1)), distance=reach * 2)
        return max(loc.z if hit else -1e9, float(zat(p.x, p.y)), 0.0)

    def fly(self, waypoints, clearance=None, ease_in=0, wobble=1.0, pose=True):
        """Her flight through the waypoints at an even speed. Returns the path, one point a frame (plus a few).

        clearance: lift the path so it stays at least this many metres above what is below it (None: as given).
        ease_in: over this many frames the lift grows from none, for a start on a roof or a rim.
        """
        n = self.n + self.LOOKAHEAD
        path = spline(waypoints, n)
        if clearance is not None:
            z = np.array([p.z for p in path])
            under = np.array([max(self.below(p + Vector((dx, dy, 0))) for dx, dy in ((0, 0), (9, 0), (-9, 0), (0, 9), (0, -9))) for p in path])
            lifted = np.maximum(z, under + clearance)
            kern = np.hanning(25)
            kern /= kern.sum()
            lifted = np.maximum(np.convolve(np.pad(lifted, 12, mode="edge"), kern, mode="valid"), under + clearance * 0.5)
            if ease_in:
                e = np.array([smooth(k / ease_in) for k in range(n)])
                lifted = z * (1 - e) + lifted * e
            for p, zz in zip(path, lifted):
                p.z = float(zz)
        if pose:
            for i in range(self.n):
                p = path[i].copy()
                p += Vector((0, 0.10 * math.sin(i * 0.37) + 0.05 * math.sin(i * 1.3), 0.07 * math.sin(i * 0.51 + 1))) * wobble
                self.pose(i, p, path[i + 3] - path[i], 1.0)
        return path

    def follow(self, path, back=0.6, up=0.16, side=0.0, ahead=2.2, lift=0.12, yaw=0.0, level=0.35, roll=0.10, sway=1.0):
        """The camera rides with her. Each value may be a number, a (start, end) pair or a function of t.

        back: metres behind her (negative: in front of her, looking back). up, side: metres above and to her right.
        ahead: how far past her the camera aims (negative with a negative back). lift: metres the aim is raised.
        yaw: degrees the whole view is turned to her left. level: how much of her climbing the view takes on.
        """
        for i in range(self.n):
            t = self.t(i)
            mp = Vector(self.mosq.matrix_world.translation) if False else path[i]
            d = path[i + 3] - path[i]
            dn = Vector((d.x, d.y, d.z * val(level, t))).normalized()
            a = math.radians(val(yaw, t))
            if a:
                dn = Vector((dn.x * math.cos(a) - dn.y * math.sin(a), dn.x * math.sin(a) + dn.y * math.cos(a), dn.z))
            right = dn.cross(UP).normalized()
            pos = mp - dn * val(back, t) + UP * (val(up, t) + 0.05 * math.sin(i * 0.11) * sway) \
                + right * (val(side, t) + 0.12 * math.sin(i * 0.045 + 0.6) * sway)
            tgt = mp + dn * val(ahead, t) + UP * val(lift, t)
            self.shoot(i, pos, tgt, roll=val(roll, t) * math.sin(i * 0.05 + 0.4))

    # ---------------- other animation
    def key(self, target, path, pairs):
        """Key any property: pairs of (frame inside the shot, value)."""
        for i, v in pairs:
            setattr(target, path, v)
            target.keyframe_insert(path, frame=self.frame(i))

    # ---------------- clay-pass labels
    def label(self, text, color, anchor):
        """A coloured tag like a scene editor's. anchor: a point, or "mosquito". render.py keeps it facing the lens."""
        mats = {}
        for name, col in list(LABEL_COLORS.items()) + [("text", (1, 1, 1)), ("dark", (0.02, 0.02, 0.02))]:
            mm = bpy.data.materials.get("Label_" + name)
            if mm is None:
                mm, g, fin = material("Label_" + name, haze=0)
                em = g.new("ShaderNodeEmission")
                em.inputs[0].default_value, em.inputs[1].default_value = (*col, 1), 1.4 if name == "text" else 1.0
                fin(em.outputs[0])
            mats[name] = mm
        cu = bpy.data.curves.new("L_" + text, "FONT")
        cu.body, cu.size, cu.align_x, cu.align_y = text, 1.0, "LEFT", "CENTER"
        tobj = bpy.data.objects.new(f"L_{text}_{self.name}", cu)
        C_LABELS.objects.link(tobj)
        cu.materials.append(mats["dark" if color == "white" else "text"])
        w = 0.58 * len(text) + 0.7
        bm = bmesh.new()
        bm.faces.new([bm.verts.new(p) for p in ((-0.35, -0.75, -0.02), (w, -0.75, -0.02), (w, 0.75, -0.02), (-0.35, 0.75, -0.02))])
        bm.faces.new([bm.verts.new(p) for p in ((-0.35, -0.75, -0.02), (0.5, -0.75, -0.02), (-1.2, -2.0, -0.02))])
        me = bpy.data.meshes.new("Lp_" + text)
        bm.to_mesh(me)
        bm.free()
        plate = bpy.data.objects.new(f"Lp_{text}_{self.name}", me)
        C_LABELS.objects.link(plate)
        me.materials.append(mats[color])
        plate.parent = tobj
        tobj["shot"] = self.name
        if isinstance(anchor, str):
            tobj["follow"] = "Mosquito"
            tobj["anchor"] = [0.0, 0.0, 0.0]
        else:
            tobj["anchor"] = [float(v) for v in anchor]
        return tobj
