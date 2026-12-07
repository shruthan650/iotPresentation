"""
Cloud kit — cumulus / cumulus congestus from reference photos (user, 2026-11-21: OneDrive Screenshots/clouds).
Semi-real look (user choice): real cumulus structure, shading kept a touch softer to sit with the stylized islands.

    blender -b --factory-startup -P make_clouds.py

Variants (names read by tools/viewer/env/clouds.js → cloudVariantsFromGLTF):
  ENV_Cloud_Cumulus_A..D     broad flat-based cumulus, asymmetric main tower   (~120 × 60 m, 45–65 m tall)
  ENV_Cloud_Congestus_A..B   towering congestus                                (~90 × 70 m, ~110 m tall)
  ENV_Cloud_Puff_A           small fair-weather scrap                          (~35 m)
  ENV_Cloud_Stratus_A..B     low lumpy decks                                   (~300 m)
  each with _LOD0 (~6k tris), _LOD1 (~1.7k), _LOD2 (~400)

Structure: base SHELF of flattened puffs with 2 stepped lips (layered dark underside) + BODY + random-walk TOWERS,
then recursive cauliflower BILLOWS on the upper/outer hemispheres → metaballs → voxel remesh → hard flat
condensation base. Shading is baked into COLOR_0 on the high-res mesh BEFORE decimation:
  ray-traced self-occlusion (billow crevices) × height gradient (warm grey base → light grey body → warm-white
  crown) × down-facing darkening. No UVs / textures; the runtime shader adds sun + sky light and micro-billows.
Origin = base centre. Writes ENV_Clouds.blend (EXPORT_ENV_Clouds) + renders/stage1/clouds_preview.png.
"""
import os
import sys
import math
import random
import bpy
import bmesh
from mathutils import Vector, noise

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import rp_common as rp  # noqa: E402
import rp_lighting  # noqa: E402
import rp_vcol  # noqa: E402

rp.reset_scene()
col = rp.get_collection("EXPORT_ENV_Clouds")

BASE = rp_vcol._hex_lin("#6e6b68")      # warm dark grey condensation base (semi-real: lifted from the photos' #5d5a57)
BODY = rp_vcol._hex_lin("#cfcfcd")      # light grey body
CROWN = rp_vcol._hex_lin("#f7f3ec")     # warm-white sunlit crown

mat = rp.make_material("M_ENV_Cloud", base=(1, 1, 1), roughness=1.0)
nt = mat.node_tree
bsdf = nt.nodes["Principled BSDF"]
vc = nt.nodes.new("ShaderNodeVertexColor"); vc.layer_name = "Col"; vc.location = (-300, 200)
nt.links.new(vc.outputs["Color"], bsdf.inputs["Base Color"])
bsdf.inputs["Specular IOR Level"].default_value = 0.0


# ---------------------------------------------------------------- puff layout  (c, r, (sx, sy, sz) | None)
def in_ellipse(rng, a, b):
    t = rng.uniform(0, math.tau); s = math.sqrt(rng.uniform(0, 1))
    return math.cos(t) * a * s, math.sin(t) * b * s


def tower(rng, x, y, z, r, steps, shrink=0.87):
    """Wide, heavily overlapping stack of puffs rising from (x, y, z) — a cauliflower DOME, not a finger."""
    out = []
    for _ in range(steps):
        out.append((Vector((x, y, z)), r, None))
        for _k in range(2):                                # flanking puffs keep the column broad
            a = rng.uniform(0, math.tau)
            out.append((Vector((x + math.cos(a) * r * 0.55, y + math.sin(a) * r * 0.4, z - r * 0.15)), r * 0.72, None))
        x += rng.uniform(-0.18, 0.18) * r; y += rng.uniform(-0.12, 0.12) * r
        z += r * rng.uniform(0.55, 0.68); r *= shrink * rng.uniform(0.96, 1.04)
    return out


