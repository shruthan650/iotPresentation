// Environment lookdev page: sky + ocean + clouds + buoyancy proxies under a lighting preset.
//   /environment.html?preset=day&view=low&t=12.5&hud=0
// views: low (sea level), deck (ship-follow height), aerial (high), clouds (inside cloud layer)
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { WAVE_SETS, prepareWaves, sampleOcean } from './env/waves.js';
import { createOcean } from './env/ocean.js';
import { createSky } from './env/sky.js';
import { cloudMaterial, scatterClouds, cloudVariantsFromGLTF } from './env/clouds.js';

const params = new URLSearchParams(location.search);
const presetName = params.get('preset') || 'day';
const fixedT = params.has('t') ? +params.get('t') : null;
const hud = document.getElementById('hud');
if (params.get('hud') === '0') hud.classList.add('hidden');
const errors = [];
addEventListener('error', (e) => errors.push(e.message));

const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.setSize(innerWidth, innerHeight);
renderer.toneMapping = THREE.NeutralToneMapping; // must match lighting_presets.json tone_mapping
renderer.info.autoReset = false;
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(50, innerWidth / innerHeight, 0.5, 40000);
const controls = new OrbitControls(camera, renderer.domElement);
addEventListener('resize', () => { camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); renderer.setSize(innerWidth, innerHeight); });

const VIEWS = {
  ship34: { pos: [-34, 9, -6], target: [0, 6, 22] },
  shipfront: { pos: [-14, 5, -12], target: [0, 7, 24] },
  low:    { pos: [-38, 4.5, 46], target: [10, 2, -40] },
  deck:   { pos: [-60, 22, 70], target: [0, 4, 0] },
  aerial: { pos: [-420, 260, 520], target: [0, 0, 0] },
  clouds: { pos: [-150, 380, 300], target: [400, 330, -600] },
};
function setView(name) {
  const v = VIEWS[name] || VIEWS.low;
  camera.position.set(...v.pos);
  controls.target.set(...v.target);
  controls.update();
}

const api = { errors, info: null };
window.__RP = api;

