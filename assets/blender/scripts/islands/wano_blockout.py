"""
Stage 4 — Island 4 (route) WANO blockout: silhouette, proportions, layout vs Wano.jpeg (read upright).

    blender -b --factory-startup -P wano_blockout.py

Golden crown-base castle with waterfalls + 3-tier navy pagoda; giant braided tree looping over the
castle with cloud-pruned bonsai pads; red taiko bridges, torii, five-storey pagoda, gold-trim tower;
dense colourful town; cherry trees; needle peaks with falls; mossy foreground cliffs. Bay faces −Y.
"""
import os
import sys
import math
import bpy
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
import rp_common as rp  # noqa: E402
import rp_roofs as rr  # noqa: E402
import rp_waterfall as wf  # noqa: E402
import rp_island as ri  # noqa: E402

rp.reset_scene()
I = ri.Island("Wano", seed=4)
Mt = I.mats
rng = I.rng

# ---------------------------------------------------------------- terrain
I.plateau("Base", 260, 205, 14, -10, front_cut=0.5, rough=0.1, seed=4, tint="#7f9a6a", mat=Mt["mossy"])
I.plateau("Town", 195, 145, 22, 12, front_cut=0.35, rough=0.05, seed=5, tint="#8fae76", mat=Mt["grass"], tile=4.0)
I.plateau("CastleHill", 66, 54, 85, 20, rough=0.14, seed=6, tint="#8a9479", mat=Mt["mossy"], n=120)   # tall rocky pedestal (reference)
I.plateau("CastleHillSkirt", 82, 68, 40, 20, rough=0.18, seed=7, tint="#7d8f6a", mat=Mt["mossy"], n=120)

# ---------------------------------------------------------------- golden crown base + horns + waterfalls
I.block("GoldBase", 66, 50, 26, (0, 10, 85), "#f2c230", mat="gold", bevel=3.0)
I.block("GoldBaseTrim", 70, 54, 3, (0, 10, 109), "#c8272d", mat="wood", bevel=0.8)
for sx in (-1, 1):
    horn = [(sx * 31, 2, 103), (sx * 46, -4, 125), (sx * 44, -10, 149), (sx * 30, -10, 163), (sx * 20, -6, 161)]
    I.tube(f"Horn_{'L' if sx < 0 else 'R'}", horn, 4.2, Mt["gold"], radii=[1.0, 0.9, 0.7, 0.5, 0.35], segs=16)
for i, x in enumerate((-21, -7, 7, 21)):
    # spill from the gold base lip, run across the pedestal top, then cascade down the rock face
    wf.ribbon(I.n(f"CastleFall_{i}"), I.col,
              path=[(x, -15.5, 104), (x, -21, 96), (x, -40, 86.8), (x, -55, 86.2), (x, -60, 70), (x, -66, 40), (x, -72, 22.5)],
              w_top=6.0, w_bottom=10.0, facing=(0, -1, 0))
    wf.pool(I.n(f"CastlePool_{i}"), I.col, center=(x, -74, 22.2), radius=7.5)

# ---------------------------------------------------------------- castle keep on the golden base
keep = rr.pagoda(I.n("Keep"), I.col, tiers=3, base=36.0, tier_h=10.0, shrink=0.76, roof_color="#22305a",
                 wall_color="#f4f1e6", band_color="#2b2f45", overhang=5.0, upturn=2.4, spire=False, ornaments=True, z0=111.0)
I.shift(keep, 0, 12)

# ---------------------------------------------------------------- giant braided tree looping over the castle
arc = [Vector(p) for p in ((32, 48, 85), (58, 40, 127), (62, 24, 173), (38, 6, 209), (2, -4, 221), (-34, 6, 207), (-56, 16, 179), (-62, 22, 153))]
I.tube("TreeCore", [tuple(p) for p in arc], 15.0, Mt["bark"], color="#b08560",   # massive trunk (reference)
       radii=[1.0, 0.95, 0.85, 0.75, 0.62, 0.5, 0.42, 0.36], segs=16)
