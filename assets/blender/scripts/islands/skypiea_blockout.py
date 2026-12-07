"""
Stage 4 — Island 2 (route) SKYPIEA blockout: silhouette, proportions, layout vs Skypiea.jpeg (read upright).

    blender -b --factory-startup -P skypiea_blockout.py

Floating limestone island on a cloud sea (plan §1C assumption: top ~130–180 m above the ocean, falls
drop through the clouds). Terraced hillside town (white walls / brown roofs) with a long stairway up to
a forest band and the giant WHALE-ARCH TREE (trunk → ring arch with a hole → whale-tail fluke) under a
huge rounded canopy. Pale ruin cliffs with carved openings + waterfalls flank it; a rainbow arcs over.
Bay / approach faces −Y.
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
TINTS = {"Base": "#ece4d0", "T1": "#a9c48a", "T2": "#a3c085", "T3": "#8db577", "Summit": "#86ad70"}
for k, (cx, cy, rx, ry, zt, zb) in TER.items():
    o = I.plateau(k, rx, ry, zt, zb, rough=0.06 if k != "Base" else 0.1, seed=len(k) + 3, tint=TINTS[k],
                  mat=Mt["limestone"] if k == "Base" else Mt["grass"], tile=6.0 if k == "Base" else 4.0)
    o.location = (cx, cy, 0); I.bake(o)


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
    I.uv(o, 6.0); I.ao(o, 20.0, "#e2d8bf")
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
            win = rr.wall_box(I.n(f"HouseV{i}Win{f}{k}"), I.col, 1.0, 0.25, 1.4, 1.2 + f * 3.2, "#3b4660", mat="wood", bevel=0.03)
            win.location.x = u; win.location.y = -d / 2 - 0.05
            parts.append(win)
    parts += list(rr.curved_roof(I.n(f"HouseV{i}Roof"), I.col, w, d, min(w, d) * 0.32, overhang=0.5, upturn=0.0, sag=1.0,
                                 color=ROOF[i % len(ROOF)], z0=h, trim_color="#5a3a26", rings=4, n_side=6))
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
        I.tree_spawn(nt, x, y, zt, rng.choice(("ENV_Tree_RoundCrown_A", "ENV_Tree_RoundCrown_B", "ENV_Tree_Broadleaf_B")),
                     rng.uniform(2.2, 3.2)); nt += 1
        break
rp.log(f"tree spawns: {nt}")

# ---------------------------------------------------------------- giant whale-arch tree on the summit
TB = Vector((0, 70, 178))
BARK = "#c3cbcc"                                              # pale smooth whale-grey bark (reference)
BM = Mt["plaster"]
I.tube("TreeTrunk", [tuple(TB + Vector(p)) for p in ((-26, 0, -4), (-32, 0, 22), (-30, 2, 50), (-14, 0, 78), (0, 0, 100))],
       16.0, BM, color=BARK, radii=[1.25, 1.0, 0.85, 0.75, 0.7], segs=16)
# ring arch: from the low trunk, sweeping right and back up into the crown → round hole
I.tube("TreeArch", [tuple(TB + Vector(p)) for p in ((-24, 0, 12), (0, 0, 4), (30, 0, 14), (46, 0, 42), (36, 0, 72), (10, 0, 92))],
       9.0, BM, color=BARK, radii=[1.0, 0.85, 0.8, 0.8, 0.85, 0.9], segs=14)
# whale-tail limb + fluke hanging off the right of the arch
I.tube("TreeTail", [tuple(TB + Vector(p)) for p in ((34, 0, 30), (54, 0, 28), (70, 0, 22), (80, 0, 16))],
       6.0, BM, color=BARK, radii=[1.0, 0.75, 0.55, 0.45], segs=12)
def fluke(part, tip, scale=1.25, thick=4.0):
    """Whale-tail fluke: symmetric two-lobe outline in XZ, extruded along Y, bevelled."""
    outline = [(0, -2), (9, -7), (18, -15), (26, -24), (27, -15), (21, -6), (17, 0), (21, 6), (27, 15), (26, 24), (18, 15), (9, 7), (0, 2)]
    bm = bmesh.new()
    f = bm.faces.new([bm.verts.new((tip[0] + u * scale, tip[1] - thick / 2, tip[2] + v * scale)) for u, v in outline])
    ext = bmesh.ops.extrude_face_region(bm, geom=[f])
    bmesh.ops.translate(bm, vec=(0, thick, 0), verts=[e for e in ext["geom"] if isinstance(e, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    o = I.obj(part, bm, BM)
    bv = o.modifiers.new("Bevel", "BEVEL"); bv.width = 1.4; bv.segments = 3; bv.limit_method = "ANGLE"
    sub = o.modifiers.new("Sub", "SUBSURF"); sub.levels = 2
    rp.apply_all_modifiers(o)
    for p_ in o.data.polygons:
        p_.use_smooth = True
    I.uv(o, 2.0); rr.fill_color(o, BARK)
    return o


fluke("TreeFluke", tuple(TB + Vector((78, 0, 17))))
for i in range(6):                                            # buttress roots
    a = i / 6 * math.tau + 0.3
    d = Vector((math.cos(a), math.sin(a), 0))
    s = TB + Vector((-26, 0, 0))
    I.tube(f"TreeRoot_{i}", [tuple(s + Vector((0, 0, 14))), tuple(s + d * 16 + Vector((0, 0, 3))), tuple(s + d * 28 - Vector((0, 0, 3)))],
           5.0, BM, color=BARK, radii=[1.0, 0.7, 0.35], segs=10)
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
I.blob("TreeCanopy", lobes, 4.0, Mt["plaster"], "#3f9a4a", target_tris=14000)

# ---------------------------------------------------------------- ruin cliffs with carved openings + falls
RUINS = [(-310, 50, 48, 270), (-250, -150, 36, 190), (300, 115, 46, 245), (335, -75, 40, 205)]
for i, (x, y, r, h) in enumerate(RUINS):
    I.rock_spire(f"Ruin_{i}", r, h, (x, y, -4), 60 + i, tint="#ece3cc", mat=Mt["limestone"], taper=0.1, flute=0.0, segs=5, rings=14)
    I.blob(f"RuinMoss_{i}", [((x, y, h - 4), r * 0.85, (1.0, 1.0, 0.18)), ((x + r * 0.4, y - r * 0.3, h - 14), r * 0.4, (1.0, 1.0, 0.5))],
           2.0, Mt["plaster"], "#7fb36a", target_tris=1500)
    to_c = Vector((-x, -y, 0)).normalized()                  # carve facades on the side facing the island
    ang = math.atan2(to_c.y, to_c.x) - math.pi / 2 * 3
    for k in range(5):
        zz = rng.uniform(h * 0.3, h * 0.85)
        off = rng.uniform(-r * 0.4, r * 0.4)
        side = Vector((-to_c.y, to_c.x, 0))
        p = Vector((x, y, 0)) + to_c * (r * 0.78) + side * off
        fw, fh = rng.uniform(14, 24), rng.uniform(16, 26)
        fac = I.block(f"RuinFacade_{i}{k}", fw, 5, fh, (0, 0, 0), "#efe6cf", bevel=0.6)
        I.bake(fac)
        door = I.block(f"RuinDoor_{i}{k}", fw * 0.3, 1.2, fh * 0.5, (0, -2.6, 0), "#4a4a52", mat="wood", bevel=0.2)
        I.bake(door)
        wins = []
        for wx in (-fw * 0.32, fw * 0.32):
            wn = I.block(f"RuinWin_{i}{k}{'L' if wx < 0 else 'R'}", 2.4, 1.2, 3.2, (wx, -2.6, fh * 0.6), "#4a4a52", mat="wood", bevel=0.1)
            I.bake(wn); wins.append(wn)
        m = Matrix.Translation((p.x, p.y, zz)) @ Matrix.Rotation(math.atan2(to_c.y, to_c.x) + math.pi / 2, 4, "Z")
        for o in [fac, door, *wins]:
            o.matrix_world = m @ o.matrix_world; I.bake(o)
    if i in (0, 2, 3):
        p = Vector((x, y, 0)) + to_c * (r * 0.75)
        wf.ribbon(I.n(f"RuinFall_{i}"), I.col, path=[(p.x, p.y, h - 6), (p.x + to_c.x * 5, p.y + to_c.y * 5, h - 16),
                                                     (p.x + to_c.x * 9, p.y + to_c.y * 9, h * 0.5), (p.x + to_c.x * 11, p.y + to_c.y * 11, 30)],
                  w_top=7.0, w_bottom=12.0, facing=tuple(to_c))

# island-edge falls dropping through the cloud sea
for i, ang in enumerate((215, 325, 95)):
    a = math.radians(ang)
    c, s = math.cos(a), math.sin(a)
    r = 0.97 / ((abs(c) ** 3 + abs(s) ** 3) ** (1 / 3))
    x, y = 235 * c * r, 195 * s * r
    out = Vector((c, s, 0)).normalized()
    wf.ribbon(I.n(f"EdgeFall_{i}"), I.col, path=[(x, y, 130.5), (x + out.x * 8, y + out.y * 8, 124), (x + out.x * 24, y + out.y * 24, 80),
                                                 (x + out.x * 32, y + out.y * 32, 20)], w_top=9.0, w_bottom=16.0, facing=tuple(out))

# ---------------------------------------------------------------- cloud sea (blockout: soft white blobs)
for i in range(14):
    a0 = i / 14 * math.tau
    els = []
    for k in range(11):
        a = a0 + rng.uniform(-0.28, 0.28)
        rad = rng.uniform(170, 480)
        els.append(((math.cos(a) * rad, math.sin(a) * rad * 0.9, rng.uniform(26, 50)), rng.uniform(55, 90), (1.0, 1.0, rng.uniform(0.33, 0.48))))
    I.blob(f"CloudSea_{i}", els, 7.0, Mt["plaster"], "#f4f7ff", target_tris=3500)
I.blob("CloudUnder", [((math.cos(a) * 140, math.sin(a) * 120, 45), 70, (1.0, 1.0, 0.45)) for a in (k / 6 * math.tau for k in range(6))],
       7.0, Mt["plaster"], "#eef2fb", target_tris=4000)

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
    o["rp_runtime_material"] = "rainbow"
    return o


def rp_hex(h):
    import rp_vcol
    return rp_vcol._hex_lin(h)


rainbow("Rainbow", (0, 150, 20), 345, 26)

# ---------------------------------------------------------------- finish + renders
I.finish("ISL_Skypiea_Blockout.blend", far_target=0, merge=False)
I.preview([("refmatch", (0, -360, 225), (0, 60, 245), 24), ("aerial", (-560, -700, 430), (0, 0, 160), 30),
           ("tree", (-150, -120, 230), (0, 70, 250), 30)], preset="haze")
