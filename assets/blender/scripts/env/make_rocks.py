"""
Stage 3 — shared rock kit (plan §4 'Rocks'): 4 families × 2 variants, LOD0 + LOD1.

    blender -b --factory-startup -P make_rocks.py

Families: Limestone (faceted planar cuts), Strata (stepped ledges), Mossy (rounded), Coral (porous, tinted).
Materials are plain shared kit materials (tileable T_KIT_Rock_*), COLOR_0 = tint × vertex AO.
Origin at the base centre (rocks sit on z=0). Writes ENV_Rocks.blend (EXPORT_ENV_Rocks) + kit sheet render.
"""
import os
import sys
import math
import random
import bpy
import bmesh
from mathutils import Vector, noise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
import rp_common as rp  # noqa: E402
import rp_materials as rpm  # noqa: E402
import rp_vcol  # noqa: E402
import rp_lighting  # noqa: E402

rp.reset_scene()
COL = rp.get_collection("EXPORT_ENV_Rocks")
PREV = rp.get_collection("PREVIEW_Only")

MATS = {
    "Limestone": rp_vcol.use_in_material(rpm.kit("M_ENV_RockLimestone", "Rock_Limestone")),
    "Strata": rp_vcol.use_in_material(rpm.kit("M_ENV_RockStrata", "Rock_Strata")),
    "Mossy": rp_vcol.use_in_material(rpm.kit("M_ENV_RockMossy", "Rock_Mossy")),
}
MATS["Coral"] = MATS["Limestone"]   # coral rock = limestone texture + pink vertex tint
TINT = {"Limestone": None, "Strata": None, "Mossy": None, "Coral": "#e3a0a6"}
TILE_M = 1.6


def displace(obj, kind, size, strength, seed):
    tex = bpy.data.textures.new(f"tx_{obj.name}_{kind}", "VORONOI" if kind == "voronoi" else "CLOUDS")
    tex.noise_scale = size
    if kind == "voronoi":
        tex.distance_metric = "DISTANCE"
    else:
        tex.noise_depth = 3
    m = obj.modifiers.new(f"Disp_{kind}", "DISPLACE")
    m.texture = tex
    m.strength = strength
    m.texture_coords = "GLOBAL"                          # GLOBAL + per-seed offset → different noise per variant
    obj.location = (seed * 7.31, seed * 3.17, seed * 1.9)
    rp.apply_all_modifiers(obj)                          # bakes displacement into local geometry
    obj.location = (0, 0, 0)


def base_rock(name, scale, subdiv=5):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdiv, radius=1.0)
    o = bpy.context.active_object
    o.name = o.data.name = name
    rp.link_only(o, COL)
    o.data.transform(__import__("mathutils").Matrix.Diagonal((*scale, 1)))
    return o


def noise_warp(o, seed, amp, freq):
    off = Vector((seed * 13.7, seed * 5.3, seed * 9.1))
    for v in o.data.vertices:
        d = noise.noise_vector(v.co * freq + off)
        v.co += Vector(d) * amp


def planar_cuts(o, rng, n, keep=0.75):
    """Slice the rock with random planes (keep the inner side) → crisp faceted limestone faces."""
    bm = bmesh.new(); bm.from_mesh(o.data)
    for _ in range(n):
        d = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.2, 1))).normalized()
        far = max((v.co.dot(d) for v in bm.verts))
        co = d * far * keep
        geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
        res = bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=d, clear_outer=True)
        cut_edges = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
        if cut_edges:
            bmesh.ops.holes_fill(bm, edges=cut_edges, sides=0)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.to_mesh(o.data); bm.free()


def strata_steps(o, rng, layer_h=0.32):
    seeds = [rng.uniform(-0.18, 0.18) for _ in range(40)]
    for v in o.data.vertices:
        L = int(math.floor((v.co.z + 2) / layer_h))
        f = (v.co.z + 2) / layer_h - L
        # ledges: horizontal push per layer + terrace the vertical profile
        push = 1 + seeds[L % 40]
        v.co.x *= push
        v.co.y *= push
        v.co.z = (L + 0.25 + 0.5 * (f ** 3 if f < 0.5 else 1 - (1 - f) ** 3)) * layer_h - 2


def flatten_base(o, frac=0.55):
    zs = [v.co.z for v in o.data.vertices]
    zmin, zmax = min(zs), max(zs)
    cut = zmin + (zmax - zmin) * (1 - frac) * 0.35
    for v in o.data.vertices:
        if v.co.z < cut:
            v.co.z = cut + (v.co.z - cut) * 0.08
    zs = [v.co.z for v in o.data.vertices]
    xs = [v.co.x for v in o.data.vertices]; ys = [v.co.y for v in o.data.vertices]
    c = Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, min(zs)))
    for v in o.data.vertices:
        v.co -= c


def cylinder_uv(o, tile):
    """u = arc length around Z, v = height (metres / tile): keeps the strata bands horizontal."""
    me = o.data
    uvl = me.uv_layers.get("UVMap") or me.uv_layers.new(name="UVMap")
    r = max(o.dimensions.x, o.dimensions.y) / 2
    for poly in me.polygons:
        if poly.normal.z > 0.75:     # flat tops: planar XY projection (cylindrical pinches radially here)
            for li in poly.loop_indices:
                co = me.vertices[me.loops[li].vertex_index].co
                uvl.data[li].uv = (co.x / tile, co.y / tile)
            continue
        angs = [math.atan2(me.vertices[me.loops[li].vertex_index].co.y, me.vertices[me.loops[li].vertex_index].co.x)
                for li in poly.loop_indices]
        ref = angs[0]
        for li, a in zip(poly.loop_indices, angs):
            while a - ref > math.pi:
                a -= 2 * math.pi
            while a - ref < -math.pi:
                a += 2 * math.pi
            co = me.vertices[me.loops[li].vertex_index].co
            uvl.data[li].uv = (a * r / tile, co.z / tile)


