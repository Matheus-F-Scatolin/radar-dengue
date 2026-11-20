"""Blender script for prototype 7: turns the ETAIN micro-CT scan of a female Aedes aegypti into mosquito.glb.

Source (CC BY 4.0, credit on the page): "Aedes aegypti - Adult female - CT Scan" by etainproject,
https://sketchfab.com/3d-models/aedes-aegypti-adult-female-ct-scan-23e2e8fc30ea43599dd1711f541394bf
Download it from Sketchfab as glTF and unzip it into prototypes/7-tampa/source/ct/ (gitignored).

Run headless (Blender 4.2+; developed on 5.2):
  /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup \
      --python prototypes/7-tampa/build_mosquito.py [-- --preview]

What it does:
- Splits the one connected scan mesh into body, two wings and two hind legs. Wings are the thin membrane
  (local thickness under 0.045 scan units) above the abdomen; hind legs are flooded from the knee.
- Finds each leg's ankle and knee from bends along its centre line (geodesic distance from the foot).
- Bakes `_mark`, a per-vertex signed distance to the white scale pattern (0.5 is the edge). app.js
  thresholds it per pixel, so bands and the scutum lyre stay sharp. Edges that cross the pattern are split
  (REFINE passes) so the edge follows the curve instead of the scan's triangles.
  The scan's own texture is a generic tiling grunge, not the insect's colour, so it is dropped.
- Normalises to the old procedural model's contract: head towards +X, body (head to abdomen tip) 1 unit,
  feet 0.34 below the origin. Objects: Mosquito (empty), MosqBody, WingL, WingR, LegHindL, LegHindR.
  Wing and leg origins sit on their joints; each hind leg carries `liftAxis` (three.js axes) in extras.
- Exports with Draco compression (about 430 kB); app.js loads it with three's DRACOLoader.
"""
import heapq
import math
import sys
from collections import deque
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
SRC = HERE / "source" / "ct" / "scene.gltf"
PREVIEW = "--preview" in sys.argv

# ---------------------------------------------------------------- load
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(SRC))
src = [o for o in bpy.context.scene.objects if o.type == "MESH"][0]
src.data.transform(src.matrix_world)
me = src.data
co = [v.co.copy() for v in me.vertices]
nrm = [v.normal.copy() for v in me.vertices]
NV = len(co)
adj = [[] for _ in range(NV)]
for e in me.edges:
    a, b = e.vertices
    adj[a].append(b)
    adj[b].append(a)

# scan frame: head towards -X, Z up, feet near Z = -0.1, midline near Y = 0.08
bvh = BVHTree.FromPolygons(co, [tuple(p.vertices) for p in me.polygons])
thick = []
for i in range(NV):
    hit = bvh.ray_cast(co[i] - nrm[i] * 1e-4, -nrm[i], 2.0)
    thick.append(hit[3] if hit[0] is not None else 2.0)


def components(idx):
    s, seen, out = set(idx), set(), []
    for i in idx:
        if i in seen:
            continue
        q, c = deque([i]), []
        seen.add(i)
        while q:
            x = q.popleft()
            c.append(x)
            for y in adj[x]:
                if y in s and y not in seen:
                    seen.add(y)
                    q.append(y)
        out.append(c)
    return sorted(out, key=len, reverse=True)


def dijkstra(sources, limit=1e9):
    dist = {s: 0.0 for s in sources}
    h = [(0.0, s) for s in sources]
    while h:
        d, x = heapq.heappop(h)
        if d > dist.get(x, 1e18) or d > limit:
            continue
        for y in adj[x]:
            nd = d + (co[x] - co[y]).length
            if nd < dist.get(y, 1e18):
                dist[y] = nd
                heapq.heappush(h, (nd, y))
    return dist


def mean(ids):
    return sum((co[i] for i in ids), Vector()) / max(1, len(ids))


# ---------------------------------------------------------------- wings
cand = [i for i in range(NV) if thick[i] < 0.045 and co[i].x > 0.2 and co[i].z > 2.75]
wing_sets = [set(c) for c in components(cand) if len(c) > 200]
assert len(wing_sets) == 2, f"expected two wings, got {len(wing_sets)}"
# take in the veins and folds (thicker, still thin), growing both wings at once so neither claims the other
owner = {i: k for k, ws in enumerate(wing_sets) for i in ws}
q = deque(owner)
while q:
    x = q.popleft()
    for y in adj[x]:
        if y not in owner and thick[y] < 0.1 and co[y].x > 0.25 and co[y].z > 2.7:
            owner[y] = owner[x]
            wing_sets[owner[x]].add(y)
            q.append(y)