def layout(rng, kind):
    """Returns (puffs, floor_z, billow generations, stiffness bonus). Base at z ≈ 0. Radii scale with W."""
    P = []
    if kind == "stratus":                                  # wide low deck, lumpy top, flat base — continuous
        R = rng.uniform(140, 170)
        for _ in range(rng.randint(70, 85)):
            x, y = in_ellipse(rng, R, R * 0.55)
            P.append((Vector((x, y, rng.uniform(4, 10))), rng.uniform(22, 34), (1.0, 1.0, 0.55)))
        return P, 2.0, 1, -0.2
    W, D, tall, n_sec = {"cumulus": (rng.uniform(52, 64), rng.uniform(26, 32), rng.randint(4, 5), rng.randint(2, 3)),
                         "congestus": (rng.uniform(40, 48), rng.uniform(30, 36), rng.randint(6, 7), 2),
                         "puff": (rng.uniform(15, 19), rng.uniform(10, 13), 2, 1)}[kind]
    # shelf + lip: flattened puffs INSIDE the footprint so they fuse into one continuous layered underside
    for n, a, zr, rr, sz in ((22, 0.95, (2, 5), (0.18, 0.26), 0.5), (16, 1.02, (0.5, 2.0), (0.14, 0.2), 0.42)):
        for _ in range(n if kind != "puff" else n // 3):
            x, y = in_ellipse(rng, W * a, D * a)
            P.append((Vector((x, y, rng.uniform(*zr))), rng.uniform(*rr) * W, (1.0, 1.0, sz)))
    # dense body (the broad dome everything grows from)
    for _ in range(26 if kind != "puff" else 7):
        x, y = in_ellipse(rng, W * 0.72, D * 0.72)
        P.append((Vector((x, y, rng.uniform(0.1, 0.28) * W)), rng.uniform(0.26, 0.36) * W, None))
    # main tower off-centre (photos) + secondary towers stepping down toward the edges
    mx = rng.uniform(-0.3, 0.3) * W
    P += tower(rng, mx, rng.uniform(-0.15, 0.15) * D, 0.35 * W, (0.5 if kind == "congestus" else 0.42) * W, tall,
               shrink=0.9 if kind == "congestus" else 0.86)
    for k in range(n_sec):
        side = 1 if k % 2 == 0 else -1
        x = max(-W * 0.75, min(W * 0.75, mx + side * rng.uniform(0.4, 0.7) * W))
        P += tower(rng, x, rng.uniform(-0.25, 0.25) * D, 0.28 * W, 0.3 * W, max(1, tall - 2 - k))
    return P, 1.0, 2, -0.4


def billow(rng, puffs, generations, floor_z, min_z):
    """Cauliflower: each puff above the shelf spawns smaller puffs on its upper/outer hemisphere."""
    out = list(puffs)
    frontier = [p for p in puffs if p[0].z > min_z and p[2] is None]
    for _ in range(generations):
        nxt = []
        for c, r, _sz in frontier:
            for _k in range(rng.randint(3, 4)):
                # rounded lumps hugging the parent's upper surface (big + close → cauliflower, not horns)
                d = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(0.35, 1.0))).normalized()
                cc = c + d * r * rng.uniform(0.52, 0.66)
                if cc.z < floor_z + 4:
                    continue
                nxt.append((cc, r * rng.uniform(0.5, 0.6), None))
        out += nxt
        frontier = nxt
    return out


def keep_main_islands(me, keep_frac=0.04):
    """Delete disconnected bits smaller than keep_frac of the largest island (metaball droplets)."""
    bm = bmesh.new(); bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    seen, islands = set(), []
    for v in bm.verts:
        if v.index in seen:
            continue
        stack, isl = [v], []
        seen.add(v.index)
        while stack:
            x = stack.pop(); isl.append(x)
            for e in x.link_edges:
                o = e.other_vert(x)
                if o.index not in seen:
                    seen.add(o.index); stack.append(o)
        islands.append(isl)
    big = max(len(i) for i in islands)
    kill = [v for i in islands if len(i) < big * keep_frac for v in i]
    if kill:
        bmesh.ops.delete(bm, geom=kill, context="VERTS")
    bm.to_mesh(me); bm.free()
    return len(islands), len(kill)


def shade(obj, ao_dist):
    """COLOR_0 = height gradient × down-facing darkening × ray-traced self-occlusion (billow crevices)."""
    rp_vcol.ao_to_vcol(obj, samples=16, distance=ao_dist, ground_z=None, tint=None, floor=0.0)
    me = obj.data
    ca = me.color_attributes["Col"]
    zs = [v.co.z for v in me.vertices]
    z0, z1 = min(zs), max(zs)
    span = max(z1 - z0, 1e-6)
    sm = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(max(0.0, min(1.0, (x - a) / (b - a))))   # noqa: E731
    for v in me.vertices:
        h = (v.co.z - z0) / span
        c = [BASE[k] + (BODY[k] - BASE[k]) * sm(0.0, 0.16, h) for k in range(3)]
        c = [c[k] + (CROWN[k] - c[k]) * sm(0.18, 0.85, h) for k in range(3)]
        down = max(0.0, -v.normal.z)
        c = [x * (1.0 - 0.32 * down * (1.0 - sm(0.0, 0.25, h)) - 0.12 * down) for x in c]
        ao = ca.data[v.index].color[0] ** 1.25
        k_ = 0.5 + 0.5 * ao                                          # semi-real: crevices darken, never black
        ca.data[v.index].color = (c[0] * k_, c[1] * k_, c[2] * k_, 1.0)
    me.color_attributes.active_color = ca


