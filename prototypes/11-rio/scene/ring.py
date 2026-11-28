"""Prototype 11 ("Rio"), world part: the 500 m ring round the roof and the beam that marks it.

A low curtain of light that follows the ground. Its material has a value node named "Progress" (0 to 1: how much
of the circle is drawn); shots/ring.py animates it. The collection "Ring" is hidden in every other shot.
"""
from scene.common import *  # noqa: F401,F403
from scene.nodes import N, material  # noqa: F401

RADIUS = 500.0


def build_ring():
    H = Vector(scene["hero"])
    n = 720
    ang = np.linspace(0, 2 * math.pi, n + 1)
    rx, ry = H.x + RADIUS * np.cos(ang + 0.5 * math.pi), H.y + RADIUS * np.sin(ang + 0.5 * math.pi)
    rz = np.array([float(np.max(zat(rx[k] + np.array([-8, 0, 8, 0]), ry[k] + np.array([0, -8, 0, 8])))) for k in range(n + 1)])
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    prev = None
    for k in range(n + 1):
        cur = (bm.verts.new((rx[k], ry[k], rz[k] - 3)), bm.verts.new((rx[k], ry[k], rz[k] + 70)))
        if prev:
            f = bm.faces.new((prev[0], cur[0], cur[1], prev[1]))
            for lp, (u, v) in zip(f.loops, (((k - 1) / n, 0), (k / n, 0), (k / n, 1), ((k - 1) / n, 1))):
                lp[uv].uv = (u, v)
        prev = cur
    me = bpy.data.meshes.new("Ring")
    bm.to_mesh(me)
    bm.free()
    m, g, fin = material("RingLight", haze=0)
    u, v, _ = g.sep(g.new("ShaderNodeUVMap", uv_map="UVMap").outputs[0])
    prog = g.new("ShaderNodeValue")
    prog.name = "Progress"
    shown = g.math("LESS_THAN", u, prog.outputs[0])
    fall = g.math("POWER", g.math("SUBTRACT", 1.0, v), 5.0)
    line = g.math("GREATER_THAN", fall, 0.55)
    head = g.math("POWER", g.smooth(g.math("SUBTRACT", prog.outputs[0], u), 0.06, 0.0), 2.0)
    alpha = g.math("MULTIPLY", shown, g.math("ADD", g.math("MULTIPLY", fall, 0.5), g.math("MULTIPLY", line, 0.5)), clamp=True)
    em = g.new("ShaderNodeEmission")
    em.inputs[0].default_value = (0.05, 0.85, 0.80, 1)
    g.put(em.inputs[1], g.math("ADD", 5.0, g.math("MULTIPLY", head, 40.0)))
    tr = g.new("ShaderNodeBsdfTransparent")
    mx = g.new("ShaderNodeMixShader")
    g.put(mx.inputs[0], alpha)
    g.links.new(tr.outputs[0], mx.inputs[1])
    g.links.new(em.outputs[0], mx.inputs[2])
    fin(mx.outputs[0])
    try:
        m.surface_render_method = "BLENDED"
        m.use_backface_culling = False
    except Exception:  # noqa: BLE001
        pass
    ring = bpy.data.objects.new("Ring", me)
    C_RING.objects.link(ring)
    me.materials.append(m)
    ring.visible_shadow = False
    # where she was born: a thin beam on the roof
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, segments=10, radius1=1.6, radius2=0.2, depth=260, matrix=Matrix.Translation((H.x, H.y, H.z + 130)))
    bme = bpy.data.meshes.new("Beam")
    bm.to_mesh(bme)
    bm.free()
    bmat, g, fin = material("BeamLight", haze=0)
    em = g.new("ShaderNodeEmission")
    em.inputs[0].default_value, em.inputs[1].default_value = (0.05, 0.85, 0.80, 1), 9.0
    fin(em.outputs[0])
    beam = bpy.data.objects.new("Beam", bme)
    C_RING.objects.link(beam)
    bme.materials.append(bmat)
    beam.visible_shadow = False
    beam.scale = (1, 1, 0)
