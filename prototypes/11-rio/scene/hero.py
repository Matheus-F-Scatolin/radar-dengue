"""Prototype 11 ("Rio"), world part: the roof she is born on: the tank (../7-tampa/tampa.glb), the slab, the mosquito (../7-tampa/mosquito.glb)."""
from scene.common import *  # noqa: F401,F403
from scene.nodes import N, material  # noqa: F401


TANK_YAW = math.radians(-2)


def build_hero(hero):
    c, top = hero["c"], hero["top"]
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(TAMPA / "tampa.glb"))
    bpy.ops.import_scene.gltf(filepath=str(TAMPA / "mosquito.glb"))
    new = [o for o in bpy.data.objects if o not in before]
    root = bpy.data.objects.new("HeroRoot", None)
    C_HERO.objects.link(root)
    for o in new:
        for col in list(o.users_collection):
            col.objects.unlink(o)
        C_HERO.objects.link(o)
        if o.parent is None and o.name != "Mosquito":
            o.parent = root
    by = {o.name: o for o in new}
    slab = by.pop("Slab")
    new.remove(slab)
    bpy.data.objects.remove(slab)
    root.location = (c[0], c[1], top + 0.22)       # the tank stands on a low concrete base
    root.rotation_euler = (0, 0, TANK_YAW)   # the gap between lid and rim faces west, where the camera stands
    # materials
    blue, g, fin = material("PolyBlueHi", haze=0)
    geo = g.new("ShaderNodeNewGeometry")
    n = g.noise(geo.outputs["Position"], 7.0, 4.0, 0.6)
    tp = geo.outputs["Position"]
    tz = g.sep(geo.outputs["Normal"])[2]
    col = g.mix(n, (0.030, 0.14, 0.42), (0.05, 0.21, 0.54))
    streaks = g.noise(g.vmath("MULTIPLY", tp, (9.0, 9.0, 0.5)), 1.0, 4.0, 0.7)
    col = g.mix(g.math("MULTIPLY", g.math("MULTIPLY", g.smooth(streaks, 0.5, 0.72), g.smooth(tz, 0.6, 0.1)), 0.55), col, (0.03, 0.035, 0.03))
    dust = g.math("MULTIPLY", g.smooth(tz, 0.5, 0.95), g.smooth(g.noise(tp, 3.0, 5.0, 0.7), 0.35, 0.7))
    col = g.mix(g.math("MULTIPLY", dust, 0.2), col, (0.30, 0.34, 0.40))
    speck = g.gt(g.noise(tp, 60.0, 2.0, 0.6), 0.70)
    col = g.mix(g.math("MULTIPLY", speck, 0.25), col, (0.02, 0.03, 0.04))
    fin(g.bsdf(**{"Base Color": col, "Roughness": g.mix(g.math("MAXIMUM", dust, n), (0.26,) * 3, (0.62,) * 3),
                  "Normal": g.bump(g.math("ADD", g.noise(tp, 120.0, 2.0, 0.5), g.math("MULTIPLY", streaks, 0.4)), 0.2, 0.008), "Coat Weight": 0.2}))
    inside, g, fin = material("PolyInsideHi", haze=0)
    fin(g.bsdf(**{"Base Color": (0.02, 0.07, 0.16), "Roughness": 0.6}))
    water, g, fin = material("TankWater", haze=0)
    fin(g.bsdf(**{"Base Color": (0.01, 0.03, 0.035), "Roughness": 0.03, "Normal": g.bump(g.noise(g.new("ShaderNodeNewGeometry").outputs["Position"], 14.0, 2.0, 0.5), 0.1, 0.02)}))
    pvc, g, fin = material("PVCHi", haze=0)
    fin(g.bsdf(**{"Base Color": (0.42, 0.26, 0.16), "Roughness": 0.45}))
    swap = {"PolyBlue": blue, "PolyInside": inside, "Water": water, "PVC": pvc}
    for o in new:
        if o.name in by and o.type == "MESH":
            for s in o.material_slots:
                if s.material and s.material.name.split(".")[0] in swap:
                    s.material = swap[s.material.name.split(".")[0]]
    # the roof slab's furniture: a base under the tank, a brick parapet, rebar, an antenna, a second closed tank
    conc, g, fin = material("Concrete", haze=0)
    geo = g.new("ShaderNodeNewGeometry")
    n = g.noise(geo.outputs["Position"], 1.4, 6.0, 0.65)
    n2 = g.noise(geo.outputs["Position"], 22.0, 3.0, 0.6)
    dc = g.tex("dirty_concrete", geo.outputs["Position"], 1 / 2.4, box=True)
    dc = g.mix(g.math("MULTIPLY", g.smooth(n, 0.5, 0.75), 0.5), dc, (0.10, 0.09, 0.08), "MULTIPLY")          # damp patches
    fin(g.bsdf(**{"Base Color": dc, "Roughness": g.tex("dirty_concrete", geo.outputs["Position"], 1 / 2.4, "rough", box=True),
                  "Normal": g.bump(g.math("ADD", g.lum(dc), g.math("MULTIPLY", n2, 0.15)), 0.8, 0.02)}))
    brick, g, fin = material("Brick", haze=0)
    wp = g.new("ShaderNodeNewGeometry").outputs["Position"]
    bc = g.tex("red_brick_plaster_patch_02", wp, 1 / 2.0, box=True)
    fin(g.bsdf(**{"Base Color": bc, "Roughness": g.tex("red_brick_plaster_patch_02", wp, 1 / 2.0, "rough", box=True), "Normal": g.bump(g.lum(bc), 0.9, 0.03)}))
    steel, g, fin = material("Rebar", haze=0)
    fin(g.bsdf(**{"Base Color": (0.16, 0.07, 0.04), "Roughness": 0.7, "Metallic": 0.7}))
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((c[0], c[1], top + 0.11)) @ Matrix.Rotation(TANK_YAW, 4, "Z") @ Matrix.Diagonal((2.1, 2.1, 0.22, 1)))
    p = hero["p"]
    slabm = bmesh.new()
    ring = [slabm.verts.new((x, y, top + 0.012)) for x, y in p]
    slabm.faces.new(ring)
    sm = bpy.data.meshes.new("HeroSlab")
    slabm.to_mesh(sm)
    slabm.free()
    obj("HeroSlab", sm, C_HERO, conc)
    wall = bmesh.new()
    n = len(p)
    for k in range(n):
        a, b2 = Vector((*p[k], 0)), Vector((*p[(k + 1) % n], 0))
        d = b2 - a
        L = d.length
        if L < 0.5:
            continue
        ang = math.atan2(d.y, d.x)
        hgt = 0.32 if k % 2 == 0 else 0.5
        mid = (a + b2) / 2
        bmesh.ops.create_cube(wall, size=1.0, matrix=Matrix.Translation((mid.x, mid.y, top + hgt / 2)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Diagonal((L, 0.14, hgt, 1)))
        for s in (0.0, 1.0):                         # rebar waiting for the next floor
            q = a + d * s
            for off in ((0.09, 0.09), (-0.09, 0.09)):
                bmesh.ops.create_cone(bm, segments=5, radius1=0.008, radius2=0.008, depth=1.1 + 0.3 * rng.random(),
                                      matrix=Matrix.Translation((q.x + off[0] - 0.2 * math.copysign(1, q.x - c[0]), q.y + off[1] - 0.2 * math.copysign(1, q.y - c[1]), top + 0.6)))
    wm = bpy.data.meshes.new("HeroParapet")
    wall.to_mesh(wm)
    wall.free()
    obj("HeroParapet", wm, C_HERO, brick)
    bmesh.ops.create_cone(bm, segments=6, radius1=0.02, radius2=0.012, depth=3.2, matrix=Matrix.Translation((c[0] - 2.2, c[1] + 1.6, top + 1.6)))
    for k in range(5):
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((c[0] - 2.2, c[1] + 1.6, top + 2.2 + k * 0.2)) @ Matrix.Diagonal((0.012, 0.9 - k * 0.12, 0.012, 1)))
    fm = bpy.data.meshes.new("HeroFurniture")
    bm.to_mesh(fm)
    bm.free()
    fo = obj("HeroFurniture", fm, C_HERO, conc)
    fm.materials.append(steel)
    for pl in fm.polygons:
        if pl.area < 0.05:
            pl.material_index = 1
    # the east slope is in the ridge's shade at this hour: one warm lamp stands in for the glow off the western sky
    la = bpy.data.lights.new("RoofGlow", "AREA")
    la.energy, la.color, la.size = 900.0, (1.0, 0.50, 0.24), 3.0
    la.use_custom_distance, la.cutoff_distance = True, 14.0
    lo = bpy.data.objects.new("RoofGlow", la)
    C_HERO.objects.link(lo)
    lo.location = (c[0] - 4.5, c[1] - 3.0, top + 3.2)
    lo.rotation_euler = (Vector((c[0], c[1], top + 0.6)) - Vector(lo.location)).to_track_quat("-Z", "Y").to_euler()
    lb = bpy.data.lights.new("RoofSky", "AREA")
    lb.energy, lb.color, lb.size = 260.0, (0.55, 0.45, 0.85), 5.0
    lb.use_custom_distance, lb.cutoff_distance = True, 14.0
    lbo = bpy.data.objects.new("RoofSky", lb)
    C_HERO.objects.link(lbo)
    lbo.location = (c[0] + 1.0, c[1] + 4.5, top + 4.0)
    lbo.rotation_euler = (Vector((c[0], c[1], top + 0.6)) - Vector(lbo.location)).to_track_quat("-Z", "Y").to_euler()
    # mosquito: dark chitin, white scales from the baked mark, glassy wings
    body, g, fin = material("AedesBodyHi", haze=0)
    mark = g.smooth(g.attr("_MARK"), 0.47, 0.53)
    fin(g.bsdf(**{"Base Color": g.mix(mark, (0.012, 0.010, 0.009), (0.92, 0.90, 0.84)), "Roughness": g.mix(mark, (0.3,) * 3, (0.6,) * 3),
                  "Coat Weight": 0.5, "Coat Roughness": 0.15}))
    wing, g, fin = material("AedesWingHi", haze=0)
    sh = g.bsdf(**{"Base Color": (0.55, 0.50, 0.42), "Roughness": 0.15, "Alpha": 0.32, "Coat Weight": 0.6})
    fin(sh)
    try:
        wing.surface_render_method = "BLENDED"
    except Exception:  # noqa: BLE001
        pass
    for o in new:
        if o.type == "MESH" and o.name.startswith(("MosqBody", "LegHind")):
            o.material_slots[0].material = body
        if o.type == "MESH" and o.name.startswith("Wing"):
            o.material_slots[0].material = wing
    return root, by
