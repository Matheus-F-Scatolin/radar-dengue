"""Prototype 11 ("Rio"), world part: instanced trees (parks, forested hills, streets) and palms on the beaches."""
from scene.common import *  # noqa: F401,F403
from scene.nodes import N, material  # noqa: F401


def tree_mesh(name, r, h, seed, hi=False, mid=False):
    """Three levels: hi (close to the lens on the roof shots), mid (round the landmarks), plain (everywhere else)."""
    bm = bmesh.new()
    rr = np.random.default_rng(seed)
    for k in range(7 if hi else 4 if mid else 3):
        cx, cy = rr.normal(0, r * (0.45 if hi else 0.35), 2)
        m = Matrix.Translation((cx, cy, h + rr.normal(0, r * 0.2))) @ Matrix.Diagonal((r * rr.uniform(0.7, 1.0) * (0.62 if hi else 1), r * rr.uniform(0.7, 1.0) * (0.62 if hi else 1), r * rr.uniform(0.55, 0.8) * (0.7 if hi else 1), 1))
        bmesh.ops.create_icosphere(bm, subdivisions=3 if hi else 2 if mid else 1, radius=1.0, matrix=m)
    from mathutils import noise as mnoise
    for v in bm.verts:
        if hi or mid:
            nrm = (v.co - Vector((0, 0, h))).normalized()
            v.co += nrm * r * 0.22 * (mnoise.fractal(v.co * (2.2 / r) + Vector((seed, 0, 0)), 1.0, 2.0, 4) )
            v.co += Vector(rr.normal(0, r * 0.025, 3))
        else:
            v.co += Vector(rr.normal(0, r * 0.07, 3))
    bmesh.ops.create_cone(bm, segments=5, radius1=r * 0.09, radius2=r * 0.06, depth=h, matrix=Matrix.Translation((0, 0, h / 2)))
    for f in bm.faces:
        f.smooth = True
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me


def palm_mesh(name, h=11.0):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, segments=6, radius1=0.22, radius2=0.14, depth=h, matrix=Matrix.Translation((0.3, 0, h / 2)) @ Matrix.Shear("XZ", 4, (0.06, 0)))
    for k in range(9):
        a = k * 2 * math.pi / 9 + 0.2
        pts = [(0, 0), (1.2, 0.5), (2.6, 0.45), (3.8, -0.4), (4.4, -1.5)]
        prev = None
        for (d, dz) in pts:
            w = 0.55 * (1 - d / 5.2)
            c = Vector((0.6 + math.cos(a) * d, math.sin(a) * d, h + dz))
            s = Vector((-math.sin(a), math.cos(a), 0)) * w
            cur = (bm.verts.new(c - s + Vector((0, 0, -0.12))), bm.verts.new(c), bm.verts.new(c + s + Vector((0, 0, -0.12))))
            if prev:
                bm.faces.new((prev[0], prev[1], cur[1], cur[0]))
                bm.faces.new((prev[1], prev[2], cur[2], cur[1]))
            prev = cur
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me


