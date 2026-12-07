"""
Waterfall kit (plan §4 'Waterfalls'): ribbon + pool generators. The look is a RUNTIME shader
(tools/viewer/env/waterfall.js) selected via node extras rp_runtime_material = "waterfall" / "waterfall_pool".

    import rp_waterfall as wf
    fall = wf.ribbon("ISL_Wano_Fall_0", col, path=[(0,0,40), (0,1.5,30), (0,3,0)], w_top=3, w_bottom=5)
    pool = wf.pool("ISL_Wano_FallPool_0", col, center=(0,3,0), radius=4)

Ribbon UVs: u ∈ [0,1] across (edge fade), v = metres down the fall (shader scrolls v; length in extras).
Blender preview material is a simple bright blue-white so lookdev renders read correctly.
"""
import math
import bpy
import bmesh
from mathutils import Vector
import rp_common as rp

_MAT = {}


def preview_material():
    if "fall" not in _MAT:
        m = rp.make_material("M_ENV_WaterfallPreview", base=(0.55, 0.78, 0.95), roughness=0.2, double_sided=True)
        bsdf = m.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Emission Color"].default_value = (0.35, 0.55, 0.75, 1)
        bsdf.inputs["Emission Strength"].default_value = 0.6
        _MAT["fall"] = m
    return _MAT["fall"]


def _catmull(points, n):
    pts = [Vector(p) for p in points]
    pts = [pts[0] * 2 - pts[1]] + pts + [pts[-1] * 2 - pts[-2]]
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        for k in range(n):
            t = k / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(pts[-2])
    return out


def ribbon(name, col, path, w_top=3.0, w_bottom=4.5, across=6, per_seg=10, facing=None):
    """Ribbon along path (top → bottom). facing: horizontal direction the fall faces (default: from path)."""
    centre = _catmull(path, per_seg)
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    total = sum((b - a).length for a, b in zip(centre[:-1], centre[1:]))
    rows, vacc = [], 0.0
    for i, c in enumerate(centre):
        if i:
            vacc += (c - centre[i - 1]).length
        t = vacc / max(total, 1e-6)
        tang = (centre[min(i + 1, len(centre) - 1)] - centre[max(i - 1, 0)]).normalized()
        f = Vector(facing) if facing else Vector((tang.x, tang.y, 0)).normalized() if Vector((tang.x, tang.y, 0)).length > 1e-3 else Vector((0, 1, 0))
        side = Vector((0, 0, 1)).cross(f).normalized()
        w = w_top + (w_bottom - w_top) * t ** 0.7
        rows.append(([bm.verts.new(c + side * (u - 0.5) * w) for u in (j / across for j in range(across + 1))], vacc))
    for (r0, v0), (r1, v1) in zip(rows[:-1], rows[1:]):
        for j in range(across):
            fc = bm.faces.new((r0[j], r0[j + 1], r1[j + 1], r1[j]))
            for loop, (uu, vv) in zip(fc.loops, ((j, v0), (j + 1, v0), (j + 1, v1), (j, v1))):
                loop[uvl].uv = (uu / across, vv)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    me.materials.append(preview_material())
    for p in me.polygons:
        p.use_smooth = True
    o["rp_runtime_material"] = "waterfall"
    o["fall_length"] = round(total, 3)
    o["rp_allow_nonmanifold"] = True
    return o


def pool(name, col, center, radius=4.0, segs=40):
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    c = bm.verts.new(Vector(center) + Vector((0, 0, 0.05)))
    ring = [bm.verts.new(Vector(center) + Vector((math.cos(a) * radius, math.sin(a) * radius, 0.05)))
            for a in (k / segs * math.tau for k in range(segs))]
    for k in range(segs):
        f = bm.faces.new((c, ring[k], ring[(k + 1) % segs]))
        for loop in f.loops:
            d = loop.vert.co - Vector(center)
            loop[uvl].uv = (0.5 + d.x / (2 * radius), 0.5 + d.y / (2 * radius))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    me.materials.append(preview_material())
    o["rp_runtime_material"] = "waterfall_pool"
    o["rp_allow_nonmanifold"] = True
    return o
