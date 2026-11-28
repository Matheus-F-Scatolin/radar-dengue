"""Prototype 11 ("Rio"), world part: the statue on Corcovado, the Sugarloaf cable car, boats moored in the cove."""
from scene.common import *  # noqa: F401,F403
from scene.nodes import N, material  # noqa: F401


def loft(bm, rings):
    """Join rings of vertices (same count each) with quads; close both ends."""
    prev = None
    for ring in rings:
        cur = [bm.verts.new(p) for p in ring]
        if prev:
            n = len(cur)
            for k in range(n):
                bm.faces.new((prev[k], prev[(k + 1) % n], cur[(k + 1) % n], cur[k]))
        else:
            bm.faces.new(cur[::-1])
        prev = cur
    bm.faces.new(prev)


def build_christ():
    """Cristo Redentor to scale: 30 m on an 8 m pedestal, 28 m from hand to hand. Faces +X before it is turned."""
    c = place("christ")
    bm = bmesh.new()
    seg = 20
    ang = [2 * math.pi * k / seg for k in range(seg)]
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0, 0, 0.6)) @ Matrix.Diagonal((8.5, 8.5, 1.2, 1)))
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0, 0, 4.4)) @ Matrix.Diagonal((5.2, 5.2, 7.2, 1)))
    body = [(8.0, 2.7, 3.2, 0.0), (11.0, 2.4, 2.9, 0.0), (16.0, 2.1, 2.6, 0.05), (22.0, 1.95, 2.6, 0.1), (26.5, 2.0, 3.0, 0.15),
            (29.5, 2.0, 3.5, 0.2), (31.4, 1.7, 3.3, 0.25), (32.3, 0.9, 1.2, 0.35), (33.2, 0.72, 0.78, 0.45)]
    loft(bm, [[(x0 + rx * math.cos(a), ry * math.sin(a), z) for a in ang] for z, rx, ry, x0 in body])
    # folds of the robe: a slight ripple round the lower body
    for v in bm.verts:
        if 8.5 < v.co.z < 26:
            a = math.atan2(v.co.y, v.co.x)
            fold = 1 + 0.09 * math.sin(a * 7 + v.co.z * 0.12) * min(1.0, (26 - v.co.z) / 6)
            v.co.x *= fold
            v.co.y *= fold
    bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=12, radius=1.0,
                              matrix=Matrix.Translation((0.8, 0, 34.9)) @ Matrix.Rotation(math.radians(14), 4, "Y") @ Matrix.Diagonal((1.15, 1.0, 1.45, 1)))
    # hair to the shoulders and a beard: two more forms round the head
    bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=10, radius=1.0, matrix=Matrix.Translation((0.25, 0, 34.5)) @ Matrix.Diagonal((1.25, 1.3, 1.9, 1)))
    bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=1.0, matrix=Matrix.Translation((1.45, 0, 33.7)) @ Matrix.Diagonal((0.55, 0.6, 0.8, 1)))
    for s in (-1, 1):
        # y along the arm, half depth, half height above and below the arm's line: the sleeve hangs towards the wrist
        arm = [(2.2, 1.5, 1.4, 1.9), (5.0, 1.3, 1.15, 2.3), (8.0, 1.2, 1.0, 3.0), (10.6, 1.15, 0.9, 3.6), (11.8, 1.0, 0.75, 3.0),
               (12.1, 0.45, 0.4, 0.45), (13.3, 0.5, 0.22, 0.25), (14.0, 0.3, 0.12, 0.14)]
        rings = []
        for y, rx, up, down in arm:
            zc = 30.6 + 0.035 * y
            rings.append([(0.25 + rx * math.cos(a), s * y, zc + (up if math.sin(a) > 0 else down) * math.sin(a)) for a in (ang if s > 0 else ang[::-1])])
        loft(bm, rings)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = f.calc_center_median().z > 8.1
    me = bpy.data.meshes.new("Christ")
    bm.to_mesh(me)
    bm.free()
    m, g, fin = material("Soapstone", haze=20000.0)
    pos = g.new("ShaderNodeNewGeometry").outputs["Position"]
    stone = g.mix(1.0, g.tex("painted_plaster_wall", pos, 1 / 3.0, box=True), (0.78, 0.80, 0.72), "MULTIPLY")
    tess = g.new("ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE")                 # the soapstone mosaic
    g.links.new(pos, tess.inputs["Vector"])
    tess.inputs["Scale"].default_value = 9.0
    stone = g.mix(g.math("MULTIPLY", g.smooth(tess.outputs["Distance"], 0.03, 0.0), 0.5), stone, (0.10, 0.10, 0.09))
    stain = g.noise(g.vmath("MULTIPLY", pos, (0.5, 0.5, 0.06)), 1.0, 4.0, 0.65)
    stone = g.mix(g.math("MULTIPLY", g.smooth(stain, 0.5, 0.75), 0.45), stone, (0.16, 0.15, 0.13))
    fin(g.bsdf(**{"Base Color": stone, "Roughness": 0.7, "Normal": g.bump(g.lum(stone), 0.6, 0.05),
                  "Emission Color": (1.0, 0.86, 0.66, 1), "Emission Strength": 0.07}))       # the floodlights come on at dusk
    o = obj("Christ", me, C_WORLD, m)
    o.location = (c.x, c.y, c.z - 1.0)
    o.rotation_euler = (0, 0, math.radians(-12))     # faces east-south-east, towards the mouth of the bay
    scene["christ"] = [c.x, c.y, c.z + 29.0]         # about the height of the arms
    print("christ at", round(c.x), round(c.y), round(c.z), flush=True)


