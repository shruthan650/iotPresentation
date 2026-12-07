"""
Stage 6 — world layout, route, cameras (plan §5).

    blender -b --factory-startup -P make_world.py [-- --no-render]

Writes
  assets/data/route.json                       island/parchment anchors, ship route (sampled), Fishman dive path,
                                               follow-cam presets and the full ANIMATIC timeline (three.js y-up space)
  assets/blender/source/cameras/CAM_Shots.blend   EXPORT_CAM_Shots → cameras.glb (one camera + one clip per shot)
  assets/blender/source/world/WORLD_Layout.blend  islands / ship / parchments LINKED at their anchors + route curve
  assets/blender/renders/stage6/route_map.png     top-down layout map

Conventions: Blender Z-up here; route.json converts to three (x, z, -y). Islands keep their own origin (sea level,
bay toward local −Y); each sits at an anchor with a yaw so its bay faces the sea road. Ship bow = local +Y (Blender).
Every baked shot is authored against the SAME ship schedule that route.json hands to the runtime sequencer.
"""
import os
import sys
import math
import json
import bpy
from mathutils import Vector, Matrix, Quaternion

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import rp_common as rp  # noqa: E402
import rp_lighting  # noqa: E402

ARGS = rp.script_args()
FPS = 30
rp.reset_scene()
scn = bpy.context.scene
scn.render.fps = FPS
scn.render.resolution_x, scn.render.resolution_y = 1920, 1080
CAMCOL = rp.get_collection("EXPORT_CAM_Shots")


def v3(*a):
    return Vector(a if len(a) == 3 else a[0])


def to3(p):                                                   # Blender (x, y, z) → three (x, z, -y)
    return [round(p[0], 3), round(p[2], 3), round(-p[1], 3)]


def smooth(t):
    t = max(0.0, min(1.0, t)); return t * t * (3 - 2 * t)


def ease_out(t):
    t = max(0.0, min(1.0, t)); return 1 - (1 - t) ** 2


def ease_in(t):
    t = max(0.0, min(1.0, t)); return t * t


EASE = {"linear": lambda t: max(0.0, min(1.0, t)), "smooth": smooth, "out": ease_out, "in": ease_in}


def catmull(pts, t):
    """Centripetal-ish uniform Catmull-Rom through pts (Vectors), t ∈ [0,1] over the whole chain."""
    n = len(pts) - 1
    if n == 0:
        return pts[0].copy()
    x = t * n; i = min(int(x), n - 1); f = x - i
    p0 = pts[i - 1] if i > 0 else pts[0] * 2 - pts[1]
    p1, p2 = pts[i], pts[i + 1]
    p3 = pts[i + 2] if i + 2 <= n else pts[n] * 2 - pts[n - 1]
    return 0.5 * ((2 * p1) + (-p0 + p2) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f * f + (-p0 + 3 * p1 - 3 * p2 + p3) * f ** 3)


