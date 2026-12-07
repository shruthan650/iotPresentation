"""
Build the stylized, tileable texture kit (Stage 1).

    blender -b --factory-startup -P make_texture_kit.py [-- Name1 Name2 ...]

Reads  assets/textures/source/polyhaven/<slug>/*   (CC0 photo sources)
       env/kit_recipes.json                        (editable recipes)
Writes assets/textures/source/kit/T_KIT_<Name>_{BC,N,ORM}.png  (+ _MASK for PaintChip / Foam)
       assets/textures/source/kit/_kit_report.json (seam check per texture)

All maps are 8-bit PNG. BC is sRGB; N (OpenGL, +Y) / ORM / MASK are linear data.
"""
import os
import sys
import json
import numpy as np
import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import rp_common as rp  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
R = json.load(open(os.path.join(HERE, "kit_recipes.json"), encoding="utf8"))
SIZE = R["size"]
PH = os.path.join(rp.TEX_SOURCE_DIR, "polyhaven")
OUT = os.path.join(rp.TEX_SOURCE_DIR, "kit")
os.makedirs(OUT, exist_ok=True)
only = set(rp.script_args())
_rep_path = os.path.join(OUT, "_kit_report.json")
report = json.load(open(_rep_path)) if os.path.exists(_rep_path) else {}  # partial rebuilds merge


# ---------------------------------------------------------------- image IO
def load(path, size=SIZE):
    img = bpy.data.images.load(path, check_existing=False)
    if tuple(img.size) != (size, size):
        img.scale(size, size)
    buf = np.empty(size * size * 4, np.float32)
    img.pixels.foreach_get(buf)
    bpy.data.images.remove(img)
    return buf.reshape(size, size, 4)


def save(arr, name):
    """arr: HxWx{1,3,4} float 0..1 (already in the target encoding)."""
    h, w = arr.shape[:2]
    if arr.ndim == 2:
        arr = arr[..., None]
    if arr.shape[2] == 1:
        arr = np.repeat(arr, 3, 2)
    if arr.shape[2] == 3:
        arr = np.concatenate([arr, np.ones((h, w, 1), np.float32)], 2)
    img = bpy.data.images.new(name, w, h, alpha=False, float_buffer=False)
    img.pixels.foreach_set(np.clip(arr, 0, 1).astype(np.float32).ravel())
    path = os.path.join(OUT, name + ".png")
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)
    # seam metric: wrap-edge difference vs typical neighbour difference (≈1.0 means seamless)
    report[name] = seam_metric(arr)
    rp.log(f"wrote {name}.png  seam x{report[name]['seam_x']} y{report[name]['seam_y']}")


def seam_metric(arr):
    """Wrap-edge difference / typical neighbour difference along the SAME axis (≈1 = seamless)."""
    a = arr[..., :3]
    in_x = np.mean(np.abs(np.diff(a, axis=1))) + 1e-6
    in_y = np.mean(np.abs(np.diff(a, axis=0))) + 1e-6
    return {"seam_x": round(float(np.mean(np.abs(a[:, 0] - a[:, -1])) / in_x), 2),
            "seam_y": round(float(np.mean(np.abs(a[0, :] - a[-1, :])) / in_y), 2)}


def src(slug, mapname):
    return os.path.join(PH, slug, f"{slug}_{mapname}_2k.jpg")


# ---------------------------------------------------------------- ops (all wrap-around → tile-safe)
def hex_rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


def ramp(t, stops):
    pos = np.array([s[0] for s in stops], np.float32)
    cols = np.stack([hex_rgb(s[1]) for s in stops])
    return np.stack([np.interp(t, pos, cols[:, c]) for c in range(3)], -1).astype(np.float32)


def luminance(rgb):
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


def normalize01(x, lo=2, hi=98):
    a, b = np.percentile(x, [lo, hi])
    return np.clip((x - a) / max(b - a, 1e-6), 0, 1)


