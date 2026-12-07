"""
Roof / pagoda generator (plan §4 'Roof/pagoda generator' — a shared TOOL used by Marineford + Wano).

    import rp_roofs as rr
    roof = rr.curved_roof("ISL_Wano_CastleRoof_0", w=12, d=9, h=3.2, overhang=1.6, upturn=0.9, color="#22305a")
    parts = rr.pagoda("ISL_Wano_Pagoda", tiers=5, base=6.0, tier_h=2.6, roof_color="#22305a", wall_color="#c8272d")

Geometry: hip roof lofted eave → ridge with a concave slope sag and upturned corners; UV u = distance
along the eave perimeter, v = distance up the slope (tile rows follow the eave). Solidified for a visible
roof thickness + fascia trim tube along the eave. Colour per building = COLOR_0 on the shared
M_ENV_RoofTile material (one material for every roof colour). All functions return objects in the
active collection passed in `col`.
"""
import math
import bpy
import bmesh
from mathutils import Vector, Matrix
import rp_common as rp
import rp_materials as rpm
import rp_vcol

_MATS = {}


def materials():
    if not _MATS:
        _MATS["tile"] = rp_vcol.use_in_material(rpm.kit("M_ENV_RoofTile", "RoofTile"))
        _MATS["plaster"] = rp_vcol.use_in_material(rpm.kit("M_ENV_Plaster", "Plaster"))
        _MATS["wood"] = rp_vcol.use_in_material(rpm.kit("M_ENV_WoodTrim", "Wood_Trim"))
        _MATS["gold"] = rpm.metal("M_ENV_Gold", "#f2c230", roughness=0.3, grunge=0.12)
    return _MATS


def fill_color(obj, hex_color, name="Col"):
    me = obj.data
    c = rp_vcol._hex_lin(hex_color)
    if name in me.color_attributes:
        me.color_attributes.remove(me.color_attributes[name])
    ca = me.color_attributes.new(name, "FLOAT_COLOR", "POINT")
    for d in ca.data:
        d.color = (*c, 1.0)
    me.color_attributes.active_color = ca


def _perimeter(hx, hy, n_side):
    """Rectangle perimeter points (counter-clockwise), n_side samples per side, with param distance."""
    pts = []
    corners = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
    for k in range(4):
        (x0, y0), (x1, y1) = corners[k], corners[(k + 1) % 4]
        for i in range(n_side):
            t = i / n_side
            pts.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
    return pts