# ---------------------------------------------------------------- islands (Blender world anchors)
# yaw 0 → bay faces −Y (island north of the sea road); yaw π → bay faces +Y (island south of it).
ISL = {
    "marineford": dict(n=1, center=(0, 700), yaw=0.0, stop=-380, parch=(0, 9.4, 83.5), pscale=6.0, landmark=(0, 45, 70), preset="day",
                       glb="islands/isl_marineford.glb", far="islands/isl_marineford_far.glb",
                       intro=[(-280, -420, 110), (-60, -300, 60)], intro_t=[(0, 45, 70), (30, -60, 40)]),
    "skypiea": dict(n=2, center=(3300, -900), yaw=math.pi, stop=-600, parch=(-31, 50.0, 216.25), pscale=5.0, landmark=(0, 70, 260), preset="haze",
                    glb="islands/isl_skypiea.glb", far="islands/isl_skypiea_far.glb",
                    intro=[(-60, -640, 25), (-40, -330, 150)], intro_t=[(0, -200, 130), (0, 70, 260)]),
    "fishman": dict(n=3, center=(6300, 700), yaw=0.0, stop=-330, parch=(0, 14.9, -103.85), pscale=3.2, end6_up=6.0, end6_back=8.0, landmark=(0, 30, -110), preset="underwater",
                    glb="islands/isl_fishman.glb", far="islands/isl_fishman_far.glb", fog_density=0.0032,
                    intro=[(-120, -200, -120), (60, -150, -100)], intro_t=[(0, 30, -100), (0, 30, -120)]),
    "wano": dict(n=4, center=(9300, -900), yaw=math.pi, stop=-340, parch=(0, -6.6, 108.45), pscale=4.2, landmark=(0, 12, 150), preset="painterly",
                 glb="islands/isl_wano.glb", far="islands/isl_wano_far.glb",
                 intro=[(-220, -560, 90), (-60, -420, 60)], intro_t=[(0, 12, 150), (0, -150, 60)]),
    "elbaf": dict(n=5, center=(14200, 1300), yaw=0.0, stop=-560, parch=(0, -135.0, 128.0), pscale=8.0, landmark=(0, 0, 420), preset="twilight",
                  glb="islands/isl_elbaf.glb", far="islands/isl_elbaf_far.glb",
                  intro=[(-500, -1000, 260), (-200, -700, 160)], intro_t=[(0, 0, 420), (0, -200, 150)]),
}
ORDER = ["marineford", "skypiea", "fishman", "wano", "elbaf"]
# The Sunny keeps its real ~25 m asset scale; the WORLD shows it larger so it reads next to 500–1000 m islands
# (user request 2026-11-20). Every ship-framing camera offset below is multiplied by SS.
SS = 2.0
ACCENT = {"marineford": "#c8272d", "skypiea": "#f4c542", "fishman": "#2fb7c8", "wano": "#7b4bb3", "elbaf": "#e07a2e"}
SLIDE_Z, PRESENT_D = 1.75, 3.6     # (×pscale) slide centre above the parchment origin; presenter camera distance
# The presentation scroll HANGS on each island's main structure (user request 2026-11-20): citadel 2nd tier (Marineford),
# whale-arch trunk (Skypiea), Ryugu palace colonnade beam under the pagoda (Fishman, moved 2026-11-21: rod z −95.05, sheet clears the drum top −102), castle keep wall (Wano), world-tree trunk (Elbaf).


def L2W(name, p):
    """Island-local (Blender) point → world."""
    I = ISL[name]
    c, s = math.cos(I["yaw"]), math.sin(I["yaw"])
    return Vector((I["center"][0] + c * p[0] - s * p[1], I["center"][1] + s * p[0] + c * p[1], p[2]))


def front(name):
    I = ISL[name]
    return Vector((math.sin(I["yaw"]), -math.cos(I["yaw"]), 0))   # local −Y in world


for k, I in ISL.items():
    I["stop_w"] = L2W(k, (0, I["stop"], 0))
    I["parch_w"] = L2W(k, I["parch"])
    S_ = I["pscale"]
    I["slide_w"] = I["parch_w"] + Vector((0, 0, SLIDE_Z * S_))
    I["present_w"] = I["slide_w"] + front(k) * PRESENT_D * S_
    I["land_w"] = L2W(k, I["landmark"])

# ---------------------------------------------------------------- ship route (sea road through approach → stop → depart)
S0 = Vector((-2600, -500, 0))
ctrl = [S0, Vector((-1500, -380, 0))]
marks = {"start": 0}
lat = {"marineford": 450, "skypiea": 450, "fishman": 450, "wano": 450, "elbaf": 200}
for k in ORDER:
    F = front(k); side = Vector((-F.y, F.x, 0))              # left/right along the road
    st = ISL[k]["stop_w"]
    ctrl.append(st + F * 500 - side * lat[k] * (1 if F.y < 0 else -1)); marks[f"{k}_approach"] = len(ctrl) - 1
    ctrl.append(st.copy()); marks[f"{k}_stop"] = len(ctrl) - 1
    if k != "elbaf":
        ctrl.append(st + F * 420 + side * lat[k] * (1 if F.y < 0 else -1)); marks[f"{k}_depart"] = len(ctrl) - 1
