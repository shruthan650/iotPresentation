"""
Stage 2a — Thousand Sunny BLOCKOUT (silhouette + proportions only, flat colours).

    blender -b --factory-startup -P sunny_blockout.py

Conventions: 1 BU = 1 m, origin = waterline at hull centre, bow → +Y (→ −Z in Three.js), port = −X.
All dimensions live in DIM so the detail pass (2b) refines the same parametric components.
Writes assets/blender/source/ship/SHP_Sunny_Blockout.blend and review renders in renders/stage2/.
"""
import os
import sys
import math
import bpy
import bmesh
from mathutils import Vector, Matrix

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import rp_common as rp  # noqa: E402
import rp_lighting  # noqa: E402

# ---------------------------------------------------------------- dimensions (metres), from reference proportions
DIM = {
    # v2 after reference comparison: the Sunny is chubby (freeboard ≈ visible hull length), huge figurehead
    "L": 19.0,              # hull length (stern → bow, excl. figurehead)
    "B": 12.6,              # max beam
    "keel_z": -2.3,         # draft below waterline
    "deck_z": 5.3,          # main deck at midships
    "bow_rise": 1.3,        # sheer rise at the bow
    "stern_rise": 1.7,      # sheer rise at the stern
    "band_z": 0.5,          # red panel lower edge (cream band) at midships — red reaches near the waterline
    "mast_y": 0.6, "mast_top": 20.0, "mast_r": 0.48,
    "yard_z": 15.6, "yard_half": 6.4,
    "sail_w": 11.6, "sail_h": 10.0, "sail_billow": 2.0,
    "nest_z": 16.1, "nest_r": 1.3, "nest_h": 1.8,
    "mizzen_y": -7.6, "mizzen_top": 14.8,
    "head_y": 10.9, "head_z": 4.3, "mane_r": 3.2, "face_r": 1.95,
    "plate_r": 3.1, "bone_len": 9.4, "rail_r": 0.45,
    "hatch_y": -2.2, "hatch_z": 0.55, "hatch_r": 2.1,
}

PAL = {
    "red": "#c0392b", "cream": "#f2e6cc", "wood": "#8a5a33", "wood_dark": "#5c3a1f", "gold": "#f2c230",
    "orange": "#e8862a", "yellow": "#f6d23a", "bone": "#f4efe2", "plate": "#2a2a30", "black": "#1c1c1f",
    "canvas": "#efe6cf", "stripe_red": "#a3222a", "lawn": "#6aa84f", "glass": "#7fb6d9", "ocean": "#0a4f8f",
}


