"""
Roger Pirates — master material library (Stage 1, plan §0 'Stylized PBR').

Every master is an editable node graph built from the tileable texture kit
(assets/textures/source/kit/T_KIT_*), parameterised by colour / wear / tiling.
Sources use the "UVMap" UV layer at world-scaled tiling (see uv_world_scale).

Masters with mixing/procedural logic (paint, gold, iron, tinted kits) are NOT directly
glTF-exportable: assets bake them to texture sets with rp_bake.bake_to_gltf().

    import rp_materials as rpm
    m = rpm.paint("M_SHP_PaintRed", "#c0392b", wear=0.25)
"""
import os
import bpy
import bmesh
import rp_common as rp

KIT_DIR = os.path.join(rp.TEX_SOURCE_DIR, "kit")

# Palette from the references (plan §1A + island notes). sRGB hex.
PALETTE = {
    "sunny_red": "#c0392b", "sunny_cream": "#f2e6cc", "sunny_gold": "#f2c230", "sunny_orange": "#e8862a",
    "sunny_black": "#1c1c1f", "bone_white": "#f4efe2", "marine_teal": "#3f9c9a", "wano_navy": "#22305a",
    "wano_lacquer": "#c8272d", "skypiea_roof": "#8a5a3a", "fishman_pink": "#f2a7b8", "elbaf_teal_glow": "#3fe0d0",
}


def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_lin(h, a=1.0):
    h = h.lstrip("#")
    return tuple(srgb_to_linear(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4)) + (a,)


# ---------------------------------------------------------------- node helpers
def _image(path, non_color):
    name = os.path.basename(path)
    img = bpy.data.images.get(name)
    if img is None:
        img = bpy.data.images.load(path)
        img.name = name
    img.colorspace_settings.name = "Non-Color" if non_color else "sRGB"
    return img


def _tex(nt, kit, mapname, vec, x, y, non_color=True):
    n = nt.nodes.new("ShaderNodeTexImage")
    n.image = _image(os.path.join(KIT_DIR, f"T_KIT_{kit}_{mapname}.png"), non_color)
    n.location = (x, y)
    n.label = f"{kit} {mapname}"
    nt.links.new(vec, n.inputs["Vector"])
    return n


def _base(name, double_sided=False):
    mat = rp.make_material(name, double_sided=double_sided)
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.location = (300, 0)
    return mat, nt, bsdf


