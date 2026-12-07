"""
QA: does the ship's route clear every island? Casts rays straight down over the ship footprint along route.json.

    blender -b --factory-startup -P check_route_clearance.py

For every route sample within reach of an island, the 2×-scaled Sunny's footprint (bow/stern ±H, port/starboard ±B, plus
centre) is tested against that island's export meshes (runtime water/cloud/rainbow meshes and spawn empties ignored).
A hit above −1 m (land, sand, shallows, rocks) under the hull = collision. Prints offending stretches and writes
assets/blender/renders/stage6/route_clearance.json.
"""
import os
import sys
import json
import math
import bpy
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import rp_common as rp  # noqa: E402

route = json.load(open(os.path.join(rp.DATA_DIR, "route.json")))
SS = route.get("ship", {}).get("scale", 1.0)
HALF_L, HALF_B, MARGIN = 12.5 * SS, 7.4 * SS, 6.0           # Sunny ≈ 25 × 14.7 m at scale 1
SKIP = ("Fall", "Pool", "Cloud", "Rainbow", "LightShaft", "Bubble", "Dome", "Moon")
samples = route["route"]["samples"]
out = {}
for k, I in route["islands"].items():
    rp.reset_scene()
    path = os.path.join(rp.SOURCE_DIR, "islands", f"ISL_{k.capitalize()}.blend")
    coll = f"EXPORT_ISL_{k.capitalize()}"
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.collections = [coll]
    c = dst.collections[0]
    dg = bpy.context.evaluated_depsgraph_get()
    verts, polys = [], []
    for o in c.all_objects:
        if o.type != "MESH" or any(s in o.name for s in SKIP) or o.get("rp_runtime_material"):
            continue
        me = o.evaluated_get(dg).to_mesh()
        base = len(verts)
        mw = o.matrix_world
        verts += [mw @ v.co for v in me.vertices]
        polys += [[base + i for i in p.vertices] for p in me.polygons]
        o.evaluated_get(dg).to_mesh_clear()
    bvh = BVHTree.FromPolygons(verts, polys)
    cx, cz = I["position"][0], I["position"][2]               # three → blender: (x, -z)
    ctr = Vector((cx, -cz, 0)); yaw = I["rotation_y"]
    inv = Matrix.Rotation(-yaw, 3, "Z")
    hits = []
    for smp in samples:
        p = Vector((smp["p"][0], -smp["p"][2], 0)); t = Vector((smp["t"][0], -smp["t"][2], 0)).normalized()
        if (p - ctr).length > 2600:
            continue
        side = Vector((-t.y, t.x, 0))
        for a in (-HALF_L - MARGIN, 0, HALF_L + MARGIN):
            for b in (-HALF_B - MARGIN, 0, HALF_B + MARGIN):
                q = inv @ (p + t * a + side * b - ctr)
                loc, nrm, idx, dist = bvh.ray_cast(Vector((q.x, q.y, 600)), Vector((0, 0, -1)))
                if loc is not None and loc.z > -1.0:
                    hits.append({"s": smp["s"], "local": [round(q.x, 1), round(q.y, 1)], "z": round(loc.z, 1)})
                    break
            else:
                continue
            break
    out[k] = hits
    if hits:
        ss = [h["s"] for h in hits]
        rp.log(f"{k}: {len(hits)} colliding samples, s {min(ss):.0f}–{max(ss):.0f} m; e.g. local {hits[0]['local']} z {hits[0]['z']}")
    else:
        rp.log(f"{k}: route clear")
json.dump(out, open(os.path.join(rp.RENDERS_DIR, "stage6", "route_clearance.json"), "w"), indent=1)
