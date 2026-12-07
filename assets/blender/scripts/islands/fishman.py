"""
Stage 4 — Island 3 (route) FISHMAN ISLAND final (blockout approved 2026-11-20).

    blender -b --factory-startup -P fishman.py [-- --no-render]

Detail pass over fishman_blockout.py:
  - runtime shaders (tools/viewer/env/): dome + inner bubble -> "bubble_thinfilm" (bubble.js, shared with the
    ship's bubble coat), light shaft -> "lightshaft" (lightshaft.js, UV v 0 bottom -> 1 surface), kit kelp ->
    "kelp_sway" (kelp.js)
  - coral city: 12 building variants (+ arch gates, ribbed shell halls), ~120 instances incl. the outer cap ring,
    pink coral gardens (kit spawns) between the buildings
  - sun tree: 3 twisted strands around a glowing core, heavier roots
  - coral gardens on every mesa cap; merge static per material; far impostor (+ decimated dome shell)
Compact on purpose (underwater fog): dome R 100 m, top 40 m below the surface, seafloor ~ -220 m.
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
import rp_island as ri  # noqa: E402
import rp_vcol  # noqa: E402

ARGS = rp.script_args()
rp.reset_scene()
I = ri.Island("Fishman", seed=3)
Mt = I.mats
rng = I.rng
FLOOR = -220.0
DOME_C, DOME_R = Vector((0, 30, -140)), 100.0
CAP_Z = -150.0                                              # mesa cap under the dome = city ground


def glassy(name, hex_color, alpha):
    m = bpy.data.materials.get(name)
    if m:
        return m
    c = rp_vcol._hex_lin(hex_color)
    m = rp.make_material(name, base=c, roughness=0.05, double_sided=True)
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Alpha"].default_value = alpha
    b.inputs["Emission Color"].default_value = (*c, 1.0); b.inputs["Emission Strength"].default_value = 0.15
    try:
        m.surface_render_method = "BLENDED"
    except AttributeError:
        pass
    return m


BUBBLE = glassy("M_ISL_FishmanBubble", "#cfefff", 0.12)
SHAFT = glassy("M_ISL_FishmanLightShaft", "#f4ffd0", 0.05)

# ---------------------------------------------------------------- seafloor heightfield
def seafloor(part, size=1400, n=80):          # web: 12.8k tris (was 24k); 17.5 m cells, fogged beyond ~250 m
    bm = bmesh.new()
    grid = []
    for j in range(n + 1):
        row = []
        for i in range(n + 1):
            x, y = (i / n - 0.5) * size, (j / n - 0.5) * size
            h = 14 * noise.noise(Vector((x / 160, y / 160, 1.3))) + 5 * noise.noise(Vector((x / 45, y / 45, 7.1)))
            h -= 18 * math.exp(-((y + 130) / 40) ** 2) * (abs(x) < 400)            # shallow trench in front of the dome
            row.append(bm.verts.new((x, y, FLOOR + h)))
        grid.append(row)
    for j in range(n):
        for i in range(n):
            bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
    o = I.obj(part, bm, Mt["sand"])
    for p in o.data.polygons:
        p.use_smooth = True
    I.uv(o, 8.0); I.ao(o, 25.0, "#9fb6c4")
    return o


seafloor("Seafloor")


# ---------------------------------------------------------------- table-coral mesas (fluted stem + wavy flat cap)
def table_mesa(part, x, y, z0, h, stem_r, cap_r, seed, tint="#7f97a8", flutes=9, segs=48, rings=18, wavy=0.04, moss=True):
    """wavy: rim undulation (× cap_r). The dome mesa uses wavy=0 + moss=False → a FLAT city ground (a wavy n-gon
    cap + moss mound left buildings/corals floating or sunk by metres)."""
    bm = bmesh.new()
    grid = []
    for j in range(rings + 1):
        t = j / rings
        z = z0 + h * t
        r = stem_r * (1.15 - 0.25 * t)
        if t > 0.8:
            r = r + (cap_r - r) * ((t - 0.8) / 0.2) ** 0.55         # flares into the cap
        row = []
        for i in range(segs):
            a = i / segs * math.tau
            fl = 1 + (0.08 if t < 0.8 else 0.03) * math.cos(a * flutes + seed)
            nn = 1 + 0.08 * noise.noise(Vector((math.cos(a) * 2 + seed, math.sin(a) * 2, t * 3)))
            zz = z + (cap_r * wavy * math.sin(a * 5 + seed) if t > 0.95 else 0)   # wavy rim
            row.append(bm.verts.new((x + math.cos(a) * r * fl * nn, y + math.sin(a) * r * fl * nn, zz)))
        grid.append(row)
    for j in range(rings):
        for i in range(segs):
            bm.faces.new((grid[j][i], grid[j][(i + 1) % segs], grid[j + 1][(i + 1) % segs], grid[j + 1][i]))
    bm.faces.new(grid[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    o = I.obj(part, bm, Mt["limestone"]); rp.shade_smooth(o, 45); I.uv(o, 6.0); I.ao(o, stem_r * 0.8, tint)
    GROUND_OBJS.append(o)
    if moss:
        GROUND_OBJS.append(I.blob(f"{part}Moss", [((x, y, z0 + h + 0.5), cap_r * 0.75, (1.0, 1.0, 0.08))], max(1.0, cap_r / 18),
                                  Mt["plaster"], "#6fa88e", target_tris=900))
    return o


# ---------------------------------------------------------------- ground tests (nothing may float)
GROUND_OBJS = []
GROUND = [None]


def build_ground():
    """BVH over every walkable/resting surface (seafloor, mesas + moss caps, city terraces), world space."""
    from mathutils.bvhtree import BVHTree
    verts, polys = [], []
    for o in GROUND_OBJS:
        mw = o.matrix_world; base = len(verts)
        verts += [mw @ v.co for v in o.data.vertices]
        polys += [[base + i for i in p.vertices] for p in o.data.polygons]
    GROUND[0] = BVHTree.FromPolygons(verts, polys)
    rp.log(f"ground BVH: {len(GROUND_OBJS)} objects, {len(polys):,} faces")


def drop(x, y, z_from):
    """First surface straight below (x, y, z_from), or None."""
    hit = GROUND[0].ray_cast(Vector((x, y, z_from)), Vector((0, 0, -1)), 3000.0)
    return hit[0].z if hit[0] is not None else None


def settle(x, y, rad, z_from, z_expect=None, tol=0.6):
    """Footprint test: centre + 8 rim points must all hit ground within `tol` of each other (and of z_expect,
    if given — i.e. ON that terrace, not over its edge or under the next one). Returns the LOWEST hit (so the
    base never hangs over a dip) or None."""
    zs = []
    for k in range(9):
        px, py = (x, y) if k == 0 else (x + math.cos(k / 8 * math.tau) * rad, y + math.sin(k / 8 * math.tau) * rad)
        z = drop(px, py, z_from)
        if z is None:
            return None
        zs.append(z)
    if max(zs) - min(zs) > tol:
        return None
    if z_expect is not None and abs(min(zs) - z_expect) > tol:
        return None
    return min(zs)


GROUND_OBJS.append(bpy.data.objects[I.n("Seafloor")])
# the great mesa carrying the dome — flat cap = city ground (tier 0)
table_mesa("DomeMesa", DOME_C.x, DOME_C.y, FLOOR - 4, CAP_Z - FLOOR + 4, 62, 112, 1, flutes=12, segs=72, rings=22, wavy=0.0, moss=False)
MESAS, MESA_TOP = [], []
for k in range(22):
    for _t in range(60):
        a = rng.uniform(0, math.tau); d = rng.uniform(150, 420)
        x, y = DOME_C.x + math.cos(a) * d, DOME_C.y + math.sin(a) * d * 0.9
        cr = rng.uniform(18, 48)
        if any(math.hypot(x - mx, y - my) < cr + mr + 10 for mx, my, mr in MESAS):
            continue
        if -110 < x < 110 and y < -40:                      # keep the dive lane / hero view open in front of the dome
            continue
        h = rng.uniform(40, 140)
        table_mesa(f"Mesa_{k:02d}", x, y, FLOOR - 6, h, cr * rng.uniform(0.35, 0.5), cr, k + 3, tint=rng.choice(("#7f97a8", "#8aa0a0", "#93a3b8")),
                   segs=32, rings=12)                      # web: background mesas 768 tris each (was 1.7k)
        MESAS.append((x, y, cr)); MESA_TOP.append(FLOOR - 6 + h)
        break

# natural rock arches around the mesa foot (reference: arcades under the dome plateau).
# Feet are planted IN the real seafloor (both ends ray-cast, 3 m deep) — they used to start at a flat z −220
# while the floor undulates ±19 m, leaving arches hanging in the water.
build_ground()
for k in range(7):
    a = k / 7 * math.tau + 0.2
    c = Vector((DOME_C.x + math.cos(a) * 120, DOME_C.y + math.sin(a) * 120, 0))
    tan = Vector((-math.sin(a), math.cos(a), 0))
    span, rise = rng.uniform(22, 34), rng.uniform(26, 44)
    f0, f1 = c + tan * span, c - tan * span
    z0, z1 = drop(f0.x, f0.y, FLOOR + 28) - 3.0, drop(f1.x, f1.y, FLOOR + 28) - 3.0   # from below every mesa cap → seafloor
    pts = []
    for i in range(9):
        u = i / 8
        base = z0 + (z1 - z0) * u                             # ground line between the two planted feet
        pts.append(tuple(c + tan * (span * math.cos(math.pi * u)) + Vector((0, 0, base + (rise + 3.0) * math.sin(math.pi * u)))))
    I.tube(f"Arch_{k}", pts, rng.uniform(5, 7), Mt["limestone"], color="#7f97a8", segs=10)

# ---------------------------------------------------------------- coral city on the mesa (terraces + pastel buildings)
TIERS = [(112, CAP_Z), (66, -138.0), (42, -124.0), (24, -108.0)]       # (radius, top z)
for k, (r, zt) in enumerate(TIERS[1:], 1):
    o = I.plateau(f"Terrace{k}", r, r * 0.95, zt, TIERS[k - 1][1] - 1, p=2.0, rough=0.05, seed=k + 30,
                  tint=("#f6d7c8", "#f3cbd6", "#fbe6d6")[k - 1], mat=Mt["plaster"], tile=4.0, n=96)
    o.location = (DOME_C.x, DOME_C.y, 0); I.bake(o)
    GROUND_OBJS.append(o)
build_ground()                                              # + city terraces
PASTEL = ("#f7b6c8", "#fbd0b0", "#f4f0ea", "#f6c1a3", "#e9b8e0", "#fde3c2")
ROOFS = ("#4fb3b0", "#f08aa8", "#f7c66b", "#8fd0e8")


def building(i):
    """Coral-city building variants: tall tower with onion/shell dome, squat shell-dome house, or spire."""
    kind = i % 5
    parts = []
    col_w = PASTEL[i % len(PASTEL)]
    if kind == 0:                                           # tower + onion dome + spire
        h, r = rng.uniform(14, 26), rng.uniform(2.6, 3.8)
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=r, depth=h, location=(0, 0, h / 2))
        parts.append(bpy.context.active_object)
        parts.append(I.blob(f"BldOnion{i}", [((0, 0, h + r * 0.6), r * 1.5, (1.0, 1.0, 1.25))], 0.4, Mt["plaster"], ROOFS[i % 4], target_tris=500))
        parts.append(I.tube(f"BldSpire{i}", [(0, 0, h + r * 1.6), (0, 0, h + r * 3.4)], 0.25, Mt["gold"], radii=[1.0, 0.2], segs=6))
    elif kind == 1:                                         # squat shell-dome house
        h, r = rng.uniform(5, 8), rng.uniform(5, 8)
        bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=r, depth=h, location=(0, 0, h / 2))
        parts.append(bpy.context.active_object)
        parts.append(I.blob(f"BldShell{i}", [((0, 0, h), r * 1.12, (1.0, 1.0, 0.65))], 0.5, Mt["plaster"], ROOFS[(i + 1) % 4], target_tris=600))
    elif kind == 3:                                         # coral arch gate (two pillars + arched lintel)
        h, r = rng.uniform(10, 14), rng.uniform(4.5, 6.0)
        for sx in (-1, 1):
            bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=1.1, depth=h, location=(sx * r, 0, h / 2))
            parts.append(bpy.context.active_object)
        parts.append(I.tube(f"BldArch{i}", [(-r, 0, h), (-r * 0.7, 0, h + r * 0.6), (0, 0, h + r * 0.85), (r * 0.7, 0, h + r * 0.6), (r, 0, h)],
                            1.0, Mt["plaster"], color="#fff3ea", segs=8))
        parts.append(I.blob(f"BldPearl{i}", [((0, 0, h + r * 0.85 + 1.2), 1.4, None)], 0.3, Mt["plaster"], "#f7f0ff", target_tris=200))
    elif kind == 4:                                         # ribbed shell hall (scallop dome on a drum)
        h, r = rng.uniform(6, 9), rng.uniform(8, 11)
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=r, depth=h, location=(0, 0, h / 2))
        parts.append(bpy.context.active_object)
        parts.append(I.blob(f"BldHall{i}", [((0, 0, h), r * 1.08, (1.0, 1.0, 0.75))], 0.6, Mt["plaster"], ROOFS[(i + 2) % 4], target_tris=900))
        for k_ in range(8):                                 # scallop ribs
            a_ = k_ / 8 * math.tau
            parts.append(I.tube(f"BldRib{i}_{k_}", [(math.cos(a_) * r * 1.02, math.sin(a_) * r * 1.02, h), (math.cos(a_) * r * 0.75, math.sin(a_) * r * 0.75, h + r * 0.55),
                                                    (0, 0, h + r * 0.8)], 0.35, Mt["plaster"], color="#fff3ea", segs=6))
    else:                                                   # slim stacked spire (shell tiers)
        h, r = rng.uniform(18, 30), rng.uniform(2.0, 3.0)
        els = [((0, 0, h * t), r * (1.4 - 0.9 * t), (1.0, 1.0, 0.5)) for t in (0.1, 0.3, 0.5, 0.7, 0.88)]
        parts.append(I.blob(f"BldSpireStack{i}", els, 0.35, Mt["plaster"], col_w, target_tris=900))
        bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=r * 0.55, depth=h, location=(0, 0, h / 2))
        parts.append(bpy.context.active_object)
    for p in parts:
        if p.name not in I.col.objects:
            rp.link_only(p, I.col)
        if not p.data.materials:
            p.data.materials.append(Mt["plaster"]); I.uv(p, 3.0); rr.fill_color(p, col_w)
        I.bake(p)
    with bpy.context.temp_override(active_object=parts[0], selected_editable_objects=parts, selected_objects=parts):
        bpy.ops.object.join()
    v = parts[0]; v.name = v.data.name = I.n(f"BldV{i}")
    for p in v.data.polygons:
        p.use_smooth = True
    I.ao(v, 4.0, None, samples=6, keep=True)
    return v, r, max(p.co.z for p in v.data.vertices)          # (variant, footprint radius, height)


occ = [(DOME_C.x, DOME_C.y - 42, 26)]   # presentation plaza in front of the palace terrace wall (scroll hangs there; keep the view clear)
# terrace arcades (pastel arches facing out on each tier edge)
for k, (r, zt) in enumerate(TIERS[1:3], 1):
    # Free-standing arches ON the tier below, just clear of this tier's flared wall foot (×1.09). They used to
    # start 35 % up the wall with no legs → arcs hanging in the water. Feet now planted 0.5 m into the ground.
    zb = TIERS[k - 1][1]
    h = zt - zb
    for j in range(10):
        a = j / 10 * math.tau + 0.15 * k
        out = Vector((math.cos(a), math.sin(a) * 0.95, 0)).normalized()
        c = DOME_C.xy.to_3d() + out * (r * 1.1 + 2.5) + Vector((0, 0, zb - 0.5))
        tan = Vector((-out.y, out.x, 0))
        pts = [tuple(c + tan * (5 * math.cos(math.pi * i / 6)) + Vector((0, 0, (h * 0.8 + 0.5) * math.sin(math.pi * i / 6)))) for i in range(7)]
        I.tube(f"Arcade{k}_{j}", pts, 0.9, Mt["plaster"], color="#fff3ea", segs=8)
        occ.append((c.x, c.y, 6.0))

NV = 12
bvars = [building(i) for i in range(NV)]
placed = {i: [] for i in range(NV)}
def in_dome(x, y, rad, z_top, margin=2.0):
    """Whole building (footprint radius rad, roof at z_top) inside the air dome with headroom."""
    dz = z_top + margin - DOME_C.z
    if dz >= DOME_R:
        return False
    return math.hypot(x - DOME_C.x, y - DOME_C.y) + rad + margin <= math.sqrt(DOME_R ** 2 - dz ** 2)


for k, (r, zt) in enumerate(TIERS[:3]):
    inner = TIERS[k + 1][0] + 4
    n = (62, 38, 20)[k]
    cnt = tries = 0
    while cnt < n and tries < n * 120:
        tries += 1
        a = rng.uniform(0, math.tau); d = rng.uniform(inner, r - 4)
        x, y = DOME_C.x + math.cos(a) * d, DOME_C.y + math.sin(a) * d * 0.95
        vi = rng.randrange(NV); br, hb = bvars[vi][1], bvars[vi][2]
        if any(math.hypot(x - ox, y - oy) < br + orr + 3 for ox, oy, orr in occ):
            continue
        if not in_dome(x, y, br, zt + hb):
            continue
        z = settle(x, y, br * 0.95, zt + 40, z_expect=zt)      # whole footprint ON this terrace (not over its edge)
        if z is None:
            continue
        occ.append((x, y, br))
        placed[vi].append(Matrix.Translation((x, y, z - 0.25)) @ Matrix.Rotation(rng.uniform(0, math.tau), 4, "Z"))
        cnt += 1
    rp.log(f"buildings on tier {k}: {cnt}/{n}")
for vi, (v, _, _) in enumerate(bvars):
    I.instances(f"Bld{vi}", v, placed[vi])
GARDEN = ("ENV_Coral_Bulbs_A", "ENV_Coral_Staghorn_B", "ENV_Coral_Fan_A", "ENV_Coral_Brain_A")
for k, (r, zt) in enumerate(TIERS[:3]):                     # pink coral gardens between the buildings
    inner = TIERS[k + 1][0] + 3
    for _ in range((40, 24, 12)[k]):
        for _t in range(30):
            a = rng.uniform(0, math.tau); d = rng.uniform(inner, r - 5)
            x, y = DOME_C.x + math.cos(a) * d, DOME_C.y + math.sin(a) * d * 0.95
            if any(math.hypot(x - ox, y - oy) < orr + 2 for ox, oy, orr in occ):
                continue
            s_ = rng.uniform(2.0, 3.5)
            z = settle(x, y, 0.6 * s_, zt + 40, z_expect=zt, tol=0.4)
            if z is None or not in_dome(x, y, 0.6 * s_, z + 2.0 * s_):
                continue
            I.tree_spawn(len(I.spawns), x, y, z - 0.2, rng.choice(GARDEN), s_); occ.append((x, y, 1.5))
            break

# ---------------------------------------------------------------- Ryugu palace rotunda + inner bubble
PZ = TIERS[3][1]
bpy.ops.mesh.primitive_cylinder_add(vertices=40, radius=16, depth=6, location=(DOME_C.x, DOME_C.y, PZ + 3))
base = bpy.context.active_object; base.name = base.data.name = I.n("PalaceDrum")
rp.link_only(base, I.col); base.data.materials.append(Mt["plaster"]); I.uv(base, 3.0); rr.fill_color(base, "#fbe6d6")
for j in range(16):                                         # colonnade
    a = j / 16 * math.tau
    I.block(f"PalaceCol{j}", 1.2, 1.2, 8, (DOME_C.x + math.cos(a) * 13.5, DOME_C.y + math.sin(a) * 13.5, PZ + 6), "#fff6ee", bevel=0.3)
# scroll beam: lintel across the three front colonnade columns, just under the pagoda base — the presentation
# scroll hangs from it (make_world.py fishman parch, user request 2026-11-21: scroll on the upper building).
# Front face at y = DOME_C.y − 14.8; spans the columns at x 0 / ±5.2.
I.block("PalaceScrollBeam", 13.0, 2.8, 0.9, (DOME_C.x, DOME_C.y - 13.4, PZ + 12.5), "#fff6ee", bevel=0.2)
pal = rr.pagoda(I.n("Palace"), I.col, tiers=3, base=20.0, tier_h=5.0, shrink=0.72, roof_color="#2f9fa8", wall_color="#f7c0cf",
                band_color="#f2c230", overhang=3.0, upturn=1.6, spire=True, ornaments=True, z0=PZ + 14)
I.shift(pal, DOME_C.x, DOME_C.y)
bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=30, location=(DOME_C.x, DOME_C.y, PZ + 16))
ib = bpy.context.active_object; ib.name = ib.data.name = I.n("InnerBubble")
rp.link_only(ib, I.col); ib.data.materials.append(BUBBLE); I.uv(ib, 20.0); rp.shade_smooth(ib, 80)
ib["rp_runtime_material"] = "bubble_thinfilm"

# ---------------------------------------------------------------- the main bubble dome (sphere cut at the mesa cap)
bm = bmesh.new()
bmesh.ops.create_uvsphere(bm, u_segments=96, v_segments=48, radius=DOME_R)
bmesh.ops.translate(bm, vec=DOME_C, verts=bm.verts[:])
bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < CAP_Z - 2], context="VERTS")
dome = I.obj("Dome", bm, BUBBLE); I.uv(dome, 20.0); rp.shade_smooth(dome, 80)
dome["rp_runtime_material"] = "bubble_thinfilm"

# ---------------------------------------------------------------- sunlight tree trunk from the surface + light shaft
TR = [(DOME_C.x + 2, DOME_C.y - 4, 4.0), (DOME_C.x - 3, DOME_C.y, -30), (DOME_C.x + 4, DOME_C.y + 3, -60), (DOME_C.x, DOME_C.y, PZ + 40)]
GLOWM = bpy.data.materials.get("M_ISL_FishmanSunGlow") or rp.make_material("M_ISL_FishmanSunGlow", base=rp_vcol._hex_lin("#e9ffb0"), roughness=0.6)
_b = GLOWM.node_tree.nodes["Principled BSDF"]
_b.inputs["Emission Color"].default_value = (*rp_vcol._hex_lin("#e9ffb0"), 1.0); _b.inputs["Emission Strength"].default_value = 2.0
I.tube("SunTreeCore", TR, 7.0, GLOWM, radii=[1.3, 1.0, 0.9, 0.7], segs=12)             # light-carrying core
for k in range(3):                                          # twisted strands wrapping the core
    pts = []
    trv = [Vector(p) for p in TR]
    for j in range(13):
        t = j / 12
        seg = min(int(t * 3), 2); f = t * 3 - seg
        c = trv[seg].lerp(trv[seg + 1], f)
        a = k / 3 * math.tau + t * 2.2 * math.tau
        rad = 9.0 * (1.2 - 0.4 * t)
        pts.append((c.x + math.cos(a) * rad, c.y + math.sin(a) * rad, c.z))
    I.tube(f"SunTreeStrand_{k}", pts, 4.2, Mt["plaster"], color="#a9cd7c", radii=[1.2 - 0.5 * j / 12 for j in range(13)], segs=10)
# roots drape OVER the dome's outer shell (reference) from the crown down to the mesa rim — they used to run from
# the trunk inside the dome to points hanging in the air under the shell.
for k in range(5):
    a = k / 5 * math.tau + 0.3
    pts = []
    for j, phi in enumerate((4, 18, 34, 52, 70, 84, 93)):        # polar angle from the dome top (deg)
        ph = math.radians(phi)
        rr_ = DOME_R + 4.0 + 1.5 * j / 6                         # just outside the shell (tube radius ≤ 5.5)
        wob = 0.12 * math.sin(j * 1.3 + k)                       # slight meander
        pts.append(tuple(DOME_C + Vector((math.sin(ph) * math.cos(a + wob), math.sin(ph) * math.sin(a + wob), math.cos(ph))) * rr_))
    pts[-1] = (pts[-1][0], pts[-1][1], CAP_Z - 1.0)             # planted in the mesa cap outside the dome
    I.tube(f"SunTreeRoot_{k}", pts, 4.5, Mt["plaster"], color="#a9cd7c", radii=[1.0, 0.9, 0.8, 0.7, 0.6, 0.55, 0.5], segs=10)
bm = bmesh.new()
uvl = bm.loops.layers.uv.new("UVMap")
SEG, ROWS = 40, 8
rows = []
for r_ in range(ROWS + 1):
    v = r_ / ROWS
    z = PZ + (0.0 - PZ) * v
    rad = 60 + (16 - 60) * v
    rows.append([bm.verts.new((DOME_C.x + math.cos(k / SEG * math.tau) * rad, DOME_C.y + math.sin(k / SEG * math.tau) * rad, z)) for k in range(SEG)])
for r_ in range(ROWS):
    for k in range(SEG):
        k2 = (k + 1) % SEG
        f = bm.faces.new((rows[r_][k], rows[r_][k2], rows[r_ + 1][k2], rows[r_ + 1][k]))
        for lp, (uu, vv) in zip(f.loops, ((k, r_), (k + 1, r_), (k + 1, r_ + 1), (k, r_ + 1))):
            lp[uvl].uv = (uu / SEG, vv / ROWS)
shaft = I.obj("LightShaft", bm, SHAFT)
for p_ in shaft.data.polygons:
    p_.use_smooth = True
shaft["rp_allow_nonmanifold"] = True
shaft["rp_runtime_material"] = "lightshaft"

# ---------------------------------------------------------------- foreground rock cliff (left, reference) + reef / kelp spawns
I.rock_spire("CliffLeft", 58, 175, (-190, -210, FLOOR - 8), 81, tint="#5f7b86", mat=Mt["mossy"], taper=0.55, flute=0.05)
I.rock_spire("CliffLeftB", 34, 120, (-130, -262, FLOOR - 8), 82, tint="#6a8590", mat=Mt["mossy"], taper=0.6, flute=0.05)
CORALS = ("ENV_Coral_Staghorn_A", "ENV_Coral_Staghorn_B", "ENV_Coral_Fan_A", "ENV_Coral_Tube_A", "ENV_Coral_Brain_A",
          "ENV_Coral_Plate_A", "ENV_Coral_Bulbs_A")


def floor_z(x, y):
    return FLOOR + 14 * noise.noise(Vector((x / 160, y / 160, 1.3))) + 5 * noise.noise(Vector((x / 45, y / 45, 7.1))) \
        - 18 * math.exp(-((y + 130) / 40) ** 2) * (abs(x) < 400)


# Every reef / garden / kelp spawn is ray-cast onto the real ground mesh with a footprint test (was: an analytic
# floor formula + fixed cap heights → corals hovering above dips, slopes and wavy mesa rims).
nc = rej = 0
cliffs = [(-190, -210, 58), (-130, -262, 34)]                # keep corals out of the foreground cliff bases
for _ in range(240):                                        # reef: dense in front, sparse elsewhere
    x = rng.uniform(-260, 260); y = rng.uniform(-330, -40) if rng.random() < 0.75 else rng.uniform(-40, 320)
    if math.hypot(x - DOME_C.x, y - DOME_C.y) < 75 or any(math.hypot(x - cx_, y - cy_) < cr_ for cx_, cy_, cr_ in cliffs):
        continue
    s_ = rng.uniform(3.0, 7.0)
    z = settle(x, y, 0.5 * s_, 0.0, tol=0.35 * s_ + 0.4)    # from the surface: lands on floor OR a mesa cap
    if z is None:
        rej += 1; continue
    I.tree_spawn(nc, x, y, z - 0.3, rng.choice(CORALS), s_); nc += 1
for (mx, my, mr), ztop in zip(MESAS, MESA_TOP):            # coral gardens on the mesa caps
    for _ in range(int(mr / 6)):
        a = rng.uniform(0, math.tau); d = rng.uniform(0, mr * 0.6)
        x, y, s_ = mx + math.cos(a) * d, my + math.sin(a) * d, rng.uniform(2.5, 5.0)
        z = settle(x, y, 0.5 * s_, ztop + 30, tol=0.35 * s_ + 0.4)
        if z is None or z < ztop - 6:                        # must be ON the cap, not past its rim
            rej += 1; continue
        I.tree_spawn(nc, x, y, z - 0.3, rng.choice(CORALS), s_); nc += 1
for k in range(70):                                         # kelp forest clumps (sway at runtime) — seafloor only
    cx, cy = rng.choice(((-150, -130), (190, -210), (-60, -300), (240, 60), (-260, 40)))
    x, y = cx + rng.uniform(-40, 40), cy + rng.uniform(-40, 40)
    if any(math.hypot(x - cx_, y - cy_) < cr_ for cx_, cy_, cr_ in cliffs):
        continue
    z = drop(x, y, FLOOR + 28)
    if z is None:
        rej += 1; continue
    I.tree_spawn(nc, x, y, z - 0.8, "ENV_Coral_Kelp_A", rng.uniform(6.0, 11.0)); nc += 1
rp.log(f"reef + kelp spawns: {nc} (rejected {rej} off-ground)")

# ---------------------------------------------------------------- FX spawns: fish schools, bubble columns
# Animated at runtime by tools/viewer/env/fish.js (instanced, one draw per kind). All centres sit OUTSIDE the air
# dome (|p − dome centre| > R + radius) and clear of the seafloor; several line the dive lane (x≈0, y −330→−130)
# so the descent passes through schools, as in the reference.
FX = [((-80, -120, -150), "fish_school", 30), ((90, -60, -120), "fish_school", 25), ((40, -200, -180), "fish_school", 35),
      ((-60, -210, -60), "fish_school", 24), ((70, -270, -35), "fish_school", 20), ((45, -165, -120), "fish_school", 26),
      ((-110, -60, -170), "fish_school", 28), ((150, -20, -150), "fish_school", 28), ((60, -300, -195), "fish_school", 16),
      ((-140, 60, -110), "manta", 40), ((70, -240, -150), "manta", 45),
      ((160, 140, -90), "shark", 50), ((-210, -110, -125), "shark", 60),
      ((-30, -150, -200), "bubbles", 6), ((120, -110, -205), "bubbles", 6), ((-200, -200, -200), "bubbles", 6),
      (tuple(DOME_C), "keepout", DOME_R + 8)]                # fish.js pushes drifting schools back out of the AIR dome
for k, (p, kind, rad) in enumerate(FX):
    if kind not in ("bubbles", "keepout"):
        assert (Vector(p) - DOME_C).length > DOME_R + rad * 0.9, f"FX {k} inside the dome"
    if kind == "bubbles":                                   # bubble columns rise from the real floor
        p = (p[0], p[1], drop(p[0], p[1], FLOOR + 28) or p[2])
    e = bpy.data.objects.new(I.n(f"FX_{kind}_{k}"), None); I.col.objects.link(e)
    e.location = p; e["rp_fx"] = kind; e["rp_fx_radius"] = float(rad)

# ---------------------------------------------------------------- finish + preview (coral spawns linked from the kit, fog volume)
I.finish("ISL_Fishman.blend", far_target=0, merge=True)
far = I.far_impostor(34000, skip=("Window", "Merlon", "Bollard", "Flag", "Static_Gold", "Arcade"))
fd = dome.copy(); fd.data = dome.data.copy(); far.objects.link(fd)
fd.name = fd.data.name = I.n("Far_Dome")
dec = fd.modifiers.new("Dec", "DECIMATE"); dec.ratio = 0.2; rp.apply_all_modifiers(fd)
rp.save_blend(os.path.join(rp.SOURCE_DIR, "islands", "ISL_Fishman.blend"))
if "--no-render" not in ARGS:
    lib = os.path.join(rp.SOURCE_DIR, "environment", "ENV_Coral.blend")
    want = {e["rp_instance_of"] + "_LOD0" for e in I.spawns}
    with bpy.data.libraries.load(lib, link=False) as (src, dst):
        dst.objects = [n_ for n_ in src.objects if n_ in want]
    protos = {o.name.replace("_LOD0", ""): o for o in dst.objects if o}
    for e in I.spawns:
        p = protos.get(e["rp_instance_of"])
        if p:
            c = bpy.data.objects.new(f"PRV_{e.name}", p.data); I.prev.objects.link(c); c.matrix_world = e.matrix_world
    I.spawns = []                                           # already resolved (I.preview would look in ENV_Trees)
    bpy.ops.mesh.primitive_cube_add(size=1600, location=(0, 0, -110))
    fog = bpy.context.active_object; fog.name = "TST_Preview_WaterVolume"; fog.scale = (1, 1, 0.14)
    fm = bpy.data.materials.new("M_TST_WaterVolume"); fm.use_nodes = True
    nt = fm.node_tree; nt.nodes.remove(nt.nodes["Principled BSDF"])
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.05, 0.3, 0.6, 1); vol.inputs["Density"].default_value = 0.0018
    vol.inputs["Absorption Color"].default_value = (0.02, 0.15, 0.35, 1)
    nt.links.new(vol.outputs["Volume"], nt.nodes["Material Output"].inputs["Volume"])
    fog.data.materials.append(fm); rp.link_only(fog, I.prev)
    I.preview([("refmatch", (-30, -250, -185), (0, 30, -110), 22), ("overview", (330, -300, -50), (0, 20, -150), 26),
               ("dome", (40, -110, -118), (0, 30, -105), 24), ("reef", (70, -330, -198), (-10, -215, -200), 24)],
              preset="underwater", far_col=far)
