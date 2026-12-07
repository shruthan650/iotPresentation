# Known Limitations (living document)

## Stage 1 — environment & materials
- **Blender vs Three.js brightness:** under PBR Neutral, Blender renders about 5–6% brighter in day, haze, painterly and underwater (mean RGB Δ ≈ 0.03–0.04); twilight matches within 0.008. The difference is mainly ambient/IBL. Compare images: `assets/blender/renders/stage1/compare_*.png`.
- **Ocean at altitude:** waves shorter than about r/6 fade out with distance to prevent faceting. From high aerial shots the far sea is therefore flatter, and its detail comes from normal maps plus the HDRI's reflected clouds, which appear as soft white patches.
- **CPU wave sampling** ignores that distance fade. It is exact near the camera, but for an object far from the camera the CPU height can differ slightly from the rendered surface. This is negligible because buoyant objects (the ship) stay near the camera.
- **Ocean cost:** ~14–25 ms/frame at 1600×900 on the Intel UHD iGPU for the full environment page (ocean + sky + 70 clouds), measured headless. The RTX 2050 isn't used by headless Chrome, so expect better on the dGPU.
- **Haze preset:** strong fog by design. The cloud-level view is mostly white.
- **Underwater preset** currently lights only material balls. The underwater renderer itself (fog volume, caustics, god-rays, surface-from-below) is part of the Fishman stage.
- **Clouds** are opaque meshes with dithered near-fade, not volumetric. Stratus decks are lumpy patches meant for distant layers and the opening fly-through.
- **Seam metric** flags a few photo-sourced N/ORM maps at 1.7–2.4× because of JPEG edge noise in the sources. No visible seam in 2×2 tiling tests.
- **Bake time:** ~29 s per object at 1K on the RTX 2050, dominated by 64-sample geometric AO.

## Stage 4 — islands
- **Skypiea height:** the island top is 130 m above the sea and the summit is at 178 m, kept as approved. Waterfalls fall through the cloud sea; the approach camera has to rise.
- **Skypiea cloud sea** is one opaque mesh (~40k tris) using the runtime cloud shader. Without a lighting preset it falls back to its vertex‑coloured standard material.
- **Skypiea ruins:** the openings are boolean‑cut niches with block facades inside, not sculpted masonry. Facades are oriented to the hit face, and a few cornices on faceted corners can sit slightly proud of the rock.
- **Mist** at the waterfall feet is only FX spawn points. The sprites themselves belong to the website particle layer.
- **Bonsai/canopy card foliage** (`rp_foliage`) reads well from mid to far distance. Close up, the dark core under the cards is visible.
- **Elbaf scale:** the island is about 920 m across, the tree top is at about 450 m and the canopy at about 600 m. That makes the far impostor bigger than other islands' (37.8k tris, under the 40k budget). It leaves out the spire bands and finials to stay within 10 materials.
- **Elbaf lava:** shows as flat emissive in Blender previews. The animated look is `env/lava.js`, which needs bloom in the website to glow.
- **Moons** are a separate shared asset (`env_moons.glb`) that must follow the camera. They are not part of `isl_elbaf.glb`; the Blender review renders link them in for composition only.
- **Elbaf ring mesas** are stacked tilted prisms with tinted kit rock, not sculpted strata. Up close the bands read as flat steps.
- **Fishman fog:** at the preset's density (0.012) only about 100 m is visible, so the dome (R 100 m) cannot be seen whole. Shots need a lower density, around 0.004 (see THREEJS_INTEGRATION). Blender previews use a thin water volume instead.
- **Bubble shader** is an approximation: fresnel plus thin‑film colour, with no real refraction of what's behind it. The dome does not distort the city.
- **Light shaft** is an additive cone, not volumetric scattering. It reads best from the side and below.
- **Fish, manta, shark and bubbles** are animated at runtime by `tools/viewer/env/fish.js` (instanced, ≤ 5 draws; schools circle their `rp_fx` spawn and are kept out of the air dome by a `"keepout"` spawn). They are simple milling schools, not full boids.

## Stage 5 — parchment
- **Roll rig:** the unroll is 98 skinned bones posed from an analytic spiral. With linear‑blend skinning the innermost turns can pinch slightly; this is hidden inside the roll.
- **Flutter** bends the sheet only along its length (a travelling wave). There is no sideways cloth motion.
- **Paper thickness:** the paper is one double‑sided surface. Roll layers are 3.5 mm apart, so the roll edge shows thin spiral lines rather than solid paper thickness.
- **Ink** is a flat colour multiplied with paper mottling. It has no embossing or bleed. Small text gets thin when the slide is far away (mipmapping), so frame the slide to fill most of the screen.

## Stage 6 — world & cameras
- **Time‑lapse sailing:** legs between islands run at about 300–350 m/s (8–14 s per leg) so the animatic stays around 4 minutes. The website can stretch `leg_*` durations; only the follow cam depends on them.
- **Follow cam in the animatic** has no damping, because it is evaluated deterministically per frame. The website version should damp toward the same offsets.
- **Cuts** between shots are hard cuts. Transitions such as crossfades or whip‑pans are website work.
- **Water surface:** the underwater switch is a hard threshold at camera y = 0, with no meniscus or surface‑from‑below shading. The ocean is drawn double‑sided so it reads from below.
- **Blender layout render:** a full `WORLD_Layout.blend` render with all five islands linked loses the 4 GB GPU (VK_ERROR_DEVICE_LOST). The route map is therefore an SVG generated from the route data, and the animatic is captured in Three.js.
- **Animatic video** is MJPEG AVI (no ffmpeg on this machine). It plays in VLC and Windows Media Player. Re‑encode it to MP4 for the web if needed.

## Stage 7 — performance & reproducibility
- **Integrated GPU:** the whole route on the Intel UHD iGPU at 1280×720 runs at a median of 41 ms per frame (about 24 fps) and a worst case of 57 ms. The RTX 2050 does the same at a median of 4.0 ms and a worst case of 7.0 ms. The cost is the island in view:
  - Static meshes are merged per material for draw‑call economy, so they cannot be frustum‑culled piece by piece.
  - Tree and coral spawns are single InstancedMeshes without per‑instance culling.
  - Options for low‑end targets:
    - swap to `*_far` earlier
    - split the merged statics into spatial chunks
    - cull instances on the CPU
    - render at a lower pixel ratio during transitions
- **Fogged‑out islands:** islands more than about 7 km from the camera are hidden. They are fully fogged at that distance, so this costs nothing visually.
- **Memory needed to rebuild:** a full `build --all` needs more free RAM than this 7.7 GB machine had with other apps open, and the low‑memory guard stopped it. Build assets one at a time (`npm run build -- <id>`). The ship alone takes about 50 minutes under memory pressure.
- **`env_lookdev`** (dev‑only material balls) was not regenerated in Stage 7. Its existing GLB passes validation.
- **Ship display scale:** the ship is shown at 2× in the world for readability. The asset keeps its real scale, and the scale is applied at runtime from `route.json`.

