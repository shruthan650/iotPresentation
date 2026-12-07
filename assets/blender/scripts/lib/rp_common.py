"""
Roger Pirates — shared Blender helpers.

Imported by every generator / export script. Run Blender as:
    blender -b [file.blend] -P <script.py> -- [args]

Conventions (see plan §9):
    Object names:   <PREFIX>_<Asset>_<Part>[_<Variant>][_LOD#]
    Materials:      M_<PREFIX>_<Name>
    Textures:       T_<Asset>_<Part>_<Map>   (Map in BC, N, ORM, E)
    Collections:    EXPORT_<name> contents are exported to GLB.
    Units:          1 BU = 1 metre, +Z up in Blender (+Y up after glTF export).
"""
import os
import re
import sys
import json
import bpy
import bmesh

# ---------------------------------------------------------------- paths
LIB_DIR = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_DIR = os.path.dirname(LIB_DIR)
BLENDER_DIR = os.path.dirname(SCRIPTS_DIR)
ASSETS_DIR = os.path.dirname(BLENDER_DIR)
PROJECT_DIR = os.path.dirname(ASSETS_DIR)

SOURCE_DIR = os.path.join(BLENDER_DIR, "source")
RENDERS_DIR = os.path.join(BLENDER_DIR, "renders")
TEX_SOURCE_DIR = os.path.join(ASSETS_DIR, "textures", "source")
EXPORT_RAW_DIR = os.path.join(ASSETS_DIR, "exports", "raw")
EXPORT_WEB_DIR = os.path.join(ASSETS_DIR, "exports", "web")
DATA_DIR = os.path.join(ASSETS_DIR, "data")

PREFIXES = ("SHP", "ISL", "ENV", "FX", "PRM", "CAM", "WORLD", "TST")
NAME_RE = re.compile(r"^(%s)_[A-Za-z0-9]+(_[A-Za-z0-9]+)*$" % "|".join(PREFIXES))
MAT_RE = re.compile(r"^M_(%s)_[A-Za-z0-9]+(_[A-Za-z0-9]+)*$" % "|".join(PREFIXES))


def script_args():
    """Arguments after '--' on the Blender command line."""
    argv = sys.argv
    return argv[argv.index("--") + 1:] if "--" in argv else []


def log(msg):
    print(f"[RP] {msg}", flush=True)


