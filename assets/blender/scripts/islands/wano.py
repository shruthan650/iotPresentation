"""
Stage 4 — Island 4 (route) WANO final (blockout approved 2026-11-20). Reference: images/Wano.jpeg (read upright).

    blender -b --factory-startup -P wano.py [-- --no-render]

Detail pass over wano_blockout.py:
  - golden crown base: ribs, spout alcoves, turquoise studs, red veranda railing
  - castle keep: chidori-hafu gables + window lattices (instanced)
  - braided tree: card-foliage bonsai pads (shared M_ENV_Leaves) over a dark core
  - houses: wood skirt + door; heights follow the real terrace footprint (no floating houses)
  - DOCK DISTRICT ON STILTS in the bay: boardwalks + house decks on instanced piles, stairs up to
    the base terrace, sea torii past the pier head
  - kit trees as spawn empties (Cherry_A, Bonsai_A) resolved at runtime from env_trees.glb
  - merge static per material, far impostor (~30k)
Bay faces −Y; origin = sea level at island centre.
"""
import os
import sys
import math
import bpy
import bmesh
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
import rp_common as rp  # noqa: E402
import rp_roofs as rr  # noqa: E402
import rp_waterfall as wf  # noqa: E402
import rp_island as ri  # noqa: E402
import rp_foliage as fo  # noqa: E402

ARGS = rp.script_args()
rp.reset_scene()
I = ri.Island("Wano", seed=4)
Mt = I.mats
rng = I.rng
M = rr.materials()

# ---------------------------------------------------------------- terrain (same footprint as the approved blockout)
BASE = dict(rx=260, ry=205, fc=0.5, z=14.0)
TOWN = dict(rx=195, ry=145, fc=0.35, z=22.0)
I.plateau("Base", BASE["rx"], BASE["ry"], BASE["z"], -10, front_cut=BASE["fc"], rough=0.1, seed=4, tint="#7f9a6a", mat=Mt["mossy"])
I.plateau("Town", TOWN["rx"], TOWN["ry"], TOWN["z"], 12, front_cut=TOWN["fc"], rough=0.05, seed=5, tint="#8fae76", mat=Mt["grass"], tile=4.0)
I.plateau("CastleHill", 66, 54, 85, 20, rough=0.14, seed=6, tint="#8a9479", mat=Mt["mossy"], n=120)
I.plateau("CastleHillSkirt", 82, 68, 40, 20, rough=0.18, seed=7, tint="#7d8f6a", mat=Mt["mossy"], n=120)


def inside(x, y, P, margin=0.86):
    """Point inside a plateau top (superellipse p=3 with the front cut undone)?"""
    cut = -P["ry"] * P["fc"]
    if y < cut:
        y = cut + (y - cut) / 0.35
    return (abs(x) / P["rx"]) ** 3 + (abs(y) / P["ry"]) ** 3 <= margin


def ground_z(x, y):
    if inside(x, y, TOWN):
        return TOWN["z"]
    if inside(x, y, BASE):
        return BASE["z"]
    return None


# ---------------------------------------------------------------- golden crown base + horns + waterfalls
GB_Y, GB_Z, GB_W, GB_D, GB_H = 10.0, 85.0, 66.0, 50.0, 26.0
FRONT = GB_Y - GB_D / 2                                    # −15
I.block("GoldBase", GB_W, GB_D, GB_H, (0, GB_Y, GB_Z), "#f2c230", mat="gold", bevel=3.0)
I.block("GoldBaseTrim", 70, 54, 3, (0, GB_Y, 109), "#c8272d", mat="wood", bevel=0.8)
I.block("GoldBasePlinth", 70, 54, 3, (0, GB_Y, GB_Z), "#b8862a", mat="gold", bevel=0.8)
FALL_X = (-21, -7, 7, 21)
for x in (-28, -14, 0, 14, 28):                            # carved ribs between the spouts
    I.block(f"GoldRib_{x + 28:02d}", 2.6, 1.6, 22, (x, FRONT - 0.6, GB_Z + 2), "#ffd75a", mat="gold", bevel=0.5)
for sx in (-1, 1):                                         # side ribs
    for k, y in enumerate((-2, 10, 22)):
        I.block(f"GoldRibSide{'L' if sx < 0 else 'R'}{k}", 1.6, 2.6, 22, (sx * (GB_W / 2 + 0.6), y, GB_Z + 2), "#ffd75a", mat="gold", bevel=0.5)
