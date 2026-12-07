"""
Stage 2b — Thousand Sunny DETAIL model (editable source, Stage-1 master materials).

    blender -b --factory-startup -P sunny_detail.py [-- --no-render]

Writes assets/blender/source/ship/SHP_Sunny.blend (collection SRC_SHP_Sunny) + renders/stage2/detail_*.png
UVs: 'UVMap' = world-scaled tiling for kit materials (hull: U along the ship so planks run fore-aft;
sails/flag: 0..1 for decals). Baking to atlases + export happen in 2c.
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
sys.path.insert(0, HERE)
import rp_common as rp  # noqa: E402
import rp_materials as rpm  # noqa: E402
import rp_lighting  # noqa: E402
from sunny_params import DIM, PAL, half_width, rail_z, walk_z, keel_z, band_z, hull_point, side_point_at_z, outward  # noqa: E402

ARGS = rp.script_args()
rp.reset_scene()
SRC = rp.get_collection("SRC_SHP_Sunny")
PREV = rp.get_collection("PREVIEW_Only")
L2 = DIM["L"] / 2

# ---------------------------------------------------------------- materials (Stage-1 masters)
M = {
    "paint_red": rpm.paint("M_SHP_PaintRed", PAL["red"], wear=0.12),
    "paint_cream": rpm.paint("M_SHP_PaintCream", PAL["cream"], wear=0.03, wood_kit="Wood_Trim"),
    "paint_yellow": rpm.paint("M_SHP_PaintYellow", PAL["yellow"], wear=0.0, wood_kit="Wood_Trim"),
    "paint_yellow_light": rpm.paint("M_SHP_PaintYellowLight", PAL["yellow_light"], wear=0.0, wood_kit="Wood_Trim"),
    "paint_muzzle": rpm.paint("M_SHP_PaintMuzzle", PAL["muzzle"], wear=0.0, wood_kit="Wood_Trim"),
    "paint_orange": rpm.paint("M_SHP_PaintOrange", PAL["orange"], wear=0.0, wood_kit="Wood_Trim"),
    "paint_petal_light": rpm.paint("M_SHP_PaintPetalLight", PAL["petal_light"], wear=0.0, wood_kit="Wood_Trim"),
    "paint_bone": rpm.paint("M_SHP_PaintBone", PAL["bone"], wear=0.0, wood_kit="Wood_Trim"),
    "paint_black": rpm.paint("M_SHP_PaintBlack", PAL["black"], wear=0.12),
    "paint_plate": rpm.paint("M_SHP_PaintPlate", PAL["plate"], wear=0.1),
    "paint_nose": rpm.paint("M_SHP_PaintNose", PAL["nose"], wear=0.0, wood_kit="Wood_Trim"),
    "wood_hull": rpm.kit("M_SHP_WoodHull", "Wood_Hull"),
    "wood_trim": rpm.kit("M_SHP_WoodTrim", "Wood_Trim"),
    "wood_mast": rpm.kit("M_SHP_WoodMast", "Wood_Mast"),
    "lawn": rpm.kit("M_SHP_Lawn", "Grass"),
    # sails/flag use 0..1 UVs (decal space), so the canvas weave gets its own tiling factor
    "sail_main": rpm.decal_over(rpm.kit("M_SHP_SailMain", "Canvas", tiling=12.0, double_sided=True),
                                os.path.join(rp.TEX_SOURCE_DIR, "ship", "T_SHP_JollyRoger_Sail_DECAL.png"),
                                rect=(0.08, 0.1, 0.92, 0.98)),
    "flag": rpm.decal_over(rpm.kit("M_SHP_Flag", "Canvas", tiling=3.0, tint="#2a2a2e", double_sided=True),
                           os.path.join(rp.TEX_SOURCE_DIR, "ship", "T_SHP_JollyRoger_Flag_DECAL.png"),
                           rect=(0.2, 0.05, 0.8, 0.95)),
    "stripe_red": rpm.kit("M_SHP_StripeRed", "Canvas", tiling=5.0, tint=PAL["stripe_red"], double_sided=True),
    "stripe_dark": rpm.kit("M_SHP_StripeDark", "Canvas", tiling=5.0, tint=PAL["stripe_dark"], double_sided=True),
    "rope": rpm.kit("M_SHP_Rope", "Rope"),
    "bark": rpm.kit("M_SHP_Bark", "Bark"),
    "leaves": rpm.kit("M_SHP_Leaves", "Grass", tint="#5f9e3c"),
    "soil": rpm.kit("M_SHP_Soil", "Sand", tint="#6b4a2e"),
    "gold": rpm.metal("M_SHP_Gold", PAL["gold"], roughness=0.3, grunge=0.12),
    "iron": rpm.metal("M_SHP_Iron", "#4a4a52", roughness=0.5, grunge=0.25),
    "glass": rp.make_material("M_SHP_Glass", base=(0.02, 0.06, 0.12), roughness=0.08, double_sided=True),
}
# tiling (metres per texture tile) per material, used for world-scaled UVs
# stern deckhouse (shared by stern build + mizzen footing)
HOUSE = {"yc": -6.5, "w": 7.0, "d": 4.2, "h": 2.6}
HOUSE["base"] = walk_z((HOUSE["yc"] + HOUSE["d"] / 2) / (DIM["L"] / 2))
HOUSE["roof"] = HOUSE["base"] + HOUSE["h"] + 0.17
TILE = {"bark": 0.8, "leaves": 1.2, "soil": 1.0, "wood_hull": 1.6, "wood_trim": 1.0, "wood_mast": 1.2, "lawn": 2.0, "rope": 0.3, "gold": 0.4, "iron": 0.5}
STATS = {}


# ---------------------------------------------------------------- helpers
def link(o):
    for c in list(o.users_collection):
        c.objects.unlink(o)
    SRC.objects.link(o)
    return o


def new_obj(name, bm, mats, smooth_angle=45.0):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    SRC.objects.link(o)
    for k in mats:
        me.materials.append(M[k])
    if smooth_angle:
        rp.shade_smooth(o, smooth_angle)
    return o


def finish(o, tile=1.0, uv=True, smooth_angle=None, allow_nonmanifold=False):
    """World-scaled smart UVs + optional smoothing; marks lint exemptions for open/non-manifold parts."""
    if uv:
        rpm.smart_uv(o, "UVMap", angle=60, margin=0.003, make_active=True)
        rpm.uv_world_scale(o, tile, "UVMap")
    if smooth_angle:
        rp.shade_smooth(o, smooth_angle)
    if allow_nonmanifold:
        o["rp_allow_nonmanifold"] = True
    return o


def apply_xform(o):
    """Bake loc/rot/scale into the mesh. Uses matrix_basis: matrix_world is NOT refreshed after setting
    .location/.scale until a depsgraph update (verified bug: parts stayed at the origin / unit scale)."""
    o.data.transform(o.matrix_basis.copy())
    o.matrix_basis = Matrix.Identity(4)
    return o


def prim(op, name, mat, **kw):
    getattr(bpy.ops.mesh, op)(**kw)
    o = bpy.context.active_object
    o.name = o.data.name = name
    link(o)
    o.data.materials.append(M[mat])
    return o


def tube(name, pts, radius, mat, segs=12, radii=None, cyclic=False, profile=(1.0, 1.0), tile=None, res=None):
    """Sweep a circle along points (Catmull-like smooth via NURBS order 3). radii: per-point taper."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("NURBS")
    sp.points.add(len(pts) - 1)
    for i, (p, c) in enumerate(zip(sp.points, pts)):
        p.co = (*c, 1)
        p.radius = radii[i] if radii else 1.0
    sp.order_u = 3
    sp.use_endpoint_u = not cyclic
    sp.use_cyclic_u = cyclic
    sp.resolution_u = res or 4
    cu.bevel_depth = radius
    cu.bevel_resolution = max(1, segs // 4 - 1)
    cu.use_fill_caps = not cyclic
    co = bpy.data.objects.new(name + "_crv", cu)
    bpy.context.scene.collection.objects.link(co)
    co.scale = (1, 1, 1)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(co.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(co)
    bpy.data.curves.remove(cu)
    o = bpy.data.objects.new(name, me)
    SRC.objects.link(o)
    me.materials.append(M[mat])
    for p in me.polygons:
        p.use_smooth = True
    return finish(o, tile or TILE.get(mat, 1.0), allow_nonmanifold=True)


def metaball_mesh(name, elems, voxel, mat, target_tris=None, smooth_iters=3, threshold=0.6):
    """Organic union of ellipsoids/balls -> voxel remesh -> smooth -> decimate.
    elems: (center, radius, (sx, sy, sz) or None)."""
    mb = bpy.data.metaballs.new(name + "_mb")
    mb.resolution = mb.render_resolution = voxel
    mb.threshold = threshold
    for c, r, size in elems:
        e = mb.elements.new()
        e.co = c
        e.radius = r
        e.stiffness = 2.0
        if size:
            e.type = "ELLIPSOID"
            e.size_x, e.size_y, e.size_z = size
    mo = bpy.data.objects.new(name + "_mb", mb)
    bpy.context.scene.collection.objects.link(mo)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(mo.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(mo)
    bpy.data.metaballs.remove(mb)
    o = bpy.data.objects.new(name, me)
    SRC.objects.link(o)
    rem = o.modifiers.new("Remesh", "REMESH"); rem.mode = "VOXEL"; rem.voxel_size = voxel * 0.6
    sm = o.modifiers.new("Smooth", "SMOOTH"); sm.factor = 0.6; sm.iterations = smooth_iters
    rp.apply_all_modifiers(o)
    if target_tris:
        n = len(o.data.polygons) * 2
        if n > target_tris:
            d = o.modifiers.new("Decimate", "DECIMATE"); d.ratio = target_tris / n
            rp.apply_all_modifiers(o)
    me = o.data
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(M[mat])
    return finish(o, TILE.get(mat, 0.8))


def lathe(name, profile, mat_fn, segs=32, cap_top=True):
    """Revolve (radius, z) profile around Z. mat_fn(i_ring) -> material index per ring band."""
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        rings.append([bm.verts.new((r * math.cos(a), r * math.sin(a), z)) for a in
                      (k / segs * math.tau for k in range(segs))])
    for i in range(len(rings) - 1):
        for k in range(segs):
            f = bm.faces.new((rings[i][k], rings[i][(k + 1) % segs], rings[i + 1][(k + 1) % segs], rings[i + 1][k]))
            f.material_index = mat_fn(i)
    if cap_top and profile[-1][0] > 1e-4:
        bm.faces.new(rings[-1])
    if profile[0][0] > 1e-4:
        bm.faces.new(list(reversed(rings[0])))
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return bm


def instance_group(name, mesh_obj, matrices, parent=None):
    """Linked duplicates sharing one mesh under an empty -> EXT_mesh_gpu_instancing on export."""
    root = bpy.data.objects.new(name, None)
    SRC.objects.link(root)
    if parent:
        root.parent = parent
    for i, m in enumerate(matrices):
        o = bpy.data.objects.new(f"{name}_{i:03d}", mesh_obj.data)
        o.matrix_world = m
        o.parent = root
        SRC.objects.link(o)
    bpy.data.objects.remove(mesh_obj)
    return root


def frame_on_hull(p, n, up=Vector((0, 0, 1))):
    """Matrix placing local +Z along hull normal n at point p (for studs, hatches, emblems)."""
    z = n.normalized()
    x = up.cross(z).normalized()
    y = z.cross(x)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = p
    return m


# ---------------------------------------------------------------- HULL (outer skin + bulwark + deck)
def hull_ring(t, M_out=72):
    """Ring of points: port deck edge → port bulwark inner top → outer hull (port rail→keel→stbd rail)
    → stbd bulwark inner top → stbd deck edge. Returns list of (Vector, kind)."""
    pr, ps = hull_point(t, 0.0), hull_point(t, 1.0)
    w = abs(pr.x)
    tb = min(DIM["bulwark_t"], 0.45 * w)
    wz = walk_z(t)
    ring = [(Vector((pr.x + tb, pr.y, wz)), "wall"), (Vector((pr.x + tb, pr.y, pr.z - 0.02)), "wall")]
    for j in range(M_out):
        u = j / (M_out - 1)
        ring.append((hull_point(t, u), "out"))
    ring += [(Vector((ps.x - tb, ps.y, ps.z - 0.02)), "wall"), (Vector((ps.x - tb, ps.y, wz)), "wall")]
    return ring


def build_hull(stations=120):
    # cosine spacing: denser stations at bow and stern where curvature is high
    ts = [-math.cos(math.pi * i / (stations - 1)) for i in range(stations)]
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    rows, girth = [], []
    for t in ts:
        ring = hull_ring(t)
        rows.append([(bm.verts.new(p), kind) for p, kind in ring])
        g = [0.0]
        for a, b in zip(ring[:-1], ring[1:]):
            g.append(g[-1] + (b[0] - a[0]).length)
        girth.append(g)
    tile = TILE["wood_hull"]
    for i in range(stations - 1):
        for j in range(len(rows[i]) - 1):
            vs = (rows[i][j][0], rows[i][j + 1][0], rows[i + 1][j + 1][0], rows[i + 1][j][0])
            try:
                f = bm.faces.new(vs)
            except ValueError:
                continue
            kinds = {rows[i][j][1], rows[i][j + 1][1]}
            c = f.calc_center_median()
            t = c.y / L2
            if "wall" in kinds:
                f.material_index = 2  # bulwark (inner wall / top)
            else:
                f.material_index = 1 if c.z > band_z(t) else 0
            uvs = ((i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j))
            for loop, (ii, jj) in zip(f.loops, uvs):
                loop[uvl].uv = (rows[ii][jj][0].co.y / tile, girth[ii][jj] / tile)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.004)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=0.001)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    hull = new_obj("SHP_Sunny_Hull", bm, ["wood_hull", "paint_red", "wood_trim"], smooth_angle=50)
    hull["rp_allow_nonmanifold"] = True  # open at the deck edge by design (deck is a separate mesh)

    # deck: quads between port/stbd deck edges; lawn amidships
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    rows = []
    for t in ts:
        r = hull_ring(t)
        rows.append((bm.verts.new(r[0][0]), bm.verts.new(r[-1][0])))
    for i in range(stations - 1):
        vs = (rows[i][0], rows[i + 1][0], rows[i + 1][1], rows[i][1])
        try:
            f = bm.faces.new(vs)
        except ValueError:
            continue
        c = f.calc_center_median()
        f.material_index = 1 if -4.2 < c.y < 3.6 else 0
        for loop in f.loops:
            loop[uvl].uv = (loop.vert.co.y / TILE["wood_hull"], loop.vert.co.x / TILE["wood_hull"])
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.004)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=0.001)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    for f in bm.faces:  # deck must face up
        if f.normal.z < 0:
            f.normal_flip()
    deck = new_obj("SHP_Sunny_Deck", bm, ["wood_hull", "lawn"], smooth_angle=30)
    deck["rp_allow_nonmanifold"] = True
    return hull, deck, ts