# ---------------------------------------------------------------- scene
def reset_scene(unit_scale=1.0):
    """Start from an empty scene with metric units."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scn = bpy.context.scene
    scn.unit_settings.system = "METRIC"
    scn.unit_settings.scale_length = unit_scale
    scn.render.fps = 30
    return scn


def get_collection(name, parent=None):
    """Get or create a collection linked under parent (default: scene root)."""
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
    parent = parent or bpy.context.scene.collection
    if col.name not in [c.name for c in parent.children]:
        parent.children.link(col)
    return col


def link_only(obj, col):
    """Move obj so it lives only in col."""
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)
    return obj


def new_mesh_object(name, col, bm=None, mesh=None):
    mesh = mesh or bpy.data.meshes.new(name)
    if bm is not None:
        bm.to_mesh(mesh)
        bm.free()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    return obj


def shade_smooth(obj, angle_deg=40.0):
    """Smooth shading with angle-based sharp edges (works in Blender 4.1+/5.x)."""
    import math
    mesh = obj.data
    for p in mesh.polygons:
        p.use_smooth = True
    try:
        # Blender >= 4.1: operator on the object
        with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj],
                                       selected_editable_objects=[obj]):
            bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angle_deg))
    except Exception:
        pass


def apply_all_modifiers(obj):
    with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj]):
        for m in list(obj.modifiers):
            bpy.ops.object.modifier_apply(modifier=m.name)


def save_blend(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # Textures stay external (not packed) so they remain editable source files.
    bpy.ops.wm.save_as_mainfile(filepath=path, relative_remap=True)
    log(f"saved {path}")


# ---------------------------------------------------------------- materials
def make_material(name, base=(0.8, 0.8, 0.8), metallic=0.0, roughness=0.5, double_sided=False):
    """Principled material with glTF-friendly defaults.

    Opaque assets are single-sided by default (backface culling on → glTF doubleSided=false),
    which halves fragment work on closed meshes. Sails, flags, leaves pass double_sided=True.
    """
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = not double_sided
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


def gltf_output_group():
    """The custom node group the Blender glTF exporter reads occlusion from."""
    ng = bpy.data.node_groups.get("glTF Material Output")
    if ng is None:
        ng = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        ng.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
        ng.interface.new_socket(name="Thickness", in_out="INPUT", socket_type="NodeSocketFloat")
    return ng


def link_occlusion(mat, socket):
    """Route a float socket (e.g. R of an ORM texture) to glTF occlusionTexture."""
    nt = mat.node_tree
    node = next((n for n in nt.nodes if n.type == "GROUP" and n.node_tree == gltf_output_group()), None)
    if node is None:
        node = nt.nodes.new("ShaderNodeGroup")
        node.node_tree = gltf_output_group()
        node.location = (300, -400)
    nt.links.new(socket, node.inputs["Occlusion"])
    return node


# ---------------------------------------------------------------- animation clips
def push_clip(id_data, clip_name):
    """Stash the id's active action on an NLA track named clip_name and clear the active action.

    export_glb.py exports in ACTIONS mode: each stashed action becomes one glTF animation named
    clip_name, and object-transform clips and shape-key (morph) clips stay separate. Leaving no
    action active is what prevents the exporter from merging them (verified on Blender 5.3).
    id_data is an Object, or a Key datablock (mesh.shape_keys) for morph clips.
    """
    ad = id_data.animation_data
    if ad is None or ad.action is None:
        raise ValueError(f"{id_data.name}: no active action to push as clip '{clip_name}'")
    act = ad.action
    # Blender 4.4+ "slotted actions": a strip must point at the same slot the ID was animated
    # through, otherwise it silently evaluates nothing (seen on shape-key Key datablocks).
    slot = getattr(ad, "action_slot", None)
    act.name = clip_name
    act.use_fake_user = True
    track = ad.nla_tracks.new()
    track.name = clip_name
    start = int(act.frame_range[0])
    strip = track.strips.new(clip_name, start, act)
    strip.name = clip_name
    if slot is not None and hasattr(strip, "action_slot"):
        strip.action_slot = slot
    ad.action = None
    return track


def set_color_attr(obj, name="Col"):
    """Make `name` both the active AND render colour attribute. Meshes built via bmesh float_color layers get
    render_color_index = -1, and the glTF exporter (export_vertex_color='ACTIVE') then writes a WHITE COLOR_0
    and pushes the real colours to COLOR_1."""
    ca = obj.data.color_attributes
    ca.active_color = ca[name]
    ca.render_color_index = ca.active_color_index


# ---------------------------------------------------------------- stats / lint
def tri_count(obj):
    """Evaluated triangle count (after modifiers)."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    n = sum(len(p.vertices) - 2 for p in me.polygons)
    ev.to_mesh_clear()
    return n


