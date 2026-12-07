"""
Stage 4 — Island 1: MARINEFORD blockout (silhouette, proportions, layout vs reference).

    blender -b --factory-startup -P marineford_blockout.py

Reference (MarineFord.jpeg, front from the bay): white stepped citadel with 海軍 on the front wall, crowned
by a 3-tier teal pagoda + side turrets; blue-white town stepping down to drum towers at the waterline;
two tall beige rock spires with pagoda watchtowers + white flags; small needles; ~8 Marine warships.
Island frame: origin = sea level at island centre, front (bay) faces −Y. Units metres.
"""
import os
import sys
import math
import random
import bpy
import bmesh
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
import rp_common as rp  # noqa: E402
import rp_materials as rpm  # noqa: E402
import rp_roofs as rr  # noqa: E402
import rp_vcol  # noqa: E402
import rp_lighting  # noqa: E402

rp.reset_scene()
COL = rp.get_collection("BLOCKOUT_ISL_Marineford")
M = rr.materials()
STONE = rp_vcol.use_in_material(rpm.kit("M_ISL_MarinefordStone", "Rock_Limestone"))
INK = rp.make_material("M_ISL_MarinefordInk", base=(0.03, 0.05, 0.1), roughness=0.7)
HULL = rp.make_material("M_ISL_MarineHull", base=(0.05, 0.12, 0.08), roughness=0.6)
SAIL = rp.make_material("M_ISL_MarineSail", base=(0.85, 0.87, 0.9), roughness=0.8, double_sided=True)
SAILB = rp.make_material("M_ISL_MarineSailBand", base=(0.35, 0.38, 0.45), roughness=0.8, double_sided=True)
rng = random.Random(7)


def block(name, w, d, h, loc, color, mat="plaster", bevel=0.4):
    """Box whose BASE sits at loc (wall_box keeps its origin at mid-height: offset, don't overwrite)."""
    o = rr.wall_box(name, COL, w, d, h, loc[2], color, mat=mat, bevel=bevel)
    o.location = (loc[0], loc[1], o.location.z)
    return o


def shift(objs, dx, dy, dz=0.0):
    """Translate generator output (objects carry their own origins → add, never overwrite)."""
    for o in objs:
        o.location = (o.location.x + dx, o.location.y + dy, o.location.z + dz)
    return objs


def tint(o, hexc):
    rr.fill_color(o, hexc)
    return o


# ---------------------------------------------------------------- terrain: superellipse plateau + cliffs
def plateau(name, rx, ry, z_top, z_bot=-6.0, n=96, p=3.0, front_cut=0.0):
    bm = bmesh.new()
    top, bot = [], []
    for i in range(n):
        a = i / n * math.tau
        c, s = math.cos(a), math.sin(a)
        r = 1.0 / ((abs(c) ** p + abs(s) ** p) ** (1 / p))
        x, y = rx * c * r, ry * s * r
        if front_cut and y < -ry * front_cut:          # flatten the bay-facing front
            y = -ry * front_cut + (y + ry * front_cut) * 0.35
        top.append(bm.verts.new((x, y, z_top)))
        bot.append(bm.verts.new((x * 1.08, y * 1.08, z_bot)))
    bm.faces.new(top)
    bm.faces.new(list(reversed(bot)))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); COL.objects.link(o)
    me.materials.append(STONE)
    rpm.smart_uv(o, "UVMap", make_active=True); rpm.uv_world_scale(o, 6.0, "UVMap")
    tint(o, "#dde1e4")   # pale grey-white stone (reference); only the spires are beige
    return o


parts = []
parts.append(plateau("ISL_Marineford_Base", 230, 175, 10.0, front_cut=0.55))
parts.append(plateau("ISL_Marineford_Terrace1", 175, 120, 20.0, z_bot=9.0, front_cut=0.45))
parts.append(plateau("ISL_Marineford_Terrace2", 130, 90, 30.0, z_bot=19.0, front_cut=0.3))

