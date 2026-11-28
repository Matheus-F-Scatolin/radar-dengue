"""Prototype 11 ("Rio"), world part: the ground (Copernicus DEM grid) with its photographed surfaces, and the sea."""
from scene.common import *  # noqa: F401,F403
from scene.nodes import N, material  # noqa: F401


def mask_image():
    m = np.load(DATA / "mask.npy")[::-1]            # image rows start at the bottom
    img = bpy.data.images.new("GroundMask", m.shape[1], m.shape[0], alpha=True, is_data=True)
    img.pixels.foreach_set((m.astype(np.float32) / 255).ravel())
    img.filepath_raw = str(DATA / "mask.png")
    img.file_format = "PNG"
    img.save()
    img.colorspace_settings.name = "Non-Color"
    return img


def mask_uv(g):
    """UV into the ground mask from world position."""
    pos = g.new("ShaderNodeNewGeometry").outputs["Position"]
    x, y, _ = g.sep(pos)
    u = g.math("DIVIDE", g.math("SUBTRACT", x, float(MX0)), float(MW * MRES))
    v = g.math("DIVIDE", g.math("SUBTRACT", y, float(MY1 - MH * MRES)), float(MH * MRES))
    return g.comb(u, v, 0.0), pos


def build_terrain(img):
    jj, ii = np.meshgrid(np.arange(GW), np.arange(GH))
    verts = np.stack([NW[0] + (jj + 0.5) * RES, NW[1] - (ii + 0.5) * RES, ELEV], -1).reshape(-1, 3)
    a = (ii[:-1, :-1] * GW + jj[:-1, :-1]).ravel()
    quads = np.stack([a, a + GW, a + GW + 1, a + 1], -1)
    me = mesh_from("Terrain", verts, quads.ravel(), np.full(len(quads), 4), smooth=True)
    # per-vertex "urban": real footprints in the core box, low flat land outside it
    gy, gx = np.gradient(ELEV, RES)
    slope = np.hypot(gx, gy)
    from_rule = ((ELEV < 55) & (slope < 0.10) & ~SEA).astype(np.float32)
    x, y = verts[:, 0].reshape(GH, GW), verts[:, 1].reshape(GH, GW)
    core = (x > MX0) & (x < MX0 + MW * MRES) & (y < MY1) & (y > MY1 - MH * MRES)
    urban = np.where(core, np.clip(BUILT * 1.6, 0, 1), from_rule)
    me.attributes.new("urban", "FLOAT", "POINT").data.foreach_set("value", urban.ravel().astype(np.float32))
    me.attributes.new("core", "FLOAT", "POINT").data.foreach_set("value", core.ravel().astype(np.float32))

    m, g, finish = material("Ground")
    uv, pos = mask_uv(g)
    tex = g.new("ShaderNodeTexImage", image=img, extension="CLIP", interpolation="Cubic")
    g.links.new(uv, tex.inputs[0])
    r, gr, b = g.sep(tex.outputs["Color"])
    foot = tex.outputs["Alpha"]
    nz = g.sep(g.new("ShaderNodeNewGeometry").outputs["Normal"])[2]
    urban = g.attr("urban")
    incore = g.attr("core")
    n1 = g.noise(pos, 0.012, 5.0, 0.6)
    n2 = g.noise(pos, 0.15, 3.0, 0.6)
    n3 = g.noise(pos, 0.9, 2.0, 0.5)
    forest = g.mix(n1, (0.012, 0.035, 0.012), (0.035, 0.075, 0.02))
    forest = g.mix(g.math("MULTIPLY", n2, 0.6), forest, (0.05, 0.10, 0.03))
    forest = g.mix(0.6, forest, g.mix(1.0, g.tex("forrest_ground_01", pos, 1 / 6.0), (0.35, 0.45, 0.25), "MULTIPLY"))
    # granite: warm grey with dark vertical water stains, on steep faces
    streak = g.noise(g.vmath("MULTIPLY", pos, (0.05, 0.05, 0.004)), 1.0, 4.0, 0.6)
    stone = g.mix(g.noise(pos, 0.004, 2.0, 0.5), g.tex("rock_face", pos, 1 / 38.0, box=True), g.tex("rock_face", pos, 1 / 130.0, box=True))
    grey = g.lum(stone)
    stone = g.mix(0.62, stone, g.comb(g.math("MULTIPLY", grey, 1.9), g.math("MULTIPLY", grey, 1.7), g.math("MULTIPLY", grey, 1.5)))   # granite, not sandstone
    rock = g.mix(g.math("MULTIPLY", g.smooth(streak, 0.35, 0.7), 0.75), g.mix(1.0, stone, (1.5, 1.45, 1.4), "MULTIPLY"), (0.035, 0.03, 0.028))
    steep = g.smooth(nz, 0.86, 0.66)
    nat = g.mix(steep, forest, rock)
    # the city's floor: concrete and pavement, then streets, parks and sand from the mask
    pave = g.mix(1.0, g.tex("concrete_pavement", pos, 1 / 3.5), g.mix(n2, (0.55, 0.52, 0.5), (0.85, 0.8, 0.76)), "MULTIPLY")
    city = g.mix(g.math("MULTIPLY", urban, g.math("SUBTRACT", 1.0, g.math("MULTIPLY", steep, 0.7))), nat, pave)
    # outside the core box there are no footprints: a fine grid of roofs and streets stands in for the city
    cells = g.new("ShaderNodeTexVoronoi", feature="F1")
    g.links.new(pos, cells.inputs["Vector"])
    cells.inputs["Scale"].default_value = 0.035
    roofs = g.mix(g.white(cells.outputs["Position"]), (0.10, 0.09, 0.085), (0.42, 0.33, 0.27))
    far_city = g.math("MULTIPLY", urban, g.math("SUBTRACT", 1.0, incore))
    city = g.mix(far_city, city, roofs)
    park = g.mix(1.0, g.tex("leafy_grass", pos, 1 / 5.0), g.mix(n2, (0.35, 0.6, 0.25), (0.6, 0.85, 0.35)), "MULTIPLY")
    city = g.mix(g.math("MULTIPLY", gr, g.math("SUBTRACT", 1.0, steep)), city, park)
    sand = g.mix(1.0, g.tex("coast_sand_01", pos, 1 / 6.0), g.mix(n2, (2.0, 1.85, 1.6), (2.5, 2.3, 2.0)), "MULTIPLY")
    city = g.mix(b, city, sand)
    asphalt = g.mix(1.0, g.tex("asphalt_02", pos, 1 / 7.0), g.mix(n2, (0.28, 0.28, 0.3), (0.45, 0.45, 0.47)), "MULTIPLY")
    xr, yr, _ = g.sep(pos)                                                # worn lane paint: thin pale dashes
    dash = g.math("MULTIPLY", g.step(g.math("FRACT", g.math("MULTIPLY", g.math("ADD", xr, yr), 0.09)), 0.0, 0.35), g.smooth(r, 0.985, 1.0))
    asphalt = g.mix(g.math("MULTIPLY", dash, 0.0), asphalt, (0.5, 0.5, 0.45))
    city = g.mix(r, city, asphalt)
    city = g.mix(g.math("MULTIPLY", foot, 0.85), city, (0.05, 0.05, 0.05))
    # far city lights: a few warm cells
    lit = g.math("MULTIPLY", far_city, g.math("GREATER_THAN", g.white(g.vmath("MULTIPLY", cells.outputs["Position"], (3.1, 1.7, 1.0))), 0.80))
    rough = g.mix(r, (0.9, 0.9, 0.9), (0.55, 0.55, 0.55))
    hgt = g.math("ADD", g.math("MULTIPLY", n2, 1.0), g.math("MULTIPLY", n1, 3.0))
    hgt = g.math("MULTIPLY", hgt, g.math("SUBTRACT", 1.0, g.math("MAXIMUM", r, b)))
    hgt = g.math("ADD", hgt, g.math("MULTIPLY", g.lum(city), 1.5))
    sh = g.bsdf(**{"Base Color": city, "Roughness": rough, "Normal": g.bump(hgt, 0.9, 6.0),
                   "Emission Color": (1.0, 0.62, 0.30, 1), "Emission Strength": g.math("MULTIPLY", lit, 2.5)})
    return obj("Terrain", me, C_WORLD, finish(sh))


def build_sea():
    s = 60000.0
    me = mesh_from("Sea", [(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [0, 1, 2, 3], [4])
    m, g, finish = material("Sea", haze=14000.0)
    pos = g.new("ShaderNodeNewGeometry").outputs["Position"]
    swell = g.noise(g.vmath("MULTIPLY", pos, (0.006, 0.014, 0.0)), 1.0, 3.0, 0.55)
    chop = g.noise(g.vmath("MULTIPLY", pos, (0.09, 0.16, 0.0)), 1.0, 4.0, 0.65)
    fine = g.noise(g.vmath("MULTIPLY", pos, (0.9, 1.4, 0.0)), 1.0, 2.0, 0.6)
    h = g.math("ADD", g.math("ADD", g.math("MULTIPLY", swell, 1.6), g.math("MULTIPLY", chop, 0.5)), g.math("MULTIPLY", fine, 0.08))
    sh = g.bsdf(**{"Base Color": (0.012, 0.035, 0.05), "Roughness": 0.07, "Metallic": 0.0, "IOR": 1.33,
                   "Specular IOR Level": 1.0, "Normal": g.bump(h, 0.55, 1.0)})
    return obj("Sea", me, C_WORLD, finish(sh))
