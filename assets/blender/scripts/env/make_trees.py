"""
Stage 3 — shared tree kit (plan §4 'Trees'): 7 species, LOD0 / LOD1 / LOD2 (cross-card impostor).

    blender -b --factory-startup -P make_trees.py

Each tree = one object, two materials: M_ENV_Bark (shared tileable kit bark, COLOR_0 AO) and
M_ENV_Leaves (T_ENV_LeafAtlas_BC, alpha MASK 0.5, double-sided). Leaf cards carry SPHERICAL custom
normals (crown-centre → card) so a crown shades like one soft volume (stylized anime foliage);
inner cards are darkened in COLOR_0. LOD2 = two crossed quads using T_ENV_TreeImpostors_BC, rendered
from the LOD0 tree itself. Origin at the trunk base.
"""
import os
import sys
import math
import random
import numpy as np
import bpy
import bmesh
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
import rp_common as rp  # noqa: E402
import rp_materials as rpm  # noqa: E402
import rp_vcol  # noqa: E402
import rp_lighting  # noqa: E402

rp.reset_scene()
COL = rp.get_collection("EXPORT_ENV_Trees")
WORK = rp.get_collection("WORK_Trees")
KIT = os.path.join(rp.TEX_SOURCE_DIR, "kit")

# ---------------------------------------------------------------- materials
BARK = rp_vcol.use_in_material(rpm.kit("M_ENV_Bark", "Bark"))


def leaf_material(name="M_ENV_Leaves", image="T_ENV_LeafAtlas_BC.png"):
    m = rp.make_material(name, roughness=0.8, double_sided=True)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.location = (-700, 200)
    tex.image = bpy.data.images.load(os.path.join(KIT, image))
    vc = nt.nodes.new("ShaderNodeVertexColor"); vc.layer_name = "Col"; vc.location = (-700, 450)
    mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.location = (-350, 300)
    mix.inputs["Factor"].default_value = 1.0
    nt.links.new(tex.outputs["Color"], mix.inputs["A"]); nt.links.new(vc.outputs["Color"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    # alpha clip in the form the glTF exporter maps to alphaMode MASK (cutoff 0.5)
    gt = nt.nodes.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.location = (-350, 0)
    gt.inputs[1].default_value = 0.35  # <0.5: mipmapped alpha erodes cards at distance
    nt.links.new(tex.outputs["Alpha"], gt.inputs[0]); nt.links.new(gt.outputs["Value"], bsdf.inputs["Alpha"])
    try:
        m.surface_render_method = "DITHERED"
    except AttributeError:
        m.blend_method = "CLIP"
    return m


LEAVES = leaf_material()
BLOSSOM = leaf_material("M_ENV_Blossom", "T_ENV_BlossomAtlas_BC.png")
# (u0, v0, size) of each card cell: 2x2 leaf atlas cells, blossom = its whole own atlas
CELLS = {"broad": (0.0, 0.5, 0.5), "round": (0.5, 0.5, 0.5), "pine": (0.0, 0.0, 0.5), "bonsai": (0.5, 0.0, 0.5),
         "blossom": (0.0, 0.0, 1.0)}


# ---------------------------------------------------------------- branching
def grow(rng, base, direction, length, radius, depth, spec, segs, tips):
    """Recursive branch: appends polyline segments (pts, radii) to segs and crown cluster points to tips."""
    pts, radii = [base], [radius]
    d = direction.normalized()
    p = base.copy()
    n = 5
    for i in range(1, n + 1):
        d = (d + Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.3, 0.6))) * spec["wiggle"] + Vector((0, 0, spec["up"]))).normalized()
        p = p + d * (length / n)
        pts.append(p.copy())
        radii.append(radius * (1 - 0.55 * i / n))
    segs.append((pts, radii))
    if depth == 0:
        tips.append(p)
        return
    nchild = rng.randint(*spec["children"])
    for k in range(nchild):
        t = rng.uniform(spec["fork_from"], 0.95)
        idx = min(n, max(1, int(t * n)))
        start = pts[idx]
        ang = k / nchild * math.tau + rng.uniform(-0.5, 0.5)
        out = Vector((math.cos(ang), math.sin(ang), 0))
        cd = (d * spec["follow"] + out * spec["spread"] + Vector((0, 0, spec["rise"]))).normalized()
        grow(rng, start, cd, length * spec["shrink"], radii[idx] * 0.72, depth - 1, spec, segs, tips)