for k in range(3):                                         # braided strands spiralling around the core
    pts, radii = [], []
    for i, p in enumerate(arc):
        t = i / (len(arc) - 1)
        tan = (arc[min(i + 1, len(arc) - 1)] - arc[max(i - 1, 0)]).normalized()
        a_ = tan.orthogonal().normalized(); b_ = tan.cross(a_)
        ang = k / 3 * math.tau + t * 3.5 * math.tau
        rr_ = 13.0 * (1 - 0.55 * t)
        pts.append(tuple(p + (a_ * math.cos(ang) + b_ * math.sin(ang)) * rr_))
        radii.append(1.0 - 0.6 * t)
    I.tube(f"TreeStrand_{k}", pts, 6.5, Mt["bark"], color="#9a7350", radii=radii, segs=12)
pads = []
for i, (t_idx, out) in enumerate(((2, (1, -0.3, 0.4)), (3, (0.6, -0.5, 0.8)), (4, (0, -0.4, 1)), (5, (-0.6, -0.3, 0.7)),
                                  (6, (-1, -0.2, 0.3)), (7, (-0.8, -0.6, -0.2)), (1, (1, 0.2, 0.1)))):
    base = arc[t_idx]
    d = Vector(out).normalized()
    c = base + d * 14 + Vector((0, 0, 6))
    size = rng.uniform(22, 30)
    I.tube(f"PadBranch_{i}", [tuple(base), tuple(base + d * 7 + Vector((0, 0, 3))), tuple(c - Vector((0, 0, 2)))], 2.6, Mt["bark"],
           color="#9a7350", radii=[1.0, 0.7, 0.45], segs=10)
    pads.append(I.blob(f"BonsaiPad_{i}", [(c, size, (1.0, 0.8, 0.38)),
                                           (c + Vector((size * 0.55, 0, 2.0)), size * 0.62, (1.0, 0.85, 0.42)),
                                           (c + Vector((-size * 0.5, 3, 1.5)), size * 0.58, (1.0, 0.85, 0.42)),
                                           (c + Vector((0, 0, size * 0.22)), size * 0.5, (1.0, 0.85, 0.45))],
                       2.0, Mt["plaster"], "#4f9a48", target_tris=3500))     # white base × green tint (clean anime green)

# ---------------------------------------------------------------- flanking pagoda + gold-trim tower
pg = rr.pagoda(I.n("Pagoda5"), I.col, tiers=5, base=13.0, tier_h=6.0, shrink=0.84, roof_color="#22305a",
               wall_color="#c8272d", band_color="#f2c230", overhang=2.8, upturn=1.4, spire=True, z0=22.0)
I.shift(pg, -128, 18)
tw = rr.pagoda(I.n("GoldTower"), I.col, tiers=3, base=12.0, tier_h=7.0, shrink=0.8, roof_color="#22305a",
               wall_color="#f4f1e6", band_color="#f2c230", overhang=2.6, upturn=1.3, spire=True, ornaments=True, z0=22.0)
I.shift(tw, 132, 26)


# ---------------------------------------------------------------- red taiko bridges + torii
def taiko(part, cx, cy, length=44, rise=9, z=22.0):
    deck = [(cx - length / 2 + length * i / 10, cy, z + rise * math.sin(math.pi * i / 10)) for i in range(11)]
    I.tube(f"{part}Deck", deck, 2.6, Mt["wood"], color="#c8272d", segs=8)
    for sy in (-1, 1):
        rail = [(x, y + sy * 3.2, zz + 2.2) for x, y, zz in deck]
        I.tube(f"{part}Rail{'L' if sy < 0 else 'R'}", rail, 0.35, Mt["wood"], color="#c8272d", segs=8)
        for i in range(0, 11, 2):
            x, y, zz = deck[i]
            I.block(f"{part}Post{'L' if sy < 0 else 'R'}{i}", 0.6, 0.6, 2.4, (x, y + sy * 3.2, zz), "#c8272d", mat="wood", bevel=0.1)


