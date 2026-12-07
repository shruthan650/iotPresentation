"""
Vertex-colour ambient occlusion for kit props (no texture bake needed).

    import rp_vcol
    rp_vcol.ao_to_vcol(obj, samples=32, distance=1.5, ground_z=0.0, tint="#d9a7a0")

COLOR_0 = tint × AO. glTF/Three.js multiply COLOR_0 into the base colour, so kit materials stay plain
(shared tileable kit textures) while every prop still gets contact shading + per-variant tint.
use_in_material() wires the same multiply into the Blender material so lookdev renders match.
"""
import math
import random
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def _hex_lin(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]


def _hemisphere(n, seed=7):
    rng = random.Random(seed)
    dirs = []
    for i in range(n):  # cosine-weighted
        u, v = rng.random(), rng.random()
        r, th = math.sqrt(u), 2 * math.pi * v
        dirs.append((r * math.cos(th), r * math.sin(th), math.sqrt(max(0.0, 1 - u))))
    return dirs


def ao_to_vcol(obj, samples=32, distance=1.5, ground_z=None, tint=None, strength=1.0, floor=0.25, name="Col",
               multiply_existing=False):
    """multiply_existing: keep per-vertex colours already in `name` (e.g. joined parts with different tints)
    and multiply the AO into them, instead of overwriting with tint × AO."""
    me = obj.data
    prev = None
    if multiply_existing and name in me.color_attributes:
        ca0 = me.color_attributes[name]
        if ca0.domain == "POINT":
            prev = [tuple(d.color) for d in ca0.data]
        else:  # corner domain → average per vertex
            acc = [[0.0, 0.0, 0.0, 0] for _ in me.vertices]
            for li, d in enumerate(ca0.data):
                vi = me.loops[li].vertex_index
                for k in range(3):
                    acc[vi][k] += d.color[k]
                acc[vi][3] += 1
            prev = [(a[0] / max(a[3], 1), a[1] / max(a[3], 1), a[2] / max(a[3], 1), 1.0) for a in acc]
    dg = bpy.context.evaluated_depsgraph_get()
    tree = BVHTree.FromObject(obj, dg)
    hemi = _hemisphere(samples)
    tint_c = _hex_lin(tint) if tint else [1.0, 1.0, 1.0]
    if name in me.color_attributes:
        me.color_attributes.remove(me.color_attributes[name])
    ca = me.color_attributes.new(name, "FLOAT_COLOR", "POINT")
    mw = obj.matrix_world
    for v in me.vertices:
        n = v.normal.normalized()
        t = n.orthogonal().normalized()
        b = n.cross(t)
        p = v.co + n * 0.01
        hit = 0
        for dx, dy, dz in hemi:
            d = (t * dx + b * dy + n * dz).normalized()
            loc, _, _, dist = tree.ray_cast(p, d, distance)
            if loc is not None:
                hit += 1 - (dist / distance) * 0.5      # near hits occlude more
            elif ground_z is not None:
                pw = mw @ p
                dw = (mw.to_3x3() @ d).normalized()
                if dw.z < -1e-4:
                    tg = (ground_z - pw.z) / dw.z
                    if 0 < tg < distance:
                        hit += 1 - (tg / distance) * 0.5
        ao = 1.0 - strength * hit / samples
        ao = floor + (1 - floor) * max(0.0, ao)
        base = prev[v.index] if prev else tint_c
        ca.data[v.index].color = (base[0] * ao, base[1] * ao, base[2] * ao, 1.0)
    me.color_attributes.active_color = ca
    return ca


def use_in_material(mat, name="Col"):
    """Multiply the colour attribute into Base Color (Blender lookdev parity with Three.js COLOR_0)."""
    nt = mat.node_tree
    if any(n.type == "VERTEX_COLOR" for n in nt.nodes):
        return mat
    bsdf = nt.nodes["Principled BSDF"]
    base = bsdf.inputs["Base Color"]
    prev = base.links[0].from_socket if base.links else None
    vc = nt.nodes.new("ShaderNodeVertexColor"); vc.layer_name = name; vc.location = (-450, 500)
    mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.location = (-150, 450)
    mix.inputs["Factor"].default_value = 1.0
    if prev:
        nt.links.new(prev, mix.inputs["A"])
    nt.links.new(vc.outputs["Color"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], base)
    return mat