# dense polyline with arc length
dense, ctrl_s = [], {}
SUB = 400
for i in range(len(ctrl) - 1):
    for j in range(SUB):
        t = (i + j / SUB) / (len(ctrl) - 1)
        dense.append(catmull(ctrl, t))
dense.append(ctrl[-1].copy())
acc = [0.0]
for a, b in zip(dense[:-1], dense[1:]):
    acc.append(acc[-1] + (b - a).length)
for name, idx in marks.items():
    ctrl_s[name] = acc[idx * SUB]
ROUTE_LEN = acc[-1]
rp.log(f"route length {ROUTE_LEN / 1000:.2f} km")


def route_at(s):
    s = max(0.0, min(ROUTE_LEN, s))
    lo, hi = 0, len(acc) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if acc[mid] <= s:
            lo = mid
        else:
            hi = mid
    f = (s - acc[lo]) / max(acc[hi] - acc[lo], 1e-9)
    p = dense[lo].lerp(dense[hi], f)
    tan = (dense[hi] - dense[lo]).normalized()
    return p, tan


def ship_yaw(tan):
    return math.atan2(tan.y, tan.x) - math.pi / 2              # bow = local +Y


# Fishman dive path (island-local → world)
DIVE_L = [(0, -330, 0), (0, -300, -30), (0, -250, -80), (0, -190, -120), (0, -130, -132)]
DIVE = [L2W("fishman", p) for p in DIVE_L]

# ---------------------------------------------------------------- timeline (shared by baked cameras + runtime sequencer)
TL = []                    # entries: dict(name, dur, cam, ship{...}, island, preset, events)
T_NOW = [0.0]


def add(name, dur, cam, ship, island=None, preset=None, events=None):
    TL.append(dict(name=name, t0=round(T_NOW[0], 3), dur=dur, cam=cam, ship=ship, island=island, preset=preset, events=events or []))
    T_NOW[0] += dur
    return TL[-1]


def ship_state(entry, t):
    """Ship world position + yaw at local time t of a timeline entry (Blender space)."""
    sh = entry["ship"]
    u = EASE[sh.get("ease", "linear")](t / entry["dur"]) if entry["dur"] > 0 else 1.0
    if sh["mode"] == "route":
        s = sh["s0"] + (sh["s1"] - sh["s0"]) * u
        p, tan = route_at(s); return p, ship_yaw(tan)
    if sh["mode"] == "dive":
        pts = DIVE if not sh.get("reverse") else list(reversed(DIVE))
        p = catmull(pts, u)
        return p, ISL["fishman"]["yaw"]
    if sh["mode"] == "hold":
        p = Vector(sh["pos"]); return p, sh["yaw"]


