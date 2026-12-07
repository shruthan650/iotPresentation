"""
Straw-Hat Jolly Roger decals (reference: main sail + masthead flag), drawn with anti-aliased
signed-distance shapes in flat anime style (fills + black outlines). RGBA PNG, transparent background.

    blender -b --factory-startup -P make_decals.py
Writes assets/textures/source/ship/T_SHP_JollyRoger_Sail_DECAL.png  (skull white, outlines black)
       assets/textures/source/ship/T_SHP_JollyRoger_Flag_DECAL.png  (same art; used on black cloth)
"""
import os
import sys
import numpy as np
import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import rp_common as rp  # noqa: E402

S = 2048
OUT = os.path.join(rp.TEX_SOURCE_DIR, "ship")
os.makedirs(OUT, exist_ok=True)

# coordinates: x right, y UP, unit square [-1, 1]
ax = np.linspace(-1, 1, S, dtype=np.float32)
X, Y = np.meshgrid(ax, ax)          # row 0 = bottom (Blender pixel order)
PX = 2.0 / S                         # one pixel in shape units


def hexc(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


def sd_circle(cx, cy, r):
    return np.hypot(X - cx, Y - cy) - r


def sd_ellipse(cx, cy, rx, ry):
    """Gradient-normalised ellipse distance (even outline width all round; the naive
    min-radius scaling made the long hat brim's outline far too thick at its ends)."""
    x, y = X - cx, Y - cy
    f = np.hypot(x / rx, y / ry)
    g = np.hypot(x / rx ** 2, y / ry ** 2) + 1e-6
    return f * (f - 1.0) / g


def sd_box(cx, cy, hx, hy, r=0.0):
    qx = np.abs(X - cx) - hx + r
    qy = np.abs(Y - cy) - hy + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r


def sd_capsule(ax_, ay, bx, by, r):
    pax, pay = X - ax_, Y - ay
    bax, bay = bx - ax_, by - ay
    h = np.clip((pax * bax + pay * bay) / (bax * bax + bay * bay), 0, 1)
    return np.hypot(pax - bax * h, pay - bay * h) - r


def union(*ds):
    out = ds[0]
    for d in ds[1:]:
        out = np.minimum(out, d)
    return out


def cover(d, aa=1.5):
    """Coverage 0..1 from SDF with ~aa-pixel anti-aliasing."""
    return np.clip(0.5 - d / (aa * PX), 0, 1)


OUTLINE = 0.022   # black outline width (shape units)
img = np.zeros((S, S, 4), np.float32)


def paint(d, fill, outline=True):
    """Composite a shape: black outline ring then fill (premultiplied 'over')."""
    global img
    layers = []
    if outline:
        layers.append((cover(d - OUTLINE), hexc("#141414")))
    layers.append((cover(d), fill))
    for a, col in layers:
        a = a[..., None]
        img[..., :3] = img[..., :3] * (1 - a) + col * a
        img[..., 3:] = img[..., 3:] * (1 - a) + a


def cut(d):
    """Punch black features (eyes, nose, tooth lines) as solid black."""
    paint(d, hexc("#141414"), outline=False)


# --- crossed bones (behind the skull): two capsules + double knuckles per end
bone_col = hexc("#f7f4ec")
for ang in (np.radians(35), np.radians(145)):
    dx, dy = np.cos(ang), np.sin(ang)
    px, py = -dy, dx
    L = 0.86
    parts = [sd_capsule(-dx * L, -dy * L - 0.12, dx * L, dy * L - 0.12, 0.07)]
    for sgn in (-1, 1):
        ex, ey = sgn * dx * (L + 0.04), sgn * dy * (L + 0.04) - 0.12
        parts += [sd_circle(ex + px * 0.075, ey + py * 0.075, 0.095), sd_circle(ex - px * 0.075, ey - py * 0.075, 0.095)]
    paint(union(*parts), bone_col)

# --- skull: cranium + jaw (rounded box), white with outline
skull = union(sd_ellipse(0, 0.02, 0.46, 0.42), sd_box(0, -0.36, 0.26, 0.14, 0.08))
paint(skull, hexc("#ffffff"))
# eye sockets (black ovals), nose (small rounded triangle), teeth grid
cut(sd_ellipse(-0.18, -0.02, 0.135, 0.16))
cut(sd_ellipse(0.18, -0.02, 0.135, 0.16))
nose = np.maximum(sd_ellipse(0, -0.2, 0.06, 0.055), -(Y - (-0.245)))
cut(nose)
cut(sd_box(0, -0.33, 0.19, 0.008))                     # mouth line
for tx in (-0.13, -0.045, 0.045, 0.13):                # teeth separators
    cut(sd_box(tx, -0.37, 0.008, 0.07))

# --- straw hat: crown (rounded) + brim (wide ellipse) + red band
hat_y = 0.36
brim = sd_ellipse(0, hat_y, 0.66, 0.11)
crown = np.maximum(sd_ellipse(0, hat_y + 0.04, 0.36, 0.3), -(Y - hat_y))   # upper half-ellipse
straw = hexc("#f2c94c")
paint(union(brim, crown), straw)
band = np.maximum(crown, np.maximum(Y - (hat_y + 0.16), -(Y - (hat_y + 0.02))))
paint(band, hexc("#d6312b"), outline=False)
# crown/brim separation line
cut(np.maximum(np.abs(Y - (hat_y + 0.02)) - 0.006, np.abs(X) - 0.34))


def save(arr, name):
    o = bpy.data.images.new(name, S, S, alpha=True, float_buffer=False)
    o.pixels.foreach_set(np.clip(arr, 0, 1).ravel())
    path = os.path.join(OUT, name + ".png")
    o.filepath_raw = path
    o.file_format = "PNG"
    o.save()
    rp.log(f"wrote {path}")


save(img, "T_SHP_JollyRoger_Sail_DECAL")
save(img, "T_SHP_JollyRoger_Flag_DECAL")

# preview on canvas + on black
for name, bg in (("preview_sail", hexc("#efe6cf")), ("preview_flag", hexc("#1e1e22"))):
    a = img[..., 3:]
    prev = np.concatenate([bg * (1 - a) + img[..., :3] * a, np.ones_like(a)], -1)
    o = bpy.data.images.new(name, S, S)
    o.pixels.foreach_set(prev.ravel())
    o.scale(512, 512)
    o.filepath_raw = os.path.join(rp.RENDERS_DIR, "stage2", f"decal_{name}.png")
    o.file_format = "PNG"
    o.save()
