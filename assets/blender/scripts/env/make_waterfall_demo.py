"""
Stage 3 — waterfall kit demo: limestone cliff + 2 falls + pools (validates generator → extras → runtime shader).

    blender -b --factory-startup -P make_waterfall_demo.py
Writes ENV_WaterfallDemo.blend (EXPORT_ENV_WaterfallDemo) + renders/stage3/waterfall_preview.png
"""
import os
import sys
import bpy
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
import rp_common as rp  # noqa: E402
import rp_materials as rpm  # noqa: E402
import rp_vcol  # noqa: E402
import rp_waterfall as wf  # noqa: E402
import rp_lighting  # noqa: E402

rp.reset_scene()
COL = rp.get_collection("EXPORT_ENV_WaterfallDemo")

# cliff: displaced, terraced box (limestone), face toward −Y
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
cliff = bpy.context.active_object
cliff.name = cliff.data.name = "ENV_WaterfallDemo_Cliff"
rp.link_only(cliff, COL)
cliff.data.transform(Matrix.Translation((0, 6, 14)) @ Matrix.Diagonal((34, 12, 28, 1)))
sub = cliff.modifiers.new("Sub", "SUBSURF"); sub.levels = 4; sub.subdivision_type = "SIMPLE"
tex = bpy.data.textures.new("tx_cliff", "CLOUDS"); tex.noise_scale = 4.0
dm = cliff.modifiers.new("Disp", "DISPLACE"); dm.texture = tex; dm.strength = 1.6; dm.texture_coords = "GLOBAL"
rp.apply_all_modifiers(cliff)
dec = cliff.modifiers.new("Dec", "DECIMATE"); dec.ratio = 9000 / (len(cliff.data.polygons) * 2)
rp.apply_all_modifiers(cliff)
rp.shade_smooth(cliff, 45)
mat = rp_vcol.use_in_material(rpm.kit("M_ENV_RockLimestone", "Rock_Limestone"))
cliff.data.materials.append(mat)
rpm.smart_uv(cliff, "UVMap", make_active=True)
rpm.uv_world_scale(cliff, 3.0, "UVMap")
rp_vcol.ao_to_vcol(cliff, samples=16, distance=4.0, ground_z=0.0)
cliff["rp_allow_nonmanifold"] = True

# falls pour off the cliff lip (front face at y≈0), arc out and drop
fall_a = wf.ribbon("ENV_WaterfallDemo_FallA", COL, path=[(-7, 0.2, 27.5), (-7, -1.2, 26), (-7, -2.6, 14), (-7, -3.2, 0.3)],
                   w_top=3.0, w_bottom=5.0, facing=(0, -1, 0))
fall_b = wf.ribbon("ENV_WaterfallDemo_FallB", COL, path=[(8, 0.2, 21.0), (8, -0.9, 19.5), (8, -2.0, 10), (8, -2.5, 0.3)],
                   w_top=1.8, w_bottom=3.2, facing=(0, -1, 0))
pool_a = wf.pool("ENV_WaterfallDemo_PoolA", COL, center=(-7, -3.4, 0.0), radius=4.5)
pool_b = wf.pool("ENV_WaterfallDemo_PoolB", COL, center=(8, -2.7, 0.0), radius=3.0)
for o in (fall_a, fall_b, pool_a, pool_b):
    rpm.smart_uv  # UVs authored by the generators (scroll space), keep them

rp.report(list(COL.objects), "ENV_WaterfallDemo", out_json=os.path.join(rp.RENDERS_DIR, "stage3", "waterfall_report.json"))
rp.save_blend(os.path.join(rp.SOURCE_DIR, "environment", "ENV_WaterfallDemo.blend"))

bpy.ops.mesh.primitive_plane_add(size=120, location=(0, -10, -0.02))
g = bpy.context.active_object; g.name = "TST_Preview_Sea"
g.data.materials.append(rpm.water_preview("M_TST_SeaPreview"))
rp.link_only(g, rp.get_collection("PREVIEW_Only"))
rp.setup_preview_render(res=(1600, 900), samples=48)
rp_lighting.apply("haze")
rp.look_at_camera("CAM_Falls", (14, -46, 10), (0, 0, 12), lens=32)
rp.render_to(os.path.join(rp.RENDERS_DIR, "stage3", "waterfall_preview.png"))
