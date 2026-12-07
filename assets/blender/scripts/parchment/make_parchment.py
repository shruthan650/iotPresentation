"""
Stage 5 — PRM_Parchment: the presentation scroll (plan §6).

    blender -b --factory-startup -P make_parchment.py [-- --no-render]

Parts (root empty PRM_Parchment, origin = dock deck centre at sea level; the slide faces -Y):
  PRM_Parchment_Sheet      skinned paper (≈20k tris). Top end wound on the top rod (static); the sheet hangs
                           in the XZ plane and its lower end winds round the bottom rod as a real SPIRAL roll
                           (layers 3.5 mm apart). UV0 = paper texture, UV1 ("ContentUV") = 16:9 slide area
                           mapped to 0..1 (outside the slide the values leave 0..1 → runtime masks).
  PRM_Parchment_RodBottom  bottom dowel + brass knobs, skinned 100 % to bone PRM_RodBottom (follows the roll)
  PRM_Parchment_Frame      carved easel: posts, back legs, crossbar with scroll curls, top dowel, rope bindings
  PRM_Parchment_Brass      knobs / finials / caps
  PRM_Parchment_TopRod     top dowel + brass knobs + accent ribbons (kept when the scroll hangs without its easel)
  PRM_Parchment_Accent     post bands in the island accent colour (M_PRM_Accent; variants in extras)
Modes (root extras rp_modes): 'easel' = everything; 'hanging' = hide Frame/Dock/Accent/Brass, scale the root uniformly.
  PRM_Parchment_Dock       plank deck on piles (hide it when the scroll stands on rock)
Rig: PRM_Root → 98 chain bones (2.5 cm each) down the sheet + PRM_RodBottom. Each frame of the clips is posed
from the analytic roll (flat above the contact point; spiral curvature 1/r(ψ) inside the roll).
Clips (armature): PRM_Unroll (2.5 s, rolled → open, ease in/out), PRM_Idle_Flutter (4 s loop, open).
Rest pose (export frame 0) = open, no flutter.
"""
import os
import sys
import math
import json
import numpy as np
import bpy
import bmesh
from mathutils import Vector, Matrix, Quaternion

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import rp_common as rp  # noqa: E402
import rp_materials as rpm  # noqa: E402
import rp_roofs as rr  # noqa: E402
import rp_vcol  # noqa: E402
import rp_lighting  # noqa: E402

ARGS = rp.script_args()
rp.reset_scene()
COL = rp.get_collection("EXPORT_PRM_Parchment")
PREV = rp.get_collection("PREVIEW_Only")
TEX_DIR = os.path.join(rp.TEX_SOURCE_DIR, "parchment")
os.makedirs(TEX_DIR, exist_ok=True)
scn = bpy.context.scene
scn.render.fps = 30

# ---------------------------------------------------------------- dimensions (metres)
W = 3.4                  # sheet width
L = 2.0                  # visible length when open
BRES = 0.45              # paper still wound on the bottom rod when open
TRES = 0.45              # paper permanently wound on the top rod
LTOT = L + BRES          # chain-rigged length
TOP = 2.75               # top contact height above the deck origin (deck top z = 0.3)
DECK = 0.3
R0 = 0.05                # first paper layer radius on each rod
ROD_R = 0.045
CW = 0.0035 / (2 * math.pi)   # spiral growth per radian (paper "thickness" 3.5 mm per turn)
LEN = 0.025              # bone length
NB = int(round(LTOT / LEN))   # 98
STEP = 0.0125            # row spacing (2 rows per bone)
NX = 44
WC, HC, MC = 3.2, 1.8, 0.1    # content (16:9) width/height and top margin
SIGN = -1.0              # bend direction: roll curls to +Y (behind the slide)
ACCENTS = {"marineford": "#c8272d", "skypiea": "#f4c542", "fishman": "#2fb7c8", "wano": "#7b4bb3", "elbaf": "#e07a2e"}


def theta_max(R):
    return (-R0 + math.sqrt(R0 * R0 + 2 * CW * R)) / CW


def roll_out(R):
    return R0 + CW * theta_max(R)