# ---------------------------------------------------------------- cream rolls, bands, scrolls, studs
def build_trim(ts):
    out = []
    # rail roll: closed loop on top of the bulwark (port stern→bow, stbd bow→stern)
    pts = []
    for t in ts[3:-2]:
        p = hull_point(t, 0.0)
        pts.append((p.x + DIM["bulwark_t"] * 0.5, p.y, p.z + DIM["rail_r"] * 0.55))
    for t in reversed(ts[3:-2]):
        p = hull_point(t, 1.0)
        pts.append((p.x - DIM["bulwark_t"] * 0.5, p.y, p.z + DIM["rail_r"] * 0.55))
    out.append(tube("SHP_Sunny_RailRoll", pts[::2], DIM["rail_r"], "paint_cream", segs=16, cyclic=True, tile=0.9, res=6))

    for side, tag in ((-1, "Port"), (1, "Stbd")):
        # lower band along the red panel edge
        pts = []
        for t in ts:
            if -0.93 < t < 0.9:
                q = side_point_at_z(t, side, band_z(t))
                n = outward(t, side)
                pts.append(tuple(q + n * 0.18))
        out.append(tube(f"SHP_Sunny_LowerBand_{tag}", pts[::2], 0.32, "paint_cream", segs=12, tile=0.9, res=6))
        # scrolls: rail roll turns down and curls (bow shoulder) + mid-hull volute above the hatch
        for t_s, r0, label in ((0.66, 1.15, "Bow"), (0.02, 0.95, "Mid")):
            q = side_point_at_z(t_s, side, rail_z(t_s) - 1.25 * r0)
            n = outward(t_s, side)
            fwd = Vector((0, 1, 0))
            sp, radii = [], []
            N = 46
            for i in range(N):
                a = math.pi / 2 + i / (N - 1) * 1.75 * math.tau
                r = r0 * (1 - 0.82 * i / (N - 1))
                p = q + n * (0.2 + 0.1 * i / N) + fwd * math.cos(a) * r * (-1 if label == "Bow" else 1) + Vector((0, 0, math.sin(a) * r))
                sp.append(tuple(p))
                radii.append(1.0 - 0.65 * i / (N - 1))
            out.append(tube(f"SHP_Sunny_Scroll_{tag}_{label}", sp, 0.3, "paint_cream", segs=12, radii=radii, tile=0.9, res=5))

    # gold studs (instanced) along the red panel
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.3, segments=20, ring_count=10)
    stud = bpy.context.active_object
    stud.name = stud.data.name = "SHP_Sunny_Stud"
    stud.scale = (1, 1, 0.55)
    apply_xform(stud)
    stud.data.materials.append(M["gold"])
    rp.shade_smooth(stud, 60)
    finish(stud, 0.4)
    mats = []
    for side in (-1, 1):
        for k in range(10):
            t = -0.6 + k * 0.125
            z = band_z(t) + 0.85
            q = side_point_at_z(t, side, z)
            mats.append(frame_on_hull(q + outward(t, side) * 0.05, outward(t, side)))
    out.append(instance_group("SHP_Sunny_Studs", stud, mats))
    return out