s_start_sail = 260.0
add("sky_descent", 12, "CAM_01_SkyDescent", dict(mode="route", s0=0, s1=0), preset="day")
add("cloud_reveal", 6, "CAM_02_CloudReveal", dict(mode="route", s0=0, s1=0), preset="day")
add("ship_reveal", 8, "CAM_03_ShipReveal", dict(mode="route", s0=0, s1=s_start_sail, ease="in"), preset="day")
s_prev = s_start_sail
for k in ORDER:
    I = ISL[k]
    sA, sS = ctrl_s[f"{k}_approach"], ctrl_s[f"{k}_stop"]
    leg = sA - s_prev
    add(f"leg_{k}", round(min(14.0, max(8.0, leg / 330.0)), 2), "follow", dict(mode="route", s0=s_prev, s1=sA), island=k, preset=I["preset"])
    add(f"approach_{k}", 10, f"CAM_05_IslandApproach_{I['n']}", dict(mode="route", s0=sA, s1=sS, ease="out"), island=k, preset=I["preset"])
    stop_p, stop_tan = route_at(sS)
    hold = dict(mode="hold", pos=list(stop_p), yaw=ship_yaw(stop_tan))
    if k == "fishman":
        add("fishman_dive", 14, "CAM_08_FishmanDive", dict(mode="dive", ease="smooth"), island=k, preset="underwater",
            events=[{"t": 0.0, "do": "ship_bubble_form"}, {"t": 2.0, "do": "underwater_transition"}])
        hold = dict(mode="hold", pos=list(DIVE[-1]), yaw=I["yaw"])
    add(f"intro_{k}", 8, f"CAM_06_PresenterIntro_{I['n']}", hold, island=k, preset=I["preset"])
    add(f"arrival_{k}", 5, f"CAM_07_IslandArrival_{I['n']}", hold, island=k, preset=I["preset"],
        events=[{"t": 0.0, "do": "parchment_unroll", "island": k}])
    add(f"present_{k}", 4, "present", hold, island=k, preset=I["preset"],
        events=[{"t": 0.0, "do": "presenter_slides", "island": k}])
    if k == "fishman":
        add("fishman_resurface", 6, "follow", dict(mode="dive", reverse=True, ease="smooth"), island=k, preset="underwater",
            events=[{"t": 4.0, "do": "surface_transition"}])
    s_prev = sS
add("final_ascent", 14, "CAM_09_FinalAscent", dict(mode="hold", pos=list(route_at(ctrl_s["elbaf_stop"])[0]),
                                                    yaw=ship_yaw(route_at(ctrl_s["elbaf_stop"])[1])), island="elbaf", preset="twilight")
TOTAL = T_NOW[0]
rp.log(f"animatic {TOTAL:.1f} s, {len(TL)} entries")

# ---------------------------------------------------------------- camera baking
SHIP_ANCHOR = bpy.data.objects.new("CAM_03_ShipAnchor", None); CAMCOL.objects.link(SHIP_ANCHOR)
SHIP_ANCHOR["rp_attach_to"] = "ship"                          # website: parent this node to the ship root
SHIP_ANCHOR["rp_note"] = "children are ship-relative (ship local frame: bow −Z, up +Y in three)"


def make_cam(name, lens, parent=None):
    cd = bpy.data.cameras.new(name); cd.lens = lens; cd.sensor_fit = "HORIZONTAL"; cd.sensor_width = 36
    cd.clip_start, cd.clip_end = 0.2, 40000
    o = bpy.data.objects.new(name, cd); CAMCOL.objects.link(o)
    o.rotation_mode = "QUATERNION"
    if parent:
        o.parent = parent
    return o


def bake(cam, entry, pos_fn, tgt_fn, extras=None):
    n = int(round(entry["dur"] * FPS))
    cam.animation_data_create()
    for f in range(n + 1):
        t = f / FPS
        p, q = pos_fn(t), tgt_fn(t)
        cam.location = p
        cam.rotation_quaternion = (q - p).to_track_quat("-Z", "Y")
        cam.keyframe_insert("location", frame=f + 1); cam.keyframe_insert("rotation_quaternion", frame=f + 1)
    rp.push_clip(cam, cam.name)
    cam["rp_shot"] = json.dumps(dict(timeline=entry["name"], duration=entry["dur"], island=entry["island"], **(extras or {})))


E = {e["name"]: e for e in TL}
# CAM_01 / 02: high aerial over the start, descend through the cloud layer to the ship
e = E["sky_descent"]
c = make_cam("CAM_01_SkyDescent", 28)
# look ACROSS the cloud deck to the horizon (a steep look-down washes the deck out), tilting down while descending
bake(c, e, lambda t: S0 + v3(-500, -700, 1100).lerp(v3(-180, -300, 700), smooth(t / e["dur"])),
     lambda t: S0 + v3(5000, 3500, 350).lerp(v3(900, 800, 0), smooth(t / e["dur"]) ** 1.5))