def hex_lin(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


rp.reset_scene()
COL = rp.get_collection("BLOCKOUT_SHP_Sunny")
PREV = rp.get_collection("PREVIEW_Only")
MATS = {k: rp.make_material(f"M_SHP_Blk_{k.title().replace('_', '')}", base=hex_lin(v),
                            roughness=0.5 if k not in ("gold",) else 0.3, metallic=1.0 if k == "gold" else 0.0,
                            double_sided=k in ("canvas", "stripe_red", "black"))
        for k, v in PAL.items()}


def obj_from_bm(name, bm, mat, smooth=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me)
    COL.objects.link(o)
    if isinstance(mat, list):
        for m in mat:
            me.materials.append(MATS[m])
    else:
        me.materials.append(MATS[mat])
    for p in me.polygons:
        p.use_smooth = smooth
    o["rp_allow_no_uv"] = True          # blockout only; UVs arrive in 2c
    o["rp_allow_nonmanifold"] = True
    return o


def prim(op, name, mat, smooth=True, **kw):
    getattr(bpy.ops.mesh, op)(**kw)
    o = bpy.context.active_object
    o.name = o.data.name = name
    rp.link_only(o, COL)
    o.data.materials.append(MATS[mat])
    for p in o.data.polygons:
        p.use_smooth = smooth
    o["rp_allow_no_uv"] = True
    return o


def apply_xform(o):
    o.data.transform(o.matrix_world)
    o.matrix_world = Matrix.Identity(4)


def tube(name, pts, radius, mat, segs=12, cap=True):
    """Sweep a circle along a polyline (blockout bands, rails, rigging)."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for p, c in zip(sp.points, pts):
        p.co = (*c, 1)
    cu.bevel_depth = radius
    cu.bevel_resolution = max(1, segs // 4)
    cu.use_fill_caps = cap
    co = bpy.data.objects.new(name + "_crv", cu)
    bpy.context.scene.collection.objects.link(co)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(co.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(co); bpy.data.curves.remove(cu)
    o = bpy.data.objects.new(name, me)
    COL.objects.link(o)
    me.materials.append(MATS[mat])
    for p in me.polygons:
        p.use_smooth = True
    o["rp_allow_no_uv"] = True
    o["rp_allow_nonmanifold"] = True
    return o


# ---------------------------------------------------------------- hull: lofted superellipse sections
def half_width(t):
    """Plan-view half beam at t ∈ [-1 stern, +1 bow]. Bluff round bow, wide rounded stern."""
    p = 2.4 if t > 0 else 3.4
    return DIM["B"] / 2 * max(0.0, 1 - abs(t) ** p) ** (1 / p)


def deck_z(t):
    return DIM["deck_z"] + DIM["bow_rise"] * max(0.0, t) ** 2.2 + DIM["stern_rise"] * max(0.0, -t) ** 2.0


def keel_z(t):
    # flat-ish bottom that sweeps up toward both ends
    return DIM["keel_z"] + 1.6 * abs(t) ** 3.0


def hull_point(t, u, n=2.8, flare=0.12):
    """u ∈ [0,1]: 0 = port deck edge, 0.5 = keel, 1 = starboard deck edge."""
    y = t * DIM["L"] / 2
    w, zt, zb = half_width(t), deck_z(t), keel_z(t)
    a = u * math.pi
    c, s = math.cos(a), math.sin(a)
    x = -math.copysign(abs(c) ** (2 / n), c) * w
    z = zt - (zt - zb) * abs(s) ** (2 / n)
    # slight outward flare above the waterline
    x *= 1.0 + flare * max(0.0, (z - 0.0) / max(zt, 1e-3))
    return Vector((x, y, z))


def build_hull(stations=48, ring=40):
    bm = bmesh.new()
    ts = [-0.995 + 1.99 * i / (stations - 1) for i in range(stations)]
    rows = [[bm.verts.new(hull_point(t, j / (ring - 1))) for j in range(ring)] for t in ts]
    for i in range(stations - 1):
        for j in range(ring - 1):
            bm.faces.new((rows[i][j], rows[i][j + 1], rows[i + 1][j + 1], rows[i + 1][j]))
    for row, flip in ((rows[0], True), (rows[-1], False)):   # end caps
        c = bm.verts.new(sum((v.co for v in row), Vector()) / len(row))
        for j in range(ring - 1):
            f = (row[j], row[j + 1], c) if not flip else (row[j + 1], row[j], c)
            bm.faces.new(f)
    # material index: 0 wood below band, 1 red above the band line (which rises toward the bow)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    for f in bm.faces:
        cz = f.calc_center_median()
        t = cz.y / (DIM["L"] / 2)
        band = DIM["band_z"] + 1.2 * max(0.0, t) ** 2
        f.material_index = 1 if cz.z > band else 0
    hull = obj_from_bm("SHP_Sunny_Hull_Blockout", bm, ["wood", "red"])

    # deck: strips across the top edge of every station, inset slightly, lawn amidships
    bm = bmesh.new()
    inset = 0.25
    top = []
    for t in ts:
        pl, ps = hull_point(t, 0.0), hull_point(t, 1.0)
        z = deck_z(t) - 0.35
        top.append((bm.verts.new((pl.x + inset, pl.y, z)), bm.verts.new((ps.x - inset, ps.y, z))))
    for i in range(len(top) - 1):
        f = bm.faces.new((top[i][0], top[i + 1][0], top[i + 1][1], top[i][1]))
        f.material_index = 1 if -0.45 < ts[i] < 0.35 else 0
    deck = obj_from_bm("SHP_Sunny_Deck_Blockout", bm, ["wood", "lawn"], smooth=False)
    return hull, deck, ts


def sheer_line(ts, side, z_off=0.0, out=0.06):
    pts = []
    for t in ts:
        p = hull_point(t, 0.0 if side < 0 else 1.0)
        pts.append((p.x + side * out, p.y, p.z + z_off))
    return pts


def band_line(ts, side, out=0.18):
    """Cream band along the red panel's lower edge (follows the hull surface at band height)."""
    pts = []
    for t in ts:
        if t < -0.9:
            continue
        band = DIM["band_z"] + 1.2 * max(0.0, t) ** 2
        # find u on this station whose z ≈ band (search along the side)
        best = None
        for k in range(60):
            u = 0.0 + 0.5 * k / 59 if side < 0 else 1.0 - 0.5 * k / 59
            q = hull_point(t, u)
            if best is None or abs(q.z - band) < abs(best.z - band):
                best = q
        pts.append((best.x + side * out, best.y, best.z))
    return pts


def scroll(center, side, r0=0.9, turns=1.6, width_dir=Vector((0, 1, 0))):
    """Rolled scroll curl (the cream volutes at the bow shoulders / mid-hull)."""
    pts = []
    n = 40
    for i in range(n):
        a = i / (n - 1) * turns * math.tau
        r = r0 * (1 - 0.75 * i / (n - 1))
        pts.append((center.x + side * 0.15, center.y + math.cos(a) * r, center.z + math.sin(a) * r))
    return pts


def build_bands(ts):
    parts = []
    for side, tag in ((-1, "Port"), (1, "Stbd")):
        parts.append(tube(f"SHP_Sunny_RailBand_{tag}_Blockout", sheer_line(ts, side, 0.2), DIM["rail_r"], "cream"))
        parts.append(tube(f"SHP_Sunny_LowerBand_{tag}_Blockout", band_line(ts, side), 0.34, "cream"))
        # bow-shoulder scroll + mid-hull scroll (reference: white curls beside figurehead and above the hatch)
        for t, r in ((0.62, 1.0), (0.05, 0.85)):
            q = hull_point(t, 0.0 if side < 0 else 1.0)
            c = Vector((q.x, q.y, q.z - 1.0))
            parts.append(tube(f"SHP_Sunny_Scroll_{tag}_{'Bow' if t > 0.3 else 'Mid'}_Blockout", scroll(c, side, r * 1.2), 0.3, "cream"))
        # gold studs along the red panel
        for k in range(9):
            t = -0.55 + k * 0.14
            q = hull_point(t, 0.22 if side < 0 else 0.78)
            s = prim("primitive_uv_sphere_add", f"SHP_Sunny_Stud_{tag}_{k:02d}_Blockout", "gold",
                     radius=0.22, segments=12, ring_count=8, location=(q.x + side * 0.1, q.y, q.z + 0.6))
            s.scale = (0.6, 1, 1); apply_xform(s)
            parts.append(s)
    return parts


# ---------------------------------------------------------------- figurehead: lion-sun + crossed bones
def petal(name, a, r0, length, base_w, thick, y, z, mat):
    """Flat triangular sun-ray petal in the XZ plane, pointing outward at angle a, slightly cupped."""
    bm = bmesh.new()
    d = Vector((math.cos(a), 0, math.sin(a)))
    n = Vector((-math.sin(a), 0, math.cos(a)))
    c = Vector((0, y, z))
    base0 = c + d * r0 - n * base_w / 2
    base1 = c + d * r0 + n * base_w / 2
    tip = c + d * (r0 + length) + Vector((0, -0.25, 0))   # tips sweep slightly back
    mid = c + d * (r0 + length * 0.45)
    front = [bm.verts.new(v + Vector((0, thick / 2, 0))) for v in (base0, tip, base1)]
    backv = [bm.verts.new(v - Vector((0, thick / 2, 0))) for v in (base0, tip, base1)]
    bm.faces.new(front)
    bm.faces.new(list(reversed(backv)))
    for i in range(3):
        j = (i + 1) % 3
        bm.faces.new((front[i], backv[i], backv[j], front[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.bevel(bm, geom=bm.edges[:], offset=0.06, segments=2, affect="EDGES")
    return obj_from_bm(name, bm, mat, smooth=False)


def build_figurehead():
    y, z = DIM["head_y"], DIM["head_z"]
    parts = []
    # dark round plate with gold rim behind the head
    plate = prim("primitive_cylinder_add", "SHP_Sunny_FigPlate_Blockout", "plate", vertices=48, radius=DIM["plate_r"], depth=0.5,
                 location=(0, y - 1.3, z), rotation=(math.pi / 2, 0, 0))
    rim = prim("primitive_torus_add", "SHP_Sunny_FigRim_Blockout", "gold", major_radius=DIM["plate_r"] + 0.1, minor_radius=0.32,
               major_segments=64, minor_segments=12, location=(0, y - 1.05, z), rotation=(math.pi / 2, 0, 0))
    parts += [plate, rim]
    # crossed bones (X in the XZ plane) with knuckle ends
    for k, ang in enumerate((math.radians(38), math.radians(-38))):
        L = DIM["bone_len"]
        bone = prim("primitive_cylinder_add", f"SHP_Sunny_FigBone_{k}_Blockout", "bone", vertices=20, radius=0.42, depth=L,
                    location=(0, y - 0.7, z), rotation=(0, math.pi / 2 - ang, 0))  # axis = (cos a, 0, sin a)
        parts.append(bone)
        for sgn in (-1, 1):
            ex = math.cos(ang) * L / 2 * sgn
            ez = math.sin(ang) * L / 2 * sgn
            for off in (-0.33, 0.33):
                # two knobs per end, offset perpendicular to the bone
                px = ex + -math.sin(ang) * off
                pz = ez + math.cos(ang) * off
                parts.append(prim("primitive_uv_sphere_add", f"SHP_Sunny_FigKnob_{k}_{sgn + 1}_{int(off > 0)}_Blockout", "bone",
                                  radius=0.62, segments=16, ring_count=10, location=(px, y - 0.7, z + pz)))
    # mane: broad FLAT sun-ray petals in the face plane (reference), orange outer + yellow inner layer
    for layer, (mat, base_w, ln, back, n, rot0) in enumerate((("orange", 2.0, 2.9, -0.35, 10, 0.0), ("yellow", 1.2, 2.0, -0.1, 10, 0.5))):
        for i in range(n):
            a = (i + rot0) / n * math.tau + math.pi / 2
            parts.append(petal(f"SHP_Sunny_FigMane_{layer}_{i:02d}_Blockout", a, DIM["face_r"] * 0.8, ln, base_w, 0.32,
                               y + back, z, mat))
    # face: squashed sphere, muzzle, nose, eyes
    face = prim("primitive_uv_sphere_add", "SHP_Sunny_FigFace_Blockout", "yellow", radius=DIM["face_r"], segments=32,
                ring_count=16, location=(0, y, z))
    face.scale = (1.0, 0.75, 1.0); apply_xform(face)
    muzzle = prim("primitive_uv_sphere_add", "SHP_Sunny_FigMuzzle_Blockout", "yellow", radius=0.9, segments=24,
                  ring_count=12, location=(0, y + 1.05, z - 0.55))
    muzzle.scale = (1.15, 0.8, 0.8); apply_xform(muzzle)
    nose = prim("primitive_uv_sphere_add", "SHP_Sunny_FigNose_Blockout", "wood_dark", radius=0.28, segments=16,
                ring_count=8, location=(0, y + 1.75, z - 0.25))
    parts += [face, muzzle, nose]
    for sx in (-1, 1):
        eye = prim("primitive_uv_sphere_add", f"SHP_Sunny_FigEye_{'L' if sx < 0 else 'R'}_Blockout", "bone",
                   radius=0.45, segments=16, ring_count=8, location=(sx * 0.65, y + 1.0, z + 0.45))
        eye.scale = (0.85, 0.5, 1.0); apply_xform(eye)
        pupil = prim("primitive_uv_sphere_add", f"SHP_Sunny_FigPupil_{'L' if sx < 0 else 'R'}_Blockout", "black",
                     radius=0.22, segments=12, ring_count=6, location=(sx * 0.68, y + 1.22, z + 0.45))
        parts += [eye, pupil]
    return parts


# ---------------------------------------------------------------- rig: masts, yards, sails, nest, flag
def sail_mesh(name, w, h, billow, mat, origin, yaw=0.0, top_slope=0.0, nx=16, ny=14):
    """Billowed square sail hanging from its top edge at origin; billow toward +Y (forward)."""
    bm = bmesh.new()
    grid = []
    for j in range(ny + 1):
        v = j / ny
        row = []
        for i in range(nx + 1):
            u = i / nx
            x = (u - 0.5) * w
            z = -v * h + (u - 0.5) * w * math.tan(top_slope)
            bul = billow * math.sin(math.pi * u) * math.sin(math.pi * min(1.0, v * 0.9 + 0.1))
            row.append(bm.verts.new((x, bul, z)))
        grid.append(row)
    for j in range(ny):
        for i in range(nx):
            bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
    o = obj_from_bm(name, bm, mat)
    o.matrix_world = Matrix.Translation(origin) @ Matrix.Rotation(yaw, 4, "Z")
    apply_xform(o)
    return o


def build_rig():
    D = DIM
    parts = []
    my = D["mast_y"]
    mast = prim("primitive_cylinder_add", "SHP_Sunny_MainMast_Blockout", "wood", vertices=16, radius=D["mast_r"],
                depth=D["mast_top"] - 3.5, location=(0, my, (D["mast_top"] + 3.5) / 2))
    yard = prim("primitive_cylinder_add", "SHP_Sunny_MainYard_Blockout", "wood", vertices=12, radius=0.22,
                depth=D["yard_half"] * 2, location=(0, my + 0.35, D["yard_z"]), rotation=(0, math.pi / 2, 0))
    sail = sail_mesh("SHP_Sunny_MainSail_Blockout", D["sail_w"], D["sail_h"], D["sail_billow"], "canvas",
                     Vector((0, my + 0.45, D["yard_z"] - 0.1)))
    nest = prim("primitive_cylinder_add", "SHP_Sunny_CrowsNest_Blockout", "red", vertices=32, radius=D["nest_r"],
                depth=D["nest_h"], location=(0, my, D["nest_z"] + D["nest_h"] / 2))
    nest_trim = prim("primitive_torus_add", "SHP_Sunny_CrowsNestTrim_Blockout", "cream", major_radius=D["nest_r"] + 0.05,
                     minor_radius=0.12, location=(0, my, D["nest_z"] + D["nest_h"]))
    nest_roof = prim("primitive_cone_add", "SHP_Sunny_CrowsNestRoof_Blockout", "cream", vertices=32,
                     radius1=D["nest_r"] + 0.15, radius2=0.25, depth=0.6, location=(0, my, D["nest_z"] + D["nest_h"] + 0.3))
    pole = prim("primitive_cylinder_add", "SHP_Sunny_FlagPole_Blockout", "wood", vertices=8, radius=0.09,
                depth=2.4, location=(0, my, D["mast_top"] + 0.6))
    flag = sail_mesh("SHP_Sunny_Flag_Blockout", 3.0, 2.0, 0.3, "black", Vector((-1.55, my, D["mast_top"] + 1.75)), yaw=math.pi / 2)
    parts += [mast, yard, sail, nest, nest_trim, nest_roof, pole, flag]

    # mizzen: shorter aft mast with a sloped yard and red-striped sail (stripes = alternating strips)
    zy = D["mizzen_y"]
    mz = prim("primitive_cylinder_add", "SHP_Sunny_MizzenMast_Blockout", "wood", vertices=12, radius=0.28,
              depth=D["mizzen_top"] - 5.5, location=(0, zy, (D["mizzen_top"] + 5.5) / 2))
    slope = math.radians(24)
    myard = prim("primitive_cylinder_add", "SHP_Sunny_MizzenYard_Blockout", "wood", vertices=10, radius=0.14,
                 depth=6.0, location=(0, zy + 0.25, D["mizzen_top"] - 1.0), rotation=(0, math.pi / 2 - slope, 0))
    parts += [mz, myard]
    stripes = 7
    for k in range(stripes):
        w = 5.4 / stripes
        x0 = -2.7 + (k + 0.5) * w
        s = sail_mesh(f"SHP_Sunny_MizzenSail_{k}_Blockout", w, 6.4, 0.55,
                      "stripe_red" if k % 2 == 0 else "orange",
                      Vector((x0, zy + 0.32, D["mizzen_top"] - 1.1 + x0 * math.tan(slope))), nx=2, ny=10)
        parts.append(s)

    # rigging: stays to bow/stern, shrouds to the rails, rope ladder (port)
    top = Vector((0, my, D["mast_top"] - 0.6))
    parts.append(tube("SHP_Sunny_ForeStay_Blockout", [top, (0, D["head_y"] - 1.6, D["head_z"] + 2.6)], 0.05, "wood_dark"))
    parts.append(tube("SHP_Sunny_BackStay_Blockout", [top, (0, zy, D["mizzen_top"])], 0.05, "wood_dark"))
    for side in (-1, 1):
        for dy in (-1.2, 0.0, 1.2):
            q = hull_point((my + dy) / (D["L"] / 2), 0.0 if side < 0 else 1.0)
            parts.append(tube(f"SHP_Sunny_Shroud_{'P' if side < 0 else 'S'}_{int(dy * 10 + 20)}_Blockout",
                              [(0, my, D["nest_z"] - 0.2), (q.x - side * 0.2, q.y, q.z + 0.3)], 0.05, "wood_dark"))
    return parts


# ---------------------------------------------------------------- stern structures, hatch, railings
def build_superstructure():
    D = DIM
    parts = []
    t_st = -0.78
    zdk = deck_z(t_st)
    cab = prim("primitive_cube_add", "SHP_Sunny_SternCabin_Blockout", "wood", size=1, location=(0, -7.6, zdk + 1.3))
    cab.scale = (7.0, 3.6, 2.6); apply_xform(cab)
    cab2 = prim("primitive_cube_add", "SHP_Sunny_SternCabinUpper_Blockout", "wood", size=1, location=(0, -8.3, zdk + 3.3))
    cab2.scale = (5.2, 2.6, 1.6); apply_xform(cab2)
    # cylindrical turret with striped dome (reference: red/yellow dome with white trim, round windows)
    tur = prim("primitive_cylinder_add", "SHP_Sunny_Turret_Blockout", "cream", vertices=32, radius=1.6, depth=1.8,
               location=(1.6, -8.4, zdk + 5.0))
    parts += [cab, cab2, tur]
    for k in range(8):
        dome = prim("primitive_uv_sphere_add", f"SHP_Sunny_TurretDome_{k}_Blockout", "stripe_red" if k % 2 == 0 else "yellow",
                    radius=1.7, segments=8, ring_count=8, location=(1.6, -8.4, zdk + 5.9))
        # keep one 45° wedge of the upper hemisphere per stripe
        bm = bmesh.new(); bm.from_mesh(dome.data)
        a0, a1 = k * math.tau / 8, (k + 1) * math.tau / 8
        kill = [v for v in bm.verts if v.co.z < -0.01 or not (a0 - 1e-3 <= (math.atan2(v.co.y, v.co.x) % math.tau) <= a1 + 1e-3)]
        bmesh.ops.delete(bm, geom=kill, context="VERTS")
        bm.to_mesh(dome.data); bm.free()
        parts.append(dome)
    rail_tur = prim("primitive_torus_add", "SHP_Sunny_TurretTrim_Blockout", "cream", major_radius=1.75, minor_radius=0.12,
                    location=(1.6, -8.4, zdk + 5.9))
    parts.append(rail_tur)
    # windows on the cabin (dark blue glass blocks)
    for i in range(4):
        w = prim("primitive_cube_add", f"SHP_Sunny_CabinWindow_{i}_Blockout", "glass", size=1,
                 location=(-2.4 + i * 1.6, -5.75, zdk + 1.5))
        w.scale = (0.7, 0.1, 0.9); apply_xform(w)
        parts.append(w)
    # side hatch wheel (black ring + red/brown door), port and starboard
    for side in (-1, 1):
        q = hull_point(D["hatch_y"] / (D["L"] / 2), 0.12 if side < 0 else 0.88)
        loc = (q.x + side * 0.25, D["hatch_y"], D["hatch_z"])
        ring = prim("primitive_torus_add", f"SHP_Sunny_Hatch_{'P' if side < 0 else 'S'}_Blockout", "black",
                    major_radius=D["hatch_r"], minor_radius=0.38, location=loc, rotation=(0, math.pi / 2, 0))
        door = prim("primitive_cylinder_add", f"SHP_Sunny_HatchDoor_{'P' if side < 0 else 'S'}_Blockout", "red",
                    vertices=32, radius=D["hatch_r"] - 0.3, depth=0.2, location=loc, rotation=(0, math.pi / 2, 0))
        parts += [ring, door]
    return parts


# ---------------------------------------------------------------- build all
hull, deck, TS = build_hull()
parts = [hull, deck] + build_bands(TS) + build_figurehead() + build_rig() + build_superstructure()

# preview water plane + review renders
bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, 0))
sea = bpy.context.active_object
sea.name = "TST_Preview_Sea"
sea.data.materials.append(MATS["ocean"])
rp.link_only(sea, PREV)

rp.report(list(COL.all_objects), "SHP_Sunny_Blockout", out_json=os.path.join(rp.RENDERS_DIR, "stage2", "blockout_report.json"))
rp.save_blend(os.path.join(rp.SOURCE_DIR, "ship", "SHP_Sunny_Blockout.blend"))

rp.setup_preview_render(res=(736, 1104), samples=32)
rp_lighting.apply("day")
OUT = os.path.join(rp.RENDERS_DIR, "stage2")
# match the reference: port-bow 3/4, camera low, ship centred, portrait
rp.look_at_camera("CAM_RefMatch", (-17.0, 33.0, 3.4), (-0.4, 0.5, 9.0), lens=27)
rp.render_to(os.path.join(OUT, "blockout_refmatch.png"))
for name, loc, tgt, lens in (("side", (-46, 0, 6), (0, 0, 6), 35), ("front", (0, 46, 7), (0, 0, 7), 35),
                             ("top", (0, 0.01, 60), (0, 0, 0), 35), ("stern34", (24, -30, 9), (0, -2, 6), 30)):
    rp.look_at_camera(f"CAM_{name}", loc, tgt, lens=lens)
    rp.render_to(os.path.join(OUT, f"blockout_{name}.png"))
