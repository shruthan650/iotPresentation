// RP asset validation viewer (plan §12).
//
// URL params:
//   file=/assets/exports/web/tests/tst_pipeline.glb   (required)
//   view=threequarter|front|side|back|top             initial camera preset
//   human=0                                            hide the 1.8 m scale reference
//   hud=0                                              hide the HUD (for clean screenshots)
//   clip=<name>&t=<seconds>                           pose a clip at a time
//   preset=day|haze|painterly|twilight|underwater     lighting preset (assets/data/lighting_presets.json),
//                                                     same sun-clamped HDRI + sun + AgX as Blender lookdev
//   ground=1                                           shadow-receiving floor at the asset base
//   cam=gltf                                           use the first camera in the GLB (exact Blender framing)
//
// Exposes window.__RP for the Playwright runner (pipeline/validate.mjs).
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';

const params = new URLSearchParams(location.search);
const file = params.get('file');
const hud = document.getElementById('hud');
if (params.get('hud') === '0') hud.classList.add('hidden');

const errors = [];
window.addEventListener('error', (e) => errors.push(`window: ${e.message}`));
const origWarn = console.warn, origErr = console.error;
console.warn = (...a) => { errors.push(`warn: ${a.join(' ')}`); origWarn(...a); };
console.error = (...a) => { errors.push(`error: ${a.join(' ')}`); origErr(...a); };

// ---------------------------------------------------------------- renderer / scene
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.setSize(innerWidth, innerHeight);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.info.autoReset = false;
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x8fb4d9);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
const hemi = new THREE.HemisphereLight(0xdfefff, 0x5a4a3a, 0.6);
scene.add(hemi);
const sun = new THREE.DirectionalLight(0xfff2dd, 2.2);
sun.position.set(5, 10, 6);
scene.add(sun, sun.target);

// ---------------------------------------------------------------- lighting presets (shared with Blender)
async function applyPreset(name) {
  const all = await (await fetch('/assets/data/lighting_presets.json')).json();
  const p = all.presets[name];
  if (!p) throw new Error(`unknown preset '${name}'`);
  const hdr = await new HDRLoader().loadAsync(`/assets/exports/web/environment/hdri/${p.hdri_file}`);
  hdr.mapping = THREE.EquirectangularReflectionMapping;
  scene.environment = pmrem.fromEquirectangular(hdr).texture;
  scene.background = hdr;
  // Blender's equirect orientation differs from Three's by PI around Y (see make_lighting_presets.py)
  scene.environmentRotation.set(0, all.three_env_rotation_y ?? Math.PI, 0);
  scene.backgroundRotation.set(0, all.three_env_rotation_y ?? Math.PI, 0);
  scene.environmentIntensity = p.env_strength;
  scene.backgroundIntensity = p.env_strength;
  hemi.visible = false;
  sun.color.set(p.sun_color);
  sun.intensity = p.sun_intensity_three;
  sun.userData.dir = new THREE.Vector3(...p.sun_dir_three).normalize();
  renderer.toneMapping = THREE.NeutralToneMapping; // must match lighting_presets.json tone_mapping
  renderer.toneMappingExposure = p.exposure;
  return p;
}

function fitSunShadow(box) {
  if (!sun.userData.dir) return;
  const c = box.getCenter(new THREE.Vector3());
  const r = box.getSize(new THREE.Vector3()).length() * 0.6;
  sun.target.position.copy(c);
  sun.position.copy(c).addScaledVector(sun.userData.dir, r * 2);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -r, right: r, top: r, bottom: -r, near: 0.1, far: r * 4 });
  sun.shadow.camera.updateProjectionMatrix();
  sun.shadow.bias = -0.0005;
  sun.shadow.normalBias = 0.02;
}

const camera = new THREE.PerspectiveCamera(40, innerWidth / innerHeight, 0.05, 50000);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;

addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
});

// ---------------------------------------------------------------- loader
const ktx2 = new KTX2Loader().setTranscoderPath('/basis/').detectSupport(renderer);
const loader = new GLTFLoader().setKTX2Loader(ktx2).setMeshoptDecoder(MeshoptDecoder);