def build_cable():
    m, g, fin = material("Steel")
    fin(g.bsdf(**{"Base Color": (0.05, 0.05, 0.05), "Roughness": 0.4, "Metallic": 0.8}))
    cab_m, g, fin = material("Cabin")
    cz = g.sep(g.new("ShaderNodeTexCoord").outputs["Object"])[2]
    glass = g.step(cz, -0.55, 0.95)                                        # a band of dark glass round a pale body
    fin(g.bsdf(**{"Base Color": g.mix(glass, (0.55, 0.56, 0.58), (0.01, 0.012, 0.016)), "Roughness": g.mix(glass, (0.4,) * 3, (0.06,) * 3),
                  "Metallic": 0.3, "Emission Color": (1.0, 0.75, 0.45, 1), "Emission Strength": g.math("MULTIPLY", glass, 0.35)}))
    spans = []
    for i, a in enumerate(l for l in osm()["aerial"] if l["k"] in ("cable_car", "gondola")):
        p = np.array(a["p"])
        if len(p) < 2:
            continue
        ends = np.array([p[0], p[-1]])
        z = zat(ends[:, 0], ends[:, 1]) + 7.0
        spans += [float(ends[0][0]), float(ends[0][1]), float(z[0]), float(ends[1][0]), float(ends[1][1]), float(z[1])]
        cu = bpy.data.curves.new(f"Cable{i}", "CURVE")
        cu.dimensions = "3D"
        cu.bevel_depth = 0.12
        sp = cu.splines.new("POLY")
        n = 24
        sp.points.add(n - 1)
        for k in range(n):
            t = k / (n - 1)
            q = ends[0] * (1 - t) + ends[1] * t
            sag = -18.0 * 4 * t * (1 - t)
            sp.points[k].co = (q[0], q[1], z[0] * (1 - t) + z[1] * t + sag, 1)
        o = bpy.data.objects.new(f"Cable{i}", cu)
        C_WORLD.objects.link(o)
        cu.materials.append(m)
        t = 0.42
        q = ends[0] * (1 - t) + ends[1] * t
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((7.5, 3.6, 3.2, 1)))
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=0.7, segments=4, affect="EDGES")
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0, 0, 2.6)) @ Matrix.Diagonal((0.35, 0.35, 2.4, 1)))    # the hanger
        cm = bpy.data.meshes.new(f"Cabin{i}")
        bm.to_mesh(cm)
        bm.free()
        c = obj(f"Cabin{i}", cm, C_WORLD, cab_m)
        d = ends[1] - ends[0]
        c.location = (q[0], q[1], z[0] * (1 - t) + z[1] * t - 18.0 * 4 * t * (1 - t) - 3.0)
        c.rotation_euler = (0, 0, math.atan2(d[1], d[0]))
    scene["cables"] = spans      # six numbers a span: x, y, z of each end; the shots fly along them


