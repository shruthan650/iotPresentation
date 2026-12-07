"""
Stage 2d — Fishman bubble coat (plan §2 'Bubble coat'): separate on-demand GLB.

    blender -b --factory-startup -P sunny_bubble.py

SHP_SunnyBubble_Shell_LOD0: ellipsoid around the whole Sunny (incl. mast + figurehead), origin at its
centre so the clip scales from the middle. Material is a glTF-portable placeholder (alpha blend, low
roughness); the Three.js runtime swaps in the thin-film / fresnel bubble shader shared with Fishman.
Clip SHP_Bubble_Form (2 s): scale 0 → 1.08 → 0.97 → 1.0 with a slight vertical wobble.
"""
import os
import sys
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
sys.path.insert(0, HERE)
import rp_common as rp  # noqa: E402
import rp_lighting  # noqa: E402

rp.reset_scene()
COL = rp.get_collection("EXPORT_SHP_SunnyBubble")
FPS = bpy.context.scene.render.fps

# ship bounds (Blender, from shp_sunny validation): x ±7.4, y −9.9…+13.4 (bow), z −2.3…+23.3
cx, cy, cz = 0.0, 1.7, 10.4
rx, ry, rz = 10.5, 15.0, 15.2

bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5, radius=1.0, location=(0, 0, 0))
b = bpy.context.active_object
b.name = b.data.name = "SHP_SunnyBubble_Shell_LOD0"
rp.link_only(b, COL)
b.data.transform(__import__("mathutils").Matrix.Diagonal((rx, ry, rz, 1.0)))
for p in b.data.polygons:
    p.use_smooth = True
b.data.uv_layers.new(name="UVMap")
b.location = (cx, cy, cz)

mat = rp.make_material("M_SHP_Bubble", base=(0.85, 0.95, 1.0), roughness=0.04, double_sided=True)
bsdf = mat.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Alpha"].default_value = 0.18
try:
    mat.surface_render_method = "BLENDED"
except AttributeError:
    pass
try:
    mat.blend_method = "BLEND"
except AttributeError:
    pass
b.data.materials.append(mat)
b["rp_runtime_material"] = "bubble_thinfilm"   # → extras: Three.js swaps the shader

# clip: scale-in with overshoot + wobble
for f, sc in ((1, (0.0, 0.0, 0.0)), (int(0.9 * FPS), (1.08, 1.08, 1.02)), (int(1.4 * FPS), (0.97, 0.97, 1.03)), (2 * FPS, (1.0, 1.0, 1.0))):
    b.scale = sc
    b.keyframe_insert("scale", frame=f)
rp.push_clip(b, "SHP_Bubble_Form")
b.scale = (1, 1, 1)
b["rp_allow_scale"] = True  # animated scale is intentional
# the exporter takes the node's REST transform from the scene's current frame (stashed clips are
# evaluated there): park on the last frame so the rest pose is the fully formed bubble, not scale 0
bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 2 * FPS
bpy.context.scene.frame_set(2 * FPS)

rp.report(list(COL.objects), "SHP_SunnyBubble", out_json=os.path.join(rp.RENDERS_DIR, "stage2", "bubble_report.json"))
rp.save_blend(os.path.join(rp.SOURCE_DIR, "ship", "SHP_SunnyBubble.blend"))
