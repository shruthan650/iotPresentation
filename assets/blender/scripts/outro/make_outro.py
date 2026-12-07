"""
Phase 3 — the Roger Pirates ending, built and rendered entirely in Blender (EEVEE, 1920×1080, 30 fps, H.264 MP4).

    blender -b --factory-startup -P make_outro.py                 # build OUTRO_Ending.blend + render the MP4
    blender -b --factory-startup -P make_outro.py -- --stills     # build + render review stills only (960×540 PNG)

Lightweight scene "OUTRO_World" (reuses the completed assets — nothing is remodelled):
  · Elbaf (appended EXPORT_ISL_Elbaf, incl. its archipelago, waterfalls, cloud banks) + kit trees at its spawns
  · the Thousand Sunny, LOD0 only, at the exact pose the website leaves it after the last slide (route.json
    timeline "present_elbaf": ship hold position + yaw, display scale route.json ship.scale)
  · the shared sky moons, a static ocean plane (no simulation), ~40 instanced kit clouds, the "twilight" preset
Camera: frame 1 = the website's view after the scroll rolls up (route.json follow_presets.high_34 behind the ship,
vertical fov 40°). It then glides DIAGONALLY UP AND TO THE RIGHT (camera-right + world-up, with a slight pull-back)
over 8.5 s on eased Bézier keys; the orientation only eases a few degrees so the ship and Elbaf stay in frame while
they shrink.
Edit scene "OUTRO_Edit" (video sequencer): the world shot fades to a dark background → THE END (Pirata One) fades in,
holds 3.5 s, fades out with the background to complete black.
Writes  assets/blender/source/outro/OUTRO_Ending.blend
        assets/blender/renders/outro/roger_pirates_outro.mp4   (+ stills/*.png with --stills)
"""
import os
import sys
import json
import math
import random
import bpy
from mathutils import Vector, Matrix, Quaternion

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import rp_common as rp  # noqa: E402
import rp_materials as rpm  # noqa: E402
import rp_lighting  # noqa: E402

ARGS = rp.script_args()
STILLS = "--stills" in ARGS
FPS = 30
# ---- timeline (frames, 30 fps)
MOVE_END = 255            # camera move: frames 1 → 255 (8.5 s)
DARK_IN = (200, 262)      # world fades to the dark background
TITLE_IN = (276, 306)     # THE END fades in (1 s)
TITLE_HOLD_END = 411      # held fully visible 306 → 411 = 3.5 s
BLACK = (411, 456)        # title + background fade to complete black (1.5 s)
LAST = 475                # ~0.6 s of black to finish
WORLD_END = 265           # the 3D shot is no longer needed once fully dark
DARK_BG = (0.028, 0.030, 0.045, 1)
TITLE_COLOR = (0.94, 0.80, 0.47, 1)

OUT_DIR = os.path.join(rp.RENDERS_DIR, "outro")
os.makedirs(OUT_DIR, exist_ok=True)


def b_from_three(p):                      # three (x, y, z) → Blender (x, −z, y)
    return Vector((p[0], -p[2], p[1]))


route = json.load(open(os.path.join(rp.DATA_DIR, "route.json")))
SS = route["ship"]["scale"]
hold = next(e for e in route["animatic"]["timeline"] if e["name"] == "present_elbaf")["ship"]
SHIP_POS, SHIP_YAW = b_from_three(hold["pos"]), hold["yaw"]
fp = route["follow_presets"]["high_34"]
ELBAF = route["islands"]["elbaf"]

# ------------------------------------------------------------------------------------------------- world scene
rp.reset_scene()
world_scene = bpy.context.scene
world_scene.name = "OUTRO_World"
COL = rp.get_collection("OUTRO_Assets")


def append_collection(blend, name):
    with bpy.data.libraries.load(os.path.join(rp.SOURCE_DIR, blend), link=False) as (src, dst):
        dst.collections = [name]
    c = dst.collections[0]
    COL.children.link(c)
    return c


def root_under(coll, name, matrix):
    e = bpy.data.objects.new(name, None); COL.objects.link(e)
    e.matrix_world = matrix
    for o in list(coll.all_objects):
        if o.parent is None:
            o.parent = e
    return e


# Elbaf (+ kit trees at its spawn empties)
elbaf = append_collection("islands/ISL_Elbaf.blend", "EXPORT_ISL_Elbaf")
root_under(elbaf, "OUTRO_Elbaf", Matrix.Translation(b_from_three(ELBAF["position"])) @ Matrix.Rotation(ELBAF["rotation_y"], 4, "Z"))
bpy.context.view_layer.update()
spawns = [o for o in elbaf.all_objects if o.get("rp_instance_of")]
want = {o["rp_instance_of"] + "_LOD0" for o in spawns}
with bpy.data.libraries.load(os.path.join(rp.SOURCE_DIR, "environment", "ENV_Trees.blend"), link=False) as (src, dst):
    dst.objects = [n for n in src.objects if n in want]
