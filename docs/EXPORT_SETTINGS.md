# Asset Pipeline & Export Settings

Status: **Stages 0–1 complete**. KTX‑Software 4.4.2 is installed at `C:\Program Files\KTX-Software`.

## Toolchain
| Tool | Version | Location |
|---|---|---|
| Blender | 5.3.0 | `C:\Program Files\Blender Foundation\Blender 5.3\blender.exe` (override with `BLENDER` env var) |
| glTF exporter | Khronos glTF Blender I/O v5.3.43 | bundled with Blender |
| Node | 24.15 | `tools/` (`npm install` once) |
| three | 0.187.0 | viewer + loaders |
| @gltf-transform | 4.5.1 | dedup / prune / weld / meshopt |
| meshoptimizer | 1.3.0 | encoder + decoder |
| playwright-core | 1.65.1 | drives the system Chrome (no browser download) |
| toktx (KTX‑Software) | 4.4.2 | **not yet installed**. Looked up via `TOKTX` env var, `C:\Program Files\KTX-Software\bin`, `~\Tools\KTX-Software\bin`, then PATH |

## One command per asset
```
cd tools
node pipeline/build.mjs <asset-id>       # generate -> export -> optimize -> budget -> validate
node pipeline/build.mjs --all
```
Assets are registered in `tools/pipeline/assets.json`. Individual steps:
```
blender -b --factory-startup -P assets/blender/scripts/<generator>.py
blender -b <file.blend> -P assets/blender/scripts/export/export_glb.py -- <EXPORT_collection> <raw.glb>
node pipeline/optimize.mjs <raw.glb> <web.glb> [--hero]
node pipeline/budget.mjs <web.glb|dir>
node pipeline/validate.mjs <web.glb|dir>
npm run viewer   ->  http://localhost:5174/?file=/assets/exports/web/tests/tst_pipeline.glb
```

## Blender export (`export_glb.py`)
- glTF binary, **+Y up**, modifiers applied, tangents, normals, UVs.
- Custom properties → `extras` (e.g. `lod_distance`, `rp_asset`).
- Morph targets with normals. **Animation mode `ACTIONS`** (see gotchas).
- `EXT_mesh_gpu_instancing` for objects sharing a mesh under one parent.
- No Draco. Compression happens in the web pass.
- Only the `EXPORT_*` collection given on the command line is exported. `PREVIEW_*` collections never ship.
- Options the running exporter doesn't expose are skipped and logged, so the script survives Blender API changes.

## Web pass (`optimize.mjs`)
1. `dedup` → `prune` (keeps extras; **solid‑colour textures are baked to material factors**) → `weld`.
2. KTX2 via toktx:
   - Normals and packed ORM/occlusion → **UASTC** (linear). Never use `--normal_mode`.
   - BaseColor → UASTC if `--hero`, otherwise ETC1S (sRGB). Emissive → ETC1S (sRGB).
   - Mipmaps are generated.
   - Standalone runtime textures (ocean normal, foam) go through `pipeline/textures.mjs`.
3. `meshopt` (medium) + `KHR_mesh_quantization`. Unnamed child nodes created by quantization are renamed `<parent>_Mesh`.

## Authoring rules (enforced by `rp_common.lint_objects`)
- Names follow `<PREFIX>_<Asset>_<Part>[_<Variant>][_LOD#]` and materials follow `M_<PREFIX>_<Name>`. Blender `.001` suffixes are rejected.
- Scale must be applied, every mesh needs a UV map, and there must be no non‑manifold edges unless the object has `rp_allow_nonmanifold`.
- Material slots must not be empty, and source images must not be missing.
- Materials come from `rp.make_material()`. They are single‑sided by default; sails, flags and leaves pass `double_sided=True`.
- Occlusion goes through `rp.link_occlusion(mat, socket)`, which uses the "glTF Material Output" group. ORM packing is R = AO, G = roughness, B = metallic.
- Animation clips: animate, then call `rp.push_clip(id, "CLIP_NAME")`. Pass the object for transform clips and `mesh.shape_keys` for morph clips.

