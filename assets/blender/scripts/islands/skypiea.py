"""
Stage 4 — Island 2 (route) SKYPIEA final (blockout approved 2026-11-20; height + tree scale kept).

    blender -b --factory-startup -P skypiea.py [-- --no-render]

Detail pass over skypiea_blockout.py:
  - terraces: limestone retaining walls + grass caps
  - whale-arch tree canopy: leaf-card lobes (shared M_ENV_Leaves, "round" cell) over a dark core
  - ruin cliffs: boolean-carved niches holding recessed facades (doors/windows); kit trees on top
  - mist FX spawns (extras.rp_fx = "mist") at every fall foot, resolved by the website particle layer
  - cloud sea: one mesh, M_ENV_Cloud two-tone COLOR_0, extras.rp_runtime_material = "cloud"
  - rainbow: extras.rp_runtime_material = "rainbow" (tools/viewer/env/rainbow.js)
  - houses: doors; merge static per material; far impostor (+ decimated cloud sea)
Bay / approach faces -Y.
"""
import os
import sys
import math
import bpy
import bmesh
from mathutils import Vector, Matrix, noise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
import rp_common as rp  # noqa: E402
import rp_roofs as rr  # noqa: E402
import rp_waterfall as wf  # noqa: E402
import rp_island as ri  # noqa: E402
import rp_foliage as fo  # noqa: E402

ARGS = rp.script_args()

rp.reset_scene()
I = ri.Island("Skypiea", seed=2)
Mt = I.mats
rng = I.rng

# ---------------------------------------------------------------- terraces (cx, cy, rx, ry, top, bottom)
TER = {
    "Base":   (0, 0, 235, 195, 130.0, 70.0),
    "T1":     (0, -10, 195, 150, 140.0, 125.0),
    "T2":     (0, 20, 150, 115, 152.0, 136.0),
    "T3":     (0, 45, 105, 82, 165.0, 148.0),
    "Summit": (0, 70, 62, 50, 178.0, 160.0),
}
TINTS = {"Base": "#f1ebdc", "T1": "#a9c48a", "T2": "#a3c085", "T3": "#8db577", "Summit": "#86ad70"}
MASON = I.masonry()          # ancient ashlar (reference: block-built ruins) — replaces the generic limestone grain
for k, (cx, cy, rx, ry, zt, zb) in TER.items():
    if k == "Base":          # island rim: ashlar walls, paved top (town ground)
        objs = [I.plateau(k, rx, ry, zt, zb, rough=0.1, seed=len(k) + 3, tint=TINTS[k], mat=MASON, tile=6.0)]
    else:                                                   # ashlar retaining wall + grass cap
        objs = [I.plateau(f"{k}Wall", rx, ry, zt, zb, rough=0.06, seed=len(k) + 3, tint="#efe8d6", mat=MASON, tile=5.0),
                I.plateau(f"{k}Grass", rx * 0.965, ry * 0.965, zt + 0.25, zt - 0.6, rough=0.06, seed=len(k) + 3, tint=TINTS[k],
                          mat=Mt["grass"], tile=4.0)]
    for o in objs:
        o.location = (cx, cy, 0); I.bake(o)
        if o.data.materials[0] == MASON:
            I.masonry_uv(o, (cx, cy), tile=20.0)          # courses ~2.9 m, horizontal all round


def inside(x, y, key, margin=0.85):
    cx, cy, rx, ry, _, _ = TER[key]
    return (abs(x - cx) / rx) ** 3 + (abs(y - cy) / ry) ** 3 <= margin


def ground(x, y, margin=0.85):
    """(terrace key, top z) of the highest terrace containing (x, y), or (None, None)."""
    for k in ("Summit", "T3", "T2", "T1", "Base"):
        if inside(x, y, k, margin):
            return k, TER[k][4]
    return None, None


