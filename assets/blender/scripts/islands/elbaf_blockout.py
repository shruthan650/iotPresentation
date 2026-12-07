"""
Stage 4 — Island 5 (route) ELBAF blockout: silhouette, proportions, layout vs Elbaf.jpeg (read upright).

    blender -b --factory-startup -P elbaf_blockout.py

Plan §1F/§3.5: island Ø ~900 m ringed by jagged, tilted, terraced strata mountains (red-brown/ochre)
around green valleys; a ~600 m braided WORLD TREE at the centre (≈14 root strands spiralling up, teal glowing
crevices between them, dark blue-green canopy filling the sky); white giant spires on the shore; a volcano
with lava at the edge; a distant archipelago ring with turquoise shallows; two moons in the twilight sky.
Bay / approach (gap in the mountain ring) faces −Y.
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
import rp_vcol  # noqa: E402

rp.reset_scene()
I = ri.Island("Elbaf", seed=5)
Mt = I.mats
rng = I.rng


def emissive(name, hex_color, strength, base=None):
    m = bpy.data.materials.get(name)
    if m:
        return m
    c = rp_vcol._hex_lin(hex_color)
    m = rp.make_material(name, base=base or c, roughness=0.6)
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Emission Color"].default_value = (*c, 1.0); b.inputs["Emission Strength"].default_value = strength
    return m


GLOW = emissive("M_ISL_ElbafGlow", "#38e6d2", 4.0)
LAVA = emissive("M_ISL_ElbafLava", "#ff5a1e", 6.0)

# ---------------------------------------------------------------- island base + inner valley
I.plateau("Base", 460, 430, 12, -12, p=2.2, rough=0.14, seed=5, tint="#7f8f5a", mat=Mt["mossy"], tile=8.0)
I.plateau("Valley", 330, 310, 22, 6, p=2.2, rough=0.1, seed=6, tint="#79a85a", mat=Mt["grass"], tile=6.0)
I.plateau("Beach", 478, 448, 3, -12, p=2.2, rough=0.14, seed=5, tint="#e8d3a2", mat=Mt["sand"], tile=6.0)


def ring_r(a, rx=330, ry=310, p=2.2):
    c, s = math.cos(a), math.sin(a)
    return 1.0 / ((abs(c) ** p + abs(s) ** p) ** (1 / p)), c, s


# ---------------------------------------------------------------- ring of jagged, tilted strata mountains
STRATA = ("#9a4a2e", "#c98a4a", "#7a3a26", "#b8693a", "#d9a65e")


def strata_peak(part, center, radius, height, layers, tilt, seed, cap=True, tangent=None, aspect=1.0):
    """Stack of noisy, shrinking, tilted prisms (terraced strata). tilt: horizontal shift per layer (vector)."""
    lrng = __import__("random").Random(seed)
    objs = []
    z = center[2]
    lh = height / layers
    for L in range(layers):
        t = L / layers
        r = radius * (1 - 0.72 * t ** 1.3)
        off = Vector((center[0], center[1], 0)) + tilt * L
        n = 11
        bm = bmesh.new()
        bot, top = [], []
        for i in range(n):
            a = i / n * math.tau + lrng.uniform(-0.15, 0.15)
            rr_ = r * (1 + 0.28 * noise.noise(Vector((math.cos(a) * 2 + seed, math.sin(a) * 2, L * 0.6))))
            q = Vector((math.cos(a) * rr_, math.sin(a) * rr_, 0))
            if tangent is not None:                                         # stretch along the ring
                q = q + tangent * q.dot(tangent) * (aspect - 1.0)
            p = off + q
            jag = lrng.uniform(-0.25, 0.35) * lh                           # jagged, tilted layer tops
            bot.append(bm.verts.new((p.x, p.y, z - 0.6)))
            top.append(bm.verts.new((p.x * 0.995 + off.x * 0.005, p.y * 0.995 + off.y * 0.005, z + lh + jag + (p - off).dot(tilt.normalized() if tilt.length else Vector()) * 0.55)))
        bm.faces.new(top); bm.faces.new(list(reversed(bot)))
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((bot[i], bot[j], top[j], top[i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        o = I.obj(f"{part}_L{L}", bm, Mt["limestone"])
        I.uv(o, 10.0)
        I.ao(o, 10.0, STRATA[(L + seed) % len(STRATA)], samples=6)
        objs.append(o)
        z += lh * 0.92
    if cap:
        top_c = Vector((center[0], center[1], z)) + tilt * layers
        objs.append(I.blob(f"{part}_Moss", [(tuple(top_c), radius * 0.28, (1.0, 1.0, 0.35))], 4.0, Mt["plaster"], "#5f8f3e", target_tris=600))
    return objs


peaks = []
k = 0
a = -math.pi / 2 + 0.42                                       # start right of the bay gap (−Y)
while a < -math.pi / 2 + math.tau - 0.42:
    rn, c, s = ring_r(a)
    dist = rng.uniform(340, 400)
    cx, cy = c * rn * dist, s * rn * dist
    out = Vector((c, s, 0)).normalized()
    h = rng.uniform(90, 200) * (0.75 if abs(math.sin(a) + 1) < 0.5 else 1.0)
    rad = rng.uniform(60, 90)
    tan = Vector((-s, c, 0)).normalized()
    nl = rng.randint(5, 7)
    tilt = out * rng.uniform(8.0, 14.0) + tan * rng.uniform(-3, 3)    # lean outward like the reference
    strata_peak(f"Peak_{k:02d}", (cx, cy, 10.0), rad, h, nl, tilt, seed=k + 10, cap=rng.random() < 0.6, tangent=tan,
                aspect=rng.uniform(1.4, 1.9))
    peaks.append((cx, cy, rad, h, out))
    k += 1
    a += rng.uniform(0.24, 0.34)
rp.log(f"ring peaks: {k}")

# waterfalls from the ring into the valley
for i in (2, 6, 11, 15, 19):
    if i >= len(peaks):
        continue
    cx, cy, rad, h, out = peaks[i]
    inn = -out
    p0 = Vector((cx, cy, 0)) + inn * rad * 0.45
    wf.ribbon(I.n(f"RingFall_{i}"), I.col, path=[(p0.x, p0.y, h * 0.7), (p0.x + inn.x * 8, p0.y + inn.y * 8, h * 0.62),
                                                 (p0.x + inn.x * 22, p0.y + inn.y * 22, h * 0.35), (p0.x + inn.x * 30, p0.y + inn.y * 30, 22.5)],
              w_top=6.0, w_bottom=11.0, facing=tuple(inn))
    wf.pool(I.n(f"RingPool_{i}"), I.col, center=(p0.x + inn.x * 30, p0.y + inn.y * 30, 22.3), radius=12)

# ---------------------------------------------------------------- forest in the valleys (kit spawns)
nt = 0
for _ in range(260):
    for _t in range(30):
        x, y = rng.uniform(-300, 300), rng.uniform(-290, 290)
        rn, c, s = ring_r(math.atan2(y, x))
        d = math.hypot(x, y)
        if d > rn * 300 or d < 190:                           # valley ring between the tree roots and the mountains
            continue
        I.tree_spawn(nt, x, y, 22.0, rng.choice(("ENV_Tree_Pine_A", "ENV_Tree_RoundCrown_A", "ENV_Tree_Broadleaf_A", "ENV_Tree_Broadleaf_C")),
                     rng.uniform(3.0, 4.5)); nt += 1
        break
rp.log(f"tree spawns: {nt}")

# ---------------------------------------------------------------- the WORLD TREE (braided strands + glowing core + canopy)
TOP = 450.0
BARK = ("#b5652f", "#c97a3a", "#a0552a", "#d08a48")
I.tube("WorldCore", [(0, 0, -5), (0, 0, 150), (0, 0, 320), (0, 0, TOP + 20)], 70.0, GLOW, radii=[1.0, 0.85, 0.72, 0.6], segs=16)
NS = 9                                                       # 9 ropes, each braided from 2 sub-strands; gaps show the glow
for k in range(NS):
    a0 = k / NS * math.tau
    centre, rad_s = [], []
    for j in range(16):
        t = j / 15
        rad = 112 * (1 - 0.4 * t) + 150 * max(0.0, 0.14 - t) / 0.14      # root flare at the base
        ang = a0 + t * 1.25 * math.tau
        centre.append(Vector((math.cos(ang) * rad, math.sin(ang) * rad, -6 + t * (TOP + 6))))
        rad_s.append(1.0 - 0.3 * t)
    # splay out + up into the crown
    last = centre[-1]; outv = Vector((last.x, last.y, 0)).normalized()
    centre += [last + outv * 70 + Vector((0, 0, 60)), last + outv * 170 + Vector((0, 0, 115)), last + outv * 260 + Vector((0, 0, 140))]
    rad_s += [0.62, 0.45, 0.3]
    for sub in range(2):
        pts = []
        for j, c in enumerate(centre):
            nxt = centre[min(j + 1, len(centre) - 1)]; prv = centre[max(j - 1, 0)]
            tang = (nxt - prv).normalized()
            a_ = tang.orthogonal().normalized(); b_ = tang.cross(a_)
            ph = sub * math.pi + j * 0.9
            pts.append(tuple(c + (a_ * math.cos(ph) + b_ * math.sin(ph)) * 13 * rad_s[j]))
        I.tube(f"Strand_{k}{sub}", pts, 15.0, Mt["bark"], color=BARK[(k + sub) % 4], radii=rad_s, segs=12, res=8)
for k in range(12):                                          # surface roots snaking out over the valley
    a = k / 12 * math.tau + 0.2
    d = Vector((math.cos(a), math.sin(a), 0))
    s0 = d * 220
    I.tube(f"Root_{k}", [tuple(s0 + Vector((0, 0, 16))), tuple(d * 265 + Vector((-d.y, d.x, 0)) * 22 + Vector((0, 0, 22))),
                         tuple(d * 310 + Vector((0, 0, 20)))], 11.0, Mt["bark"], color=BARK[k % 4], radii=[1.0, 0.7, 0.35], segs=10)
CZ = TOP + 150
lobes = [((0, 0, CZ + 10), 220.0, (1.9, 1.9, 0.45))]        # huge, flat, dark crown filling the sky
for i in range(30):
    a = i / 30 * math.tau
    r_ = rng.uniform(300, 430)
    lobes.append(((math.cos(a) * r_, math.sin(a) * r_, CZ + rng.uniform(-50, 10)), rng.uniform(80, 115), (1.0, 1.0, 0.8)))
for i in range(14):
    a = i / 14 * math.tau + 0.4
    r_ = rng.uniform(80, 260)
    lobes.append(((math.cos(a) * r_, math.sin(a) * r_, CZ + rng.uniform(50, 90)), rng.uniform(75, 100), None))
I.blob("Canopy", lobes, 12.0, Mt["plaster"], "#163c3c", target_tris=26000)

# ---------------------------------------------------------------- white giant spires on the shore (+X side)
def spire(part, x, y, h, r):
    rings = [(0.0, 1.0), (0.18, 0.92), (0.2, 1.05), (0.45, 0.78), (0.47, 0.9), (0.7, 0.55), (0.72, 0.65), (0.9, 0.3), (1.0, 0.02)]
    bm = bmesh.new()
    segs = 16
    grid = []
    for t, f in rings:
        grid.append([bm.verts.new((x + math.cos(i / segs * math.tau) * r * f, y + math.sin(i / segs * math.tau) * r * f, 10 + t * h))
                     for i in range(segs)])
    for j in range(len(grid) - 1):
        for i in range(segs):
            bm.faces.new((grid[j][i], grid[j][(i + 1) % segs], grid[j + 1][(i + 1) % segs], grid[j + 1][i]))
    bm.faces.new(list(reversed(grid[0])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    o = I.obj(part, bm, Mt["plaster"]); rp.shade_smooth(o, 35); I.uv(o, 3.0); I.ao(o, 12.0, "#f2f4f7")
    for t in (0.3, 0.58):                                     # window bands
        I.block(f"{part}Band{int(t * 100)}", r * 1.3 * (1 - 0.5 * t), r * 1.3 * (1 - 0.5 * t), 3.0, (x, y, 10 + t * h), "#6f8fb8", mat="wood", bevel=1.0)
    return o


for i, (x, y, h, r) in enumerate(((420, -150, 190, 16), (445, -90, 150, 13), (430, -20, 230, 18), (400, 60, 140, 12))):
    spire(f"Spire_{i}", x, y, h, r)

# ---------------------------------------------------------------- volcano at the edge (−X) with lava
def volcano(part, cx, cy, base_r, h, crater_r):
    bm = bmesh.new()
    segs, rings = 48, 16
    grid = []
    for j in range(rings + 1):
        t = j / rings
        r = base_r * (1 - t) + crater_r * t
        z = h * (1 - (1 - t) ** 1.6)
        row = []
        for i in range(segs):
            a = i / segs * math.tau
            n1 = noise.noise(Vector((math.cos(a) * 2, math.sin(a) * 2, t * 3 + 7)))
            rr_ = r * (1 + 0.12 * n1)
            row.append(bm.verts.new((cx + math.cos(a) * rr_, cy + math.sin(a) * rr_, z - 12 + 8 * n1 * (1 - t))))
        grid.append(row)
    for j in range(rings):
        for i in range(segs):
            bm.faces.new((grid[j][i], grid[j][(i + 1) % segs], grid[j + 1][(i + 1) % segs], grid[j + 1][i]))
    bm.faces.new(list(reversed(grid[-1])))                    # crater floor (lava disc sits on it)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    o = I.obj(part, bm, Mt["strata"]); rp.shade_smooth(o, 50); I.uv(o, 10.0); I.ao(o, 20.0, "#5a3a30")
    lava_top = I.blob(f"{part}Crater", [((cx, cy, h - 14), crater_r * 0.9, (1.0, 1.0, 0.18))], 3.0, LAVA, "#ff7a2e", target_tris=400)
    lava_top["rp_runtime_material"] = "lava"
    for k in range(4):                                        # lava flows down the flank
        a = k / 4 * math.tau + 0.9
        pts = []
        for j in range(7):
            t = j / 6
            r = crater_r + (base_r * 0.85 - crater_r) * t
            tr = (base_r - r) / (base_r - crater_r)            # same ring parameter as the cone → sits on its surface
            pts.append((cx + math.cos(a + 0.25 * math.sin(t * 4 + k)) * r, cy + math.sin(a + 0.25 * math.sin(t * 4 + k)) * r,
                        h * (1 - (1 - tr) ** 1.6) - 12 + 2.5))
        fl = I.tube(f"{part}Flow_{k}", pts, 4.0, LAVA, radii=[1.4, 1.2, 1.0, 0.9, 0.8, 0.7, 0.5], segs=8)
        fl["rp_runtime_material"] = "lava"
    smoke = bpy.data.objects.new(I.n(f"FX_{part}Smoke"), None); I.col.objects.link(smoke)
    smoke.location = (cx, cy, h + 10); smoke["rp_fx"] = "smoke"; smoke["rp_fx_radius"] = float(crater_r * 2)
    return o


volcano("Volcano", -560, 120, 190, 260, 34)

# ---------------------------------------------------------------- distant archipelago ring + turquoise shallows
for i in range(26):
    a = i / 26 * math.tau + rng.uniform(-0.08, 0.08)
    if abs(math.atan2(math.sin(a + math.pi / 2), math.cos(a + math.pi / 2))) < 0.35:
        continue                                              # keep the approach lane open (−Y)
    d = rng.uniform(950, 1450)
    x, y = math.cos(a) * d, math.sin(a) * d
    rx, ry = rng.uniform(60, 160), rng.uniform(40, 110)
    isl = I.plateau(f"Islet_{i:02d}", rx, ry, rng.uniform(4, 14), -4, n=40, p=2.0, rough=0.35, seed=i + 70, tint="#6f9a4a",
                    mat=Mt["grass"], tile=12.0)
    sh = I.plateau(f"Shallow_{i:02d}", rx * 1.5, ry * 1.6, 0.4, -2, n=40, p=2.0, rough=0.4, seed=i + 71, tint="#45d1c4",
                   mat=Mt["sand"], tile=12.0)
    for o in (isl, sh):
        o.matrix_world = Matrix.Translation((x, y, 0)) @ Matrix.Rotation(a, 4, "Z"); I.bake(o)

# ---------------------------------------------------------------- cloud banks around the ring (runtime cloud shader)
clouds = []
for i in range(9):
    a = i / 9 * math.tau + 0.2
    rn, c, s = ring_r(a)
    base = Vector((c * rn * rng.uniform(280, 420), s * rn * rng.uniform(280, 420), rng.uniform(150, 210)))
    tan = Vector((-s, c, 0))
    els = [(tuple(base + tan * rng.uniform(-90, 90) + Vector((0, 0, rng.uniform(-6, 6)))), rng.uniform(30, 48), (1.0, 1.0, 0.32))
           for _ in range(7)]
    clouds.append(I.blob(f"CloudBank_{i}", els, 6.0, Mt["plaster"], "#ffffff", target_tris=2000))
with bpy.context.temp_override(active_object=clouds[0], selected_editable_objects=clouds, selected_objects=clouds):
    bpy.ops.object.join()
cb = clouds[0]; cb.name = cb.data.name = I.n("CloudBanks")
cb["rp_runtime_material"] = "cloud"

# ---------------------------------------------------------------- two moons (sky elements)
for i, (pos, r, tint) in enumerate((((-1700, 2900, 1150), 420, "#e9eef8"), ((1900, 2600, 600), 620, "#dfe6f4"))):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=r, location=pos)
    m = bpy.context.active_object; m.name = m.data.name = I.n(f"Moon_{i}")
    rp.link_only(m, I.col); m.data.materials.append(emissive("M_ISL_ElbafMoon", "#e6ecf8", 0.6, base=(0.8, 0.84, 0.92)))
    I.bake(m); I.uv(m, 60.0); rr.fill_color(m, tint)
    rp.shade_smooth(m, 80)
    m["rp_runtime_material"] = "moon"

# ---------------------------------------------------------------- finish + renders
I.finish("ISL_Elbaf_Blockout.blend", far_target=0, merge=False)
I.preview([("refmatch", (0, -1350, 240), (0, 0, 330), 24), ("aerial", (-1300, -1500, 950), (0, 0, 150), 28),
           ("tree", (-420, -640, 120), (0, 0, 300), 24)], preset="twilight")