wing_v = set().union(*wing_sets)

# ---------------------------------------------------------------- legs: feet, ankles, knees
c0 = min(range(NV), key=lambda i: (co[i] - Vector((-0.2, 0.08, 2.5))).length)
dc = dijkstra([c0])
tips, banned = [], set()
while len(tips) < 6:
    t = max((i for i in dc if i not in banned), key=lambda i: dc[i])
    tips.append(t)
    banned |= set(dijkstra([t], limit=2.5))
legs = []
for t in tips:
    dt = dijkstra([t], limit=7.2)
    step, bins = 0.06, {}
    for i, d in dt.items():
        bins.setdefault(int(d / step), []).append(i)
    ks = sorted(bins)
    cen = [mean(bins[k]) for k in ks]
    rad = [sum((co[i] - c).length for i in bins[k]) / len(bins[k]) for k, c in zip(ks, cen)]
    rad = [sum(rad[max(0, j - 1):j + 2]) / len(rad[max(0, j - 1):j + 2]) for j in range(len(rad))]
    W = 5
    bend = [0.0] * len(ks)
    for j in range(W, len(ks) - W):
        a, b = cen[j] - cen[j - W], cen[j + W] - cen[j]
        if a.length > 0 and b.length > 0:
            bend[j] = math.degrees(a.angle(b))
    dk = [(k + 0.5) * step for k in ks]
    # knee: the first sharp bend past 2.4 units from the foot; ankle: the thickest joint below the knee
    j = next(j for j in range(len(ks)) if dk[j] > 2.4 and bend[j] > 55)
    while j + 1 < len(ks) and bend[j + 1] >= bend[j]:
        j += 1
    knee = dk[j]
    ankle = dk[max((j for j in range(len(ks)) if 0.6 < dk[j] < knee - 1.0), key=lambda j: rad[j])]
    x = co[t].x
    kind = "hind" if x > 2.0 else "fore" if x < -2.0 else "mid"
    legs.append(dict(tip=t, dist=dt, ankle=ankle, knee=knee, kind=kind, side=1 if co[t].y > 0.08 else -1,
                     cen=dict(zip(ks, cen)), step=step))
    print(f"leg {kind:4s} side {legs[-1]['side']:+d} ankle {ankle:.2f} knee {knee:.2f}")

# hind legs: everything within knee + 1.65 of the foot (the femur, cut just before the hip bend);
# the pivot is the centre of the cut ring
hind = {}
for L in legs:
    if L["kind"] != "hind":
        continue
    dt, cut = L["dist"], L["knee"] + 1.65
    s = set(i for i, d in dt.items() if d < cut and i not in wing_v)
    s = set(next(c for c in components(list(s)) if L["tip"] in c))
    L["set"], L["pivot"] = s, mean([i for i in s if dt[i] > cut - 0.12])
    print(f"hind leg {L['side']:+d}: {len(s)} verts, pivot {tuple(round(v, 2) for v in L['pivot'])}")
    hind[L["side"]] = L

# ---------------------------------------------------------------- the white pattern
# sd_at() gives a signed distance in scan units (positive on white scales) for any point of the surface,
# so it can be evaluated again on the vertices that refine() adds along the edges of the pattern.
# Inputs: scan position p, smooth normal n, body (1 off the legs and wings), local thickness th, and
# ld, the geodesic distance from each leg's foot (LD_FAR where that leg's flood did not reach).
LD_FAR = 1000.0


def band(s, a, b):
    return min(s - a, b - s)


def line_sd(q, pts, hw):
    """Signed distance from q to a polyline of (x, y, width factor) in the scan's xy plane."""
    best = -1e9
    for (ax, ay, aw), (bx, by, bw) in zip(pts, pts[1:]):
        a, b = Vector((ax, ay)), Vector((bx, by))
        ab = b - a
        t = max(0.0, min(1.0, (q - a).dot(ab) / ab.length_squared))
        best = max(best, (aw + (bw - aw) * t) * hw - (q - (a + ab * t)).length)
    return best


def wobble(p, k):
    """Low-frequency unevenness for patch edges, so scale patches do not read as stamped circles."""
    return 0.010 * math.sin(23 * p.x + 7 * p.z + k) * math.sin(19 * p.z - 11 * p.y + 2 * k)