# ---------------------------------------------------------------- citadel: stepped bastions + kanji wall
CY = 45.0
tiers = [(210, 105, 42, 30.0), (165, 82, 30, 72.0), (120, 60, 22, 102.0)]   # dominant (reference: ~40% of frame)
for k, (w, d, h, z) in enumerate(tiers):
    parts.append(block(f"ISL_Marineford_Citadel_{k}", w, d, h, (0, CY + k * 6, z), "#eef2f6", bevel=2.5))
    # crenellations along the front + sides (instanced merlons)
    for i in range(int(w / 6)):
        x = -w / 2 + 3 + i * 6
        parts.append(block(f"ISL_Marineford_Merlon_{k}_{i:02d}", 2.6, 2.0, 2.4, (x, CY + k * 6 - d / 2 + 1, z + h), "#e6ebf0", bevel=0.2))
    # red band under the crown line (reference: thin red trim)
    parts.append(block(f"ISL_Marineford_Band_{k}", w + 0.4, d + 0.4, 1.2, (0, CY + k * 6, z + h - 3.5), "#c8272d", mat="wood", bevel=0.1))

# 海軍 painted on the front wall of the lowest bastion (extruded text, brush-serif font)
font_path = r"C:\Windows\Fonts\MEIRYOB.TTC"   # heavy strokes read like the painted brush kanji
cu = bpy.data.curves.new("kanji", "FONT")
cu.body = "海軍"
try:
    cu.font = bpy.data.fonts.load(font_path)
except RuntimeError:
    rp.log("WARNING: MS Mincho not loadable; using Blender default font")
cu.size = 44.0
cu.space_character = 1.35
cu.align_x = "CENTER"
cu.align_y = "CENTER"
cu.extrude = 0.25
txt = bpy.data.objects.new("kanji_txt", cu)
bpy.context.scene.collection.objects.link(txt)
bpy.context.view_layer.update()
me = bpy.data.meshes.new_from_object(txt.evaluated_get(bpy.context.evaluated_depsgraph_get()))
bpy.data.objects.remove(txt)
kanji = bpy.data.objects.new("ISL_Marineford_Kanji", me)
COL.objects.link(kanji)
w0, d0, h0, z0 = tiers[0]
kanji.data.transform(Matrix.Translation((0, CY - d0 / 2 - 0.3, z0 + h0 * 0.6)) @ Matrix.Rotation(math.pi / 2, 4, "X"))
me.materials.append(INK)
rpm.smart_uv(kanji, "UVMap", make_active=True)
kanji["rp_allow_nonmanifold"] = True
parts.append(kanji)

# crown: 3-tier teal pagoda on the top bastion + side turrets with spires
z_top = tiers[-1][3] + tiers[-1][2]
crown = rr.pagoda("ISL_Marineford_Crown", COL, tiers=3, base=46.0, tier_h=11.0, shrink=0.74, roof_color="#3f9c9a",
                  wall_color="#eef2f6", band_color="#c8272d", overhang=7.5, upturn=3.2, spire=False, z0=z_top)
shift(crown, 0, CY + 12)
parts += crown
for sx in (-1, 1):
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=9, depth=34, location=(sx * 92, CY - 22, 72 + 17))
    t = bpy.context.active_object; t.name = t.data.name = f"ISL_Marineford_Turret_{'L' if sx < 0 else 'R'}"
    rp.link_only(t, COL); t.data.materials.append(M["plaster"]); rpm.smart_uv(t, "UVMap", make_active=True); tint(t, "#eef2f6")
    bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=11, radius2=0.4, depth=15, location=(sx * 92, CY - 22, 72 + 41))
    c = bpy.context.active_object; c.name = c.data.name = f"ISL_Marineford_TurretRoof_{'L' if sx < 0 else 'R'}"
    rp.link_only(c, COL); c.data.materials.append(M["tile"]); rpm.smart_uv(c, "UVMap", make_active=True); tint(c, "#3f9c9a")
    parts += [t, c]

# ---------------------------------------------------------------- town: blue-white blocks stepping down to the bay
house_cols = ("#e9eef4", "#d6e2ee", "#c6d6e6", "#f2f4f6")
roof_cols = ("#6f8fb0", "#5a7a9c", "#8aa3bd")
k = 0
for terrace_z, ymin, ymax, xspan in ((10.0, -150, -95, 190), (20.0, -100, -50, 150), (30.0, -60, -10, 115)):
    for _ in range(26):
        x = rng.uniform(-xspan, xspan)
        y = rng.uniform(ymin, ymax)
        if abs(x) < 26 and terrace_z < 30:             # keep the central stair axis clear
            continue
        w, d, h = rng.uniform(8, 14), rng.uniform(8, 12), rng.uniform(7, 14)
        parts.append(block(f"ISL_Marineford_House_{k:03d}", w, d, h, (x, y, terrace_z), rng.choice(house_cols), bevel=0.25))
        parts.append(block(f"ISL_Marineford_HouseRoof_{k:03d}", w + 0.8, d + 0.8, 1.2, (x, y, terrace_z + h), rng.choice(roof_cols),
                           mat="tile", bevel=0.2))
        k += 1