// Build THREE.LOD objects from sibling nodes named <base>_LOD0/1/2.
// Distances come from node extras `lod_distance` (exported from Blender custom props) or defaults.
function buildLODs(root) {
  const groups = new Map();
  root.traverse((o) => {
    const m = /^(.*)_LOD(\d)$/.exec(o.name);
    if (!m || !o.parent) return;
    const key = o.parent.uuid + '|' + m[1];
    if (!groups.has(key)) groups.set(key, { parent: o.parent, base: m[1], levels: [] });
    groups.get(key).levels.push({ level: +m[2], obj: o });
  });
  const built = [];
  for (const g of groups.values()) {
    if (g.levels.length < 2) continue;
    g.levels.sort((a, b) => a.level - b.level);
    const lod = new THREE.LOD();
    lod.name = `${g.base}_LODGroup`;
    g.parent.add(lod);
    for (const { level, obj } of g.levels) {
      const d = obj.userData.lod_distance ?? [0, 60, 200, 600][level];
      lod.addLevel(obj, d);
    }
    built.push({ name: lod.name, levels: g.levels.map((l) => l.level) });
  }
  return built;
}

function textureReport(root) {
  const seen = new Map();
  const missing = [];
  const slots = ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'emissiveMap', 'alphaMap'];
  root.traverse((o) => {
    if (!o.isMesh) return;
    for (const mat of [].concat(o.material)) {
      for (const s of slots) {
        const t = mat[s];
        if (!t) continue;
        const img = t.image || (t.mipmaps && t.mipmaps[0]);
        const w = img?.width || 0, h = img?.height || 0;
        if (!w || !h) missing.push(`${mat.name}.${s}`);
        if (!seen.has(t.uuid)) {
          let bytes = 0;
          if (t.isCompressedTexture && t.mipmaps) bytes = t.mipmaps.reduce((a, m) => a + (m.data?.byteLength || 0), 0);
          else bytes = w * h * 4 * 4 / 3;
          seen.set(t.uuid, { name: t.name || mat.name + '.' + s, w, h, compressed: !!t.isCompressedTexture, MB: +(bytes / 2 ** 20).toFixed(2) });
        }
      }
    }
  });
  const list = [...seen.values()];
  return { list, missing, gpuMB: +list.reduce((a, t) => a + t.MB, 0).toFixed(2) };
}

function clipReport(root, clips) {
  return clips.map((clip) => {
    const unbound = [];
    let animates = false;
    for (const track of clip.tracks) {
      const nodeName = THREE.PropertyBinding.parseTrackName(track.name).nodeName;
      if (!THREE.PropertyBinding.findNode(root, nodeName)) unbound.push(track.name);
      const v = track.values;
      for (let i = 0; i < v.length && !animates; i++) if (Math.abs(v[i] - v[i % track.getValueSize()]) > 1e-5) animates = true;
    }
    return { name: clip.name, duration: +clip.duration.toFixed(3), tracks: clip.tracks.length, animates, unbound };
  });
}

// ---------------------------------------------------------------- camera presets (bow/front faces -Z)
let bbox = new THREE.Box3(), bsize = new THREE.Vector3(), bcenter = new THREE.Vector3();
const VIEWS = {
  threequarter: [-0.9, 0.55, -1.0],
  front: [0, 0.15, -1],
  back: [0, 0.15, 1],
  side: [-1, 0.15, 0],
  top: [0.001, 1, 0.001],
};
function setView(name = 'threequarter') {
  const dir = new THREE.Vector3(...(VIEWS[name] || VIEWS.threequarter)).normalize();
  const radius = bsize.length() * 0.5 || 1;
  const dist = radius / Math.sin(THREE.MathUtils.degToRad(camera.fov / 2)) * 0.95;
  camera.position.copy(bcenter).addScaledVector(dir, dist);
  camera.near = Math.max(0.01, dist / 1000);
  camera.far = dist * 100;
  camera.updateProjectionMatrix();
  controls.target.copy(bcenter);
  controls.update();
}

