"""
Assemble the Roger Pirates showcase video in Blender's video sequencer and encode it (H.264 MP4 + AAC, 1080p30).

    blender -b --factory-startup -P make_showcase.py

Inputs (from build_edit.py / showcase-music.mjs): showcase/_seq/*.jpg, showcase/edit.json, showcase/soundtrack.wav
Layout: title card → the recorded voyage (with captions + dips to black) → end card.
Output: showcase/Roger_Pirates_Showcase.mp4
"""
import json
import os
import bpy

ROOT = r"D:\RogerPirates\showcase"
FONT = r"D:\RogerPirates\assets\blender\fonts\PirataOne-Regular.ttf"
E = json.load(open(os.path.join(ROOT, "edit.json")))
FPS, START, NSEQ, TOTAL = E["fps"], E["seq_start"], E["seq_frames"], E["total_frames"]
GOLD = (0.94, 0.80, 0.47, 1)
PARCH = (0.95, 0.89, 0.74, 1)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.data.scenes.new("SHOWCASE") if not bpy.data.scenes else bpy.data.scenes[0]
sc.name = "SHOWCASE"
r = sc.render
r.resolution_x, r.resolution_y, r.resolution_percentage = 1920, 1080, 100
r.fps = FPS
sc.frame_start, sc.frame_end = 1, TOTAL
sc.view_settings.view_transform = "Standard"
se = sc.sequence_editor_create()
S = se.strips
font = bpy.data.fonts.load(FONT)


def text(name, ch, f0, length, txt, size, y, color=GOLD, box=False):
    t = S.new_effect(name, "TEXT", ch, f0, length=length)
    t.text = txt; t.font = font; t.font_size = size; t.color = color
    t.location = (0.5, y); t.anchor_x = "CENTER"; t.anchor_y = "CENTER"; t.alignment_x = "CENTER"
    t.use_shadow = True; t.shadow_color = (0, 0, 0, 0.8)
    if box:
        t.use_box = True; t.box_color = (0.03, 0.02, 0.01, 0.62); t.box_margin = 0.012
    t.blend_type = "ALPHA_OVER"
    return t


def fade(strip, pts):
    for f, a in pts:
        strip.blend_alpha = a; strip.keyframe_insert("blend_alpha", frame=f)


# ---- background + title card
bg = S.new_effect("Night", "COLOR", 1, 1, length=TOTAL); bg.color = (0.02, 0.025, 0.04)
T = int(E["title_sec"] * FPS)
t1 = text("Title", 4, 1, T, "ROGER PIRATES", 190, 0.56)
t2 = text("Sub", 5, 1, T, "A voyage through IoT Security & Lightweight Cryptography", 52, 0.40, PARCH)
t3 = text("Sub2", 6, 1, T, "interactive Three.js presentation  ·  all assets built in Blender", 36, 0.32, (0.8, 0.75, 0.62, 1))
for s_ in (t1, t2, t3):
    fade(s_, [(1, 0), (24, 1), (T - 18, 1), (T, 0)])

# ---- the recorded voyage (one image strip, every frame already at its place)
files = sorted(os.listdir(os.path.join(ROOT, "_seq")))
img = S.new_image("Voyage", os.path.join(ROOT, "_seq", files[0]), 2, START)
for f in files[1:]:
    img.elements.append(f)
img.blend_type = "ALPHA_OVER"
fade(img, [(START, 0), (START + 15, 1)])

# ---- dips to black where time was skipped
dip = S.new_effect("Dips", "COLOR", 3, START, length=NSEQ); dip.color = (0, 0, 0); dip.blend_type = "ALPHA_OVER"
dip.blend_alpha = 0; dip.keyframe_insert("blend_alpha", frame=START)
for f in E["dips"]:
    fade(dip, [(f - 7, 0), (f - 1, 1), (f, 1), (f + 8, 0)])

# ---- captions (lower third, 3 s each)
for i, c in enumerate(E["captions"]):
    L = 3 * FPS
    cs = text(f"Cap{i:02d}", 7, c["frame"], L, c["text"], 46, 0.115, PARCH, box=True)
    fade(cs, [(c["frame"], 0), (c["frame"] + 10, 1), (c["frame"] + L - 12, 1), (c["frame"] + L - 1, 0)])

# ---- end card
E0 = START + NSEQ
EL = TOTAL - E0 + 1
e1 = text("EndTitle", 4, E0, EL, "ROGER PIRATES", 150, 0.6)
e2 = text("End2", 5, E0, EL, "5 islands  ·  5 presenters  ·  21 slides  ·  1 voyage", 50, 0.44, PARCH)
e3 = text("End3", 6, E0, EL, "Blender 5.3 assets & ending  ·  Three.js website", 38, 0.35, (0.8, 0.75, 0.62, 1))
for s_ in (e1, e2, e3):
    fade(s_, [(E0, 0), (E0 + 24, 1), (TOTAL - 30, 1), (TOTAL, 0)])

# ---- soundtrack
wav = os.path.join(ROOT, "soundtrack.wav")
if os.path.exists(wav):
    snd = S.new_sound("Soundtrack", wav, 8, 1)
    snd.volume = 0.9

# ---- encode
im = r.image_settings
if hasattr(im, "media_type"):
    im.media_type = "VIDEO"
im.file_format = "FFMPEG"
r.ffmpeg.format = "MPEG4"; r.ffmpeg.codec = "H264"
r.ffmpeg.constant_rate_factor = "HIGH"; r.ffmpeg.ffmpeg_preset = "GOOD"; r.ffmpeg.gopsize = FPS
r.ffmpeg.audio_codec = "AAC"; r.ffmpeg.audio_bitrate = 192; r.ffmpeg.audio_channels = "STEREO"; r.ffmpeg.audio_mixrate = 48000
r.filepath = os.path.join(ROOT, "Roger_Pirates_Showcase.mp4"); r.use_file_extension = False
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, "SHOWCASE_Edit.blend"))
bpy.ops.render.render(animation=True, scene=sc.name)
print("[SHOWCASE] rendered", r.filepath, TOTAL, "frames")