# ---------------------------------------------------------------- FIGUREHEAD
def petal(name, a, r0, length, base_w, thick, y, z, mat, curl=0.35, mat2=None):
    """Bevelled sun-ray petal in the face plane, tips curling back. Built as two half-solids split on the
    midline so the reference's two-tone (light leading half) has a clean straight seam."""
    d = Vector((math.cos(a), 0, math.sin(a)))
    nrm = Vector((-math.sin(a), 0, math.cos(a)))
    c = Vector((0, y, z))
    K = 10
    bm = bmesh.new()
    for half, sgn in ((0, -1), (1, 1)):
        outline = [c + d * r0]                                   # midline base
        for i in range(K + 1):
            s_ = i / K
            wdt = base_w / 2 * (1 - s_) * (1 + 0.35 * math.sin(math.pi * s_))
            outline.append(c + d * (r0 + s_ * length) + nrm * sgn * wdt)
        # (tip and base are the only midline points: collinear midline points made zero-area
        #  triangles → non-manifold edges after triangulation)
        if sgn < 0:
            outline.reverse()
        vf = [bm.verts.new(p + Vector((0, thick / 2, 0))) for p in outline]
        f = bm.faces.new(vf)
        f.material_index = half if mat2 else 0
        ext = bmesh.ops.extrude_face_region(bm, geom=[f])
        vb = [e for e in ext["geom"] if isinstance(e, bmesh.types.BMVert)]
        for fe in ext["geom"]:
            if isinstance(fe, bmesh.types.BMFace):
                fe.material_index = half if mat2 else 0
        bmesh.ops.translate(bm, verts=vb, vec=(0, -thick, 0))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    # uniform tessellation before curling: fan-triangulated n-gons gave long thin triangles that shaded
    # as light/dark facets once bent (verified in close-up renders)
    bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method="BEAUTY", ngon_method="BEAUTY")
    for _ in range(3):
        long_edges = [e for e in bm.edges if e.calc_length() > 0.28]
        if not long_edges:
            break
        bmesh.ops.subdivide_edges(bm, edges=long_edges, cuts=1, use_grid_fill=False)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method="BEAUTY", ngon_method="BEAUTY")
    wire = [e for e in bm.edges if not e.link_faces]          # subdivision can leave face-less edges
    if wire:
        bmesh.ops.delete(bm, geom=wire, context="EDGES")
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
    for v in bm.verts:  # curl tips backward (−Y) with distance from the face centre
        rr = (Vector((v.co.x, 0, v.co.z - z))).length
        v.co.y -= curl * max(0.0, rr - r0) ** 1.6 / max(length, 1e-3)
    o = new_obj(name, bm, [mat] + ([mat2] if mat2 else []), smooth_angle=50)
    return finish(o, 0.8)


