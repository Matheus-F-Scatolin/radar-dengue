"""Prototype 11 ("Rio"), world part: every OpenStreetMap footprint extruded, the facade material, rooftop tanks."""
from scene.common import *  # noqa: F401,F403
from scene.nodes import N, material  # noqa: F401


PALETTE = [(0.80, 0.76, 0.68), (0.72, 0.70, 0.66), (0.86, 0.80, 0.66), (0.62, 0.64, 0.66), (0.84, 0.70, 0.60),
           (0.70, 0.76, 0.78), (0.90, 0.86, 0.80), (0.55, 0.52, 0.48), (0.82, 0.74, 0.52), (0.76, 0.62, 0.56)]
BRICK = [(0.45, 0.17, 0.08), (0.52, 0.22, 0.10), (0.40, 0.15, 0.08), (0.48, 0.42, 0.36), (0.56, 0.24, 0.12),
         (0.36, 0.33, 0.30), (0.62, 0.52, 0.34), (0.50, 0.19, 0.09), (0.30, 0.42, 0.50), (0.58, 0.28, 0.14)]


def facade_material():
    """One material for every footprint: photographed plaster, concrete and brick on the walls (laid out in metres
    along each wall), concrete, clay tiles or fibre-cement on the roofs, and a grid of windows drawn on top."""
    m, g, finish = material("Facade")
    uvn = g.new("ShaderNodeUVMap", uv_map="UVMap")
    u, v, _ = g.sep(uvn.outputs[0])
    uvw = g.comb(u, v, 0.0)
    rnd, fav, hgt = g.attr("rnd"), g.attr("fav"), g.attr("hgt")
    geo = g.new("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    nz = g.sep(geo.outputs["Normal"])[2]
    roof = g.gt(nz, 0.7)
    r2 = g.math("FRACT", g.math("MULTIPLY", rnd, 3.77))
    r3 = g.math("FRACT", g.math("MULTIPLY", rnd, 13.3))
    r4 = g.math("FRACT", g.math("MULTIPLY", rnd, 29.1))
    bay = g.math("ADD", 2.7, g.math("MULTIPLY", g.math("FRACT", g.math("MULTIPLY", rnd, 7.31)), 1.2))
    cu, cv = g.math("DIVIDE", u, bay), g.math("DIVIDE", v, 3.1)
    fu, fv = g.math("FRACT", cu), g.math("FRACT", cv)
    cell = g.comb(g.math("FLOOR", cu), g.math("FLOOR", cv), g.math("MULTIPLY", rnd, 91.7))
    h1 = g.white(cell)
    h2 = g.white(g.vmath("ADD", cell, (17.0, 5.0, 3.0)))
    # ---- walls
    plaster = g.tex("painted_plaster_wall", uvw, 1 / 5.0)
    conc = g.tex("concrete_wall_008", uvw, 1 / 6.0)
    beige = g.tex("beige_wall_001", uvw, 1 / 4.0)
    brick_a = g.tex("red_brick_plaster_patch_02", uvw, 1 / 2.6)
    brick_b = g.tex("large_red_bricks", uvw, 1 / 2.2)
    patchy = g.tex("rough_plaster_brick", uvw, 1 / 3.2)
    det = g.mix(g.gt(r4, 0.55), plaster, g.mix(g.gt(r4, 0.8), conc, beige))
    pal = g.ramp(rnd, [(i / 10, c) for i, c in enumerate(PALETTE)], "CONSTANT")
    tower = g.mix(1.0, g.mix(1.0, pal, det, "MULTIPLY"), (1.25, 1.25, 1.25), "MULTIPLY")
    painted = g.mix(1.0, g.mix(1.0, g.ramp(r3, [(i / 10, c) for i, c in enumerate(BRICK)], "CONSTANT"), plaster, "MULTIPLY"), (1.9, 1.9, 1.9), "MULTIPLY")
    house = g.mix(g.gt(r2, 0.42), brick_a, g.mix(g.gt(r2, 0.66), brick_b, g.mix(g.gt(r2, 0.80), patchy, painted)))
    wall = g.mix(fav, tower, house)
    wall_h = g.lum(g.mix(fav, det, g.mix(g.gt(r2, 0.42), brick_a, brick_b)))
    grime = g.noise(g.comb(g.math("MULTIPLY", u, 0.6), g.math("MULTIPLY", v, 0.10), rnd), 1.0, 4.0, 0.65)
    wall = g.mix(g.math("MULTIPLY", g.smooth(grime, 0.45, 0.75), 0.6), wall, (0.10, 0.085, 0.075), "MULTIPLY")
    wall = g.mix(g.math("MULTIPLY", g.smooth(v, 2.5, 0.0), 0.35), wall, (0.12, 0.10, 0.09), "MULTIPLY")     # splash at the foot
    wall = g.mix(g.math("LESS_THAN", hgt, -0.5), wall, g.tex("dirty_concrete", uvw, 1 / 3.0))                # machine rooms
    # ---- windows: wide on every bay of a tower, small and on some bays only on a house
    below_top = g.math("LESS_THAN", v, g.math("SUBTRACT", hgt, 1.0))
    on_wall = g.math("MULTIPLY", below_top, g.math("SUBTRACT", 1.0, roof))
    some = g.gt(h2, 0.45)
    glass_t = g.math("MULTIPLY", g.step(fu, 0.16, 0.84), g.step(fv, 0.32, 0.78))
    frame_t = g.math("MULTIPLY", g.step(fu, 0.13, 0.87), g.step(fv, 0.29, 0.81))
    glass_h = g.math("MULTIPLY", g.math("MULTIPLY", g.step(fu, 0.32, 0.68), g.step(fv, 0.36, 0.72)), some)
    frame_h = g.math("MULTIPLY", g.math("MULTIPLY", g.step(fu, 0.29, 0.71), g.step(fv, 0.33, 0.75)), some)
    win = g.math("MULTIPLY", g.mix(fav, glass_t, glass_h), on_wall)
    frame = g.math("MULTIPLY", g.mix(fav, frame_t, frame_h), on_wall)
    mullion = g.math("MULTIPLY", win, g.math("LESS_THAN", g.math("ABSOLUTE", g.math("SUBTRACT", g.math("FRACT", g.math("MULTIPLY", fu, 2.0)), 0.5)), 0.035))
    sill = g.math("MULTIPLY", g.math("MULTIPLY", g.step(fu, 0.11, 0.89), g.step(fv, 0.255, 0.29)), g.math("MULTIPLY", on_wall, g.math("SUBTRACT", 1.0, fav)))
    lit = g.math("MULTIPLY", g.math("MULTIPLY", win, g.gt(h1, 0.80)), g.math("SUBTRACT", 1.0, mullion))
    band = g.math("MULTIPLY", g.math("LESS_THAN", fv, 0.07), g.math("SUBTRACT", 1.0, fav))     # floor slab edges
    wall = g.mix(g.math("MULTIPLY", band, 0.4), wall, (0.07, 0.07, 0.07))
    wall = g.mix(g.math("MULTIPLY", sill, 0.7), wall, (0.30, 0.29, 0.27))
    shop = g.math("MULTIPLY", g.math("LESS_THAN", v, 3.4), g.math("SUBTRACT", 1.0, fav))       # ground floor
    wall = g.mix(g.math("MULTIPLY", shop, 0.55), wall, (0.05, 0.045, 0.04))
    # ---- roofs
    slab = g.mix(g.noise(pos, 0.12, 3.0, 0.6), g.tex("concrete_floor_worn_001", pos, 1 / 4.0), g.tex("dirty_concrete", pos, 1 / 5.0))
    tiles = g.tex("clay_roof_tiles_02", pos, 1 / 2.6)
    sheet = g.tex("asbestos_sheet", pos, 1 / 2.4)
    hroof = g.mix(g.gt(r3, 0.74), g.mix(g.math("LESS_THAN", r3, 0.2), slab, g.mix(1.0, sheet, (1.7, 1.6, 1.5), "MULTIPLY")), tiles)
    roofc = g.mix(fav, g.mix(1.0, slab, (0.8, 0.8, 0.8), "MULTIPLY"), hroof)
    # ---- together
    base = g.mix(roof, wall, roofc)
    base = g.mix(g.math("MULTIPLY", frame, 0.9), base, (0.42, 0.42, 0.40))
    curtain = g.mix(g.gt(h2, 0.62), (0.015, 0.022, 0.035), (0.20, 0.17, 0.13))
    base = g.mix(win, base, curtain)
    base = g.mix(mullion, base, (0.30, 0.30, 0.29))
    warm = g.mix(h2, (1.0, 0.46, 0.14), (1.0, 0.70, 0.36))
    rough = g.mix(win, g.mix(roof, (0.85, 0.85, 0.85), (0.75, 0.75, 0.75)), (0.10, 0.10, 0.10))
    relief = g.math("ADD", g.math("MULTIPLY", g.lum(g.mix(roof, wall, roofc)), 0.35),
                    g.math("SUBTRACT", g.math("MULTIPLY", frame, 0.5), g.math("ADD", win, g.math("MULTIPLY", band, -0.4))))
    sh = g.bsdf(**{"Base Color": base, "Roughness": rough, "Normal": g.bump(relief, 0.75, 0.25),
                   "Emission Color": warm, "Emission Strength": g.math("MULTIPLY", lit, g.math("ADD", 0.5, g.math("MULTIPLY", h2, 1.2)))})
    return finish(sh)


def ccw(p):
    a = np.dot(p[:, 0], np.roll(p[:, 1], -1)) - np.dot(p[:, 1], np.roll(p[:, 0], -1))
    return p if a > 0 else p[::-1]


def pick_hero(bs):
    best, score = None, -1e9
    cen = np.array([np.mean(b["p"], 0) for b in bs])

    def NEAR(c):
        return int((np.hypot(cen[:, 0] - c[0], cen[:, 1] - c[1]) < 60).sum())

    for i, b in enumerate(bs):
        p = np.array(b["p"])
        c = p.mean(0)
        d = math.hypot(c[0] - HERO_NEAR[0], c[1] - HERO_NEAR[1])
        if d > 260 or not (55 <= b["a"] <= 150) or b["h"] > 10 or len(p) > 8:
            continue
        z = float(zat(c[0], c[1]))
        if not (55 <= z <= 125) or NEAR(c) < 30:
            continue
        ahead = float(zat(c[0] + 60, c[1] - 5))     # the ground must fall away to the east
        s = (z - ahead) * 3 - d * 0.05 + min(z, 110) * 0.2 - abs(b["a"] - 95) * 0.1
        if s > score:
            best, score = i, s
    return best


def build_city():
    bs = osm()["buildings"]
    hero_i = pick_hero(bs)
    V, F, C, UV, RND, FAV, HGT = [], [], [], [], [], [], []
    tanks, extras = [], []
    nv = 0
    hero = None
    for bi, b in enumerate(bs):
        p = np.array(b["p"], np.float64)
        if len(p) < 3:
            continue
        p = ccw(p)
        n = len(p)
        c = p.mean(0)
        zs = zat(p[:, 0], p[:, 1])
        zlo, zhi = float(zs.min()), float(zs.max())
        h = b["h"]
        if zlo > 120:                 # stations and kiosks on the peaks: the surface model reads the cliff as height
            h = min(h, 7.0)
        fav = 1.0 if (b["a"] < 170 and h <= 13) or zlo > 120 else 0.0
        top = zhi + h if fav else float(zat(c[0], c[1])) + h
        if bi == hero_i:
            top = zhi + 6.4
            hero = {"c": c, "top": top, "p": p, "base": zlo}
        r = float(rng.random())
        base = zlo - 2.5
        V.append(np.column_stack([p, np.full(n, base)]))
        V.append(np.column_stack([p, np.full(n, top)]))
        per = np.concatenate([[0], np.cumsum(np.hypot(*(np.roll(p, -1, 0) - p).T))])
        for k in range(n):
            k2 = (k + 1) % n
            F += [nv + k, nv + k2, nv + n + k2, nv + n + k]
            C.append(4)
            UV += [(per[k], 0), (per[k + 1], 0), (per[k + 1], top - zlo), (per[k], top - zlo)]
        F += list(range(nv + n, nv + 2 * n))
        C.append(n)
        UV += [(x, y) for x, y in p]
        RND += [r] * (n + 1)
        FAV += [fav] * (n + 1)
        HGT += [top - zlo] * (n + 1)
        nv += 2 * n
        if bi == hero_i:
            continue
        if fav and b["a"] > 22 and rng.random() < 0.7:
            j = rng.normal(0, 0.12, 2) * math.sqrt(b["a"])
            tanks.append((c[0] + j[0], c[1] + j[1], top))
        elif not fav and h > 12:
            s = math.sqrt(b["a"])
            extras.append((c[0], c[1], top, min(s * 0.28, 7.0), min(s * 0.2, 5.0), 2.6 + 1.6 * rng.random(), rng.random() * 3.14, r))
    # machine rooms on the towers
    for (x, y, z, sx, sy, sz, rot, r) in extras:
        ca, sa = math.cos(rot), math.sin(rot)
        q = np.array([(-sx, -sy), (sx, -sy), (sx, sy), (-sx, sy)]) / 2
        q = np.column_stack([q[:, 0] * ca - q[:, 1] * sa + x, q[:, 0] * sa + q[:, 1] * ca + y])
        V.append(np.column_stack([q, np.full(4, z - 0.2)]))
        V.append(np.column_stack([q, np.full(4, z + sz)]))
        for k in range(4):
            k2 = (k + 1) % 4
            F += [nv + k, nv + k2, nv + 4 + k2, nv + 4 + k]
            C.append(4)
            UV += [(0, 0), (0.1, 0), (0.1, 0.1), (0, 0.1)]
        F += [nv + 4, nv + 5, nv + 6, nv + 7]
        C.append(4)
        UV += [(0, 0)] * 4
        RND += [r] * 5
        FAV += [1.0] * 5       # no windows up there
        HGT += [-1.0] * 5
        nv += 8
    me = mesh_from("Buildings", np.vstack(V), F, C)
    me.attributes.new("UVMap", "FLOAT2", "CORNER").data.foreach_set("vector", np.asarray(UV, np.float32).ravel())
    for name, arr in (("rnd", RND), ("fav", FAV), ("hgt", HGT)):
        me.attributes.new(name, "FLOAT", "FACE").data.foreach_set("value", np.asarray(arr, np.float32))
    obj("Buildings", me, C_CITY, facade_material())
    print("buildings:", len(bs), "tanks:", len(tanks), "hero:", hero and (hero["c"], hero["top"]), flush=True)
    return hero, np.array(tanks)


def build_tanks(tanks):
    m, g, finish = material("TankBlue")
    sh = g.bsdf(**{"Base Color": (0.045, 0.20, 0.52), "Roughness": 0.38})
    finish(sh)
    me = lathe("TankLow", [(0.0, 0.0), (0.60, 0.0), (0.76, 0.80), (0.79, 0.84), (0.74, 0.90), (0.30, 1.0), (0.0, 1.02)], 14)
    child = obj("TankLow", me, C_CITY, m)
    instancer("Tanks", tanks, child, C_CITY)
