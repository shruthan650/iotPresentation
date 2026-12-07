# Three.js Integration (reference implementation)

The validation viewer (`tools/viewer/`) holds the runtime code the website should reuse. Stage 1 delivers the environment layer.

## Loading GLBs
```js
const ktx2 = new KTX2Loader().setTranscoderPath('<three>/examples/jsm/libs/basis/').detectSupport(renderer);
const loader = new GLTFLoader().setKTX2Loader(ktx2).setMeshoptDecoder(MeshoptDecoder);
```
- All web GLBs use `EXT_meshopt_compression` + `KHR_mesh_quantization`, with KTX2 (`KHR_texture_basisu`) textures.
- LODs are sibling nodes `<name>_LOD0/1/…`, and the distance lives in node `extras.lod_distance`. See `buildLODs()` in `tools/viewer/main.js`.
- Clips are named glTF animations (e.g. `SHP_Sail_Full`). Play them with `AnimationMixer` + `AnimationClip.findByName`.
- Quantization can move a mesh onto a child node named `<parent>_Mesh`. When you need geometry in world/asset space, bake `matrixWorld` into the geometry (see `cloudVariantsFromGLTF`).

## Renderer + lighting (must match Blender lookdev)
- `renderer.toneMapping = THREE.NeutralToneMapping` (Blender uses "Khronos PBR Neutral"), and `toneMappingExposure = preset.exposure`.
- Presets live in `assets/data/lighting_presets.json`:
  - HDRI = sun-clamped equirect (`exports/web/environment/hdri/<hdri_file>`) → PMREM → `scene.environment`. Set `scene.environmentRotation.y = three_env_rotation_y` (π) to match Blender's orientation, and `scene.environmentIntensity = env_strength`.
  - `DirectionalLight(sun_color, sun_intensity_three)` sits at `sun_dir_three`. It's the only sun, because the HDRI sun has been removed.
  - Fog: `FogExp2(mix(sky.horizon, fog.color), fog.density)`.
- Presets: `day` (Marineford), `haze` (Skypiea), `underwater` (Fishman), `painterly` (Wano), `twilight` (Elbaf).

## Environment modules (`tools/viewer/env/`)
| Module | API | Notes |
|---|---|---|
| `waves.js` | `prepareWaves(WAVE_SETS.sea)`, `sampleOcean(waves, x, z, t)` → `{height, normal, residual}`, `wavesGLSL(waves)` | One wave definition drives both the GPU and the CPU sampler. **Use `sampleOcean` for ship heave/pitch/roll** (sample bow/stern/port/starboard, as `environment.js` does). The residual is ≤ 2 cm. |
| `ocean.js` | `createOcean({waves, preset, normalMap, foamMap})` → `{mesh, update(t, camera), setFoamSources([{x,z,r,s}])}` | 16 km camera-following concentric disc, snapped every 8 m. Short waves fade with distance (anti-facet). Hull and wake foam come from ≤ 16 foam sources. Textures: `environment/textures/T_ENV_Water_N.ktx2`, `T_ENV_Foam_MASK.ktx2` (RepeatWrapping). |
| `sky.js` | `createSky(preset, {fogColor})` → `{mesh, update(camera)}` | Gradient dome with sun disc and glow, pinned to the far plane; below the horizon it uses the fog colour. |
| `clouds.js` | `cloudVariantsFromGLTF(gltf)`, `cloudMaterial(preset)`, `scatterClouds(variants, mat, opts)` → `{group, update(camera)}` | `env_clouds.glb`: instanced LOD0/LOD1 sets per variant, stylized wrap and rim shading. Clouds dither-fade within 25–120 m of the camera so the camera can fly through them. |

Demo page: `npm run viewer`, then open `/environment.html?preset=day&view=deck` (views: `low`, `deck`, `aerial`, `clouds`; add `&t=20` to freeze time).
Screenshots: `node pipeline/env_shots.mjs`.

## Ship (`exports/web/ship/`)
- `shp_sunny.glb` contains these nodes: `SHP_Sunny_BodyA_LOD0`, `SHP_Sunny_BodyB_LOD0`, `SHP_Sunny_Glass_LOD0`, `SHP_Sunny_MainSail_LOD0`, `SHP_Sunny_MizzenSail_LOD0` and `SHP_Sunny_Flag_LOD0`. The origin is the waterline at the hull centre, and the bow faces −Z.
  - **Buoyancy:** sample `sampleOcean` at the bow (z−9.5), stern (z+9.5), port and starboard to drive heave, pitch and roll (see `environment.js`). Hull foam uses 3 sources along the footprint plus wake points.
  - **Sail clips (morph weights)** are `SHP_MainSail_Idle` (4 s loop), `SHP_MainSail_Full` (1.5 s) and `SHP_MainSail_Furl` (3 s), plus the same three for the mizzen (`SHP_MizzenSail_*`). Morph names are `Full`, `Furl` and `Luff`.
    - Play Idle with `LoopRepeat`. Play Full and Furl with `LoopOnce` and `clampWhenFinished = true`, and crossfade from Idle.
    - Trigger both sails together; they are separate clips because each targets its own mesh.
  - **Flag:** no clip. Waving is a runtime vertex shader (planned for the website layer).