# legs: tarsomere lengths as fractions of the tarsus, and the white basal band of each (fraction of its
# length). Aedes aegypti: hind tarsomeres 1-4 with basal white bands, 5 all white; fore and mid legs
# banded on 1-2 only.
TARSI = {
    "hind": ([0.40, 0.25, 0.17, 0.09, 0.09], [0.32, 0.40, 0.45, 0.55, 1.0]),
    "mid": ([0.45, 0.22, 0.14, 0.10, 0.09], [0.28, 0.32, 0.0, 0.0, 0.0]),
    "fore": ([0.45, 0.22, 0.14, 0.10, 0.09], [0.28, 0.32, 0.0, 0.0, 0.0]),
}
for L in legs:
    K, cm, st = L["knee"], L["cen"], L["step"]
    ck = cm[int(K / st)]
    L["out"] = (ck - (cm[int((K - 0.4) / st)] + cm[int((K + 0.4) / st)]) / 2).normalized()  # knee's convex side
    fem = (cm[int((K + 1.2) / st)] - cm[int((K + 0.3) / st)]).normalized()
    ant = Vector((-1, 0, 0))                                        # the head side
    L["ant"] = (ant - fem * ant.dot(fem)).normalized()


def leg_sd(L, d, p):
    best = -1.0
    fr, wb = TARSI[L["kind"]]
    T, K, cm, st = L["ankle"], L["knee"], L["cen"], L["step"]
    s, a = T - d, 0.0                               # s: 0 at the ankle, T at the tip of the foot
    for f, w in zip(fr, wb):
        if w > 0:
            best = max(best, band(s, a * T, (a + f * w) * T))
        a += f
    f = d / st - 0.5                                # leg centre line, interpolated between distance bins
    c0, c1 = cm.get(math.floor(f)), cm.get(math.floor(f) + 1)
    c = c0.lerp(c1, f - math.floor(f)) if c0 and c1 else c0 or c1
    if c is not None:
        r = p - c
        rl = r.length or 1e-6
        if K - 0.1 < d < K + 0.25:                  # knee spot: apex of the femur, convex side only
            best = max(best, min(band(d, K - 0.02, K + 0.13), (r.dot(L["out"]) / rl + 0.15) * rl))
        if L["kind"] == "mid" and K + 0.2 < d < K + 1.65:   # mid femur: white stripe down its front
            best = max(best, min(band(d, K + 0.25, K + 1.6), (r.dot(L["ant"]) / rl - 0.8) * rl))
    return best


# scutum: the lyre. Scan frame, top view: anterior margin x -0.72, scutellum x 0.36, midline y 0.08,
# half width 0.44. Two curved lateral arms "( )" over the front two thirds that run on as thin
# dorsocentral lines, and two narrow median lines close together.
X0, X1, YC, HW = -0.72, 0.36, 0.08, 0.44
ARM = [(0.04, 0.30, 0.9), (0.10, 0.52, 1.2), (0.20, 0.66, 1.3), (0.32, 0.70, 1.2), (0.44, 0.63, 1.0),
       (0.54, 0.50, 0.8), (0.64, 0.42, 0.65), (0.80, 0.40, 0.6), (0.94, 0.40, 0.5)]
MED = [(0.03, 0.07, 0.45), (0.40, 0.07, 0.45), (0.70, 0.07, 0.4), (0.82, 0.07, 0.2)]
LYRE = [[(X0 + u * (X1 - X0), YC + g * v * HW, w) for u, v, w in line] for g in (1, -1) for line in (ARM, MED)]

# thorax sides: silvery patches on the pleura (scan x, z centre, long and short radii, tilt in degrees)
PLEURA = [(-0.62, 2.78, 0.09, 0.05, 70), (-0.40, 2.86, 0.11, 0.04, 10), (-0.30, 2.55, 0.12, 0.06, -25),
          (0.00, 2.83, 0.08, 0.05, 35), (0.05, 2.50, 0.10, 0.05, 80), (0.27, 2.62, 0.07, 0.045, 60)]


def ellipse_sd(a, b, ra, rb, deg):
    c, s_ = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return (1 - math.hypot((a * c + b * s_) / ra, (b * c - a * s_) / rb)) * rb

# head: two clypeal patches and a median stripe over the vertex (head midline y -0.04)
YH = -0.04
CLYPEUS = [(YH - 0.06, 2.45, 0.035, 0.04), (YH + 0.06, 2.45, 0.035, 0.04)]

