"""Prototype 11 ("Rio"), world part: the painted sunset and the sun lamp."""
from scene.common import *  # noqa: F401,F403
from scene.nodes import N, material  # noqa: F401


def build_sky():
    """A painted summer sunset: peach at the horizon under the sun, pink opposite it, violet overhead, lit clouds."""
    w = bpy.data.worlds.new("Sunset")
    scene.world = w
    w.use_nodes = True
    w.node_tree.nodes.clear()
    g = N(w.node_tree)
    d = g.vmath("NORMALIZE", g.new("ShaderNodeTexCoord").outputs["Generated"])
    up = g.math("MAXIMUM", g.sep(d)[2], 0.0)
    toward = g.math("MAXIMUM", g.vmath("DOT_PRODUCT", d, tuple(SUN), out="Value"), 0.0)
    near = g.ramp(up, [(0.0, (0.85, 0.26, 0.04)), (0.06, (0.80, 0.24, 0.07)), (0.17, (0.58, 0.17, 0.17)), (0.34, (0.32, 0.13, 0.28)), (0.60, (0.13, 0.11, 0.32)), (1.0, (0.05, 0.07, 0.24))])
    far = g.ramp(up, [(0.0, (0.40, 0.30, 0.50)), (0.06, (0.72, 0.40, 0.50)), (0.18, (0.50, 0.36, 0.58)), (0.45, (0.20, 0.22, 0.48)), (1.0, (0.07, 0.10, 0.30))])
    col = g.mix(g.smooth(toward, 0.0, 0.9), far, near)
    glow = g.math("ADD", g.math("MULTIPLY", g.math("POWER", toward, 14.0), 0.22), g.math("ADD", g.math("MULTIPLY", g.math("POWER", toward, 160.0), 1.2), g.math("MULTIPLY", g.math("POWER", toward, 2500.0), 14.0)))
    col = g.mix(1.0, col, g.mix(glow, (0.0, 0.0, 0.0), (1.0, 0.52, 0.18)), "ADD")
    disc = g.math("MULTIPLY", g.math("GREATER_THAN", toward, math.cos(math.radians(0.42))), 120.0)
    col = g.mix(1.0, col, g.mix(disc, (0.0, 0.0, 0.0), (1.0, 0.75, 0.45)), "ADD")
    # two decks of cloud, stretched along the horizon, lit from below by the sun
    c1 = g.noise(g.vmath("MULTIPLY", d, (1.6, 1.6, 11.0)), 1.0, 6.0, 0.62)
    c2 = g.noise(g.vmath("ADD", g.vmath("MULTIPLY", d, (3.2, 3.2, 26.0)), (7.0, 3.0, 1.0)), 1.0, 5.0, 0.6)
    cover = g.math("MULTIPLY", g.math("MAXIMUM", g.smooth(c1, 0.50, 0.70), g.math("MULTIPLY", g.smooth(c2, 0.56, 0.72), 0.7)), g.smooth(up, 0.015, 0.14))
    lit = g.mix(g.math("POWER", toward, 1.3), (0.62, 0.26, 0.40), (1.6, 0.70, 0.22))
    lit = g.mix(g.smooth(g.math("ADD", c1, c2), 1.02, 1.30), lit, (0.20, 0.13, 0.26))        # thick cores go dark
    col = g.mix(g.math("MULTIPLY", cover, 0.85), col, lit)
    bg = g.new("ShaderNodeBackground")
    g.links.new(col, bg.inputs[0])
    bg.inputs[1].default_value = 1.0
    out = g.new("ShaderNodeOutputWorld")
    g.links.new(bg.outputs[0], out.inputs[0])
    sun = bpy.data.lights.new("Sun", "SUN")
    sun.energy = 8.0
    sun.color = (1.0, 0.44, 0.17)
    sun.angle = math.radians(1.5)
    so = bpy.data.objects.new("Sun", sun)
    C_WORLD.objects.link(so)
    so.rotation_euler = (-SUN).to_track_quat("-Z", "Y").to_euler()
    so.location = (0, 0, 2000)
