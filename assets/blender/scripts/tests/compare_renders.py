"""
Stack two renders (e.g. Blender vs Three.js) for side-by-side review, plus a mean-colour delta.

    blender -b --factory-startup -P compare_renders.py -- <top.png> <bottom.png> <out.png> [scale]
"""
import os
import sys
import numpy as np
import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import rp_common as rp  # noqa: E402

a_path, b_path, out_path = rp.script_args()[:3]
scale = float(rp.script_args()[3]) if len(rp.script_args()) > 3 else 0.5


def load(p):
    img = bpy.data.images.load(p)
    w, h = int(img.size[0] * scale), int(img.size[1] * scale)
    img.scale(w, h)
    b = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(b)
    return b.reshape(h, w, 4)


a, b = load(a_path), load(b_path)
if "h" in rp.script_args()[4:]:
    # side by side (a left, b right); match heights by cropping the taller from the top
    hh = min(a.shape[0], b.shape[0])
    a, b = a[:hh], b[:hh]
    s = np.concatenate([a, np.ones((hh, 6, 4), np.float32), b], 1)
else:
    w = min(a.shape[1], b.shape[1])
    a, b = a[:, :w], b[:, :w]
    s = np.concatenate([b, np.ones((6, w, 4), np.float32), a], 0)  # rows are bottom-up: a ends on top
w = s.shape[1]
o = bpy.data.images.new("cmp", w, s.shape[0])
o.pixels.foreach_set(s.ravel())
o.filepath_raw = out_path
o.file_format = "PNG"
o.save()
h = min(a.shape[0], b.shape[0])
d = np.abs(a[:h, :, :3].mean((0, 1)) - b[:h, :, :3].mean((0, 1)))
rp.log(f"compare {os.path.basename(a_path)} vs {os.path.basename(b_path)}: mean RGB a={a[..., :3].mean((0, 1)).round(3)} "
       f"b={b[..., :3].mean((0, 1)).round(3)} |d|={d.round(3)} -> {out_path}")
