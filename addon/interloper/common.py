"""What the parts of the add-on share: the look of buttons and panels, a short hand for node trees, and where Blender keeps its curves."""
import traceback

import bpy


def bags(action):
    """Everything in an action that holds curves."""
    if hasattr(action, "layers"):
        return [b for l in action.layers for s in l.strips for b in s.channelbags]
    return [action]


class B:
    """Short hand for wiring a node tree. Values may be numbers, tuples or sockets."""

    def __init__(self, tree):
        self.t, self.x = tree, 0

    def new(self, kind, **props):
        n = self.t.nodes.new(kind)
        for k, v in props.items():
            setattr(n, k, v)
        self.x += 1
        n.location = ((self.x % 14) * 190, -(self.x // 14) * 330)
        return n

    def put(self, sock, v):
        if v is None:
            return
        if isinstance(v, bpy.types.NodeSocket):
            self.t.links.new(v, sock)
        elif sock.type == "RGBA":
            v = v if hasattr(v, "__len__") else (v, v, v)
            sock.default_value = (*v[:3], 1)
        elif sock.type == "VECTOR":
            sock.default_value = v if hasattr(v, "__len__") else (v, v, v)
        else:
            sock.default_value = sum(v) / len(v) if hasattr(v, "__len__") and not isinstance(v, str) else v

    def math(self, op, a, b=None, c=None, clamp=False):
        n = self.new("ShaderNodeMath", operation=op, use_clamp=clamp)
        for s, v in zip(n.inputs, (a, b, c)):
            self.put(s, v)
        return n.outputs[0]

    def add(self, a, b): return self.math("ADD", a, b)
    def sub(self, a, b): return self.math("SUBTRACT", a, b)
    def mul(self, a, b): return self.math("MULTIPLY", a, b)
    def lim(self, a): return self.math("ADD", a, 0, clamp=True)

    def vec(self, op, a, b=None, scale=None, out=0):
        n = self.new("ShaderNodeVectorMath", operation=op)
        self.put(n.inputs[0], a)
        if b is not None:
            self.put(n.inputs[1], b)
        if scale is not None:
            self.put(n.inputs["Scale"], scale)
        return n.outputs[out]

    def xyz(self, x=0, y=0, z=0):
        n = self.new("ShaderNodeCombineXYZ")
        for s, v in zip(n.inputs, (x, y, z)):
            self.put(s, v)
        return n.outputs[0]

    def sep(self, v):
        n = self.new("ShaderNodeSeparateXYZ")
        self.put(n.inputs[0], v)
        return n.outputs

    def smooth(self, a, b, v, lo=0., hi=1.):
        n = self.new("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        for s, q in zip(n.inputs, (v, a, b, lo, hi)):
            self.put(s, q)
        return n.outputs[0]

    def range(self, v, a, b, c=0., d=1.):
        n = self.new("ShaderNodeMapRange")
        for s, q in zip(n.inputs, (v, a, b, c, d)):
            self.put(s, q)
        return n.outputs[0]

    def mix(self, f, a, b, mode="MIX", clamp=True):
        n = self.new("ShaderNodeMix", data_type="RGBA", blend_type=mode, clamp_factor=clamp)
        self.put(n.inputs[0], f)
        self.put(n.inputs[6], a)
        self.put(n.inputs[7], b)
        return n.outputs[2]

    def mixf(self, f, a, b):
        n = self.new("ShaderNodeMix", data_type="FLOAT")
        self.put(n.inputs[0], f)
        self.put(n.inputs[2], a)
        self.put(n.inputs[3], b)
        return n.outputs[0]

    def mixv(self, f, a, b):
        n = self.new("ShaderNodeMix", data_type="VECTOR")
        self.put(n.inputs[0], f)
        self.put(n.inputs[4], a)
        self.put(n.inputs[5], b)
        return n.outputs[1]

    def attr(self, name, kind="GEOMETRY"):
        return self.new("ShaderNodeAttribute", attribute_name=name, attribute_type=kind)


class Op:
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        try:
            return self.go(context) or {"FINISHED"}
        except (ValueError, RuntimeError, OSError) as e:
            traceback.print_exc()
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}


class Side:
    bl_space_type, bl_region_type, bl_category = "VIEW_3D", "UI", "Interloper"

    def head(self):
        c = self.layout.column()
        c.use_property_split = True
        c.use_property_decorate = False
        return c