def psi_of(a, r_out):
    """Angle travelled into a spiral roll after arc length a from the contact point (radius shrinks inward)."""
    d = r_out * r_out - 2 * CW * a
    return (r_out - math.sqrt(max(d, 0.0))) / CW


def waviness(x, s):
    return 0.006 * math.sin(x * 2.3 + s * 1.7) + 0.004 * math.sin(x * 5.1 - s * 3.3)


# ---------------------------------------------------------------- materials
def paper_texture():
    """Aged parchment albedo: kit paper tiled + stains + burnt/torn long edges (alpha)."""
    kit = bpy.data.images.load(os.path.join(rp.TEX_SOURCE_DIR, "kit", "T_KIT_Paper_BC.png"), check_existing=True)
    kw, kh = kit.size
    kp = np.array(kit.pixels[:], np.float32).reshape(kh, kw, 4)[..., :3]
    N = 2048
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / N
    tile = kp[((yy * 3 * kh) % kh).astype(int), ((xx * 3 * kw) % kw).astype(int)]
    rng = np.random.default_rng(55)

    def blobs(n, rmin, rmax):
        f = np.zeros((N, N), np.float32)
        for _ in range(n):
            cx, cy, r = rng.random(), rng.random(), rng.uniform(rmin, rmax)
            d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / r
            f += np.clip(1 - d, 0, 1) ** 2 * rng.uniform(0.4, 1.0)
        return f

    stains = np.clip(blobs(26, 0.03, 0.14), 0, 1)
    rings = np.zeros((N, N), np.float32)
    for _ in range(5):                                       # tea/coffee rings
        cx, cy, r = rng.random(), rng.random(), rng.uniform(0.03, 0.07)
        d = np.abs(np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) - r)
        rings += np.exp(-(d / 0.0035) ** 2) * 0.6
    edge_noise = np.zeros((N,), np.float32)
    for k in range(1, 40):
        edge_noise += np.sin(yy[:, 0] * k * 6.283 * rng.uniform(0.8, 1.2) + rng.uniform(0, 6.28)) / k
    edge_noise = edge_noise / np.abs(edge_noise).max()
    tear = 0.012 + 0.008 * edge_noise[:, None]               # torn depth per row (fraction of width)
    dist = np.minimum(xx, 1 - xx)                            # distance to the long (side) edges
    alpha = (dist > tear).astype(np.float32)
    burn = np.clip(1 - (dist - tear) / 0.035, 0, 1) ** 1.5   # scorched band next to the tear
    warm = np.array([0.95, 0.86, 0.66], np.float32)
    col = tile * warm[None, None] * 1.08
    col *= (1 - 0.22 * stains[..., None] * np.array([0.9, 1.0, 1.25], np.float32))
    col *= (1 - 0.25 * np.clip(rings, 0, 1)[..., None])
    col = col * (1 - 0.75 * burn[..., None]) + np.array([0.18, 0.09, 0.04], np.float32) * 0.75 * burn[..., None]
    out = np.concatenate([np.clip(col, 0, 1), alpha[..., None]], 2)
    img = bpy.data.images.new("T_PRM_Paper_BC", N, N, alpha=True)
    img.pixels.foreach_set(out.ravel())
    img.filepath_raw = os.path.join(TEX_DIR, "T_PRM_Paper_BC.png"); img.file_format = "PNG"; img.save()
    rp.log("wrote T_PRM_Paper_BC.png")
    return img


def paper_material(img):
    mat, nt, bsdf = rpm._base("M_PRM_Paper", double_sided=True)
    uv = nt.nodes.new("ShaderNodeUVMap"); uv.uv_map = "UVMap"; uv.location = (-1100, 0)
    bc = nt.nodes.new("ShaderNodeTexImage"); bc.image = img; bc.location = (-700, 250)
    nt.links.new(uv.outputs["UV"], bc.inputs["Vector"])
    nt.links.new(bc.outputs["Color"], bsdf.inputs["Base Color"])
    gt = nt.nodes.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = 0.5; gt.location = (-350, 100)
    nt.links.new(bc.outputs["Alpha"], gt.inputs[0]); nt.links.new(gt.outputs["Value"], bsdf.inputs["Alpha"])   # → glTF alphaMode MASK
    mp = nt.nodes.new("ShaderNodeMapping"); mp.location = (-900, -200); mp.inputs["Scale"].default_value = (3, 3, 1)
    nt.links.new(uv.outputs["UV"], mp.inputs["Vector"])
    rpm._wire_orm_normal(mat, nt, bsdf, "Paper", mp.outputs["Vector"], normal_strength=0.6)
    try:
        mat.surface_render_method = "DITHERED"
    except AttributeError:
        mat.blend_method = "CLIP"
    mat["rp_alpha_mode"] = "MASK"
    return mat


