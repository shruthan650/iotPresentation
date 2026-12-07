"""
Export one EXPORT_* collection of a .blend to a raw GLB (plan §10, step 1).

Usage:
    blender -b <file.blend> -P export_glb.py -- <collection_name> <out.glb> [--anim-mode ACTIONS|NLA_TRACKS|SCENE]

The raw GLB keeps PNG textures and uncompressed geometry; tools/pipeline/optimize.mjs
produces the web version (meshopt + KTX2).
"""
import os
import sys
import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import rp_common as rp  # noqa: E402

args = rp.script_args()
if len(args) < 2:
    raise SystemExit("usage: -- <collection_name> <out.glb> [--anim-mode MODE]")
col_name, out_path = args[0], os.path.abspath(args[1])
# Default ACTIONS with every clip stashed on an NLA strip and NO active action (rp_common.push_clip):
# each action -> one glTF clip, object and shape-key clips stay separate.
# (Verified on Blender 5.3: NLA_TRACKS mode samples shape-key strips as constant 0 unless the
#  action is also active, and ACTIONS mode merges clips that are simultaneously active.)
anim_mode = args[args.index("--anim-mode") + 1] if "--anim-mode" in args else "ACTIONS"

col = bpy.data.collections.get(col_name)
if col is None:
    raise SystemExit(f"collection '{col_name}' not found; have: {[c.name for c in bpy.data.collections]}")

# Make the target collection the active layer collection so use_active_collection works.
def find_layer_col(layer_col, name):
    if layer_col.collection.name == name:
        return layer_col
    for child in layer_col.children:
        hit = find_layer_col(child, name)
        if hit:
            return hit
    return None

vl = bpy.context.view_layer
lc = find_layer_col(vl.layer_collection, col_name)
vl.active_layer_collection = lc

desired = dict(
    filepath=out_path,
    export_format="GLB",
    use_active_collection=True,
    use_active_collection_with_nested=True,
    use_visible=False,
    use_renderable=False,
    export_apply=True,
    export_yup=True,
    export_texcoords=True,
    export_normals=True,
    export_tangents=True,
    export_vertex_color="ACTIVE",  # clouds/foliage carry shading in COLOR_0
    export_active_vertex_color_when_no_material=True,
    export_materials="EXPORT",
    export_image_format="AUTO",
    export_extras=True,
    export_cameras=True,
    export_lights=False,
    export_animations=True,
    export_animation_mode=anim_mode,
    export_frame_range=False,
    # rest transform = the .blend's CURRENT frame (default is frame_start, which gave the bubble a
    # scale-0 rest pose because its form clip starts at 0). All other assets' clips start at rest on frame 1.
    export_current_frame=True,
    export_force_sampling=True,
    export_morph=True,
    export_morph_normal=True,
    export_morph_tangent=False,
    export_skins=True,
    export_gpu_instances=True,
    export_draco_mesh_compression_enable=False,  # compression happens in the web pipeline
)

op_props = {p.identifier for p in bpy.ops.export_scene.gltf.get_rna_type().properties}
kwargs = {k: v for k, v in desired.items() if k in op_props}
skipped = sorted(set(desired) - set(kwargs))
if skipped:
    rp.log(f"exporter does not expose (skipped): {skipped}")

os.makedirs(os.path.dirname(out_path), exist_ok=True)
objs = [o for o in col.all_objects]

# Triangulate before export so the exporter can compute MikkTSpace tangents that match the Blender
# normal bakes (n-gons -> "Could not calculate tangents" -> Three.js falls back to derivative normals).
# This session never saves the .blend, so the editable sources keep their quads/n-gons.
import bmesh  # noqa: E402
tri_mesh, tri_mod = 0, 0
done_meshes = set()
for o in objs:
    if o.type != "MESH":
        continue
    if o.modifiers:
        if o.data.shape_keys:
            rp.log(f"WARNING {o.name}: has modifiers AND shape keys; not triangulated (apply modifiers in source)")
            continue
        m = o.modifiers.new("__export_triangulate", "TRIANGULATE")
        m.quad_method, m.ngon_method, m.keep_custom_normals = "BEAUTY", "BEAUTY", True
        tri_mod += 1
    elif o.data.name not in done_meshes and any(len(p.vertices) > 3 for p in o.data.polygons):
        bm = bmesh.new()
        bm.from_mesh(o.data)  # shape-key layers are preserved through bmesh
        bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method="BEAUTY", ngon_method="BEAUTY")
        bm.to_mesh(o.data)
        bm.free()
        done_meshes.add(o.data.name)
        tri_mesh += 1
rp.log(f"triangulated for export: {tri_mesh} meshes in place, {tri_mod} via modifier")
rp.report(objs, f"export {col_name}")
bpy.ops.export_scene.gltf(**kwargs)
rp.log(f"exported {out_path} ({os.path.getsize(out_path):,} bytes)")
