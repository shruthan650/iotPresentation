# Roger Pirates — presentation website (Phase 2)

The five‑presenter voyage presentation, running in the browser on the Phase 1 assets (`../assets/exports/web`).

## Run it
```bash
cd web
npm install           # once
npm run dev           # → http://localhost:5180   (Chrome recommended)
```
Classroom / offline:
```bash
npm run build         # dist/ = the site + every GLB, texture, HDRI, route.json and the intro video
npm run preview       # → http://localhost:5181   (or serve dist/ with any static server)
```
Present on the **dedicated GPU**: Windows Settings → System → Display → Graphics → Chrome → *High performance*. Check `chrome://gpu` shows the NVIDIA RTX 2050. Use full screen (F11).

## Controls
| When | Keys / buttons |
|---|---|
| Landing | **Enter** or **↓** start the experience |
| Intro video | plays to the end (Esc skips) |
| After the opening, and after each presentation | **⚓ Set Sail** (or Enter) |
| On arrival at an island | **📜 View Content** (or Enter) |
| Presentation | **→** / **Next**, **←** / **Previous**, **Esc** / **Close** |

While a presentation is open, every other key is swallowed, so nothing else reacts.

## Flow (state machine, `src/core/stateMachine.js`)
`INTRO → INTRO_VIDEO → [WORLD_LOADING] → OPENING_CINEMATIC → READY_TO_SAIL → SAILING → PRESENTER_INTRO → ISLAND_REVEAL → ISLAND_ARRIVAL → READY_TO_PRESENT → PRESENTATION → READY_TO_SAIL …`, ending in `FINAL_PRESENTATION_COMPLETE`.

| Step | What plays | Source |
|---|---|---|
| Opening | Sky descent, cloud reveal, ship reveal | approved baked shots CAM_01–03 |
| | Route reveal labelling all five islands | new |
| Sail | `leg_<island>` follow‑cam sailing, then `approach_<island>` (CAM_05). Fishman adds `fishman_dive` (CAM_08); leaving Fishman, `fishman_resurface` comes first. | **the approved Stage 6 sailing, replayed exactly. No new sailing cutscene.** |
| Presenter intro | Orbit around the ship with the island behind, plus a name / topic / slides title card | new cinematic |
| Island reveal | CAM_06 hero sweep with the island name | approved |
| Arrival | First 0.6 s of CAM_07, settling on the rolled scroll hanging on the island's main structure | approved |
| View content | Rest of CAM_07 while the scroll unrolls (`PRM_Unroll`), then slides on the 3D parchment | approved camera + asset clip |
| Close | Scroll rolls up and the camera returns to the open sea behind the ship | |
| After presenter 5 | **Finish** (or Esc) → `FINAL_PRESENTATION_COMPLETE`; `window` event `rp:phase3-handoff` with `{presenterIndex, island, state}` | Phase 3 starts from this event; no ending is improvised |

## Editing content
- **Presenters** (names, order, island, topic, slide ranges): `src/config/presenters.js`.
- **Intro video path:** `SITE.introVideo` (default `public/media/intro.mp4`, copied from `introVideo/seniour intro.mp4`).
- **Slides:** `src/content/slides.js`, transcribed verbatim from `pptContent/Lightweight Cryptography Presentation Plan.pdf`.
  - Inline markup: `*italic*`, `_{sub}`, `^{sup}`. A `table` is drawn as a matrix.
  - A `diagram` names a painter in `src/slides/diagrams.js`: protocol stacks (S1), trilemma (S6), taxonomy (S7), symmetric flow (S8), block vs stream (S9), TEA block (S11), PRESENT round (S16), generalized Feistel (S17).
- **Rendering:** slides are drawn on a 2560×1440 canvas and inked onto the real 3D scroll by the parchment shader. Slide changes fade the ink out, then in.

## Architecture
| File | Role |
|---|---|
| `src/main.js` | Renderer, the single rAF loop, adaptive pixel ratio (0.6–1.5, driven by frame time), the flow, test hooks (`window.__RP`) |
| `src/world/world.js` | Loads everything and places it from `route.json`; preset cross‑fades; buoyancy; bubble coat; near/far and culling; scroll states; shot controllers (`playEntry`, `playEntryRange`, `playCustom`, `hold`). Ported from `tools/viewer/animatic.js`. |
| `src/sequences/sequences.js` | Opening, sail, presenter intro, island reveal, arrival, open presentation, return to world. Data‑driven by presenter index. |
| `src/slides/*` | Rich text, diagrams, slide deck (shared content uniforms for all five scrolls) |
| `src/ui/ui.js` | Landing, video, cards, captions, labels, buttons (one delegated click listener), fades |
| `src/core/*` | State machine, one state‑scoped keydown listener, easing / time |

The runtime shaders and helpers are **reused** from `tools/viewer/env/` through the `@env` alias. `three` is pinned to this app's copy, so there is one instance.

## Tests
```bash
npm run check:content   # presenters + all 21 slide headings vs the PDF
npm run e2e             # whole flow in Chrome (fast mode): 55 checks, screenshots in test-output/
node scripts/smoke.mjs 5,15,30   # real-time screenshots at given seconds after the opening starts
```

## Phase 3: the ending
- **Where it's built:** the ending is made in **Blender**, not Three.js: `assets/blender/scripts/outro/make_outro.py` builds `assets/blender/source/outro/OUTRO_Ending.blend` (editable) and renders `assets/blender/renders/outro/roger_pirates_outro.mp4`. That file is copied to `web/public/media/outro.mp4` and set by `SITE.outroVideo`.
- **Format:** EEVEE, 1920×1080, 30 fps, H.264/MP4, 15.8 s.
- **Shot:** it starts on the website's final view (ship at Elbaf). The camera glides **diagonally up and to the right**, with a slight pull‑back, while the ship and islands shrink. It then fades to a dark background, **THE END** (Pirata One) fades in and holds 3.5 s, then everything fades to black.
- **Rebuild:** `blender -b --factory-startup -P assets/blender/scripts/outro/make_outro.py` (add `-- --stills` for review stills). Check the output with `python assets/blender/scripts/outro/verify_mp4.py <mp4> --expect 1920x1080@30:avc1`.
- **States after Manya's last slide:** PRESENTATION_COMPLETE → CLOSING_PARCHMENT → FINAL_PRESENTATION_COMPLETE → OUTRO_PLAYING → native `ended` → CLEANUP → **PRESENTATION_FINISHED**.
- **Cleanup:** the video, UI, music, input listener, render loop and every geometry, material and texture are released, along with the WebGL context. The page stays open, black and inert, with no replay or restart.
- **If the video fails to play:** the app stays in OUTRO_PLAYING, logs the error and never claims the ending completed.
- **Tests:** `npm run e2e` runs 75 checks including the ending (fast mode plays the MP4 at 8×, so it still gets a native `ended`). `node scripts/realtime-ending.mjs` runs the ending at real speed.
