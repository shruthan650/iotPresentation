"""
Render the existing lookdev scene under lighting presets (no rebuild / rebake).

    blender -b assets/blender/source/environment/ENV_Lookdev.blend -P render_lookdev_presets.py -- day,haze,painterly,twilight,underwater
"""
import os
import sys
import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import rp_common as rp  # noqa: E402
import rp_lighting  # noqa: E402

presets = (rp.script_args() or ["day,haze,painterly,twilight,underwater"])[0].split(",")
bpy.data.collections["EXPORT_ENV_Lookdev"].hide_render = True
rp.setup_preview_render(res=(1600, 900), samples=64)
bpy.context.scene.camera = bpy.data.objects["CAM_Lookdev"]
for p in presets:
    rp_lighting.apply(p)
    rp.render_to(os.path.join(rp.RENDERS_DIR, "stage1", f"lookdev_{p}.png"))
