"""
Stage 0 pipeline test asset. Exercises every path the real assets will use:
  bevelled/subdivided geometry, UVs, image textures (BC + N + ORM), PBR params,
  a morph target, two named animation clips, GPU-instanced repeats, custom extras.

    blender -b -P make_pipeline_test.py
Outputs:
    assets/blender/source/tests/TST_Pipeline.blend
    assets/textures/source/tests/T_TST_Cube_{BC,N,ORM}.png
    assets/blender/renders/stage0/TST_Pipeline_preview.png
"""
import os
import sys
import math
import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import rp_common as rp  # noqa: E402

rp.reset_scene()
col = rp.get_collection("EXPORT_TST_Pipeline")

# ---------------------------------------------------------------- textures (generated, saved as source PNGs)
tex_dir = os.path.join(rp.TEX_SOURCE_DIR, "tests")
os.makedirs(tex_dir, exist_ok=True)


def make_image(name, gen_type, color, non_color, size=1024):
    img = bpy.data.images.new(name, size, size, alpha=False)
    img.generated_type = gen_type
    img.generated_color = color
    path = os.path.join(tex_dir, name + ".png")
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    img.source = "FILE"
    img.filepath = path
    img.reload()
    if non_color:
        img.colorspace_settings.name = "Non-Color"
    return img


import numpy as np  # bundled with Blender


def write_pixels(img, rgba):
    """rgba: float32 array (H, W, 4). Saves to the image's file path."""
    img.pixels.foreach_set(rgba.astype(np.float32).ravel())
    img.save()


img_bc = make_image("T_TST_Cube_BC", "COLOR_GRID", (1, 1, 1, 1), False)
img_n = make_image("T_TST_Cube_N", "BLANK", (0.5, 0.5, 1.0, 1.0), True)
img_orm = make_image("T_TST_Cube_ORM", "BLANK", (1.0, 0.55, 0.0, 1.0), True)

# Non-uniform maps so the normal/ORM paths are really exercised (prune bakes solid textures to factors).
S = img_n.size[0]
u, v = np.meshgrid(np.linspace(0, 1, S), np.linspace(0, 1, S))
f = 16 * np.pi  # 8 rivet-like bumps per side
h_du = np.cos(u * f) * np.sin(v * f) * 0.35
h_dv = np.sin(u * f) * np.cos(v * f) * 0.35
n = np.stack([-h_du, -h_dv, np.ones_like(u)], -1)
n /= np.linalg.norm(n, axis=-1, keepdims=True)
write_pixels(img_n, np.concatenate([n * 0.5 + 0.5, np.ones((S, S, 1))], -1))
# ORM: AO darkens in bump valleys, roughness gradient 0.25→0.85 across U, metal stripe band in V
ao = 0.75 + 0.25 * (np.sin(u * f) * np.sin(v * f) * 0.5 + 0.5)
rough = 0.25 + 0.6 * u
metal = ((v > 0.45) & (v < 0.55)).astype(np.float32)
write_pixels(img_orm, np.stack([ao, rough, metal, np.ones_like(u)], -1))

# ---------------------------------------------------------------- material (glTF-exportable node layout)
mat = rp.make_material("M_TST_Cube")
nt = mat.node_tree
bsdf = nt.nodes["Principled BSDF"]
t_bc = nt.nodes.new("ShaderNodeTexImage"); t_bc.image = img_bc; t_bc.location = (-700, 300)
t_orm = nt.nodes.new("ShaderNodeTexImage"); t_orm.image = img_orm; t_orm.location = (-700, 0)
t_n = nt.nodes.new("ShaderNodeTexImage"); t_n.image = img_n; t_n.location = (-700, -300)
sep = nt.nodes.new("ShaderNodeSeparateColor"); sep.location = (-400, 0)
nmap = nt.nodes.new("ShaderNodeNormalMap"); nmap.location = (-400, -300)
nt.links.new(t_bc.outputs["Color"], bsdf.inputs["Base Color"])
nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
rp.link_occlusion(mat, sep.outputs["Red"])
nt.links.new(t_n.outputs["Color"], nmap.inputs["Color"])
nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

mat_gold = rp.make_material("M_TST_Gold", base=(0.95, 0.72, 0.18), metallic=1.0, roughness=0.35)

# ---------------------------------------------------------------- hero cube (1 m, bevelled + subdivided)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.5))
cube = bpy.context.active_object
cube.name = cube.data.name = "TST_Pipeline_Cube_LOD0"
rp.link_only(cube, col)
bev = cube.modifiers.new("Bevel", "BEVEL"); bev.width = 0.06; bev.segments = 4
sub = cube.modifiers.new("Subsurf", "SUBSURF"); sub.levels = sub.render_levels = 1
rp.apply_all_modifiers(cube)
rp.shade_smooth(cube)
cube.data.materials.append(mat)
cube["lod"] = 0
cube["rp_asset"] = "TST_Pipeline"

# morph target + clip "TST_Squash"
cube.shape_key_add(name="Basis")
sk = cube.shape_key_add(name="Squash")
for v in sk.data:
    v.co.z = v.co.z * 0.6
    v.co.x *= 1.2
    v.co.y *= 1.2
keys = cube.data.shape_keys
for f, val in ((1, 0.0), (15, 1.0), (30, 0.0)):
    sk.value = val
    sk.keyframe_insert("value", frame=f)
sk.value = 0.0
rp.push_clip(keys, "TST_Squash")

# object clip "TST_Spin"
cube.rotation_euler = (0, 0, 0)
cube.keyframe_insert("rotation_euler", frame=1)
cube.rotation_euler = (0, 0, math.tau)
cube.keyframe_insert("rotation_euler", frame=60)
rp.push_clip(cube, "TST_Spin")
cube.rotation_euler = (0, 0, 0)

# ---------------------------------------------------------------- GPU-instanced studs (shared mesh)
parent = bpy.data.objects.new("TST_Pipeline_Studs", None)
col.objects.link(parent)
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.05, segments=16, ring_count=8)
proto = bpy.context.active_object
proto.data.name = "TST_Pipeline_Stud"
proto.data.materials.append(mat_gold)
rp.shade_smooth(proto)
stud_mesh = proto.data
bpy.data.objects.remove(proto)
for i in range(12):
    a = i / 12 * math.tau
    o = bpy.data.objects.new(f"TST_Pipeline_Stud_{i:02d}", stud_mesh)
    o.location = (math.cos(a) * 0.9, math.sin(a) * 0.9, 0.05)
    o.parent = parent
    o["rp_instance_of"] = "TST_Pipeline_Stud"
    col.objects.link(o)

# ground plane for preview only (not exported)
prev_col = rp.get_collection("PREVIEW_Only")
bpy.ops.mesh.primitive_plane_add(size=6)
ground = bpy.context.active_object
ground.name = "TST_Preview_Ground"
rp.link_only(ground, prev_col)

bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 60
bpy.context.scene.frame_set(1)

# ---------------------------------------------------------------- report, save, render
rp.report(list(col.all_objects), "TST_Pipeline",
          out_json=os.path.join(rp.RENDERS_DIR, "stage0", "TST_Pipeline_report.json"))
rp.save_blend(os.path.join(rp.SOURCE_DIR, "tests", "TST_Pipeline.blend"))

rp.setup_preview_render(res=(960, 540), samples=16)
rp.add_studio_lighting()
rp.look_at_camera("TST_Cam", (3.0, -3.2, 2.2), (0, 0, 0.45), lens=45)
rp.render_to(os.path.join(rp.RENDERS_DIR, "stage0", "TST_Pipeline_preview.png"))