e = E["cloud_reveal"]
c = make_cam("CAM_02_CloudReveal", 28)
p2 = [S0 + v3(-180, -300, 700), S0 + v3(-90, -140, 120), S0 + v3(-35, -50, 12) * SS]
bake(c, e, lambda t: catmull(p2, smooth(t / e["dur"])), lambda t: (S0 + v3(300, 300, 0)).lerp(S0 + v3(0, 0, 6 * SS), smooth(t / e["dur"])),
     dict(note="cloud opacity is runtime (dithered near-fade in clouds.js)"))
# CAM_03: ship-relative orbit (local frame, bow +Y)
e = E["ship_reveal"]
c = make_cam("CAM_03_ShipReveal", 30, parent=SHIP_ANCHOR)


def orbit(t):
    u = smooth(t / e["dur"]); a = math.radians(-160 + 230 * u); r = (46 - 14 * u) * SS; h = (16 - 8 * u) * SS
    return v3(math.cos(a) * r, math.sin(a) * r, h)


bake(c, e, orbit, lambda t: v3(0, 3, 6) * SS, dict(relative_to="ship"))


def ship_fn(entry):
    return lambda t: ship_state(entry, t)


# Fishman approach → dive hand-off (shared by CAM_05_IslandApproach_3's end and CAM_08's start; ×SS, ship-relative)
FISH_DIVE_CAM0 = v3(-30, -45, -12)       # behind-left and 24 m BELOW the surface ship
FISH_LOOK0 = 0.5                          # look half-way from the ship toward the dome: ship + city in one frame

for k in ORDER:
    I = ISL[k]; n = I["n"]
    # CAM_05: chase from behind the ship, swinging out to the side as the landmark rises
    e = E[f"approach_{k}"]; ss = ship_fn(e)

    def pos05(t, ss=ss, e=e):
        p, yaw = ss(t); u = smooth(t / e["dur"])
        off = (v3(-22, -70, 22) * SS).lerp(v3(-150, 30, 48 + 10 * SS), u)
        return p + Matrix.Rotation(yaw, 3, "Z") @ off

    def tgt05(t, ss=ss, e=e, I=I):
        p, _ = ss(t); return (p + v3(0, 0, 8 * SS)).lerp(I["land_w"], smooth(t / e["dur"]) * 0.85)

    if k == "fishman":
        # Fishman lies BELOW the surface: an above-water approach framed nothing but sea (user report 2026-11-21).
        # Chase behind the ship, then sink through the surface (crossing ≈ t 4.5 s) and end UNDERWATER behind-below
        # the hull — Sunny in the foreground, the bubble dome beyond (reference composition). The end pose is exactly
        # CAM_08's start pose, so the dive continues without a cut.
        def pos05(t, ss=ss, e=e):
            p, yaw = ss(t)
            chase = p + Matrix.Rotation(yaw, 3, "Z") @ (v3(-22, -70, 22) * SS)
            under = p + FISH_DIVE_CAM0 * SS
            return chase.lerp(under, smooth(max(0.0, t - 1.5) / (e["dur"] - 1.5)))

        def tgt05(t, ss=ss, e=e, I=I):
            p, _ = ss(t)
            return (p + v3(0, 0, 6 * SS)).lerp(I["land_w"], FISH_LOOK0 * smooth(max(0.0, t - 3.0) / (e["dur"] - 3.0)))

    bake(make_cam(f"CAM_05_IslandApproach_{n}", 32), e, pos05, tgt05)
    # CAM_06: hero landmark framing ending in front of the parchment
    e = E[f"intro_{k}"]
    S_ = I["pscale"]
    end6 = I["slide_w"] + front(k) * (I.get("end6_back", 10.0) * S_) + v3(0, 0, I.get("end6_up", 2.0) * S_)
    pts = [L2W(k, p) for p in I["intro"]] + [end6]
    tg = [L2W(k, p) for p in I["intro_t"]] + [I["slide_w"]]
    bake(make_cam(f"CAM_06_PresenterIntro_{n}", 30), e, lambda t, pts=pts, e=e: catmull(pts, smooth(t / e["dur"])),
         lambda t, tg=tg, e=e: catmull(tg, smooth(t / e["dur"])))
    # CAM_07: settle into the presentation view (slide fills ~88 % of the frame width at 35 mm)
    e = E[f"arrival_{k}"]
    bake(make_cam(f"CAM_07_IslandArrival_{n}", 35), e,
         lambda t, end6=end6, I=I, e=e: end6.lerp(I["present_w"], smooth(t / e["dur"])),
         lambda t, I=I: I["slide_w"].copy(), dict(present_pose=True))