def box_blur(x, r, passes=2):
    if r <= 0:
        return x
    for _ in range(passes):
        for ax in (0, 1):
            pad = np.concatenate([np.take(x, range(-r, 0), ax), x, np.take(x, range(0, r), ax)], ax)
            c = np.cumsum(pad, ax, dtype=np.float64)
            c = np.concatenate([np.zeros_like(np.take(c, [0], ax)), c], ax)
            n = x.shape[ax]
            x = ((np.take(c, range(2 * r + 1, 2 * r + 1 + n), ax) - np.take(c, range(0, n), ax)) / (2 * r + 1)).astype(np.float32)
    return x


def saturate(rgb, s):
    l = luminance(rgb)[..., None]
    return np.clip(l + (rgb - l) * s, 0, 1)


def scale_normal(nrgb, s):
    n = nrgb[..., :3] * 2 - 1
    n[..., :2] *= s
    n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-8
    return n * 0.5 + 0.5


def height_to_normal(h, strength):
    """h: HxW, wrap-around central differences. OpenGL convention (+Y = +V = up rows)."""
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5 * h.shape[1]
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5 * h.shape[0]
    n = np.stack([-dx * strength / h.shape[1] * 64, -dy * strength / h.shape[0] * 64, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n * 0.5 + 0.5


def periodic_noise(octaves, size=SIZE, seed=1, waves_per_octave=10, aniso=(1.0, 1.0)):
    """Tileable noise: sum of sines with INTEGER wave vectors (exactly periodic on the unit tile)."""
    rng = np.random.default_rng(seed)
    u = np.arange(size, dtype=np.float32) / size
    U, V = np.meshgrid(u, u)
    h = np.zeros((size, size), np.float32)
    for freq, amp in octaves:
        for _ in range(waves_per_octave):
            ang = rng.uniform(0, np.pi)
            kx = int(round(np.cos(ang) * freq * aniso[0]))
            ky = int(round(np.sin(ang) * freq * aniso[1]))
            if kx == 0 and ky == 0:
                kx = 1
            h += amp * np.sin(2 * np.pi * (kx * U + ky * V) + rng.uniform(0, 2 * np.pi)).astype(np.float32)
    return normalize01(h, 0.5, 99.5)


# ---------------------------------------------------------------- photo-sourced kits
for name, k in R["kits"].items():
    if only and name not in only:
        continue
    rp.log(f"kit {name} <- {k['src']}")
    dif = load(src(k["src"], "Diffuse"))[..., :3]
    lum = box_blur(luminance(dif), k.get("blur", 0))
    t = normalize01(lum)
    t = 0.5 + (t - 0.5) * k.get("detail", 1.0)
    bc = ramp(t, k["ramp"])
    if k.get("keep_color", 0) > 0:
        photo = saturate(box_blur(dif, k.get("blur", 0)), k.get("sat", 1.0))
        photo *= (bc.mean() / max(photo.mean(), 1e-6))
        bc = bc * (1 - k["keep_color"]) + np.clip(photo, 0, 1) * k["keep_color"]
    save(bc, f"T_KIT_{name}_BC")

    nrm = load(src(k["src"], "nor_gl"))
    save(scale_normal(nrm, k.get("normal", 1.0)), f"T_KIT_{name}_N")

    arm = load(src(k["src"], "arm"))
    ao = np.power(np.clip(arm[..., 0], 0, 1), k.get("ao", 1.0))
    r0, r1 = k.get("rough", [0.5, 0.9])
    rough = r0 + normalize01(arm[..., 1]) * (r1 - r0)
    save(np.stack([ao, rough, np.zeros_like(ao)], -1), f"T_KIT_{name}_ORM")

# ---------------------------------------------------------------- paint chip mask
pc = R["paint_chip"]
if not only or "PaintChip" in only:
    rp.log("kit PaintChip")
    dif = load(src(pc["src"], "Diffuse"))[..., :3]
    warm = box_blur(dif[..., 0] - dif[..., 2], 1)          # exposed wood is orange, paint is slate
    exposed = np.clip((warm - 0.04) / 0.08, 0, 1)
    paint = 1 - exposed
    disp = load(src(pc["src"], "Displacement"))[..., 0]
    # G = smooth "distance into paint" field: ~0 inside chips, ->1 deep in intact paint.
    # The shader thresholds G with `wear`, so chips grow continuously from their cores.
    field = normalize01(box_blur(paint, 24, passes=3) * 0.7 + paint * 0.3, 1, 99)
    save(np.stack([paint, field, disp], -1), "T_KIT_PaintChip_MASK")
    save(scale_normal(load(src(pc["src"], "nor_gl")), pc["normal"]), "T_KIT_PaintChip_N")
    rough = pc["wood_rough"] + (pc["paint_rough"] - pc["wood_rough"]) * paint
    save(np.stack([np.ones_like(paint), rough, np.zeros_like(paint)], -1), "T_KIT_PaintChip_ORM")

# ---------------------------------------------------------------- procedural kits
P = R["procedural"]
u = np.arange(SIZE, dtype=np.float32) / SIZE
U, V = np.meshgrid(u, u)

if not only or "Rope" in only:
    rp.log("kit Rope")
    p = P["Rope"]
    # U = around the rope, V = along it. Strands spiral: phase advances with V.
    ph = (U * p["strands"] + V * p["twist_per_tile"]) % 1.0
    strand = np.sqrt(np.clip(1 - (ph * 2 - 1) ** 2, 0, 1))
    fib_ph = (U * p["strands"] * 14 - V * p["twist_per_tile"] * 9) % 1.0
    fibers = 0.5 + 0.5 * np.sin(fib_ph * 2 * np.pi)
    h = strand * 0.85 + fibers * 0.08 * strand + periodic_noise([[24, 1.0], [48, 0.5]], seed=7) * 0.07
    save(ramp(np.clip(h, 0, 1), p["ramp"]), "T_KIT_Rope_BC")
    save(height_to_normal(h, p["normal"] * 1.6), "T_KIT_Rope_N")
    r0, r1 = p["rough"]
    save(np.stack([0.55 + 0.45 * strand, r1 - (r1 - r0) * strand, np.zeros_like(h)], -1), "T_KIT_Rope_ORM")

if not only or "Water" in only:
    rp.log("kit Water")
    h = periodic_noise(P["Water"]["octaves"], seed=11, waves_per_octave=12)
    save(height_to_normal(h, P["Water"]["normal"] * 0.6), "T_KIT_Water_N")

if not only or "Foam" in only:
    rp.log("kit Foam")
    f = periodic_noise(P["Foam"]["octaves"], seed=23, waves_per_octave=10)
    thr = P["Foam"]["threshold"]
    foam = np.clip((f - thr) / 0.12, 0, 1)
    streak = periodic_noise([[30, 1.0], [61, 0.5]], seed=29, aniso=(1.0, 0.35))
    save(np.clip(foam * (0.6 + 0.4 * streak), 0, 1), "T_KIT_Foam_MASK")

if not only or "Paper" in only:
    rp.log("kit Paper")
    p = P["Paper"]
    fibers = periodic_noise([[90, 1.0], [180, 0.6], [360, 0.35]], seed=41, waves_per_octave=16, aniso=(1.0, 0.25))
    cloud = periodic_noise([[2, 1.0], [4, 0.5], [8, 0.3], [16, 0.15]], seed=43)
    stains = np.clip((periodic_noise([[3, 1.0], [6, 0.6], [13, 0.3]], seed=47) - 0.62) / 0.2, 0, 1)
    t = 0.55 + (cloud - 0.5) * 0.5 + (fibers - 0.5) * p["fiber"] * 0.3 - stains * p["stains"] * 0.45
    save(ramp(np.clip(t, 0, 1), p["ramp"]), "T_KIT_Paper_BC")
    save(height_to_normal(fibers * 0.6 + cloud * 0.4, p["normal"]), "T_KIT_Paper_N")
    r0, r1 = p["rough"]
    save(np.stack([np.ones_like(t), r0 + (r1 - r0) * fibers, np.zeros_like(t)], -1), "T_KIT_Paper_ORM")

if not only or "Masonry" in only:
    rp.log("kit Masonry")
    p = P["Masonry"]
    rng = np.random.default_rng(p["seed"])
    # periodic domain warp → hand-cut, slightly wobbly joints (stays tileable)
    wu = (periodic_noise([[5, 1.0], [11, 0.5], [23, 0.2]], seed=61) - 0.5) * p["warp"]
    wv = (periodic_noise([[5, 1.0], [11, 0.5], [23, 0.2]], seed=67) - 0.5) * p["warp"]
    Uw, Vw = (U + wu) % 1.0, (V + wv) % 1.0
    rows = p["courses"]
    hts = rng.uniform(0.75, 1.3, rows)
    ev = np.concatenate([[0.0], np.cumsum(hts / hts.sum())]).astype(np.float32)
    ri_ = np.clip(np.searchsorted(ev, Vw, side="right") - 1, 0, rows - 1)
    dv = np.minimum(Vw - ev[ri_], ev[ri_ + 1] - Vw)
    du = np.ones_like(U)
    tone = np.zeros_like(U)
    for r in range(rows):                                   # running bond: each course its own block widths + offset
        m = ri_ == r
        n = int(rng.integers(p["blocks"][0], p["blocks"][1] + 1))
        w = rng.uniform(0.55, 1.45, n)
        eu = np.concatenate([[0.0], np.cumsum(w / w.sum())]).astype(np.float32)
        uu = (Uw[m] - rng.uniform(0, 1)) % 1.0
        k = np.clip(np.searchsorted(eu, uu, side="right") - 1, 0, n - 1)
        du[m] = np.minimum(uu - eu[k], eu[k + 1] - uu)
        tone[m] = rng.uniform(-1, 1, n)[k]
    edge = np.minimum(du, dv)                               # distance to the nearest joint (tile units)
    j, bv = p["joint"], p["bevel"]
    block = np.clip((edge - j) / bv, 0, 1); block = block * block * (3 - 2 * block)
    chip = periodic_noise([[37, 1.0], [74, 0.5], [149, 0.25]], seed=71)
    near = 1 - np.clip((edge - j) / (bv * 3.0), 0, 1)
    erode = np.clip((chip - 0.58) / 0.12, 0, 1) * near     # chipped arrises
    block = block * (1 - 0.65 * erode)
    det = normalize01(box_blur(luminance(load(src(p["detail_src"], "Diffuse"))[..., :3]), 2))
    h = block * (0.8 + 0.2 * det) + (1 - block) * 0.04 * det
    big = periodic_noise([[2, 1.0], [4, 0.6], [8, 0.3]], seed=73)
    streak = periodic_noise([[3, 1.0], [7, 0.5], [15, 0.25]], seed=79, aniso=(1.0, 0.1))   # varies along U → vertical rain streaks
    t = 0.7 + tone * p["tone"] + (det - 0.5) * 0.32 - (streak - 0.5) * p["streaks"] - np.clip(big - 0.62, 0, 1) * 0.5
    t = t * block + (1 - block) * 0.12                      # dark recessed joints
    bc = ramp(np.clip(t, 0, 1), p["ramp"])
    moss = np.clip((periodic_noise([[3, 1.0], [6, 0.5], [12, 0.3]], seed=83) - 0.6) / 0.15, 0, 1) * (1 - 0.85 * block)   # moss lives in the joints
    bc = bc * (1 - moss[..., None] * p["moss"]) + hex_rgb(p["moss_color"]) * (moss[..., None] * p["moss"])
    save(bc, "T_KIT_Masonry_BC")
    save(height_to_normal(h, p["normal"]), "T_KIT_Masonry_N")
    r0, r1 = p["rough"]
    ao = (0.5 + 0.5 * block) * (0.85 + 0.15 * det)
    save(np.stack([ao, r0 + (r1 - r0) * (1 - block * 0.7), np.zeros_like(ao)], -1), "T_KIT_Masonry_ORM")

with open(os.path.join(OUT, "_kit_report.json"), "w") as fh:
    json.dump(report, fh, indent=2)
bad = {k: v for k, v in report.items() if v["seam_x"] > 3 or v["seam_y"] > 3}
rp.log(f"kit done: {len(report)} textures, seam suspects: {bad or 'none'}")
