"""
Thousand Sunny — shared dimensions + hull mathematics (approved blockout v4, 2026-11-19).

1 BU = 1 m, origin = waterline at hull centre, bow → +Y (→ −Z in Three.js), port = −X.
Imported by sunny_detail.py (2b) and later stages; sunny_blockout.py keeps its own frozen copy.
"""
import math
from mathutils import Vector

DIM = {
    "L": 19.0, "B": 12.6, "keel_z": -2.3, "deck_z": 5.3, "bow_rise": 1.3, "stern_rise": 1.7,
    "band_z": 0.5,
    "bulwark_h": 1.05,       # rail top above the walking deck
    "bulwark_t": 0.28,       # bulwark wall thickness
    "mast_y": 0.6, "mast_top": 20.0, "mast_r": 0.48,
    "yard_z": 15.6, "yard_half": 6.4,
    "sail_w": 11.6, "sail_h": 10.0, "sail_billow": 2.0,
    "nest_z": 16.1, "nest_r": 1.3, "nest_h": 1.8,
    "mizzen_y": -7.6, "mizzen_top": 14.8,
    "head_y": 10.9, "head_z": 4.3, "face_r": 2.3,
    "plate_r": 3.1, "bone_len": 9.4, "rail_r": 0.45,
    "hatch_y": -2.2, "hatch_z": 1.15, "hatch_r": 1.15,
}

PAL = {
    "red": "#c0392b", "cream": "#f2e6cc", "gold": "#f2c230", "orange": "#e8862a", "yellow": "#f6d23a",
    "yellow_light": "#fae58c", "petal_light": "#f6b24a", "muzzle": "#f7e4a6", "bone": "#f4efe2", "plate": "#26262c", "black": "#1c1c1f",
    "stripe_red": "#b8242c", "stripe_dark": "#6e1a20", "nose": "#4a2a1a", "glass": "#2c4a66",
}


def half_width(t):
    """Plan-view half beam, t ∈ [-1 stern, +1 bow]. Bluff round bow; broad, rounded stern (closes to 0)."""
    p = 2.4 if t > 0 else 3.2
    return DIM["B"] / 2 * max(0.0, 1 - abs(t) ** p) ** (1 / p)


def rail_z(t):
    """Top of the bulwark (the cream roll sits on this line)."""
    return DIM["deck_z"] + DIM["bow_rise"] * max(0.0, t) ** 2.2 + DIM["stern_rise"] * max(0.0, -t) ** 2.0


def walk_z(t):
    """Walking deck height (below the rail by the bulwark height)."""
    return rail_z(t) - DIM["bulwark_h"]


def keel_z(t):
    return DIM["keel_z"] + 1.6 * abs(t) ** 3.0


def band_z(t):
    """Red-panel lower edge (cream lower band) — rises toward the bow."""
    return DIM["band_z"] + 1.2 * max(0.0, t) ** 2


def hull_point(t, u, n=2.8, flare=0.12):
    """Outer hull surface. u ∈ [0,1]: 0 port rail, 0.5 keel, 1 starboard rail."""
    y = t * DIM["L"] / 2
    w, zt, zb = half_width(t), rail_z(t), keel_z(t)
    a = u * math.pi
    c, s = math.cos(a), math.sin(a)
    x = -math.copysign(abs(c) ** (2 / n), c) * w
    z = zt - (zt - zb) * abs(s) ** (2 / n)
    x *= 1.0 + flare * max(0.0, z / max(zt, 1e-3))
    return Vector((x, y, z))


def side_point_at_z(t, side, z_target, samples=80):
    """Point on the port(-1)/starboard(+1) hull side whose height is closest to z_target."""
    best = None
    for k in range(samples):
        u = 0.5 * k / (samples - 1) if side < 0 else 1.0 - 0.5 * k / (samples - 1)
        q = hull_point(t, u)
        if best is None or abs(q.z - z_target) < abs(best.z - z_target):
            best = q
    return best


def outward(t, side):
    """Approximate outward horizontal normal of the hull side at station t."""
    eps = 0.01
    a = hull_point(t - eps, 0.0 if side < 0 else 1.0)
    b = hull_point(t + eps, 0.0 if side < 0 else 1.0)
    tangent = (b - a).normalized()
    n = Vector((side, 0, 0))
    n = (n - tangent * n.dot(tangent)).normalized()
    return n