## Verified gotchas (Blender 5.3 + exporter 5.3.43)
| Issue | Symptom | Fix in pipeline |
|---|---|---|
| Two actions active at once (object + shape‑key) | Exported as **one merged clip** | `push_clip` stashes each action on an NLA strip and clears the active action |
| `NLA_TRACKS` export mode with shape‑key strips | Morph weights exported as **constant 0** | Export in `ACTIONS` mode (all clips correct, separate) |
| Slotted actions: NLA strip created from an action | The strip may not get the action slot | `push_clip` copies `action_slot` onto the strip |
| Blender materials default to backface culling off | Every material exported `doubleSided` | `make_material` turns culling on by default |
| Quantizing a mesh on an animated node | Mesh moved to an unnamed child; morph channel retargeted | Child renamed `<parent>_Mesh` |
| Three.js `Box3.setFromObject` with morphs | bbox padded by morph extents | Viewer uses `precise=true` |
| toktx `--normal_mode` | Normals repacked RGB=X, A=Y → Three reads garbage → streaky highlights | Flag removed |
| ETC1S on packed ORM | Uncorrelated channels bleed (metal speckle on wood) | ORM always UASTC |
| N‑gons at export | "Could not calculate tangents" → derivative normal mapping in Three | Export triangulates |
| OrbitControls with a fixed glTF camera | `update()` re‑aims at the target even when disabled | Viewer locks controls |
| PowerShell `… \| Select-Object -First N` on a node command | Kills node early → stale output file | Never truncate build commands' output that way |
| Smart UV Project headless | Context override isn't enough for edit‑mode ops | Make the object truly active + selected |
| AgX tone mapping | Desaturated the anime palette (pale sky, milky sea) | Switched both renderers to PBR Neutral |
| `getattr`-style `apply_xform` via `matrix_world` after setting `.location`/`.scale` | `matrix_world` is stale until a depsgraph update → parts stayed at the origin / unit scale | Use `matrix_basis` (sunny_detail `apply_xform`) |
| Morph clip that keys only some shape keys | Exporter maps a clip's F‑curves to morph‑weight slots by curve order (Luff landed in the Furl slot) | Every clip keys **all** morphs in key‑block order (`sunny_anim.clip`) |
| Animated object whose clip starts at scale 0 | Rest transform taken from `frame_start` → rest scale 0 | `export_current_frame=True` + save the .blend parked on the rest frame |
| Re‑running a clip script on the same .blend | Fake‑user actions survive → new clips get `.001` names | Delete previous clip actions first |
| `prune` on meshes driven by runtime shaders | Unreferenced UVs stripped → waterfall alpha 0 (invisible) | `keepAttributes` when any node has `rp_runtime_material` |
| Kit textures embedded per GLB | Same 2K textures downloaded once per asset (rocks GLB 17 MB) | `externalTextures` → shared `textures/kit/` (rocks 0.9 MB) |
| Custom external‑texture GLB writer + embedded image | `writeJSON` gives embedded images auto URIs → dangling | Non‑shared images re‑embedded as bufferViews |
| numpy `power(sin(pi·t), 1/k)` at t=1 | sin(π) ≈ −1e‑16 → NaN → poisoned alpha compositing | Clamp before fractional powers |
| Alpha‑tested foliage at 0.5 cutoff | Mipmapped alpha erodes leaves at distance | Cutoff 0.35 |

## Textures, materials, baking (Stage 1)
- **Texture kit:** `env/make_texture_kit.py` + `env/kit_recipes.json` → `textures/source/kit/T_KIT_*`. Photo sources supply detail; colour comes from the recipe ramp.
- **Masters:** `lib/rp_materials.py`, providing `kit()`, `paint(color, wear)`, `metal()` and `water_preview()`. They use the `UVMap` layer at world-scaled tiling (`uv_world_scale`).
- **Bake:** `lib/rp_bake.bake_to_gltf(obj, export_col, prefix)` needs a non‑overlapping `UV_Bake` layer (`rpm.smart_uv`). It writes BC/N/ORM PNGs and returns an export copy with a plain glTF material.
- **Lighting:** `env/make_lighting_presets.py` → `assets/data/lighting_presets.json` plus sun‑clamped HDRIs. In Blender use `lib/rp_lighting.apply(name)`.
- **Tone mapping:** Khronos PBR Neutral (Blender) = `THREE.NeutralToneMapping`.
- Export triangulates every mesh (in the export session only), so MikkTSpace tangents match the normal bakes.

## Validation (`validate.mjs`)
Each GLB is opened in the system Chrome (headless, GPU via ANGLE/D3D11). Hard failures:
- Load or console errors.
- Zero geometry.
- Missing textures.
- Clip tracks that are unbound or constant.
- An implausible bounding box (< 1 cm or > 5 km).

Recorded for every run:
- Triangles, draw calls, instanced and morph mesh counts.
- Bounding box, used for the scale and orientation checks (bow faces −Z).
- Texture sizes and estimated GPU memory.
- LOD groups, frame time and the GL renderer string.

Screenshots go to `assets/blender/renders/validation/<asset>/`.
Note: the headless run uses the **Intel UHD iGPU**, not the RTX 2050. This is a conservative perf baseline.

**Colour attribute gotcha (Stage 4):**
- A mesh whose colour layer was created through a bmesh `float_color` loop layer has `render_color_index = -1`.
- With `export_vertex_color="ACTIVE"`, the exporter then writes a **white COLOR_0** and pushes the real colours to COLOR_1.
- Always call `rp_common.set_color_attr(obj, "Col")`. It sets both the active and the render index.

## Tiled-UV quantization (`webQuant`, opt-in per asset in `pipeline/assets.json`)
- World-tiled kit UVs leave [0,1], so gltf-transform's quantize() skips them and they would ship as float32.
- With `"webQuant": { "maxStep": 256, "minStep": 64|128, "dropTangents": true }` the optimizer re-centres each UV set by whole tiles (all kit samplers are REPEAT), stores round(uv·step) as **non-normalized int16** (allowed by KHR_mesh_quantization) and adds one `KHR_texture_transform` scale 1/step per material group (materials sharing a UV accessor share a step).
- It also drops TANGENT (three.js uses derivative TBN) and removes UV sets of untextured materials. Meshes tagged `rp_runtime_material` are never touched. Atlas UVs already in [0,1] keep quantize()'s normalized u16.
- Enabled for: `isl_elbaf`, `isl_elbaf_far` (minStep 64: the 450 m world tree uses 1.5 m bark tiles).