def torii(part, x, y, z, h=18, w=16):
    for sx in (-1, 1):
        I.block(f"{part}Pillar{'L' if sx < 0 else 'R'}", 1.8, 1.8, h, (x + sx * w / 2, y, z), "#c8272d", mat="wood", bevel=0.3)
    I.block(f"{part}Nuki", w + 4, 1.2, 1.4, (x, y, z + h * 0.72), "#c8272d", mat="wood", bevel=0.2)
    top = [(x - w / 2 - 4, y, z + h + 2.2), (x - w / 4, y, z + h + 1.0), (x, y, z + h + 0.8), (x + w / 4, y, z + h + 1.0), (x + w / 2 + 4, y, z + h + 2.2)]
    I.tube(f"{part}Kasagi", top, 1.1, Mt["wood"], color="#1c1c1f", segs=8)


taiko("BridgeL", -62, -34)
taiko("BridgeR", 62, -34)
for i, (x, y, z) in enumerate(((0, -125, 22), (0, -160, 14), (-95, -95, 22))):
    torii(f"Torii{i}", x, y, z)

# ---------------------------------------------------------------- dense colourful town (instanced variants)
ROOFS = ("#6b4c9a", "#2f8a8a", "#4f8a3a", "#b0353a", "#22305a", "#8a5ab0")


def house_variant(i):
    w, d, h = rng.uniform(7, 11), rng.uniform(6, 9), rng.uniform(5, 8)
    walls = rr.wall_box(I.n(f"HouseV{i}"), I.col, w, d, h, 0.0, rng.choice(("#f4efe2", "#efe6d2", "#e8dcc4")), bevel=0.2)
    roof = rr.curved_roof(I.n(f"HouseV{i}Roof"), I.col, w, d, h * 0.42, overhang=0.9, upturn=0.45,
                          color=ROOFS[i % len(ROOFS)], z0=h, trim_color="#3a2a1e", rings=6, n_side=8)  # light: ×180 instances
    objs = [walls, *roof]
    for o in objs:
        I.bake(o)
    with bpy.context.temp_override(active_object=objs[0], selected_editable_objects=objs, selected_objects=objs):
        bpy.ops.object.join()
    v = objs[0]; v.name = v.data.name = I.n(f"HouseV{i}")
    I.ao(v, 5.0, None, samples=8, keep=True)
    return v, (w, d)


variants = [house_variant(i) for i in range(8)]
placed = {i: [] for i in range(8)}
occ = [(0, 2, 175, 175)]         # keep the castle pedestal + fall pools clear
for zone, (zt, xr, ymin, ymax, n) in enumerate(((22.0, 185, -140, 135, 150), (14.0, 240, -200, -150, 30))):
    tries = 0; cnt = 0
    while cnt < n and tries < n * 40:
        tries += 1
        x, y = rng.uniform(-xr, xr), rng.uniform(ymin, ymax)
        if (x / 195) ** 2 + (y / 145) ** 2 > 0.92 and zone == 0:
            continue
        if abs(x) < 9 and y < -40:
            continue                                        # approach avenue
        vi = rng.randrange(8); w, d = variants[vi][1]
        if any(abs(x - ox) < (w + ow) / 2 + 1.5 and abs(y - oy) < (d + od) / 2 + 1.5 for ox, oy, ow, od in occ):
            continue
        occ.append((x, y, w, d))
        placed[vi].append(Matrix.Translation((x, y, zt)) @ Matrix.Rotation(rng.choice((0.0, math.pi / 2)), 4, "Z"))
        cnt += 1
for vi, (v, _) in enumerate(variants):
    I.instances(f"House{vi}", v, placed[vi])