def build_boats(n=70):
    """Sailing boats at their moorings in Botafogo cove, bows into the same wind."""
    c = place("cove")
    V, F, C, MI = [], [], [], []
    nv = 0
    hull = np.array([(-4.2, 0, 0.9), (-3.6, -1.3, 0.9), (0.5, -1.6, 0.85), (4.6, 0, 1.1), (0.5, 1.6, 0.85), (-3.6, 1.3, 0.9),
                     (-3.4, 0, -0.3), (-2.8, -0.7, -0.4), (0.5, -0.9, -0.5), (3.6, 0, -0.2), (0.5, 0.9, -0.5), (-2.8, 0.7, -0.4)])
    faces = [(0, 1, 2, 3, 4, 5)] + [(k, (k + 1) % 6, 6 + (k + 1) % 6, 6 + k) for k in range(6)]
    cabin = np.array([(-1.8, -0.8, 0.9), (1.2, -0.8, 0.9), (1.2, 0.8, 0.9), (-1.8, 0.8, 0.9), (-1.5, -0.65, 1.55), (0.8, -0.65, 1.45), (0.8, 0.65, 1.45), (-1.5, 0.65, 1.55)])
    cfaces = [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    mast = np.array([(0.9, -0.06, 0.9), (1.02, -0.06, 0.9), (1.02, 0.06, 0.9), (0.9, 0.06, 0.9), (0.93, -0.03, 11.5), (0.99, -0.03, 11.5), (0.99, 0.03, 11.5), (0.93, 0.03, 11.5)])
    placed = []
    tries = 0
    while len(placed) < n and tries < 4000:
        tries += 1
        r, a = 620 * math.sqrt(rng.random()), rng.random() * 2 * math.pi
        x, y = c.x + r * math.cos(a), c.y + r * math.sin(a)
        if max(float(zat(x + dx, y + dy)) for dx in (-40, 0, 40) for dy in (-40, 0, 40)) > -1.0:
            continue
        if any(math.hypot(x - px, y - py) < 26 for px, py in placed):
            continue
        placed.append((x, y))
        yaw = math.radians(250) + rng.normal(0, 0.18)
        sc = rng.uniform(0.8, 1.35)
        ca, sa = math.cos(yaw), math.sin(yaw)
        for part, fs, mi in ((hull, faces, 0), (cabin, cfaces, 0), (mast, cfaces, 1)):
            p = part * sc
            V.append(np.column_stack([p[:, 0] * ca - p[:, 1] * sa + x, p[:, 0] * sa + p[:, 1] * ca + y, p[:, 2] + 0.05]))
            for f in fs:
                F += [nv + k for k in f]
                C.append(len(f))
                MI.append(mi)
            nv += len(p)
    me = mesh_from("Boats", np.vstack(V), F, C)
    white, g, fin = material("BoatHull")
    fin(g.bsdf(**{"Base Color": (0.78, 0.76, 0.72), "Roughness": 0.25, "Coat Weight": 0.3}))
    alu, g, fin = material("BoatMast")
    fin(g.bsdf(**{"Base Color": (0.55, 0.55, 0.55), "Roughness": 0.35, "Metallic": 0.9}))
    o = obj("Boats", me, C_WORLD, white)
    me.materials.append(alu)
    me.polygons.foreach_set("material_index", np.asarray(MI, np.int32))
    print("boats:", len(placed), flush=True)