def build_figurehead():
    y, z = DIM["head_y"], DIM["head_z"]
    parts = []
    # dark disc + gold rim + rivets
    bm = lathe("plate", [(0.0, -0.25), (DIM["plate_r"] - 0.08, -0.25), (DIM["plate_r"], -0.17), (DIM["plate_r"], 0.17),
                         (DIM["plate_r"] - 0.08, 0.25), (0.0, 0.25)], lambda i: 0, segs=64)
    plate = new_obj("SHP_Sunny_FigPlate", bm, ["paint_plate"], smooth_angle=35)
    plate.matrix_world = Matrix.Translation((0, y - 1.35, z)) @ Matrix.Rotation(math.pi / 2, 4, "X")
    parts.append(finish(apply_xform(plate), 0.8))
    rim = prim("primitive_torus_add", "SHP_Sunny_FigRim", "gold", major_radius=DIM["plate_r"] + 0.12, minor_radius=0.34,
               major_segments=96, minor_segments=16, location=(0, y - 1.1, z), rotation=(math.pi / 2, 0, 0))
    rim.scale = (1, 1, 0.75)
    apply_xform(rim)
    rp.shade_smooth(rim, 60)
    parts.append(finish(rim, 0.4))
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.16, segments=16, ring_count=8)
    rv = bpy.context.active_object
    rv.name = rv.data.name = "SHP_Sunny_FigRivet"
    rv.data.materials.append(M["gold"])
    rp.shade_smooth(rv, 60)
    finish(rv, 0.4)
    mats = []
    for k in range(16):
        a = k / 16 * math.tau
        p = Vector((math.cos(a) * (DIM["plate_r"] + 0.12), y - 1.02, z + math.sin(a) * (DIM["plate_r"] + 0.12)))
        mats.append(Matrix.Translation(p))
    parts.append(instance_group("SHP_Sunny_FigRivets", rv, mats))

    # crossed bones (organic: shaft + double knuckles, voxel-unioned)
    for k, ang in enumerate((math.radians(38), math.radians(142))):
        dvec = Vector((math.cos(ang), 0, math.sin(ang)))
        perp = Vector((-math.sin(ang), 0, math.cos(ang)))
        c = Vector((0, y - 0.75, z))
        el = []
        Lb = DIM["bone_len"]
        n = 22
        for i in range(n + 1):
            s = -0.5 + i / n
            r = 0.40 + 0.12 * abs(s * 2) ** 4          # flares toward the ends
            el.append((c + dvec * s * Lb, r, None))
        for sgn in (-1, 1):
            for off in (-0.42, 0.42):
                el.append((c + dvec * sgn * (Lb / 2 + 0.15) + perp * off, 0.66, None))
        parts.append(metaball_mesh(f"SHP_Sunny_FigBone_{k}", el, 0.09, "paint_bone", target_tris=7000))

    # mane petals: orange outer ring + yellow inner ring (in front), curled tips
    # mane base: shallow orange dome behind the face so the petals hug the face (no plate gap)
    fr0 = DIM["face_r"]
    bm = lathe("manebase", [(0.0, 0.0), (fr0 * 0.6, -0.05), (fr0 + 0.55, -0.35), (fr0 + 0.6, -0.55), (0.0, -0.55)], lambda i: 0, segs=48)
    mb = new_obj("SHP_Sunny_FigManeBase", bm, ["paint_orange"], smooth_angle=40)
    mb.matrix_world = Matrix.Translation((0, y - 0.35, z)) @ Matrix.Rotation(-math.pi / 2, 4, "X")
    parts.append(finish(apply_xform(mb), 0.8))
    # single ring of 10 broad two-tone petals behind the face (reference), tips curling back
    for i in range(10):
        a = i / 10 * math.tau + math.pi / 2
        parts.append(petal(f"SHP_Sunny_FigMane_{i:02d}", a, DIM["face_r"] * 0.9, 2.7, 2.05, 0.32,
                           y - 0.6 + (0.06 if i % 2 else 0.0), z, "paint_orange", curl=0.5, mat2="paint_petal_light"))
        # ↑ alternate petals staggered 6 cm in depth: overlapping coplanar bases z-fought

    # face: round head (flattened front-back) + cheeks + subtle brow. Every feature is placed on the
    # actual front surface (surf) so the layout scales with DIM["face_r"].
    fr = DIM["face_r"]
    k = fr / 1.95
    fd = fr * 0.78

    def surf(x, zz):
        return fd * math.sqrt(max(0.0, 1 - (x / fr) ** 2 - (zz / (fr * 0.97)) ** 2))

    face = metaball_mesh("SHP_Sunny_FigFace", [
        (Vector((0, y, z)), fr, (1.0, 0.78, 0.97)),
        (Vector((-0.95 * k, y + surf(0.95 * k, -0.55 * k) * 0.55, z - 0.55 * k)), 0.9 * k, (1.0, 0.8, 0.85)),
        (Vector((0.95 * k, y + surf(0.95 * k, -0.55 * k) * 0.55, z - 0.55 * k)), 0.9 * k, (1.0, 0.8, 0.85)),
        (Vector((0, y + surf(0, 0.75 * k) * 0.45, z + 0.75 * k)), 0.55 * k, (1.3, 0.5, 0.4)),
    ], 0.07, "paint_yellow", target_tris=14000)
    parts.append(face)
    mz = -0.62 * k                                   # muzzle height
    my_ = y + surf(0.45 * k, mz) - 0.1               # muzzle pad centres sit just under the face surface
    muzzle = metaball_mesh("SHP_Sunny_FigMuzzle", [
        (Vector((0, my_, z + mz)), 0.78 * k, (1.35, 0.85, 0.85)),           # one rounded snout
        (Vector((0, my_ - 0.2, z + mz - 0.42 * k)), 0.45 * k, (1.1, 0.8, 0.6)),  # chin
    ], 0.05, "paint_muzzle", target_tris=9000)
    parts.append(muzzle)
    front = my_ + 0.78 * k * 0.85 * 0.95             # muzzle front
    nose = metaball_mesh("SHP_Sunny_FigNose", [
        (Vector((0, front - 0.02, z + mz + 0.44 * k)), 0.36 * k, (1.3, 0.8, 0.85)),
        (Vector((0, front - 0.1, z + mz + 0.22 * k)), 0.2 * k, None),
    ], 0.03, "paint_nose", target_tris=2500)
    parts.append(nose)
    smile = [(x, front - 0.08 - 0.25 * (x / (0.6 * k)) ** 2, z + mz - 0.05 * k - 0.18 * k * math.cos(x / k * 2.0)) for x in
             [(i / 12 * 1.2 - 0.6) * k for i in range(13)]]
    parts.append(tube("SHP_Sunny_FigMouth", smile, 0.06 * k, "paint_nose", segs=8, tile=0.3))
    for sx, tag in ((-1, "L"), (1, "R")):
        ex, ez = sx * 0.72 * k, 0.42 * k
        ey = y + surf(ex, ez)
        eye = metaball_mesh(f"SHP_Sunny_FigEye_{tag}", [
            (Vector((ex, ey - 0.12, z + ez)), 0.48 * k, (0.9, 0.5, 1.1))], 0.03, "paint_bone", target_tris=2500)
        pupil = metaball_mesh(f"SHP_Sunny_FigPupil_{tag}", [
            (Vector((ex - sx * 0.02, ey + 0.06, z + ez - 0.04 * k)), 0.28 * k, (0.85, 0.45, 1.0))], 0.025, "paint_black", target_tris=1500)
        glint = prim("primitive_uv_sphere_add", f"SHP_Sunny_FigGlint_{tag}", "paint_bone", radius=0.08 * k, segments=12,
                     ring_count=6, location=(ex - sx * 0.1 * k, ey + 0.2, z + ez + 0.08 * k))
        parts += [eye, pupil, finish(glint, 0.3, smooth_angle=60)]
    return parts


# ---------------------------------------------------------------- RIG: masts, yards, sails, crow's nest, flag
def tapered_pole(name, z0, z1, r0, r1, mat, segs=20, axis="Z"):
    prof = [(0.0, z0), (r0, z0)] + [(r0 + (r1 - r0) * i / 8, z0 + (z1 - z0) * i / 8) for i in range(1, 9)] + [(r1 * 0.8, z1 + 0.05), (0.0, z1 + 0.08)]
    bm = lathe(name, prof, lambda i: 0, segs=segs)
    o = new_obj(name, bm, [mat], smooth_angle=50)
    return o


def sail_grid(name, w, h, nx, ny, shape_fn, mats, mat_fn=None):
    """Grid sail; UV 0..1 (decal space); shape_fn(u, v) -> Vector local position."""
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    grid = [[bm.verts.new(shape_fn(i / nx, j / ny)) for i in range(nx + 1)] for j in range(ny + 1)]
    for j in range(ny):
        for i in range(nx):
            f = bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
            for loop, (ii, jj) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))):
                loop[uvl].uv = (ii / nx, 1 - jj / ny)
            if mat_fn:
                f.material_index = mat_fn((i + 0.5) / nx, (j + 0.5) / ny)
    o = new_obj(name, bm, mats, smooth_angle=60)
    o["rp_allow_nonmanifold"] = True
    return o