def build_trees(hero):
    m, g, finish = material("Leaves")
    geo = g.new("ShaderNodeNewGeometry")
    oi = g.new("ShaderNodeObjectInfo")
    n = g.noise(geo.outputs["Position"], 1.6, 4.0, 0.7)
    col = g.mix(n, (0.006, 0.022, 0.006), (0.035, 0.085, 0.018))
    col = g.mix(g.math("MULTIPLY", oi.outputs["Random"], 0.5), col, (0.07, 0.09, 0.015))
    lz = g.sep(g.new("ShaderNodeTexCoord").outputs["Object"])[2]
    col = g.mix(g.smooth(lz, 9.0, 2.0), col, (0.002, 0.008, 0.003))
    trunk = g.math("LESS_THAN", g.sep(g.new("ShaderNodeTexCoord").outputs["Object"])[2], 2.4)
    col = g.mix(trunk, col, (0.08, 0.06, 0.045))
    sp = g.noise(geo.outputs["Position"], 9.0, 3.0, 0.75)
    col = g.mix(g.smooth(sp, 0.52, 0.34), col, (0.001, 0.004, 0.002))
    col = g.mix(g.math("MULTIPLY", g.smooth(sp, 0.55, 0.75), 0.6), col, (0.07, 0.13, 0.025))
    col = g.mix(0.45, col, g.mix(1.0, g.tex("leafy_grass", geo.outputs["Position"], 1 / 3.0, box=True), (0.22, 0.42, 0.10), "MULTIPLY"))
    finish(g.bsdf(**{"Base Color": col, "Roughness": 0.7, "Normal": g.bump(g.math("ADD", n, sp), 1.0, 0.9)}))
    mask = np.load(DATA / "mask.npy")
    green, foot, road = mask[..., 1] > 0, mask[..., 3] > 0, mask[..., 0] > 0
    # 1. parks and woods from the map
    ii, jj = np.nonzero(green & ~foot & ~road)
    pick = rng.choice(len(ii), min(len(ii), 50000), replace=False)
    px = MX0 + (jj[pick] + rng.random(len(pick))) * MRES
    py = MY1 - (ii[pick] + rng.random(len(pick))) * MRES
    # 2. the forested hills: steep or high ground with no footprints, in the core box
    gy, gx = np.gradient(ELEV, RES)
    slope = np.hypot(gx, gy)
    yy, xx = np.mgrid[0:GH, 0:GW]
    wx, wy = NW[0] + (xx + 0.5) * RES, NW[1] - (yy + 0.5) * RES
    core = (wx > MX0) & (wx < MX0 + MW * MRES) & (wy < MY1) & (wy > MY1 - MH * MRES)
    hill = core & ~SEA & (BUILT < 0.15) & ((ELEV > 30) | (slope > 0.2)) & (slope < 0.95)
    hi, hj = np.nonzero(hill)
    rep = 6                                         # trees per 30 m cell
    hx = np.repeat(wx[hi, hj], rep) + rng.uniform(-15, 15, len(hi) * rep)
    hy = np.repeat(wy[hi, hj], rep) + rng.uniform(-15, 15, len(hi) * rep)
    mi = np.clip(((MY1 - hy) / MRES).astype(int), 0, mask.shape[0] - 1)
    mj = np.clip(((hx - MX0) / MRES).astype(int), 0, mask.shape[1] - 1)
    keep = ~(foot[mi, mj] | road[mi, mj])
    hx, hy = hx[keep], hy[keep]
    # 3. street trees: beside a share of the street pixels
    si, sj = np.nonzero(road)
    sp = rng.choice(len(si), min(len(si), 26000), replace=False)
    sx = MX0 + (sj[sp] + rng.uniform(-2, 3, len(sp))) * MRES
    sy = MY1 - (si[sp] + rng.uniform(-2, 3, len(sp))) * MRES
    mi = np.clip(((MY1 - sy) / MRES).astype(int), 0, mask.shape[0] - 1)
    mj = np.clip(((sx - MX0) / MRES).astype(int), 0, mask.shape[1] - 1)
    keep = ~(foot[mi, mj] | road[mi, mj])
    sx, sy = sx[keep], sy[keep]
    x, y = np.concatenate([px, hx, sx]), np.concatenate([py, hy, sy])
    z = zat(x, y) - 0.4
    pts = np.column_stack([x, y, z])
    hc = hero["c"]
    dh = np.hypot(x - hc[0] - 150, y - hc[1])       # the chase runs east of the roof
    clear = (np.hypot(x - hc[0], y - hc[1]) > 14) & ~((np.abs(y - hc[1]) < 30) & (x > hc[0]) & (x < hc[0] + 90) & (z > hero["top"] - 14))
    pts, dh = pts[clear], dh[clear]
    near = dh < 420
    his = [tree_mesh("TreeHiA", 5.0, 6.5, 11, True), tree_mesh("TreeHiB", 6.6, 8.5, 12, True), tree_mesh("TreeHiC", 4.2, 5.0, 13, True)]
    kn = rng.integers(0, 3, int(near.sum()))
    for k, me in enumerate(his):
        instancer(f"TreesHi{k}", pts[near][kn == k], obj(me.name, me, C_WORLD, m), C_WORLD)
    print("near trees:", int(near.sum()), flush=True)
    pts = pts[~near]
    close = np.zeros(len(pts), bool)
    for name in PLACES:                               # the shots fly close to these
        px, py = PLACES[name]
        close |= np.hypot(pts[:, 0] - px, pts[:, 1] - py) < 480
    mids = [tree_mesh("TreeMidA", 5.0, 6.5, 21, mid=True), tree_mesh("TreeMidB", 6.6, 8.5, 22, mid=True), tree_mesh("TreeMidC", 4.2, 5.0, 23, mid=True)]
    km = rng.integers(0, 3, int(close.sum()))
    for k, me in enumerate(mids):
        instancer(f"TreesMid{k}", pts[close][km == k], obj(me.name, me, C_WORLD, m), C_WORLD)
    print("trees round the landmarks:", int(close.sum()), flush=True)
    pts = pts[~close]
    kind = rng.integers(0, 4, len(pts))
    shapes = [tree_mesh("TreeA", 5.0, 6.5, 1), tree_mesh("TreeB", 6.6, 8.5, 2), tree_mesh("TreeC", 4.2, 5.0, 3), tree_mesh("TreeD", 8.0, 10.5, 4)]
    for k, me in enumerate(shapes):
        instancer(f"Trees{k}", pts[kind == k], obj(me.name, me, C_WORLD, m), C_WORLD)
    # palms along the beaches
    bi, bj = np.nonzero(mask[..., 2] > 0)
    if len(bi):
        pp = rng.choice(len(bi), min(len(bi), 900), replace=False)
        bx, by = MX0 + bj[pp] * MRES, MY1 - bi[pp] * MRES
        pm = palm_mesh("Palm")
        instancer("Palms", np.column_stack([bx, by, zat(bx, by) - 0.3]), obj("Palm", pm, C_WORLD, m), C_WORLD)
    print("trees:", len(pts), flush=True)