protos = {o.name.replace("_LOD0", ""): o for o in dst.objects if o}
TREES = rp.get_collection("OUTRO_Trees", COL)
for e in spawns:
    p = protos.get(e["rp_instance_of"])
    if p:
        t = bpy.data.objects.new(f"OUTRO_{e.name}", p.data); TREES.objects.link(t); t.matrix_world = e.matrix_world.copy()

# The Thousand Sunny (LOD0 only) at the website's final pose
ship = append_collection("ship/SHP_Sunny.blend", "EXPORT_SHP_Sunny")
for o in list(ship.all_objects):
    if not o.name.endswith("_LOD0"):
        bpy.data.objects.remove(o)
root_under(ship, "OUTRO_Ship", Matrix.Translation(SHIP_POS) @ Matrix.Rotation(SHIP_YAW, 4, "Z") @ Matrix.Scale(SS, 4))

# Camera: frame 1 = website follow cam (three: ship + offset.applyAxisAngle(up, yaw); look = ship + fwd·ahead + 6 up)
off = Matrix.Rotation(SHIP_YAW, 3, "Z") @ b_from_three(fp["offset"])
fwd = Vector((-math.sin(SHIP_YAW), math.cos(SHIP_YAW), 0))
cam_start = SHIP_POS + off
look_start = SHIP_POS + fwd * fp["look_ahead"] + Vector((0, 0, 6))
cd = bpy.data.cameras.new("CAM_Outro"); cd.sensor_fit = "VERTICAL"; cd.angle_y = math.radians(40)
cd.clip_start, cd.clip_end = 0.8, 60000
cam = bpy.data.objects.new("CAM_Outro", cd); COL.objects.link(cam)
world_scene.camera = cam


def look_quat(pos, target):
    return (target - pos).to_track_quat("-Z", "Y")


q0 = look_quat(cam_start, look_start)
right = q0 @ Vector((1, 0, 0)); right.z = 0; right.normalize()
back = -fwd
# the mandatory move: noticeably RIGHT + UP (+ a little back so everything recedes)
cam_end = cam_start + right * 330 + Vector((0, 0, 380)) + back * 220
# keep the same heading; only let the aim drift down/right a little so ship + island stay framed while shrinking
look_end = look_start + fwd * 240 + right * 120          # aim eases ahead toward Elbaf: gentle pitch-down, ship stays framed
q1 = look_quat(cam_end, look_end)
if q0.dot(q1) < 0:
    q1.negate()
cam.rotation_mode = "QUATERNION"
for f, p, q in ((1, cam_start, q0), (MOVE_END, cam_end, q1)):
    cam.location = p; cam.rotation_quaternion = q
    cam.keyframe_insert("location", frame=f); cam.keyframe_insert("rotation_quaternion", frame=f)
for fc in cam.animation_data.action.fcurves if hasattr(cam.animation_data.action, "fcurves") else []:
    for k in fc.keyframe_points:
        k.interpolation = "BEZIER"; k.handle_left_type = k.handle_right_type = "AUTO_CLAMPED"; k.easing = "EASE_IN_OUT"
rp.log(f"camera {tuple(round(v) for v in cam_start)} → {tuple(round(v) for v in cam_end)}  "
       f"(right {330} m, up {380} m, back {220} m; aim drift {math.degrees(q0.rotation_difference(q1).angle):.1f}°)")

# sky moons (the website keeps their root at the camera; here: at the camera's start)
moons = append_collection("environment/ENV_Moons.blend", "EXPORT_ENV_Moons")
for o in moons.all_objects:
    if o.parent is None:
        o.location = cam_start

# instanced kit clouds (the camera rises through their layer)
with bpy.data.libraries.load(os.path.join(rp.SOURCE_DIR, "environment", "ENV_Clouds.blend"), link=False) as (src, dst):
    dst.objects = [n for n in src.objects if n.endswith("_LOD1")]
cloud_meshes = [o.data for o in dst.objects if o]
CLOUDS = rp.get_collection("OUTRO_Clouds", COL)
rng = random.Random(7)
centre = b_from_three(ELBAF["position"])
for i in range(46):
    a = rng.uniform(0, math.tau); d = rng.uniform(900, 4200)
    c = bpy.data.objects.new(f"OUTRO_Cloud_{i:02d}", rng.choice(cloud_meshes)); CLOUDS.objects.link(c)
    c.location = centre + Vector((math.cos(a) * d - 1200, math.sin(a) * d - 600, rng.uniform(230, 520)))
    c.rotation_euler.z = rng.uniform(0, math.tau); c.scale = (s := rng.uniform(1.4, 3.0), s, s)

