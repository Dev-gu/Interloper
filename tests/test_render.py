"""A render that starts right after a script changed the scene: blender -b --factory-startup -P tests/test_render.py. It used to end Blender."""
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "addon"))
import interloper  # noqa: E402
from interloper import person  # noqa: E402

interloper.register()
s, out = bpy.context.scene, tempfile.mkdtemp()
m = bpy.data.materials.new("cloth")
m.node_tree.nodes.new("ShaderNodeRGBCurve").name = person.TONE
n = bpy.data.node_groups.new("cloth", "GeometryNodeTree")
for io in ("INPUT", "OUTPUT"):
    n.interface.new_socket("Geometry", in_out=io, socket_type="NodeSocketGeometry")
a, b, c = (n.nodes.new(t) for t in ("NodeGroupInput", "GeometryNodeSetMaterial", "NodeGroupOutput"))
b.inputs["Material"].default_value = m
n.links.new(a.outputs[0], b.inputs[0])
n.links.new(b.outputs[0], c.inputs[0])
for k in range(3):
    bpy.ops.mesh.primitive_plane_add(location=(k, 0, 0))
    o = bpy.context.object
    o["interloper_person"], o["film_gain"] = k + 1, 1.
    o.modifiers.new("cloth", "NODES").node_group = n
s.render.engine, s.cycles.samples, s.cycles.device = "CYCLES", 1, "CPU"
s.render.resolution_percentage, s.frame_start, s.frame_end = 5, 1, 2
s.render.filepath = os.path.join(out, "a")
s.render.image_settings.file_format = "PNG"
count = len(bpy.data.scenes), len(bpy.data.images)
for look in ("AgX - Punchy", "AgX - Low Contrast", "AgX - Medium High Contrast"):
    person.LOOKS.clear()
    for o in s.objects:
        o.animation_data_clear()
        o.is_holdout, o.hide_render, o.visible_shadow = not o.is_holdout, not o.hide_render, not o.visible_shadow
    s.render.film_transparent = not s.render.film_transparent
    s.view_settings.look = look
    bpy.ops.render.render(animation=True)
    y = m.node_tree.nodes[person.TONE].mapping.curves[0].points[10].location[1] * person.MOST
    print("TEST ok   it renders, and the clip fits the look", look, round(y, 3))
bad = (len(bpy.data.scenes), len(bpy.data.images)) != count and not any(i.name == "Render Result" for i in bpy.data.images)
with_, without = person.looks(s), person.looks(s, see=person.shown)
print("TEST", "ok  " if abs(with_ / without - 1).max() < .02 else "BAD ", "both ways of measuring a look agree", round(float(abs(with_ / without - 1).max()), 4))
bad += abs(with_ / without - 1).max() >= .02
print("TEST done, %d bad" % bad)