# CAM_08: Fishman dive — starts UNDERWATER exactly where CAM_05_IslandApproach_3 ends, follows the bubble ship down
# to the dome front with the city in view the whole way (was: restarted 28 m above the surface).
e = E["fishman_dive"]; ss = ship_fn(e)
_land = ISL["fishman"]["land_w"]
bake(make_cam("CAM_08_FishmanDive", 30), e,
     lambda t: ss(t)[0] + (FISH_DIVE_CAM0.lerp(v3(-28, -40, 4), smooth(t / 6)).lerp(v3(38, -32, 8), smooth((t - 6) / 8))) * SS,
     lambda t: (ss(t)[0] + v3(0, 0, 6 * SS)).lerp(_land, FISH_LOOK0 + (0.7 - FISH_LOOK0) * smooth((t - 6) / 8)),
     dict(note="camera is already underwater from the approach; runtime forces the underwater preset below y=0"))
# CAM_09: pull up from the Elbaf parchment past the trunk and canopy into the sky
e = E["final_ascent"]
# climbs OUTSIDE the crown (canopy ≈ ±450 m wide at z 560–700): never through the leaf cards
pts9 = [ISL["elbaf"]["present_w"], L2W("elbaf", (-40, -470, 40)), L2W("elbaf", (-320, -720, 300)), L2W("elbaf", (-650, -1050, 700)),
        L2W("elbaf", (-300, -1500, 1400))]
tg9 = [ISL["elbaf"]["slide_w"], L2W("elbaf", (0, 0, 250)), L2W("elbaf", (0, 0, 600)), L2W("elbaf", (0, 0, 760)), L2W("elbaf", (0, 1500, 1700))]
bake(make_cam("CAM_09_FinalAscent", 28), e, lambda t: catmull(pts9, smooth(t / e["dur"])), lambda t: catmull(tg9, smooth(t / e["dur"])))
scn.frame_set(0)
rp.save_blend(os.path.join(rp.SOURCE_DIR, "cameras", "CAM_Shots.blend"))

# ---------------------------------------------------------------- route.json (three.js space)
step = 10.0
samples = []
s = 0.0
while s <= ROUTE_LEN + 1e-6:
    p, tan = route_at(s)
    samples.append({"s": round(s, 2), "p": to3(p), "t": to3(tan)})
    s += step
