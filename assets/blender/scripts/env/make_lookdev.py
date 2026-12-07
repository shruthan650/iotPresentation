"""
Stage 1 lookdev: master-material balls, baked to glTF, rendered under lighting presets.

    blender -b --factory-startup -P make_lookdev.py [-- --no-bake] [--presets day,twilight]

Writes:
  assets/blender/source/environment/ENV_Lookdev.blend
      SRC_Lookdev        balls with editable master materials (rp_materials)
      EXPORT_ENV_Lookdev baked copies (plain glTF materials)          -> env_lookdev.glb
      PREVIEW_Only       floor + labels (never exported)
  assets/textures/source/baked/lookdev/T_ENV_Lookdev_<Mat>_{BC,N,ORM}.png
  assets/blender/renders/stage1/lookdev_<preset>.png   (EEVEE, editable masters)
"""
import os
import sys
import math
import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import rp_common as rp  # noqa: E402
import rp_materials as rpm  # noqa: E402
import rp_lighting  # noqa: E402
import rp_bake  # noqa: E402

args = rp.script_args()
DO_BAKE = "--no-bake" not in args
PRESETS = args[args.index("--presets") + 1].split(",") if "--presets" in args else ["day", "twilight"]
BAKE_RES = 1024

rp.reset_scene()
src_col = rp.get_collection("SRC_Lookdev")
exp_col = rp.get_collection("EXPORT_ENV_Lookdev")
prev_col = rp.get_collection("PREVIEW_Only")

P = rpm.PALETTE
# (label, material factory, metres per texture tile)
MATS = [
    ("WoodHull",   lambda n: rpm.kit(n, "Wood_Hull"), 1.2),
    ("WoodMast",   lambda n: rpm.kit(n, "Wood_Mast"), 1.0),
    ("WoodTrim",   lambda n: rpm.kit(n, "Wood_Trim"), 0.8),
    ("PaintRed",   lambda n: rpm.paint(n, P["sunny_red"], wear=0.30), 1.2),
    ("PaintCream", lambda n: rpm.paint(n, P["sunny_cream"], wear=0.15), 1.2),
    ("PaintGold",  lambda n: rpm.paint(n, P["sunny_gold"], wear=0.08), 1.2),
    ("Gold",       lambda n: rpm.metal(n, P["sunny_gold"], roughness=0.28, grunge=0.12), 0.35),
    ("Iron",       lambda n: rpm.metal(n, "#6b6b74", roughness=0.5, grunge=0.25), 0.4),
    ("Canvas",     lambda n: rpm.kit(n, "Canvas"), 0.6),
    ("Rope",       lambda n: rpm.kit(n, "Rope"), 0.25),
    ("Limestone",  lambda n: rpm.kit(n, "Rock_Limestone"), 2.0),
    ("Strata",     lambda n: rpm.kit(n, "Rock_Strata"), 2.0),
    ("MossyRock",  lambda n: rpm.kit(n, "Rock_Mossy"), 1.5),
    ("Sand",       lambda n: rpm.kit(n, "Sand"), 1.5),
    ("Grass",      lambda n: rpm.kit(n, "Grass"), 1.5),
    ("Plaster",    lambda n: rpm.kit(n, "Plaster"), 1.5),
    ("Bark",       lambda n: rpm.kit(n, "Bark"), 1.0),
    ("Paper",      lambda n: rpm.kit(n, "Paper"), 0.8),
]
COLS = 6
SPACING = 1.6


def make_ball(name):
    """Shader ball: sphere + equatorial ring + bevelled pedestal, joined (curvature + edges + cavities)."""
    parts = []
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=0.5, location=(0, 0, 0.75))
    parts.append(bpy.context.active_object)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.5, minor_radius=0.045, major_segments=96, minor_segments=16,
                                     location=(0, 0, 0.75))
    parts.append(bpy.context.active_object)
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=0.38, depth=0.25, location=(0, 0, 0.125))
    ped = bpy.context.active_object
    bev = ped.modifiers.new("Bevel", "BEVEL"); bev.width = 0.03; bev.segments = 3
    rp.apply_all_modifiers(ped)
    parts.append(ped)
    with bpy.context.temp_override(active_object=parts[0], selected_editable_objects=parts, selected_objects=parts):
        bpy.ops.object.join()
    ball = parts[0]
    ball.name = ball.data.name = name
    # bake the joined object's transform into the mesh: origin at the pedestal base (world 0)
    ball.data.transform(ball.matrix_world)
    ball.matrix_world.identity()
    rp.link_only(ball, src_col)
    rp.shade_smooth(ball, 50)
    return ball


balls = []
for i, (label, factory, m_per_tile) in enumerate(MATS):
    r, c = divmod(i, COLS)
    ball = make_ball(f"ENV_Lookdev_{label}_SRC")
    ball.location = (c * SPACING - (COLS - 1) * SPACING / 2, r * SPACING, 0)
    ball.data.uv_layers[0].name = "UVMap"
    rpm.uv_world_scale(ball, m_per_tile, "UVMap")
    rpm.smart_uv(ball, rp_bake.BAKE_UV, margin=0.006, make_active=False)
    mat = factory(f"M_ENV_Lookdev_{label}")
    ball.data.materials.append(mat)
    ball["rp_allow_nonmanifold"] = True  # joined closed parts share no edges; torus/sphere intersect visually only
    balls.append((label, ball))

# floor for previews (not exported)
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 1.6, 0))
floor = bpy.context.active_object
floor.name = "TST_Preview_Floor"
floor.scale = (14, 9, 1)
fm = rp.make_material("M_TST_Floor", base=(0.32, 0.34, 0.37), roughness=0.8)
floor.data.materials.append(fm)
rp.link_only(floor, prev_col)

# ---------------------------------------------------------------- bake → export copies
if DO_BAKE:
    tex_dir = os.path.join(rp.TEX_SOURCE_DIR, "baked", "lookdev")
    for label, ball in balls:
        exp = rp_bake.bake_to_gltf(ball, exp_col, f"T_ENV_Lookdev_{label}", res=BAKE_RES, tex_dir=tex_dir,
                                   mat_name=f"M_ENV_LookdevBaked_{label}")
        exp.location = ball.location
    exp_col.hide_render = True  # renders show the editable masters; the baked copies are judged in Three.js

# camera lives in the export collection too, so Three.js can frame the exact same shot (?cam=gltf)
cam = rp.look_at_camera("CAM_Lookdev", (0.0, SPACING - 10.5, 4.2), (0.0, SPACING + 0.1, 0.45), lens=38)
exp_col.objects.link(cam)
bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y = 1600, 900

rp.report(list(exp_col.all_objects) or [b for _, b in balls], "ENV_Lookdev",
          out_json=os.path.join(rp.RENDERS_DIR, "stage1", "ENV_Lookdev_report.json"))
rp.save_blend(os.path.join(rp.SOURCE_DIR, "environment", "ENV_Lookdev.blend"))

# ---------------------------------------------------------------- renders
rp.setup_preview_render(res=(1600, 900), samples=64)
scn = bpy.context.scene
try:
    scn.eevee.use_shadows = True
    scn.eevee.use_raytracing = True
except AttributeError:
    pass
for preset in PRESETS:
    rp_lighting.apply(preset)
    rp.render_to(os.path.join(rp.RENDERS_DIR, "stage1", f"lookdev_{preset}.png"))
