"""
Stage 4b — Island 1: MARINEFORD detail (approved blockout layout, fleet + size kept).

    blender -b --factory-startup -P marineford.py [-- --no-render]

Shared kit materials (external textures) + COLOR_0 (tint × AO). Repeats (houses, windows, merlons,
warship parts) are linked duplicates under a per-variant parent → EXT_mesh_gpu_instancing.
Trees are spawn empties (extras rp_instance_of = "ENV_Tree_*") resolved at runtime from env_trees.glb.
Writes ISL_Marineford.blend: EXPORT_ISL_Marineford (near) + EXPORT_ISL_MarinefordFar (impostor).
Frame: origin = sea level, island centre; bay faces −Y.
"""
import os
import sys
import math
import random
import bpy
import bmesh
from mathutils import Vector, Matrix, noise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
import rp_common as rp  # noqa: E402
import rp_materials as rpm  # noqa: E402
import rp_roofs as rr  # noqa: E402
import rp_vcol  # noqa: E402
import rp_lighting  # noqa: E402

ARGS = rp.script_args()
rp.reset_scene()
COL = rp.get_collection("EXPORT_ISL_Marineford")
PREV = rp.get_collection("PREVIEW_Only")
M = rr.materials()
STONE = rp_vcol.use_in_material(rpm.kit("M_ENV_RockLimestone", "Rock_Limestone"))
HULLM = rp_vcol.use_in_material(rpm.kit("M_ENV_WoodHull", "Wood_Hull"))
MASTM = rp_vcol.use_in_material(rpm.kit("M_ENV_WoodMast", "Wood_Mast"))
CANVAS = rp_vcol.use_in_material(rpm.kit("M_ENV_Canvas", "Canvas", double_sided=True))
INK = rp.make_material("M_ISL_MarinefordInk", base=(0.03, 0.05, 0.1), roughness=0.7)
GLASS = rp.make_material("M_ISL_MarinefordWindow", base=(0.05, 0.09, 0.16), roughness=0.3)
rng = random.Random(11)
CY = 45.0


# ---------------------------------------------------------------- helpers
def obj_from_bm(name, bm, mat, col=COL):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); col.objects.link(o)
    me.materials.append(mat)
    return o


def uv(o, tile):
    rpm.smart_uv(o, "UVMap", make_active=True)
    rpm.uv_world_scale(o, tile, "UVMap")


def bake_xform(o):
    o.data.transform(o.matrix_basis.copy())
    o.matrix_basis = Matrix.Identity(4)
    return o


def block(name, w, d, h, loc, color, mat="plaster", bevel=0.4, seg=2):
    o = rr.wall_box(name, COL, w, d, h, loc[2], color, mat=mat, bevel=bevel)
    o.location = (loc[0], loc[1], o.location.z)
    if seg != 2:
        pass
    return o


def shift(objs, dx, dy, dz=0.0):
    for o in objs:
        o.location = (o.location.x + dx, o.location.y + dy, o.location.z + dz)
    return objs


def instances(name, proto, mats_world):
    """Linked duplicates of proto under one parent empty (→ GPU instancing on export)."""
    root = bpy.data.objects.new(f"{name}_Inst", None); COL.objects.link(root)
    for i, m in enumerate(mats_world):
        c = bpy.data.objects.new(f"{name}_{i:03d}", proto.data)
        c.matrix_world = m
        c.parent = root
        COL.objects.link(c)
    bpy.data.objects.remove(proto)
    return root


def ao(o, dist, tint=None, samples=14, keep=False):
    rp_vcol.ao_to_vcol(o, samples=samples, distance=dist, ground_z=0.0, tint=tint, multiply_existing=keep)


# ---------------------------------------------------------------- ground tests (nothing may float)
OUTLINES = []        # (z_top, [(x, y), ...]) — terrace top rims, filled by plateau()


def _inside(poly, x, y):
    c = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]; xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
        j = i
    return c


def surface_z(x, y):
    """Top of the highest terrace under (x, y), or None over water."""
    zs = [z for z, poly in OUTLINES if _inside(poly, x, y)]
    return max(zs) if zs else None


def footprint_on(x, y, hw, hd, z, margin=1.5):
    """True if the whole rectangle (±hw, ±hd, + margin) stands on terrace level z — not over an edge,
    not cut into the next terrace's cliff."""
    ex, ey = hw + margin, hd + margin
    pts = [(x + sx * ex * f, y + sy * ey * g) for sx in (-1, 1) for sy in (-1, 1) for f, g in ((1, 1), (1, 0), (0, 1))]
    return all(surface_z(px, py) == z for px, py in pts + [(x, y)])