# abdomen: tergites dark with basolateral silvery patches joined by a narrow basal band on top (the pale
# sternites are left out: never seen from the camera, and their edges showed as notches from the side).
# A cross-section frame (centre and half axes) every 0.08 along x.
SEGS = [0.62, 1.02, 1.42, 1.80, 2.18, 2.54, 2.88, 3.12]  # bases of tergites II..VIII (scan x)
legish = set()
for L in legs:
    legish |= {i for i, d in L["dist"].items() if d < L["knee"] + 1.65}
body_only = [i not in wing_v and i not in legish for i in range(NV)]
ab_bins = {}
for i in range(NV):
    if body_only[i] and co[i].x > 0.45 and thick[i] > 0.05:
        ab_bins.setdefault(int(co[i].x / 0.08), []).append(i)
ab_frame = {}
for k, ids in ab_bins.items():
    ys = sorted(co[i].y for i in ids)
    zs = sorted(co[i].z for i in ids)
    lo, hi, n = int(len(ids) * 0.1), int(len(ids) * 0.9) - 1, len(ids) // 2
    ab_frame[k] = (ys[n], zs[n], max(0.05, (ys[hi] - ys[lo]) / 2 * 1.2), max(0.05, (zs[hi] - zs[lo]) / 2 * 1.2))


def abd_frame(x):
    f = x / 0.08 - 0.5
    k = math.floor(f)
    a, b = ab_frame.get(k), ab_frame.get(k + 1)
    if a is None or b is None:
        return a or b
    t = f - k
    return tuple(u + (v - u) * t for u, v in zip(a, b))


def sd_at(p, n, body, th, ld):
    best = -1.0
    for L, d in zip(legs, ld):
        if d < L["knee"] + 1.7:
            best = max(best, leg_sd(L, d, p))
    if -1.45 < p.x < -1.18 and 2.2 < p.z < 2.48 and abs(p.y) < 0.25:        # palps: white tips
        best = max(best, band(p.x, -1.45, -1.22) if p.x < -1.22 else -0.02)
    if body < 0.5:
        return best
    if X0 - 0.06 < p.x < X1 + 0.18 and p.z > 2.8:                           # scutum and scutellum
        q = Vector((p.x, p.y))
        lyre = max(line_sd(q, pl, 0.03) for pl in LYRE)
        v = abs(p.y - YC) / HW                                              # prealar/supraalar margin
        u = (p.x - X0) / (X1 - X0)
        lyre = max(lyre, min((v - 0.88) * HW, band(u, 0.38, 0.8) * 0.3) + wobble(p, 1) * 0.5)
        best = max(best, min(lyre, (n.z - 0.2) * 0.25, (p.z - 2.86) * 0.5))
        if abs(p.y - YC) < 0.3:                                              # scutellum lobes
            best = max(best, min(band(p.x, X1 - 0.01, X1 + 0.14), (0.28 - abs(p.y - YC)), (n.z - 0.05) * 0.2,
                                 (p.z - 2.9) * 0.5))
    if -0.75 < p.x < 0.42 and 2.2 < p.z < 2.98:                             # pleura
        spot = max(ellipse_sd(p.x - cx, p.z - cz, ra, rb, deg) + 1.6 * wobble(p, k)
                   for k, (cx, cz, ra, rb, deg) in enumerate(PLEURA))
        best = max(best, min(spot, (abs(n.y) - 0.3) * 0.25))
    if -1.2 < p.x < -0.74 and p.z > 2.3:                                    # head
        stripe = min(0.035 - abs(p.y - YH), band(p.x, -1.04, -0.8), (n.z - 0.35) * 0.25)
        clyp = max((1 - math.hypot((p.y - cy) / ry, (p.z - cz) / rz)) * min(ry, rz)
                   for cy, cz, ry, rz in CLYPEUS)
        best = max(best, stripe, min(clyp, (-n.x - 0.3) * 0.25, (-1.02 - p.x) * 0.5))
    if p.x > 0.5 and th > 0.05:                                             # abdomen
        f = abd_frame(p.x)
        if f is not None:
            cy, cz, hy, hz = f
            phi = math.atan2((p.z - cz) / hz, (p.y - cy) / hy)              # +pi/2 dorsal, 0 and pi the flanks
            lat = min(abs(phi), math.pi - abs(phi))
            for k, (a, b) in enumerate(zip(SEGS, SEGS[1:])):
                if not a - 0.15 < p.x < b + 0.05:
                    continue
                L_ = b - a
                s = (p.x - a) / L_
                best = max(best, (1 - math.hypot((s - 0.1) / 0.26, (lat - 0.1) / 0.45)) * 0.07 + wobble(p, k) * 0.8)
                if k >= 1:
                    best = max(best, min(band(s, -0.04, 0.07) * L_, (phi - 0.3) * 0.08))
    return best


