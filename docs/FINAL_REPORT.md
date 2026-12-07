# Final Report — Roger Pirates 3D assets (Stage 7)

Date: 2026‑11‑20 · Plan: approved 2026‑11‑19 · All seven stages complete and approved through Stage 6.

## 1. What was delivered
A complete, reproducible set of web‑ready 3D assets and runtime code for a five‑presenter voyage presentation:

| Deliverable | Where | Notes |
|---|---|---|
| Thousand Sunny ship (+ bubble coat) | `exports/web/ship/` | 198k tris, 3 LODs, 6 sail clips (morph), bubble‑form clip; shown at 2× in the world |
| Five islands (near + far LOD each) | `exports/web/islands/` | Marineford, Skypiea, Fishman (underwater), Wano, Elbaf |
| Shared kits | `exports/web/environment/` | clouds, rocks, trees (incl. cherry, bonsai), coral and kelp, waterfall demo, two moons; shared KTX2 kit textures in `exports/web/textures/` |
| Presentation scroll | `exports/web/parchment/` | Skinned spiral‑roll unroll + flutter clips; 16:9 slide UV; easel or giant hanging mode |
| Cameras | `exports/web/cameras/cameras.glb` | 20 baked shots + ship‑relative anchor |
| Route + timeline | `assets/data/route.json` | Island and scroll anchors, 19.6 km route, Fishman dive, 31‑entry / 243 s timeline, follow‑cam presets, ship display scale |
| Lighting presets | `assets/data/lighting_presets.json` | day · haze · underwater · painterly · twilight, plus HDRIs |
| Runtime reference code | `tools/viewer/env/*.js`, `tools/viewer/animatic.js` | Ocean, sky, clouds and eleven runtime shaders (waterfall, cloud, rainbow, lava, moon, bubble, light shaft, kelp sway, parchment content, …); full shot sequencer |
| Review media | `assets/blender/renders/` | per‑stage renders, turntables, `stage6/` contact sheet + shots (re-run `npm run animatic` in `tools/` for the AVI) + route map |
| Docs | `docs/` | README · EXPORT_SETTINGS · THREEJS_INTEGRATION · ASSET_INVENTORY · KNOWN_LIMITATIONS · CREDITS · this report |

## 2. Verification results
**Budgets + Three.js validation.** All 20 shipped GLBs are within budget and pass validation in headless Chrome. The full generated table is in `docs/ASSET_INVENTORY.md`. Total shipped GLB weight is 40.3 MiB, plus 27 MiB of shared kit textures, 2 MiB of environment textures and 2.8 MiB of HDRIs. Validation covers:
- load errors and console errors
- triangles and draw calls
- textures loaded and GPU memory
- every clip bound and actually animating
- LOD groups and scale
- runtime‑material swaps

**Reproducibility.** Every shipped asset was regenerated from its Blender script during Stage 7, then exported, optimized, budget‑checked and validated:

| Asset group | Result | Notes |
|---|---|---|
| 7 kits | PASS | |
| 5 islands × (near + far) | PASS | triangle counts identical to the approved builds |
| Parchment | PASS | |
| Cameras | PASS | |
| Ship | PASS | 48 min under memory pressure |

`env_lookdev` (dev‑only material‑ball scene, not shipped) was not regenerated: the first `build --all` attempt was stopped by the low‑memory guard on this 7.7 GB machine while baking it. Its existing GLB still passes validation.

**Real‑time performance** (whole route in the animatic, with every island, the ship, five scrolls, ocean, sky, clouds and moons loaded; 1280×720; probe at the middle of all 31 timeline entries; `renders/stage7/perf_report_*.json`):

| GPU | Median | p90 | Worst | Max draw calls | Max triangles | Load |
|---|---|---|---|---|---|---|
| NVIDIA RTX 2050 (dGPU) | **4.0 ms** (~250 fps) | 4.7 ms | 7.0 ms | 84 | 2.58 M | 7.8 s |
| Intel UHD (iGPU) | 41 ms (~24 fps) | 54 ms | 57 ms | 84 | 2.58 M | 7.7 s |

JS heap is about 0.5 GB, there are 35 shader programs, and textures peak at 172. On integrated graphics the cost is the near island in view (merged static meshes and instanced spawns are not frustum‑culled per piece). See KNOWN_LIMITATIONS for options.

## 3. Stage log (all review gates passed)
| Stage | Outcome | User decisions / feedback applied |
|---|---|---|
| 0 Tooling | Blender→GLB→meshopt/KTX2→budget→Three.js validation pipeline | Poly Haven CC0 textures as a detail layer |
| 1 Lookdev | 5 lighting presets, ocean, sky, clouds, PBR‑neutral tone mapping in both renderers | Stylized PBR |
| 2 Ship | Sunny blockout → detail → bake → sails → LODs | Figurehead faces forward; tangerine trees added |
| 3 Kits | rocks, trees, coral, waterfalls, roof and pagoda generator | |
| 4 Islands | Marineford → Wano → Skypiea → Elbaf → Fishman | Wano castle on a tall pedestal; dock district on stilts; Skypiea height and tree scale kept; moons moved to a shared sky asset; Fishman as a bubble dive |
| 5 Parchment | Spiral‑roll rig, slide UV, runtime ink | |
| 6 World & cameras | Route, 20 shots, animatic | Bubble coat fixed (log‑depth + paused‑clip bugs); slides moved onto each island's main structure (giant hanging scrolls) |
| 7 Validation & docs | Full rebuild, sweeps, inventory, this report | Ship shown at 2× in the world |

## 4. Hand‑off checklist for the website
1. Load with `GLTFLoader` + `KTX2Loader` + `MeshoptDecoder`, and set the renderer to `NeutralToneMapping`. **Do not** enable `logarithmicDepthBuffer`. (THREEJS_INTEGRATION.)
2. Apply runtime materials by `rp_runtime_material` tag with `env/runtime.js`, and resolve tree and coral spawns with `resolveSpawns()`.
3. Place islands, scrolls (scale + `hanging` mode) and the ship (`ship.scale`) from `route.json`. Drive shots from `animatic.timeline` and `cameras.glb`, as `animatic.js` does.
4. Draw slides onto the scroll with `env/parchment.js` (canvas → `uv1`, front face only), and play `PRM_Unroll` on arrival.
5. Website‑side work, deliberately not baked into the assets:
   - shot transitions
   - follow‑cam damping
   - particles (mist, smoke, bubbles, fish, petals)
   - bloom for lava and glow
   - a water‑surface meniscus
   - presenter navigation (next/prev)
   - audio

## 5. Known limitations (summary)
- Organic hero shapes (trees, coral city, ruins) are stylized and script‑built, with no sculpted detail.
- Underwater fog must be lowered (≈0.004) for the Fishman reveal.
- The animatic uses hard cuts, time‑lapse sailing and an undamped follow cam.
- Integrated‑GPU frame time is about 41 ms median; dedicated GPUs have large headroom.
- The animatic video is MJPEG AVI (no ffmpeg on the build machine).

The full list is in `docs/KNOWN_LIMITATIONS.md`.

## 6. Reference images
The designs follow the user‑supplied One Piece references in `images/`. The assets are fan‑made for a non‑commercial class presentation (see CREDITS).
