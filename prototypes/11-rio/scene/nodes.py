"""Prototype 11 ("Rio"): a thin layer over Blender's shader nodes, and the material factory with distance haze."""
import bpy

from scene.common import SUN, TEX

IMAGES = {}
HAZE_NEAR, HAZE_FAR = (0.30, 0.21, 0.34), (0.62, 0.24, 0.10)   # away from the sun, towards the sun


class N:
    """A thin layer over a node tree: values or sockets go in, sockets come out."""

    def __init__(self, tree):
        self.t, self.nodes, self.links = tree, tree.nodes, tree.links

    def new(self, kind, **props):
        n = self.nodes.new(kind)
        for k, v in props.items():
            setattr(n, k, v)
        return n

    def put(self, sock, v):
        if v is None:
            return
        if isinstance(v, bpy.types.NodeSocket):
            self.links.new(v, sock)
        else:
            sock.default_value = v

    def math(self, op, a, b=None, c=None, clamp=False):
        n = self.new("ShaderNodeMath", operation=op, use_clamp=clamp)
        for s, v in zip(n.inputs, (a, b, c)):
            self.put(s, v)
        return n.outputs[0]

    def vmath(self, op, a, b=None, out=0):
        n = self.new("ShaderNodeVectorMath", operation=op)
        for s, v in zip(n.inputs, (a, b)):
            self.put(s, v)
        return n.outputs[out]

    def mix(self, fac, a, b, blend="MIX"):
        n = self.new("ShaderNodeMix", data_type="RGBA", blend_type=blend, clamp_factor=True)
        ins = {s.identifier: s for s in n.inputs}
        self.put(ins["Factor_Float"], fac)
        self.put(ins["A_Color"], a if isinstance(a, bpy.types.NodeSocket) else (*a, 1) if len(a) == 3 else a)
        self.put(ins["B_Color"], b if isinstance(b, bpy.types.NodeSocket) else (*b, 1) if len(b) == 3 else b)
        return next(s for s in n.outputs if s.identifier == "Result_Color")

    def ramp(self, fac, stops, interp="LINEAR"):
        n = self.new("ShaderNodeValToRGB")
        n.color_ramp.interpolation = interp
        el = n.color_ramp.elements
        while len(el) < len(stops):
            el.new(0.5)
        for e, (p, c) in zip(el, stops):
            e.position, e.color = p, (*c, 1)
        self.put(n.inputs[0], fac)
        return n.outputs[0]

    def sep(self, v):
        n = self.new("ShaderNodeSeparateXYZ")
        self.put(n.inputs[0], v)
        return n.outputs

    def comb(self, x=0.0, y=0.0, z=0.0):
        n = self.new("ShaderNodeCombineXYZ")
        for s, v in zip(n.inputs, (x, y, z)):
            self.put(s, v)
        return n.outputs[0]

    def attr(self, name, out="Fac"):
        return self.new("ShaderNodeAttribute", attribute_name=name).outputs[out]

    def noise(self, vec, scale, detail=2.0, rough=0.5, out="Fac", dims="3D"):
        n = self.new("ShaderNodeTexNoise", noise_dimensions=dims)
        self.put(n.inputs["Vector"], vec)
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough
        return n.outputs[out]

    def white(self, vec, out="Value"):
        n = self.new("ShaderNodeTexWhiteNoise", noise_dimensions="3D")
        self.put(n.inputs["Vector"], vec)
        return n.outputs[out]

    def step(self, x, lo, hi):
        """1 between lo and hi, else 0."""
        return self.math("MULTIPLY", self.math("GREATER_THAN", x, lo), self.math("LESS_THAN", x, hi))

    def smooth(self, x, lo, hi):
        n = self.new("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        self.put(n.inputs[0], x)
        n.inputs[1].default_value, n.inputs[2].default_value = lo, hi
        return n.outputs[0]

    def bump(self, height, strength=0.3, dist=1.0, normal=None):
        n = self.new("ShaderNodeBump")
        n.inputs["Strength"].default_value = strength
        n.inputs["Distance"].default_value = dist
        self.put(n.inputs["Height"], height)
        self.put(n.inputs["Normal"], normal)
        return n.outputs[0]

    def tex(self, asset, vec, scale, which="diff", box=False):
        """A Poly Haven map (get_textures.py) laid over vec at `scale` repeats per metre."""
        key = asset + "/" + which
        if key not in IMAGES:
            img = bpy.data.images.load(str(TEX / asset / f"{which}.jpg"))
            if which != "diff":
                img.colorspace_settings.name = "Non-Color"
            IMAGES[key] = img
        n = self.new("ShaderNodeTexImage", image=IMAGES[key])
        if box:
            n.projection, n.projection_blend = "BOX", 0.3
        self.links.new(self.vmath("MULTIPLY", vec, (scale, scale, scale)), n.inputs[0])
        return n.outputs["Color"]

    def lum(self, col):
        n = self.new("ShaderNodeRGBToBW")
        self.links.new(col, n.inputs[0])
        return n.outputs[0]

    def gt(self, a, b):
        return self.math("GREATER_THAN", a, b)

    def bsdf(self, **inputs):
        n = self.new("ShaderNodeBsdfPrincipled")
        for k, v in inputs.items():
            s = n.inputs[k]
            if not isinstance(v, bpy.types.NodeSocket) and isinstance(v, tuple) and len(v) == 3 and s.type == "RGBA":
                v = (*v, 1)
            self.put(s, v)
        return n.outputs[0]


def material(name, haze=13000.0):
    """New material; returns (material, N, finish). finish(shader) adds distance haze and wires the output."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    g = N(m.node_tree)

    def finish(shader):
        out = g.new("ShaderNodeOutputMaterial")
        if not haze:
            g.links.new(shader, out.inputs[0])
            return m
        geo = g.new("ShaderNodeNewGeometry")
        cam = g.new("ShaderNodeCameraData")
        fac = g.math("SUBTRACT", 1.0, g.math("POWER", 2.718, g.math("DIVIDE", g.math("MULTIPLY", cam.outputs["View Distance"], -1.0), haze)))
        fac = g.math("MULTIPLY", fac, 0.8)
        toward = g.math("MAXIMUM", g.math("MULTIPLY", g.vmath("DOT_PRODUCT", geo.outputs["Incoming"], tuple(SUN), out="Value"), -1.0), 0.0)
        col = g.mix(g.math("POWER", toward, 3.0), HAZE_NEAR, HAZE_FAR)
        em = g.new("ShaderNodeEmission")
        g.put(em.inputs[0], col)
        em.inputs[1].default_value = 1.0
        mx = g.new("ShaderNodeMixShader")
        g.put(mx.inputs[0], fac)
        g.links.new(shader, mx.inputs[1])
        g.links.new(em.outputs[0], mx.inputs[2])
        g.links.new(mx.outputs[0], out.inputs[0])
        return m

    return m, g, finish