def curved_roof(name, col, w, d, h, overhang=1.2, upturn=0.7, sag=1.7, ridge_frac=0.35, thick=0.22,
                color="#3f9c9a", trim_color="#c8272d", rings=14, n_side=24, tile_m=0.9, z0=0.0, trim_res=2):
    M = materials()
    hx0, hy0 = w / 2 + overhang, d / 2 + overhang
    rx, ry = max(0.05, (w / 2) * ridge_frac + (w - d) / 2 * (w > d)), max(0.05, (d / 2) * ridge_frac * (d > w) + 0.05)
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    grid = []
    for r in range(rings + 1):
        s = r / rings
        hx = hx0 * (1 - s) + rx * s
        hy = hy0 * (1 - s) + ry * s
        z = z0 + h * (s ** sag)                                  # concave slope (steeper near the ridge)
        row = []
        for x, y in _perimeter(hx, hy, n_side):
            corner = (abs(x) / hx) ** 8 * (abs(y) / hy) ** 8      # 1 at corners, 0 mid-side
            zz = z + upturn * (1 - s) ** 2.2 * corner ** 0.35     # upturned eave corners
            row.append(bm.verts.new((x, y, zz)))
        grid.append(row)
    n = len(grid[0])
    # UVs: u along the eave perimeter (metres), v up the slope (metres)
    per = [0.0]
    pts0 = _perimeter(hx0, hy0, n_side)
    for i in range(1, n + 1):
        a, b = pts0[i - 1], pts0[i % n]
        per.append(per[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    slope = [0.0]
    for r in range(1, rings + 1):
        slope.append(slope[-1] + (grid[r][0].co - grid[r - 1][0].co).length)
    for r in range(rings):
        for i in range(n):
            j = (i + 1) % n
            f = bm.faces.new((grid[r][i], grid[r][j], grid[r + 1][j], grid[r + 1][i]))
            for loop, (ii, rr_) in zip(f.loops, ((i, r), (i + 1, r), (i + 1, r + 1), (i, r + 1))):
                loop[uvl].uv = (per[ii] / tile_m, slope[rr_] / tile_m)
    top = bm.faces.new(list(reversed(grid[-1])))
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    for f in bm.faces:
        if f.normal.z < 0:
            f.normal_flip()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    roof = bpy.data.objects.new(name, me)
    col.objects.link(roof)
    sol = roof.modifiers.new("Thick", "SOLIDIFY"); sol.thickness = thick; sol.offset = -1
    rp.apply_all_modifiers(roof)
    rp.shade_smooth(roof, 40)
    me.materials.append(M["tile"])
    fill_color(roof, color)
    # fascia trim along the eave + ridge cap
    eave = [Vector((x, y, z0 - thick * 0.5 + upturn * ((abs(x) / hx0) ** 8 * (abs(y) / hy0) ** 8) ** 0.35))
            for x, y in _perimeter(hx0, hy0, n_side)]
    trim = _tube(f"{name}Trim", col, eave + [eave[0]], 0.13, M["wood"], trim_color, res=trim_res)
    ridge = _tube(f"{name}Ridge", col, [Vector((-rx, 0, z0 + h + 0.12)), Vector((rx, 0, z0 + h + 0.12))], 0.2, M["tile"], color)
    return roof, trim, ridge


def _tube(name, col, pts, radius, mat, color, cyclic=False, res=2):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"
    sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
    for p, c in zip(sp.points, pts):
        p.co = (*c, 1)
    cu.bevel_depth = radius; cu.bevel_resolution = res; cu.use_fill_caps = True   # res 0 = 4-sided (small/distant roofs)
    co = bpy.data.objects.new(name + "_crv", cu)
    bpy.context.scene.collection.objects.link(co)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(co.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(co); bpy.data.curves.remove(cu)
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = True
    rpm.smart_uv(o, "UVMap", make_active=True)
    rpm.uv_world_scale(o, 0.8, "UVMap")
    if mat.name != "M_ENV_Gold":
        fill_color(o, color)
    o["rp_allow_nonmanifold"] = True
    return o


def ridge_ornaments(name, col, half_len, z, scale=1.0):
    """Shachihoko-style gold finials at both ridge ends (stylized: curled fin on a pedestal)."""
    M = materials()
    out = []
    for sgn in (-1, 1):
        pts = []
        for i in range(14):
            a = i / 13 * math.pi * 1.25
            r = 0.55 * scale * (1 - 0.45 * i / 13)
            pts.append(Vector((sgn * (half_len - 0.1 + sgn * 0.0 + math.sin(a) * r * 0.4), 0, z + 0.25 * scale + (1 - math.cos(a)) * r)))
        o = _tube(f"{name}_{'L' if sgn < 0 else 'R'}", col, pts, 0.14 * scale, M["gold"], "#f2c230")
        out.append(o)
    return out


def wall_box(name, col, w, d, h, z0, color, mat="plaster", bevel=0.06):
    M = materials()
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, z0 + h / 2))
    o = bpy.context.active_object
    o.name = o.data.name = name
    rp.link_only(o, col)
    o.data.transform(Matrix.Diagonal((w, d, h, 1.0)))
    o.scale = (1, 1, 1)
    if bevel > 0:                         # bevel=0 → plain 12-tri box (tiny parts: windows, doors — web budget)
        bv = o.modifiers.new("Bevel", "BEVEL"); bv.width = bevel; bv.segments = 2
        rp.apply_all_modifiers(o)
    o.data.materials.append(M[mat])
    rpm.smart_uv(o, "UVMap", make_active=True)
    rpm.uv_world_scale(o, 1.4, "UVMap")
    fill_color(o, color)
    return o


def pagoda(name, col, tiers=3, base=8.0, tier_h=3.0, shrink=0.78, roof_color="#3f9c9a", wall_color="#f0f2f2",
           band_color="#c8272d", overhang=1.6, upturn=0.8, spire=True, ornaments=False, z0=0.0,
           roof_rings=14, roof_n_side=24):
    """Tiered tower: wall + red band + curved roof per tier, shrinking upward; optional sōrin spire.
    roof_rings / roof_n_side: pass lower values (e.g. 6 / 8) for small or distant towers (web budget)."""
    M = materials()
    parts = []
    z = z0
    w = base
    for k in range(tiers):
        parts.append(wall_box(f"{name}_Wall{k}", col, w, w, tier_h, z, wall_color))
        parts.append(wall_box(f"{name}_Band{k}", col, w + 0.12, w + 0.12, 0.35, z + tier_h - 0.55, band_color, mat="wood", bevel=0.03))
        roof_h = w * 0.32
        r, t, rg = curved_roof(f"{name}_Roof{k}", col, w, w, roof_h, overhang=overhang * (w / base) ** 0.5,
                               upturn=upturn * (w / base) ** 0.5, color=roof_color, z0=z + tier_h, trim_color=band_color,
                               rings=roof_rings, n_side=roof_n_side)
        parts += [r, t, rg]
        if ornaments and k == tiers - 1:
            parts += ridge_ornaments(f"{name}_Orn{k}", col, w * 0.35 * 0.5 + 0.2, z + tier_h + roof_h, scale=w / base * 1.6)
        z += tier_h + roof_h * 0.55
        w *= shrink
    if spire:
        sp_pts = [Vector((0, 0, z + 0.2)), Vector((0, 0, z + 3.2 * base / 8))]
        parts.append(_tube(f"{name}_Spire", col, sp_pts, 0.12 * base / 8, M["gold"], "#f2c230"))
        for i in range(5):
            zz = z + 0.8 + i * 0.45 * base / 8
            bpy.ops.mesh.primitive_torus_add(major_radius=0.32 * base / 8 * (1 - i * 0.1), minor_radius=0.06, location=(0, 0, zz))
            ring = bpy.context.active_object
            ring.name = ring.data.name = f"{name}_SpireRing{i}"
            rp.link_only(ring, col)
            ring.data.materials.append(M["gold"])
            rpm.smart_uv(ring, "UVMap", make_active=True)
            parts.append(ring)
    return parts
