"""
Stage 2e — LOD1 / LOD2 for the baked Sunny (run after sunny_bake.py + sunny_anim.py).

    blender -b assets/blender/source/ship/SHP_Sunny.blend -P sunny_lod.py

Decimated copies of the static bodies share the LOD0 atlas materials/UVs (no new textures).
Sails + flag stay LOD0 at all distances (cheap, and they carry morph clips / vertex waves).
extras.lod_distance (metres) → THREE.LOD levels (tools/viewer/main.js buildLODs).
"""
import os
import sys
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
import rp_common as rp  # noqa: E402

EXP = bpy.data.collections["EXPORT_SHP_Sunny"]
DIST = {0: 0.0, 1: 70.0, 2: 220.0}
TARGETS = {  # base name -> (LOD1 tris, LOD2 tris)
    "SHP_Sunny_BodyA": (72000, 15000),
    "SHP_Sunny_BodyB": (32000, 7500),
    "SHP_Sunny_Glass": (900, None),   # glass dropped at LOD2
}

# idempotent: remove previous LOD1/LOD2 objects
for o in list(EXP.objects):
    if o.name.endswith(("_LOD1", "_LOD2")):
        me = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if me.users == 0:
            bpy.data.meshes.remove(me)

for o in EXP.objects:
    if o.name.endswith("_LOD0"):
        o["lod_distance"] = DIST[0]

report = {}
for base, targets in TARGETS.items():
    src = EXP.objects[f"{base}_LOD0"]
    t0 = rp.tri_count(src)
    report[base] = {"LOD0": t0}
    for lvl, target in ((1, targets[0]), (2, targets[1])):
        if target is None:
            continue
        o = src.copy()
        o.data = src.data.copy()
        o.name = o.data.name = f"{base}_LOD{lvl}"
        EXP.objects.link(o)
        if o.data.shape_keys:
            o.shape_key_clear()
        dec = o.modifiers.new("Decimate", "DECIMATE")
        dec.decimate_type = "COLLAPSE"
        dec.ratio = min(1.0, target / max(t0, 1))
        dec.use_collapse_triangulate = True
        rp.apply_all_modifiers(o)
        o["lod_distance"] = DIST[lvl]
        o["rp_allow_nonmanifold"] = True
        report[base][f"LOD{lvl}"] = rp.tri_count(o)
    rp.log(f"{base}: {report[base]}")

rp.report([o for o in EXP.objects], "EXPORT_SHP_Sunny(LODs)", out_json=os.path.join(rp.RENDERS_DIR, "stage2", "lod_report.json"))
rp.save_blend(bpy.data.filepath)
