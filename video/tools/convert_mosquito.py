"""Blender (headless) converts prototypes/7-tampa/mosquito.glb (Draco) to a flat binary the film engine reads.

  /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python video/tools/convert_mosquito.py -- OUT.bin

Layout (little endian): 'MOSQ', u32 object count; per object: char name[16], u32 nv, u32 nt, float pivot[3],
float axis[3], then nv * (pos[3], normal[3], mark) floats, then nt * 3 u32 indices.
Coordinates are Blender's (Z up, head towards +X, 1 unit = head to abdomen tip), relative to the Mosquito empty.
Model: "Aedes aegypti - Adult female - CT Scan", etainproject, CC BY 4.0.
"""
import struct
import sys
from pathlib import Path

import bpy
from mathutils import Vector

out = Path(sys.argv[sys.argv.index("--") + 1])
src = Path(__file__).resolve().parents[2] / "prototypes" / "7-tampa" / "mosquito.glb"
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(src))
root = bpy.data.objects["Mosquito"]
inv = root.matrix_world.inverted()
blob = bytearray()
names = ["MosqBody", "WingL", "WingR", "LegHindL", "LegHindR"]
blob += b"MOSQ" + struct.pack("<I", len(names))
for name in names:
    o = bpy.data.objects[name]
    me = o.data
    me.calc_loop_triangles()
    m = inv @ o.matrix_world
    nm = m.to_3x3().inverted().transposed()
    attr = me.attributes.get("_MARK") or me.attributes.get("_mark")
    mark = [0.0] * len(me.vertices)
    if attr is not None:
        if attr.domain == "POINT":
            mark = [d.value for d in attr.data]
        else:
            for l in me.loops:
                mark[l.vertex_index] = attr.data[l.index].value
    # smooth normals per vertex (the glTF import may split by loop; use the vertex normal)
    piv = m @ Vector((0, 0, 0))
    ax = o.get("liftAxis", [0.0, 0.0, 0.0])
    print(name, len(me.vertices), len(me.loop_triangles), tuple(round(v, 3) for v in piv), list(ax), "mark" if attr else "no mark",
          [a.name for a in me.attributes])
    blob += struct.pack("<16sII3f3f", name.encode(), len(me.vertices), len(me.loop_triangles), *piv, *[float(a) for a in ax])
    for v, mk in zip(me.vertices, mark):
        p = m @ v.co
        n = (nm @ v.normal).normalized()
        blob += struct.pack("<7f", p.x, p.y, p.z, n.x, n.y, n.z, mk)
    for t in me.loop_triangles:
        blob += struct.pack("<3I", *t.vertices)
out.parent.mkdir(parents=True, exist_ok=True)
out.write_bytes(blob)
print("wrote", out, len(blob))