- `shp_sunny_bubble.glb` holds `SHP_SunnyBubble_Shell_LOD0`, with extras `rp_runtime_material = "bubble_thinfilm"`, plus clip `SHP_Bubble_Form` (2 s scale‑in with overshoot).
  - Load it on demand for the Fishman dive.
  - **Replace its placeholder material** with the shared thin‑film/fresnel bubble shader.
  - Parent it to the ship root so it follows the buoyancy motion.

## Islands (`exports/web/islands/`)
- **Near/far swap:** show `isl_<name>.glb` near, and swap to `isl_<name>_far.glb` beyond about 900 m.
- **Tree spawns:** empties with extras `rp_instance_of` (an `ENV_Tree_*` name). Instance them from `env_trees.glb` using that LOD group, and take the empty's transform (position, Z rotation, uniform scale).
- **Runtime materials:** a mesh's node extras `rp_runtime_material` names the shader that replaces its material. `tools/viewer/main.js` shows how to do the swap.

  | Tag | Shader | Notes |
  |---|---|---|
  | `waterfall` | `env/waterfall.js` | Also reads extras `fall_length`. |
  | `waterfall_pool` | `env/waterfall.js` | |
  | `cloud` | `cloudMaterial(preset)` in `env/clouds.js` | Skypiea cloud sea. COLOR_0 holds the same two‑tone shading as the cloud kit. |
  | `rainbow` | `env/rainbow.js` | Alpha‑blended. COLOR_0 = band colour, UV u = along the arc, v = across the bands. Update `uTime` each frame. |
  | `lava` | `env/lava.js` | Elbaf volcano crater and flows. Unlit, pulsing, fogged. Update `uTime` each frame. |
  | `moon` | `env/moons.js` | `env_moons.glb` only. Reuses the GLB crater map and lights it with the preset sun. Not fogged. |
  | `bubble_thinfilm` | `env/bubble.js` | Fishman dome, inner palace bubble and the ship's bubble coat (`shp_sunny_bubble.glb`). Iridescent, transparent, double‑sided, renderOrder 4. Update `uTime` each frame. |
  | `lightshaft` | `env/lightshaft.js` | Fishman sun‑tree light column. Additive. UV v = 0 at the bottom and 1 at the surface. Update `uTime` each frame. |
  | `kelp_sway` | `env/kelp.js` | `ENV_Coral_Kelp_A` in `env_coral.glb`. Patches the GLB material's vertex shader (it stays a standard lit material). The phase comes from the instance position. Update `kelpUniforms.uTime` each frame. |
  | `parchment` | `env/parchment.js` | `PRM_Parchment_Sheet`. Keeps the paper material and inks a slide canvas through TEXCOORD_1, on the slide face only. Forces single‑pass alpha test. |

- **FX spawns:** empties with extras `rp_fx` and `rp_fx_radius` (m) mark where the particle layer should emit sprites:
  - `"mist"` at the foot of each Skypiea and Elbaf waterfall
  - `"smoke"` over the Elbaf volcano crater
  - `"fish_school"`, `"manta"` and `"shark"` (school or patrol radius), `"bubbles"` (rising columns) and `"keepout"` (sphere no animal enters — the air dome) around Fishman Island. `env/fish.js` → `createFish(islandScene)` builds and animates all of them (call `update(clockSeconds)` each frame).

## Sky moons (`exports/web/environment/env_moons.glb`, shared)
- Root `ENV_Moons` (origin = observer), with children `ENV_Moon_A` (r 380 m) and `ENV_Moon_B` (r 560 m) about 3 km out, toward +Y and up.
- Each frame, keep the root at the camera position (`followCamera(root, camera)` in `env/moons.js`). The moons then behave like part of the sky dome along the whole route.
- Show them for the Elbaf leg, under the twilight preset.