# ---------------------------------------------------------------- cherry trees (blockout: trunk + pink crown, instanced)
trunk = I.tube("CherryTrunk", [(0, 0, 0), (0.6, 0.3, 3), (0.2, -0.4, 6)], 0.7, Mt["bark"], color="#5a3a2a", radii=[1, 0.7, 0.5])
crown = I.blob("CherryCrown", [((0.2, -0.4, 8.0), 4.2, (1.0, 1.0, 0.75)), ((2.0, 0.5, 7.0), 3.0, None), ((-1.8, -0.2, 7.2), 3.0, None)],
               0.5, Mt["plaster"], "#f5a3c4", target_tris=2500)   # white base × pink (grass base read olive)
for o in (trunk, crown):
    I.bake(o)
with bpy.context.temp_override(active_object=trunk, selected_editable_objects=[trunk, crown], selected_objects=[trunk, crown]):
    bpy.ops.object.join()
trunk.name = trunk.data.name = I.n("Cherry")
mats = []
for _ in range(60):
    for _t in range(30):
        x, y = rng.uniform(-200, 200), rng.uniform(-150, 140)
        if (x / 195) ** 2 + (y / 145) ** 2 > 0.95 or any(abs(x - ox) < ow / 2 + 3 and abs(y - oy) < od / 2 + 3 for ox, oy, ow, od in occ):
            continue
        s_ = rng.uniform(0.8, 1.3)
        mats.append(Matrix.Translation((x, y, 22.0)) @ Matrix.Rotation(rng.uniform(0, math.tau), 4, "Z") @ Matrix.Diagonal((s_, s_, s_, 1)))
        break
I.instances("Cherry", trunk, mats)

# ---------------------------------------------------------------- needle peaks (+ falls) and mossy foreground cliffs
for i, (x, y, h, r) in enumerate(((-215, 85, 175, 20), (-165, 150, 130, 15), (205, 115, 195, 22), (245, 35, 125, 14), (150, 175, 150, 16))):
    I.rock_spire(f"Needle_{i}", r, h, (x, y, -4), i + 20, tint="#a3a89c", mat=Mt["limestone"], taper=0.72)   # grey rock
    I.blob(f"NeedleMoss_{i}", [((x, y, h - 6), r * 0.6, (1.0, 1.0, 0.45)), ((x + r * 0.3, y, h * 0.6), r * 0.45, (1.0, 1.0, 0.3))],
           1.2, Mt["plaster"], "#5f9a4a", target_tris=1800)
    if i in (0, 2):
        wf.ribbon(I.n(f"NeedleFall_{i}"), I.col, path=[(x + r * 0.55, y - r * 0.45, h * 0.62), (x + r * 0.75, y - r * 0.7, h * 0.55),
                                                       (x + r * 0.95, y - r * 0.95, h * 0.3), (x + r, y - r, 0.5)],
                  w_top=3.0, w_bottom=5.0, facing=(0.6, -0.8, 0))
for i, (x, y) in enumerate(((-205, -270), (210, -262))):      # framing cliffs (reference foreground)
    I.rock_spire(f"Cliff_{i}", 62, 135, (x, y, -6), i + 40, tint="#8d9a7c", mat=Mt["mossy"], taper=0.45, flute=0.03)
    I.blob(f"CliffMoss_{i}", [((x, y, 128), 38, (1.0, 1.0, 0.35)), ((x + 20, y + 10, 100), 24, (1.0, 1.0, 0.3))],
           2.4, Mt["plaster"], "#5d9a45", target_tris=2400)

# ---------------------------------------------------------------- finish + renders
far = I.finish("ISL_Wano_Blockout.blend", far_target=0, merge=False)
I.preview([("refmatch", (0, -560, 70), (0, 0, 125), 28), ("aerial", (-440, -600, 340), (0, 0, 70), 30)], preset="painterly")
