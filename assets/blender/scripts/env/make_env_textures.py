"""
Stage 3 procedural textures for the shared kits (numpy, anti-aliased SDF / periodic noise).

    blender -b --factory-startup -P make_env_textures.py

Writes assets/textures/source/kit/:
  T_ENV_LeafAtlas_BC.png   2048² RGBA, 2x2 cells: [broadleaf | round-leaf] / [pine spray | bonsai pad]
                           (alpha-tested cards; colour is a stylized light→dark green per leaf)
  T_KIT_RoofTile_{BC,N,ORM}.png  1024² tileable semicircular roof tiles (BC neutral grey; tint per use)
  T_ENV_Waterfall_MASK.png 512x1024 tileable vertical streaks (R = water streaks, G = foam breakup)
  T_ENV_Mist_MASK.png      256² soft radial puff (R)
"""
import os
import sys
import math
import numpy as np
import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import rp_common as rp  # noqa: E402

OUT = os.path.join(rp.TEX_SOURCE_DIR, "kit")
os.makedirs(OUT, exist_ok=True)
rng = np.random.default_rng(1234)
ONLY = set(rp.script_args())          # optional section filter: leaf roof waterfall mist


def want(section):
    return not ONLY or section in ONLY


def save(arr, name, alpha=False):
    h, w = arr.shape[:2]
    if arr.ndim == 2:
        arr = np.repeat(arr[..., None], 3, 2)
    if arr.shape[2] == 3:
        arr = np.concatenate([arr, np.ones((h, w, 1), np.float32)], 2)
    img = bpy.data.images.new(name, w, h, alpha=alpha, float_buffer=False)
    img.pixels.foreach_set(np.clip(arr, 0, 1).astype(np.float32).ravel())
    img.filepath_raw = os.path.join(OUT, name + ".png")
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)
    rp.log(f"wrote {name}.png ({w}x{h})")