# grand stair on the central axis
for i in range(12):
    parts.append(block(f"ISL_Marineford_Stair_{i:02d}", 30, 6, 2.5, (0, -150 + i * 12, 10 + i * 2.5 - 1.25), "#dfe6ec", bevel=0.1))
# drum towers at the waterline (crenellated)
for i, x in enumerate((-150, -70, 70, 150)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=40, radius=11, depth=22, location=(x, -158, 11))
    t = bpy.context.active_object; t.name = t.data.name = f"ISL_Marineford_Drum_{i}"
    rp.link_only(t, COL); t.data.materials.append(M["plaster"]); rpm.smart_uv(t, "UVMap", make_active=True); tint(t, "#e6edf3")
    parts.append(t)
    for m_ in range(12):
        a = m_ / 12 * math.tau
        parts.append(block(f"ISL_Marineford_DrumMerlon_{i}_{m_:02d}", 2.4, 2.4, 2.2,
                           (x + math.cos(a) * 10.2, -158 + math.sin(a) * 10.2, 22), "#e6edf3", bevel=0.15))


# ---------------------------------------------------------------- rock spires + watchtowers + flags
def spire(name, base_r, height, loc, seed):
    bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=base_r, radius2=base_r * 0.32, depth=height, end_fill_type="NGON")
    o = bpy.context.active_object; o.name = o.data.name = name; rp.link_only(o, COL)
    o.data.transform(Matrix.Translation((0, 0, height / 2)))
    sub = o.modifiers.new("Sub", "SUBSURF"); sub.levels = 3; sub.subdivision_type = "SIMPLE"
    tex = bpy.data.textures.new(f"tx_{name}", "CLOUDS"); tex.noise_scale = base_r * 0.35
    dm = o.modifiers.new("Disp", "DISPLACE"); dm.texture = tex; dm.strength = base_r * 0.18; dm.texture_coords = "GLOBAL"
    o.location = (seed * 31.0, seed * 17.0, 0)
    rp.apply_all_modifiers(o)
    o.location = loc
    d = o.modifiers.new("Dec", "DECIMATE"); d.ratio = 6000 / max(1, len(o.data.polygons) * 2)
    rp.apply_all_modifiers(o)
    o.data.materials.append(STONE)
    rpm.smart_uv(o, "UVMap", make_active=True); rpm.uv_world_scale(o, 5.0, "UVMap")
    tint(o, "#d9c39a")
    o["rp_allow_nonmanifold"] = True
    return o


def flag(name, loc, h=14, w=8):
    pole = block(f"{name}Pole", 0.5, 0.5, h, loc, "#d9d9d9", mat="wood", bevel=0.05)
    bm = bmesh.new()
    vs = [bm.verts.new(v) for v in ((0, 0, 0), (w, 0, 0), (w, 0, -w * 0.6), (0, 0, -w * 0.6))]
    bm.faces.new(vs)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    f = bpy.data.objects.new(name, me); COL.objects.link(f)
    f.location = (loc[0] + 0.3, loc[1], loc[2] + h)
    me.materials.append(SAIL)
    rpm.smart_uv(f, "UVMap", make_active=True)
    f["rp_allow_nonmanifold"] = True
    return [pole, f]


for i, (x, y, r, h) in enumerate(((-150, 5, 22, 112), (150, 5, 22, 112), (-205, 55, 10, 66), (205, 55, 10, 66), (-110, 105, 8, 50))):
    s = spire(f"ISL_Marineford_Spire_{i}", r, h, (x, y, 10), i + 1)
    parts.append(s)
    top_r = r * 0.32
    if i < 4:
        tower = rr.pagoda(f"ISL_Marineford_Watch_{i}", COL, tiers=2 if i < 2 else 1, base=top_r * 1.6, tier_h=4.5,
                          roof_color="#c8272d", wall_color="#f2f2f2", band_color="#7a1e1e", overhang=1.6, upturn=0.8, spire=False,
                          z0=10 + h - 1.0)
        shift(tower, x, y)
        parts += tower
        parts += flag(f"ISL_Marineford_Flag_{i}", (x, y, 10 + h + (14 if i < 2 else 8)))