def grow_conifer(rng, spec, segs, tips):
    """Straight trunk + tiered whorls of drooping branches shortening toward the top (cone silhouette).
    tips get one cluster point every ~0.7 m along each branch so needle cards cover the whole branch."""
    H, R = spec["h"], spec["r"]
    trunk = [Vector((0, 0, -0.1 + H * i / 8)) for i in range(9)]
    segs.append((trunk, [R * (1 - 0.85 * i / 8) for i in range(9)]))
    tiers = spec.get("tiers", 7)
    for k in range(tiers):
        f = k / tiers
        z = H * (0.22 + 0.72 * f)
        L = spec.get("base_len", 3.0) * (1 - f) ** 0.9 + 0.5
        n = rng.randint(5, 7)
        for j in range(n):
            a = j / n * math.tau + rng.uniform(-0.3, 0.3) + k * 0.6
            d = Vector((math.cos(a), math.sin(a), 0))
            pts = [Vector((0, 0, z))]
            for i in range(1, 5):
                t = i / 4
                pts.append(Vector((0, 0, z)) + d * L * t + Vector((0, 0, -0.35 * L * t * t + 0.15 * t)))
            segs.append((pts, [R * 0.35 * (1 - 0.7 * i / 4) for i in range(5)]))
            for i in range(1, 5):
                tips.append(pts[i])
    tips.append(Vector((0, 0, H * 0.98)))


def tube_mesh(name, segs, ring=8):
    """Swept tapered tubes for all branch polylines → one bmesh object (UV: u around, v along)."""
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    for pts, radii in segs:
        rings = []
        vacc = 0.0
        prev = None
        for i, (p, r) in enumerate(zip(pts, radii)):
            t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            a = t.orthogonal().normalized()
            b = t.cross(a)
            if prev is not None:
                vacc += (p - prev).length
            prev = p
            rings.append(([bm.verts.new(p + (a * math.cos(k / ring * math.tau) + b * math.sin(k / ring * math.tau)) * r)
                           for k in range(ring)], vacc, r))
        for (r0, v0, rad0), (r1, v1, rad1) in zip(rings[:-1], rings[1:]):
            for k in range(ring):
                k2 = (k + 1) % ring
                f = bm.faces.new((r0[k], r0[k2], r1[k2], r1[k]))
                circ = 2 * math.pi * max(rad0, 0.05)
                for loop, (kk, vv) in zip(f.loops, ((k, v0), (k + 1, v0), (k + 1, v1), (k, v1))):
                    loop[uvl].uv = (kk / ring * circ / 0.8, vv / 0.8)
        tip = bm.verts.new(pts[-1] + (pts[-1] - pts[-2]).normalized() * radii[-1])
        for k in range(ring):
            bm.faces.new((rings[-1][0][k], rings[-1][0][(k + 1) % ring], tip))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me)
    WORK.objects.link(o)
    for p in me.polygons:
        p.use_smooth = True
    return o


def card_mesh(name, clusters, cell, card_size, cards_per, rng, crown_c, flat=False):
    """Leaf cards around cluster points; spherical custom normals from the crown centre."""
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    col = bm.loops.layers.float_color.new("Col")
    u0, v0, csz = CELLS[cell]
    rad = max((c - crown_c).length for c in clusters) + card_size
    for c in clusters:
        for _ in range(cards_per):
            if flat:   # cloud pad: disc of radius ~1.1 card, thin in z
                rr, aa = math.sqrt(rng.uniform(0, 1)) * card_size * 1.1, rng.uniform(0, math.tau)
                p = c + Vector((math.cos(aa) * rr, math.sin(aa) * rr, rng.uniform(-0.12, 0.22) * card_size))
            else:
                p = c + Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.6, 0.8))) * card_size * 0.6
            if flat:   # bonsai pads: near-horizontal cards
                nrm = Vector((rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25), 1)).normalized()
            else:
                nrm = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))).normalized()
            a = nrm.orthogonal().normalized()
            b = nrm.cross(a)
            rot = rng.uniform(0, math.tau)
            a, b = a * math.cos(rot) + b * math.sin(rot), -a * math.sin(rot) + b * math.cos(rot)
            s = card_size * rng.uniform(0.8, 1.2)
            vs = [bm.verts.new(p + (a * dx + b * dy) * s * 0.5) for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            f = bm.faces.new(vs)
            depth = (p - crown_c).length / rad
            shade = 0.55 + 0.45 * min(1.0, depth) ** 0.7       # inner cards darker → volume
            for loop, (uu, vv) in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
                loop[uvl].uv = (u0 + uu * csz, v0 + vv * csz)
                loop[col] = (shade, shade, shade, 1.0)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me)
    WORK.objects.link(o)
    # spherical normals: each vertex normal points from the crown centre (soft, cloud-like shading)
    cn = [((v.co - crown_c) if not flat else (v.co - crown_c + Vector((0, 0, rad)))).normalized() for v in me.vertices]
    for p in me.polygons:
        p.use_smooth = True
    me.normals_split_custom_set_from_vertices(cn)
    return o