def decimate_copy(src, name, tris):
    o = src.copy(); o.data = src.data.copy(); o.name = o.data.name = name
    col.objects.link(o)
    n = rp.tri_count(o)
    if n > tris:
        d = o.modifiers.new("Dec", "DECIMATE"); d.ratio = tris / n
        rp.apply_all_modifiers(o)
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def build_cloud(name, seed, kind, voxel, tris=(7000, 1800, 400)):
    rng = random.Random(seed)
    puffs, floor_z, gens, stiff = layout(rng, kind)
    puffs = billow(rng, puffs, gens, floor_z, min_z=8.0 if kind != "puff" else 4.0)
    mb = bpy.data.metaballs.new(name + "_mb")
    mb.resolution = mb.render_resolution = voxel * 0.8
    mb.threshold = 0.6
    for c, r, sz in puffs:
        e = mb.elements.new(); e.co = c; e.radius = r; e.stiffness = 2.4 + stiff
        if sz:
            e.type = "ELLIPSOID"; e.size_x, e.size_y, e.size_z = sz
    mbo = bpy.data.objects.new(name + "_mb", mb); bpy.context.scene.collection.objects.link(mbo)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(mbo.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(mbo); bpy.data.metaballs.remove(mb)
    hi = bpy.data.objects.new(name + "_HI", me); col.objects.link(hi)
    rem = hi.modifiers.new("Remesh", "REMESH"); rem.mode = "VOXEL"; rem.voxel_size = voxel
    sm_ = hi.modifiers.new("Smooth", "SMOOTH"); sm_.factor = 0.5; sm_.iterations = 1
    rp.apply_all_modifiers(hi)
    n_isl, n_kill = keep_main_islands(hi.data)
    # hard flat condensation base with a faint undulation (the photos' crisp flat bottom)
    for v in hi.data.vertices:
        if v.co.z < floor_z + 1.5:
            und = 0.6 * noise.noise(Vector((v.co.x * 0.05, v.co.y * 0.05, 0.3)))
            v.co.z = floor_z + und + (v.co.z - floor_z) * 0.08
    hi.data.update()
    bb = [v.co.copy() for v in hi.data.vertices]                       # origin at the base centre
    cx = sum(v.x for v in bb) / len(bb); cy = sum(v.y for v in bb) / len(bb); zmin = min(v.z for v in bb)
    for v in hi.data.vertices:
        v.co -= Vector((cx, cy, zmin))
    for p in hi.data.polygons:
        p.use_smooth = True
    hi.data.update()
    size = max(max(v.co.x for v in hi.data.vertices) - min(v.co.x for v in hi.data.vertices), 30.0)
    shade(hi, ao_dist=size * 0.22)
    rp.log(f"{name}: {len(puffs)} puffs, {n_isl} islands (-{n_kill} stray verts), hi {rp.tri_count(hi):,} tris")
    lods = []
    for k, t in enumerate(tris):
        o = decimate_copy(hi, f"{name}_LOD{k}", t)
        o.data.materials.clear(); o.data.materials.append(mat)
        o.data.color_attributes.active_color = o.data.color_attributes["Col"]
        o["rp_allow_no_uv"] = True
        o["lod_distance"] = (0, 1200, 4000)[k]
        lods.append(o)
    bpy.data.objects.remove(hi)
    return lods


specs = [("Cumulus", "cumulus", 4, 1.0), ("Congestus", "congestus", 2, 1.0), ("Puff", "puff", 1, 0.6), ("Stratus", "stratus", 2, 2.6)]
clouds = []
seed = 300
for label, kind, n, vox in specs:
    for i in range(n):
        clouds.append(build_cloud(f"ENV_Cloud_{label}_{chr(65 + i)}", seed, kind, vox,
                                  tris=(6000, 1700, 400) if kind != "puff" else (2200, 650, 200)))
        seed += 7

# preview layout (glTF keeps transforms; the runtime bakes each LOD's world matrix and recentres it)
for i, lods in enumerate(clouds):
    x = (i % 3) * 200 - 200
    y = (i // 3) * 260
    for k, o in enumerate(lods):
        o.location = (x, y, 0)
        o.hide_render = k > 0

rp.report(list(col.all_objects), "ENV_Clouds", out_json=os.path.join(rp.RENDERS_DIR, "stage1", "ENV_Clouds_report.json"))
rp.save_blend(os.path.join(rp.SOURCE_DIR, "environment", "ENV_Clouds.blend"))

rp.setup_preview_render(res=(1600, 900), samples=32)
rp_lighting.apply("day")
rp.look_at_camera("CAM_CloudPreview", (0, -620, 120), (0, 220, 60), lens=45)
rp.render_to(os.path.join(rp.RENDERS_DIR, "stage1", "clouds_preview.png"))