def finish_rock(o, family, lod0=4200, lod1=900):
    # voxel remesh unifies cuts/displacement into clean even topology, then decimate to budget
    rem = o.modifiers.new("Remesh", "REMESH"); rem.mode = "VOXEL"
    dims = o.dimensions
    rem.voxel_size = max(dims) / 90
    sm = o.modifiers.new("Smooth", "SMOOTH"); sm.factor = 0.5; sm.iterations = 1 if family in ("Limestone", "Strata") else 3
    rp.apply_all_modifiers(o)
    n = len(o.data.polygons) * 2
    if n > lod0:
        d = o.modifiers.new("Dec", "DECIMATE"); d.ratio = lod0 / n
        rp.apply_all_modifiers(o)
    rp.shade_smooth(o, 38 if family in ("Limestone", "Strata") else 60)
    o.data.materials.clear()
    o.data.materials.append(MATS[family])
    if family == "Strata":
        cylinder_uv(o, TILE_M)       # horizontal texture strata line up with the geometric ledges
    else:
        rpm.smart_uv(o, "UVMap", angle=55, margin=0.003, make_active=True)
        rpm.uv_world_scale(o, TILE_M, "UVMap")
    o.data.validate(clean_customdata=False)     # hand-written UVs/edits → keep the mesh valid for export
    rp_vcol.ao_to_vcol(o, samples=24, distance=max(o.dimensions) * 0.5, ground_z=0.0, tint=TINT[family])
    o["lod_distance"] = 0
    l1 = o.copy(); l1.data = o.data.copy()
    l1.name = l1.data.name = o.name.replace("_LOD0", "_LOD1")
    COL.objects.link(l1)
    d = l1.modifiers.new("Dec", "DECIMATE"); d.ratio = lod1 / max(1, rp.tri_count(o))
    rp.apply_all_modifiers(l1)
    l1["lod_distance"] = 60
    l1["rp_allow_nonmanifold"] = True   # heavy decimation of ledges can pinch a few edges (distant LOD only)
    return o, l1


SPECS = [  # family, variant, scale, seed
    ("Limestone", "A", (1.6, 1.3, 1.1), 1), ("Limestone", "B", (2.2, 1.0, 0.8), 2),
    ("Strata", "A", (1.5, 1.4, 1.5), 3), ("Strata", "B", (2.4, 1.6, 0.9), 4),
    ("Mossy", "A", (1.4, 1.2, 1.0), 5), ("Mossy", "B", (1.0, 0.9, 1.3), 6),
    ("Coral", "A", (1.3, 1.2, 1.0), 7), ("Coral", "B", (1.8, 1.1, 0.7), 8),
]
rocks = []
for fam, var, sc, seed in SPECS:
    rng = random.Random(seed)
    o = base_rock(f"ENV_Rock_{fam}_{var}_LOD0", sc, subdiv=5)
    noise_warp(o, seed, 0.18, 0.9)
    if fam == "Limestone":
        displace(o, "clouds", 0.7, 0.18, seed)
        planar_cuts(o, rng, 7, keep=0.72)
    elif fam == "Strata":
        displace(o, "clouds", 0.8, 0.22, seed)
        strata_steps(o, rng)
    elif fam == "Mossy":
        displace(o, "clouds", 0.55, 0.45, seed)          # lumpier weathered boulder
        noise_warp(o, seed + 50, 0.12, 2.2)
    elif fam == "Coral":
        displace(o, "voronoi", 0.35, -0.28, seed)        # inverted voronoi → pits / pores
        displace(o, "clouds", 0.8, 0.15, seed)
    flatten_base(o)
    rocks.append(finish_rock(o, fam))
    rp.log(f"{fam} {var}: LOD0 {rp.tri_count(rocks[-1][0])} / LOD1 {rp.tri_count(rocks[-1][1])} tris")

# layout row for preview (export keeps each rock at its own origin → place via node translation)
for i, (l0, l1) in enumerate(rocks):
    l0.location = l1.location = ((i % 4) * 5.0 - 7.5, (i // 4) * 5.0, 0)
    l1.hide_render = True

rp.report(list(COL.objects), "ENV_Rocks", out_json=os.path.join(rp.RENDERS_DIR, "stage3", "rocks_report.json"))
rp.save_blend(os.path.join(rp.SOURCE_DIR, "environment", "ENV_Rocks.blend"))

bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 2.5, 0))
g = bpy.context.active_object; g.name = "TST_Preview_Ground"
g.data.materials.append(rpm.kit("M_TST_GroundSand", "Sand", tiling=12))
rp.link_only(g, PREV)
rp.setup_preview_render(res=(1600, 900), samples=48)
rp_lighting.apply("day")
rp.look_at_camera("CAM_Rocks", (0, -13, 7.5), (0, 2.6, 0.9), lens=32)
rp.render_to(os.path.join(rp.RENDERS_DIR, "stage3", "rocks_preview.png"))