SPECS = {
    "Broadleaf_A": dict(h=3.4, r=0.32, depth=3, children=(2, 3), shrink=0.62, wiggle=0.25, up=0.05, follow=0.5, spread=0.8, rise=0.55, fork_from=0.55,
                        cell="broad", card=1.6, cards=7, seed=11),
    "Broadleaf_B": dict(h=4.2, r=0.38, depth=3, children=(3, 3), shrink=0.58, wiggle=0.2, up=0.08, follow=0.45, spread=0.9, rise=0.4, fork_from=0.5,
                        cell="broad", card=1.7, cards=7, seed=12),
    "Broadleaf_C": dict(h=2.6, r=0.26, depth=3, children=(2, 3), shrink=0.66, wiggle=0.3, up=0.02, follow=0.4, spread=1.0, rise=0.35, fork_from=0.45,
                        cell="broad", card=1.4, cards=6, seed=13),
    "RoundCrown_A": dict(h=3.6, r=0.3, depth=3, children=(3, 4), shrink=0.5, wiggle=0.15, up=0.1, follow=0.6, spread=0.6, rise=0.7, fork_from=0.7,
                         cell="round", card=1.5, cards=10, seed=21),
    "RoundCrown_B": dict(h=2.8, r=0.24, depth=3, children=(3, 4), shrink=0.52, wiggle=0.15, up=0.1, follow=0.6, spread=0.6, rise=0.7, fork_from=0.7,
                         cell="round", card=1.2, cards=9, seed=22),
    "Pine_A": dict(h=8.5, r=0.3, conifer=True, tiers=8, base_len=3.2, cell="pine", card=1.6, cards=6, seed=31, droop=True),
    "Bonsai_A": dict(h=3.0, r=0.34, depth=2, children=(3, 4), shrink=0.7, wiggle=0.45, up=-0.02, follow=0.3, spread=1.0, rise=0.15, fork_from=0.35,
                     cell="bonsai", card=1.3, cards=22, seed=41, flat=True),
    "Cherry_A": dict(h=3.2, r=0.3, depth=3, children=(2, 3), shrink=0.64, wiggle=0.35, up=0.0, follow=0.35, spread=1.0, rise=0.3,
                     fork_from=0.45, cell="blossom", card=1.5, cards=9, seed=51),
}