PAPER = paper_material(paper_texture())
WOOD = rp_vcol.use_in_material(rpm.kit("M_PRM_Wood", "Wood_Mast"))
BRASS = rpm.metal("M_PRM_Brass", "#c9a24a", roughness=0.33, grunge=0.15)
ACCENT = rp.make_material("M_PRM_Accent", base=rp_vcol._hex_lin(ACCENTS["marineford"]), roughness=0.55, double_sided=True)

# ---------------------------------------------------------------- the sheet (bind pose: straight, top end wound)
r_top = roll_out(TRES)
TOPC = Vector((0, r_top, TOP))                           # top rod centre
bm = bmesh.new()
uv0 = bm.loops.layers.uv.new("UVMap")
uv1 = bm.loops.layers.uv.new("ContentUV")
rows_s = [-TRES + k * STEP for k in range(int(round((TRES + LTOT) / STEP)) + 1)]
grid = []
for s in rows_s:
    row = []
    for i in range(NX + 1):
        x = (i / NX - 0.5) * W
        if s < 0:                                             # wound on the top rod (static)
            a = -s
            ps = psi_of(a, r_top); r = r_top - CW * ps
            p = TOPC + Vector((0, -math.cos(ps) * r, math.sin(ps) * r)) + Vector((x, 0, 0))
        else:
            p = Vector((x, waviness(x, s) * min(1.0, s / 0.3), TOP - s))
        row.append(bm.verts.new(p))
    grid.append(row)
for j in range(len(rows_s) - 1):
    for i in range(NX):
        # winding → normal −Y: the slide side (facing the audience) is the FRONT face (runtime inks front faces only)
        f = bm.faces.new((grid[j][i], grid[j + 1][i], grid[j + 1][i + 1], grid[j][i + 1]))
        for lp, (ii, jj) in zip(f.loops, ((i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j))):
            x = (ii / NX - 0.5) * W; s = rows_s[jj]
            lp[uv0].uv = (ii / NX, 1 - (s + TRES) / (TRES + LTOT))
            lp[uv1].uv = ((x + WC / 2) / WC, 1 - (s - MC) / HC)
me = bpy.data.meshes.new("PRM_Parchment_Sheet"); bm.to_mesh(me); bm.free()
sheet = bpy.data.objects.new("PRM_Parchment_Sheet", me); COL.objects.link(sheet)
me.materials.append(PAPER)
for p in me.polygons:
    p.use_smooth = True
me.uv_layers.active = me.uv_layers["UVMap"]
me.uv_layers["UVMap"].active_render = True
sheet["rp_runtime_material"] = "parchment"
sheet["rp_allow_nonmanifold"] = True
sheet["content_uv"] = "TEXCOORD_1: slide 16:9 = [0,1]^2, outside = margins"

# ---------------------------------------------------------------- armature
arm_d = bpy.data.armatures.new("PRM_Parchment_Rig")
arm = bpy.data.objects.new("PRM_Parchment_Rig", arm_d); COL.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
eb = arm_d.edit_bones
root = eb.new("PRM_Root"); root.head = (0, 0, TOP); root.tail = (0, 0, TOP + 0.2)
prev = root
chain_names = []
for i in range(NB):
    b = eb.new(f"PRM_Sheet_{i:03d}")
    b.head = (0, 0, TOP - i * LEN); b.tail = (0, 0, TOP - (i + 1) * LEN)
    b.align_roll(Vector((0, -1, 0)))
    b.parent = prev; b.use_connect = i > 0
    prev = b
    chain_names.append(b.name)