// ---------------------------------------------------------------- main
let mixer = null, gltfScene = null, clips = [];
const api = {
  errors,
  info: null,
  setView: (v) => { setView(v); api.render(); },
  // orbit around the asset's bbox centre: azimuth/elevation in degrees, dist in metres (0 = auto fit)
  orbit: (azDeg, elDeg, dist = 0) => {
    const az = THREE.MathUtils.degToRad(azDeg), el = THREE.MathUtils.degToRad(elDeg);
    const fit = (bsize.length() * 0.5) / Math.sin(THREE.MathUtils.degToRad(camera.fov / 2)) * 0.95;
    const d = dist || fit;
    camera.position.set(bcenter.x + Math.sin(az) * Math.cos(el) * d, bcenter.y + Math.sin(el) * d, bcenter.z - Math.cos(az) * Math.cos(el) * d);
    camera.near = Math.max(0.05, d / 1000); camera.far = d * 100; camera.updateProjectionMatrix();
    controls.target.copy(bcenter); camera.lookAt(bcenter);
    controls.userData = { locked: true };
    scene.updateMatrixWorld(true);
    // THREE.LOD selects levels in renderer.render only when autoUpdate; force an update for this camera
    scene.traverse((o) => { if (o.isLOD) o.update(camera); });
    return api.render();
  },
  render: () => { renderer.info.reset(); renderer.render(scene, camera); return { calls: renderer.info.render.calls, triangles: renderer.info.render.triangles }; },
  poseClip: (name, t) => {
    const clip = THREE.AnimationClip.findByName(clips, name);
    if (!clip) return false;
    mixer.stopAllAction();
    const a = mixer.clipAction(clip); a.play();
    mixer.setTime(t);
    api.render();
    return true;
  },
  // Average CPU-side frame time over n frames (GPU-bound cost needs a real GPU context; see glRenderer).
  frameTime: async (n = 120) => {
    const t0 = performance.now();
    for (let i = 0; i < n; i++) {
      await new Promise((r) => requestAnimationFrame(r));
      renderer.render(scene, camera);
    }
    return +((performance.now() - t0) / n).toFixed(2);
  },
};
window.__RP = api;

