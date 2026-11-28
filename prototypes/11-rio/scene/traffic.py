"""Prototype 11 ("Rio"), world part: cars along the streets and street lamps."""
from scene.common import *  # noqa: F401,F403
from scene.nodes import N, material  # noqa: F401


def build_traffic():
    """Cars as real boxes along the streets, with head and tail lights; street lamps as small warm lights."""
    V, F, MI = [], [], []
    lamps = []
    nv = 0
    box = np.array([(-2.1, -0.9, 0.25), (2.1, -0.9, 0.25), (2.1, 0.9, 0.25), (-2.1, 0.9, 0.25),
                    (-2.0, -0.85, 1.45), (1.6, -0.85, 1.45), (1.6, 0.85, 1.45), (-2.0, 0.85, 1.45)])
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7)]   # last two: front, back
    busy = {"motorway": 0.9, "trunk": 0.9, "primary": 0.8, "secondary": 0.6, "tertiary": 0.45, "residential": 0.16}
    for r in osm()["roads"]:
        k = r["k"].replace("_link", "")
        if k not in busy or r["tn"] or len(r["p"]) < 2:
            continue
        p = np.array(r["p"])
        seg = np.hypot(*(p[1:] - p[:-1]).T)
        total = seg.sum()
        if total < 20:
            continue
        cum = np.concatenate([[0], np.cumsum(seg)])
        lane = 1.7 if k == "residential" else 3.4
        d = rng.uniform(5, 40)
        while d < total:
            s = min(np.searchsorted(cum, d) - 1, len(seg) - 1)
            t = (d - cum[s]) / max(seg[s], 1e-6)
            dirv = (p[s + 1] - p[s]) / max(seg[s], 1e-6)
            c = p[s] + (p[s + 1] - p[s]) * t
            if rng.random() < busy[k]:
                side = 1 if rng.random() < 0.5 else -1
                f = dirv * side
                nrm = np.array([f[1], -f[0]])
                cc = c + nrm * lane * 0.5
                z = float(zat(cc[0], cc[1]))
                rot = np.array([[f[0], -f[1]], [f[1], f[0]]])
                xy = box[:, :2] @ rot.T + cc
                V.append(np.column_stack([xy, box[:, 2] + z + 0.15]))
                for qi, q in enumerate(quads):
                    F += [nv + a for a in q]
                    MI.append(1 if qi == 4 else 2 if qi == 5 else 0)
                nv += 8
            if rng.random() < 0.5:
                nrm = np.array([dirv[1], -dirv[0]]) * (lane + 2.2) * (1 if rng.random() < 0.5 else -1)
                lamps.append((c[0] + nrm[0], c[1] + nrm[1], float(zat(c[0], c[1])) + 8.5))
            d += rng.uniform(16, 46) / busy[k] ** 0.5
    me = mesh_from("Cars", np.vstack(V), F, np.full(len(MI), 4))
    o = obj("Cars", me, C_CITY)
    m0, g, fin = material("CarBody")
    geo = g.new("ShaderNodeNewGeometry")
    cid = g.white(g.vmath("SNAP", geo.outputs["Position"], (6.0, 6.0, 50.0)))
    col = g.ramp(cid, [(0.0, (0.02, 0.02, 0.02)), (0.3, (0.5, 0.5, 0.52)), (0.55, (0.8, 0.8, 0.8)), (0.8, (0.35, 0.03, 0.03)), (0.9, (0.9, 0.6, 0.05))], "CONSTANT")
    fin(g.bsdf(**{"Base Color": col, "Roughness": 0.25, "Metallic": 0.6}))
    for name, col, st in (("HeadLight", (1.0, 0.92, 0.75), 30.0), ("TailLight", (1.0, 0.03, 0.01), 14.0)):
        mm, g, fin = material(name, haze=0)
        e = g.new("ShaderNodeEmission")
        e.inputs[0].default_value, e.inputs[1].default_value = (*col, 1), st
        fin(e.outputs[0])
    for mm in ("CarBody", "HeadLight", "TailLight"):
        me.materials.append(bpy.data.materials[mm])
    me.polygons.foreach_set("material_index", np.asarray(MI, np.int32))
    # street lamps: a small glowing octahedron each
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.55)
    lm = bpy.data.meshes.new("Lamp")
    bm.to_mesh(lm)
    bm.free()
    mm, g, fin = material("LampGlow", haze=0)
    e = g.new("ShaderNodeEmission")
    e.inputs[0].default_value, e.inputs[1].default_value = (1.0, 0.50, 0.16, 1), 14.0
    fin(e.outputs[0])
    instancer("StreetLamps", lamps, obj("Lamp", lm, C_CITY, mm), C_CITY)
    print("cars:", nv // 8, "lamps:", len(lamps), flush=True)
