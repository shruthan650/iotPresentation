"""
Roger Pirates — bake editable master materials into glTF-ready texture sets.

    import rp_bake
    export_obj = rp_bake.bake_to_gltf(src_obj, export_col, "T_ENV_MatBall_Paint", res=1024)

Pipeline per object (Cycles, GPU when available):
  BaseColor  : emission-trick bake of whatever feeds Principled 'Base Color'       -> sRGB PNG
  Roughness  : emission-trick bake of 'Roughness'                                   -> ORM.G
  Metallic   : emission-trick bake of 'Metallic'                                    -> ORM.B
  AO         : (texture AO via glTF 'Occlusion' socket) x (geometric AO bake)       -> ORM.R
  Normal     : tangent-space NORMAL bake of the full shader normal (kit normal maps) -> N PNG (OpenGL +Y)
The source object keeps its editable material; a copy with ONLY the bake UV (renamed 'UVMap')
and a plain image-texture material goes into export_col.
"""
import os
import numpy as np
import bpy
import rp_common as rp

BAKE_UV = "UV_Bake"


# ---------------------------------------------------------------- device
def use_gpu():
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for backend in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
            try:
                prefs.compute_device_type = backend
            except TypeError:
                continue
            prefs.get_devices()
            gpus = [d for d in prefs.devices if d.type == backend]
            if gpus:
                for d in prefs.devices:
                    d.use = d.type == backend
                scn.cycles.device = "GPU"
                rp.log(f"bake device: {backend} {[d.name for d in gpus]}")
                return backend
    except Exception as e:  # noqa: BLE001
        rp.log(f"GPU setup failed ({e}); baking on CPU")
    scn.cycles.device = "CPU"
    return "CPU"


# ---------------------------------------------------------------- helpers
def _bsdf(mat):
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def _output(mat):
    nt = mat.node_tree
    out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
    return out or next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")


def _occlusion_source(mat):
    for n in mat.node_tree.nodes:
        if n.type == "GROUP" and n.node_tree and n.node_tree.name == "glTF Material Output":
            s = n.inputs["Occlusion"]
            return s.links[0].from_socket if s.links else None
    return None


def _socket_source(sock):
    return sock.links[0].from_socket if sock.links else None


class _EmissionSwap:
    """Temporarily route one channel of every material into an Emission shader."""

    def __init__(self, mats, channel):
        self.mats, self.channel, self.saved = mats, channel, []

    def __enter__(self):
        for mat in self.mats:
            nt = mat.node_tree
            out = _output(mat)
            prev = out.inputs["Surface"].links[0].from_socket if out.inputs["Surface"].links else None
            em = nt.nodes.new("ShaderNodeEmission")
            em.inputs["Strength"].default_value = 1.0
            bsdf = _bsdf(mat)
            if self.channel == "occlusion":
                src = _occlusion_source(mat)
                default = (1, 1, 1, 1)
            else:
                sock = bsdf.inputs[{"base": "Base Color", "rough": "Roughness", "metal": "Metallic"}[self.channel]]
                src = _socket_source(sock)
                v = sock.default_value
                default = tuple(v) if hasattr(v, "__len__") else (v, v, v, 1)
            if src is not None:
                nt.links.new(src, em.inputs["Color"])
            else:
                em.inputs["Color"].default_value = default
            nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
            self.saved.append((mat, em, prev, out))
        return self

    def __exit__(self, *a):
        for mat, em, prev, out in self.saved:
            nt = mat.node_tree
            nt.nodes.remove(em)
            if prev is not None:
                nt.links.new(prev, out.inputs["Surface"])


def _target_image(name, res, non_color):
    img = bpy.data.images.get(name)
    if img is not None:
        bpy.data.images.remove(img)
    img = bpy.data.images.new(name, res, res, alpha=False, float_buffer=False)
    img.colorspace_settings.name = "Non-Color" if non_color else "sRGB"
    return img


def _set_bake_target(mats, img):
    for mat in mats:
        nt = mat.node_tree
        node = nt.nodes.get("__bake_target") or nt.nodes.new("ShaderNodeTexImage")
        node.name = "__bake_target"
        node.image = img
        node.location = (900, 400)
        for n in nt.nodes:
            n.select = False
        node.select = True
        nt.nodes.active = node


def _clear_bake_targets(mats):
    for mat in mats:
        n = mat.node_tree.nodes.get("__bake_target")
        if n:
            mat.node_tree.nodes.remove(n)


def _bake(obj, kind, margin, **kw):
    vl = bpy.context.view_layer
    for o in vl.objects:
        o.select_set(False)
    obj.select_set(True)
    vl.objects.active = obj
    bpy.ops.object.bake(type=kind, uv_layer=BAKE_UV, margin=margin, use_clear=True, **kw)


def denoise_ao(a, radius=1, passes=2):
    """Light wrap-free box blur of the sampled geometric AO: removes Monte-Carlo grain, which both
    looked noisy and compressed badly in KTX2 (verified: ORM maps were the largest ship textures)."""
    for _ in range(passes):
        p = np.pad(a, radius, mode="edge")
        acc = np.zeros_like(a)
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                acc += p[radius + dy:radius + dy + a.shape[0], radius + dx:radius + dx + a.shape[1]]
        a = acc / (2 * radius + 1) ** 2
    return a