api.ready = (async () => {
  if (!file) throw new Error('missing ?file=');
  const preset = params.get('preset') ? await applyPreset(params.get('preset')) : null;
  if (preset) {
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  }
  const t0 = performance.now();
  const gltf = await loader.loadAsync(file);
  const loadMs = performance.now() - t0;
  gltfScene = gltf.scene;
  scene.add(gltfScene);
  api.scene = scene; api.THREE = THREE; api.camera = camera;   // debugging / automated checks
  clips = gltf.animations;
  mixer = new THREE.AnimationMixer(gltfScene);
  const lods = buildLODs(gltfScene);
  // runtime materials (waterfalls, …) selected by node extras.rp_runtime_material — same mechanism as the website
  let runtimeSwapped = [];
  let hasRuntime = false;
  gltfScene.traverse((o) => { if (o.userData?.rp_runtime_material) hasRuntime = true; });
  if (hasRuntime) {
    // shared with the animatic + website: env/runtime.js
    const { createRuntime } = await import('./env/runtime.js');
    const rt = await createRuntime(ktx2, preset);
    runtimeSwapped = await rt.apply(gltfScene);
    api.runtimeUpdate = rt.update;
    api.runtimeUpdate(params.has('t') ? +params.get('t') : 3.0);
  }

  gltfScene.updateMatrixWorld(true);
  // precise=true: real rest-pose vertices (default pads boxes with morph-target extents)
  bbox = new THREE.Box3().setFromObject(gltfScene, true);
  bbox.getSize(bsize); bbox.getCenter(bcenter);

  // 1.8 m human scale reference, standing beside the asset on its base plane
  if (params.get('human') !== '0') {
    const human = new THREE.Mesh(new THREE.CapsuleGeometry(0.25, 1.3, 4, 12), new THREE.MeshStandardMaterial({ color: 0xff5533 }));
    human.position.set(bbox.max.x + 0.6, bbox.min.y + 0.9, bcenter.z);
    human.name = '__human_ref';
    scene.add(human);
  }
  if (params.get('ground') === '1') {
    // matches Blender lookdev floor M_TST_Floor (linear 0.32, 0.34, 0.37, rough 0.8)
    const gmat = new THREE.MeshStandardMaterial({ roughness: 0.8 });
    gmat.color.setRGB(0.32, 0.34, 0.37, THREE.LinearSRGBColorSpace);
    const ground = new THREE.Mesh(new THREE.PlaneGeometry(bsize.x * 1.4 + 4, bsize.z * 1.6 + 4), gmat);
    ground.rotation.x = -Math.PI / 2;
    ground.position.set(bcenter.x, bbox.min.y, bcenter.z);
    ground.receiveShadow = true;
    ground.name = '__ground';
    scene.add(ground);
  } else {
    const grid = new THREE.GridHelper(Math.max(10, Math.ceil(bsize.length() * 2)), 20, 0x445566, 0x334455);
    grid.position.y = bbox.min.y - 0.001;
    scene.add(grid);
  }
  if (preset) {
    gltfScene.traverse((o) => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
    fitSunShadow(bbox);
  }
  const gltfCam = gltf.cameras?.[0];
  if (params.get('cam') === 'gltf' && gltfCam) {
    gltfCam.updateMatrixWorld(true);
    camera.position.setFromMatrixPosition(gltfCam.matrixWorld);
    camera.quaternion.setFromRotationMatrix(gltfCam.matrixWorld);
    camera.fov = gltfCam.fov; // glTF yfov
    camera.updateProjectionMatrix();
    controls.enabled = false;
    controls.userData = { locked: true }; // OrbitControls.update() would re-aim at its target
  }

  let meshes = 0, tris = 0, instanced = 0, morphMeshes = 0;
  gltfScene.traverse((o) => {
    if (!o.isMesh) return;
    meshes++;
    const g = o.geometry;
    const n = (g.index ? g.index.count : g.attributes.position.count) / 3;
    const count = o.isInstancedMesh ? o.count : 1;
    if (o.isInstancedMesh) instanced++;
    if (o.morphTargetInfluences?.length) morphMeshes++;
    tris += n * count;
  });

  const gl = renderer.getContext();
  const dbg = gl.getExtension('WEBGL_debug_renderer_info');
  if (!(params.get('cam') === 'gltf' && gltfCam)) setView(params.get('view') || 'threequarter');
  const draw = api.render();

  api.info = {
    file,
    loadMs: Math.round(loadMs),
    glRenderer: dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : 'unknown',
    bbox: { min: bbox.min.toArray().map((v) => +v.toFixed(3)), max: bbox.max.toArray().map((v) => +v.toFixed(3)), size: bsize.toArray().map((v) => +v.toFixed(3)) },
    meshes, instancedMeshes: instanced, morphMeshes, triangles: Math.round(tris),
    cameras: (gltf.cameras || []).length,
    drawCalls: draw.calls, renderedTriangles: draw.triangles,
    memory: { geometries: renderer.info.memory.geometries, textures: renderer.info.memory.textures },
    textures: textureReport(gltfScene),
    clips: clipReport(gltfScene, clips),
    lods,
    runtimeMaterials: runtimeSwapped,
    materials: [...new Set((() => { const s = []; gltfScene.traverse((o) => o.isMesh && [].concat(o.material).forEach((m) => s.push(`${m.name}|${m.type}|${m.side === THREE.DoubleSide ? '2s' : '1s'}`))); return s; })())],
  };

  if (params.get('clip')) api.poseClip(params.get('clip'), +(params.get('t') || 0));

  hud.textContent = [
    file.split('/').pop(),
    `tris ${api.info.triangles.toLocaleString()}  draws ${api.info.drawCalls}  meshes ${meshes} (inst ${instanced}, morph ${morphMeshes})`,
    `size ${api.info.bbox.size.join(' × ')} m`,
    `tex ${api.info.textures.list.length}  ≈${api.info.textures.gpuMB} MB  missing ${api.info.textures.missing.length}`,
    `clips ${clips.map((c) => c.name).join(', ') || '-'}`,
    `load ${api.info.loadMs} ms  ${api.info.glRenderer}`,
  ].join('\n');
  return api.info;
})();

api.ready.catch((e) => { errors.push(`load: ${e.message}`); hud.textContent = `ERROR: ${e.message}`; });

const clock = new THREE.Clock();
let playing = !params.get('clip');
renderer.setAnimationLoop(() => {
  const dt = clock.getDelta();
  if (!controls.userData?.locked) controls.update();
  if (mixer && playing && !navigator.webdriver) {
    if (!mixer._actions.length) clips.forEach((c) => mixer.clipAction(c).play());
    mixer.update(dt);
  }
  if (api.runtimeUpdate && !navigator.webdriver) api.runtimeUpdate(clock.elapsedTime);
  renderer.info.reset();
  renderer.render(scene, camera);
});