rod_rest = Vector((0, 0, TOP - LTOT))
rb = eb.new("PRM_RodBottom"); rb.head = rod_rest; rb.tail = rod_rest + Vector((0.2, 0, 0)); rb.parent = root
bpy.ops.object.mode_set(mode="OBJECT")

# skin weights
for nm in ["PRM_Root"] + chain_names:
    sheet.vertex_groups.new(name=nm)
vg = {g.name: g for g in sheet.vertex_groups}
for v in me.vertices:
    s = rows_s[v.index // (NX + 1)]                          # bmesh created verts row by row → exact arc length
    if s < 0:
        vg["PRM_Root"].add([v.index], 1.0, "REPLACE"); continue
    f = s / LEN - 0.5
    if f <= 0:
        vg[chain_names[0]].add([v.index], 1.0, "REPLACE"); continue
    i0 = min(int(f), NB - 1); fr = f - int(f)
    i1 = min(i0 + 1, NB - 1)
    vg[chain_names[i0]].add([v.index], 1.0 - fr, "ADD")
    vg[chain_names[i1]].add([v.index], fr, "ADD")
mod = sheet.modifiers.new("Rig", "ARMATURE"); mod.object = arm
sheet.parent = arm


# ---------------------------------------------------------------- rods, knobs, frame, dock
def lathe_rod(name, length, r, centre, mat=WOOD, color="#7a4a26", knobs=True, col=COL):
    parts = []
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=r, depth=length, location=centre, rotation=(0, math.pi / 2, 0))
    c = bpy.context.active_object; c.name = c.data.name = name; rp.link_only(c, col); c.data.materials.append(mat)
    rpm.smart_uv(c, "UVMap"); rr.fill_color(c, color); parts.append(c)
    for sx in (-1, 1):
        for k, (dx, rr_, mn) in enumerate(((length / 2 - 0.06, r * 1.35, 0.018), (length / 2 - 0.12, r * 1.25, 0.012))):
            bpy.ops.mesh.primitive_torus_add(major_radius=rr_, minor_radius=mn, major_segments=24, minor_segments=8,
                                             location=centre + Vector((sx * dx, 0, 0)), rotation=(0, math.pi / 2, 0))
            t = bpy.context.active_object; t.name = t.data.name = f"{name}Bead{k}{'L' if sx < 0 else 'R'}"
            rp.link_only(t, col); t.data.materials.append(mat); rpm.smart_uv(t, "UVMap"); rr.fill_color(t, "#5e3a1e"); parts.append(t)
        if knobs:                                        # brass finial: neck + ball + spike
            bm_ = bmesh.new()
            prof = [(0.0, r * 0.9), (0.02, r * 1.05), (0.05, r * 0.7), (0.09, r * 1.7), (0.13, r * 1.9), (0.17, r * 1.4),
                    (0.2, r * 0.6), (0.24, r * 0.25), (0.25, 0.0)]
            segs = 24
            rings = [[bm_.verts.new(centre + Vector((sx * (length / 2 + u), math.cos(a) * rad, math.sin(a) * rad)))
                      for a in (k_ / segs * math.tau for k_ in range(segs))] for u, rad in prof]
            for j in range(len(rings) - 1):
                for k_ in range(segs):
                    bm_.faces.new((rings[j][k_], rings[j][(k_ + 1) % segs], rings[j + 1][(k_ + 1) % segs], rings[j + 1][k_]))
            bm_.faces.new(list(reversed(rings[0])))
            bmesh.ops.recalc_face_normals(bm_, faces=bm_.faces[:])
            m_ = bpy.data.meshes.new(f"{name}Knob{'L' if sx < 0 else 'R'}"); bm_.to_mesh(m_); bm_.free()
            kn = bpy.data.objects.new(m_.name, m_); col.objects.link(kn); m_.materials.append(BRASS)
            for p in m_.polygons:
                p.use_smooth = True
            rpm.smart_uv(kn, "UVMap"); parts.append(kn)
    for p in parts:
        for poly in p.data.polygons:
            poly.use_smooth = True
        p.data.transform(p.matrix_basis); p.matrix_basis = Matrix.Identity(4)
    return parts