for i, x in enumerate(FALL_X):                             # dark spout alcoves the falls pour from
    I.block(f"SpoutAlcove_{i}", 8.0, 1.2, 7.5, (x, FRONT - 0.3, 99.5), "#1d2440", mat="wood", bevel=0.4)
    I.block(f"SpoutLip_{i}", 9.5, 2.2, 1.2, (x, FRONT - 0.9, 98.6), "#ffd75a", mat="gold", bevel=0.4)
# turquoise studs on a band (instanced)
stud = I.blob("StudProto", [((0, 0, 0), 1.0, None)], 0.25, Mt["plaster"], "#2fb7a8", target_tris=160); I.bake(stud)
smats = [Matrix.Translation((x, FRONT - 1.0, 93.0)) for x in range(-30, 31, 4) if all(abs(x - fx) > 5 for fx in FALL_X)]
smats += [Matrix.Translation((sx * (GB_W / 2 + 1.0), y, 93.0)) for sx in (-1, 1) for y in range(-12, 34, 5)]
I.instances("Stud", stud, smats)
for sx in (-1, 1):
    horn = [(sx * 31, 2, 103), (sx * 46, -4, 125), (sx * 44, -10, 149), (sx * 30, -10, 163), (sx * 20, -6, 161)]
    I.tube(f"Horn_{'L' if sx < 0 else 'R'}", horn, 4.2, Mt["gold"], radii=[1.0, 0.9, 0.7, 0.5, 0.35], segs=16)
    inner = [(sx * 27, 3, 108), (sx * 39, -2, 126), (sx * 37, -7, 145), (sx * 28, -7, 155)]
    I.tube(f"HornInner_{'L' if sx < 0 else 'R'}", inner, 1.6, Mt["gold"], radii=[1.0, 0.85, 0.65, 0.4], segs=10)
for i, x in enumerate(FALL_X):
    wf.ribbon(I.n(f"CastleFall_{i}"), I.col,
              path=[(x, -15.5, 104), (x, -21, 96), (x, -40, 86.8), (x, -55, 86.2), (x, -60, 70), (x, -66, 40), (x, -72, 22.5)],
              w_top=6.0, w_bottom=10.0, facing=(0, -1, 0))
    wf.pool(I.n(f"CastlePool_{i}"), I.col, center=(x, -74, 22.2), radius=7.5)

# red veranda railing around the trim
post = I.block("RailPostProto", 0.7, 0.7, 2.4, (0, 0, 0), "#c8272d", mat="wood", bevel=0.0)   # ×62 instanced; I.bake(post)
pmats, hx, hy = [], 34.5, 26.5
for x in range(-34, 35, 4):
    pmats += [Matrix.Translation((x, GB_Y - hy, 112)), Matrix.Translation((x, GB_Y + hy, 112))]
for y in range(-24, 25, 4):
    pmats += [Matrix.Translation((-hx, GB_Y + y, 112)), Matrix.Translation((hx, GB_Y + y, 112))]
I.instances("RailPost", post, pmats)
rail = [(-hx, GB_Y - hy, 114.2), (hx, GB_Y - hy, 114.2), (hx, GB_Y + hy, 114.2), (-hx, GB_Y + hy, 114.2), (-hx, GB_Y - hy, 114.2)]
rr._tube(I.n("RailTop"), I.col, [Vector(p) for p in rail], 0.35, M["wood"], "#c8272d")

# ---------------------------------------------------------------- castle keep + gables + windows
KEEP = dict(tiers=3, base=36.0, tier_h=10.0, shrink=0.76, overhang=5.0, z0=111.0, y=12.0)
keep = rr.pagoda(I.n("Keep"), I.col, tiers=KEEP["tiers"], base=KEEP["base"], tier_h=KEEP["tier_h"], shrink=KEEP["shrink"],
                 roof_color="#22305a", wall_color="#f4f1e6", band_color="#2b2f45", overhang=KEEP["overhang"], upturn=2.4,
                 spire=False, ornaments=True, z0=KEEP["z0"])
I.shift(keep, 0, KEEP["y"])
tiers = []                                                 # (z, w, roof_h) per tier — mirrors rr.pagoda
z, w = KEEP["z0"], KEEP["base"]
for k in range(KEEP["tiers"]):
    rh = w * 0.32
    tiers.append((z, w, rh))
    z += KEEP["tier_h"] + rh * 0.55
    w *= KEEP["shrink"]