# ---------------------------------------------------------------- terrain: noisy coast + terraces + quay
def plateau(name, rx, ry, z_top, z_bot, front_cut, n=180, p=3.0, rough=0.06, seed=1, tint="#dde1e4", mat=None):
    bm = bmesh.new()
    top, mid, bot = [], [], []
    for i in range(n):
        a = i / n * math.tau
        c, s = math.cos(a), math.sin(a)
        r = 1.0 / ((abs(c) ** p + abs(s) ** p) ** (1 / p))
        r *= 1 + rough * noise.noise(Vector((c * 3 + seed, s * 3, seed * 0.7)))
        x, y = rx * c * r, ry * s * r
        if y < -ry * front_cut:
            y = -ry * front_cut + (y + ry * front_cut) * 0.35
        top.append(bm.verts.new((x, y, z_top)))
        mid.append(bm.verts.new((x * 1.03, y * 1.03, (z_top + z_bot) * 0.5)))
        bot.append(bm.verts.new((x * 1.09, y * 1.09, z_bot)))
    OUTLINES.append((z_top, [(v.co.x, v.co.y) for v in top]))   # walkable rim → ground tests
    bm.faces.new(top)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((mid[i], mid[j], top[j], top[i]))
        bm.faces.new((bot[i], bot[j], mid[j], mid[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    o = obj_from_bm(name, bm, mat or STONE)
    uv(o, 6.0)
    ao(o, 12.0, tint)
    return o


parts = [
    plateau("ISL_Marineford_Base", 232, 176, 10.0, -8.0, 0.55, rough=0.08, seed=1),
    plateau("ISL_Marineford_Terrace1", 176, 121, 20.0, 9.0, 0.45, rough=0.03, seed=2),
    plateau("ISL_Marineford_Terrace2", 131, 91, 30.0, 19.0, 0.30, rough=0.02, seed=3),
]
# harbour quay along the bay front
parts.append(block("ISL_Marineford_Quay", 330, 18, 4.0, (0, -170, 0.0), "#cfd5da", bevel=0.6))
# harbour apron: solid stone fill joining the quay to the island front (its back edge is buried in the base),
# so the quay, drum towers and grand stair stand on ground instead of open water
QUAY_Z = 4.0
parts.append(block("ISL_Marineford_Harbour", 330, 52, QUAY_Z + 6.0, (0, -161 + 26, -6.0), "#d6dce1", bevel=0.6))
for i in range(22):
    parts.append(block(f"ISL_Marineford_Bollard_{i:02d}", 1.2, 1.2, 1.6, (-155 + i * 14.7, -177, 4.0), "#3a3f45", mat="wood", bevel=0.2))

# ---------------------------------------------------------------- citadel: rounded bastions, gate, windows
tiers = [(210, 105, 42, 30.0), (165, 82, 30, 72.0), (120, 60, 22, 102.0)]
for k, (w, d, h, z) in enumerate(tiers):
    t = rr.wall_box(f"ISL_Marineford_Citadel_{k}", COL, w, d, h, z, "#eef2f6", bevel=0.01)
    t.location = (0, CY + k * 6, t.location.z)
    t.modifiers.clear()
    bv = t.modifiers.new("Round", "BEVEL"); bv.width = 9.0 - k * 2; bv.segments = 5; bv.limit_method = "ANGLE"
    rp.apply_all_modifiers(t)
    bake_xform(t)
    uv(t, 4.0)
    ao(t, 20.0, "#eef2f6")
    parts.append(t)
    parts.append(block(f"ISL_Marineford_Band_{k}", w + 0.6, d + 0.6, 1.4, (0, CY + k * 6, z + h - 3.5), "#c8272d", mat="wood", bevel=0.4))
    # battlement cap
    parts.append(block(f"ISL_Marineford_Parapet_{k}", w + 1.2, d + 1.2, 1.4, (0, CY + k * 6, z + h), "#e4e9ee", bevel=0.5))

# plinth under the main bastion: its back half overhangs terrace 2 (z 30) above terrace 1 (z 20) → fill to rock.
# Top kept 0.2 below the terrace-2 surface (no z-fighting where it is buried).
parts.append(block("ISL_Marineford_CitadelPlinth", tiers[0][0] + 4, tiers[0][1] + 4, 21.8, (0, CY, 8.0), "#e4e9ee", bevel=0.5))

# merlons: one prototype, instanced along every parapet edge
merlon = rr.wall_box("ISL_Marineford_Merlon", COL, 2.6, 2.0, 2.6, 0.0, "#e4e9ee", bevel=0.2)
bake_xform(merlon)
mats = []
for k, (w, d, h, z) in enumerate(tiers):
    zz = z + h + 1.4
    yc = CY + k * 6
    for i in range(int(w / 5.5)):
        x = -w / 2 + 2.8 + i * 5.5
        mats.append(Matrix.Translation((x, yc - d / 2, zz)))
        mats.append(Matrix.Translation((x, yc + d / 2, zz)))
    for j in range(int(d / 5.5)):
        y = yc - d / 2 + 2.8 + j * 5.5
        mats.append(Matrix.Translation((-w / 2, y, zz)) @ Matrix.Rotation(math.pi / 2, 4, "Z"))
        mats.append(Matrix.Translation((w / 2, y, zz)) @ Matrix.Rotation(math.pi / 2, 4, "Z"))
parts.append(instances("ISL_Marineford_Merlon", merlon, mats))


def arch_panel(name, w, h, depth=0.6, mat=GLASS):
    """Arched recess panel (window / gate) facing −Y, origin at the bottom centre."""
    bm = bmesh.new()
    pts = [(w / 2, 0)] + [(math.cos(math.pi * i / 12) * w / 2, h - w / 2 + math.sin(math.pi * i / 12) * w / 2) for i in range(13)] + [(-w / 2, 0)]
    front = [bm.verts.new((x, -depth, y)) for x, y in pts]
    back = [bm.verts.new((x, 0.0, y)) for x, y in pts]
    bm.faces.new(front)
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        bm.faces.new((front[i], front[j], back[j], back[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    o = obj_from_bm(name, bm, mat)
    rpm.smart_uv(o, "UVMap", make_active=True)
    return o


# windows: rows on every bastion front + sides (instanced arched panels)
win = arch_panel("ISL_Marineford_Window", 3.2, 6.0)
mats = []
for k, (w, d, h, z) in enumerate(tiers):
    yc = CY + k * 6
    rows = 2 if k == 0 else 1
    for r_ in range(rows):
        zz = z + 6 + r_ * 11
        for i in range(int((w - 30) / 9)):
            x = -w / 2 + 15 + i * 9
            if k == 0 and abs(x) < 52 and r_ == 1:
                continue                                     # keep the kanji field clear
            mats.append(Matrix.Translation((x, yc - d / 2 + 0.05, zz)))
parts.append(instances("ISL_Marineford_Window", win, mats))
# main gate
gate = arch_panel("ISL_Marineford_Gate", 16, 20, depth=2.5)
gate.location = (0, CY - tiers[0][1] / 2 + 0.1, tiers[0][3]); bake_xform(gate)
parts.append(gate)
gate_frame_pts = [(8.8, 0)] + [(math.cos(math.pi * i / 16) * 8.8, 12 + math.sin(math.pi * i / 16) * 8.8) for i in range(17)] + [(-8.8, 0)]

# 海軍 (extruded, heavy font) on the main bastion
cu = bpy.data.curves.new("kanji", "FONT")
cu.body = "海軍"
try:
    cu.font = bpy.data.fonts.load(r"C:\Windows\Fonts\MEIRYOB.TTC")
except RuntimeError:
    rp.log("WARNING: Meiryo Bold not loadable; default font used")
cu.size, cu.space_character, cu.align_x, cu.align_y, cu.extrude = 44.0, 1.35, "CENTER", "CENTER", 0.35
txt = bpy.data.objects.new("kanji_txt", cu); bpy.context.scene.collection.objects.link(txt)
bpy.context.view_layer.update()
me = bpy.data.meshes.new_from_object(txt.evaluated_get(bpy.context.evaluated_depsgraph_get()))
bpy.data.objects.remove(txt)
kanji = bpy.data.objects.new("ISL_Marineford_Kanji", me); COL.objects.link(kanji)
w0, d0, h0, z0 = tiers[0]
kanji.data.transform(Matrix.Translation((0, CY - d0 / 2 - 0.4, z0 + h0 * 0.62)) @ Matrix.Rotation(math.pi / 2, 4, "X"))
me.materials.append(INK); rpm.smart_uv(kanji, "UVMap", make_active=True)
parts.append(kanji)

# round corner towers on the main bastion + crown + side turrets
for sx in (-1, 1):
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=13, depth=46, location=(sx * 104, CY - 50, 30 + 23))
    t = bpy.context.active_object; t.name = t.data.name = f"ISL_Marineford_CornerTower_{'L' if sx < 0 else 'R'}"
    rp.link_only(t, COL); t.data.materials.append(M["plaster"]); uv(t, 4.0); rr.fill_color(t, "#eef2f6"); ao(t, 15.0, "#eef2f6")
    parts.append(t)
    parts.append(block(f"ISL_Marineford_CornerBand_{'L' if sx < 0 else 'R'}", 27, 27, 1.4, (sx * 104, CY - 50, 72), "#c8272d", mat="wood", bevel=6.0))
z_top = tiers[-1][3] + tiers[-1][2] + 1.4
crown = rr.pagoda("ISL_Marineford_Crown", COL, tiers=3, base=46.0, tier_h=11.0, shrink=0.74, roof_color="#3f9c9a",
                  wall_color="#eef2f6", band_color="#c8272d", overhang=7.5, upturn=3.2, spire=True, z0=z_top)
shift(crown, 0, CY + 12)
parts += crown
for sx in (-1, 1):
    bpy.ops.mesh.primitive_cylinder_add(vertices=40, radius=9, depth=34, location=(sx * 92, CY - 22, 72 + 17))
    t = bpy.context.active_object; t.name = t.data.name = f"ISL_Marineford_Turret_{'L' if sx < 0 else 'R'}"
    rp.link_only(t, COL); t.data.materials.append(M["plaster"]); uv(t, 4.0); rr.fill_color(t, "#eef2f6"); ao(t, 10.0, "#eef2f6")
    roof = rr.curved_roof(f"ISL_Marineford_TurretRoof_{'L' if sx < 0 else 'R'}", COL, 18, 18, 12, overhang=2.5, upturn=1.6,
                          color="#3f9c9a", z0=72 + 34, trim_color="#c8272d")
    shift(roof, sx * 92, CY - 22)
    parts += [t, *roof]


# ---------------------------------------------------------------- town: 8 house variants, instanced
def house_variant(i):
    w, d, h = rng.uniform(8, 13), rng.uniform(8, 11), rng.uniform(7, 13)
    wallc = rng.choice(("#e9eef4", "#d6e2ee", "#c6d6e6", "#f2f4f6"))
    objs = [rr.wall_box(f"ISL_Marineford_HouseV{i}", COL, w, d, h, 0.0, wallc, bevel=0.3)]
    if i % 2 == 0:
        # web budget: small instanced roofs use the low-res generator settings (rings=6, n_side=8) — was 7.4k tris each
        objs += rr.curved_roof(f"ISL_Marineford_HouseV{i}Roof", COL, w, d, h * 0.28, overhang=0.9, upturn=0.5,
                               color=rng.choice(("#5a7a9c", "#6f8fb0", "#3f6f8f")), z0=h, trim_color="#2f3f55",
                               rings=6, n_side=8)
    else:
        objs.append(rr.wall_box(f"ISL_Marineford_HouseV{i}Parapet", COL, w + 0.6, d + 0.6, 1.2, h, "#dde5ec", bevel=0.2))
    for o in objs:
        bake_xform(o)
    with bpy.context.temp_override(active_object=objs[0], selected_editable_objects=objs, selected_objects=objs):
        bpy.ops.object.join()
    v = objs[0]
    v.name = v.data.name = f"ISL_Marineford_HouseV{i}"
    ao(v, 6.0, None, samples=10, keep=True)     # keep wall/roof colours from the joined parts
    return v, (w, d)


variants = [house_variant(i) for i in range(8)]
placed = {i: [] for i in range(8)}
# keep-out footprints (x, y, w, d): citadel corner towers + rock spires (houses / trees never clip them)
occupied = [(sx * 104, CY - 50, 30, 30) for sx in (-1, 1)]
occupied += [(x, y, 2.4 * r, 2.4 * r) for x, y, r in ((-150, 5, 22), (150, 5, 22), (-205, 55, 10), (205, 55, 10), (-110, 105, 8))]
# Each terrace band: a house is kept only if its whole (rotated) footprint stands on THAT terrace —
# fixes the old fixed y-bands that left the front rows hanging past the curved terrace edges.
for terrace_z, ymin, ymax, xspan, n in ((10.0, -130, -60, 215, 40), (20.0, -100, -25, 172, 32), (30.0, -66, -12, 128, 26)):
    tries = 0
    count = 0
    while count < n and tries < n * 120:
        tries += 1
        x, y = rng.uniform(-xspan, xspan), rng.uniform(ymin, ymax)
        if abs(x) < 24:
            continue                                            # grand-stair axis
        vi = rng.randrange(8)
        w, d = variants[vi][1]
        rot = rng.choice((0, math.pi / 2)) if w < 10 else 0
        fw, fd = (d, w) if rot else (w, d)                     # world-space footprint
        if not footprint_on(x, y, fw / 2, fd / 2, terrace_z):
            continue
        if any(abs(x - ox) < (fw + ow) / 2 + 2 and abs(y - oy) < (fd + od) / 2 + 2 for ox, oy, ow, od in occupied):
            continue
        occupied.append((x, y, fw, fd))
        placed[vi].append(Matrix.Translation((x, y, terrace_z)) @ Matrix.Rotation(rot, 4, "Z"))
        count += 1
    rp.log(f"houses on terrace z={terrace_z:.0f}: {count}/{n} ({tries} tries)")
for vi, (v, _) in enumerate(variants):
    parts.append(instances(f"ISL_Marineford_House{vi}", v, placed[vi]))

# grand stair + drum towers
# Grand stair: from the harbour (z 4, quay back edge) to the terrace-2 front (z 30) below the citadel gate.
# Every step is a solid column down to z −2, so no step can hang over water or a terrace edge.
ST_Y0 = -161.0
ST_Y1 = max(y for x, y in OUTLINES[2][1] if abs(x) < 16 and y < 0) + 0.5   # just inside the terrace-2 front rim
ST_N = 13
run, rise = (ST_Y1 - ST_Y0) / ST_N, (29.9 - QUAY_Z) / ST_N                   # top step 0.1 below the terrace (no z-fight)
for i in range(ST_N):
    top = QUAY_Z + rise * (i + 1)
    parts.append(block(f"ISL_Marineford_Stair_{i:02d}", 30, run + 0.2, top + 2.0, (0, ST_Y0 + run * (i + 0.5), -2.0),
                       "#dfe6ec", bevel=0.15))
rp.log(f"grand stair: {ST_N} steps, y {ST_Y0:.0f}..{ST_Y1:.1f}, rise {rise:.2f} m, run {run:.1f} m")
for i, x in enumerate((-150, -70, 70, 150)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=11, depth=24, location=(x, -158, 12))
    t = bpy.context.active_object; t.name = t.data.name = f"ISL_Marineford_Drum_{i}"
    rp.link_only(t, COL); t.data.materials.append(M["plaster"]); uv(t, 4.0); rr.fill_color(t, "#e6edf3"); ao(t, 8.0, "#e6edf3")
    parts.append(t)
    parts.append(block(f"ISL_Marineford_DrumBand_{i}", 23, 23, 1.0, (x, -158, 20), "#c8272d", mat="wood", bevel=5.0))
dm = rr.wall_box("ISL_Marineford_DrumMerlon", COL, 2.6, 2.6, 2.4, 0.0, "#e6edf3", bevel=0.15); bake_xform(dm)
mats = [Matrix.Translation((x + math.cos(a) * 10.2, -158 + math.sin(a) * 10.2, 24)) @ Matrix.Rotation(a, 4, "Z")
        for x in (-150, -70, 70, 150) for a in (m_ / 14 * math.tau for m_ in range(14))]
parts.append(instances("ISL_Marineford_DrumMerlon", dm, mats))

# tree spawn points (resolved at runtime from env_trees.glb; Blender preview links the real trees)
spawns = []
for i in range(36):
    for _ in range(40):
        x, y = rng.uniform(-200, 200), rng.uniform(-130, -15)
        if abs(x) < 26 or any(abs(x - ox) < ow / 2 + 4 and abs(y - oy) < od / 2 + 4 for ox, oy, ow, od in occupied):
            continue
        z = surface_z(x, y)
        if z is None or not footprint_on(x, y, 3.0, 3.0, z, margin=0.5):   # trunk + root flare fully on one terrace
            continue
        e = bpy.data.objects.new(f"ISL_Marineford_TreeSpawn_{i:02d}", None); COL.objects.link(e)
        e.location = (x, y, z); e.rotation_euler = (0, 0, rng.uniform(0, math.tau)); s_ = rng.uniform(0.7, 1.0); e.scale = (s_, s_, s_)
        e["rp_instance_of"] = rng.choice(("ENV_Tree_RoundCrown_A", "ENV_Tree_RoundCrown_B", "ENV_Tree_Broadleaf_C"))
        e["rp_allow_scale"] = True
        spawns.append(e)
        break


# ---------------------------------------------------------------- rock spires + watchtowers + flags
SPIRE_RIDGE, SPIRE_CREVICE = rp_vcol._hex_lin("#f3ead9"), rp_vcol._hex_lin("#6e7a88")   # warm cream / cool slate
SPIRE_WET, SPIRE_MOSS = rp_vcol._hex_lin("#8c979e"), rp_vcol._hex_lin("#6d8c4c")


def _mix(a, b, t):
    return [a[k] + (b[k] - a[k]) * t for k in range(3)]


def rock_spire(name, base_r, height, loc, seed, sink=10.0):
    """Marineford lookout crag (reference: images/MarineFord.jpeg): tall column of rounded vertical pillars split
    by sharp dark crevices, pale cream ridges, cool slate cracks, darker wet foot, moss patches.
    All colour is COLOR_0 over the shared limestone kit texture (no extra texture memory on the web).
    The base is sunk `sink` m so the foot never shows a gap on sloping ground."""
    bm = bmesh.new()
    segs, rings = 64, 40
    lobes = 7 + seed % 3
    off = Vector((seed * 13.1, seed * 7.7, 0))
    grid, shade = [], []
    for j in range(rings + 1):
        z = -sink + (height + sink) * j / rings
        t = max(0.0, z / height)
        rr_ = base_r * (1 - 0.62 * t ** 0.9) * (1 + 0.08 * max(0.0, -z / sink))      # slight flare at the waterline
        row, srow = [], []
        for i in range(segs):
            a = i / segs * math.tau
            p = Vector((math.cos(a), math.sin(a), 0))
            twist = 0.35 * noise.noise(Vector((0, 0, t * 2.0)) + off)                 # pillars wander slightly
            lobe = abs(math.sin((a * lobes + seed * 1.7 + twist) * 0.5)) ** 0.55       # 0 = crevice, 1 = pillar crown
            n1 = noise.noise(p * 1.4 + Vector((0, 0, t * 1.2)) + off)                  # low-freq, vertically stretched
            n2 = noise.noise(p * 4.5 + Vector((0, 0, t * 11.0)) + off * 2)             # crag bumps
            r = rr_ * (0.84 + 0.2 * lobe + 0.1 * n1 + 0.035 * n2)
            row.append(bm.verts.new((p.x * r, p.y * r, z)))
            srow.append((lobe, t, z, n1, p))
        grid.append(row); shade.append(srow)
    for j in range(rings):
        for i in range(segs):
            bm.faces.new((grid[j][i], grid[j][(i + 1) % segs], grid[j + 1][(i + 1) % segs], grid[j + 1][i]))
    bm.faces.new(grid[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    o = obj_from_bm(name, bm, STONE)
    # paint COLOR_0 (vertex order == creation order: row-major grid)
    ca = o.data.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    k = 0
    for srow in shade:
        for lobe, t, z, n1, p in srow:
            crev = (1 - lobe) ** 1.6
            c = _mix(SPIRE_RIDGE, SPIRE_CREVICE, min(1.0, crev * 1.25))
            streak = 1 + 0.12 * noise.noise(Vector((p.x * 3, p.y * 3, t * 0.7)) + off)  # vertical rain streaks
            c = [v * streak for v in c]
            wet = max(0.0, min(1.0, (6.0 - z) / 12.0))                                  # darker, cooler foot
            c = _mix(c, SPIRE_WET, wet * 0.75)
            m = noise.noise(p * 2.2 + Vector((0, 0, t * 6.0)) + off * 3)
            if 0.12 < t < 0.92 and m > 0.28:                                           # moss on the pillar crowns
                c = _mix(c, SPIRE_MOSS, min(0.7, (m - 0.28) * 3.0) * lobe)
            ca.data[k].color = (*c, 1.0)
            k += 1
    o.data.color_attributes.active_color = ca
    o.location = loc; bake_xform(o)
    rp.shade_smooth(o, 50)
    uv(o, 9.0)                                   # larger tile: grain reads as rock facets, not sand
    ao(o, base_r * 0.6, None, keep=True)         # contact/crevice AO multiplied into the paint
    return o


def flag(name, loc, h=14, w=8):
    pole = block(f"{name}Pole", 0.5, 0.5, h, loc, "#d9d9d9", mat="wood", bevel=0.05)
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    nx, ny = 10, 6
    grid = [[bm.verts.new((i / nx * w, 0.35 * math.sin(i / nx * 4.0) * (i / nx), -j / ny * w * 0.6)) for i in range(nx + 1)] for j in range(ny + 1)]
    for j in range(ny):
        for i in range(nx):
            f = bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
            for lp, (a, b) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))):
                lp[uvl].uv = (a / nx, 1 - b / ny)
    f = obj_from_bm(name, bm, CANVAS)
    f.location = (loc[0] + 0.3, loc[1], loc[2] + h); bake_xform(f)
    rr.fill_color(f, "#f4f6f8")
    f["rp_runtime_material"] = "flag_wave"
    return [pole, f]


for i, (x, y, r, h) in enumerate(((-150, 5, 22, 112), (150, 5, 22, 112), (-205, 55, 10, 66), (205, 55, 10, 66), (-110, 105, 8, 50))):
    parts.append(rock_spire(f"ISL_Marineford_Spire_{i}", r, h, (x, y, 8), i + 1))
    # green shrubs clinging to the crag (reference) — runtime-instanced kit trees, scaled down, set into the face
    for s in range(3 if r > 15 else 2):
        t = 0.3 + 0.45 * (s + rng.random() * 0.6) / 3
        a = -math.pi / 2 + rng.uniform(-1.1, 1.1)                       # mostly on the bay-facing side
        rad = r * (1 - 0.62 * t ** 0.9) * 0.82
        e = bpy.data.objects.new(f"ISL_Marineford_SpireShrub_{i}{s}", None); COL.objects.link(e)
        e.location = (x + math.cos(a) * rad, y + math.sin(a) * rad, 8 + h * t)
        e.rotation_euler = (0, 0, rng.uniform(0, math.tau)); sc = rng.uniform(0.32, 0.45); e.scale = (sc, sc, sc)
        e["rp_instance_of"] = rng.choice(("ENV_Tree_RoundCrown_A", "ENV_Tree_RoundCrown_B"))
        e["rp_allow_scale"] = True
        spawns.append(e)
    if i < 4:
        top_r = r * 0.36
        tower = rr.pagoda(f"ISL_Marineford_Watch_{i}", COL, tiers=2 if i < 2 else 1, base=top_r * 1.6, tier_h=4.5,
                          roof_color="#c8272d", wall_color="#f2f2f2", band_color="#7a1e1e", overhang=1.6, upturn=0.8,
                          spire=False, z0=8 + h - 1.0, roof_rings=6, roof_n_side=10)
        shift(tower, x, y)
        parts += tower
        parts += flag(f"ISL_Marineford_Flag_{i}", (x, y, 8 + h + (14 if i < 2 else 8)))


# ---------------------------------------------------------------- Marine warship (detailed, instanced ×8)
def warship_parts():
    """Lofted dark-green hull, gull figurehead, 3 masts × 3 yards, billowed banded sails, pennants. Bow → −Y."""
    out = {}
    L, B, H = 54.0, 13.0, 9.0
    bm = bmesh.new()
    st, rg = 40, 24
    rows = []
    for i in range(st + 1):
        t = -1 + 2 * i / st
        y = -t * L / 2                                        # t=+1 → bow at −Y
        w = B / 2 * max(0.0, 1 - abs(t) ** (2.2 if t > 0 else 3.5)) ** (1 / 2.4)
        zt = H * 0.55 + 2.6 * max(0.0, t) ** 2 + 1.6 * max(0.0, -t) ** 2
        zb = -H * 0.45 + 2.0 * abs(t) ** 3
        row = []
        for j in range(rg + 1):
            a = j / rg * math.pi
            c, s = math.cos(a), math.sin(a)
            row.append(bm.verts.new((-math.copysign(abs(c) ** (2 / 3), c) * w, y, zt - (zt - zb) * abs(s) ** (2 / 3))))
        rows.append(row)
    for i in range(st):
        for j in range(rg):
            try:
                bm.faces.new((rows[i][j], rows[i][j + 1], rows[i + 1][j + 1], rows[i + 1][j]))
            except ValueError:
                pass
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.01)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    hull = obj_from_bm("ISL_Marineford_WarshipHull", bm, HULLM)
    rp.shade_smooth(hull, 40); uv(hull, 2.0); ao(hull, 4.0, "#4f9a6c", samples=10)   # lighter: dark wood × green read near-black
    out["Hull"] = hull
    deck = rr.wall_box("ISL_Marineford_WarshipDeck", COL, B * 0.82, L * 0.82, 0.6, H * 0.5, "#8a6a48", mat="wood", bevel=0.1)
    bake_xform(deck); out["Deck"] = deck
    rail = rr.wall_box("ISL_Marineford_WarshipRail", COL, B * 0.9, L * 0.86, 1.4, H * 0.55, "#eef2f6", bevel=0.3)
    bake_xform(rail); out["Rail"] = rail
    # gull figurehead: white head + yellow beak (metaball union), on the bow
    mb = bpy.data.metaballs.new("gull_mb"); mb.resolution = mb.render_resolution = 0.32   # web: ~4x fewer tris, same silhouette at ship scale
    for co, r in (((0, -L / 2 - 1.2, H * 0.55 + 3.4), 2.0), ((0, -L / 2 - 0.2, H * 0.55 + 2.0), 1.7)):
        e = mb.elements.new(); e.co = co; e.radius = r
    mo = bpy.data.objects.new("gull_mb", mb); bpy.context.scene.collection.objects.link(mo); bpy.context.view_layer.update()
    gme = bpy.data.meshes.new_from_object(mo.evaluated_get(bpy.context.evaluated_depsgraph_get())); bpy.data.objects.remove(mo)
    gull = bpy.data.objects.new("ISL_Marineford_WarshipGull", gme); COL.objects.link(gull)
    gme.materials.append(M["plaster"]); uv(gull, 1.0); rr.fill_color(gull, "#f6f6f2")
    beak = rr.curved_roof("ISL_Marineford_WarshipBeak", COL, 1.6, 2.6, 1.0, overhang=0.0, upturn=0.0, sag=1.0, color="#f2c230",
                          z0=H * 0.55 + 3.0, thick=0.3, rings=3, n_side=3)   # 2 m beak: was 5.8k tris
    for b_ in beak:
        b_.location = (0, -L / 2 - 3.2, 0); bake_xform(b_)
    out["Gull"] = gull
    beak_main = beak[0]
    for extra in beak[1:]:
        bpy.data.objects.remove(extra)
    out["Beak"] = beak_main
    # masts, yards, sails (billowed, white with grey bands via vertex colour)
    masts = []
    sails_bm = bmesh.new()
    uvl = sails_bm.loops.layers.uv.new("UVMap")
    colv = sails_bm.loops.layers.float_color.new("Col")
    white, grey = rp_vcol._hex_lin("#f4f6f8"), rp_vcol._hex_lin("#8a94a3")
    for mi, (my, mh) in enumerate(((-15.0, 30.0), (2.0, 36.0), (18.0, 28.0))):
        m = rr.wall_box(f"ISL_Marineford_WarshipMast{mi}", COL, 1.0, 1.0, mh, H * 0.5, "#6b4a32", mat="wood", bevel=0.2)
        m.location = (0, my, m.location.z); bake_xform(m); masts.append(m)
        for si in range(3):
            sw, sh = 24 - si * 4.5, 7.0
            z_top = H * 0.5 + mh - 2 - si * (sh + 1.6)
            yard = rr.wall_box(f"ISL_Marineford_WarshipYard{mi}{si}", COL, sw + 1.5, 0.6, 0.6, z_top, "#6b4a32", mat="wood", bevel=0.1)
            yard.location = (0, my, yard.location.z); bake_xform(yard); masts.append(yard)
            nx, ny = 10, 6
            grid = []
            for j in range(ny + 1):
                v = j / ny
                row = []
                for i in range(nx + 1):
                    u = i / nx
                    bul = 1.4 * math.sin(math.pi * u) * math.sin(math.pi * min(1.0, 0.15 + v * 0.85))
                    row.append(sails_bm.verts.new(((u - 0.5) * sw, my - 0.6 - bul, z_top - 0.4 - v * sh)))
                grid.append(row)
            for j in range(ny):
                for i in range(nx):
                    f = sails_bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
                    band = grey if 0.42 < (j + 0.5) / ny < 0.62 else white
                    for lp, (a, b) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))):
                        lp[uvl].uv = (a / nx * sw / 2.0, b / ny * sh / 2.0)
                        lp[colv] = (*band, 1.0)
    sails = obj_from_bm("ISL_Marineford_WarshipSails", sails_bm, CANVAS)
    sails.data.color_attributes.active_color = sails.data.color_attributes["Col"]
    for p in sails.data.polygons:
        p.use_smooth = True
    out["Sails"] = sails
    with bpy.context.temp_override(active_object=masts[0], selected_editable_objects=masts, selected_objects=masts):
        bpy.ops.object.join()
    masts[0].name = masts[0].data.name = "ISL_Marineford_WarshipRig"
    out["Rig"] = masts[0]
    return out