api.ready = (async () => {
  const all = await (await fetch('/assets/data/lighting_presets.json')).json();
  const preset = { ...all.presets[presetName], name: presetName };
  renderer.toneMappingExposure = preset.exposure;

  const pmrem = new THREE.PMREMGenerator(renderer);
  const hdr = await new HDRLoader().loadAsync(`/assets/exports/web/environment/hdri/${preset.hdri_file}`);
  hdr.mapping = THREE.EquirectangularReflectionMapping;
  scene.environment = pmrem.fromEquirectangular(hdr).texture;
  scene.environmentRotation.set(0, all.three_env_rotation_y, 0);
  scene.environmentIntensity = preset.env_strength;
  scene.fog = new THREE.FogExp2(new THREE.Color(preset.sky.horizon).lerp(new THREE.Color(preset.fog.color), 0.5), preset.fog.density);

  const sun = new THREE.DirectionalLight(preset.sun_color, preset.sun_intensity_three);
  sun.position.set(...preset.sun_dir_three).multiplyScalar(1000);
  scene.add(sun);

  const ktx2 = new KTX2Loader().setTranscoderPath('/basis/').detectSupport(renderer);
  const [normalMap, foamMap] = await Promise.all([
    ktx2.loadAsync('/assets/exports/web/environment/textures/T_ENV_Water_N.ktx2'),
    ktx2.loadAsync('/assets/exports/web/environment/textures/T_ENV_Foam_MASK.ktx2'),
  ]);

  const waves = prepareWaves(presetName === 'underwater' ? WAVE_SETS.calm : WAVE_SETS.sea);
  const sky = createSky(preset, { fogColor: scene.fog.color });
  const ocean = createOcean({ waves, preset, normalMap, foamMap });
  scene.add(sky.mesh, ocean.mesh);

  const gltf = await new GLTFLoader().setKTX2Loader(ktx2).setMeshoptDecoder(MeshoptDecoder)
    .loadAsync('/assets/exports/web/environment/env_clouds.glb');
  const clouds = scatterClouds(cloudVariantsFromGLTF(gltf), cloudMaterial(preset), { count: 70 });
  scene.add(clouds.group);

  // buoyancy proxies: 3x3 buoys + a ship-sized proxy (25 x 15 m) riding the CPU-sampled surface
  const buoyMat = new THREE.MeshStandardMaterial({ color: 0xff5a1f, roughness: 0.5 });
  const buoys = [];
  for (let i = 0; i < 9; i++) {
    const b = new THREE.Mesh(new THREE.CylinderGeometry(0.8, 0.8, 1.6, 20), buoyMat);
    b.userData.xz = [(i % 3) * 14 - 14, Math.floor(i / 3) * 14 - 50];
    scene.add(b); buoys.push(b);
  }
  // ship: the real Sunny GLB (?ship=1) or a 25 x 15 m proxy box. Origin = waterline at hull centre, bow → −Z.
  let ship, shipLift = 1.2;
  if (params.get('ship') === '1') {
    const sg = await new GLTFLoader().setKTX2Loader(ktx2).setMeshoptDecoder(MeshoptDecoder)
      .loadAsync('/assets/exports/web/ship/shp_sunny.glb');
    ship = sg.scene;
    shipLift = 0.0;
    ship.traverse((o) => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
  } else {
    ship = new THREE.Mesh(new THREE.BoxGeometry(15, 6, 25), new THREE.MeshStandardMaterial({ color: 0x8a5a33, roughness: 0.7 }));
  }
  scene.add(ship);
  const wake = [];

  let maxResidual = 0;
  function step(t) {
    for (const b of buoys) {
      const s = sampleOcean(waves, b.userData.xz[0], b.userData.xz[1], t);
      maxResidual = Math.max(maxResidual, s.residual);
      b.position.set(b.userData.xz[0], s.height + 0.3, b.userData.xz[1]);
      b.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(...s.normal));
    }
    // ship: sails along -Z at 6 m/s on a loop; pose from 4 hull samples (pitch/roll), heave from centre
    const sz = 30 - ((t * 6) % 120);
    const h = (x, z) => sampleOcean(waves, x, z, t).height;
    const c = h(0, sz), bow = h(0, sz - 11), stern = h(0, sz + 11), port = h(-6, sz), stbd = h(6, sz);
    ship.position.set(0, c + shipLift, sz);
    ship.rotation.set(Math.atan2(stern - bow, 22) * 0.8, 0, Math.atan2(port - stbd, 12) * 0.8);
    // foam: hull ring + fading wake trail
    if (!wake.length || Math.abs(wake[wake.length - 1].z - sz) > 4) wake.push({ x: 0, z: sz + 12, born: t });
    while (wake.length > 11) wake.shift();
    // hull foam hugs the footprint: bow / midships / stern sources (bow → −Z) instead of one big circle
    const hull = [{ x: 0, z: sz - 9.5, r: 6.5, s: 1 }, { x: 0, z: sz - 1, r: 8.0, s: 0.9 }, { x: 0, z: sz + 7, r: 6.5, s: 0.8 }];
    ocean.setFoamSources([...hull, ...wake.map((w) => ({ x: w.x, z: w.z, r: 6 + (t - w.born) * 2.2, s: Math.max(0, 1 - (t - w.born) / 12) }))]);
  }

  function frame(t) {
    step(t);
    ocean.update(t, camera);
    sky.update(camera);
    clouds.update(camera);
  }

  setView(params.get('view') || 'low');
  // warm the wake history so a frozen-time screenshot shows a trail
  const t0 = fixedT ?? 0;
  for (let k = 40; k >= 0; k--) frame(Math.max(0, t0 - k * 0.5));
  clouds.update(camera, true);

  api.setView = (v) => { setView(v); clouds.update(camera, true); frame(api.time); render(); };
  api.setTime = (t) => { api.time = t; frame(t); render(); };
  api.time = t0;
  function render() { renderer.info.reset(); renderer.render(scene, camera); }
  render();
  const gl = renderer.getContext(); const dbg = gl.getExtension('WEBGL_debug_renderer_info');
  api.info = {
    preset: presetName, drawCalls: renderer.info.render.calls, triangles: renderer.info.render.triangles,
    maxSampleResidual_m: +maxResidual.toFixed(5), glRenderer: dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : '?',
  };
  api.frameTime = async (n = 90) => { const a = performance.now(); for (let i = 0; i < n; i++) { await new Promise((r) => requestAnimationFrame(r)); } return +((performance.now() - a) / n).toFixed(2); };
  hud.textContent = `${presetName}  draws ${api.info.drawCalls}  tris ${api.info.triangles.toLocaleString()}\nCPU wave residual ${api.info.maxSampleResidual_m} m`;

  const clock = new THREE.Clock();
  renderer.setAnimationLoop(() => {
    controls.update();
    if (fixedT === null) { api.time = clock.getElapsedTime(); frame(api.time); }
    render();
  });
  return api.info;
})();
api.ready.catch((e) => { errors.push(e.message); hud.textContent = 'ERROR ' + e.message; });
