"""
Card foliage for island landmarks (bonsai pads, hedges, canopies) using the SAME shared material and
atlas as the tree kit (M_ENV_Leaves / T_ENV_LeafAtlas_BC, alpha MASK 0.35, spherical custom normals).

    import rp_foliage as fo
    pad = fo.pad(col, "ISL_Wano_BonsaiPad_0", center, radius=22, cell="bonsai", cards=160)
"""
import os
import math
import random
import bpy
import bmesh
from mathutils import Vector
import rp_common as rp

KIT = os.path.join(rp.TEX_SOURCE_DIR, "kit")
CELLS = {"broad": (0.0, 0.5, 0.5), "round": (0.5, 0.5, 0.5), "pine": (0.0, 0.0, 0.5), "bonsai": (0.5, 0.0, 0.5)}


def leaf_material(name="M_ENV_Leaves", image="T_ENV_LeafAtlas_BC.png"):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = rp.make_material(name, roughness=0.8, double_sided=True)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.location = (-700, 200)
    tex.image = bpy.data.images.load(os.path.join(KIT, image), check_existing=True)
    vc = nt.nodes.new("ShaderNodeVertexColor"); vc.layer_name = "Col"; vc.location = (-700, 450)
    mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.location = (-350, 300)
    mix.inputs["Factor"].default_value = 1.0
    nt.links.new(tex.outputs["Color"], mix.inputs["A"]); nt.links.new(vc.outputs["Color"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    gt = nt.nodes.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = 0.35
    nt.links.new(tex.outputs["Alpha"], gt.inputs[0]); nt.links.new(gt.outputs["Value"], bsdf.inputs["Alpha"])
    try:
        m.surface_render_method = "DITHERED"
    except AttributeError:
        m.blend_method = "CLIP"
    return m


def pad(col, name, center, radius, cell="bonsai", cards=150, card=None, flat=0.32, seed=0, shade_min=0.55):
    """Flattened ellipsoidal mass of cards (cloud-pruned pad / canopy). Normals: spherical from a point
    below the centre (dome shading); inner cards darker in COLOR_0."""
    rng = random.Random(seed)
    card = card or radius * 0.38
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    colc = bm.loops.layers.float_color.new("Col")
    u0, v0, cs = CELLS[cell]
    c = Vector(center)
    for _ in range(cards):
        d = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.4, 1)))
        if d.length > 1:
            d.normalize()
        p = c + Vector((d.x * radius, d.y * radius, d.z * radius * flat))
        nrm = Vector((rng.uniform(-0.35, 0.35), rng.uniform(-0.35, 0.35), 1)).normalized() if flat < 0.5 else \
            Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))).normalized()
        a = nrm.orthogonal().normalized(); b = nrm.cross(a)
        rot = rng.uniform(0, math.tau)
        a, b = a * math.cos(rot) + b * math.sin(rot), -a * math.sin(rot) + b * math.cos(rot)
        s = card * rng.uniform(0.8, 1.25)
        vs = [bm.verts.new(p + (a * dx + b * dy) * s * 0.5) for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        f = bm.faces.new(vs)
        depth = min(1.0, (p - c).length / radius)
        sh = shade_min + (1 - shade_min) * depth ** 0.7
        for lp, (uu, vv) in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            lp[uvl].uv = (u0 + uu * cs, v0 + vv * cs)
            lp[colc] = (sh, sh, sh, 1.0)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); col.objects.link(o)
    me.materials.append(leaf_material())
    origin = c - Vector((0, 0, radius * 0.8))           # dome normals
    cn = [(v.co - origin).normalized() for v in me.vertices]
    for p_ in me.polygons:
        p_.use_smooth = True
    me.normals_split_custom_set_from_vertices(cn)
    rp.set_color_attr(o, "Col")
    o["rp_allow_nonmanifold"] = True
    return o