def build_tree(name, spec):
    rng = random.Random(spec["seed"])
    segs, tips = [], []
    if spec.get("conifer"):
        grow_conifer(rng, spec, segs, tips)
    else:
        grow(rng, Vector((0, 0, -0.1)), Vector((0, 0, 1)), spec["h"], spec["r"], spec["depth"], spec, segs, tips)
    trunk = tube_mesh(f"{name}_trunkwork", segs)
    trunk.data.materials.append(BARK)
    rpm.uv_world_scale  # (UVs already metric via tube_mesh)
    rp_vcol.ao_to_vcol(trunk, samples=12, distance=1.0, ground_z=0.0)
    crown_c = sum(tips, Vector()) / len(tips)
    if spec.get("flat"):
        crown_c = Vector((crown_c.x, crown_c.y, min(t.z for t in tips) - 0.4))
    leaves = card_mesh(f"{name}_leafwork", tips, spec["cell"], spec["card"], spec["cards"], rng, crown_c, flat=spec.get("flat", False))
    leaves.data.materials.append(BLOSSOM if spec["cell"] == "blossom" else LEAVES)
    # join → one object, two materials
    with bpy.context.temp_override(active_object=trunk, selected_editable_objects=[trunk, leaves], selected_objects=[trunk, leaves]):
        bpy.ops.object.join()
    trunk.name = trunk.data.name = f"ENV_Tree_{name}_LOD0"
    rp.link_only(trunk, COL)
    trunk["lod_distance"] = 0
    trunk["rp_allow_nonmanifold"] = True     # cards are open quads by design
    # LOD1: rebuilt from the same growth — 4-sided trunk tubes + half the cards (trunks dominate tri count)
    rng1 = random.Random(spec["seed"] + 1000)
    t1 = tube_mesh(f"{name}_trunk1", segs, ring=4)
    t1.data.materials.append(BARK)
    rp_vcol.ao_to_vcol(t1, samples=8, distance=1.0, ground_z=0.0)
    l1c = card_mesh(f"{name}_leaf1", tips, spec["cell"], spec["card"] * 1.15, max(2, spec["cards"] // 2), rng1, crown_c,
                    flat=spec.get("flat", False))
    l1c.data.materials.append(BLOSSOM if spec["cell"] == "blossom" else LEAVES)
    with bpy.context.temp_override(active_object=t1, selected_editable_objects=[t1, l1c], selected_objects=[t1, l1c]):
        bpy.ops.object.join()
    t1.name = t1.data.name = f"ENV_Tree_{name}_LOD1"
    rp.link_only(t1, COL)
    t1["lod_distance"] = 45
    t1["rp_allow_nonmanifold"] = True
    return trunk, t1, len(tips)


def lod1_from(o):
    """Half the leaf cards (every other card face) + coarser trunk."""
    l1 = o.copy(); l1.data = o.data.copy()
    l1.name = l1.data.name = o.name.replace("_LOD0", "_LOD1")
    COL.objects.link(l1)
    bm = bmesh.new(); bm.from_mesh(l1.data)
    leaf_idx = [i for i, m in enumerate(l1.data.materials) if m.name in ("M_ENV_Leaves", "M_ENV_Blossom")][0]
    cards = [f for f in bm.faces if f.material_index == leaf_idx]
    kill = cards[1::2]
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    bm.to_mesh(l1.data); bm.free()
    l1["lod_distance"] = 45
    l1["rp_allow_nonmanifold"] = True
    return l1


# ---------------------------------------------------------------- build trees
trees = []
for name, spec in SPECS.items():
    o, l1, ntips = build_tree(name, spec)
    trees.append((name, o, l1))
    rp.log(f"{name}: tips {ntips}, LOD0 {rp.tri_count(o)} tris, LOD1 {rp.tri_count(l1)} tris, height {o.dimensions.z:.1f} m")

# ---------------------------------------------------------------- LOD2 impostors: render each tree, pack 4x2 atlas
rp.setup_preview_render(res=(512, 512), samples=24)
scn = bpy.context.scene
scn.render.film_transparent = True
rp_lighting.apply("day")
cam_data = bpy.data.cameras.new("CAM_Impostor"); cam_data.type = "ORTHO"
cam = bpy.data.objects.new("CAM_Impostor", cam_data); scn.collection.objects.link(cam); scn.camera = cam
IMP_DIR = os.path.join(rp.RENDERS_DIR, "stage3", "impostors")
os.makedirs(IMP_DIR, exist_ok=True)
atlas = np.zeros((1024, 2048, 4), np.float32)
for i, (name, o, l1) in enumerate(trees):
    for other in COL.objects:
        other.hide_render = other is not o
    dims = o.dimensions
    size = max(dims.z, dims.x, dims.y) * 1.05
    cam_data.ortho_scale = size
    cam.location = (0, -50, size / 2 - 0.1)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    path = os.path.join(IMP_DIR, f"{name}.png")
    scn.render.filepath = path
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(path)
    px = np.empty(512 * 512 * 4, np.float32); img.pixels.foreach_get(px)
    r, c = divmod(i, 4)
    atlas[(1 - r) * 512:(2 - r) * 512, c * 512:(c + 1) * 512] = px.reshape(512, 512, 4)
    o["impostor_size"] = size
for other in COL.objects:
    other.hide_render = False
# un-premultiply edges: bleed colour into transparent texels to avoid dark halos
a = atlas[..., 3:]
rgb = np.where(a > 1e-3, atlas[..., :3] / np.maximum(a, 1e-3), 0)
for _ in range(4):
    m = (a > 0.02).astype(np.float32)
    acc = sum(np.roll(np.roll(rgb * m, dy, 0), dx, 1) for dy in (-1, 0, 1) for dx in (-1, 0, 1))
    cnt = sum(np.roll(np.roll(m, dy, 0), dx, 1) for dy in (-1, 0, 1) for dx in (-1, 0, 1))
    rgb = np.where(m > 0, rgb, acc / np.maximum(cnt, 1e-6))
atlas[..., :3] = np.clip(rgb, 0, 1)
imp_img = bpy.data.images.new("T_ENV_TreeImpostors_BC", 2048, 1024, alpha=True)
imp_img.pixels.foreach_set(atlas.ravel())
imp_path = os.path.join(KIT, "T_ENV_TreeImpostors_BC.png")
imp_img.filepath_raw = imp_path; imp_img.file_format = "PNG"; imp_img.save()
imp_img.source = "FILE"; imp_img.filepath = imp_path; imp_img.reload()

imat = rp.make_material("M_ENV_TreeImpostor", roughness=0.9, double_sided=True)
nt = imat.node_tree; bsdf = nt.nodes["Principled BSDF"]
t = nt.nodes.new("ShaderNodeTexImage"); t.image = imp_img; t.location = (-600, 200)
nt.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
gt = nt.nodes.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = 0.35  # <0.5: mipmapped alpha erodes cards at distance; gt.location = (-300, 0)
nt.links.new(t.outputs["Alpha"], gt.inputs[0]); nt.links.new(gt.outputs["Value"], bsdf.inputs["Alpha"])
try:
    imat.surface_render_method = "DITHERED"
except AttributeError:
    imat.blend_method = "CLIP"

for i, (name, o, l1) in enumerate(trees):
    size = o["impostor_size"]
    r, c = divmod(i, 4)
    u0, v0 = c * 0.25, (1 - r) * 0.5
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    for ang in (0.0, math.pi / 2):
        ca, sa = math.cos(ang), math.sin(ang)
        q = [Vector((-size / 2 * ca, -size / 2 * sa, -0.1)), Vector((size / 2 * ca, size / 2 * sa, -0.1)),
             Vector((size / 2 * ca, size / 2 * sa, size - 0.1)), Vector((-size / 2 * ca, -size / 2 * sa, size - 0.1))]
        f = bm.faces.new([bm.verts.new(p) for p in q])
        for loop, (uu, vv) in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            loop[uvl].uv = (u0 + uu * 0.25, v0 + vv * 0.5)
    me = bpy.data.meshes.new(f"ENV_Tree_{name}_LOD2"); bm.to_mesh(me); bm.free()
    l2 = bpy.data.objects.new(me.name, me); COL.objects.link(l2)
    me.materials.append(imat)
    l2["lod_distance"] = 140
    l2["rp_allow_nonmanifold"] = True

# ---------------------------------------------------------------- report, save, preview sheet
for wobj in list(WORK.objects):
    bpy.data.objects.remove(wobj)
for i, (name, o, l1) in enumerate(trees):
    x = (i - (len(trees) - 1) / 2) * 8.0; y = 0.0   # centred single row for the review sheet (no tree hides another)
    for ob in COL.objects:
        if ob.name.startswith(f"ENV_Tree_{name}_LOD"):
            ob.location = (x, y, 0)
            ob.hide_render = not ob.name.endswith("_LOD0")
rp.report(list(COL.objects), "ENV_Trees", out_json=os.path.join(rp.RENDERS_DIR, "stage3", "trees_report.json"))
rp.save_blend(os.path.join(rp.SOURCE_DIR, "environment", "ENV_Trees.blend"))

scn.render.film_transparent = False
bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 5, 0))
g = bpy.context.active_object; g.name = "TST_Preview_Ground"
g.data.materials.append(rpm.kit("M_TST_GroundGrass", "Grass", tiling=16))
rp.link_only(g, rp.get_collection("PREVIEW_Only"))
rp.setup_preview_render(res=(1600, 900), samples=48)
rp_lighting.apply("day")
rp.look_at_camera("CAM_Trees", (0, -44, 7), (0, 0, 4.2), lens=22)
rp.render_to(os.path.join(rp.RENDERS_DIR, "stage3", "trees_preview.png"))