def build_rig():
    D = DIM
    parts = []
    my = D["mast_y"]
    base_z = walk_z(my / L2)
    mast = tapered_pole("SHP_Sunny_MainMast", base_z - 0.3, D["mast_top"], D["mast_r"], D["mast_r"] * 0.62, "wood_mast", segs=24)
    mast.location = (0, my, 0)
    parts.append(finish(apply_xform(mast), TILE["wood_mast"]))
    # iron bands
    for k, zb in enumerate([base_z + 1.2 + i * 2.4 for i in range(6)]):
        r = D["mast_r"] * (1 - 0.38 * (zb - base_z) / (D["mast_top"] - base_z)) + 0.04
        b = prim("primitive_torus_add", f"SHP_Sunny_MastBand_{k}", "iron", major_radius=r, minor_radius=0.06,
                 major_segments=32, minor_segments=8, location=(0, my, zb))
        b.scale = (1, 1, 1.8)
        parts.append(finish(apply_xform(b), 0.5, smooth_angle=60))
    # main yard (tapered both ends) + rope lashings
    yard = tapered_pole("SHP_Sunny_MainYard", 0.0, D["yard_half"], 0.26, 0.15, "wood_mast", segs=16)
    yard2 = tapered_pole("SHP_Sunny_MainYardB", 0.0, D["yard_half"], 0.26, 0.15, "wood_mast", segs=16)
    yard.matrix_world = Matrix.Translation((0, my + 0.55, D["yard_z"])) @ Matrix.Rotation(math.pi / 2, 4, "Y")
    yard2.matrix_world = Matrix.Translation((0, my + 0.55, D["yard_z"])) @ Matrix.Rotation(-math.pi / 2, 4, "Y")
    apply_xform(yard); apply_xform(yard2)
    yard2.name = "SHP_Sunny_MainYardB"
    parts += [finish(yard, TILE["wood_mast"]), finish(yard2, TILE["wood_mast"])]
    # sail: billowed canvas with soft vertical seams; fringe loops along the head
    W, H, Bl = D["sail_w"], D["sail_h"], D["sail_billow"]

    def sail_shape(u, v):
        x = (u - 0.5) * W * (1 - 0.06 * v)            # slight taper toward the foot
        zz = -v * H
        bul = Bl * math.sin(math.pi * u) ** 0.9 * math.sin(math.pi * min(1.0, 0.12 + v * 0.88)) ** 0.8
        seam = 0.035 * math.cos(u * 16 * math.pi) * math.sin(math.pi * v)
        return Vector((x, my + 0.62 + bul + seam, D["yard_z"] - 0.2 + zz))
    sail = sail_grid("SHP_Sunny_MainSail", W, H, 48, 40, sail_shape, ["sail_main"])
    parts.append(sail)
    rp.shade_smooth(sail, 80)
    # fringe loops (instanced torus) tying the sail head to the yard
    bpy.ops.mesh.primitive_torus_add(major_radius=0.2, minor_radius=0.045, major_segments=16, minor_segments=6)
    loop = bpy.context.active_object
    loop.name = loop.data.name = "SHP_Sunny_SailLoop"
    loop.data.materials.append(M["rope"])
    rp.shade_smooth(loop, 60)
    finish(loop, 0.3)
    mats = [Matrix.Translation((-W / 2 + 0.3 + i * (W - 0.6) / 25, my + 0.58, D["yard_z"] - 0.05)) @ Matrix.Rotation(math.pi / 2, 4, "Y")
            for i in range(26)]
    parts.append(instance_group("SHP_Sunny_SailLoops", loop, mats))

    # crow's nest: banded drum (red/cream), window band, trims, roof, finial, platform underside
    nz, nr, nh = D["nest_z"], D["nest_r"], D["nest_h"]
    prof = [(0.35, nz - 0.6), (nr * 0.9, nz - 0.08), (nr, nz), (nr, nz + 0.45), (nr, nz + 0.75), (nr, nz + 1.15),
            (nr, nz + nh), (nr + 0.12, nz + nh + 0.06), (nr + 0.12, nz + nh + 0.18), (0.3, nz + nh + 0.75), (0.0, nz + nh + 0.85)]
    bands = {0: 0, 1: 0, 2: 1, 3: 2, 4: 1, 5: 0, 6: 0, 7: 0, 8: 0, 9: 0}
    bm = lathe("nest", prof, lambda i: bands.get(i, 0), segs=40)
    nest = new_obj("SHP_Sunny_CrowsNest", bm, ["paint_cream", "paint_red", "glass"], smooth_angle=35)
    nest.location = (0, my, 0)
    parts.append(finish(apply_xform(nest), 0.9))
    fin = prim("primitive_uv_sphere_add", "SHP_Sunny_NestFinial", "gold", radius=0.18, segments=16, ring_count=8,
               location=(0, my, nz + nh + 0.95))
    parts.append(finish(fin, 0.4, smooth_angle=60))
    # window mullions on the dark band
    bpy.ops.mesh.primitive_cube_add(size=1)
    mull = bpy.context.active_object
    mull.name = mull.data.name = "SHP_Sunny_NestMullion"
    mull.scale = (0.08, 0.06, 0.42)
    apply_xform(mull)
    mull.data.materials.append(M["paint_cream"])
    finish(mull, 0.5)
    mats = [Matrix.Translation((0, my, 0)) @ Matrix.Rotation(k / 12 * math.tau, 4, "Z") @ Matrix.Translation((nr + 0.02, 0, nz + 0.95))
            for k in range(12)]
    parts.append(instance_group("SHP_Sunny_NestMullions", mull, mats))
    # flagpole + flag (rest shape has a gentle wave baked in; runtime vertex-shader waves on top)
    pole = tapered_pole("SHP_Sunny_FlagPole", nz + nh + 0.8, D["mast_top"] + 3.2, 0.09, 0.06, "wood_mast", segs=10)
    pole.location = (0, my, 0)
    parts.append(finish(apply_xform(pole), 0.6))

    def flag_shape(u, v):
        return Vector((-0.05 - u * 3.0, my + 0.25 * math.sin(u * 5.0 + v * 0.6) * u, D["mast_top"] + 3.0 - v * 2.0))
    flag = sail_grid("SHP_Sunny_Flag", 3.0, 2.0, 24, 16, flag_shape, ["flag"])
    parts.append(flag)

    # mizzen: tapered mast, sloped yard, striped billowed sail
    zy = D["mizzen_y"]
    mz_base = HOUSE["roof"]  # stands on the stern deckhouse roof
    mz = tapered_pole("SHP_Sunny_MizzenMast", mz_base - 0.2, D["mizzen_top"], 0.3, 0.2, "wood_mast", segs=16)
    mz.location = (0, zy, 0)
    parts.append(finish(apply_xform(mz), TILE["wood_mast"]))
    slope = math.radians(24)
    myard = tapered_pole("SHP_Sunny_MizzenYard", -3.2, 3.2, 0.16, 0.1, "wood_mast", segs=12)
    myard.matrix_world = Matrix.Translation((0, zy + 0.3, D["mizzen_top"] - 1.0)) @ Matrix.Rotation(math.pi / 2 - slope, 4, "Y")
    parts.append(finish(apply_xform(myard), TILE["wood_mast"]))
    sw, sh = 5.6, 6.4

    def miz_shape(u, v):
        x = (u - 0.5) * sw
        top = D["mizzen_top"] - 1.15 + x * math.tan(slope)
        bul = 0.6 * math.sin(math.pi * u) * math.sin(math.pi * min(1.0, 0.15 + v * 0.85))
        return Vector((x, zy + 0.38 + bul, top - v * sh))
    stripes = 7
    msail = sail_grid("SHP_Sunny_MizzenSail", sw, sh, 28, 24, miz_shape, ["stripe_red", "stripe_dark"],
                      mat_fn=lambda u, v: int(u * stripes) % 2)
    parts.append(msail)

    # rigging: shrouds + ratlines (both sides), fore/back stays, sheets to the rail
    top = Vector((0, my, D["mast_top"] - 0.5))
    parts.append(tube("SHP_Sunny_ForeStay", [tuple(top), (0, my + 6.0, 11.0), (0, D["head_y"] - 1.6, D["head_z"] + 3.1)], 0.05, "rope", segs=8, tile=0.3))
    parts.append(tube("SHP_Sunny_BackStay", [tuple(top), (0, my - 4.0, 16.5), (0, zy, D["mizzen_top"] - 0.1)], 0.05, "rope", segs=8, tile=0.3))
    for side, tag in ((-1, "P"), (1, "S")):
        anchors = []
        for k, dy in enumerate((-1.3, -0.3, 0.7)):
            t = (my + dy) / L2
            q = hull_point(t, 0.0 if side < 0 else 1.0)
            a = Vector((q.x - side * 0.1, q.y, q.z + 0.35))
            hi = Vector((side * 0.45, my, nz - 0.25))
            anchors.append((hi, a))
            parts.append(tube(f"SHP_Sunny_Shroud_{tag}{k}", [tuple(hi), tuple(a)], 0.045, "rope", segs=8, tile=0.3))
        # ratlines between the outer two shrouds
        rungs = []
        (h0, a0), (h2, a2) = anchors[0], anchors[2]
        for r in range(16):
            s = 0.08 + r * 0.055
            p0 = h0.lerp(a0, 1 - s)
            p2 = h2.lerp(a2, 1 - s)
            rungs.append(tube(f"SHP_Sunny_Ratline_{tag}_{r:02d}", [tuple(p0), tuple(p2)], 0.03, "rope", segs=6, tile=0.3))
        with bpy.context.temp_override(active_object=rungs[0], selected_editable_objects=rungs, selected_objects=rungs):
            bpy.ops.object.join()
        rungs[0].name = rungs[0].data.name = f"SHP_Sunny_Ratlines_{tag}"
        parts.append(rungs[0])
        # sheet from sail clew to the rail
        cl = sail_shape(0.0 if side < 0 else 1.0, 1.0)
        q = hull_point((my - 2.2) / L2, 0.0 if side < 0 else 1.0)
        parts.append(tube(f"SHP_Sunny_Sheet_{tag}", [tuple(cl), (q.x - side * 0.1, q.y, q.z + 0.4)], 0.04, "rope", segs=8, tile=0.3))
    return parts