def join(objs, name):
    with bpy.context.temp_override(active_object=objs[0], selected_editable_objects=objs, selected_objects=objs):
        bpy.ops.object.join()
    objs[0].name = objs[0].data.name = name
    return objs[0]


ROD_LEN = W + 0.25
# bottom rod (skinned to PRM_RodBottom; rest at the bone head)
rod_parts = lathe_rod("PRM_Parchment_RodBottom", ROD_LEN, ROD_R, rod_rest)
rod = join(rod_parts, "PRM_Parchment_RodBottom")
rod.vertex_groups.new(name="PRM_RodBottom").add(list(range(len(rod.data.vertices))), 1.0, "REPLACE")
m2 = rod.modifiers.new("Rig", "ARMATURE"); m2.object = arm
rod.parent = arm
rp_vcol.ao_to_vcol(rod, samples=6, distance=0.1, ground_z=None, multiply_existing=True)

static = []
toprod = lathe_rod("PRM_Parchment_TopRod", ROD_LEN, ROD_R, TOPC)   # own node: the scroll can hang without the easel
# easel posts, back legs, crossbar, scroll curls, finials
PX = ROD_LEN / 2 + 0.22
for sx in (-1, 1):
    static.append(rr.wall_box(f"PRM_Post{'L' if sx < 0 else 'R'}", COL, 0.16, 0.16, TOP + 0.5 - DECK, DECK, "#6e4426", mat="wood", bevel=0.02))
    static[-1].location.x = sx * PX; static[-1].location.y = 0.12
    leg = rr._tube(f"PRM_Leg{'L' if sx < 0 else 'R'}", COL, [Vector((sx * PX, 0.2, TOP - 0.2)), Vector((sx * (PX + 0.1), 1.25, DECK))], 0.06, WOOD, "#6e4426")
    static.append(leg)
    br = rr._tube(f"PRM_Brace{'L' if sx < 0 else 'R'}", COL, [Vector((sx * PX, 0.15, 1.0)), Vector((sx * (PX + 0.05), 0.8, 0.9))], 0.035, WOOD, "#6e4426")
    static.append(br)
    curl = [Vector((sx * (PX + 0.1 + 0.12 * (1 - t) * math.cos(t * 9)), 0.12, TOP + 0.47 + 0.12 * (1 - t) * math.sin(t * 9))) for t in (k / 24 for k in range(25))]
    static.append(rr._tube(f"PRM_Curl{'L' if sx < 0 else 'R'}", COL, curl, 0.03, WOOD, "#5e3a1e"))
static.append(rr.wall_box("PRM_Crossbar", COL, 2 * PX + 0.3, 0.14, 0.16, TOP + 0.4, "#6e4426", mat="wood", bevel=0.02))
static[-1].location.y = 0.12
static.append(rr.wall_box("PRM_Lowbar", COL, 2 * PX, 0.1, 0.1, 0.55, "#6e4426", mat="wood", bevel=0.015))
static[-1].location.y = 0.12
# rope: hangers from the crossbar to the top rod + lashings at the post/crossbar joints
ROPE = "#c9b083"
for sx in (-1, 1):
    x = sx * (ROD_LEN / 2 - 0.3)
    loop = [TOPC + Vector((x, math.cos(a) * (r_top + 0.012), math.sin(a) * (r_top + 0.012))) for a in (k / 16 * math.tau for k in range(17))]
    static.append(rr._tube(f"PRM_RopeLoop{'L' if sx < 0 else 'R'}", COL, loop, 0.012, WOOD, ROPE))
    static.append(rr._tube(f"PRM_RopeHang{'L' if sx < 0 else 'R'}", COL, [TOPC + Vector((x, 0, r_top + 0.01)), Vector((x, 0.12, TOP + 0.4))], 0.012, WOOD, ROPE))
    for k in range(5):
        bpy.ops.mesh.primitive_torus_add(major_radius=0.12, minor_radius=0.014, major_segments=20, minor_segments=6,
                                         location=(sx * PX, 0.12, TOP + 0.3 + k * 0.03))
        t = bpy.context.active_object; t.name = t.data.name = f"PRM_Lash{'L' if sx < 0 else 'R'}{k}"
        rp.link_only(t, COL); t.data.materials.append(WOOD); rpm.smart_uv(t, "UVMap"); rr.fill_color(t, ROPE); static.append(t)
