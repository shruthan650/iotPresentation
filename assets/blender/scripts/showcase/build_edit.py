"""
Showcase edit: turn the screencast capture (showcase/_raw: frames + wall-clock timestamps + scene marks, recorded
with the site running at `speed`) into a constant 30 fps image sequence (showcase/_seq) + edit.json for Blender.

    python build_edit.py

Each segment = [app-time start, end, playback rate, caption]. For every output frame the newest captured frame at
that app time is hard-linked into _seq (no re-encoding, no copies). Non-contiguous cuts get a dip to black.
"""
import bisect
import json
import os

ROOT = r"D:\RogerPirates\showcase"
RAW, SEQ = os.path.join(ROOT, "_raw"), os.path.join(ROOT, "_seq")
FPS = 30
TITLE_SEC, END_SEC = 5.0, 6.0

frames = json.load(open(os.path.join(RAW, "frames.json")))
marks_l = json.load(open(os.path.join(RAW, "marks.json")))
meta = json.load(open(os.path.join(RAW, "meta.json")))
SPEED, START = meta["speed"], frames[0]["t"]
app = lambda w: (w - START) * SPEED                         # wall clock → app (site) time
ft = [app(f["t"]) for f in frames]
M = {m["name"]: app(m["t"]) for m in marks_l}
ISL = ["Marineford", "Skypiea", "Fishman Island", "Wano", "Elbaf"]
WHO = ["Inchara", "Diksha", "Shruthan", "Prajwal", "Manya"]

seg = []                                                     # (a, b, rate, caption | None)
seg.append((M["landing"] + 0.2, M["intro"], 1.0, "The landing screen"))
seg.append((M["intro"] + 0.4, M["intro"] + 7.0, 1.0, "The intro film"))
seg.append((M["opening"], M["route_reveal"], 2.0, "Opening cinematic  (2× speed)"))
seg.append((M["route_reveal"], M["ready"] + 2.0, 1.5, "All five islands on one sea road"))
n = sum(1 for k in M if k.startswith("sail_"))
for i in range(n):
    cap = f"Set sail for {ISL[i]}" + (" — the bubble dive" if ISL[i].startswith("Fishman") else "")
    seg.append((M[f"sail_{i}"], M[f"presenter_{i}"], 4.0, cap + "  (4× speed)"))
    seg.append((M[f"presenter_{i}"], M[f"reveal_{i}"], 1.0 if i == 0 else 1.6, "Presenter introduction" if i == 0 else None))
    seg.append((M[f"reveal_{i}"], M[f"arrival_{i}"] + 1.5, 2.0, f"Island reveal — {ISL[i]}"))
    if i == 0 and "spyglass" in M:
        seg.append((M["spyglass"], M["spyglass_done"] + 0.6, 4.0, "Spyglass — replay any island  (4×)"))
    end = M[f"closed_{i}"] if i < n - 1 else M["outro"] - 0.1
    first = M[f"slide_{i}_0"]
    seg.append((M[f"slides_{i}"], first, 1.0 if i == 0 else 1.8, f"{WHO[i]}'s slides on the 3D parchment" if i == 0 else f"{WHO[i]} — slides"))
    seg.append((first, end, 3.0, None))
seg.append((M["outro"] - 0.1, M["finished"] + 0.8, 1.0, "The ending — rendered in Blender"))

os.makedirs(SEQ, exist_ok=True)
for f in os.listdir(SEQ):
    os.remove(os.path.join(SEQ, f))
out, captions, dips = 0, [], []
start_frame = int(TITLE_SEC * FPS) + 1                       # sequence starts after the title card
prev_b = None
for a, b, rate, cap in seg:
    if prev_b is not None and a - prev_b > 0.5:              # time was skipped → dip to black at this cut
        dips.append(start_frame + out)
    if cap:
        captions.append({"frame": start_frame + out, "text": cap})
    k = 0
    while True:
        t = a + k / FPS * rate
        if t > b:
            break
        i = max(0, bisect.bisect_right(ft, t) - 1)
        os.link(os.path.join(RAW, frames[i]["f"]), os.path.join(SEQ, f"{out:06d}.jpg"))
        out += 1; k += 1
    prev_b = b
edit = {"fps": FPS, "title_sec": TITLE_SEC, "end_sec": END_SEC, "seq_start": start_frame, "seq_frames": out,
        "total_frames": start_frame - 1 + out + int(END_SEC * FPS), "captions": captions, "dips": dips,
        "segments": [{"a": round(a, 2), "b": round(b, 2), "rate": r, "caption": c} for a, b, r, c in seg]}
json.dump(edit, open(os.path.join(ROOT, "edit.json"), "w"), indent=1)
print(f"{len(seg)} segments -> {out} frames ({out / FPS:.1f} s) + cards = {edit['total_frames'] / FPS:.1f} s; {len(dips)} dips; captured {len(frames)} frames")