MARK_GAIN = 6.0


# ---------------------------------------------------------------- normalise and split
O = Vector((-0.2, 0.08, 0.0))
head_x, tail_x = -1.12, 3.27
S = 1.0 / (tail_x - head_x)
O.z = -0.1 + 0.34 / S
R = Matrix.Rotation(math.pi, 4, "Z")
M = R @ Matrix.Scale(S, 4) @ Matrix.Translation(-O)
fin = [M @ p for p in co]


def to_three(v):
    return [round(v.x, 5), round(v.z, 5), round(-v.y, 5)]


part_of = ["MosqBody"] * NV
names = {}
for k, ws in enumerate(wing_sets):
    hinge = mean([i for i in ws if co[i].x < 0.45])
    nm = "WingL" if (M @ hinge).y > 0 else "WingR"
    names[nm] = (ws, hinge)
for side, L in hind.items():
    nm = "LegHindL" if (M @ L["pivot"]).y > 0 else "LegHindR"
    names[nm] = (L["set"], L["pivot"])
for nm, (vs, _) in names.items():
    for i in vs:
        part_of[i] = nm

mat_body = bpy.data.materials.new("AedesBody")
mat_wing = bpy.data.materials.new("AedesWing")
root = bpy.data.objects.new("Mosquito", None)
bpy.context.scene.collection.objects.link(root)


def build(name, faces, origin, material, refine=0):
    """One part as its own mesh. With refine > 0, edges the pattern's edge crosses (or a thin line could
    hide between) are split that many times, so the white edges stay crisp after per-vertex interpolation."""
    bm = bmesh.new()
    lay = {k: bm.verts.layers.float.new(k) for k in ("sx", "sy", "sz", "nx", "ny", "nz", "body", "th")}
    lay_ld = [bm.verts.layers.float.new(f"ld{k}") for k in range(len(legs))]
    remap = {}
    for f in faces:
        for i in f:
            if i not in remap:
                v = bm.verts.new(fin[i] - origin)
                for k, val in zip(("sx", "sy", "sz", "nx", "ny", "nz"), (*co[i], *nrm[i])):
                    v[lay[k]] = val
                v[lay["body"]] = 1.0 if body_only[i] else 0.0
                v[lay["th"]] = thick[i]
                for L, ly in zip(legs, lay_ld):
                    v[ly] = L["dist"].get(i, LD_FAR)
                remap[i] = v
    for f in faces:
        try:
            bm.faces.new([remap[i] for i in f])
        except ValueError:
            pass

    def scan(v):
        return Vector((v[lay["sx"]], v[lay["sy"]], v[lay["sz"]]))

    sdv = {}

    def evaluate(vs):
        for v in vs:
            n = Vector((v[lay["nx"]], v[lay["ny"]], v[lay["nz"]]))
            sdv[v] = sd_at(scan(v), n.normalized() if n.length else n, v[lay["body"]], v[lay["th"]],
                           [v[ly] for ly in lay_ld])

    evaluate(bm.verts)
    for _ in range(refine):
        cut = []
        for e in bm.edges:
            a, b = e.verts
            ln = (scan(a) - scan(b)).length
            sa, sb = sdv[a], sdv[b]
            if ln > 0.006 and ((sa > 0) != (sb > 0) or (ln > 0.016 and max(sa, sb) > -0.35 * ln)):
                cut.append(e)
        if not cut:
            break
        old = set(bm.verts)
        bmesh.ops.subdivide_edges(bm, edges=cut, cuts=1, use_grid_fill=True, use_single_edge=True)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
        evaluate([v for v in bm.verts if v not in old])
    bm.verts.index_update()
    marks = [min(1.0, max(0.0, 0.5 + sdv[v] * MARK_GAIN)) for v in bm.verts]
    for f in bm.faces:
        f.smooth = True
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for k in list(lay) + [f"ld{k}" for k in range(len(legs))]:
        if k in mesh.attributes:
            mesh.attributes.remove(mesh.attributes[k])
    attr = mesh.attributes.new("_mark", "FLOAT", "POINT")
    attr.data.foreach_set("value", marks)
    mesh.materials.append(material)
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = root
    ob.location = origin
    return ob


