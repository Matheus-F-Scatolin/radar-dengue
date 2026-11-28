"""Prototype 11 ("Rio"): what every world part and every shot shares. Runs inside Blender.

Import it after the scene exists (build_world.py resets Blender first, build_film.py opens world.blend first).
Units are metres, X east, Y north, Z up, origin at prep.ORIGIN.
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import sequence as SEQ  # noqa: E402

DATA = HERE / "data"
TAMPA = HERE.parent / "7-tampa"
TEX = HERE / "source" / "textures"
SUN_AZ, SUN_EL = math.radians(SEQ.SUN_AZ_DEG), math.radians(SEQ.SUN_EL_DEG)
SUN = Vector((math.sin(SUN_AZ) * math.cos(SUN_EL), math.cos(SUN_AZ) * math.cos(SUN_EL), math.sin(SUN_EL)))
HERO_NEAR = (-1150.0, 90.0)    # metres from the origin: the hillside west of Botafogo, facing Sugarloaf
rng = np.random.default_rng(11)

scene = bpy.context.scene
scene.render.fps = SEQ.FPS


def coll(name):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        scene.collection.children.link(c)
    return c


C_WORLD, C_CITY, C_HERO, C_LABELS, C_RING = (coll(n) for n in ("Terrain", "City", "Hero", "Labels", "Ring"))

T = np.load(DATA / "terrain.npz")
ELEV, SEA, NW, RES = T["elev"].astype(np.float32), T["sea"], T["nw"], float(T["res"])
BUILT = T["built"]
MX0, MY1, MW, MH = T["mask_box"]
MRES = float(T["mask_res"])
GH, GW = ELEV.shape
PLACES = json.loads((DATA / "places.json").read_text())
_osm = None


def osm():
    global _osm
    if _osm is None:
        _osm = json.loads((DATA / "osm.json").read_text())
    return _osm


def place(name, up=0.0):
    """A named place (sequence.PLACES) as a point on the ground, `up` metres above it."""
    x, y = PLACES[name]
    return Vector((x, y, float(zat(x, y)) + up))


def zat(x, y):
    """Terrain height (bilinear) at metres from the origin. Works on arrays."""
    fx = np.clip((np.asarray(x, np.float64) - NW[0]) / RES - 0.5, 0, GW - 1.001)
    fy = np.clip((NW[1] - np.asarray(y, np.float64)) / RES - 0.5, 0, GH - 1.001)
    j, i = fx.astype(int), fy.astype(int)
    u, v = fx - j, fy - i
    return (ELEV[i, j] * (1 - u) * (1 - v) + ELEV[i, j + 1] * u * (1 - v) +
            ELEV[i + 1, j] * (1 - u) * v + ELEV[i + 1, j + 1] * u * v)


def obj(name, mesh, coll, mat=None):
    o = bpy.data.objects.new(name, mesh)
    coll.objects.link(o)
    if mat:
        mesh.materials.append(mat)
    return o


def mesh_from(name, verts, faces_flat, counts, smooth=False):
    """verts (n,3), faces_flat: vertex indices of all faces in a row, counts: corners per face."""
    me = bpy.data.meshes.new(name)
    verts = np.asarray(verts, np.float32)
    counts = np.asarray(counts, np.int32)
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.ravel())
    me.loops.add(len(faces_flat))
    me.loops.foreach_set("vertex_index", np.asarray(faces_flat, np.int32))
    me.polygons.add(len(counts))
    me.polygons.foreach_set("loop_start", np.concatenate([[0], np.cumsum(counts)[:-1]]).astype(np.int32))
    me.update(calc_edges=True)
    if smooth:
        me.shade_smooth()
    return me


def instancer(name, points, child, coll):
    """Legacy vertex instancing: one copy of child on every point."""
    me = bpy.data.meshes.new(name)
    pts = np.asarray(points, np.float32).reshape(-1, 3)
    me.vertices.add(len(pts))
    me.vertices.foreach_set("co", pts.ravel())
    o = obj(name, me, coll)
    o.instance_type = "VERTS"
    child.parent = o
    return o


def lathe(name, profile, steps=16):
    bm = bmesh.new()
    vs = [bm.verts.new((r, 0, z)) for r, z in profile]
    for a, b in zip(vs, vs[1:]):
        bm.edges.new((a, b))
    bmesh.ops.spin(bm, geom=bm.verts[:] + bm.edges[:], cent=(0, 0, 0), axis=(0, 0, 1), angle=2 * math.pi, steps=steps, use_merge=True)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me


def beach_line(y_from, y_to, x_min=-1e9, x_max=1e9, step=120.0):
    """Points down the middle of the mapped sand between two northings, one every `step` metres of northing."""
    m = np.load(DATA / "mask.npy")[..., 2] > 0
    pts = []
    for y in np.arange(y_from, y_to, -step if y_to < y_from else step):
        i = int((MY1 - y) / MRES)
        if not 0 <= i < m.shape[0]:
            continue
        jj = np.nonzero(m[max(0, i - 4):i + 5].any(0))[0]
        xs = MX0 + (jj + 0.5) * MRES
        xs = xs[(xs > x_min) & (xs < x_max)]
        if len(xs):
            pts.append(Vector((float(xs.mean()), float(y), 0.0)))
    return pts


_beach = None


def nearest_beach(x, y):
    """The closest point of a mapped beach (OpenStreetMap, via the ground mask) to x, y."""
    global _beach
    if _beach is None:
        ii, jj = np.nonzero(np.load(DATA / "mask.npy")[::4, ::4, 2] > 0)
        _beach = np.column_stack([MX0 + (jj * 4 + 2) * MRES, MY1 - (ii * 4 + 2) * MRES])
    k = int(np.argmin(np.hypot(_beach[:, 0] - x, _beach[:, 1] - y)))
    return float(_beach[k, 0]), float(_beach[k, 1])