def hexc(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


# ---------------------------------------------------------------- leaf atlas
C = 1024                       # cell size
atlas = np.zeros((2 * C, 2 * C, 4), np.float32)
ax = np.linspace(-1, 1, C, dtype=np.float32)
X, Y = np.meshgrid(ax, ax)
PX = 2.0 / C


def leaf_sdf(cx, cy, ang, length, width, tip=1.6):
    """Leaf: pointed ellipse along angle ang, base at (cx, cy)."""
    ca, sa = math.cos(ang), math.sin(ang)
    lx = (X - cx) * ca + (Y - cy) * sa - length / 2
    ly = -(X - cx) * sa + (Y - cy) * ca
    t = np.clip(0.5 + lx / length, 0, 1)
    # clamp: sin(pi) is ~-1e-16 and a fractional power of it is NaN, which poisoned the alpha max()
    w = width * np.power(np.maximum(np.sin(np.pi * t), 0.0), 1 / tip)      # pointed at both ends
    return np.maximum(np.abs(ly) - w, np.abs(lx) - length / 2)


def needle_sdf(cx, cy, ang, length, width):
    ca, sa = math.cos(ang), math.sin(ang)
    lx = (X - cx) * ca + (Y - cy) * sa
    ly = -(X - cx) * sa + (Y - cy) * ca
    return np.maximum(np.abs(ly) - width, np.maximum(-lx, lx - length))


def composite(cell, sdf, col, edge_col=None, edge=0.006):
    a = np.clip(0.5 - sdf / (1.5 * PX), 0, 1)[..., None]
    c = col
    if edge_col is not None:   # darker rim → anime-style leaf separation
        rim = np.clip(0.5 - (sdf + edge) / (1.5 * PX), 0, 1)[..., None]
        c = edge_col * (1 - rim) + col * rim
    cell[..., :3] = cell[..., :3] * (1 - a) + c * a
    cell[..., 3:] = np.maximum(cell[..., 3:], a)


def leaf_cell(kind):
    cell = np.zeros((C, C, 4), np.float32)
    if kind in ("broad", "round"):
        light, dark = (hexc("#8fd14f"), hexc("#3f8a2a")) if kind == "broad" else (hexc("#7cc95a"), hexc("#2f7a3a"))
        n = 70 if kind == "broad" else 95
        for i in range(n):
            # back-to-front: later leaves are lighter (top of the cluster catches light)
            t = i / n
            r = 0.75 * math.sqrt(rng.uniform(0, 1))
            a0 = rng.uniform(0, math.tau)
            cx, cy = r * math.cos(a0), r * math.sin(a0) * 0.9
            ang = math.atan2(cy, cx) + rng.uniform(-0.6, 0.6)
            L = rng.uniform(0.18, 0.28) if kind == "broad" else rng.uniform(0.12, 0.18)
            W = L * (0.33 if kind == "broad" else 0.5)
            col = dark * (1 - t) + light * t + rng.uniform(-0.04, 0.04)
            composite(cell, leaf_sdf(cx, cy, ang, L, W), col, edge_col=col * 0.7)
    elif kind == "pine":
        light, dark = hexc("#5aa04a"), hexc("#1f5a33")
        for b in range(9):     # sprays: twig + needles both sides
            a0 = rng.uniform(0, math.tau)
            r0 = rng.uniform(0.0, 0.25)
            bx, by = r0 * math.cos(a0), r0 * math.sin(a0)
            ang = a0 + rng.uniform(-0.3, 0.3)
            Lb = rng.uniform(0.5, 0.7)
            t = b / 9
            col = dark * (1 - t) + light * t
            composite(cell, needle_sdf(bx, by, ang, Lb, 0.008), col * 0.6)
            for k in range(28):
                s = k / 28 * Lb
                px_, py_ = bx + math.cos(ang) * s, by + math.sin(ang) * s
                for side in (-1, 1):
                    na = ang + side * rng.uniform(0.6, 1.0)
                    composite(cell, needle_sdf(px_, py_, na, rng.uniform(0.06, 0.1), 0.006), col + rng.uniform(-0.05, 0.05))
    elif kind == "bonsai":     # cloud-pruned pad: dense rounded mass of short needles, flat underside
        light, dark = hexc("#6fb65a"), hexc("#245f35")
        for i in range(2600):
            r = 0.82 * math.sqrt(rng.uniform(0, 1))
            a0 = rng.uniform(0, math.tau)
            cx, cy = r * math.cos(a0), r * math.sin(a0) * 0.55
            if cy < -0.25:
                continue
            t = (cy + 0.45) / 0.9
            col = dark * (1 - t) + light * t + rng.uniform(-0.05, 0.05)
            composite(cell, needle_sdf(cx, cy, rng.uniform(0, math.tau), 0.05, 0.007), col)
    return cell


for (r, c), kind in ((((1, 0), "broad"), ((1, 1), "round"), ((0, 0), "pine"), ((0, 1), "bonsai")) if want("leaf") else ()):
    atlas[r * C:(r + 1) * C, c * C:(c + 1) * C] = leaf_cell(kind)
    rp.log(f"leaf cell {kind}")
# bleed colour into transparent texels (prevents dark fringes with mipmaps/alpha test)
if want("leaf"):
    a = atlas[..., 3:]
    col = atlas[..., :3]
    for _ in range(6):
        mask = (a > 0.01).astype(np.float32)
        blur = sum(np.roll(np.roll(col * mask, dy, 0), dx, 1) for dy in (-2, 0, 2) for dx in (-2, 0, 2))
        cnt = sum(np.roll(np.roll(mask, dy, 0), dx, 1) for dy in (-2, 0, 2) for dx in (-2, 0, 2))
        fill = blur / np.maximum(cnt, 1e-6)
        col = np.where(mask > 0, col, fill)
        a_dil = np.clip(cnt, 0, 1)
        atlas[..., :3] = col
        mask = a_dil
    atlas[..., :3] = col
    save(atlas, "T_ENV_LeafAtlas_BC", alpha=True)

# ---------------------------------------------------------------- cherry blossom atlas (single 1024 cell)
if want("blossom"):
    B = 1024
    axb = np.linspace(-1, 1, B, dtype=np.float32)
    XB, YB = np.meshgrid(axb, axb)
    cell = np.zeros((B, B, 4), np.float32)
    PXB = 2.0 / B

    def petal_sdf(cx, cy, ang, L, W):
        ca, sa = math.cos(ang), math.sin(ang)
        lx = (XB - cx) * ca + (YB - cy) * sa - L / 2
        ly = -(XB - cx) * sa + (YB - cy) * ca
        t = np.clip(0.5 + lx / L, 0, 1)
        w = W * np.power(np.maximum(np.sin(np.pi * np.clip(t * 0.85 + 0.15, 0, 1)), 0.0), 0.6)
        notch = 0.35 * W * np.clip(1 - np.abs(ly) / (0.3 * W + 1e-6), 0, 1) * (t > 0.92)   # sakura petal notch
        return np.maximum(np.abs(ly) - w, np.abs(lx) - L / 2) + notch

    def comp(sdf, col):
        a = np.clip(0.5 - sdf / (1.5 * PXB), 0, 1)[..., None]
        cell[..., :3] = cell[..., :3] * (1 - a) + col * a
        cell[..., 3:] = np.maximum(cell[..., 3:], a)

    pinks = [hexc("#f7b7cf"), hexc("#f39bbd"), hexc("#fbd3e2"), hexc("#ee8fb2")]
    for i in range(140):                                      # flowers back → front
        r = 0.78 * math.sqrt(rng.uniform(0, 1)); a0 = rng.uniform(0, math.tau)
        cx, cy = r * math.cos(a0), r * math.sin(a0) * 0.9
        size = rng.uniform(0.055, 0.085)
        col = pinks[rng.integers(0, 4)] * (0.85 + 0.15 * i / 140)
        rot = rng.uniform(0, math.tau)
        for k in range(5):
            ang = rot + k / 5 * math.tau
            comp(petal_sdf(cx, cy, ang, size, size * 0.42), np.clip(col + rng.uniform(-0.03, 0.03), 0, 1))
        cc = np.hypot(XB - cx, YB - cy) - size * 0.22
        comp(cc, hexc("#c2456f"))                              # magenta centre
    save(cell, "T_ENV_BlossomAtlas_BC", alpha=True)

# ---------------------------------------------------------------- roof tiles (tileable)
S = 1024
if not want("roof"):
    S = 8   # skip cheaply
u = np.arange(S, dtype=np.float32) / S
U, V = np.meshgrid(u, u)
cols_n, rows_n = 8, 12
cu = (U * cols_n) % 1.0
rv = (V * rows_n) % 1.0
# semicircular tile cross-section across U, overlapping courses down V (each course lifts toward its lower edge)
h = np.sqrt(np.clip(1 - (cu * 2 - 1) ** 2, 0, 1)) * 0.7 + 0.3 * rv
h -= 0.25 * (rv < 0.06)                          # course shadow line
sx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * S * 0.004
sy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * S * 0.004
n = np.stack([-sx, -sy, np.ones_like(h)], -1)
n /= np.linalg.norm(n, axis=-1, keepdims=True)
if want("roof"):
    save(n * 0.5 + 0.5, "T_KIT_RoofTile_N")
bc = 0.55 + 0.35 * h + 0.06 * np.sin(U * 97.0 + V * 31.0)
if want("roof"):
    save(np.clip(bc, 0, 1), "T_KIT_RoofTile_BC")
ao = np.clip(0.55 + 0.45 * h, 0, 1)
if want("roof"):
    save(np.stack([ao, np.full_like(h, 0.55), np.zeros_like(h)], -1), "T_KIT_RoofTile_ORM")

# ---------------------------------------------------------------- waterfall streaks (tileable in U and V)
W2, H2 = 512, 1024
u = np.arange(W2, dtype=np.float32) / W2
v = np.arange(H2, dtype=np.float32) / H2
U, V = np.meshgrid(u, v)
def periodic(waves, kx_rng, ky_rng):
    """Tileable random-phase noise: integer wave vectors (kx across, ky down) keep it seamless."""
    acc = np.zeros_like(U)
    for _ in range(waves):
        kx = int(rng.integers(*kx_rng)); ky = int(rng.integers(*ky_rng))
        amp = 1.0 / max(1.0, math.hypot(kx, ky)) ** 0.8
        acc += amp * np.sin(2 * np.pi * (kx * U + ky * V) + rng.uniform(0, math.tau))
    return (acc - acc.min()) / (acc.max() - acc.min())


# streaks: strong horizontal frequency, weak vertical → irregular vertical ribbons of water
streak = periodic(60, (2, 40), (-2, 3))
streak = np.clip((streak - 0.35) / 0.5, 0, 1) ** 1.5
# foam break-up: isotropic periodic noise
foam = periodic(60, (-12, 13), (-12, 13))
if want("waterfall"):
    save(np.stack([streak, foam, np.zeros_like(U)], -1), "T_ENV_Waterfall_MASK")

# ---------------------------------------------------------------- mist puff
S3 = 256
ax3 = np.linspace(-1, 1, S3, dtype=np.float32)
X3, Y3 = np.meshgrid(ax3, ax3)
r = np.hypot(X3, Y3)
puff = np.clip(1 - r, 0, 1) ** 1.8
lump = 0.85 + 0.15 * np.sin(5 * np.arctan2(Y3, X3) + 1.3) * np.clip(r * 2, 0, 1)
if want("mist"):
    save(np.clip(puff * lump, 0, 1), "T_ENV_Mist_MASK")
