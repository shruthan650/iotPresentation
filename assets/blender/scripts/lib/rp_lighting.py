"""
Apply a lighting preset (assets/data/lighting_presets.json) to the current Blender scene.
The same JSON drives the Three.js side (tools/viewer, ?preset=<name>), so lookdev matches.

    import rp_lighting
    rp_lighting.apply("day")
"""
import os
import json
import bpy
from mathutils import Vector
import rp_common as rp

PRESETS_PATH = os.path.join(rp.DATA_DIR, "lighting_presets.json")


def load_presets():
    with open(PRESETS_PATH) as f:
        return json.load(f)["presets"]


def tone_mapping():
    with open(PRESETS_PATH) as f:
        return json.load(f).get("tone_mapping", {}).get("blender", "AgX")


def _hex_lin(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def apply(name, hdri_res="2k", background_visible=True):
    p = load_presets()[name]
    scn = bpy.context.scene
    world = bpy.data.worlds.get("WORLD_Preset") or bpy.data.worlds.new("WORLD_Preset")
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld"); out.location = (400, 0)
    bg = nt.nodes.new("ShaderNodeBackground"); bg.location = (150, 0)
    env = nt.nodes.new("ShaderNodeTexEnvironment"); env.location = (-200, 0)
    fname = p["hdri_file_2k"] if hdri_res == "2k" else p["hdri_file"]
    path = os.path.join(rp.TEX_SOURCE_DIR, "hdri", "processed", fname)
    env.image = bpy.data.images.load(path, check_existing=True)
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = p["env_strength"]
    if not background_visible:
        # camera sees a flat sky-horizon colour, lighting still from the HDRI
        lp = nt.nodes.new("ShaderNodeLightPath"); lp.location = (-200, 250)
        flat = nt.nodes.new("ShaderNodeBackground"); flat.location = (150, 200)
        flat.inputs["Color"].default_value = (*_hex_lin(p["sky"]["horizon"]), 1)
        mix = nt.nodes.new("ShaderNodeMixShader"); mix.location = (300, 100)
        nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
        nt.links.new(bg.outputs["Background"], mix.inputs[1])
        nt.links.new(flat.outputs["Background"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    else:
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    scn.world = world

    sun = bpy.data.objects.get("WORLD_Sun")
    if sun is None:
        sun = bpy.data.objects.new("WORLD_Sun", bpy.data.lights.new("WORLD_Sun", "SUN"))
        scn.collection.objects.link(sun)
    sun.data.energy = p["sun_strength_blender"]
    sun.data.color = _hex_lin(p["sun_color"])
    sun.data.angle = 0.02
    d = Vector(p["sun_dir_blender"]).normalized()
    sun.rotation_euler = d.to_track_quat("Z", "Y").to_euler()  # lamp +Z toward the sun → shines along -d

    vs = scn.view_settings
    vs.view_transform = tone_mapping()
    # preset exposure is a linear multiplier (= Three.js toneMappingExposure); Blender wants stops
    import math
    vs.exposure = math.log2(max(p["exposure"], 1e-3))
    rp.log(f"lighting preset '{name}' applied (hdri {fname})")
    return p
