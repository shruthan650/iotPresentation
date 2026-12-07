"""
Stage 4 — Island 3 (route) FISHMAN ISLAND blockout: underwater layout vs fishman.jpeg.

    blender -b --factory-startup -P fishman_blockout.py

Plan §1D/§3.3: a giant transparent BUBBLE DOME on a huge table-coral mesa holds a tiered pastel coral city
(towers with onion/shell domes, arches, terraces) with a smaller INNER BUBBLE around the Ryugu palace rotunda
on top; a sunlight TREE TRUNK descends from the surface through the dome with a light shaft; table-coral
pillars + rock arches around; reef (kit coral spawns) + kelp in the foreground; fish-school / bubble FX spawns.

Compact on purpose: the 'underwater' preset fog (exp2 0.012) gives ~100 m visibility, so the dome is
R = 100 m with its top 40 m below the surface; the seafloor sits at about −220 m. Origin = sea level above
the dome; approach (the ship's dive) comes from −Y.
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
def seafloor(part, size=1400, n=110):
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
def table_mesa(part, x, y, z0, h, stem_r, cap_r, seed, tint="#7f97a8", flutes=9, segs=48, rings=18):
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
            zz = z + (cap_r * 0.04 * math.sin(a * 5 + seed) if t > 0.95 else 0)   # wavy rim
            row.append(bm.verts.new((x + math.cos(a) * r * fl * nn, y + math.sin(a) * r * fl * nn, zz)))
        grid.append(row)
    for j in range(rings):
        for i in range(segs):
            bm.faces.new((grid[j][i], grid[j][(i + 1) % segs], grid[j + 1][(i + 1) % segs], grid[j + 1][i]))
    bm.faces.new(grid[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    o = I.obj(part, bm, Mt["limestone"]); rp.shade_smooth(o, 45); I.uv(o, 6.0); I.ao(o, stem_r * 0.8, tint)
    I.blob(f"{part}Moss", [((x, y, z0 + h + 0.5), cap_r * 0.75, (1.0, 1.0, 0.08))], max(1.0, cap_r / 18), Mt["plaster"], "#6fa88e",
           target_tris=900)
    return o


# the great mesa carrying the dome
table_mesa("DomeMesa", DOME_C.x, DOME_C.y, FLOOR - 4, CAP_Z - FLOOR + 4, 62, 112, 1, flutes=12, segs=72, rings=22)
MESAS = []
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
        table_mesa(f"Mesa_{k:02d}", x, y, FLOOR - 6, h, cr * rng.uniform(0.35, 0.5), cr, k + 3, tint=rng.choice(("#7f97a8", "#8aa0a0", "#93a3b8")))
        MESAS.append((x, y, cr))
        break

# natural rock arches around the mesa foot (reference: arcades under the dome plateau)
for k in range(7):
    a = k / 7 * math.tau + 0.2
    c = Vector((DOME_C.x + math.cos(a) * 120, DOME_C.y + math.sin(a) * 120, FLOOR))
    tan = Vector((-math.sin(a), math.cos(a), 0))
    span, rise = rng.uniform(22, 34), rng.uniform(26, 44)
    pts = [tuple(c + tan * (span * math.cos(math.pi * i / 8)) + Vector((0, 0, rise * math.sin(math.pi * i / 8)))) for i in range(9)]
    I.tube(f"Arch_{k}", pts, rng.uniform(5, 7), Mt["limestone"], color="#7f97a8", segs=10)

# ---------------------------------------------------------------- coral city on the mesa (terraces + pastel buildings)
TIERS = [(112, CAP_Z), (66, -138.0), (42, -124.0), (24, -108.0)]       # (radius, top z)
for k, (r, zt) in enumerate(TIERS[1:], 1):
    o = I.plateau(f"Terrace{k}", r, r * 0.95, zt, TIERS[k - 1][1] - 1, p=2.0, rough=0.05, seed=k + 30,
                  tint=("#f6d7c8", "#f3cbd6", "#fbe6d6")[k - 1], mat=Mt["plaster"], tile=4.0, n=96)
    o.location = (DOME_C.x, DOME_C.y, 0); I.bake(o)
PASTEL = ("#f7b6c8", "#fbd0b0", "#f4f0ea", "#f6c1a3", "#e9b8e0", "#fde3c2")
ROOFS = ("#4fb3b0", "#f08aa8", "#f7c66b", "#8fd0e8")


def building(i):
    """Coral-city building variants: tall tower with onion/shell dome, squat shell-dome house, or spire."""
    kind = i % 3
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
    return v, r


bvars = [building(i) for i in range(9)]
placed = {i: [] for i in range(9)}
occ = []
for k, (r, zt) in enumerate(TIERS[:3]):
    inner = TIERS[k + 1][0] + 4
    n = (40, 26, 14)[k]
    cnt = tries = 0
    while cnt < n and tries < n * 60:
        tries += 1
        a = rng.uniform(0, math.tau); d = rng.uniform(inner, r - 8)
        x, y = DOME_C.x + math.cos(a) * d, DOME_C.y + math.sin(a) * d * 0.95
        vi = rng.randrange(9); br = bvars[vi][1]
        if any(math.hypot(x - ox, y - oy) < br + orr + 3 for ox, oy, orr in occ):
            continue
        occ.append((x, y, br))
        placed[vi].append(Matrix.Translation((x, y, zt)) @ Matrix.Rotation(rng.uniform(0, math.tau), 4, "Z"))
        cnt += 1
for vi, (v, _) in enumerate(bvars):
    I.instances(f"Bld{vi}", v, placed[vi])

# terrace arcades (pastel arches facing out on each tier edge)
for k, (r, zt) in enumerate(TIERS[1:3], 1):
    for j in range(10):
        a = j / 10 * math.tau + 0.15 * k
        out = Vector((math.cos(a), math.sin(a), 0))
        c = DOME_C.xy.to_3d() + out * (r + 1.5) + Vector((0, 0, TIERS[k - 1][1]))
        tan = Vector((-out.y, out.x, 0))
        h = zt - TIERS[k - 1][1]
        pts = [tuple(c + tan * (5 * math.cos(math.pi * i / 6)) + Vector((0, 0, h * 0.35 + h * 0.45 * math.sin(math.pi * i / 6)))) for i in range(7)]
        I.tube(f"Arcade{k}_{j}", pts, 0.9, Mt["plaster"], color="#fff3ea", segs=8)

# ---------------------------------------------------------------- Ryugu palace rotunda + inner bubble
PZ = TIERS[3][1]
bpy.ops.mesh.primitive_cylinder_add(vertices=40, radius=16, depth=6, location=(DOME_C.x, DOME_C.y, PZ + 3))
base = bpy.context.active_object; base.name = base.data.name = I.n("PalaceDrum")
rp.link_only(base, I.col); base.data.materials.append(Mt["plaster"]); I.uv(base, 3.0); rr.fill_color(base, "#fbe6d6")
for j in range(16):                                         # colonnade
    a = j / 16 * math.tau
    I.block(f"PalaceCol{j}", 1.2, 1.2, 8, (DOME_C.x + math.cos(a) * 13.5, DOME_C.y + math.sin(a) * 13.5, PZ + 6), "#fff6ee", bevel=0.3)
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
I.tube("SunTreeTrunk", TR, 10.0, Mt["plaster"], color="#b9d98a", radii=[1.3, 1.0, 0.9, 0.7], segs=16)   # pale, light-carrying
for k in range(5):                                          # roots spreading over the dome top / down into the city
    a = k / 5 * math.tau
    d = Vector((math.cos(a), math.sin(a), 0))
    I.tube(f"SunTreeRoot_{k}", [TR[2], tuple(Vector(TR[2]) + d * 30 + Vector((0, 0, -20))), tuple(DOME_C + d * 60 + Vector((0, 0, 55)))],
           4.2, Mt["plaster"], color="#a9cd7c", radii=[1.0, 0.7, 0.35], segs=10)
bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=False, cap_tris=False, segments=32, radius1=60, radius2=16, depth=PZ * -1 + 0.0)
bmesh.ops.translate(bm, vec=(DOME_C.x, DOME_C.y, PZ / 2), verts=bm.verts[:])
shaft = I.obj("LightShaft", bm, SHAFT); I.uv(shaft, 10.0)
shaft["rp_runtime_material"] = "lightshaft"

# ---------------------------------------------------------------- foreground rock cliff (left, reference) + reef / kelp spawns
I.rock_spire("CliffLeft", 58, 175, (-190, -210, FLOOR - 8), 81, tint="#5f7b86", mat=Mt["mossy"], taper=0.55, flute=0.05)
I.rock_spire("CliffLeftB", 34, 120, (-130, -262, FLOOR - 8), 82, tint="#6a8590", mat=Mt["mossy"], taper=0.6, flute=0.05)
CORALS = ("ENV_Coral_Staghorn_A", "ENV_Coral_Staghorn_B", "ENV_Coral_Fan_A", "ENV_Coral_Tube_A", "ENV_Coral_Brain_A",
          "ENV_Coral_Plate_A", "ENV_Coral_Bulbs_A")


def floor_z(x, y):
    return FLOOR + 14 * noise.noise(Vector((x / 160, y / 160, 1.3))) + 5 * noise.noise(Vector((x / 45, y / 45, 7.1))) \
        - 18 * math.exp(-((y + 130) / 40) ** 2) * (abs(x) < 400)


nc = 0
for _ in range(240):                                        # reef: dense in front, sparse elsewhere
    x = rng.uniform(-260, 260); y = rng.uniform(-330, -40) if rng.random() < 0.75 else rng.uniform(-40, 320)
    if math.hypot(x - DOME_C.x, y - DOME_C.y) < 75:
        continue
    I.tree_spawn(nc, x, y, floor_z(x, y) - 0.3, rng.choice(CORALS), rng.uniform(3.0, 7.0)); nc += 1
for mx, my, mr in MESAS:                                    # coral gardens on the mesa caps
    pass
for k in range(70):                                         # kelp forest clumps (sway at runtime)
    cx, cy = rng.choice(((-200, -230), (190, -210), (-60, -300), (240, 60), (-260, 40)))
    x, y = cx + rng.uniform(-40, 40), cy + rng.uniform(-40, 40)
    I.tree_spawn(nc, x, y, floor_z(x, y) - 0.5, "ENV_Coral_Kelp_A", rng.uniform(6.0, 11.0)); nc += 1
rp.log(f"reef + kelp spawns: {nc}")

# ---------------------------------------------------------------- FX spawns: fish schools, bubble columns
for k, (p, kind, rad) in enumerate(((( -80, -120, -150), "fish_school", 30), ((90, -60, -120), "fish_school", 25),
                                     ((40, -200, -190), "fish_school", 35), ((-140, 60, -110), "manta", 40), ((160, 140, -90), "shark", 50),
                                     ((-30, -150, -200), "bubbles", 6), ((120, -110, -205), "bubbles", 6), ((-200, -200, -200), "bubbles", 6))):
    e = bpy.data.objects.new(I.n(f"FX_{kind}_{k}"), None); I.col.objects.link(e)
    e.location = p; e["rp_fx"] = kind; e["rp_fx_radius"] = float(rad)

# ---------------------------------------------------------------- finish + preview (coral spawns linked from the kit, fog volume)
I.finish("ISL_Fishman_Blockout.blend", far_target=0, merge=False)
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
               ("dome", (40, -110, -118), (0, 30, -105), 24)], preset="underwater")