# static ocean plane (no simulation)
bpy.ops.mesh.primitive_plane_add(size=60000, location=(centre.x, centre.y, 0))
sea = bpy.context.active_object; sea.name = "OUTRO_Ocean"
sm = rpm.water_preview("M_OUTRO_Ocean"); sm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.22
sea.data.materials.append(sm); rp.link_only(sea, COL)

# render settings: EEVEE, 1920×1080, 30 fps, twilight preset
rp.setup_preview_render(res=(1920, 1080), samples=24)
rp_lighting.apply("twilight")
world_scene.render.fps = FPS
world_scene.frame_start, world_scene.frame_end = 1, WORLD_END

# ------------------------------------------------------------------------------------------------- edit scene (VSE)
edit = bpy.data.scenes.new("OUTRO_Edit")
edit.render.resolution_x, edit.render.resolution_y, edit.render.resolution_percentage = 1920, 1080, 100
edit.render.fps = FPS
edit.frame_start, edit.frame_end = 1, LAST
edit.view_settings.view_transform = "Standard"           # the world strip is already tone-mapped by its own scene
se = edit.sequence_editor_create()
S = se.strips
shot = S.new_scene("World", world_scene, 1, 1)
shot.scene_input = "CAMERA"
shot.frame_final_duration = WORLD_END
dark = S.new_effect("DarkBackground", "COLOR", 2, 1, length=LAST)
dark.color = DARK_BG[:3]; dark.blend_type = "ALPHA_OVER"
title = S.new_effect("TheEnd", "TEXT", 3, TITLE_IN[0], length=LAST - TITLE_IN[0] + 1)
title.text = "THE END"
title.font = bpy.data.fonts.load(os.path.join(rp.BLENDER_DIR, "fonts", "PirataOne-Regular.ttf"), check_existing=True)
title.font_size = 230
title.color = TITLE_COLOR
title.location = (0.5, 0.5); title.anchor_x = "CENTER"; title.anchor_y = "CENTER"; title.alignment_x = "CENTER"
title.use_shadow = True; title.shadow_color = (0, 0, 0, 0.85)
title.blend_type = "ALPHA_OVER"
black = S.new_effect("Black", "COLOR", 4, 1, length=LAST)
black.color = (0, 0, 0); black.blend_type = "ALPHA_OVER"


def keys(strip, pts):
    for f, a in pts:
        strip.blend_alpha = a; strip.keyframe_insert("blend_alpha", frame=f)


keys(dark, [(DARK_IN[0], 0.0), (DARK_IN[1], 1.0)])
keys(title, [(TITLE_IN[0], 0.0), (TITLE_IN[1], 1.0), (TITLE_HOLD_END, 1.0), (BLACK[1], 0.0)])
keys(black, [(BLACK[0], 0.0), (BLACK[1], 1.0)])
for st in (dark, title, black):                              # smooth fades
    ad = edit.animation_data
    if ad and ad.action and hasattr(ad.action, "fcurves"):
        for fc in ad.action.fcurves:
            for k in fc.keyframe_points:
                k.interpolation = "BEZIER"; k.handle_left_type = k.handle_right_type = "AUTO_CLAMPED"

# output: H.264 in MP4
r = edit.render
if hasattr(r.image_settings, "media_type"):
    r.image_settings.media_type = "VIDEO"                     # Blender 5.x: video output is a media type
r.image_settings.file_format = "FFMPEG"
r.ffmpeg.format = "MPEG4"; r.ffmpeg.codec = "H264"
r.ffmpeg.constant_rate_factor = "HIGH"; r.ffmpeg.ffmpeg_preset = "GOOD"
r.ffmpeg.gopsize = FPS; r.ffmpeg.audio_codec = "NONE"
r.filepath = os.path.join(OUT_DIR, "roger_pirates_outro.mp4")
r.use_file_extension = False
bpy.context.window_manager.windows[0].scene = edit if bpy.context.window_manager.windows else None
os.makedirs(os.path.join(rp.SOURCE_DIR, "outro"), exist_ok=True)
for s_ in (world_scene, edit):
    s_.frame_set(1)
rp.save_blend(os.path.join(rp.SOURCE_DIR, "outro", "OUTRO_Ending.blend"))

# ------------------------------------------------------------------------------------------------- render
if STILLS:
    sd = os.path.join(OUT_DIR, "stills"); os.makedirs(sd, exist_ok=True)
    if hasattr(r.image_settings, "media_type"):
        r.image_settings.media_type = "IMAGE"
    r.image_settings.file_format = "PNG"; r.resolution_percentage = 50
    world_scene.render.resolution_percentage = 50
    for f in (1, 64, 128, 192, 240, 262, 300, 360, 430, 470):
        edit.frame_set(f); r.filepath = os.path.join(sd, f"outro_{f:03d}.png")
        bpy.ops.render.render(write_still=True, scene=edit.name)
        rp.log(f"still {f}")
else:
    bpy.ops.render.render(animation=True, scene=edit.name)
    rp.log(f"rendered {r.filepath}")