route = {
    "$comment": "Generated by assets/blender/scripts/world/make_world.py. three.js space (y-up, metres). Ship bow = local −Z.",
    "units": "m", "space": "three",
    "route": {"length": round(ROUTE_LEN, 2), "step": step, "samples": samples, "markers": {k: round(v, 2) for k, v in ctrl_s.items()}},
    "fishman_dive": {"points": [to3(p) for p in DIVE], "interp": "catmull-rom (uniform)"},
    "islands": {}, "follow_presets": {
        "low_wake": {"offset": to3(v3(0, -42, 9) * SS), "look_ahead": 30 * SS, "damping": 3.0},
        "high_34": {"offset": to3(v3(-38, -58, 30) * SS), "look_ahead": 60 * SS, "damping": 2.0}},
    "ship": {"glb": "ship/shp_sunny.glb", "bubble_glb": "ship/shp_sunny_bubble.glb", "scale": SS,
             "note": "apply as a uniform scale on the ship root (bubble coat is a child, so it follows); asset itself stays at real ~25 m scale"},
    "animatic": {"fps": FPS, "duration": round(TOTAL, 2), "timeline": []},
}
for k in ORDER:
    I = ISL[k]
    route["islands"][k] = {
        "order": I["n"], "glb": I["glb"], "glb_far": I["far"], "far_distance": 900,
        "position": to3(Vector((I["center"][0], I["center"][1], 0))), "rotation_y": round(I["yaw"], 6),
        "preset": I["preset"], "fog_density": I.get("fog_density"),
        "landmark": to3(I["land_w"]), "stop": to3(I["stop_w"]),
        "parchment": {"position": to3(I["parch_w"]), "rotation_y": round(I["yaw"], 6), "scale": I["pscale"], "mode": "hanging",
                      "show_dock": False,
                      "accent": ACCENT[k], "slide_center": to3(I["slide_w"]), "present_camera": to3(I["present_w"])},
        "spawn_sources": {"tree": "environment/env_trees.glb", "coral": "environment/env_coral.glb"},
    }
for e in TL:
    sh = dict(e["ship"])
    if sh["mode"] == "hold":
        sh["pos"] = to3(Vector(sh["pos"]))
    route["animatic"]["timeline"].append({k: e[k] for k in ("name", "t0", "dur", "cam", "island", "preset", "events")} | {"ship": sh})
with open(os.path.join(rp.DATA_DIR, "route.json"), "w") as f:
    json.dump(route, f, indent=1)
rp.log(f"wrote route.json ({len(samples)} samples, {len(TL)} timeline entries)")

# ---------------------------------------------------------------- WORLD_Layout.blend: link everything at its anchor
rp.reset_scene()
scn = bpy.context.scene
W = rp.get_collection("WORLD_Layout")


def link_coll(blend, coll, name, matrix):
    path = os.path.join(rp.SOURCE_DIR, blend)
    with bpy.data.libraries.load(path, link=True) as (src, dst):
        dst.collections = [coll]
    c = dst.collections[0]
    e_ = bpy.data.objects.new(name, None); e_.instance_type = "COLLECTION"; e_.instance_collection = c
    e_.matrix_world = matrix; W.objects.link(e_)
    return e_


for k in ORDER:
    I = ISL[k]
    link_coll(f"islands/ISL_{k.capitalize()}.blend", f"EXPORT_ISL_{k.capitalize()}", f"WORLD_{k.capitalize()}",
              Matrix.Translation((I["center"][0], I["center"][1], 0)) @ Matrix.Rotation(I["yaw"], 4, "Z"))
    link_coll("parchment/PRM_Parchment.blend", "EXPORT_PRM_Parchment", f"WORLD_Parchment_{k.capitalize()}",
              Matrix.Translation(I["parch_w"]) @ Matrix.Rotation(I["yaw"], 4, "Z") @ Matrix.Scale(I["pscale"], 4))
    p, tan = route_at(ctrl_s[f"{k}_stop"])
    link_coll("ship/SHP_Sunny.blend", "EXPORT_SHP_Sunny", f"WORLD_Ship_{k.capitalize()}",
              Matrix.Translation(p if k != "fishman" else DIVE[-1]) @ Matrix.Rotation(ship_yaw(tan) if k != "fishman" else 0.0, 4, "Z") @ Matrix.Scale(SS, 4))
link_coll("cameras/CAM_Shots.blend", "EXPORT_CAM_Shots", "WORLD_Cameras", Matrix.Identity(4))
cu = bpy.data.curves.new("WORLD_Route", "CURVE"); cu.dimensions = "3D"
sp = cu.splines.new("POLY"); pts_ = dense[::20]; sp.points.add(len(pts_) - 1)
for pt, q in zip(sp.points, pts_):
    pt.co = (q.x, q.y, 1.0, 1)