def lint_objects(objs):
    """Return list of problems for a set of mesh objects (plan §12)."""
    problems = []
    for o in objs:
        if o.type == "MESH":
            if not NAME_RE.match(o.name.split(".")[0]) or "." in o.name:
                problems.append(f"{o.name}: name violates convention")
            if any(abs(s - 1.0) > 1e-4 for s in o.scale) and not o.get("rp_allow_scale"):
                problems.append(f"{o.name}: unapplied scale {tuple(round(s, 3) for s in o.scale)}")
            if len(o.data.uv_layers) == 0 and not o.get("rp_allow_no_uv"):
                problems.append(f"{o.name}: no UV map")
            bm = bmesh.new()
            bm.from_mesh(o.data)
            nm = [e for e in bm.edges if not e.is_manifold and not e.is_boundary]
            bm.free()
            if nm and not o.get("rp_allow_nonmanifold"):
                problems.append(f"{o.name}: {len(nm)} non-manifold edges")
            for slot in o.material_slots:
                m = slot.material
                if m is None:
                    problems.append(f"{o.name}: empty material slot")
                elif not MAT_RE.match(m.name):
                    problems.append(f"{o.name}: material '{m.name}' violates convention")
    for img in bpy.data.images:
        if img.source == "FILE" and img.filepath and not os.path.exists(bpy.path.abspath(img.filepath)):
            problems.append(f"image '{img.name}' missing on disk: {img.filepath}")
    return problems


def report(objs, label, out_json=None):
    rows = [{"name": o.name, "tris": tri_count(o)} for o in objs if o.type == "MESH"]
    total = sum(r["tris"] for r in rows)
    problems = lint_objects(objs)
    log(f"{label}: {len(rows)} meshes, {total:,} tris")
    for r in sorted(rows, key=lambda r: -r["tris"]):
        log(f"   {r['tris']:>9,}  {r['name']}")
    if problems:
        log(f"LINT: {len(problems)} problem(s)")
        for p in problems:
            log(f"   ! {p}")
    else:
        log("LINT: clean")
    if out_json:
        os.makedirs(os.path.dirname(out_json), exist_ok=True)
        with open(out_json, "w") as f:
            json.dump({"label": label, "total_tris": total, "objects": rows, "problems": problems}, f, indent=2)
    return total, problems


# ---------------------------------------------------------------- preview renders
def setup_preview_render(res=(1280, 720), engine="BLENDER_EEVEE", samples=32):
    scn = bpy.context.scene
    for eng in (engine, "BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            scn.render.engine = eng
            break
        except TypeError:
            continue
    scn.render.resolution_x, scn.render.resolution_y = res
    scn.render.film_transparent = False
    try:
        scn.eevee.taa_render_samples = samples
    except AttributeError:
        pass
    scn.view_settings.view_transform = "AgX" if "AgX" in [
        i.identifier for i in scn.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    return scn


def add_studio_lighting(strength=3.0, sky_color=(0.55, 0.7, 0.95)):
    """Simple sun + sky world for review renders."""
    scn = bpy.context.scene
    world = bpy.data.worlds.new("WORLD_Preview")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (*sky_color, 1.0)
    bg.inputs[1].default_value = 0.8
    scn.world = world
    sun_data = bpy.data.lights.new("TST_Sun", type="SUN")
    sun_data.energy = strength
    sun_data.angle = 0.05
    sun = bpy.data.objects.new("TST_Sun", sun_data)
    scn.collection.objects.link(sun)
    sun.rotation_euler = (0.9, 0.2, 0.6)
    return sun


def look_at_camera(name, location, target, lens=50.0):
    from mathutils import Vector
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens
    cam_data.clip_end = 20000
    cam = bpy.data.objects.new(name, cam_data)
    bpy.context.scene.collection.objects.link(cam)
    cam.location = location
    direction = Vector(target) - Vector(location)
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam
    return cam


def render_to(path, retries=1):
    """Review render. Never fatal: a locked/unsavable preview file (seen when an image viewer held
    the PNG) must not abort an asset build. Retries once, then writes a uniquely named fallback."""
    import time
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for attempt in range(retries + 1):
        target = path if attempt == 0 else path.replace(".png", f"_retry{attempt}.png")
        try:
            bpy.context.scene.render.filepath = target
            bpy.ops.render.render(write_still=True)
            log(f"rendered {target}")
            return target
        except RuntimeError as e:
            log(f"WARNING preview render failed ({e}); attempt {attempt + 1}/{retries + 1}")
            time.sleep(1.0)
    log(f"WARNING giving up on preview {path} (build continues)")
    return None