ship = warship_parts()
placements = [(-95, -215, 8), (-150, -205, 14), (-205, -190, 20), (-250, -165, 28),
              (95, -215, -8), (150, -205, -14), (205, -190, -20), (250, -165, -28)]
for key, proto in ship.items():
    mats = [Matrix.Translation((x, y, 0)) @ Matrix.Rotation(math.radians(yaw), 4, "Z") for x, y, yaw in placements]
    parts.append(instances(f"ISL_Marineford_Warship{key}", proto, mats))

# ---------------------------------------------------------------- merge static meshes per material (draw calls)
def merge_static():
    """Join every static, non-instanced, non-runtime mesh by its (single) material → ~1 draw per material.
    Instanced groups (parented to *_Inst) and runtime-tagged meshes (flags) stay separate."""
    bpy.context.view_layer.update()
    groups = {}
    for o in list(COL.objects):
        if o.type != "MESH" or o.parent is not None or o.get("rp_runtime_material") or len(o.data.materials) != 1:
            continue
        groups.setdefault(o.data.materials[0].name, []).append(o)
    for mname, objs in groups.items():
        if len(objs) < 2:
            continue
        for o in objs:
            if o.data.users > 1:
                o.data = o.data.copy()
            o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4)
        with bpy.context.temp_override(active_object=objs[0], selected_editable_objects=objs, selected_objects=objs):
            bpy.ops.object.join()
        short = mname.replace("M_ENV_", "").replace("M_ISL_", "")
        objs[0].name = objs[0].data.name = f"ISL_Marineford_Static_{short}"
        rp.log(f"merged {len(objs)} static meshes -> {objs[0].name}")