cu.bevel_depth = 8.0
ro = bpy.data.objects.new("WORLD_Route", cu); W.objects.link(ro)
rmat = rp.make_material("M_TST_Route", base=(1.0, 0.35, 0.1), roughness=0.5)
rmat.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (1.0, 0.35, 0.1, 1)
rmat.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 3.0
cu.materials.append(rmat)
rp.save_blend(os.path.join(rp.SOURCE_DIR, "world", "WORLD_Layout.blend"))

# ---------------------------------------------------------------- route map (SVG; no GPU — a 5-island EEVEE render loses the 4 GB device)
def write_map(path):
    xs = [p.x for p in dense] + [I["center"][0] for I in ISL.values()]
    ys = [p.y for p in dense] + [I["center"][1] for I in ISL.values()]
    x0, x1, y0, y1 = min(xs) - 1800, max(xs) + 1800, min(ys) - 1800, max(ys) + 1800
    W_, H_ = 1600, int(1600 * (y1 - y0) / (x1 - x0))
    X = lambda x: (x - x0) / (x1 - x0) * W_
    Y = lambda y: H_ - (y - y0) / (y1 - y0) * H_
    sc = W_ / (x1 - x0)
    radius = {"marineford": 270, "skypiea": 500, "fishman": 220, "wano": 300, "elbaf": 480}
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W_}" height="{H_}" font-family="Georgia, serif">',
           f'<rect width="{W_}" height="{H_}" fill="#1a6aa8"/>']
    out.append(f'<circle cx="{X(ISL["elbaf"]["center"][0]):.1f}" cy="{Y(ISL["elbaf"]["center"][1]):.1f}" r="{1450 * sc:.1f}" fill="none" stroke="#7fd6c8" stroke-dasharray="6 6" opacity="0.7"/>')
    for k in ORDER:
        I = ISL[k]; cx, cy = X(I["center"][0]), Y(I["center"][1])
        fill = "#0d3d66" if k == "fishman" else "#8fae76"
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius[k] * sc:.1f}" fill="{fill}" stroke="#2b2f45" stroke-width="2"/>')
        out.append(f'<text x="{cx:.1f}" y="{cy - radius[k] * sc - 10:.1f}" font-size="22" fill="#fff" text-anchor="middle">P{I["n"]} {k.capitalize()}</text>')
        px, py = X(I["parch_w"].x), Y(I["parch_w"].y)
        out.append(f'<rect x="{px - 6:.1f}" y="{py - 6:.1f}" width="12" height="12" fill="{ACCENT[k]}" stroke="#fff"/>')
        sx, sy = X(I["stop_w"].x), Y(I["stop_w"].y)
        out.append(f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="7" fill="#ffd75a" stroke="#000"/>')
    d = " ".join(f"{X(p.x):.1f},{Y(p.y):.1f}" for p in dense[::40])
    out.append(f'<polyline points="{d}" fill="none" stroke="#ff5a1e" stroke-width="4" stroke-linejoin="round"/>')
    out.append(f'<circle cx="{X(S0.x):.1f}" cy="{Y(S0.y):.1f}" r="9" fill="#fff" stroke="#000"/><text x="{X(S0.x) + 14:.1f}" y="{Y(S0.y) + 6:.1f}" font-size="20" fill="#fff">start</text>')
    bar = 2000 * sc
    out.append(f'<line x1="40" y1="{H_ - 40}" x2="{40 + bar:.1f}" y2="{H_ - 40}" stroke="#fff" stroke-width="4"/><text x="40" y="{H_ - 52}" font-size="18" fill="#fff">2 km</text>')
    out.append(f'<text x="{W_ - 40}" y="{H_ - 40}" font-size="18" fill="#fff" text-anchor="end">route {ROUTE_LEN / 1000:.1f} km · animatic {TOTAL:.0f} s · ■ parchment ● ship stop</text>')
    out.append('</svg>')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    rp.log(f"wrote {path}")


write_map(os.path.join(rp.RENDERS_DIR, "stage6", "route_map.svg"))