# ---------------------------------------------------------------- STERN superstructure, hatches, emblems, props
def window_arch(name, w, h, depth=0.12, frame=0.1, mat_frame="paint_cream"):
    """Arched window: glass pane + frame (local XY plane, facing +Z)."""
    pts = []
    for i in range(13):
        a = math.pi * i / 12
        pts.append((math.cos(a) * w / 2, h - w / 2 + math.sin(a) * w / 2))
    outline = [(w / 2, 0.0)] + pts + [(-w / 2, 0.0)]
    bm = bmesh.new()
    vs = [bm.verts.new((x, y, 0.0)) for x, y in outline]
    bm.faces.new(vs)
    glass = new_obj(name + "Glass", bm, ["glass"], smooth_angle=0)
    finish(glass, 0.5)
    fr_pts = [(x, y, 0.0) for x, y in outline] + [outline[0] + (0.0,)]
    fr = tube(name + "Frame", [(x, y, depth / 2) for x, y, _ in fr_pts], frame, mat_frame, segs=8, tile=0.5, res=2)
    return glass, fr


FACE_POS_Y = Matrix.Rotation(math.pi, 4, "Z") @ Matrix.Rotation(math.pi / 2, 4, "X")   # local +Z -> +Y, up stays up
FACE_NEG_Y = Matrix.Rotation(math.pi / 2, 4, "X")                                    # local +Z -> -Y, up stays up


def stern_y(x, z):
    """Y of the outer stern surface at (x, z): first station from the stern wide enough to contain x."""
    t = -1.0
    while t < -0.6:
        q = side_point_at_z(t, -1, z, samples=40)
        if abs(q.x) >= abs(x) + 0.45:
            return t * (DIM["L"] / 2)
        t += 0.004
    return -0.6 * DIM["L"] / 2


def place(o, m):
    o.matrix_basis = m @ o.matrix_basis
    return apply_xform(o)


