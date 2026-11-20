"""Blender script for prototype 7 ("A tampa"): a Brazilian polyethylene water tank, its lid and a slab,
exported as tampa.glb (and tampa.blend for hand refinement). The mosquito is separate: build_mosquito.py.

Run headless (Blender 4.2+):
  /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python prototypes/7-tampa/build_scene.py

Units are metres. Object names are the contract with app.js: Tank, Water, Lid, Slab, Pipe.
"""
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

OUT = Path(__file__).resolve().parent

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def mat(name, rgb, rough=0.5, metal=0.0, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
    return m


def lathe(name, profile, material, steps=96, smooth=True):
    """Spin an (r, z) profile around Z into a closed mesh object."""
    bm = bmesh.new()
    vs = [bm.verts.new((r, 0, z)) for r, z in profile]
    for a, b in zip(vs, vs[1:]):
        bm.edges.new((a, b))
    bmesh.ops.spin(bm, geom=bm.verts[:] + bm.edges[:], cent=(0, 0, 0), axis=(0, 0, 1),
                   angle=2 * math.pi, steps=steps, use_merge=True)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = smooth
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    me.materials.append(material)
    mod = ob.modifiers.new("split", "EDGE_SPLIT")
    mod.split_angle = math.radians(38)
    return ob


# ---------------- materials ----------------
M_TANK = mat("PolyBlue", (0.045, 0.20, 0.52), rough=0.38)
M_TANK_IN = mat("PolyInside", (0.02, 0.07, 0.16), rough=0.6)
M_WATER = mat("Water", (0.01, 0.025, 0.03), rough=0.05)
M_SLAB = mat("Concrete", (0.15, 0.14, 0.13), rough=0.92)
M_PVC = mat("PVC", (0.85, 0.85, 0.82), rough=0.35)

# ---------------- tank: outer wall with ribs, lip, inner wall ----------------
H, RB, RT = 0.82, 0.56, 0.72
prof = [(0.0, 0.0), (RB - 0.03, 0.0), (RB, 0.03)]
for i in range(1, 21):
    z = 0.03 + (H - 0.03) * i / 20
    r = RB + (RT - RB) * (z / H)
    for rz in (0.24, 0.48, 0.66):                   # moulded ribs
        r += 0.016 * math.exp(-((z - rz) / 0.018) ** 2)
    prof.append((r, z))
prof += [(0.785, H + 0.015), (0.79, H + 0.05), (0.765, H + 0.06), (0.70, H + 0.055),
         (0.685, H + 0.02), (0.66, 0.70), (0.52, 0.06), (0.48, 0.035), (0.0, 0.035)]
tank = lathe("Tank", prof, M_TANK)
tank.data.materials.append(M_TANK_IN)
# inner faces (normals pointing at the axis above the floor) get the dark material
for p in tank.data.polygons:
    c = p.center
    rr = math.hypot(c.x, c.y)
    if c.z < H + 0.02 and c.z > 0.04 and (p.normal.x * c.x + p.normal.y * c.y) < 0:
        p.material_index = 1
    if c.z < 0.04 and p.normal.z > 0 and rr < 0.5:
        p.material_index = 1

# still water, ~75% full
wz = 0.62
wr = 0.52 + (0.66 - 0.52) * (wz - 0.06) / (0.70 - 0.06) - 0.004
bpy.ops.mesh.primitive_circle_add(vertices=96, radius=wr, fill_type="NGON", location=(0, 0, wz))
water = bpy.context.active_object
water.name = "Water"
water.data.materials.append(M_WATER)

# ---------------- lid: shallow dome, skirt, ridge ring, centre cap ----------------
lp = [(0.0, 0.135), (0.10, 0.133), (0.13, 0.12), (0.16, 0.118), (0.30, 0.105), (0.42, 0.090),
      (0.45, 0.098), (0.48, 0.086), (0.62, 0.060), (0.76, 0.030), (0.81, 0.012), (0.815, -0.045),
      (0.795, -0.05), (0.79, 0.0), (0.70, 0.035), (0.0, 0.105)]
lid = lathe("Lid", lp, M_TANK)
# radial ribs on the dome
bm = bmesh.new()
for k in range(12):
    a = k * math.pi / 6
    res = bmesh.ops.create_cube(bm, size=1)
    v = res["verts"]
    bmesh.ops.scale(bm, vec=(0.26, 0.022, 0.018), verts=v)
    # follow the dome's slope (about -0.2 between r 0.48 and 0.76)
    bmesh.ops.rotate(bm, verts=v, cent=(0, 0, 0), matrix=__import__("mathutils").Matrix.Rotation(math.atan(0.2), 3, "Y"))
    bmesh.ops.rotate(bm, verts=v, cent=(0, 0, 0), matrix=__import__("mathutils").Matrix.Rotation(a, 3, "Z"))
    bmesh.ops.translate(bm, verts=v, vec=(0.62 * math.cos(a), 0.62 * math.sin(a), 0.066))
ribs = bpy.data.meshes.new("LidRibs")
bm.to_mesh(ribs)
bm.free()
ribs_ob = bpy.data.objects.new("LidRibs", ribs)
scene.collection.objects.link(ribs_ob)
ribs.materials.append(M_TANK)
ribs_ob.parent = lid
# the lid sits on the rim, pushed aside and tilted: a dark crescent opens on the -X side
lid.location = (0.28, 0.0, H + 0.06)
lid.rotation_euler = (0, math.radians(3.0), 0)

# ---------------- slab and inlet pipe ----------------
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, -0.07))
slab = bpy.context.active_object
slab.name = "Slab"
slab.scale = (16, 16, 0.14)
slab.data.materials.append(M_SLAB)


def cyl_between(p1, p2, r, material, name="seg", verts=12):
    p1, p2 = Vector(p1), Vector(p2)
    d = p2 - p1
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=d.length, location=(p1 + p2) / 2)
    ob = bpy.context.active_object
    ob.name = name
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d.normalized())
    ob.data.materials.append(material)
    for f in ob.data.polygons:
        f.use_smooth = True
    return ob


pipe_pts = [(0.62, 0.42, 0.74), (0.86, 0.60, 0.74), (0.86, 0.60, 0.0)]
pipes = [cyl_between(a, b, 0.024, M_PVC, "Pipe") for a, b in zip(pipe_pts, pipe_pts[1:])]
bpy.ops.object.select_all(action="DESELECT")
for o in pipes:
    o.select_set(True)
bpy.context.view_layer.objects.active = pipes[0]
bpy.ops.object.join()
pipes[0].name = "Pipe"

# ---------------- export ----------------
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "tampa.blend"))
bpy.ops.export_scene.gltf(filepath=str(OUT / "tampa.glb"), export_format="GLB", export_apply=True,
                          export_yup=True, export_materials="EXPORT")
print("wrote", OUT / "tampa.glb")