brass = []
for sx in (-1, 1):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=10, radius=0.11, location=(sx * PX, 0.12, TOP + 0.62))
    b = bpy.context.active_object; b.name = b.data.name = f"PRM_Finial{'L' if sx < 0 else 'R'}"
    rp.link_only(b, COL); b.data.materials.append(BRASS); rpm.smart_uv(b, "UVMap"); brass.append(b)
# accent: ribbons from the top rod ends + bands on the posts
accent, ribbons = [], []
for sx in (-1, 1):
    x0 = sx * (ROD_LEN / 2 - 0.035)                          # between the outer bead and the brass knob (clear of the paper)
    bm_ = bmesh.new(); uvl = bm_.loops.layers.uv.new("UVMap")
    rows = []
    for k in range(13):
        t = k / 12
        c = TOPC + Vector((x0 + sx * 0.05 * math.sin(t * 3), -r_top - 0.02 - 0.04 * math.sin(t * 2.5), -0.02 - t * 0.75))
        rows.append((bm_.verts.new(c + Vector((-0.035, 0, 0))), bm_.verts.new(c + Vector((0.035, 0, 0))), t))
    for (a0, b0, t0), (a1, b1, t1) in zip(rows[:-1], rows[1:]):
        f = bm_.faces.new((a0, b0, b1, a1))
        for lp, uv in zip(f.loops, ((0, t0), (1, t0), (1, t1), (0, t1))):
            lp[uvl].uv = uv
    m_ = bpy.data.meshes.new(f"PRM_Ribbon{'L' if sx < 0 else 'R'}"); bm_.to_mesh(m_); bm_.free()
    o = bpy.data.objects.new(m_.name, m_); COL.objects.link(o); m_.materials.append(ACCENT); ribbons.append(o)
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.115, depth=0.08, location=(sx * PX, 0.12, TOP + 0.05))
    bd = bpy.context.active_object; bd.name = bd.data.name = f"PRM_Band{'L' if sx < 0 else 'R'}"
    rp.link_only(bd, COL); bd.data.materials.append(ACCENT); rpm.smart_uv(bd, "UVMap"); accent.append(bd)
# dock
dock = []
for k in range(11):
    y = -1.1 + k * 0.24
    o = rr.wall_box(f"PRM_Plank{k}", COL, 5.2, 0.22, 0.08, DECK - 0.08, "#8a6a4a" if k % 2 else "#7a5c3e", mat="wood", bevel=0.01)
    o.location.y = y; dock.append(o)
for sx in (-2.3, -0.8, 0.8, 2.3):
    for y in (-1.0, 1.3):
        bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.12, depth=DECK - 0.08 + 2.5, location=(sx, y, (DECK - 0.08 - 2.5) / 2))
        p = bpy.context.active_object; p.name = p.data.name = f"PRM_Pile{sx}{y}"; rp.link_only(p, COL)
        p.data.materials.append(WOOD); rpm.smart_uv(p, "UVMap"); rr.fill_color(p, "#4a3626"); dock.append(p)
for o in static + brass + accent + dock + toprod + ribbons:
    o.data.transform(o.matrix_basis); o.matrix_basis = Matrix.Identity(4)
    for poly in o.data.polygons:
        poly.use_smooth = True
    if o.data.materials and o.data.materials[0] == bpy.data.materials.get("M_ENV_WoodTrim"):
        o.data.materials[0] = WOOD                          # wall_box(mat="wood") → this asset's single wood material
for o in static + dock:
    if "Col" not in o.data.color_attributes:
        rr.fill_color(o, "#6e4426")
frame = join(static, "PRM_Parchment_Frame")
rp_vcol.ao_to_vcol(frame, samples=8, distance=0.25, ground_z=DECK, multiply_existing=True)
dockm = join(dock, "PRM_Parchment_Dock")
rp_vcol.ao_to_vcol(dockm, samples=8, distance=0.4, ground_z=None, multiply_existing=True)
brassm = join(brass, "PRM_Parchment_Brass")
accm = join(accent, "PRM_Parchment_Accent")
toprodm = join(toprod + ribbons, "PRM_Parchment_TopRod")       # wood + brass knobs + accent ribbons
rp_vcol.ao_to_vcol(toprodm, samples=6, distance=0.1, ground_z=None, multiply_existing=True)
for o in (frame, dockm, brassm, accm):
    rpm.smart_uv(o, "UVMap"); rpm.uv_world_scale(o, 0.6, "UVMap")