def _pixels(img):
    w, h = img.size
    buf = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(buf)
    return buf.reshape(h, w, 4)


def _save_png(img, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    img.source = "FILE"
    img.filepath = path
    img.reload()
    return img


# ---------------------------------------------------------------- main entry
def bake_to_gltf(obj, export_col, tex_prefix, res=1024, ao_samples=64, geo_ao=True, margin=8,
                 tex_dir=None, mat_name=None, double_sided=False):
    """Bake obj's materials (needs a non-overlapping UV layer named UV_Bake) and return an export copy."""
    tex_dir = tex_dir or os.path.join(rp.TEX_SOURCE_DIR, "baked")
    mats = [s.material for s in obj.material_slots if s.material]
    if not mats:
        raise ValueError(f"{obj.name}: no materials")
    if BAKE_UV not in obj.data.uv_layers:
        raise ValueError(f"{obj.name}: missing UV layer {BAKE_UV}")
    scn = bpy.context.scene
    prev_engine = scn.render.engine
    use_gpu()
    scn.cycles.samples = 1
    obj.data.uv_layers[BAKE_UV].active_render = True  # tangents for the normal bake come from this UV

    # colour + data channels (emission trick, 1 sample is exact for these)
    img_bc = _target_image(f"{tex_prefix}_BC", res, non_color=False)
    _set_bake_target(mats, img_bc)
    with _EmissionSwap(mats, "base"):
        _bake(obj, "EMIT", margin)
    chans = {}
    for ch in ("rough", "metal", "occlusion"):
        img = _target_image(f"__{tex_prefix}_{ch}", res, non_color=True)
        _set_bake_target(mats, img)
        with _EmissionSwap(mats, ch):
            _bake(obj, "EMIT", margin)
        chans[ch] = _pixels(img)[..., 0]
        bpy.data.images.remove(img)

    # tangent-space normal (full shader normal incl. kit normal maps)
    img_n = _target_image(f"{tex_prefix}_N", res, non_color=True)
    _set_bake_target(mats, img_n)
    _bake(obj, "NORMAL", margin, normal_space="TANGENT", normal_r="POS_X", normal_g="POS_Y", normal_b="POS_Z")

    # geometric AO
    ao = chans["occlusion"]
    if geo_ao:
        scn.cycles.samples = ao_samples
        img = _target_image(f"__{tex_prefix}_geoao", res, non_color=True)
        _set_bake_target(mats, img)
        _bake(obj, "AO", margin)
        ao = ao * denoise_ao(_pixels(img)[..., 0])
        bpy.data.images.remove(img)
        scn.cycles.samples = 1

    img_orm = _target_image(f"{tex_prefix}_ORM", res, non_color=True)
    orm = np.stack([ao, chans["rough"], chans["metal"], np.ones_like(ao)], -1)
    img_orm.pixels.foreach_set(np.clip(orm, 0, 1).astype(np.float32).ravel())
    _clear_bake_targets(mats)

    _save_png(img_bc, os.path.join(tex_dir, f"{tex_prefix}_BC.png"))
    _save_png(img_n, os.path.join(tex_dir, f"{tex_prefix}_N.png"))
    _save_png(img_orm, os.path.join(tex_dir, f"{tex_prefix}_ORM.png"))
    img_n.colorspace_settings.name = "Non-Color"
    img_orm.colorspace_settings.name = "Non-Color"
    scn.render.engine = prev_engine

    # ---- export copy: only the bake UV, plain glTF material
    exp = obj.copy()
    exp.data = obj.data.copy()
    exp.name = exp.data.name = obj.name.replace("_SRC", "")
    for uv in [u for u in exp.data.uv_layers if u.name != BAKE_UV]:
        exp.data.uv_layers.remove(uv)
    exp.data.uv_layers[BAKE_UV].name = "UVMap"
    export_col.objects.link(exp)

    mname = mat_name or ("M_" + tex_prefix[2:] if tex_prefix.startswith("T_") else "M_" + tex_prefix)
    m = rp.make_material(mname, double_sided=double_sided)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    t_bc = nt.nodes.new("ShaderNodeTexImage"); t_bc.image = img_bc; t_bc.location = (-600, 300)
    t_orm = nt.nodes.new("ShaderNodeTexImage"); t_orm.image = img_orm; t_orm.location = (-600, 0)
    t_n = nt.nodes.new("ShaderNodeTexImage"); t_n.image = img_n; t_n.location = (-600, -300)
    sep = nt.nodes.new("ShaderNodeSeparateColor"); sep.location = (-300, 0)
    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.location = (-300, -300)
    nt.links.new(t_bc.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    nt.links.new(t_n.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    rp.link_occlusion(m, sep.outputs["Red"])
    exp.data.materials.clear()
    exp.data.materials.append(m)
    rp.log(f"baked {obj.name} -> {exp.name} ({res}px, {len(mats)} material(s))")
    return exp