def gable(part, width, height, depth, overhang=1.2):
    """Chidori-hafu at the origin facing −Y: two navy tile slabs + white plaster pediment + gold edge."""
    bm = bmesh.new()
    A, L, R = Vector((0, 0, height)), Vector((-width / 2 - overhang, 0, -0.6)), Vector((width / 2 + overhang, 0, -0.6))
    D = Vector((0, depth, 0))
    vs = {k: bm.verts.new(v) for k, v in (("A", A), ("L", L), ("R", R), ("Ad", A + D), ("Ld", L + D), ("Rd", R + D))}
    bm.faces.new((vs["L"], vs["Ld"], vs["Ad"], vs["A"])); bm.faces.new((vs["A"], vs["Ad"], vs["Rd"], vs["R"]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    for f in bm.faces:
        if f.normal.z < 0:
            f.normal_flip()
    roof = I.obj(f"{part}Roof", bm, M["tile"])
    s = roof.modifiers.new("Thick", "SOLIDIFY"); s.thickness = 0.6; s.offset = -1
    rp.apply_all_modifiers(roof); I.uv(roof, 0.9); rr.fill_color(roof, "#22305a")
    bm = bmesh.new()
    bm.faces.new([bm.verts.new(v) for v in ((-width / 2, 0.9, -0.4), (width / 2, 0.9, -0.4), (0, 0.9, height - 0.9))])
    ped = I.obj(f"{part}Ped", bm, M["plaster"]); I.uv(ped, 1.4); rr.fill_color(ped, "#f4f1e6")
    edge = rr._tube(I.n(f"{part}Edge"), I.col, [L + Vector((0, -0.2, 0.3)), A + Vector((0, -0.2, 0.5)), R + Vector((0, -0.2, 0.3))],
                    0.3, M["gold"], "#f2c230")
    return [roof, ped, edge]


for k, (z, w, rh) in enumerate(tiers[:2]):
    gw, gh = w * (0.42 if k == 0 else 0.36), rh * 0.95
    for face, ang in (("F", 0.0), ("B", math.pi), ("L", -math.pi / 2), ("R", math.pi / 2)):
        if k == 1 and face in ("L", "R"):
            continue
        parts = gable(f"KeepGable{k}{face}", gw, gh, w * 0.3)
        out = w / 2 + KEEP["overhang"] * (w / KEEP["base"]) ** 0.5 * 0.35
        m = Matrix.Translation((0, KEEP["y"], z + KEEP["tier_h"] + rh * 0.12)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Translation((0, -out, 0))
        for o in parts:
            o.matrix_world = m @ o.matrix_world
            I.bake(o)

win = I.block("WindowProto", 2.4, 0.5, 3.4, (0, 0, 0), "#2b2f45", mat="wood", bevel=0.0)   # ×48 instanced; I.bake(win)
wmats = []
for z, w, rh in tiers:
    n = max(2, int(w / 6.5))
    for i in range(n):
        u = (i - (n - 1) / 2) * (w / (n + 0.5))
        zz = z + 3.0
        wmats += [Matrix.Translation((u, KEEP["y"] - w / 2 - 0.15, zz)),
                  Matrix.Translation((u, KEEP["y"] + w / 2 + 0.15, zz)) @ Matrix.Rotation(math.pi, 4, "Z"),
                  Matrix.Translation((-w / 2 - 0.15, KEEP["y"] + u, zz)) @ Matrix.Rotation(-math.pi / 2, 4, "Z"),
                  Matrix.Translation((w / 2 + 0.15, KEEP["y"] + u, zz)) @ Matrix.Rotation(math.pi / 2, 4, "Z")]
I.instances("KeepWindow", win, wmats)

# ---------------------------------------------------------------- giant braided tree + card-foliage bonsai pads
arc = [Vector(p) for p in ((32, 48, 85), (58, 40, 127), (62, 24, 173), (38, 6, 209), (2, -4, 221), (-34, 6, 207), (-56, 16, 179), (-62, 22, 153))]
I.tube("TreeCore", [tuple(p) for p in arc], 15.0, Mt["bark"], color="#b08560",
       radii=[1.0, 0.95, 0.85, 0.75, 0.62, 0.5, 0.42, 0.36], segs=16)
for k in range(3):
    pts, radii = [], []
    for i, p in enumerate(arc):
        t = i / (len(arc) - 1)
        tan = (arc[min(i + 1, len(arc) - 1)] - arc[max(i - 1, 0)]).normalized()
        a_ = tan.orthogonal().normalized(); b_ = tan.cross(a_)
        ang = k / 3 * math.tau + t * 3.5 * math.tau
        rr_ = 13.0 * (1 - 0.55 * t)
        pts.append(tuple(p + (a_ * math.cos(ang) + b_ * math.sin(ang)) * rr_))
        radii.append(1.0 - 0.6 * t)
    I.tube(f"TreeStrand_{k}", pts, 6.5, Mt["bark"], color="#9a7350", radii=radii, segs=12)
# root flare where the trunk meets the pedestal
for i in range(5):
    a = i / 5 * math.tau + 0.4
    d = Vector((math.cos(a), math.sin(a), 0))
    I.tube(f"TreeRoot_{i}", [tuple(arc[0] + Vector((0, 0, 14))), tuple(arc[0] + d * 14 + Vector((0, 0, 3))), tuple(arc[0] + d * 24 - Vector((0, 0, 4)))],
           4.0, Mt["bark"], color="#9a7350", radii=[1.0, 0.7, 0.35], segs=10)
for i, (t_idx, out) in enumerate(((2, (1, -0.3, 0.4)), (3, (0.6, -0.5, 0.8)), (4, (0, -0.4, 1)), (5, (-0.6, -0.3, 0.7)),
                                  (6, (-1, -0.2, 0.3)), (7, (-0.8, -0.6, -0.2)), (1, (1, 0.2, 0.1)))):
    base = arc[t_idx]
    d = Vector(out).normalized()
    c = base + d * 14 + Vector((0, 0, 6))
    size = rng.uniform(22, 30)
    I.tube(f"PadBranch_{i}", [tuple(base), tuple(base + d * 7 + Vector((0, 0, 3))), tuple(c - Vector((0, 0, 2)))], 2.6, Mt["bark"],
           color="#9a7350", radii=[1.0, 0.7, 0.45], segs=10)
    # dark core (fills gaps between cards) + 2–3 card lobes like a cloud-pruned pad
    I.blob(f"PadCore_{i}", [(c, size * 0.75, (1.0, 0.8, 0.3)), (c + Vector((size * 0.45, 0, 1.5)), size * 0.45, (1.0, 0.85, 0.35)),
                            (c + Vector((-size * 0.42, 3, 1.0)), size * 0.42, (1.0, 0.85, 0.35))],
           2.0, Mt["plaster"], "#2f6a30", target_tris=1600)
    for j, (off, r) in enumerate(((Vector((0, 0, 1.0)), size * 0.62), (Vector((size * 0.5, 0, 2.5)), size * 0.42),
                                  (Vector((-size * 0.48, 3, 2.0)), size * 0.4))):
        fo.pad(I.col, I.n(f"BonsaiPad_{i}{j}"), c + off, radius=r, cell="bonsai", cards=int(r * 12), flat=0.34, seed=i * 10 + j)

# ---------------------------------------------------------------- flanking pagoda + gold-trim tower
pg = rr.pagoda(I.n("Pagoda5"), I.col, tiers=5, base=13.0, tier_h=6.0, shrink=0.84, roof_color="#22305a",
               wall_color="#c8272d", band_color="#f2c230", overhang=2.8, upturn=1.4, spire=True, z0=22.0,
               roof_rings=8, roof_n_side=12)                 # web: background pagoda, lighter roofs
I.shift(pg, -128, 18)
I.block("Pagoda5Plinth", 17, 17, 1.6, (-128, 18, 21.0), "#9b9a90", mat="plaster", bevel=0.3)
tw = rr.pagoda(I.n("GoldTower"), I.col, tiers=3, base=12.0, tier_h=7.0, shrink=0.8, roof_color="#22305a",
               wall_color="#f4f1e6", band_color="#f2c230", overhang=2.6, upturn=1.3, spire=True, ornaments=True, z0=22.0,
               roof_rings=8, roof_n_side=12)
I.shift(tw, 132, 26)
I.block("GoldTowerPlinth", 16, 16, 1.6, (132, 26, 21.0), "#9b9a90", mat="plaster", bevel=0.3)


# ---------------------------------------------------------------- red taiko bridges + torii
def taiko(part, cx, cy, length=44, rise=9, z=22.0):
    deck = [(cx - length / 2 + length * i / 10, cy, z + rise * math.sin(math.pi * i / 10)) for i in range(11)]
    I.tube(f"{part}Deck", deck, 2.6, Mt["wood"], color="#c8272d", segs=8)
    for sy in (-1, 1):
        rail = [(x, y + sy * 3.2, zz + 2.2) for x, y, zz in deck]
        I.tube(f"{part}Rail{'L' if sy < 0 else 'R'}", rail, 0.35, Mt["wood"], color="#c8272d", segs=8)
        for i in range(0, 11, 2):
            x, y, zz = deck[i]
            I.block(f"{part}Post{'L' if sy < 0 else 'R'}{i}", 0.6, 0.6, 2.4, (x, y + sy * 3.2, zz), "#c8272d", mat="wood", bevel=0.1)
            if i in (0, 10):
                I.block(f"{part}Giboshi{'L' if sy < 0 else 'R'}{i}", 1.0, 1.0, 1.0, (x, y + sy * 3.2, zz + 2.4), "#f2c230", mat="gold", bevel=0.3)


def torii(part, x, y, z, h=18, w=16):
    for sx in (-1, 1):
        I.block(f"{part}Pillar{'L' if sx < 0 else 'R'}", 1.8, 1.8, h, (x + sx * w / 2, y, z), "#c8272d", mat="wood", bevel=0.3)
        I.block(f"{part}Foot{'L' if sx < 0 else 'R'}", 2.6, 2.6, 1.6, (x + sx * w / 2, y, z), "#1c1c1f", mat="wood", bevel=0.2)
    I.block(f"{part}Nuki", w + 4, 1.2, 1.4, (x, y, z + h * 0.72), "#c8272d", mat="wood", bevel=0.2)
    I.block(f"{part}Gakuzuka", 1.2, 1.0, h * 0.2, (x, y, z + h * 0.72 + 1.4), "#c8272d", mat="wood", bevel=0.1)
    top = [(x - w / 2 - 4, y, z + h + 2.2), (x - w / 4, y, z + h + 1.0), (x, y, z + h + 0.8), (x + w / 4, y, z + h + 1.0), (x + w / 2 + 4, y, z + h + 2.2)]
    I.tube(f"{part}Kasagi", top, 1.1, Mt["wood"], color="#1c1c1f", segs=8)


taiko("BridgeL", -62, -34)
taiko("BridgeR", 62, -34)
torii("Torii0", 0, -110, ground_z(0, -110) or 14.0)
torii("Torii2", -95, -95, ground_z(-95, -95) or 14.0)

# ---------------------------------------------------------------- houses (8 variants, instanced)
ROOFS = ("#6b4c9a", "#2f8a8a", "#4f8a3a", "#b0353a", "#22305a", "#8a5ab0")


def house_variant(i):
    w, d, h = rng.uniform(7, 11), rng.uniform(6, 9), rng.uniform(5, 8)
    walls = rr.wall_box(I.n(f"HouseV{i}"), I.col, w, d, h, 0.0, rng.choice(("#f4efe2", "#efe6d2", "#e8dcc4")), bevel=0.2)
    # web: small parts unbevelled (12 tris, was 108), 4-ring roof with 4-sided trim — ~1.0k tris/house (was 1.9k) ×222
    skirt = rr.wall_box(I.n(f"HouseV{i}Skirt"), I.col, w + 0.25, d + 0.25, 1.1, 0.0, "#5a3d2b", mat="wood", bevel=0.0)
    door = rr.wall_box(I.n(f"HouseV{i}Door"), I.col, w * 0.32, 0.3, h * 0.55, 0.0, "#3a2a1e", mat="wood", bevel=0.0)
    door.location.y = -d / 2 - 0.1
    lat = rr.wall_box(I.n(f"HouseV{i}Lattice"), I.col, w * 0.7, 0.25, 0.9, h * 0.72, "#5a3d2b", mat="wood", bevel=0.0)
    lat.location.y = -d / 2 - 0.08
    roof = rr.curved_roof(I.n(f"HouseV{i}Roof"), I.col, w, d, h * 0.42, overhang=0.9, upturn=0.45,
                          color=ROOFS[i % len(ROOFS)], z0=h, trim_color="#3a2a1e", rings=4, n_side=8, trim_res=0)
    objs = [walls, skirt, door, lat, *roof]
    for o in objs:
        I.bake(o)
    with bpy.context.temp_override(active_object=objs[0], selected_editable_objects=objs, selected_objects=objs):
        bpy.ops.object.join()
    v = objs[0]; v.name = v.data.name = I.n(f"HouseV{i}")
    I.ao(v, 5.0, None, samples=8, keep=True)
    return v, (w, d)


variants = [house_variant(i) for i in range(8)]
placed = {i: [] for i in range(8)}
occ = [(0, 2, 175, 175),                                    # castle pedestal + fall pools
       (-128, 18, 24, 24), (132, 26, 24, 24),               # pagodas
       (-62, -34, 50, 12), (62, -34, 50, 12),               # bridges
       (0, -110, 26, 8), (-95, -95, 26, 8)]                 # torii
tries = cnt = 0
while cnt < 160 and tries < 160 * 40:
    tries += 1
    x, y = rng.uniform(-235, 235), rng.uniform(-150, 140)
    zt = ground_z(x, y)
    if zt is None or (abs(x) < 9 and y < -40):              # off-island / approach avenue
        continue
    vi = rng.randrange(8); w, d = variants[vi][1]
    if any(abs(x - ox) < (w + ow) / 2 + 1.5 and abs(y - oy) < (d + od) / 2 + 1.5 for ox, oy, ow, od in occ):
        continue
    occ.append((x, y, w, d))
    placed[vi].append(Matrix.Translation((x, y, zt)) @ Matrix.Rotation(rng.choice((0.0, math.pi / 2, math.pi)), 4, "Z"))
    cnt += 1
rp.log(f"town houses: {cnt}")

# ---------------------------------------------------------------- DOCK DISTRICT ON STILTS (bay, −Y)
DZ = 6.0                                                    # deck top
WALKS = [(-5, 5, -262, -146),                               # main pier on the approach avenue
         (-150, 150, -174, -166),                           # cross walk A
         (-120, 120, -219, -211),                           # cross walk B
         (-154, -146, -166, -146), (146, 154, -166, -146)]  # side spurs up to the shore
pile_m = []


def deck(part, x0, x1, y0, y1, color="#7a5a3c"):
    I.block(part, x1 - x0, y1 - y0, 1.0, ((x0 + x1) / 2, (y0 + y1) / 2, DZ - 1.0), color, mat="wood", bevel=0.12)


def piles_rect(x0, x1, y0, y1, step=9.0):
    nx, ny = max(1, round((x1 - x0) / step)), max(1, round((y1 - y0) / step))
    for i in range(nx + 1):
        for yy in (y0 + 0.6, y1 - 0.6):
            pile_m.append(Matrix.Translation((x0 + 0.6 + (x1 - x0 - 1.2) * i / nx, yy, 0)))
    for j in range(1, ny):
        for xx in (x0 + 0.6, x1 - 0.6):
            pile_m.append(Matrix.Translation((xx, y0 + (y1 - y0) * j / ny, 0)))


for k, (x0, x1, y0, y1) in enumerate(WALKS):
    deck(f"DockWalk_{k}", x0, x1, y0, y1)
    piles_rect(x0, x1, y0, y1)
deck("DockPierHead", -14, 14, -276, -262)
piles_rect(-14, 14, -276, -262, step=7.0)
# stairs from the decks up to the base terrace (z 6 → 14), embedded in the shore slope
for sx in (0, -150, 150):
    for i in range(5):
        top = DZ + (i + 1) * 1.6
        I.block(f"DockStair_{sx + 150:03d}_{i}", 10, 2.6, top - (DZ - 1.0), (sx, -146 + i * 2.4, DZ - 1.0), "#8a6a4a", mat="wood", bevel=0.1)

dock_houses = 0
for yc, x0, x1 in ((-170, -150, 150), (-215, -120, 120)):
    for side in (-1, 1):
        x = x0 + rng.uniform(6, 10)
        while x < x1 - 6:
            vi = rng.randrange(8); w, d = variants[vi][1]
            if abs(x) > 12 + w / 2:
                y = yc + side * (4 + 2.0 + d / 2)
                px0, px1, py0, py1 = x - w / 2 - 1.5, x + w / 2 + 1.5, y - d / 2 - 1.5, y + d / 2 + 1.5
                if side > 0:
                    py0 = yc + 4                             # deck joins the walk
                else:
                    py1 = yc - 4
                deck(f"DockPad_{dock_houses:02d}", px0, px1, py0, py1, color="#6e5034")
                for xx in (px0 + 0.6, px1 - 0.6):
                    for yy in (py0 + 0.6, py1 - 0.6):
                        pile_m.append(Matrix.Translation((xx, yy, 0)))
                rot = 0.0 if side > 0 else math.pi               # doors face the boardwalk
                placed[vi].append(Matrix.Translation((x, y, DZ)) @ Matrix.Rotation(rot, 4, "Z"))
                dock_houses += 1
            x += w + rng.uniform(4, 8)
rp.log(f"dock houses: {dock_houses}, piles: {len(pile_m)}")

bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.6, depth=DZ - 1.0 + 5.0, location=(0, 0, (DZ - 1.0 - 5.0) / 2))
pile = bpy.context.active_object; pile.name = pile.data.name = I.n("PileProto")
rp.link_only(pile, I.col); pile.data.materials.append(Mt["hullwood"]); I.bake(pile)
I.uv(pile, 1.5); rr.fill_color(pile, "#4a3626"); I.ao(pile, 2.0, "#4a3626", samples=6)
I.instances("Pile", pile, pile_m)
# lanterns along the main pier (instanced)
lan = I.block("LanternProto", 1.0, 1.0, 1.6, (0, 0, 2.6), "#ffb347", mat="plaster", bevel=0.3)
lp = I.block("LanternPostProto", 0.35, 0.35, 2.6, (0, 0, 0), "#3a2a1e", mat="wood", bevel=0.05)
for o in (lan, lp):
    I.bake(o)
with bpy.context.temp_override(active_object=lp, selected_editable_objects=[lp, lan], selected_objects=[lp, lan]):
    bpy.ops.object.join()
I.instances("Lantern", lp, [Matrix.Translation((sx * 4.4, y, DZ)) for sx in (-1, 1) for y in range(-256, -150, 12) if not (-178 < y < -162 or -223 < y < -207)])

torii("SeaTorii", 0, -292, -3.0, h=26, w=18)               # sea torii past the pier head

for vi, (v, _) in enumerate(variants):
    I.instances(f"House{vi}", v, placed[vi])

# ---------------------------------------------------------------- kit trees (spawns): cherry blossoms + bonsai pines
nt = 0
for _ in range(110):
    for _t in range(40):
        x, y = rng.uniform(-230, 230), rng.uniform(-150, 140)
        zt = ground_z(x, y)
        if zt is None or any(abs(x - ox) < ow / 2 + 3 and abs(y - oy) < od / 2 + 3 for ox, oy, ow, od in occ):
            continue
        I.tree_spawn(nt, x, y, zt, "ENV_Tree_Cherry_A", rng.uniform(2.4, 3.2)); nt += 1
        occ.append((x, y, 6, 6))
        break
for i in range(14):                                         # bonsai on the castle skirt (not the waterfall front)
    a = math.radians(rng.uniform(-60, 240))
    I.tree_spawn(nt, math.cos(a) * 74, math.sin(a) * 61, 40.0, "ENV_Tree_Bonsai_A", rng.uniform(2.0, 2.6)); nt += 1
I.tree_spawn(nt, 245, 35, 122.0, "ENV_Tree_Cherry_A", 3.2); nt += 1          # blossom on the needle top (reference)
rp.log(f"tree spawns: {nt}")

# ---------------------------------------------------------------- needle peaks (+ falls) and mossy foreground cliffs
import rp_vcol  # noqa: E402
from mathutils import noise  # noqa: E402
N_RIDGE, N_FACE, N_GROOVE = rp_vcol._hex_lin("#e6ebef"), rp_vcol._hex_lin("#97a4b3"), rp_vcol._hex_lin("#4d5d72")
N_MOSS, N_FOOT = rp_vcol._hex_lin("#6c944c"), rp_vcol._hex_lin("#6f7a6c")


def karst_needle(part, base_r, height, loc, seed, facets=7, sink=8.0, segs=56, rings=40):
    """Wano needle peak (reference, upright: tall faceted spire behind the castle). Sharp-edged polygonal column
    (crystal-like flat faces between hard vertical ridges), a slow twist, fine vertical flutes, strong taper to a
    point. Colour = COLOR_0 over the limestone kit: pale ridges, blue-grey faces, slate grooves, moss on ledges,
    greener damp foot. Returns the object (mesh in world space)."""
    bm = bmesh.new()
    off = Vector((seed * 11.3, seed * 5.9, 0))
    grid, info = [], []
    for j in range(rings + 1):
        z = -sink + (height + sink) * j / rings
        t = max(0.0, z / height)
        rad = base_r * (1 - 0.82 * t ** 0.8) * (1 + 0.06 * max(0.0, -z / sink))
        twist = 0.55 * t + 0.25 * noise.noise(Vector((0, 0, t * 2.5)) + off)
        row, irow = [], []
        for i in range(segs):
            a = i / segs * math.tau
            # polygon: radius to the edge of a regular n-gon (sharp ridges at the corners, flat faces between)
            fa = ((a + twist) * facets / math.tau) % 1.0 - 0.5          # −0.5..0.5 inside one facet (0 = face centre)
            poly = math.cos(math.pi / facets) / math.cos(fa * math.tau / facets)
            flute = abs(math.sin((a + twist) * facets * 3)) ** 0.7      # fine grooves on each face
            n1 = noise.noise(Vector((math.cos(a) * 1.3, math.sin(a) * 1.3, t * 3.0)) + off)
            r = rad * poly * (1 - 0.035 * (1 - flute)) * (1 + 0.07 * n1)
            row.append(bm.verts.new((loc[0] + math.cos(a) * r, loc[1] + math.sin(a) * r, loc[2] + z)))
            irow.append((abs(fa) * 2, flute, t, z, n1, a))             # ridge-ness 0 (face) → 1 (ridge)
        grid.append(row); info.append(irow)
    for j in range(rings):
        for i in range(segs):
            bm.faces.new((grid[j][i], grid[j][(i + 1) % segs], grid[j + 1][(i + 1) % segs], grid[j + 1][i]))
    bm.faces.new(grid[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    o = I.obj(part, bm, Mt["limestone"])
    ca = o.data.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    k = 0
    for irow in info:
        for ridge, flute, t, z, n1, a in irow:
            c = [N_FACE[q] + (N_RIDGE[q] - N_FACE[q]) * min(1.0, ridge ** 3 * 1.3) for q in range(3)]
            g = (1 - flute) ** 2 * 0.8
            c = [c[q] + (N_GROOVE[q] - c[q]) * g for q in range(3)]
            streak = 1 + 0.1 * noise.noise(Vector((math.cos(a) * 4, math.sin(a) * 4, t * 0.8)) + off)
            c = [v * streak for v in c]
            m = noise.noise(Vector((math.cos(a) * 2.2, math.sin(a) * 2.2, t * 7.0)) + off * 2)
            if m > 0.32 and t < 0.9:                                    # moss patches on ledges
                c = [c[q] + (N_MOSS[q] - c[q]) * min(0.75, (m - 0.32) * 3.5) for q in range(3)]
            foot = max(0.0, min(1.0, (10.0 - z) / 18.0))                # damp, greener foot at the waterline
            c = [c[q] + (N_FOOT[q] - c[q]) * foot * 0.6 for q in range(3)]
            ca.data[k].color = (*c, 1.0)
            k += 1
    o.data.color_attributes.active_color = ca
    rp.shade_smooth(o, 32)                                              # keeps the facet ridges crisp
    I.uv(o, 14.0)                                                       # big grain: reads as rock, not sand
    I.ao(o, base_r * 0.5, None, samples=12, keep=True)
    return o


def face_point(obj, cx, cy, z, d, out=1.4):
    """Point on obj's surface at height z, seen from direction d (unit xy) + `out` metres along the normal."""
    org = Vector((cx + d[0] * 400, cy + d[1] * 400, z))
    ok, hit, nrm, _ = obj.ray_cast(org, (Vector((cx, cy, z)) - org).normalized())
    return (hit + nrm * out) if ok else None


for i, (x, y, h, r) in enumerate(((-215, 85, 175, 20), (-165, 150, 130, 15), (205, 115, 195, 22), (245, 35, 125, 14), (150, 175, 150, 16))):
    nd = karst_needle(f"Needle_{i}", r, h, (x, y, -4), i + 20, facets=(7, 6, 8, 6, 7)[i])
    top_r = r * (1 - 0.82 * ((h - 4) / h) ** 0.8)
    I.blob(f"NeedleMoss_{i}", [((x, y, h - 6), max(top_r * 1.6, 3.5), (1.0, 1.0, 0.5)),
                               ((x + r * 0.25, y, h * 0.62), r * 0.3, (1.0, 1.0, 0.3))],
           1.2, Mt["plaster"], "#5f9a4a", target_tris=1400)
    if i in (0, 2):                                                     # falls run DOWN the rock face (ray-cast path)
        d = Vector((0.6, -0.8))
        pts = [face_point(nd, x, y, zz, d) for zz in (h * 0.62, h * 0.48, h * 0.3, h * 0.12, 1.0)]
        pts = [tuple(p) for p in pts if p is not None]
        wf.ribbon(I.n(f"NeedleFall_{i}"), I.col, path=pts, w_top=3.0, w_bottom=5.0, facing=(0.6, -0.8, 0))
for i, (x, y) in enumerate(((-205, -270), (210, -262))):
    I.rock_spire(f"Cliff_{i}", 62, 135, (x, y, -6), i + 40, tint="#8d9a7c", mat=Mt["mossy"], taper=0.45, flute=0.03)
    I.blob(f"CliffMoss_{i}", [((x, y, 128), 38, (1.0, 1.0, 0.35)), ((x + 20, y + 10, 100), 24, (1.0, 1.0, 0.3))],
           2.4, Mt["plaster"], "#5d9a45", target_tris=2400)

# ---------------------------------------------------------------- finish + renders
far = I.finish("ISL_Wano.blend", far_target=30000, merge=True)
if "--no-render" not in ARGS:
    I.preview([("refmatch", (0, -560, 70), (0, 0, 125), 28),
               ("aerial", (-440, -600, 340), (0, -40, 70), 30),
               ("closeup", (-80, -210, 120), (0, 5, 140), 30),
               ("docks", (-95, -345, 34), (-25, -190, 8), 30)], preset="painterly", far_col=far)