for o in (frame, dockm, brassm, accm, sheet, rod, toprodm):
    o["rp_allow_nonmanifold"] = True

# root
rootE = bpy.data.objects.new("PRM_Parchment", None); COL.objects.link(rootE)
for o in (arm, frame, dockm, brassm, accm, toprodm):
    o.parent = rootE
rootE["rp_modes"] = json.dumps({"easel": "show every node",
                                 "hanging": ["PRM_Parchment_Frame", "PRM_Parchment_Dock", "PRM_Parchment_Accent", "PRM_Parchment_Brass"]})
rootE["rp_modes_note"] = "hanging = hide the listed nodes; scale the root uniformly (giant scroll on an island's main structure)"
rootE["rp_accent_variants"] = json.dumps(ACCENTS)
rootE["rp_accent_material"] = "M_PRM_Accent"
rootE["rp_content"] = json.dumps({"mesh": "PRM_Parchment_Sheet", "uv": "TEXCOORD_1", "aspect": "16:9",
                                  "size_m": [WC, HC], "runtime_material": "parchment"})
rootE["rp_lighting"] = "website: warm key spot from front-left + cool rim from behind (not exported)"


# ---------------------------------------------------------------- posing (analytic roll) + clips
def pose(o, flutter_t=None):
    U = o * L
    R = LTOT - U
    r_out = roll_out(R)

    def theta(sv):
        if sv <= U:
            th = 0.0
        else:
            th = psi_of(min(sv - U, R), r_out)
        if flutter_t is not None:
            th += 0.035 * math.sin(2 * math.pi * flutter_t / 4.0 - sv * 2.4) * min(1.0, sv / L)
        return th

    prev_th = 0.0
    for i, nm in enumerate(chain_names):
        th = theta((i + 0.5) * LEN)
        pb = arm.pose.bones[nm]
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (SIGN * (th - prev_th), 0, 0)
        prev_th = th
    bpy.context.view_layer.update()
    j = min(int(U / LEN), NB - 1)
    pbj = arm.pose.bones[chain_names[j]]
    d = (pbj.tail - pbj.head).normalized()
    P = pbj.head + d * (U - j * LEN)
    n = Vector((0, -d.z, d.y)).normalized()
    C = P + n * r_out
    pr = arm.pose.bones["PRM_RodBottom"]
    pr.rotation_mode = "QUATERNION"
    spin = -U / r_out
    rest = pr.bone.matrix_local
    pr.matrix = Matrix.Translation(C) @ Matrix.Rotation(spin, 4, "X") @ rest.to_3x3().to_4x4()
    bpy.context.view_layer.update()


def key_all(frame_):
    for nm in chain_names:
        arm.pose.bones[nm].keyframe_insert("rotation_euler", index=0, frame=frame_)
    pr = arm.pose.bones["PRM_RodBottom"]
    pr.keyframe_insert("location", frame=frame_); pr.keyframe_insert("rotation_quaternion", frame=frame_)


arm.animation_data_create()
for f in range(1, 77):                                    # PRM_Unroll: 2.5 s
    t = (f - 1) / 75
    o = t * t * (3 - 2 * t)
    pose(max(o, 0.0)); key_all(f)
rp.push_clip(arm, "PRM_Unroll")
for f in range(1, 122):                                   # PRM_Idle_Flutter: 4 s seamless loop
    pose(1.0, flutter_t=(f - 1) / 30.0); key_all(f)
rp.push_clip(arm, "PRM_Idle_Flutter")
for tr in arm.animation_data.nla_tracks:
    for st in tr.strips:
        st.extrapolation = "NOTHING"
scn.frame_start, scn.frame_end = 1, 121
scn.frame_set(0)
pose(1.0)                                                 # rest/export pose: open, no flutter

