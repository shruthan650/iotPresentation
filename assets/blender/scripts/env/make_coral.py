"""
Stage 3 — coral / seabed kit for Fishman Island (plan §3.3): 10 variants, LOD0 + LOD1 (kelp LOD0 only).

    blender -b --factory-startup -P make_coral.py

Shared material M_ENV_Coral (porous limestone kit texture) × COLOR_0 (tint × AO) → one material for every
colour. Kelp uses M_ENV_Kelp (double-sided) and extras rp_runtime_material = "kelp_sway" (vertex sway at runtime).
Origin at the base centre (sits on the seabed, z = 0).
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
import rp_vcol  # noqa: E402
import rp_lighting  # noqa: E402

rp.reset_scene()
COL = rp.get_collection("EXPORT_ENV_Coral")
CORAL = rp_vcol.use_in_material(rpm.kit("M_ENV_Coral", "Rock_Limestone"))
KELP = rp_vcol.use_in_material(rp.make_material("M_ENV_Kelp", base=(1, 1, 1), roughness=0.6, double_sided=True))


def mesh_obj(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me)
    COL.objects.link(o)
    return o


def tubes(name, segs, ring=8):
    """Tapered tubes for polylines [(pts, radii)] with rounded tips (bmesh)."""
    bm = bmesh.new()
    for pts, radii in segs:
        rings = []
        for i, (p, r) in enumerate(zip(pts, radii)):
            t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            a = t.orthogonal().normalized(); b = t.cross(a)
            rings.append([bm.verts.new(p + (a * math.cos(k / ring * math.tau) + b * math.sin(k / ring * math.tau)) * r) for k in range(ring)])
        for r0, r1 in zip(rings[:-1], rings[1:]):
            for k in range(ring):
                bm.faces.new((r0[k], r0[(k + 1) % ring], r1[(k + 1) % ring], r1[k]))
        tip = bm.verts.new(pts[-1] + (pts[-1] - pts[-2]).normalized() * radii[-1])
        for k in range(ring):
            bm.faces.new((rings[-1][k], rings[-1][(k + 1) % ring], tip))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return mesh_obj(name, bm)


def remesh_union(o, voxel, smooth=2):
    rem = o.modifiers.new("Remesh", "REMESH"); rem.mode = "VOXEL"; rem.voxel_size = voxel
    sm = o.modifiers.new("Smooth", "SMOOTH"); sm.factor = 0.5; sm.iterations = smooth
    rp.apply_all_modifiers(o)


def branch(rng, p, d, L, r, depth, segs, planar=False):
    pts, radii = [p.copy()], [r]
    for i in range(1, 5):
        jitter = Vector((rng.uniform(-1, 1), 0 if planar else rng.uniform(-1, 1), rng.uniform(0, 0.6))) * 0.25
        d = (d + jitter).normalized()
        p = p + d * L / 4
        pts.append(p.copy()); radii.append(r * (1 - 0.35 * i / 4))
    segs.append((pts, radii))
    if depth:
        for k in range(rng.randint(2, 3)):
            ang = rng.uniform(-0.9, 0.9)
            nd = (Matrix.Rotation(ang, 3, "Y") @ d) if planar else (d + Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), 0.3)) * 0.7).normalized()
            idx = rng.randint(2, 4)
            branch(rng, pts[idx], nd, L * 0.72, radii[idx] * 0.8, depth - 1, segs, planar)


def finish(o, tint, mat=CORAL, lod0=5000, lod1=1500, ao_dist=0.8, lod=True):
    n = len(o.data.polygons) * 2
    if n > lod0:
        d = o.modifiers.new("Dec", "DECIMATE"); d.ratio = lod0 / n
        rp.apply_all_modifiers(o)
        o["rp_allow_nonmanifold"] = True   # decimating remeshed branch junctions can pinch a few edges
    zs = [v.co.z for v in o.data.vertices]
    for v in o.data.vertices:
        v.co.z -= min(zs)
    rp.shade_smooth(o, 60)
    o.data.materials.clear(); o.data.materials.append(mat)
    rpm.smart_uv(o, "UVMap", make_active=True)
    rpm.uv_world_scale(o, 0.6, "UVMap")
    o.data.validate(clean_customdata=False)
    rp_vcol.ao_to_vcol(o, samples=16, distance=ao_dist, ground_z=0.0, tint=tint)
    o["lod_distance"] = 0
    out = [o]
    if lod:
        l1 = o.copy(); l1.data = o.data.copy()
        l1.name = l1.data.name = o.name.replace("_LOD0", "_LOD1")
        COL.objects.link(l1)
        d = l1.modifiers.new("Dec", "DECIMATE"); d.ratio = min(1.0, lod1 / max(1, rp.tri_count(o)))
        rp.apply_all_modifiers(l1)
        l1["lod_distance"] = 40
        l1["rp_allow_nonmanifold"] = True
        out.append(l1)
    return out


made = []
# 1–2 staghorn (branching, rounded tips), red / pink
for var, (tint, seed) in (("A", ("#e0473f", 1)), ("B", ("#f07aa0", 2))):
    rng = random.Random(seed); segs = []
    for k in range(5):
        a = k / 5 * math.tau
        branch(rng, Vector((math.cos(a) * 0.15, math.sin(a) * 0.15, 0)), Vector((math.cos(a) * 0.4, math.sin(a) * 0.4, 1)).normalized(), 0.9, 0.09, 2, segs)
    o = tubes(f"ENV_Coral_Staghorn_{var}_LOD0", segs)
    remesh_union(o, 0.025)
    made += finish(o, tint)
# 3 sea fan: planar branching in XZ, purple
rng = random.Random(3); segs = []
branch(rng, Vector((0, 0, 0)), Vector((0, 0, 1)), 0.7, 0.05, 4, segs, planar=True)
o = tubes("ENV_Coral_Fan_A_LOD0", segs, ring=6)
remesh_union(o, 0.02, smooth=1)
made += finish(o, "#8e5bd0")
# 4 tube cluster: hollow tubes (lathe with inner wall), violet
bm = bmesh.new()
rng = random.Random(4)
for k in range(9):
    cx, cy = rng.uniform(-0.35, 0.35), rng.uniform(-0.35, 0.35)
    h = rng.uniform(0.35, 1.0); r = rng.uniform(0.06, 0.11)
    prof = [(0.0, 0.0), (r, 0.0), (r * 1.05, h * 0.5), (r * 1.15, h), (r * 0.8, h), (r * 0.75, h * 0.6)]
    segn = 14
    rings = [[bm.verts.new((cx + rr * math.cos(a), cy + rr * math.sin(a), z)) for a in (i / segn * math.tau for i in range(segn))] for rr, z in prof]
    for r0, r1 in zip(rings[:-1], rings[1:]):
        for i in range(segn):
            bm.faces.new((r0[i], r0[(i + 1) % segn], r1[(i + 1) % segn], r1[i]))
bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
o = mesh_obj("ENV_Coral_Tube_A_LOD0", bm)
o["rp_allow_nonmanifold"] = True
made += finish(o, "#7a4fc9")
made[-2]["rp_allow_nonmanifold"] = True
# 5 brain coral: flattened sphere with sinusoidal meandering grooves, orange
bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=0.6)
o = bpy.context.active_object; o.name = o.data.name = "ENV_Coral_Brain_A_LOD0"; rp.link_only(o, COL)
for v in o.data.vertices:
    n = v.co.normalized()
    g = math.sin(14 * n.x + 6 * math.sin(9 * n.y)) * math.sin(14 * n.y + 6 * math.sin(9 * n.z))
    v.co = n * 0.6 * (1 + 0.06 * g)
    v.co.z *= 0.62
made += finish(o, "#f2a03a")
# 6 table/plate coral: stacked wavy discs on a short stem, peach
bm = bmesh.new()
for lvl, (z, rad) in enumerate(((0.35, 0.75), (0.55, 0.55), (0.72, 0.35))):
    segn = 48
    ring = [bm.verts.new((rad * math.cos(a) * (1 + 0.08 * math.sin(7 * a + lvl)), rad * math.sin(a) * (1 + 0.08 * math.sin(7 * a + lvl)),
                         z + 0.05 * math.sin(5 * a))) for a in (i / segn * math.tau for i in range(segn))]
    c = bm.verts.new((0, 0, z + 0.04))
    for i in range(segn):
        bm.faces.new((c, ring[i], ring[(i + 1) % segn]))
o = mesh_obj("ENV_Coral_Plate_A_LOD0", bm)
sol = o.modifiers.new("Thick", "SOLIDIFY"); sol.thickness = 0.06
rp.apply_all_modifiers(o)
stem = tubes("tmp_stem", [([Vector((0, 0, 0)), Vector((0, 0, 0.4)), Vector((0, 0, 0.75))], [0.12, 0.09, 0.07])])
with bpy.context.temp_override(active_object=o, selected_editable_objects=[o, stem], selected_objects=[o, stem]):
    bpy.ops.object.join()
remesh_union(o, 0.02, smooth=1)
made += finish(o, "#f4b98e")
# 7 soft bulb cluster (unioned spheres), pink
mb = bpy.data.metaballs.new("bulb_mb"); mb.resolution = mb.render_resolution = 0.04
rng = random.Random(7)
for _ in range(16):
    e = mb.elements.new(); e.radius = rng.uniform(0.1, 0.18)
    e.co = (rng.uniform(-0.35, 0.35), rng.uniform(-0.35, 0.35), rng.uniform(0.05, 0.45))
mo = bpy.data.objects.new("bulb_mb", mb); bpy.context.scene.collection.objects.link(mo); bpy.context.view_layer.update()
me = bpy.data.meshes.new_from_object(mo.evaluated_get(bpy.context.evaluated_depsgraph_get()))
bpy.data.objects.remove(mo)
o = bpy.data.objects.new("ENV_Coral_Bulbs_A_LOD0", me); COL.objects.link(o)
made += finish(o, "#ff8fb8")
# 8 kelp: tall wavy ribbons (runtime sway), green, LOD0 only
bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
rng = random.Random(8)
for k in range(7):
    bx, by = rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4)
    H = rng.uniform(2.5, 4.5); W = rng.uniform(0.18, 0.28); ph = rng.uniform(0, math.tau)
    n = 16
    rows = []
    for i in range(n + 1):
        t = i / n
        x = bx + 0.25 * math.sin(t * 5 + ph) * t
        rows.append((bm.verts.new((x - W / 2 * (1 - 0.6 * t), by, t * H)), bm.verts.new((x + W / 2 * (1 - 0.6 * t), by, t * H)), t))
    for (a0, b0, t0), (a1, b1, t1) in zip(rows[:-1], rows[1:]):
        f = bm.faces.new((a0, b0, b1, a1))
        for loop, uv in zip(f.loops, ((0, t0), (1, t0), (1, t1), (0, t1))):
            loop[uvl].uv = uv
o = mesh_obj("ENV_Coral_Kelp_A_LOD0", bm)
o["rp_runtime_material"] = "kelp_sway"
o["rp_allow_nonmanifold"] = True
o.data.materials.append(KELP)
for p in o.data.polygons:
    p.use_smooth = True
rp_vcol.ao_to_vcol(o, samples=8, distance=0.6, ground_z=0.0, tint="#3f7d3a")
o["lod_distance"] = 0
made.append(o)
# 9–10 table-coral PILLARS (Fishman reference: fluted stems + flat wavy caps), island-scale (≈8–12 m)
for var, (H, Rc, seed) in (("A", (9.0, 4.5, 9)), ("B", (12.0, 6.0, 10))):
    bm = bmesh.new()
    segn, rn = 48, 18
    rings = []
    for j in range(rn + 1):
        t = j / rn
        z = H * t
        r = 0.9 * (1 - 0.35 * math.sin(math.pi * t)) * (H / 9)          # waisted stem
        if t > 0.86:
            r = r + (Rc - r) * ((t - 0.86) / 0.14) ** 0.6                  # flares into the cap
        rings.append([bm.verts.new((r * (1 + 0.12 * math.cos(10 * a)) * math.cos(a), r * (1 + 0.12 * math.cos(10 * a)) * math.sin(a),
                                    z + (0.25 * math.sin(6 * a) if t > 0.95 else 0))) for a in (i / segn * math.tau for i in range(segn))])
    for r0, r1 in zip(rings[:-1], rings[1:]):
        for i in range(segn):
            bm.faces.new((r0[i], r0[(i + 1) % segn], r1[(i + 1) % segn], r1[i]))
    bm.faces.new(rings[-1]); bm.faces.new(list(reversed(rings[0])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    o = mesh_obj(f"ENV_Coral_Pillar_{var}_LOD0", bm)
    sub = o.modifiers.new("Sub", "SUBSURF"); sub.levels = 1
    rp.apply_all_modifiers(o)
    made += finish(o, "#9fb7c9", lod0=6000, lod1=1500, ao_dist=3.0)

for i, o in enumerate([m for m in made if m.name.endswith("_LOD0")]):
    base = o.name[:-5]
    x = (i % 5) * 4.0 - 8.0 if "Pillar" not in base else (-14 if base.endswith("A") else 16)
    y = (i // 5) * 4.0 if "Pillar" not in base else 8
    for ob in COL.objects:
        if ob.name.startswith(base + "_LOD"):
            ob.location = (x, y, 0)
            ob.hide_render = not ob.name.endswith("_LOD0")

rp.report(list(COL.objects), "ENV_Coral", out_json=os.path.join(rp.RENDERS_DIR, "stage3", "coral_report.json"))
rp.save_blend(os.path.join(rp.SOURCE_DIR, "environment", "ENV_Coral.blend"))

bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 4, 0))
g = bpy.context.active_object; g.name = "TST_Preview_Seabed"
g.data.materials.append(rpm.kit("M_TST_Seabed", "Sand", tiling=20))
rp.link_only(g, rp.get_collection("PREVIEW_Only"))
rp.setup_preview_render(res=(1600, 900), samples=48)
rp_lighting.apply("underwater")
rp.look_at_camera("CAM_Coral", (1, -22, 9), (1, 5, 2.5), lens=30)
rp.render_to(os.path.join(rp.RENDERS_DIR, "stage3", "coral_preview.png"))