merge_static()

# ---------------------------------------------------------------- lint exemptions, report, far impostor, save
for o in COL.all_objects:
    if o.type == "MESH":
        o["rp_allow_nonmanifold"] = True     # open architectural shells / sails / flags by design
meshes = [o for o in COL.all_objects if o.type == "MESH"]
rp.report(meshes, "ISL_Marineford", out_json=os.path.join(rp.RENDERS_DIR, "stage4", "marineford_report.json"))


def far_impostor():
    """Merged + decimated copy of every mesh (instances realized) → ~30k tris, same kit materials."""
    FAR = rp.get_collection("EXPORT_ISL_MarinefordFar")
    bpy.context.view_layer.update()
    copies = []
    for o in meshes:
        if "Window" in o.name or "Merlon" in o.name or "Bollard" in o.name or "Flag" in o.name:
            continue                                            # sub-pixel at impostor distance
        c = o.copy(); c.data = o.data.copy(); c.parent = None
        FAR.objects.link(c)
        c.data.transform(o.matrix_world); c.matrix_world = Matrix.Identity(4)
        copies.append(c)
    with bpy.context.temp_override(active_object=copies[0], selected_editable_objects=copies, selected_objects=copies):
        bpy.ops.object.join()
    far = copies[0]
    far.name = far.data.name = "ISL_Marineford_Far_LOD0"
    n = rp.tri_count(far)
    d = far.modifiers.new("Dec", "DECIMATE"); d.ratio = min(1.0, 30000 / max(n, 1))
    rp.apply_all_modifiers(far)
    far["rp_allow_nonmanifold"] = True
    rp.log(f"far impostor: {n:,} -> {rp.tri_count(far):,} tris")