## Fishman Island (`isl_fishman.glb`)
- **Depth:** origin = sea level above the dome. The dome top is at −40 m, the city ground at −150 m and the seafloor at about −220 m.
- **Fog:** the `underwater` preset's fog (exp2 0.012) leaves only about 100 m of visibility. For the dome reveal and city shots, ramp it down to about 0.004 so the whole dome reads.
- **Spawns:** coral and kelp spawns (`rp_instance_of = "ENV_Coral_*"`) resolve from `env_coral.glb`, the same way as the tree spawns.

## Parchment (`exports/web/parchment/prm_parchment.glb`)
- **Orientation:** the slide faces **+Z in Three.js** (Blender −Y). Put the presenter camera on +Z, facing −Z. Note that the asset viewer's `front` view looks from −Z, so it shows the back of the scroll; use `view=back` to see the slide.
- **Size:** the deck origin is at sea level and the deck top at 0.3 m. The slide is 3.2 × 1.8 m (16:9), centred about 1.75 m above the origin. The whole asset is about 5.2 × 2.6 m and stands about 3.5 m tall.
- **Slides:**
  - `makeSlideTexture(draw)` builds the canvas texture.
  - `applyParchmentContent(mesh, mesh.material, tex)` applies it.
  - For each new slide: redraw the canvas, then set `tex.needsUpdate = true`.
  - Draw black on transparent; the shader inks it in sepia.
  - Content UV: `uv1` maps the 16:9 slide to [0,1]², with v = 0 at the top of the slide. Anything outside that range is masked.
- **Clips** (skinned, on `PRM_Parchment_Rig`):
  - `PRM_Unroll`: 2.5 s, from rolled to open. Play it once and clamp.
  - `PRM_Idle_Flutter`: a 4 s loop. Crossfade into it after the unroll.
  - To close the scroll, play `PRM_Unroll` with `timeScale = -1`.
  - The rest pose is open.
- **Accent colour:** set the colour of `M_PRM_Accent` from the root extras `rp_accent_variants` (JSON of island → hex).
- **Dock:** hide the `PRM_Parchment_Dock` node when the scroll stands on rock or a ship deck.
- **Lighting** (not exported): a warm key spot from the front‑left plus a cool rim light from behind, placed in the presenter shot.

## World layout, route and cameras (Stage 6)
**Files:**
- `assets/data/route.json`, generated by `assets/blender/scripts/world/make_world.py`. It is in three.js space (y‑up, metres).
- `exports/web/cameras/cameras.glb`.
- The reference sequencer is `tools/viewer/animatic.html` + `animatic.js`. Use `?t=<s>` to jump to a time; space plays or pauses, and ←/→ step between shots.