def build_stern():
    parts = []
    yc, w, d, h = HOUSE["yc"], HOUSE["w"], HOUSE["d"], HOUSE["h"]
    base = HOUSE["base"]
    # deckhouse: bevelled block
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, yc, base + h / 2))
    house = bpy.context.active_object
    house.name = house.data.name = "SHP_Sunny_Deckhouse"
    link(house)
    house.scale = (w, d, h)
    apply_xform(house)
    bv = house.modifiers.new("Bevel", "BEVEL"); bv.width = 0.18; bv.segments = 3
    rp.apply_all_modifiers(house)
    house.data.materials.append(M["wood_trim"])
    parts.append(finish(house, TILE["wood_trim"], smooth_angle=40))
    # roof cap (cream trim) and front windows + door
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, yc, base + h + 0.08))
    cap = bpy.context.active_object
    cap.name = cap.data.name = "SHP_Sunny_DeckhouseCap"
    link(cap)
    cap.scale = (w + 0.3, d + 0.3, 0.18)
    apply_xform(cap)
    bv = cap.modifiers.new("Bevel", "BEVEL"); bv.width = 0.07; bv.segments = 2
    rp.apply_all_modifiers(cap)
    cap.data.materials.append(M["paint_cream"])
    parts.append(finish(cap, 0.9, smooth_angle=40))
    front_y = yc + d / 2 + 0.01
    for i, x in enumerate((-2.55, -1.45, 1.45, 2.55)):
        g, fr = window_arch(f"SHP_Sunny_HouseWin{i}", 0.8, 1.25)
        m = Matrix.Translation((x, front_y, base + 0.75)) @ FACE_POS_Y
        parts += [place(g, m), place(fr, m)]
    g, fr = window_arch("SHP_Sunny_HouseDoor", 1.3, 2.05, mat_frame="paint_red")
    g.data.materials[0] = M["wood_trim"]
    m = Matrix.Translation((0, front_y, base + 0.02)) @ FACE_POS_Y
    parts += [place(g, m), place(fr, m)]

    # roof railing: balusters (instanced) + top rail
    roof = base + h + 0.17
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.05, depth=0.8)
    bal = bpy.context.active_object
    bal.name = bal.data.name = "SHP_Sunny_Baluster"
    bal.data.materials.append(M["paint_cream"])
    finish(bal, 0.5, smooth_angle=60)
    mats, rail = [], []
    hw, hd = w / 2 - 0.05, d / 2 - 0.05
    corners = [(-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd), (-hw, -hd)]
    for (x0, y0), (x1, y1) in zip(corners[:-1], corners[1:]):
        L = math.hypot(x1 - x0, y1 - y0)
        n = max(2, int(L / 0.45))
        for i in range(n):
            s = i / n
            mats.append(Matrix.Translation((x0 + (x1 - x0) * s, yc + y0 + (y1 - y0) * s, roof + 0.4)))
        rail.append((x0, yc + y0, roof + 0.82))
    parts.append(instance_group("SHP_Sunny_RoofBalusters", bal, mats))
    parts.append(tube("SHP_Sunny_RoofRail", rail + [rail[0]], 0.06, "paint_cream", segs=8, tile=0.5, res=2))
    # stairs (instanced steps) port + starboard, from main deck up the house front
    bpy.ops.mesh.primitive_cube_add(size=1)
    step = bpy.context.active_object
    step.name = step.data.name = "SHP_Sunny_Step"
    step.scale = (0.9, 0.32, 0.1)
    apply_xform(step)
    step.data.materials.append(M["wood_trim"])
    finish(step, 0.8)
    mats = []
    for sx in (-1, 1):
        for k in range(8):
            mats.append(Matrix.Translation((sx * 3.9, front_y + 2.4 - k * 0.3, base + 0.33 * (k + 1))))
    parts.append(instance_group("SHP_Sunny_Stairs", step, mats))

    # turret: cream drum, red base band, round windows, striped dome (16 gores), trims, finial
    tx, ty = 1.7, yc - 0.35
    tz = roof
    prof = [(1.55, tz), (1.55, tz + 0.4), (1.55, tz + 1.9)]
    bm = lathe("turret", prof, lambda i: 1 if i == 0 else 0, segs=48, cap_top=True)  # closed → reliable outward normals
    tur = new_obj("SHP_Sunny_Turret", bm, ["paint_cream", "paint_red"], smooth_angle=35)
    tur.location = (tx, ty, 0)
    parts.append(finish(apply_xform(tur), 0.9))
    # dome: hemisphere, gores alternate red / yellow
    bm = bmesh.new()
    segs, rings_n, R = 48, 14, 1.68
    rings = []
    for r in range(rings_n + 1):
        phi = (math.pi / 2) * r / rings_n
        rad = R * math.cos(phi)
        zz = tz + 1.9 + R * 0.92 * math.sin(phi)
        if r == rings_n:
            rings.append([bm.verts.new((0, 0, zz))])
        else:
            rings.append([bm.verts.new((rad * math.cos(k / segs * math.tau), rad * math.sin(k / segs * math.tau), zz)) for k in range(segs)])
    for r in range(rings_n):
        for k in range(segs):
            if len(rings[r + 1]) == 1:
                f = bm.faces.new((rings[r][k], rings[r][(k + 1) % segs], rings[r + 1][0]))
            else:
                f = bm.faces.new((rings[r][k], rings[r][(k + 1) % segs], rings[r + 1][(k + 1) % segs], rings[r + 1][k]))
            f.material_index = (k // (segs // 16)) % 2
    bm.faces.new(list(reversed(rings[0])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    dome = new_obj("SHP_Sunny_TurretDome", bm, ["paint_red", "paint_yellow"], smooth_angle=60)
    dome.location = (tx, ty, 0)
    parts.append(finish(apply_xform(dome), 0.9))
    for k, (zz, rr, mr) in enumerate(((tz + 1.92, 1.72, 0.12), (tz + 0.02, 1.62, 0.1))):
        t = prim("primitive_torus_add", f"SHP_Sunny_TurretTrim_{k}", "paint_cream", major_radius=rr, minor_radius=mr,
                 major_segments=64, minor_segments=10, location=(tx, ty, zz))
        parts.append(finish(t, 0.9, smooth_angle=60))
    spire = prim("primitive_cone_add", "SHP_Sunny_TurretSpire", "gold", vertices=16, radius1=0.16, radius2=0.04, depth=0.7,
                 location=(tx, ty, tz + 1.9 + R * 0.92 + 0.3))
    parts.append(finish(spire, 0.4, smooth_angle=60))
    fin = prim("primitive_uv_sphere_add", "SHP_Sunny_TurretFinial", "gold", radius=0.2, segments=16, ring_count=8,
               location=(tx, ty, tz + 1.9 + R * 0.92 + 0.72))
    parts.append(finish(fin, 0.4, smooth_angle=60))
    for k in range(6):  # round windows
        a = k / 6 * math.tau + 0.3
        g = prim("primitive_cylinder_add", f"SHP_Sunny_TurretWin_{k}", "glass", vertices=24, radius=0.33, depth=0.08,
                 location=(0, 0, 0))
        fr = prim("primitive_torus_add", f"SHP_Sunny_TurretWinFrame_{k}", "paint_red", major_radius=0.36, minor_radius=0.07,
                  major_segments=24, minor_segments=8, location=(0, 0, 0))
        m = Matrix.Translation((tx + math.cos(a) * 1.56, ty + math.sin(a) * 1.56, tz + 1.15)) @ \
            Matrix.Rotation(a, 4, "Z") @ Matrix.Rotation(math.pi / 2, 4, "Y")
        parts += [finish(place(g, m), 0.5), finish(place(fr, m), 0.5, smooth_angle=60)]

    # stern gallery: three arched windows on the transom
    t_st = -0.965
    for i, x in enumerate((-1.6, 0.0, 1.6)):
        g, fr = window_arch(f"SHP_Sunny_SternWin{i}", 0.85, 1.3, mat_frame="paint_cream")
        zz = rail_z(t_st) - 2.3
        yy = stern_y(x, zz + 0.65) - 0.06
        m = Matrix.Translation((x, yy, zz)) @ FACE_NEG_Y
        parts += [place(g, m), place(fr, m)]
    return parts


def build_side_details():
    parts = []
    D = DIM
    for side, tag in ((-1, "P"), (1, "S")):
        t = D["hatch_y"] / L2
        q = side_point_at_z(t, side, D["hatch_z"])
        n = outward(t, side)
        m = frame_on_hull(q + n * 0.12, n)
        ring = prim("primitive_torus_add", f"SHP_Sunny_HatchRing_{tag}", "paint_black", major_radius=D["hatch_r"],
                    minor_radius=0.27, major_segments=64, minor_segments=14)
        ring.scale = (1, 1, 0.8)
        apply_xform(ring)
        parts.append(finish(place(ring, m), 0.8, smooth_angle=60))
        bm = lathe("door", [(0.0, -0.1), (D["hatch_r"] - 0.2, -0.1), (D["hatch_r"] - 0.18, 0.1), (0.0, 0.12)], lambda i: 0, segs=48)
        door = new_obj(f"SHP_Sunny_HatchDoor_{tag}", bm, ["paint_red"], smooth_angle=35)
        parts.append(finish(place(door, m), 0.9))
        slot = prim("primitive_cube_add", f"SHP_Sunny_HatchSlot_{tag}", "paint_black", size=1)
        slot.scale = (0.16, D["hatch_r"] * 1.15, 0.1)
        apply_xform(slot)
        slot.location = (0.0, 0.0, 0.14)
        apply_xform(slot)
        bv = slot.modifiers.new("Bevel", "BEVEL"); bv.width = 0.08; bv.segments = 3
        rp.apply_all_modifiers(slot)
        parts.append(finish(place(slot, m), 0.5, smooth_angle=40))
        # bolts around the ring (instanced)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.11, segments=12, ring_count=6)
        bolt = bpy.context.active_object
        bolt.name = bolt.data.name = f"SHP_Sunny_HatchBolt_{tag}"
        bolt.data.materials.append(M["gold"])
        finish(bolt, 0.4, smooth_angle=60)
        mats = [m @ Matrix.Translation((math.cos(k / 10 * math.tau) * D["hatch_r"], math.sin(k / 10 * math.tau) * D["hatch_r"], 0.24))
                for k in range(10)]
        parts.append(instance_group(f"SHP_Sunny_HatchBolts_{tag}", bolt, mats))
        # paw emblem on the bow panel: yellow disc with three dark claw stripes
        tb = 0.52
        q = side_point_at_z(tb, side, rail_z(tb) - 1.9)
        n = outward(tb, side)
        m = frame_on_hull(q + n * 0.08, n)
        disc = prim("primitive_cylinder_add", f"SHP_Sunny_Emblem_{tag}", "paint_yellow", vertices=40, radius=0.75, depth=0.14)
        bv = disc.modifiers.new("Bevel", "BEVEL"); bv.width = 0.05; bv.segments = 2
        rp.apply_all_modifiers(disc)
        parts.append(finish(place(disc, m), 0.6, smooth_angle=40))
        for k, dx in enumerate((-0.28, 0.0, 0.28)):
            s = prim("primitive_cube_add", f"SHP_Sunny_EmblemClaw_{tag}{k}", "paint_black", size=1)
            s.scale = (0.1, 0.95 - abs(dx) * 0.9, 0.06)
            apply_xform(s)
            s.location = (dx, 0, 0.08)
            apply_xform(s)
            parts.append(finish(place(s, m), 0.3))
    # barrels near the main mast (lathe with iron hoops)
    prof = [(0.0, 0.0), (0.36, 0.0), (0.42, 0.25), (0.45, 0.5), (0.42, 0.75), (0.36, 1.0), (0.0, 1.0)]
    for k, (x, yy) in enumerate(((3.0, 0.9), (2.4, 1.5), (3.1, 2.3))):
        bm = lathe("barrel", prof, lambda i: 0, segs=20)
        b = new_obj(f"SHP_Sunny_Barrel_{k}", bm, ["wood_trim"], smooth_angle=40)
        b.location = (x, yy, walk_z(yy / L2))
        parts.append(finish(apply_xform(b), 0.6))
        for j, hz in enumerate((0.18, 0.82)):
            h = prim("primitive_torus_add", f"SHP_Sunny_BarrelHoop_{k}{j}", "iron", major_radius=0.43, minor_radius=0.03,
                     major_segments=24, minor_segments=6, location=(x, yy, walk_z(yy / L2) + hz))
            parts.append(finish(h, 0.3, smooth_angle=60))
    return parts


# ---------------------------------------------------------------- TANGERINE GROVE (reference: greenery on deck)
def build_tangerines():
    parts = []
    rng = random.Random(42)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.13, segments=12, ring_count=8)
    fruit = bpy.context.active_object
    fruit.name = fruit.data.name = "SHP_Sunny_Tangerine"
    fruit.data.materials.append(M["paint_orange"])
    finish(fruit, 0.3, smooth_angle=60)
    fruit_mats = []
    for k, (x, yy) in enumerate(((-2.3, -3.1), (2.3, -3.1), (-2.9, 2.7))):
        zb = walk_z(yy / L2)
        # planter: bevelled wooden box with soil top
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, yy, zb + 0.35))
        box = bpy.context.active_object
        box.name = box.data.name = f"SHP_Sunny_Planter_{k}"
        link(box)
        box.scale = (1.1, 1.1, 0.7)
        apply_xform(box)
        bv = box.modifiers.new("Bevel", "BEVEL"); bv.width = 0.05; bv.segments = 2
        rp.apply_all_modifiers(box)
        box.data.materials.append(M["wood_trim"])
        parts.append(finish(box, TILE["wood_trim"], smooth_angle=40))
        soil = prim("primitive_cylinder_add", f"SHP_Sunny_PlanterSoil_{k}", "soil", vertices=24, radius=0.48, depth=0.06,
                    location=(x, yy, zb + 0.69))
        soil.scale = (1.0, 1.0, 1.0)
        parts.append(finish(soil, 1.0))
        # trunk: gently S-curved tapered tube with two branches
        top = Vector((x + rng.uniform(-0.15, 0.15), yy + rng.uniform(-0.15, 0.15), zb + 2.1))
        trunk = [(x, yy, zb + 0.6), (x + 0.08, yy - 0.05, zb + 1.1), (top.x - 0.05, top.y, zb + 1.6), tuple(top)]
        parts.append(tube(f"SHP_Sunny_TangerineTrunk_{k}", trunk, 0.11, "bark", segs=10, radii=[1.0, 0.85, 0.7, 0.55], tile=0.8))
        for b, (dx, dy) in enumerate(((0.45, 0.2), (-0.4, -0.25))):
            br = [(top.x, top.y, top.z - 0.35), (top.x + dx * 0.5, top.y + dy * 0.5, top.z - 0.05), (top.x + dx, top.y + dy, top.z + 0.25)]
            parts.append(tube(f"SHP_Sunny_TangerineBranch_{k}{b}", br, 0.06, "bark", segs=8, radii=[1.0, 0.75, 0.5], tile=0.8))
        # canopy: clumped stylized crown (unioned puffs), slightly flattened
        el = []
        for _ in range(11):
            d = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.4, 1))).normalized()
            el.append((top + Vector((0, 0, 0.45)) + d * rng.uniform(0.35, 0.75), rng.uniform(0.45, 0.62), (1.0, 1.0, 0.85)))
        canopy = metaball_mesh(f"SHP_Sunny_TangerineCanopy_{k}", el, 0.06, "leaves", target_tris=5000, smooth_iters=2)
        parts.append(canopy)
        # fruit sprinkled on the canopy surface (raycast down onto the crown)
        canopy.data.update()
        from mathutils.bvhtree import BVHTree
        tree = BVHTree.FromObject(canopy, bpy.context.evaluated_depsgraph_get())
        placed = 0
        tries = 0
        while placed < 14 and tries < 200:
            tries += 1
            d = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.6, 0.9))).normalized()
            origin = top + Vector((0, 0, 0.45)) + d * 2.5
            hit, nrm, _, _ = tree.ray_cast(origin, -d)
            if hit is not None:
                fruit_mats.append(Matrix.Translation(hit + nrm * 0.08))
                placed += 1
    parts.append(instance_group("SHP_Sunny_Tangerines", fruit, fruit_mats))
    return parts


