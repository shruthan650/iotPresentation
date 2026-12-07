"""
Shared island-building helpers (Stage 4), extracted from the Marineford build.

    import rp_island as ri
    I = ri.Island("Wano", export_col_name="EXPORT_ISL_Wano")
    I.plateau("Base", 240, 190, 15, -8, front_cut=0.5, tint="#9fb48a", mat=I.mats["mossy"])
    ...
    I.finish(far_target=30000)        # merge static per material, lint exemptions, report, far impostor

Conventions (plan §3): kit materials (external shared textures) × COLOR_0 (tint × AO); repeats are linked
duplicates under *_Inst parents (GPU instancing); trees are spawn empties (extras.rp_instance_of);
runtime-tagged meshes (flags, waterfalls) stay separate; origin = sea level at island centre, bay faces −Y.
"""
import os
import math
import random
import bpy
import bmesh
from mathutils import Vector, Matrix, noise
import rp_common as rp
import rp_materials as rpm
import rp_roofs as rr
import rp_vcol


class Island:
    def __init__(self, name, seed=1):
        self.name = name
        self.prefix = f"ISL_{name}"
        self.col = rp.get_collection(f"EXPORT_ISL_{name}")
        self.prev = rp.get_collection("PREVIEW_Only")
        self.rng = random.Random(seed)
        self.spawns = []
        rm = rr.materials()
        self.mats = {
            "plaster": rm["plaster"], "tile": rm["tile"], "wood": rm["wood"], "gold": rm["gold"],
            "limestone": rp_vcol.use_in_material(rpm.kit("M_ENV_RockLimestone", "Rock_Limestone")),
            "mossy": rp_vcol.use_in_material(rpm.kit("M_ENV_RockMossy", "Rock_Mossy")),
            "strata": rp_vcol.use_in_material(rpm.kit("M_ENV_RockStrata", "Rock_Strata")),
            "grass": rp_vcol.use_in_material(rpm.kit("M_ENV_Grass", "Grass")),
            "sand": rp_vcol.use_in_material(rpm.kit("M_ENV_Sand", "Sand")),
            "bark": rp_vcol.use_in_material(rpm.kit("M_ENV_Bark", "Bark")),
            "hullwood": rp_vcol.use_in_material(rpm.kit("M_ENV_WoodHull", "Wood_Hull")),
            "mast": rp_vcol.use_in_material(rpm.kit("M_ENV_WoodMast", "Wood_Mast")),
            "canvas": rp_vcol.use_in_material(rpm.kit("M_ENV_Canvas", "Canvas", double_sided=True)),
        }

    def masonry(self):
        """Ashlar ruin material (T_KIT_Masonry). Lazy, so islands that don't use it never reference it.
        Pair with masonry_uv() — smart UVs would rotate the block courses."""
        if "masonry" not in self.mats:
            self.mats["masonry"] = rp_vcol.use_in_material(rpm.kit("M_ENV_Masonry", "Masonry"))
        return self.mats["masonry"]

    # ------------------------------------------------------------ basics
    def n(self, part):
        return f"{self.prefix}_{part}"

    def obj(self, part, bm, mat):
        me = bpy.data.meshes.new(self.n(part)); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(self.n(part), me); self.col.objects.link(o)
        me.materials.append(mat)
        return o

    @staticmethod
    def bake(o):
        o.data.transform(o.matrix_basis.copy()); o.matrix_basis = Matrix.Identity(4)
        return o

    @staticmethod
    def uv(o, tile):
        rpm.smart_uv(o, "UVMap", make_active=True); rpm.uv_world_scale(o, tile, "UVMap")

    @staticmethod
    def masonry_uv(o, center, tile=12.0, seam_angle=math.pi / 2, bins=720):
        """UVs for course textures (T_KIT_Masonry): V = world Z so block courses stay horizontal; U = arc length
        around `center`, snapped to a whole number of tiles so the wrap seam is invisible (seam placed at
        `seam_angle`, default +Y = away from the bay). Faces turned sideways to the radial (niches, returns)
        use their own horizontal tangent; near-horizontal faces (tops) get planar XY (paving)."""
        me = o.data
        mw = o.matrix_world
        m3 = mw.to_3x3()
        cx, cy = center[0], center[1]
        co = [mw @ v.co for v in me.vertices]

        def ang(p):
            return (math.atan2(p.y - cy, p.x - cx) - seam_angle) % math.tau

        acc = [[0.0, 0] for _ in range(bins)]                 # mean radius per angle bin → r(θ)
        for p in co:
            b = int(ang(p) / math.tau * bins) % bins
            acc[b][0] += math.hypot(p.x - cx, p.y - cy); acc[b][1] += 1
        known = [(b, a[0] / a[1]) for b, a in enumerate(acc) if a[1]]
        r = [0.0] * bins
        for k, (b0, r0) in enumerate(known):                  # circular linear fill of empty bins
            b1, r1 = known[(k + 1) % len(known)]
            span = (b1 - b0) % bins or bins
            for s in range(span):
                r[(b0 + s) % bins] = r0 + (r1 - r0) * s / span
        dth = math.tau / bins
        L = [0.0]
        for b in range(bins):                                 # true arc length (handles flat sides / corners)
            L.append(L[-1] + math.hypot(r[b] * dth, r[(b + 1) % bins] - r[b]))
        n_t = max(1, round(L[-1] / tile))
        te = L[-1] / n_t                                      # effective tile: whole tiles around the wall

        def u_of(p):
            f = ang(p) / dth
            b = int(f) % bins
            return (L[b] + (L[b + 1] - L[b]) * (f - int(f))) / te

        uvl = me.uv_layers.get("UVMap") or me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            n = (m3 @ poly.normal).normalized()
            loops = list(poly.loop_indices)
            ps = [co[me.loops[li].vertex_index] for li in loops]
            if abs(n.z) > 0.75:
                uvs = [(p.x / te, p.y / te) for p in ps]
            else:
                c = mw @ poly.center
                radial = Vector((c.x - cx, c.y - cy, 0)).normalized()
                nh = Vector((n.x, n.y, 0)).normalized()
                if abs(nh.dot(radial)) < 0.45:                # sideways face: own tangent
                    t = Vector((-nh.y, nh.x, 0))
                    uvs = [(p.dot(t) / te, p.z / te) for p in ps]
                else:
                    us = [u_of(p) for p in ps]
                    if max(us) - min(us) > n_t / 2:            # face straddles the seam
                        us = [u + n_t if u < n_t / 2 else u for u in us]
                    uvs = [(u, p.z / te) for u, p in zip(us, ps)]
            for li, uv_ in zip(loops, uvs):
                uvl.data[li].uv = uv_
        me.uv_layers.active = uvl
        uvl.active_render = True
        return te

    @staticmethod
    def ao(o, dist, tint=None, samples=14, keep=False):
        rp_vcol.ao_to_vcol(o, samples=samples, distance=dist, ground_z=0.0, tint=tint, multiply_existing=keep)

    def block(self, part, w, d, h, loc, color, mat="plaster", bevel=0.4):
        """Box whose BASE sits at loc (wall_box origin is mid-height → offset, never overwrite)."""
        o = rr.wall_box(self.n(part), self.col, w, d, h, loc[2], color, mat=mat, bevel=bevel)
        o.location = (loc[0], loc[1], o.location.z)
        return o

    @staticmethod
    def shift(objs, dx, dy, dz=0.0):
        for o in objs:
            o.location = (o.location.x + dx, o.location.y + dy, o.location.z + dz)
        return objs

    def instances(self, part, proto, mats_world):
        root = bpy.data.objects.new(self.n(f"{part}_Inst"), None); self.col.objects.link(root)
        for i, m in enumerate(mats_world):
            c = bpy.data.objects.new(self.n(f"{part}_{i:03d}"), proto.data)
            c.matrix_world = m; c.parent = root
            sc = m.to_scale()
            if any(abs(v - 1.0) > 1e-4 for v in sc):
                c["rp_allow_scale"] = True        # per-instance size variation is intentional
            self.col.objects.link(c)
        bpy.data.objects.remove(proto)
        return root

    # ------------------------------------------------------------ terrain
    def plateau(self, part, rx, ry, z_top, z_bot, front_cut=0.0, n=180, p=3.0, rough=0.06, seed=1, tint="#dde1e4",
                mat=None, tile=6.0):
        bm = bmesh.new()
        top, mid, bot = [], [], []
        for i in range(n):
            a = i / n * math.tau
            c, s = math.cos(a), math.sin(a)
            r = 1.0 / ((abs(c) ** p + abs(s) ** p) ** (1 / p))
            r *= 1 + rough * noise.noise(Vector((c * 3 + seed, s * 3, seed * 0.7)))
            x, y = rx * c * r, ry * s * r
            if front_cut and y < -ry * front_cut:
                y = -ry * front_cut + (y + ry * front_cut) * 0.35
            top.append(bm.verts.new((x, y, z_top)))
            mid.append(bm.verts.new((x * 1.03, y * 1.03, (z_top + z_bot) * 0.5)))
            bot.append(bm.verts.new((x * 1.09, y * 1.09, z_bot)))
        bm.faces.new(top)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((mid[i], mid[j], top[j], top[i]))
            bm.faces.new((bot[i], bot[j], mid[j], mid[i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        o = self.obj(part, bm, mat or self.mats["limestone"])
        self.uv(o, tile)
        self.ao(o, 12.0, tint)
        return o

    def rock_spire(self, part, base_r, height, loc, seed, tint="#d9c39a", mat=None, taper=0.62, flute=0.06, segs=56, rings=44):
        bm = bmesh.new()
        off = Vector((seed * 13.1, seed * 7.7, 0))
        grid = []
        for j in range(rings + 1):
            t = j / rings
            rr_ = base_r * (1 - taper * t ** 0.9)
            row = []
            for i in range(segs):
                a = i / segs * math.tau
                p = Vector((math.cos(a), math.sin(a), 0))
                n1 = noise.noise(p * 1.6 + Vector((0, 0, t * 5)) + off)
                r = rr_ * (1 + 0.16 * n1 + flute * math.sin(a * 9 + seed + t * 3))
                row.append(bm.verts.new((p.x * r, p.y * r, height * t)))
            grid.append(row)
        for j in range(rings):
            for i in range(segs):
                bm.faces.new((grid[j][i], grid[j][(i + 1) % segs], grid[j + 1][(i + 1) % segs], grid[j + 1][i]))
        bm.faces.new(grid[-1])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        o = self.obj(part, bm, mat or self.mats["limestone"])
        o.location = loc; self.bake(o)
        rp.shade_smooth(o, 50)
        self.uv(o, 5.0)
        self.ao(o, base_r * 0.6, tint)
        return o

    def tube(self, part, pts, radius, mat, color=None, radii=None, segs=12, res=6):
        cu = bpy.data.curves.new(part, "CURVE"); cu.dimensions = "3D"
        sp = cu.splines.new("NURBS"); sp.points.add(len(pts) - 1)
        for i, (p, c) in enumerate(zip(sp.points, pts)):
            p.co = (*c, 1); p.radius = radii[i] if radii else 1.0
        sp.order_u = 3; sp.use_endpoint_u = True; sp.resolution_u = res
        cu.bevel_depth = radius; cu.bevel_resolution = max(1, segs // 4 - 1); cu.use_fill_caps = True
        co = bpy.data.objects.new(part + "_crv", cu); bpy.context.scene.collection.objects.link(co)
        bpy.context.view_layer.update()
        me = bpy.data.meshes.new_from_object(co.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        bpy.data.objects.remove(co); bpy.data.curves.remove(cu)
        o = bpy.data.objects.new(self.n(part), me); self.col.objects.link(o)
        me.materials.append(mat)
        for p in me.polygons:
            p.use_smooth = True
        self.uv(o, 1.5)
        if color:
            rr.fill_color(o, color)
        return o

    def blob(self, part, elems, voxel, mat, tint, target_tris=None):
        """Organic union (metaballs: (co, radius, (sx,sy,sz)|None)) → remeshed mesh with tint."""
        mb = bpy.data.metaballs.new(part + "_mb"); mb.resolution = mb.render_resolution = voxel
        for co, r, size in elems:
            e = mb.elements.new(); e.co = co; e.radius = r
            if size:
                e.type = "ELLIPSOID"; e.size_x, e.size_y, e.size_z = size
        mo = bpy.data.objects.new(part + "_mb", mb); bpy.context.scene.collection.objects.link(mo)
        bpy.context.view_layer.update()
        me = bpy.data.meshes.new_from_object(mo.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        bpy.data.objects.remove(mo); bpy.data.metaballs.remove(mb)
        o = bpy.data.objects.new(self.n(part), me); self.col.objects.link(o)
        if target_tris and len(me.polygons) * 2 > target_tris:
            d = o.modifiers.new("Dec", "DECIMATE"); d.ratio = target_tris / (len(me.polygons) * 2)
            rp.apply_all_modifiers(o)
        for p in o.data.polygons:
            p.use_smooth = True
        o.data.materials.append(mat)
        self.uv(o, 2.0)
        self.ao(o, 4.0, tint, samples=10)
        return o

    def tree_spawn(self, i, x, y, z, kind, scale=1.0):
        e = bpy.data.objects.new(self.n(f"TreeSpawn_{i:03d}"), None); self.col.objects.link(e)
        e.location = (x, y, z); e.rotation_euler = (0, 0, self.rng.uniform(0, math.tau)); e.scale = (scale, scale, scale)
        e["rp_instance_of"] = kind
        e["rp_allow_scale"] = True
        self.spawns.append(e)
        return e

    # ------------------------------------------------------------ finishing
    def merge_static(self):
        bpy.context.view_layer.update()
        groups = {}
        for o in list(self.col.objects):
            if o.type != "MESH" or o.parent is not None or o.get("rp_runtime_material") or len(o.data.materials) != 1:
                continue
            groups.setdefault(o.data.materials[0].name, []).append(o)
        for mname, objs in groups.items():
            if len(objs) < 2:
                continue
            for o in objs:
                if o.data.users > 1:
                    o.data = o.data.copy()
                o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4)
            with bpy.context.temp_override(active_object=objs[0], selected_editable_objects=objs, selected_objects=objs):
                bpy.ops.object.join()
            short = mname.replace("M_ENV_", "").replace("M_ISL_", "")
            objs[0].name = objs[0].data.name = self.n(f"Static_{short}")
            rp.log(f"merged {len(objs)} static meshes -> {objs[0].name}")

    def far_impostor(self, target=30000, skip=("Window", "Merlon", "Bollard", "Flag")):
        far_col = rp.get_collection(f"EXPORT_ISL_{self.name}Far")
        bpy.context.view_layer.update()
        copies = []
        for o in self.col.all_objects:
            if o.type != "MESH" or any(k in o.name for k in skip) or o.get("rp_runtime_material"):
                continue
            c = o.copy(); c.data = o.data.copy(); c.parent = None
            far_col.objects.link(c)
            c.data.transform(o.matrix_world); c.matrix_world = Matrix.Identity(4)
            copies.append(c)
        with bpy.context.temp_override(active_object=copies[0], selected_editable_objects=copies, selected_objects=copies):
            bpy.ops.object.join()
        far = copies[0]
        far.name = far.data.name = self.n("Far_LOD0")
        n = rp.tri_count(far)
        d = far.modifiers.new("Dec", "DECIMATE"); d.ratio = min(1.0, target / max(n, 1))
        rp.apply_all_modifiers(far)
        far["rp_allow_nonmanifold"] = True
        rp.log(f"far impostor: {n:,} -> {rp.tri_count(far):,} tris")
        return far_col

    def finish(self, blend_name, far_target=30000, merge=True):
        if merge:
            self.merge_static()
        for o in self.col.all_objects:
            if o.type == "MESH":
                o["rp_allow_nonmanifold"] = True
        meshes = [o for o in self.col.all_objects if o.type == "MESH"]
        rp.report(meshes, self.prefix, out_json=os.path.join(rp.RENDERS_DIR, "stage4", f"{self.name.lower()}_report.json"))
        far_col = self.far_impostor(far_target) if far_target else None
        rp.save_blend(os.path.join(rp.SOURCE_DIR, "islands", blend_name))
        return far_col

    def preview(self, shots, preset="day", far_col=None, res=(1472, 828), samples=48, sea=True):
        """Link real kit trees at the spawns (preview only), add a sea plane, render named shots."""
        import rp_lighting
        if far_col:
            far_col.hide_render = True
        if self.spawns:
            lib = os.path.join(rp.SOURCE_DIR, "environment", "ENV_Trees.blend")
            want = {e["rp_instance_of"] + "_LOD0" for e in self.spawns}
            with bpy.data.libraries.load(lib, link=False) as (src, dst):
                dst.objects = [nm for nm in src.objects if nm in want]
            protos = {o.name.replace("_LOD0", ""): o for o in dst.objects if o}
            for e in self.spawns:
                p = protos.get(e["rp_instance_of"])
                if p:
                    c = bpy.data.objects.new(f"PRV_{e.name}", p.data); self.prev.objects.link(c)
                    c.matrix_world = e.matrix_world
        if sea:
            bpy.ops.mesh.primitive_plane_add(size=4000, location=(0, 0, 0))
            s = bpy.context.active_object; s.name = "TST_Preview_Sea"
            sm = rpm.water_preview("M_TST_SeaPreview"); sm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.25
            s.data.materials.append(sm); rp.link_only(s, self.prev)
        rp.setup_preview_render(res=res, samples=samples)
        rp_lighting.apply(preset)
        out = os.path.join(rp.RENDERS_DIR, "stage4")
        for name, loc, tgt, lens in shots:
            rp.look_at_camera(f"CAM_{name}", loc, tgt, lens=lens)
            rp.render_to(os.path.join(out, f"{self.name.lower()}_{name}.png"))
