"""
Blender-side ocean reference (Stage 1). The shipped ocean is the Three.js runtime shader
(tools/viewer/env/ocean.js); this scene gives Blender a matching sea for framing camera shots
in Stage 6 and a lookdev reference render.

    blender -b --factory-startup -P make_ocean_lookdev.py [-- day]
Writes assets/blender/source/environment/ENV_OceanLookdev.blend + renders/stage1/ocean_blender_<preset>.png
"""
import os
import sys
import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import rp_common as rp  # noqa: E402
import rp_materials as rpm  # noqa: E402
import rp_lighting  # noqa: E402

preset = (rp.script_args() or ["day"])[0]
rp.reset_scene()
col = rp.get_collection("PREVIEW_Ocean")

# Ocean modifier tuned to the 'sea' Gerstner set scale (dominant swell ~60 m, chop ~4-10 m)
bpy.ops.mesh.primitive_plane_add(size=2)
sea = bpy.context.active_object
sea.name = "ENV_Ocean_Preview"
rp.link_only(sea, col)
oc = sea.modifiers.new("Ocean", "OCEAN")
oc.geometry_mode = "GENERATE"
oc.size = 1.0
oc.spatial_size = 200
oc.repeat_x = oc.repeat_y = 6
oc.resolution = 14
oc.wave_scale = 1.1
oc.choppiness = 0.9
oc.wind_velocity = 11
oc.use_foam = True
oc.foam_layer_name = "foam"
oc.time = 20
for p in sea.data.polygons:
    p.use_smooth = True

mat = rpm.water_preview("M_ENV_OceanPreview")
nt = mat.node_tree
bsdf = nt.nodes["Principled BSDF"]
# deep/shallow + foam from the modifier's foam attribute, palette from the preset
pr = rp_lighting.load_presets()[preset]
att = nt.nodes.new("ShaderNodeAttribute"); att.attribute_name = "foam"; att.location = (-700, 300)
ramp = nt.nodes.new("ShaderNodeValToRGB"); ramp.location = (-450, 300)
ramp.color_ramp.elements[0].position = 0.78
ramp.color_ramp.elements[1].position = 0.86
nt.links.new(att.outputs["Fac"], ramp.inputs["Fac"])
mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.location = (-150, 300)
mix.inputs["A"].default_value = rpm.hex_lin(pr["ocean"]["deep"])
mix.inputs["B"].default_value = rpm.hex_lin(pr["ocean"]["foam"])
nt.links.new(ramp.outputs["Color"], mix.inputs["Factor"])
nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
rough = nt.nodes.new("ShaderNodeMapRange"); rough.location = (-150, 0)
rough.inputs["To Min"].default_value = 0.06; rough.inputs["To Max"].default_value = 0.85
nt.links.new(ramp.outputs["Color"], rough.inputs["Value"])
nt.links.new(rough.outputs["Result"], bsdf.inputs["Roughness"])
sea.data.materials.append(mat)

# ship-sized proxy for scale (25 x 15 m), same as the Three.js environment page
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 1.2))
box = bpy.context.active_object
box.name = "TST_ShipProxy"
box.scale = (15, 25, 6)
box.data.materials.append(rp.make_material("M_TST_ShipProxy", base=(0.27, 0.11, 0.035), roughness=0.7))
rp.link_only(box, col)

rp.save_blend(os.path.join(rp.SOURCE_DIR, "environment", "ENV_OceanLookdev.blend"))
rp.setup_preview_render(res=(1600, 900), samples=64)
rp_lighting.apply(preset)
# matches environment.js 'deck' view: three (-60, 22, 70)->(0,4,0)  =>  blender (x, -z, y)
rp.look_at_camera("CAM_OceanDeck", (-60, -70, 22), (0, 0, 4), lens=38.6)
rp.render_to(os.path.join(rp.RENDERS_DIR, "stage1", f"ocean_blender_{preset}.png"))
