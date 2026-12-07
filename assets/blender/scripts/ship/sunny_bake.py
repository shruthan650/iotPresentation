"""
Stage 2c — bake the editable Sunny (SRC_SHP_Sunny) into web-ready atlases + an export collection.

    blender -b assets/blender/source/ship/SHP_Sunny.blend -P sunny_bake.py [-- --res 4096 --ao 48]

Groups (each → one mesh, one material, one draw call):
  BodyA  (4K)  hull, cream trim, studs, hatches, emblems, figurehead
  BodyB  (4K)  deck, masts/yards/nest, rigging, deckhouse/turret, props, tangerine grove
  Glass        objects whose only material is M_SHP_Glass (plain material, no textures)
  MainSail (2K) / MizzenSail (1K) / Flag (1K)  separate: animated (morphs / vertex waves), double-sided
Writes textures/source/baked/ship/T_SHP_Sunny_<Group>_{BC,N,ORM}.png and collection EXPORT_SHP_Sunny
(objects named <...>_LOD0), then saves the .blend.
"""
import os
import sys
import time
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
import rp_common as rp  # noqa: E402
import rp_materials as rpm  # noqa: E402
import rp_bake  # noqa: E402

args = rp.script_args()
RES = int(args[args.index("--res") + 1]) if "--res" in args else 4096
AO = int(args[args.index("--ao") + 1]) if "--ao" in args else 48
TEX = os.path.join(rp.TEX_SOURCE_DIR, "baked", "ship")

SRC = bpy.data.collections["SRC_SHP_Sunny"]
for name in ("EXPORT_SHP_Sunny", "BAKE_SHP_Sunny"):     # idempotent re-runs
    old = bpy.data.collections.get(name)
    if old:
        for o in list(old.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old)
EXP = rp.get_collection("EXPORT_SHP_Sunny")
TMP = rp.get_collection("BAKE_SHP_Sunny")

A_PREFIXES = ("SHP_Sunny_Hull", "SHP_Sunny_RailRoll", "SHP_Sunny_LowerBand", "SHP_Sunny_Scroll", "SHP_Sunny_Stud",
              "SHP_Sunny_Fig", "SHP_Sunny_Hatch", "SHP_Sunny_Emblem")
SAILS = {"SHP_Sunny_MainSail": 2048, "SHP_Sunny_MizzenSail": 1024, "SHP_Sunny_Flag": 1024}


def group_of(o):
    base = o.name
    if base in SAILS:
        return base
    mats = {s.material.name for s in o.material_slots if s.material}
    if mats == {"M_SHP_Glass"}:
        return "Glass"
    if base.startswith(A_PREFIXES):
        return "BodyA"
    return "BodyB"


bpy.context.view_layer.update()
groups = {}
for o in SRC.all_objects:
    if o.type == "MESH":
        groups.setdefault(group_of(o), []).append(o)
rp.log("groups: " + ", ".join(f"{k}={len(v)}" for k, v in groups.items()))


def realized_copy(o):
    """Single-user copy with the world transform baked in (instances → real geometry)."""
    c = o.copy()
    c.data = o.data.copy()
    c.parent = None
    TMP.objects.link(c)
    c.data.transform(o.matrix_world)
    c.matrix_world.identity()
    for m in list(c.modifiers):
        c.modifiers.remove(m)
    return c


def join(objs, name):
    copies = [realized_copy(o) for o in objs]
    if len(copies) > 1:
        with bpy.context.temp_override(active_object=copies[0], selected_editable_objects=copies, selected_objects=copies):
            bpy.ops.object.join()
    j = copies[0]
    j.name = j.data.name = name
    return j


# hide the editable sources from render so they don't occlude their joined copies in the AO bake
SRC.hide_render = True
scn = bpy.context.scene
if scn.world is None:
    scn.world = bpy.data.worlds.new("WORLD_Bake")
try:
    scn.world.light_settings.distance = 1.2   # AO reach in metres (ship-scale contact shadows)
except AttributeError:
    pass

stats = {}
joined = {}
for g in ("BodyA", "BodyB", "Glass", *SAILS):
    if g not in groups:
        continue
    short = g.replace("SHP_Sunny_", "")
    joined[g] = join(groups[g], f"SHP_Sunny_{short}_LOD0_SRC")

for g, j in joined.items():
    short = g.replace("SHP_Sunny_", "")
    t0 = time.time()
    if g == "Glass":
        exp = j.copy(); exp.data = j.data.copy()
        exp.name = exp.data.name = "SHP_Sunny_Glass_LOD0"
        EXP.objects.link(exp)
        continue
    if g in SAILS:
        # sails keep their 0..1 grid UVs (decal space) as the bake UV
        j.data.uv_layers.new(name=rp_bake.BAKE_UV)
        res = SAILS[g]
        double = True
    else:
        rpm.smart_uv(j, rp_bake.BAKE_UV, angle=60, margin=0.0025, make_active=False)
        res = RES
        double = False
    exp = rp_bake.bake_to_gltf(j, EXP, f"T_SHP_Sunny_{short}", res=res, ao_samples=AO, tex_dir=TEX,
                               mat_name=f"M_SHP_Sunny_{short}", double_sided=double)
    stats[g] = {"tris": rp.tri_count(exp), "res": res, "seconds": round(time.time() - t0, 1)}
    rp.log(f"{g}: {stats[g]}")

# clean up temporary joined sources; restore editability
for o in list(TMP.objects):
    bpy.data.objects.remove(o, do_unlink=True)
bpy.data.collections.remove(TMP)
SRC.hide_render = False
for o in EXP.objects:
    o["rp_allow_nonmanifold"] = True   # merged parts: open shells (deck edge, sails) are expected

rp.report(list(EXP.objects), "EXPORT_SHP_Sunny", out_json=os.path.join(rp.RENDERS_DIR, "stage2", "bake_report.json"))
rp.save_blend(bpy.data.filepath)