far_impostor()
rp.save_blend(os.path.join(rp.SOURCE_DIR, "islands", "ISL_Marineford.blend"))

# ---------------------------------------------------------------- preview: link real kit trees at the spawns, render
if "--no-render" not in ARGS:
    bpy.data.collections["EXPORT_ISL_MarinefordFar"].hide_render = True
    lib = os.path.join(rp.SOURCE_DIR, "environment", "ENV_Trees.blend")
    want = {e["rp_instance_of"] + "_LOD0" for e in spawns}
    with bpy.data.libraries.load(lib, link=False) as (src, dst):
        dst.objects = [n for n in src.objects if n in want]
    protos = {o.name.replace("_LOD0", ""): o for o in dst.objects if o}
    for e in spawns:
        p = protos.get(e["rp_instance_of"])
        if p:
            c = bpy.data.objects.new(f"PRV_{e.name}", p.data); PREV.objects.link(c)
            c.matrix_world = e.matrix_world
    bpy.ops.mesh.primitive_plane_add(size=3000, location=(0, 0, 0))
    sea = bpy.context.active_object; sea.name = "TST_Preview_Sea"
    sm = rpm.water_preview("M_TST_SeaPreview"); sm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.25
    sea.data.materials.append(sm); rp.link_only(sea, PREV)
    rp.setup_preview_render(res=(1472, 828), samples=48)
    rp_lighting.apply("day")
    OUT = os.path.join(rp.RENDERS_DIR, "stage4")
    for name, loc, tgt, lens in (("refmatch", (0, -600, 30), (0, 0, 72), 36), ("aerial", (-380, -520, 260), (0, 0, 30), 30),
                                 ("closeup", (-60, -260, 28), (0, -20, 55), 32), ("fleet", (-330, -300, 18), (-160, -200, 20), 35)):
        rp.look_at_camera(f"CAM_{name}", loc, tgt, lens=lens)
        rp.render_to(os.path.join(OUT, f"marineford_{name}.png"))