groups = {}
for p in me.polygons:
    vs = tuple(p.vertices)
    votes = {}
    for i in vs:
        votes[part_of[i]] = votes.get(part_of[i], 0) + 1
    groups.setdefault(max(votes, key=votes.get), []).append(vs)

REFINE = 3
ob = build("MosqBody", groups["MosqBody"], Vector(), mat_body, REFINE)
print(f"MosqBody: {len(groups['MosqBody'])} faces, {len(ob.data.polygons)} after refining")
for nm, (vs, piv) in names.items():
    wing = nm.startswith("Wing")
    ob = build(nm, groups[nm], M @ piv, mat_wing if wing else mat_body, 0 if wing else REFINE)
    if nm.startswith("LegHind"):
        tip = next(L["tip"] for L in hind.values() if L["set"] is vs)
        d = (M @ co[tip]) - (M @ piv)
        d.z = 0
        axis = d.normalized().cross(Vector((0, 0, 1)))       # +angle lifts the foot
        ob["liftAxis"] = to_three(axis)
    print(f"{nm}: {len(ob.data.polygons)} faces, origin {to_three(M @ piv)}")
print(f"scale {S:.4f}; feet at {min(p.z for p in fin):.3f}, top {max(p.z for p in fin):.3f}")

bpy.data.objects.remove(src)
for o in list(bpy.context.scene.objects):
    if o.type == "EMPTY" and o is not root:
        bpy.data.objects.remove(o)

if PREVIEW:
    # white where _mark > 0.5, black elsewhere, wings tinted; orthographic side and top views
    for m in (mat_body, mat_wing):
        m.use_nodes = True
        nt = m.node_tree
        a = nt.nodes.new("ShaderNodeAttribute")
        a.attribute_name = "_mark"
        g = nt.nodes.new("ShaderNodeMath")
        g.operation = "GREATER_THAN"
        g.inputs[1].default_value = 0.5
        nt.links.new(a.outputs["Fac"], g.inputs[0])
        bsdf = nt.nodes["Principled BSDF"]
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs["A"].default_value = (0.03, 0.03, 0.03, 1) if m is mat_body else (0.3, 0.5, 0.9, 1)
        mix.inputs["B"].default_value = (0.95, 0.95, 0.95, 1)
        nt.links.new(g.outputs[0], mix.inputs["Factor"])
        nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.6
    scene = bpy.context.scene
    engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
    scene.render.resolution_x, scene.render.resolution_y = 1600, 1000
    w = bpy.data.worlds.new("w")
    scene.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.6, 0.65, 1)
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 3
    sun.rotation_euler = (0.6, 0.3, 0.8)
    scene.collection.objects.link(sun)
    cd = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cd)
    scene.collection.objects.link(cam)
    scene.camera = cam
    out = sys.argv[sys.argv.index("--preview") + 1]
    views = sys.argv[sys.argv.index("--preview") + 2:] or None
    # name, camera position, target, ortho scale (0 = perspective, 35 mm)
    for name, loc, tgt, sc in [("side", (0, -5, 0), (0, 0, 0), 2.2),
                               ("top", (0, 0, 5), (0, 0.001, 0), 2.2),
                               ("head", (0.62, -0.32, 0.42), (0.17, 0, 0.27), 0),
                               ("face", (0.75, 0.0, 0.3), (0.17, 0, 0.27), 0),
                               ("thorax", (0.0, 0, 5), (0.0, 0.001, 0), 0.55),
                               ("tside", (0.0, -5, 0.3), (0.0, 0, 0.3), 0.55),
                               ("abdo", (-0.45, -5, 0.25), (-0.45, 0, 0.25), 0.75),
                               ("below", (-0.3, -0.8, -0.3), (-0.2, 0, 0.22), 0),
                               ("persp", (1.4, -1.7, 0.9), (-0.1, 0, 0.1), 0)]:
        if views and name not in views:
            continue
        cam.location = loc
        cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        cd.type = "ORTHO" if sc else "PERSP"
        cd.ortho_scale = sc or 1
        cd.lens = 35
        cd.clip_start = 0.01
        scene.render.filepath = f"{out}_{name}.png"
        bpy.ops.render.render(write_still=True)
else:
    out = HERE / "mosquito.glb"
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", export_yup=True, export_extras=True,
                              export_attributes=True, export_texcoords=False, export_materials="EXPORT",
                              export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=7,
                              export_draco_position_quantization=14, export_draco_normal_quantization=10,
                              export_draco_generic_quantization=8)
    print("wrote", out)
