"""
Shared sky asset: the two moons (plan §1F/§3.5 'Two moons'; moved out of ISL_Elbaf on review 2026-11-20).

    blender -b --factory-startup -P make_moons.py

Writes:
  assets/textures/source/env/T_ENV_Moon_BC.png   2048x1024 equirect crater albedo (numpy; maria + ~420 craters)
  assets/blender/source/environment/ENV_Moons.blend  (EXPORT_ENV_Moons) + preview render

Hierarchy: ENV_Moons (root empty, origin = observer) → ENV_Moon_A / ENV_Moon_B (UV spheres placed ~3 km away).
The website keeps the root at the camera position (sky-dome style) so the moons stay put while flying the
route; scale the root to push them further. extras.rp_runtime_material = "moon" (tools/viewer/env/moons.js:
textured, soft terminator lit by the preset sun, faint rim glow, no fog).
"""
import os
import sys
import math
import numpy as np
import bpy
from mathutils import Vector, Matrix

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import rp_common as rp  # noqa: E402
import rp_materials as rpm  # noqa: E402
import rp_lighting  # noqa: E402

rp.reset_scene()
col = rp.get_collection("EXPORT_ENV_Moons")
prev = rp.get_collection("PREVIEW_Only")
TEX_DIR = os.path.join(rp.TEX_SOURCE_DIR, "env")
os.makedirs(TEX_DIR, exist_ok=True)
rng = np.random.default_rng(2026)

# ---------------------------------------------------------------- crater albedo (equirect, rows bottom→top = south→north)
W, H = 2048, 1024
u = (np.arange(W, dtype=np.float32) + 0.5) / W
v = (np.arange(H, dtype=np.float32) + 0.5) / H
lon = u * 2 * np.pi - np.pi
lat = v * np.pi - np.pi / 2
LON, LAT = np.meshgrid(lon, lat)
D = np.stack([np.cos(LAT) * np.cos(LON), np.cos(LAT) * np.sin(LON), np.sin(LAT)], -1).astype(np.float32)   # H,W,3


def sph_noise(freqs, amps, n_waves=12):
    out = np.zeros((H, W), np.float32)
    for f, a in zip(freqs, amps):
        for _ in range(n_waves):
            d = rng.normal(size=3); d /= np.linalg.norm(d)
            out += a / n_waves * np.sin(f * (D @ d.astype(np.float32)) + rng.uniform(0, 2 * np.pi))
    return out


maria = sph_noise((2.5, 4.0), (1.0, 0.5))
maria = np.clip((maria - 0.05) * 3.0, 0, 1)                 # dark basalt plains
fine = sph_noise((18, 40, 90), (0.5, 0.3, 0.2), n_waves=10)
height = np.zeros((H, W), np.float32)
for i in range(420):
    c = rng.normal(size=3); c /= np.linalg.norm(c)
    r = float(np.clip(0.008 * (1 / max(rng.random(), 0.02)) ** 0.75, 0.008, 0.16))   # power-law crater sizes (radians)
    ang = np.arccos(np.clip(D @ c.astype(np.float32), -1, 1))
    m = ang < r * 1.6
    if not m.any():
        continue
    d = ang[m] / r
    prof = np.where(d < 0.85, -0.55 * (1 - (d / 0.85) ** 2), 0.0) + 0.45 * np.exp(-((d - 0.95) / 0.12) ** 2)
    height[m] += prof * (0.5 + 0.5 * min(1.0, r / 0.05))
base = np.array([0.86, 0.88, 0.93], np.float32)
dark = np.array([0.55, 0.59, 0.68], np.float32)
alb = base[None, None] * (1 - maria[..., None]) + dark[None, None] * maria[..., None]
shade = 1.0 + 0.10 * fine + 0.22 * height
alb = np.clip(alb * shade[..., None], 0, 1)
img = bpy.data.images.new("T_ENV_Moon_BC", W, H, alpha=False)
img.pixels.foreach_set(np.concatenate([alb, np.ones((H, W, 1), np.float32)], 2).ravel())
img.filepath_raw = os.path.join(TEX_DIR, "T_ENV_Moon_BC.png"); img.file_format = "PNG"; img.save()
rp.log("wrote T_ENV_Moon_BC.png (2048x1024)")

# ---------------------------------------------------------------- material + spheres
mat = rp.make_material("M_ENV_Moon", base=(0.85, 0.87, 0.92), roughness=1.0)
nt = mat.node_tree
tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img; tex.location = (-400, 200)
bsdf = nt.nodes["Principled BSDF"]
nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
bsdf.inputs["Specular IOR Level"].default_value = 0.0

root = bpy.data.objects.new("ENV_Moons", None); col.objects.link(root)
root["rp_note"] = "keep at camera position (sky-dome); children ~3 km out"
MOONS = (("ENV_Moon_A", Vector((-0.50, 0.78, 0.40)), 3000.0, 380.0, 0.0),
         ("ENV_Moon_B", Vector((0.62, 0.74, 0.20)), 3000.0, 560.0, 2.4))
for name, d, dist, r, spin in MOONS:
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=r, location=(0, 0, 0))
    o = bpy.context.active_object; o.name = o.data.name = name
    rp.link_only(o, col)
    o.data.transform(Matrix.Rotation(spin, 4, "Z") @ Matrix.Rotation(0.35, 4, "X"))   # different face per moon
    o.data.materials.append(mat)
    for p in o.data.polygons:
        p.use_smooth = True
    o.location = d.normalized() * dist
    o.parent = root
    o["rp_runtime_material"] = "moon"
    o["rp_allow_nonmanifold"] = True                         # UV-sphere poles
rp.report([o for o in col.objects if o.type == "MESH"], "ENV_Moons",
          out_json=os.path.join(rp.RENDERS_DIR, "stage3", "moons_report.json"))
rp.save_blend(os.path.join(rp.SOURCE_DIR, "environment", "ENV_Moons.blend"))

# ---------------------------------------------------------------- preview (twilight sky, looking at both moons)
rp.setup_preview_render(res=(1472, 828), samples=32)
rp_lighting.apply("twilight")
rp.look_at_camera("CAM_Moons", (0, 0, 20), (150, 3000, 1000), lens=18)
rp.render_to(os.path.join(rp.RENDERS_DIR, "stage3", "moons_preview.png"))