rp.report([o for o in COL.objects if o.type == "MESH"], "PRM_Parchment",
          out_json=os.path.join(rp.RENDERS_DIR, "stage5", "parchment_report.json"))
rp.save_blend(os.path.join(rp.SOURCE_DIR, "parchment", "PRM_Parchment.blend"))

# ---------------------------------------------------------------- preview renders (not saved)
if "--no-render" not in ARGS:
    OUT = os.path.join(rp.RENDERS_DIR, "stage5")
    os.makedirs(OUT, exist_ok=True)
    # preview-only test-slide overlay through ContentUV (Three.js does the real ink via env/parchment.js)
    S = 1024
    slide = np.zeros((S * 9 // 16, S, 4), np.float32)
    h_, w_ = slide.shape[:2]
    slide[int(h_ * 0.84):int(h_ * 0.95), int(w_ * 0.08):int(w_ * 0.7)] = (0.25, 0.12, 0.05, 0.85)   # title bar
    for k in range(5):
        slide[int(h_ * (0.12 + k * 0.14)):int(h_ * (0.12 + k * 0.14)) + 3, int(w_ * 0.08):int(w_ * 0.92)] = (0.25, 0.12, 0.05, 0.9)
    for xk in (0.08, 0.36, 0.64, 0.92):
        slide[int(h_ * 0.12):int(h_ * 0.68), int(w_ * xk):int(w_ * xk) + 3] = (0.25, 0.12, 0.05, 0.9)
    simg = bpy.data.images.new("TST_Slide", w_, h_, alpha=True); simg.pixels.foreach_set(slide.ravel())
    nt = PAPER.node_tree; b = nt.nodes["Principled BSDF"]
    bc = next(n for n in nt.nodes if n.type == "TEX_IMAGE" and n.image and n.image.name.startswith("T_PRM_Paper_BC"))
    u1 = nt.nodes.new("ShaderNodeUVMap"); u1.uv_map = "ContentUV"
    st = nt.nodes.new("ShaderNodeTexImage"); st.image = simg; st.extension = "CLIP"
    nt.links.new(u1.outputs["UV"], st.inputs["Vector"])
    mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"
    nt.links.new(st.outputs["Alpha"], mx.inputs["Factor"]); nt.links.new(bc.outputs["Color"], mx.inputs["A"]); nt.links.new(st.outputs["Color"], mx.inputs["B"])
    nt.links.new(mx.outputs["Result"], b.inputs["Base Color"])
    bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, 0))
    sea = bpy.context.active_object; sea.name = "TST_Preview_Sea"
    sea.data.materials.append(rpm.water_preview("M_TST_SeaPreview")); rp.link_only(sea, PREV)
    rp.setup_preview_render(res=(1472, 828), samples=48)
    rp_lighting.apply("day")
    spot = bpy.data.lights.new("TST_Key", "SPOT"); spot.energy = 1500; spot.color = (1.0, 0.85, 0.65); spot.spot_size = 0.9
    so = bpy.data.objects.new("TST_Key", spot); PREV.objects.link(so); so.location = (-2.5, -4.0, 4.5)
    so.rotation_euler = (Vector((0, 0, 1.7)) - so.location).to_track_quat("-Z", "Y").to_euler()
    tracks = {t.name: t for t in arm.animation_data.nla_tracks}
    tracks["PRM_Unroll"].is_solo = True
    for name, frame_, loc, tgt, lens in (("open", 76, (0, -7.0, 1.9), (0, 0, 1.75), 38), ("unroll_mid", 38, (0, -7.0, 1.9), (0, 0, 1.75), 38),
                                         ("rolled", 1, (0, -7.0, 1.9), (0, 0, 1.75), 38), ("closeup_roll", 76, (2.6, -1.2, 0.9), (1.2, 0.1, 0.75), 35),
                                         ("threequarter", 76, (-4.5, -5.5, 2.6), (0, 0, 1.6), 35),
                                         ("roll_layers", 38, (2.3, 0.9, 1.95), (1.55, 0.04, 1.74), 50)):
        scn.frame_set(frame_)
        rp.look_at_camera(f"CAM_{name}", loc, tgt, lens=lens)
        rp.render_to(os.path.join(OUT, f"parchment_{name}.png"))