# ---------------------------------------------------------------- build
hull, deck, TS = build_hull()
parts = [hull, deck] + build_trim(TS) + build_figurehead() + build_rig() + build_stern() + build_side_details() + build_tangerines()

meshes = [o for o in SRC.all_objects if o.type == "MESH"]
total, problems = rp.report(meshes, "SHP_Sunny_Detail", out_json=os.path.join(rp.RENDERS_DIR, "stage2", "detail_report.json"))
rp.save_blend(os.path.join(rp.SOURCE_DIR, "ship", "SHP_Sunny.blend"))

if "--no-render" not in ARGS:
    bpy.ops.mesh.primitive_plane_add(size=600, location=(0, 0, 0))
    sea = bpy.context.active_object
    sea.name = "TST_Preview_Sea"
    sm = rpm.water_preview("M_ENV_SeaPreview")
    sm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.22
    sea.data.materials.append(sm)
    rp.link_only(sea, PREV)
    rp.setup_preview_render(res=(736, 1104), samples=48)
    rp_lighting.apply("day")
    OUT = os.path.join(rp.RENDERS_DIR, "stage2")
    rp.look_at_camera("CAM_RefMatch", (-17.0, 33.0, 3.4), (-0.4, 0.5, 9.0), lens=27)
    rp.render_to(os.path.join(OUT, "detail_refmatch.png"))
    shots = (("side", (-46, 0, 6), (0, 0, 6.5), 35), ("front", (0, 46, 7), (0, 0, 7.5), 35),
             ("stern34", (22, -28, 10), (0, -3, 7), 30), ("top", (0, 0.01, 62), (0, 0, 0), 35),
             ("figurehead", (-7.5, 21.0, 4.8), (0, DIM["head_y"], DIM["head_z"]), 50),
             ("sternclose", (9.5, -17.0, 9.5), (0.6, -6.6, 8.2), 40),
             ("grove", (-9.0, 5.5, 10.5), (-0.5, -2.0, 5.6), 35))
    for name, loc, tgt, lens in shots:
        rp.look_at_camera(f"CAM_{name}", loc, tgt, lens=lens)
        rp.render_to(os.path.join(OUT, f"detail_{name}.png"))
