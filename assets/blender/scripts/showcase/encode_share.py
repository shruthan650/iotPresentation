"""Re-encode the saved showcase edit as a smaller, shareable MP4 (1080p30 H.264 @ 4 Mbps + AAC 160 kbps).
    blender -b D:\\RogerPirates\\showcase\\SHOWCASE_Edit.blend -P encode_share.py
"""
import os
import bpy

sc = bpy.data.scenes["SHOWCASE"]
f = sc.render.ffmpeg
f.constant_rate_factor = "NONE"          # explicit bitrate instead of constant quality
f.video_bitrate = 4000; f.minrate = 0; f.maxrate = 6000; f.buffersize = 2000
f.audio_bitrate = 160
sc.render.filepath = r"D:\RogerPirates\showcase\Roger_Pirates_Showcase_share.mp4"
bpy.ops.render.render(animation=True, scene=sc.name)
print("[SHOWCASE] share copy", sc.render.filepath, os.path.getsize(sc.render.filepath) // 1_000_000, "MB")