# ---------------------------------------------------------------- Marine fleet (blockout warship, instanced)
def warship(name):
    """Dark-green hull, 3 masts, stacked white/grey-banded square sails (reference silhouette)."""
    out = []
    bpy.ops.mesh.primitive_cube_add(size=1)
    hull = bpy.context.active_object; hull.name = hull.data.name = f"{name}_Hull"; rp.link_only(hull, COL)
    hull.data.transform(Matrix.Diagonal((12, 52, 9, 1)) @ Matrix.Translation((0, 0, 0.35)))
    for v in hull.data.vertices:                        # taper bow/stern, sheer up at the ends
        t = v.co.y / 26
        v.co.x *= 1 - 0.55 * abs(t) ** 2.5
        v.co.z += 3.0 * abs(t) ** 2 * (1 if v.co.z > 0 else 0)
    bv = hull.modifiers.new("Bevel", "BEVEL"); bv.width = 1.2; bv.segments = 3
    rp.apply_all_modifiers(hull)
    hull.data.materials.append(HULL); rpm.smart_uv(hull, "UVMap", make_active=True)
    out.append(hull)
    for mi, my in enumerate((-15, 2, 18)):
        mh = 34 if mi == 1 else 28
        out.append(block(f"{name}_Mast{mi}", 0.9, 0.9, mh, (0, my, 6), "#6b4a32", mat="wood", bevel=0.1))
        for si in range(3):
            sw, sh = 22 - si * 4, 6.0
            bm = bmesh.new()
            vs = [bm.verts.new(v) for v in ((-sw / 2, 0, 0), (sw / 2, 0, 0), (sw / 2, 0, -sh), (-sw / 2, 0, -sh))]
            bm.faces.new(vs)
            me = bpy.data.meshes.new(f"{name}_Sail{mi}{si}"); bm.to_mesh(me); bm.free()
            sl = bpy.data.objects.new(me.name, me); COL.objects.link(sl)
            sl.location = (0, my + 0.6, 6 + mh - 2 - si * (sh + 1.2))
            me.materials.append(SAIL if si % 2 == 0 else SAILB)
            rpm.smart_uv(sl, "UVMap", make_active=True)
            sl["rp_allow_nonmanifold"] = True
            out.append(sl)
    return out


ship_parts = warship("ISL_Marineford_Warship")
for o in ship_parts:
    o.data.transform(o.matrix_basis.copy())     # matrix_basis: valid right after setting .location
    o.matrix_basis = Matrix.Identity(4)
placements = [(-95, -215, 8), (-150, -205, 14), (-205, -190, 20), (-250, -165, 28),
              (95, -215, -8), (150, -205, -14), (205, -190, -20), (250, -165, -28)]
for i, (x, y, yaw) in enumerate(placements):
    for o in ship_parts:
        c = o.copy()  # linked duplicate (shared mesh → instancing on export)
        c.name = o.name.replace("Warship", f"Warship{i}")
        COL.objects.link(c)
        c.matrix_world = Matrix.Translation((x, y, 0)) @ Matrix.Rotation(math.radians(yaw), 4, "Z")
for o in ship_parts:
    bpy.data.objects.remove(o)

meshes = [o for o in COL.all_objects if o.type == "MESH"]
for o in meshes:
    o["rp_allow_nonmanifold"] = True     # blockout: open parts allowed
rp.report(meshes, "ISL_Marineford_Blockout", out_json=os.path.join(rp.RENDERS_DIR, "stage4", "marineford_blockout_report.json"))
rp.save_blend(os.path.join(rp.SOURCE_DIR, "islands", "ISL_Marineford_Blockout.blend"))

# ---------------------------------------------------------------- renders
bpy.ops.mesh.primitive_plane_add(size=3000, location=(0, 0, 0))
sea = bpy.context.active_object; sea.name = "TST_Preview_Sea"
sm = rpm.water_preview("M_TST_SeaPreview"); sm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.25
sea.data.materials.append(sm); rp.link_only(sea, rp.get_collection("PREVIEW_Only"))
rp.setup_preview_render(res=(1472, 828), samples=32)
rp_lighting.apply("day")
OUT = os.path.join(rp.RENDERS_DIR, "stage4")
rp.look_at_camera("CAM_RefMatch", (0, -600, 30), (0, 0, 72), lens=36)
rp.render_to(os.path.join(OUT, "marineford_blockout_refmatch.png"))
rp.look_at_camera("CAM_Aerial", (-380, -520, 260), (0, 0, 30), lens=30)
rp.render_to(os.path.join(OUT, "marineford_blockout_aerial.png"))