def _uv_mapping(nt, tiling, uv_name="UVMap", x=-1100):
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = uv_name
    uv.location = (x, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (x + 200, 0)
    mp.inputs["Scale"].default_value = (tiling, tiling, 1)
    nt.links.new(uv.outputs["UV"], mp.inputs["Vector"])
    mp.label = "tiling"
    return mp.outputs["Vector"]


def _wire_orm_normal(mat, nt, bsdf, kit, vec, normal_strength=1.0, y=-250):
    orm = _tex(nt, kit, "ORM", vec, -700, y)
    sep = nt.nodes.new("ShaderNodeSeparateColor"); sep.location = (-400, y)
    nt.links.new(orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    rp.link_occlusion(mat, sep.outputs["Red"])
    nrm = _tex(nt, kit, "N", vec, -700, y - 300)
    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.location = (-400, y - 300)
    nm.inputs["Strength"].default_value = normal_strength
    nt.links.new(nrm.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    return sep, nm


# ---------------------------------------------------------------- masters
def kit(name, kit_name, tiling=1.0, tint=None, normal_strength=1.0, double_sided=False):
    """Plain kit material (wood, canvas, rock, sand, grass, plaster, bark, rope, paper).
    Without tint this graph is directly glTF-exportable."""
    mat, nt, bsdf = _base(name, double_sided)
    vec = _uv_mapping(nt, tiling)
    bc = _tex(nt, kit_name, "BC", vec, -700, 250, non_color=False)
    col = bc.outputs["Color"]
    if tint:
        mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"
        mix.location = (-150, 250); mix.inputs["Factor"].default_value = 1.0
        mix.inputs["B"].default_value = hex_lin(tint)
        nt.links.new(col, mix.inputs["A"]); col = mix.outputs["Result"]
    nt.links.new(col, bsdf.inputs["Base Color"])
    _wire_orm_normal(mat, nt, bsdf, kit_name, vec, normal_strength)
    mat["rp_master"] = f"kit:{kit_name}"
    return mat


def paint(name, color, wear=0.2, wood_kit="Wood_Hull", tiling=1.0, gloss=0.42):
    """Painted wood with chipped wear (Sunny hull panels, scroll bands, figurehead...).
    wear 0 = pristine paint, 1 = heavily chipped. Bake before export."""
    mat, nt, bsdf = _base(name)
    vec = _uv_mapping(nt, tiling)
    mask = _tex(nt, "PaintChip", "MASK", vec, -900, 450)
    sepm = nt.nodes.new("ShaderNodeSeparateColor"); sepm.location = (-650, 450)
    nt.links.new(mask.outputs["Color"], sepm.inputs["Color"])
    # coverage = smoothstep(G field, wear): G≈0 in chip cores, →1 in intact paint.
    # wear 0 → PRISTINE (threshold below the field minimum); chips grow continuously as wear rises.
    # (Verified on the ship: the old t = wear*0.95 left chip cores showing even at wear 0.05.)
    t = wear - 0.06
    cov = nt.nodes.new("ShaderNodeMapRange"); cov.location = (-450, 450)
    cov.interpolation_type = "SMOOTHSTEP"
    cov.inputs["From Min"].default_value = t - 0.05
    cov.inputs["From Max"].default_value = t + 0.05
    nt.links.new(sepm.outputs["Green"], cov.inputs["Value"])
    cov.label = "paint coverage (wear)"

    wood = _tex(nt, wood_kit, "BC", vec, -900, 150, non_color=False)
    # paint colour with a whisper of underlying wood grain for hand-painted variation
    grain = nt.nodes.new("ShaderNodeMix"); grain.data_type = "RGBA"; grain.blend_type = "OVERLAY"
    grain.location = (-450, 200); grain.inputs["Factor"].default_value = 0.06
    grain.inputs["A"].default_value = hex_lin(color)
    nt.links.new(wood.outputs["Color"], grain.inputs["B"])
    mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.location = (-100, 250)
    nt.links.new(cov.outputs["Result"], mix.inputs["Factor"])
    nt.links.new(wood.outputs["Color"], mix.inputs["A"])
    nt.links.new(grain.outputs["Result"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])

    wood_orm = _tex(nt, wood_kit, "ORM", vec, -900, -200)
    sepw = nt.nodes.new("ShaderNodeSeparateColor"); sepw.location = (-650, -200)
    nt.links.new(wood_orm.outputs["Color"], sepw.inputs["Color"])
    rough = nt.nodes.new("ShaderNodeMix"); rough.data_type = "FLOAT"; rough.location = (-100, -150)
    nt.links.new(cov.outputs["Result"], rough.inputs["Factor"])
    nt.links.new(sepw.outputs["Green"], rough.inputs["A"])
    rough.inputs["B"].default_value = gloss
    nt.links.new(rough.outputs["Result"], bsdf.inputs["Roughness"])
    rp.link_occlusion(mat, sepw.outputs["Red"])

    # normal: wood normal where exposed, paint-chip relief (chip edges) everywhere
    nrm = _tex(nt, "PaintChip", "N", vec, -900, -500)
    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.location = (-450, -500)
    nm.inputs["Strength"].default_value = 0.04 + wear * 1.4  # chip relief only where paint is worn (pristine paint showed chip facets)
    nt.links.new(nrm.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    mat["rp_master"] = "paint"
    mat["rp_color"] = color
    mat["rp_wear"] = wear
    return mat


def metal(name, color, roughness=0.32, grunge=0.25, tiling=1.0, grunge_kit="Wood_Mast"):
    """Stylized gold / brass / iron. Roughness broken up by a kit ORM channel. Bake before export."""
    mat, nt, bsdf = _base(name)
    vec = _uv_mapping(nt, tiling)
    g = _tex(nt, grunge_kit, "ORM", vec, -700, -250)
    sep = nt.nodes.new("ShaderNodeSeparateColor"); sep.location = (-450, -250)
    nt.links.new(g.outputs["Color"], sep.inputs["Color"])
    mr = nt.nodes.new("ShaderNodeMapRange"); mr.location = (-250, -250)
    mr.inputs["To Min"].default_value = max(0.0, roughness - grunge * 0.5)
    mr.inputs["To Max"].default_value = min(1.0, roughness + grunge * 0.5)
    nt.links.new(sep.outputs["Green"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    # colour darkens slightly in rough (dirty) areas
    dark = nt.nodes.new("ShaderNodeMix"); dark.data_type = "RGBA"; dark.location = (-100, 200)
    dark.inputs["A"].default_value = hex_lin(color)
    lin = hex_lin(color)
    dark.inputs["B"].default_value = (lin[0] * 0.55, lin[1] * 0.55, lin[2] * 0.55, 1)
    fac = nt.nodes.new("ShaderNodeMath"); fac.operation = "MULTIPLY"; fac.location = (-250, 50)
    fac.inputs[1].default_value = grunge
    nt.links.new(sep.outputs["Green"], fac.inputs[0])
    nt.links.new(fac.outputs["Value"], dark.inputs["Factor"])
    nt.links.new(dark.outputs["Result"], bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = 1.0
    rp.link_occlusion(mat, sep.outputs["Red"])
    mat["rp_master"] = "metal"
    return mat


def water_preview(name="M_ENV_WaterPreview"):
    """Blender-only lookdev water (runtime ocean is a Three.js shader, plan §4)."""
    mat, nt, bsdf = _base(name)
    vec = _uv_mapping(nt, 6.0)
    nrm = _tex(nt, "Water", "N", vec, -700, -300)
    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.location = (-400, -300)
    nm.inputs["Strength"].default_value = 0.6
    nt.links.new(nrm.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Base Color"].default_value = hex_lin("#1f6fb5")
    bsdf.inputs["Roughness"].default_value = 0.05
    bsdf.inputs["Specular IOR Level"].default_value = 0.6
    mat["rp_master"] = "water_preview"
    return mat


def decal_over(mat, image_path, rect=(0.0, 0.0, 1.0, 1.0), uv_name="UVMap", roughness=None):
    """Composite an RGBA decal over the material's Base Color inside rect=(u0, v0, u1, v1) of uv_name.
    Uses its own (non-tiled) UV path, so the underlying kit texture can keep its tiling."""
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    base_in = bsdf.inputs["Base Color"]
    prev = base_in.links[0].from_socket if base_in.links else None
    u0, v0, u1, v1 = rect
    uv = nt.nodes.new("ShaderNodeUVMap"); uv.uv_map = uv_name; uv.location = (-1300, 700)
    sub = nt.nodes.new("ShaderNodeVectorMath"); sub.operation = "SUBTRACT"; sub.location = (-1100, 700)
    sub.inputs[1].default_value = (u0, v0, 0)
    div = nt.nodes.new("ShaderNodeVectorMath"); div.operation = "DIVIDE"; div.location = (-900, 700)
    div.inputs[1].default_value = (u1 - u0, v1 - v0, 1)
    nt.links.new(uv.outputs["UV"], sub.inputs[0])
    nt.links.new(sub.outputs["Vector"], div.inputs[0])
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.location = (-700, 700)
    tex.image = _image(image_path, non_color=False)
    tex.extension = "CLIP"
    tex.interpolation = "Cubic"
    nt.links.new(div.outputs["Vector"], tex.inputs["Vector"])
    mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.location = (-300, 600)
    nt.links.new(tex.outputs["Alpha"], mix.inputs["Factor"])
    if prev is not None:
        nt.links.new(prev, mix.inputs["A"])
    else:
        mix.inputs["A"].default_value = base_in.default_value
    nt.links.new(tex.outputs["Color"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], base_in)
    mat["rp_decal"] = os.path.basename(image_path)
    return mat


# ---------------------------------------------------------------- UV helpers
def uv_world_scale(obj, meters_per_tile=1.0, uv_name="UVMap"):
    """Rescale an object's UVs so 1 UV unit == meters_per_tile in world space (consistent texel density)."""
    me = obj.data
    bm = bmesh.new(); bm.from_mesh(me)
    uvl = bm.loops.layers.uv.get(uv_name) or bm.loops.layers.uv.active
    a3 = sum(f.calc_area() for f in bm.faces)
    a2 = 0.0
    for f in bm.faces:
        uvs = [l[uvl].uv for l in f.loops]
        s = 0.0
        for i in range(len(uvs)):
            x0, y0 = uvs[i]; x1, y1 = uvs[(i + 1) % len(uvs)]
            s += x0 * y1 - x1 * y0
        a2 += abs(s) * 0.5
    k = (a3 / max(a2, 1e-9)) ** 0.5 / meters_per_tile
    for f in bm.faces:
        for l in f.loops:
            l[uvl].uv *= k
    bm.to_mesh(me); bm.free()
    return k


def smart_uv(obj, uv_name, angle=66.0, margin=0.004, make_active=True):
    """Add (or reuse) a UV layer and fill it with Smart UV Project (normalized 0..1)."""
    import math
    me = obj.data
    layer = me.uv_layers.get(uv_name) or me.uv_layers.new(name=uv_name)
    me.uv_layers.active = layer
    # Edit-mode operators need the object truly active+selected (context overrides are not enough headless).
    vl = bpy.context.view_layer
    for o in vl.objects:
        o.select_set(False)
    obj.select_set(True)
    vl.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(angle), island_margin=margin, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    if not make_active:
        me.uv_layers.active = me.uv_layers[0]
    return layer
