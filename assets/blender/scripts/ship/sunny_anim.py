"""
Stage 2d — sail morph targets + named clips on the BAKED export sails (run after sunny_bake.py).

    blender -b assets/blender/source/ship/SHP_Sunny.blend -P sunny_anim.py

Shape keys (per sail): Basis (rest billow) · Full (deep billow) · Furl (gathered under the yard) · Luff (slack ripple)
Clips (glTF animations, morph weights):
  SHP_MainSail_Idle   4 s loop  — breathing: Full 0→0.25→0, Luff ripple 0→0.3→0
  SHP_MainSail_Full   1.5 s     — Full 0→1 (hold last frame)
  SHP_MainSail_Furl   3 s       — Furl 0→1
  SHP_MizzenSail_*    same set for the mizzen
Shapes are computed from each vertex's sail UV (u across, v down) as deltas from the exported rest
position, so they are independent of vertex order and survive bake/export unchanged.
"""
import os
import sys
import math
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
sys.path.insert(0, HERE)
import rp_common as rp  # noqa: E402
from sunny_params import DIM  # noqa: E402

FPS = bpy.context.scene.render.fps  # 30


def vertex_uv(me):
    """Per-vertex (u, v_down) from the first UV layer (sails: 0..1 grid, v=1 at the head)."""
    uv = me.uv_layers[0].data
    out = [None] * len(me.vertices)
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            if out[vi] is None:
                x, y = uv[li].uv
                out[vi] = (x, 1.0 - y)
    return out


def main_offsets(u, v, kind):
    """Displacement from rest for the main sail (forward = +Y in Blender)."""
    H, Bl = DIM["sail_h"], DIM["sail_billow"]
    rest_b = Bl * math.sin(math.pi * u) ** 0.9 * math.sin(math.pi * min(1.0, 0.12 + v * 0.88)) ** 0.8
    if kind == "Full":
        return Vector((0, rest_b * 0.65, 0.12 * v))                  # +65% belly, foot lifts slightly
    if kind == "Luff":
        rip = 0.22 * math.sin(6 * math.pi * u + 2.5 * v) * math.sin(math.pi * v)
        return Vector((0, -rest_b * 0.7 + rip, -0.05 * v))           # belly collapses, canvas ripples
    if kind == "Furl":
        z_target = -0.35 - 0.55 * v                                  # whole sail gathered into ~0.9 m band
        fold = 0.18 * math.sin(14 * math.pi * u) * (0.4 + v)
        return Vector((0, -rest_b + 0.35 * math.sin(math.pi * v) + fold, z_target + v * H))
    raise ValueError(kind)


def mizzen_offsets(u, v, kind):
    sh = 6.4
    rest_b = 0.6 * math.sin(math.pi * u) * math.sin(math.pi * min(1.0, 0.15 + v * 0.85))
    if kind == "Full":
        return Vector((0, rest_b * 0.9, 0.08 * v))
    if kind == "Luff":
        rip = 0.12 * math.sin(5 * math.pi * u + 2.0 * v) * math.sin(math.pi * v)
        return Vector((0, -rest_b * 0.7 + rip, -0.04 * v))
    if kind == "Furl":
        fold = 0.1 * math.sin(10 * math.pi * u) * (0.4 + v)
        return Vector((0, -rest_b + 0.2 * math.sin(math.pi * v) + fold, -0.3 - 0.4 * v + v * sh))
    raise ValueError(kind)


def add_keys(obj, offset_fn):
    me = obj.data
    if me.shape_keys:
        obj.shape_key_clear()
    uvs = vertex_uv(me)
    obj.shape_key_add(name="Basis", from_mix=False)
    for kind in ("Full", "Furl", "Luff"):
        sk = obj.shape_key_add(name=kind, from_mix=False)
        for i, (u, v) in enumerate(uvs):
            sk.data[i].co = me.vertices[i].co + offset_fn(u, v, kind)
    return me.shape_keys


def clip(keys, clip_name, frames):
    """frames: {key_name: [(frame, value), ...]} → one stashed action (ACTIONS-mode export)."""
    for kb in keys.key_blocks[1:]:
        kb.value = 0.0
    # Key EVERY morph (in key-block order) in EVERY clip: the exporter maps a clip's F-curves onto
    # glTF morph-weight slots by curve order, so a clip keying only [Full, Luff] wrote Luff into the
    # Furl slot (verified: the Idle clip rendered a furled sail). Unused morphs get flat zeros.
    all_frames = sorted({f for pts in frames.values() for f, _ in pts})
    for kb in keys.key_blocks[1:]:
        pts = dict(frames.get(kb.name, []))
        for f in all_frames:
            if f in pts:
                val = pts[f]
            else:  # interpolate the clip's own curve, or 0 when this morph isn't used by the clip
                src = frames.get(kb.name)
                if not src:
                    val = 0.0
                else:
                    before = [p for p in src if p[0] <= f][-1:] or src[:1]
                    after = [p for p in src if p[0] >= f][:1] or src[-1:]
                    (f0, v0), (f1, v1) = before[0], after[0]
                    val = v0 if f1 == f0 else v0 + (v1 - v0) * (f - f0) / (f1 - f0)
            kb.value = val
            kb.keyframe_insert("value", frame=f)
    act = keys.animation_data.action
    for fc in getattr(act, "fcurves", []) or []:
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
    rp.push_clip(keys, clip_name)
    for kb in keys.key_blocks[1:]:
        kb.value = 0.0


EXP = bpy.data.collections["EXPORT_SHP_Sunny"]
# idempotent re-runs: drop previous clip actions (fake-user) so new ones keep their exact names
for act in list(bpy.data.actions):
    if act.name.startswith(("SHP_MainSail_", "SHP_MizzenSail_")):
        bpy.data.actions.remove(act)
s = FPS
for obj_name, prefix, fn in (("SHP_Sunny_MainSail_LOD0", "SHP_MainSail", main_offsets),
                             ("SHP_Sunny_MizzenSail_LOD0", "SHP_MizzenSail", mizzen_offsets)):
    o = EXP.objects[obj_name]
    keys = add_keys(o, fn)
    if keys.animation_data:
        keys.animation_data_clear()
    clip(keys, f"{prefix}_Idle", {"Full": [(1, 0.0), (1 + 2 * s, 0.25), (1 + 4 * s, 0.0)],
                                   "Luff": [(1, 0.0), (1 + 1 * s, 0.3), (1 + 2 * s, 0.05), (1 + 3 * s, 0.3), (1 + 4 * s, 0.0)]})
    clip(keys, f"{prefix}_Full", {"Full": [(1, 0.0), (1 + int(1.5 * s), 1.0)]})
    clip(keys, f"{prefix}_Furl", {"Furl": [(1, 0.0), (1 + 3 * s, 1.0)], "Full": [(1, 0.0), (1 + 3 * s, 0.0)]})
    rp.log(f"{obj_name}: shape keys {[k.name for k in keys.key_blocks]}, clips {[t.name for t in keys.animation_data.nla_tracks]}")

bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 4 * s + 1
rp.save_blend(bpy.data.filepath)
