"""
Stage 3 — roof/pagoda generator review sheet (the generator is a TOOL: islands call rp_roofs directly).

    blender -b --factory-startup -P make_roofs_preview.py
Writes assets/blender/source/environment/ENV_RoofsPreview.blend + renders/stage3/roofs_preview.png
"""
import os
import sys
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
import rp_common as rp  # noqa: E402
import rp_materials as rpm  # noqa: E402
import rp_roofs as rr  # noqa: E402
import rp_lighting  # noqa: E402

rp.reset_scene()
COL = rp.get_collection("PREVIEW_Roofs")


def move(objs, dx, dy):
    for o in objs:
        o.location = (o.location.x + dx, o.location.y + dy, o.location.z)


# 1 Marineford HQ crown: 3 tiers, teal roofs, white walls, red bands
move(rr.pagoda("ENV_RoofPrev_Marineford", COL, tiers=3, base=9.0, tier_h=3.0, roof_color="#3f9c9a",
               wall_color="#eef2f4", band_color="#c8272d", spire=False), -26, 0)
# 2 Wano castle keep: 3 tiers, navy roofs, gold ridge ornaments, dark bands
move(rr.pagoda("ENV_RoofPrev_WanoCastle", COL, tiers=3, base=10.0, tier_h=3.2, roof_color="#22305a",
               wall_color="#f4f1e6", band_color="#2b2f45", ornaments=True, spire=False, upturn=1.1), -8, 0)
# 3 Wano five-storey pagoda: red walls, navy roofs, gold spire
move(rr.pagoda("ENV_RoofPrev_WanoPagoda", COL, tiers=5, base=6.0, tier_h=2.4, shrink=0.84, roof_color="#22305a",
               wall_color="#c8272d", band_color="#f2c230", overhang=1.3), 9, 0)
# 4 Wano town roofs (machiya) in the reference's colour set + Skypiea straight brown-tile roof
for i, colr in enumerate(("#6b4c9a", "#2f8a8a", "#4f8a3a", "#b0353a")):
    w = rr.wall_box(f"ENV_RoofPrev_House{i}", COL, 5.0, 4.0, 2.6, 0.0, "#f4efe2")
    parts = [w, *rr.curved_roof(f"ENV_RoofPrev_HouseRoof{i}", COL, 5.0, 4.0, 1.5, overhang=0.7, upturn=0.35,
                                color=colr, z0=2.6, trim_color="#3a2a1e")]
    move(parts, 22 + (i % 2) * 8, -6 + (i // 2) * 9)
sky = [rr.wall_box("ENV_RoofPrev_SkyHouse", COL, 5.0, 4.5, 3.0, 0.0, "#f6f1e4"),
       *rr.curved_roof("ENV_RoofPrev_SkyRoof", COL, 5.0, 4.5, 1.8, overhang=0.4, upturn=0.0, sag=1.0,
                       color="#8a5a3a", z0=3.0, trim_color="#6b4a32")]
move(sky, 38, 1)

meshes = [o for o in COL.objects if o.type == "MESH"]
rp.report(meshes, "ENV_RoofsPreview", out_json=os.path.join(rp.RENDERS_DIR, "stage3", "roofs_report.json"))
rp.save_blend(os.path.join(rp.SOURCE_DIR, "environment", "ENV_RoofsPreview.blend"))

bpy.ops.mesh.primitive_plane_add(size=160, location=(6, 0, 0))
g = bpy.context.active_object; g.name = "TST_Preview_Ground"
g.data.materials.append(rpm.kit("M_TST_GroundGrass", "Grass", tiling=30))
rp.link_only(g, rp.get_collection("PREVIEW_Only"))
rp.setup_preview_render(res=(1600, 900), samples=48)
rp_lighting.apply("painterly")
rp.look_at_camera("CAM_Roofs", (6, -62, 22), (6, 0, 6.5), lens=30)
rp.render_to(os.path.join(rp.RENDERS_DIR, "stage3", "roofs_preview.png"))