# ---------------------------------------------------------------- floating underside (inverted rocky cone)
def underside(rx, ry, z_top, z_tip, segs=96, rings=12, seed=9):
    bm = bmesh.new()
    grid = []
    for j in range(rings + 1):
        t = j / rings
        z = z_top + (z_tip - z_top) * t
        s = 1.09 * (1 - t ** 1.6) + 0.02
        row = []
        for i in range(segs):
            a = i / segs * math.tau
            c, sn = math.cos(a), math.sin(a)
            r = 1.0 / ((abs(c) ** 3 + abs(sn) ** 3) ** (1 / 3))
            n1 = noise.noise(Vector((c * 2.5 + seed, sn * 2.5, t * 4)))
            r *= s * (1 + 0.14 * n1 * (0.3 + t))
            row.append(bm.verts.new((rx * c * r, ry * sn * r, z + 6 * noise.noise(Vector((c * 4, sn * 4, seed))))))
        grid.append(row)
    for j in range(rings):
        for i in range(segs):
            bm.faces.new((grid[j][i], grid[j + 1][i], grid[j + 1][(i + 1) % segs], grid[j][(i + 1) % segs]))
    tip = bm.verts.new((0, 0, z_tip - 8))
    for i in range(segs):
        bm.faces.new((grid[-1][i], tip, grid[-1][(i + 1) % segs]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    o = I.obj("Underside", bm, Mt["limestone"])
    rp.shade_smooth(o, 50)
    I.uv(o, 14.0)                                             # bigger grain: reads as rock mass, not sand
    # natural sedimentary strata (COLOR_0): wavy cream / ochre bands, darkening toward the cloud-hidden tip
    import rp_vcol
    pale, ochre, deep = rp_vcol._hex_lin("#f0e7d2"), rp_vcol._hex_lin("#b8a888"), rp_vcol._hex_lin("#8f8676")
    ca = o.data.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    for v in o.data.vertices:
        p = v.co
        wob = 4.0 * noise.noise(Vector((p.x * 0.012, p.y * 0.012, 3.1)))
        band = 0.5 + 0.5 * math.sin((p.z + wob) * 0.42) * (0.6 + 0.4 * noise.noise(Vector((p.x * 0.03, p.y * 0.03, p.z * 0.05))))
        c = [pale[k] + (ochre[k] - pale[k]) * band * 0.75 for k in range(3)]
        t = max(0.0, min(1.0, (z_top - p.z) / (z_top - z_tip)))
        c = [c[k] + (deep[k] - c[k]) * t * 0.7 for k in range(3)]
        ca.data[v.index].color = (*c, 1.0)
    o.data.color_attributes.active_color = ca
    I.ao(o, 20.0, None, keep=True)
    return o


underside(235, 195, 70.0, 0.0)

# ---------------------------------------------------------------- long stairway (flights between terraces)
STAIR_W = 12.0
flights = [("Base", "T1"), ("T1", "T2"), ("T2", "T3"), ("T3", "Summit")]
I.block("StairLanding0", STAIR_W, 36, 1.2, (0, -192, 129.0), "#e8e0cc", bevel=0.2)   # approach landing at the island lip
for fi, (lo, hi) in enumerate(flights):
    z0, z1 = TER[lo][4], TER[hi][4]
    edge = TER[hi][1] - TER[hi][3] * 0.97                 # front edge of the upper terrace
    n = int(round((z1 - z0) / 0.8))
    run = 1.5
    for i in range(n):
        top = z0 + (i + 1) * (z1 - z0) / n
        y = edge - (n - i) * run + 2.0
        I.block(f"Stair{fi}_{i:02d}", STAIR_W, run + 0.05, top - (z0 - 1.0), (0, y, z0 - 1.0), "#e8e0cc", bevel=0.08)
    for sx in (-1, 1):                                    # side walls
        I.block(f"StairWall{fi}{'L' if sx < 0 else 'R'}", 1.2, n * run, (z1 - z0) + 1.6, (sx * (STAIR_W / 2 + 0.6), edge - n * run / 2 + 2.0, z0 - 1.0),
                "#d8cfb8", bevel=0.2)

# ---------------------------------------------------------------- hillside town (6 variants, instanced)
ROOF = ("#8a5a3c", "#7a4e34", "#9a6644", "#6e4630")


def house_variant(i):
    w, d = rng.uniform(6, 9), rng.uniform(6, 8)
    h = rng.choice((7.0, 9.5, 12.0))
    parts = [rr.wall_box(I.n(f"HouseV{i}"), I.col, w, d, h, 0.0, rng.choice(("#f4f1ea", "#efe8da", "#e6dcc8", "#f2ede4")), bevel=0.15)]
    floors = int(h // 3.2)
    for f in range(floors):
        for k in range(max(1, int(w // 2.8))):
            u = (k - (max(1, int(w // 2.8)) - 1) / 2) * 2.6
            # bevel 0 → 12 tris (was 108): a 3 cm bevel on a 1 m window is invisible from the ship, ×230 houses
            win = rr.wall_box(I.n(f"HouseV{i}Win{f}{k}"), I.col, 1.0, 0.25, 1.4, 1.2 + f * 3.2, "#3b4660", mat="wood", bevel=0.0)
            win.location.x = u; win.location.y = -d / 2 - 0.05
            parts.append(win)
    door = rr.wall_box(I.n(f"HouseV{i}Door"), I.col, 1.5, 0.3, 2.5, 0.0, "#5a3a26", mat="wood", bevel=0.0)
    door.location.x = rng.uniform(-w * 0.2, w * 0.2); door.location.y = -d / 2 - 0.08
    parts.append(door)
    parts += list(rr.curved_roof(I.n(f"HouseV{i}Roof"), I.col, w, d, min(w, d) * 0.32, overhang=0.5, upturn=0.0, sag=1.0,
                                 color=ROOF[i % len(ROOF)], z0=h, trim_color="#5a3a26", rings=4, n_side=6, trim_res=0))   # 4-sided eave trim (web)
    for o in parts:
        I.bake(o)
    with bpy.context.temp_override(active_object=parts[0], selected_editable_objects=parts, selected_objects=parts):
        bpy.ops.object.join()
    v = parts[0]; v.name = v.data.name = I.n(f"HouseV{i}")
    I.ao(v, 4.0, None, samples=8, keep=True)
    return v, (w, d)


variants = [house_variant(i) for i in range(6)]
placed = {i: [] for i in range(6)}
occ = []
cnt = tries = 0
while cnt < 230 and tries < 230 * 50:
    tries += 1
    x, y = rng.uniform(-230, 230), rng.uniform(-195, 120)
    key, zt = ground(x, y)
    if key not in ("Base", "T1", "T2") or abs(x) < STAIR_W / 2 + 4:
        continue
    vi = rng.randrange(6); w, d = variants[vi][1]
    # stay off the terrace edges (houses sit on a flat top)
    hi = {"Base": "T1", "T1": "T2", "T2": "T3"}[key]
    if inside(x, y, hi, 1.06):
        continue
    if any(abs(x - ox) < (w + ow) / 2 + 0.8 and abs(y - oy) < (d + od) / 2 + 0.8 for ox, oy, ow, od in occ):
        continue
    occ.append((x, y, w, d))
    placed[vi].append(Matrix.Translation((x, y, zt)) @ Matrix.Rotation(rng.choice((0.0, 0.0, math.pi / 2, -math.pi / 2)), 4, "Z"))
    cnt += 1
for vi, (v, _) in enumerate(variants):
    I.instances(f"House{vi}", v, placed[vi])
rp.log(f"houses: {cnt}")

# ---------------------------------------------------------------- forest band (kit tree spawns) on T3 + summit ring
nt = 0
for _ in range(170):
    for _t in range(40):
        x, y = rng.uniform(-110, 110), rng.uniform(-40, 130)
        key, zt = ground(x, y, 0.9)
        if key not in ("T3", "Summit") or abs(x) < STAIR_W / 2 + 2 and y < 25:
            continue
        if (x - 0) ** 2 + (y - 70) ** 2 < 32 ** 2:          # clear the tree root
            continue
        if -12 < x < 72 and abs(y - 70) < 24:                 # clear the whale's tail crescent + fluke
            continue
        I.tree_spawn(nt, x, y, zt, rng.choice(("ENV_Tree_RoundCrown_A", "ENV_Tree_RoundCrown_B", "ENV_Tree_Broadleaf_B")),
                     rng.uniform(2.2, 3.2)); nt += 1
        break
rp.log(f"tree spawns: {nt}")

# ---------------------------------------------------------------- giant WHALE TREE on the summit
# Reference (images/Skypiea.jpeg, upright): the trunk IS the whale's body — a fat, smooth, pale blue-grey column
# rising into the crown (head up, eye + mouth line on the trunk). Its tail leaves the trunk foot to the right in a
# low CRESCENT and curls up to a raised fluke whose two lobes spread SIDEWAYS (a whale fluke is horizontal to the
# body; with the tail tip pointing up it faces the viewer as a V). No closed ring — that read as an "O", not a whale.
TB = Vector((0, 70, 178))
BM = Mt["plaster"]                                            # smooth skin: plaster kit × counter-shaded COLOR_0
import rp_vcol as _vc
SKIN_BACK, SKIN_BELLY, SKIN_DARK = _vc._hex_lin("#9fb3c0"), _vc._hex_lin("#e4ebee"), _vc._hex_lin("#6f8494")


def whale_skin(o, belly_up=False):
    """Counter-shading: darker blue-grey on top/outer surfaces, pale belly on the undersides + AO."""
    ca = o.data.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    for v in o.data.vertices:
        nz = v.normal.z
        t = max(0.0, min(1.0, 0.5 - nz * 0.65))              # 1 on undersides (belly), 0 on top
        c = [SKIN_BACK[k] + (SKIN_BELLY[k] - SKIN_BACK[k]) * t for k in range(3)]
        g = 0.5 + 0.5 * noise.noise(Vector((v.co.x * 0.08, v.co.y * 0.08, v.co.z * 0.03)))   # soft mottling
        c = [c[k] + (SKIN_DARK[k] - c[k]) * max(0.0, g - 0.62) * 0.9 for k in range(3)]
        ca.data[v.index].color = (*c, 1.0)
    o.data.color_attributes.active_color = ca
    I.ao(o, 10.0, None, samples=12, keep=True)
    return o


# body / trunk: fat at the foot, gently leaning, head up into the crown
# path + girth at scroll height (z_rel ~38) kept from the approved tree: the hanging parchment anchor
# (make_world.py skypiea parch=(-31, 50, 216.25)) stays 5–6 m in front of the bark. Only the foot is fatter.
trunk = I.tube("TreeTrunk", [tuple(TB + Vector(p)) for p in ((-26, 0, -8), (-32, 0, 22), (-30, 2, 50), (-14, 0, 78), (0, 0, 100))],
               16.0, BM, radii=[1.45, 1.02, 0.86, 0.75, 0.7], segs=20, res=8)
whale_skin(trunk)
# tail: low crescent from the trunk foot out to the right, curling up (tapering to the peduncle)
tail = I.tube("TreeTail", [tuple(TB + Vector(p)) for p in ((-18, 0, 9), (2, 0, 0), (22, 0, 3), (36, 0, 15), (41, 0, 28), (40, -1, 38))],
              13.0, BM, radii=[1.0, 0.8, 0.62, 0.48, 0.37, 0.3], segs=16, res=8)
whale_skin(tail)


def fluke(part, tip, scale=0.9, thick=3.2):
    """Whale fluke at an UP-pointing tail tip: two lobes spread sideways (±X) with upswept tips and a centre notch,
    in the XZ plane (facing the bay), extruded along Y, rounded."""
    # (u along the tail axis = up, v = sideways)
    outline = [(0, -2.5), (6, -8), (12, -15), (19, -22), (25, -27), (26, -21), (22, -12), (18, -4), (16.5, 0),
               (18, 4), (22, 12), (26, 21), (25, 27), (19, 22), (12, 15), (6, 8), (0, 2.5)]
    bm = bmesh.new()
    f = bm.faces.new([bm.verts.new((tip[0] + v * scale, tip[1] - thick / 2, tip[2] + u * scale)) for u, v in outline])
    ext = bmesh.ops.extrude_face_region(bm, geom=[f])
    bmesh.ops.translate(bm, vec=(0, thick, 0), verts=[e for e in ext["geom"] if isinstance(e, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    o = I.obj(part, bm, BM)
    bv = o.modifiers.new("Bevel", "BEVEL"); bv.width = 1.2; bv.segments = 2; bv.limit_method = "ANGLE"
    sub = o.modifiers.new("Sub", "SUBSURF"); sub.levels = 1
    rp.apply_all_modifiers(o)
    for p_ in o.data.polygons:
        p_.use_smooth = True
    I.uv(o, 2.0)
    return whale_skin(o)


fluke("TreeFluke", tuple(TB + Vector((40, -1, 36))))


def on_trunk(z_rel, ang, out=0.15):
    """Surface point + normal of the trunk at height z_rel (rel. TB), azimuth ang (0 = +X, −π/2 = front/bay)."""
    ax = -30 + 16 * max(0.0, (z_rel - 50) / 28)                   # trunk axis x at this height (path above)
    org = TB + Vector((ax + math.cos(ang) * 60, math.sin(ang) * 60, z_rel))
    ok, hit, nrm, _ = trunk.ray_cast(org, (TB + Vector((ax, 0, z_rel)) - org).normalized())
    return (hit + nrm * out, nrm) if ok else (None, None)


# one small eye on each SIDE of the body (whale eyes sit on the flanks) — no front "face"/smile: the reference
# reads as a whale through body + tail + fluke, and a frontal face turned it into a cartoon mascot
EYEM = rp.make_material("M_ISL_SkypieaWhaleEye", base=(0.03, 0.04, 0.06), roughness=0.25)
for sx in (-1, 1):
    pos, nrm = on_trunk(66, -math.pi / 2 + sx * 1.25, out=0.2)         # flanks, above the hanging scroll
    if pos is None:
        continue
    bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, radius=1.0, location=pos)
    eye = bpy.context.active_object; eye.name = eye.data.name = I.n(f"WhaleEye_{'L' if sx < 0 else 'R'}")
    rp.link_only(eye, I.col)
    eye.rotation_mode = "QUATERNION"; eye.rotation_quaternion = nrm.to_track_quat("Z", "Y")
    eye.scale = (1.1, 1.5, 0.5); I.bake(eye)
    eye.data.materials.append(EYEM); rp.shade_smooth(eye, 60); I.uv(eye, 1.0)
# crown limbs: the body splits into thick boughs spreading into the canopy (reference)
for i, (ex, ey, ez) in enumerate(((-44, -16, 132), (40, -20, 128), (-30, 30, 136), (34, 28, 134), (4, -36, 130))):
    b = I.tube(f"TreeBough_{i}", [tuple(TB + Vector(p)) for p in ((-6, 0, 86), ((ex - 6) * 0.45, ey * 0.45, 104), (ex, ey, ez))],
               9.0, BM, radii=[1.0, 0.6, 0.3], segs=10, res=5)
    whale_skin(b)
for i in range(6):                                            # buttress roots
    a = i / 6 * math.tau + 0.3
    d = Vector((math.cos(a), math.sin(a), 0))
    s = TB + Vector((-26, 0, 0))
    I.tube(f"TreeRoot_{i}", [tuple(s + Vector((0, 0, 14))), tuple(s + d * 16 + Vector((0, 0, 3))), tuple(s + d * 28 - Vector((0, 0, 3)))],
           5.0, BM, radii=[1.0, 0.7, 0.35], segs=10)
    whale_skin(bpy.data.objects[I.n(f"TreeRoot_{i}")])
# huge dense rounded canopy (lobes)
CC = TB + Vector((0, 0, 125))
lobes = [(CC, 70.0, (1.4, 1.15, 0.8))]
for i in range(16):
    a = i / 16 * math.tau
    rr_ = rng.uniform(70, 92)
    lobes.append((CC + Vector((math.cos(a) * rr_, math.sin(a) * rr_ * 0.8, rng.uniform(-14, 18))), rng.uniform(30, 42), None))
for i in range(8):
    a = i / 8 * math.tau + 0.2
    lobes.append((CC + Vector((math.cos(a) * 40, math.sin(a) * 34, rng.uniform(34, 52))), rng.uniform(30, 38), None))
I.blob("TreeCanopyCore", [(c, r * 0.88, sz) for c, r, sz in lobes], 4.0, Mt["plaster"], "#2c6a35", target_tris=9000)
for j, (c, r, sz) in enumerate(lobes):                       # leaf-card shell, one dome per lobe
    rad = r * (1.3 if sz else 1.0)
    fo.pad(I.col, I.n(f"TreeCanopy_{j:02d}"), tuple(c), radius=rad, cell="round", cards=int(rad * (5 if sz else 6)),
           flat=0.62 if sz else 0.8, seed=200 + j, shade_min=0.5)

def mist(part, loc, radius):
    """FX spawn: website particle layer emits mist sprites here (extras rp_fx / rp_fx_radius)."""
    e = bpy.data.objects.new(I.n(f"FX_{part}"), None); I.col.objects.link(e)
    e.location = loc; e["rp_fx"] = "mist"; e["rp_fx_radius"] = float(radius)
    return e


# ---------------------------------------------------------------- ruin cliffs with carved openings + falls
RUINS = [(-310, 50, 48, 270), (-250, -150, 36, 190), (300, 115, 46, 245), (335, -75, 40, 205)]
for i, (x, y, r, h) in enumerate(RUINS):
    I.rock_spire(f"Ruin_{i}", r, h, (x, y, -4), 60 + i, tint="#f3ecdc", mat=MASON, taper=0.1, flute=0.0, segs=5, rings=14)
    I.blob(f"RuinMoss_{i}", [((x, y, h - 4), r * 0.85, (1.0, 1.0, 0.18)), ((x + r * 0.4, y - r * 0.3, h - 14), r * 0.4, (1.0, 1.0, 0.5))],
           2.0, Mt["plaster"], "#7fb36a", target_tris=1500)
    ruin = bpy.data.objects[I.n(f"Ruin_{i}")]
    sub = ruin.modifiers.new("Dense", "SUBSURF"); sub.subdivision_type = "SIMPLE"; sub.levels = 2
    rp.apply_all_modifiers(ruin)
    to_c = Vector((-x, -y, 0)).normalized()                  # carve niches + facades on the side facing the island
    cutters = []
    for k in range(6):
        zz = rng.uniform(h * 0.22, h * 0.82)
        th = rng.uniform(-0.55, 0.55)
        d = Vector((to_c.x * math.cos(th) - to_c.y * math.sin(th), to_c.x * math.sin(th) + to_c.y * math.cos(th), 0))
        ok, hit, nrm, _ = ruin.ray_cast(Vector((x, y, zz + 1)) + d * (r * 3), -d)
        if not ok:
            continue
        d = Vector((nrm.x, nrm.y, 0)).normalized()          # face the actual cliff surface
        fw, fh = rng.uniform(14, 22), rng.uniform(16, 24)
        rot = Matrix.Rotation(math.atan2(d.y, d.x) + math.pi / 2, 4, "Z")      # local -Y -> d (outward)
        cut = I.block(f"RuinCut_{i}{k}", fw, 9, fh, (0, 0, 0), "#55524c", bevel=0.05)
        I.bake(cut); cut.matrix_world = Matrix.Translation((hit.x, hit.y, zz)) @ rot @ Matrix.Translation((0, 2.5, 0)); I.bake(cut)
        cut.data.materials[0] = MASON                       # carved faces stay one material (one draw after merge)
        cutters.append(cut)
        fac = I.block(f"RuinFacade_{i}{k}", fw - 2.4, 4, fh - 2.0, (0, 0, 0), "#efe6cf", bevel=0.4); I.bake(fac)
        door = I.block(f"RuinDoor_{i}{k}", fw * 0.26, 1.0, fh * 0.42, (0, -2.2, 0), "#3e3d45", mat="wood", bevel=0.15); I.bake(door)
        bits = [fac, door]
        for wx in (-fw * 0.3, fw * 0.3):
            for wz in (0.45, 0.72):
                wn = I.block(f"RuinWin_{i}{k}{'L' if wx < 0 else 'R'}{int(wz * 100)}", 2.2, 1.0, 3.0, (wx, -2.2, fh * wz), "#3e3d45", mat="wood", bevel=0.08)
                I.bake(wn); bits.append(wn)
        cornice = I.block(f"RuinCornice_{i}{k}", fw - 1.6, 4.8, 1.0, (0, 0, fh - 2.6), "#f6efdc", bevel=0.3); I.bake(cornice); bits.append(cornice)
        m = Matrix.Translation((hit.x, hit.y, zz)) @ rot @ Matrix.Translation((0, 4.0, 0))   # recessed ~2 m into the niche
        for o in bits:
            o.matrix_world = m @ o.matrix_world; I.bake(o)
    if cutters:
        with bpy.context.temp_override(active_object=cutters[0], selected_editable_objects=cutters, selected_objects=cutters):
            bpy.ops.object.join()
        before = ruin.data.copy()
        b = ruin.modifiers.new("Carve", "BOOLEAN"); b.operation = "DIFFERENCE"; b.solver = "EXACT"; b.object = cutters[0]
        b.use_hole_tolerant = True
        rp.apply_all_modifiers(ruin)
        if len(ruin.data.polygons) < len(before.polygons) * 0.8:     # boolean failed -> keep the uncarved cliff
            rp.log(f"WARNING Ruin_{i}: boolean lost geometry ({len(before.polygons)} -> {len(ruin.data.polygons)}), skipped")
            old = ruin.data; ruin.data = before; bpy.data.meshes.remove(old)
        else:
            bpy.data.meshes.remove(before)
        bpy.data.objects.remove(cutters[0])
        I.ao(ruin, 9.0, "#f3ecdc", samples=12)
    I.masonry_uv(ruin, (x, y), tile=40.0)                    # big ashlar courses (~5.7 m, reference scale), horizontal
    for t in range(3):                                       # trees on the ruin top
        a = rng.uniform(0, math.tau)
        I.tree_spawn(len(I.spawns), x + math.cos(a) * r * 0.45, y + math.sin(a) * r * 0.45, h - 1.0, "ENV_Tree_RoundCrown_B", rng.uniform(2.6, 3.4))
    if i in (0, 2, 3):
        p = Vector((x, y, 0)) + to_c * (r * 0.75)
        wf.ribbon(I.n(f"RuinFall_{i}"), I.col, path=[(p.x, p.y, h - 6), (p.x + to_c.x * 5, p.y + to_c.y * 5, h - 16),
                                                     (p.x + to_c.x * 9, p.y + to_c.y * 9, h * 0.5), (p.x + to_c.x * 11, p.y + to_c.y * 11, 30)],
                  w_top=7.0, w_bottom=12.0, facing=tuple(to_c))
        mist(f"Mist_Ruin{i}", (p.x + to_c.x * 11, p.y + to_c.y * 11, 34), 22)

# island-edge falls dropping through the cloud sea
for i, ang in enumerate((215, 325, 95)):
    a = math.radians(ang)
    c, s = math.cos(a), math.sin(a)
    r = 0.97 / ((abs(c) ** 3 + abs(s) ** 3) ** (1 / 3))
    x, y = 235 * c * r, 195 * s * r
    out = Vector((c, s, 0)).normalized()
    wf.ribbon(I.n(f"EdgeFall_{i}"), I.col, path=[(x, y, 130.5), (x + out.x * 8, y + out.y * 8, 124), (x + out.x * 24, y + out.y * 24, 80),
                                                 (x + out.x * 32, y + out.y * 32, 20)], w_top=9.0, w_bottom=16.0, facing=tuple(out))
    mist(f"Mist_Edge{i}", (x + out.x * 32, y + out.y * 32, 30), 26)

# ---------------------------------------------------------------- cloud sea: one mesh, two-tone COLOR_0, runtime cloud shader
clouds = []
for i in range(14):
    a0 = i / 14 * math.tau
    els = []
    for k in range(11):
        a = a0 + rng.uniform(-0.28, 0.28)
        rad = rng.uniform(170, 480)
        els.append(((math.cos(a) * rad, math.sin(a) * rad * 0.9, rng.uniform(26, 50)), rng.uniform(55, 90), (1.0, 1.0, rng.uniform(0.33, 0.48))))
    clouds.append(I.blob(f"CloudSea_{i}", els, 6.0, Mt["plaster"], "#ffffff", target_tris=3200))
clouds.append(I.blob("CloudUnder", [((math.cos(a) * 140, math.sin(a) * 120, 45), 70, (1.0, 1.0, 0.45)) for a in (k / 6 * math.tau for k in range(6))],
                     6.0, Mt["plaster"], "#ffffff", target_tris=3600))
with bpy.context.temp_override(active_object=clouds[0], selected_editable_objects=clouds, selected_objects=clouds):
    bpy.ops.object.join()
cs = clouds[0]; cs.name = cs.data.name = I.n("CloudSea")
cm = bpy.data.materials.get("M_ENV_Cloud") or rp.make_material("M_ENV_Cloud", base=(1, 1, 1), roughness=1.0)
if not any(n.type == "VERTEX_COLOR" for n in cm.node_tree.nodes):
    vc = cm.node_tree.nodes.new("ShaderNodeVertexColor"); vc.layer_name = "Col"
    bs = cm.node_tree.nodes["Principled BSDF"]
    cm.node_tree.links.new(vc.outputs["Color"], bs.inputs["Base Color"]); bs.inputs["Specular IOR Level"].default_value = 0.0
cs.data.materials.clear(); cs.data.materials.append(cm)
UNDER, CROWN = (0.62, 0.70, 0.82), (1.0, 1.0, 1.0)            # same two-tone as the cloud kit (make_clouds.py)
me = cs.data
if "Col" in me.color_attributes:
    me.color_attributes.remove(me.color_attributes["Col"])
ca = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
for v in me.vertices:
    hgt = v.co.z / 80.0
    t = min(1.0, max(0.0, 0.15 + hgt * 0.75 + max(0.0, v.normal.z) * 0.25)); t = t * t * (3 - 2 * t)
    ca.data[v.index].color = (*[UNDER[c] + (CROWN[c] - UNDER[c]) * t for c in range(3)], 1.0)
me.color_attributes.active_color = ca
cs["rp_runtime_material"] = "cloud"

# ---------------------------------------------------------------- rainbow (arc mesh, runtime additive shader)
def rainbow(part, center, radius, width, segs=72):
    cols = ("#ff5a5a", "#ffa34d", "#ffe45c", "#6fdc6f", "#5cb8ff", "#6f6fff", "#c07aff")
    bm = bmesh.new()
    colc = bm.loops.layers.float_color.new("Col")
    uvl = bm.loops.layers.uv.new("UVMap")
    bands = len(cols)
    rows = []
    for b in range(bands + 1):
        rr_ = radius + width / 2 - width * b / bands
        rows.append([bm.verts.new(Vector(center) + Vector((math.cos(math.pi * k / segs) * rr_, 0, math.sin(math.pi * k / segs) * rr_)))
                     for k in range(segs + 1)])
    for b in range(bands):
        c = rp_hex(cols[b])
        for k in range(segs):
            f = bm.faces.new((rows[b][k], rows[b][k + 1], rows[b + 1][k + 1], rows[b + 1][k]))
            for lp, (uu, vv) in zip(f.loops, ((k, b), (k + 1, b), (k + 1, b + 1), (k, b + 1))):
                lp[colc] = (*c, 1.0); lp[uvl].uv = (uu / segs, vv / bands)
    m = rp.make_material("M_ISL_SkypieaRainbow", base=(1, 1, 1), roughness=1.0, double_sided=True)
    nt = m.node_tree; bsdf = nt.nodes["Principled BSDF"]
    vc = nt.nodes.new("ShaderNodeVertexColor"); vc.layer_name = "Col"
    nt.links.new(vc.outputs["Color"], bsdf.inputs["Base Color"]); nt.links.new(vc.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.8; bsdf.inputs["Alpha"].default_value = 0.55
    try:
        m.surface_render_method = "BLENDED"
    except AttributeError:
        pass
    o = I.obj(part, bm, m)
    rp.set_color_attr(o, "Col")                               # else glTF COLOR_0 = white, bands in COLOR_1
    o["rp_runtime_material"] = "rainbow"
    return o


def rp_hex(h):
    import rp_vcol
    return rp_vcol._hex_lin(h)


rainbow("Rainbow", (0, 150, 20), 345, 26)

# ---------------------------------------------------------------- finish (merge, report) + far impostor with a light cloud sea
I.finish("ISL_Skypiea.blend", far_target=0, merge=True)
far = I.far_impostor(30000)
fc = cs.copy(); fc.data = cs.data.copy(); far.objects.link(fc)
fc.name = fc.data.name = I.n("Far_CloudSea")
dec = fc.modifiers.new("Dec", "DECIMATE"); dec.ratio = 0.12; rp.apply_all_modifiers(fc)
fc["rp_allow_nonmanifold"] = True
rp.log(f"far cloud sea: {rp.tri_count(fc):,} tris")
rp.save_blend(os.path.join(rp.SOURCE_DIR, "islands", "ISL_Skypiea.blend"))
if "--no-render" not in ARGS:
    I.preview([("refmatch", (0, -360, 225), (0, 60, 245), 24), ("aerial", (-560, -700, 430), (0, 0, 160), 30),
               ("tree", (-150, -120, 230), (0, 70, 250), 30), ("ruins", (-140, -60, 190), (-300, 45, 165), 32)],
              preset="haze", far_col=far)