**`route.json` contents:**
- `islands.<name>`:
  - `position` and `rotation_y` for each island GLB (`glb`, `glb_far`).
  - Near/far swap at about `far_distance` (900 m) plus the island radius.
  - The lighting `preset` and an optional `fog_density` (Fishman: 0.0032).
  - `landmark` and the ship's `stop`.
  - `parchment`: `position`, `rotation_y`, `show_dock: false`, the `accent` colour, `slide_center`, and `present_camera` (the presenter view; look at `slide_center` with CAM_07's fov).
- `route`: the sea road (19.6 km), sampled every 10 m as `{s, p, t}`.
  - `markers` give the arc length `s` of each island's approach, stop and departure.
  - The ship yaw (bow −Z) is `atan2(-t.x, -t.z)`.
- `fishman_dive.points`: the ship's dive path. Interpolate it with uniform Catmull‑Rom.
- `follow_presets`: runtime chase‑cam offsets in the ship's local frame (`low_wake`, `high_34`).
- `animatic.timeline`: 31 entries, each `{name, t0, dur, cam, island, preset, ship, events}`.
  - `cam` is a clip name in `cameras.glb`, or `follow` (runtime chase), or `present` (static presenter view).
  - `ship` is one of `{mode: route, s0, s1, ease}`, `{mode: dive, reverse, ease}` or `{mode: hold, pos, yaw}`.
  - Eases: `linear`, `smooth` (smoothstep), `out` (1−(1−t)²), `in` (t²).
  - `events`: `ship_bubble_form`, `underwater_transition`, `surface_transition`, `parchment_unroll`, `presenter_slides`.

**`cameras.glb`:**
- One camera node and one clip per shot, with the same name. These are the plan's 20 baked shots:
  - CAM_01 SkyDescent, CAM_02 CloudReveal, CAM_03 ShipReveal
  - CAM_05 IslandApproach_1–5, CAM_06 PresenterIntro_1–5, CAM_07 IslandArrival_1–5
  - CAM_08 FishmanDive, CAM_09 FinalAscent
- CAM_04 (follow) is runtime.
- `CAM_03_ShipReveal` is a child of `CAM_03_ShipAnchor`, which carries extras `rp_attach_to: "ship"`. Copy the ship's world transform onto the anchor every frame; the camera's motion is ship‑relative.
- Each clip is authored against the same ship schedule as the timeline, so baked shots stay locked to the ship.
- To play a shot: `mixer.clipAction(clip)`, set the time, `mixer.update(0)`. Then copy the glTF camera's world matrix and `fov` into the render camera.

**Preset blending:**
- Entering an entry whose `preset` differs from the previous one, crossfade over min(dur, 4 s): colours, sun, fog, exposure and environment intensity. Swap the HDRI at the halfway point.
- Below y = 0, force the `underwater` preset with Fishman's fog density, and hide the sky and clouds.
- Show `env_moons.glb` (kept at the camera) only while the preset is `twilight`.

**Spawns:** `resolveSpawns()` in `env/runtime.js` turns the `rp_instance_of` empties into InstancedMeshes from the kit GLBs' LOD0 nodes:
- Marineford 36, Skypiea 182, Fishman 491, Wano 125, Elbaf 260.

## Presentation scroll on each island's main structure (Stage 6 revision)
- **Placement:** the scroll **hangs on each island's main structure** instead of standing on an easel at the shore. `route.json` → `islands.<k>.parchment` gives `position`, `rotation_y`, `scale` (uniform) and `mode: "hanging"`.

  | Island | Structure | Scale | Slide width |
  |---|---|---|---|
  | Marineford | citadel, second tier, above the 海軍 kanji | 6 | 19.2 m |
  | Skypiea | whale‑arch trunk | 5 | 16 m |
  | Fishman | Ryugu palace: beam across the front colonnade, under the pagoda (above the drum ledge) | 3.2 | 10.2 m |
  | Wano | castle keep, front wall | 4.2 | 13.4 m |
  | Elbaf | braided world‑tree trunk | 8 | 25.6 m |

- **Hanging mode:** scale the cloned `prm_parchment.glb` root uniformly, then hide the nodes listed in the `PRM_Parchment` node extras `rp_modes.hanging`: Frame, Dock, Accent and Brass. `PRM_Parchment_TopRod` (dowel, knobs and accent ribbons) stays visible, as do the sheet and the bottom rod.
- **Cameras:** `present_camera`, `slide_center`, `CAM_06` and `CAM_07` are already scaled to these placements.

**Gotchas found while building the animatic:**
- **No `logarithmicDepthBuffer`:** do not enable it on the renderer. The runtime ShaderMaterials (bubble, lava, rainbow, moons, waterfalls, sky, light shaft) do not include the logdepth chunks, so they fail the depth test against opaque geometry. With it on, the Sunny's bubble coat vanished in front of the ship. The animatic uses near = 0.8 m and far = 60 km.
- **Scrubbing `SHP_Bubble_Form`:** a `LoopOnce` + `clampWhenFinished` action is set to **paused** once it finishes, and `mixer.setTime()` then never advances it again, so the coat stayed at scale 0. When scrubbing, set `action.paused = false; action.time = τ; mixer.update(0)` every frame.
- **Ship coat look:** the coat uses its own `bubbleMaterial(preset, { base: 0.16, film: 1.25 })`, scaled 1.12× for clearance around the rigging. The dome keeps `base: 0.04`, almost invisible face‑on.

## Ship display scale (Stage 7 revision)
- **2× in the world:** `route.json` → `ship.scale = 2.0`. Apply it as a uniform scale on the ship root, so the Sunny shows at about 50 m next to 500–1000 m islands.
  - `shp_sunny.glb` itself stays at its real ~25 m scale, so the asset viewer and the human reference stay true.
  - The bubble coat is a child of the ship root, so it follows the scale.
- **Already scaled:**
  - Every baked ship‑framing shot (CAM_02 end, the CAM_03 orbit, CAM_05 chase offsets, CAM_08 dive offsets).
  - The `follow_presets` offsets and `look_ahead`.
- **Scale at runtime:** multiply the buoyancy sample offsets (bow/stern ±11 m, port/stbd ±6 m) and the hull‑foam radius (9 m) by the same factor (see `animatic.js`).

## Phase 2 website (`web/`)
The presentation website now exists and is the production consumer of everything in this document. See `web/README.md`.
- It reuses `tools/viewer/env/*` through a Vite alias.
- **Shared module changes (backward compatible):**
  - `env/parchment.js`: `makeContentUniforms()`; `applyParchmentContent(..., { uniforms })` so several scrolls share one slide texture pair; `uContentPrev` + `uMix` for an ink fade‑out/fade‑in between slides.
  - `env/runtime.js`: `apply(root, { parchmentUniforms })`.
