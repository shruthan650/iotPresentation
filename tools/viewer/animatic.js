// Route animatic (Stage 6): plays assets/data/route.json's timeline with the real GLBs.
//   /animatic.html                 real-time playback (space = play/pause, ←/→ = previous/next shot)
//   /animatic.html?t=83.5&ui=0     render one deterministic frame (capture: window.__RP.renderAt(t))
// Everything here is the reference implementation of the website's shot sequencer:
//   baked clips (cameras.glb) · runtime follow cam · presenter view · ship on the route schedule · Fishman dive ·
//   island near/far swap · kit spawns → InstancedMesh · parchments unrolling per island · preset crossfades ·
//   underwater switch below the surface · sky moons on the Elbaf leg.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import * as SkeletonUtils from 'three/addons/utils/SkeletonUtils.js';
import { WAVE_SETS, prepareWaves, sampleOcean } from './env/waves.js';
import { createOcean } from './env/ocean.js';
import { createSky } from './env/sky.js';
import { cloudMaterial, scatterClouds, cloudVariantsFromGLTF } from './env/clouds.js';
import { createRuntime, resolveSpawns } from './env/runtime.js';

const params = new URLSearchParams(location.search);
const label = document.getElementById('label');
if (params.get('ui') === '0') document.getElementById('controls').classList.add('hidden');
if (params.get('label') === '0') label.classList.add('hidden');
const errors = [];
addEventListener('error', (e) => errors.push(e.message));

// NO logarithmic depth: the runtime ShaderMaterials (bubble, lava, rainbow, moons, waterfalls, sky) don't write log depth,
// so with it they failed the depth test against opaque geometry (the bubble coat vanished in front of the ship).
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.setSize(innerWidth, innerHeight);
renderer.toneMapping = THREE.NeutralToneMapping;
document.body.appendChild(renderer.domElement);
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(40, innerWidth / innerHeight, 0.8, 60000);
addEventListener('resize', () => { camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); renderer.setSize(innerWidth, innerHeight); });

const A = '/assets/exports/web/';
const api = { errors };
window.__RP = api;
const easeFns = { linear: (t) => t, smooth: (t) => t * t * (3 - 2 * t), out: (t) => 1 - (1 - t) ** 2, in: (t) => t * t };
const clamp01 = (x) => Math.min(1, Math.max(0, x));
const TOPICS = {
  marineford: ['P1 · Traditional vs Lightweight Security Architectures', 'protocol stacks: TLS · IPsec · DTLS · 6LoWPAN'],
  skypiea: ['P2 · Introduction to Lightweight Cryptography', 'constraints: area · power · latency · memory'],
  fishman: ['P3 · Symmetric LWC: TEA & SEA', 'm → E_k{m} → c → Network → D_k{c} → m'],
  wano: ['P4 · PRESENT & HIGHT', 'SPN (PRESENT) vs generalized Feistel (HIGHT)'],
  elbaf: ['P5 · Comparison & Conclusion', 'comparison matrix: GE · throughput · security margin'],
};

api.ready = (async () => {
  const route = await (await fetch('/assets/data/route.json')).json();
  const allP = await (await fetch('/assets/data/lighting_presets.json')).json();
  const presets = Object.fromEntries(Object.entries(allP.presets).map(([k, v]) => [k, { ...v, name: k }]));
  const TL = route.animatic.timeline;
  api.duration = route.animatic.duration;
  api.timeline = TL;

  // ---------------------------------------------------------------- loaders + environment
  const ktx2 = new KTX2Loader().setTranscoderPath('/basis/').detectSupport(renderer);
  const loader = new GLTFLoader().setKTX2Loader(ktx2).setMeshoptDecoder(MeshoptDecoder);
  const load = (p) => loader.loadAsync(A + p);
  const pmrem = new THREE.PMREMGenerator(renderer);
  const hdrLoader = new HDRLoader();
  const envTex = {};
  for (const [k, p] of Object.entries(presets)) {
    const hdr = await hdrLoader.loadAsync(`${A}environment/hdri/${p.hdri_file}`);
    hdr.mapping = THREE.EquirectangularReflectionMapping;
    envTex[k] = pmrem.fromEquirectangular(hdr).texture;
  }
  scene.environmentRotation.set(0, allP.three_env_rotation_y, 0);
  scene.fog = new THREE.FogExp2(0xffffff, 0.0003);
  const sun = new THREE.DirectionalLight(0xffffff, 1.5); scene.add(sun);
  const [normalMap, foamMap] = await Promise.all([ktx2.loadAsync(`${A}environment/textures/T_ENV_Water_N.ktx2`), ktx2.loadAsync(`${A}environment/textures/T_ENV_Foam_MASK.ktx2`)]);
  const waves = prepareWaves(WAVE_SETS.sea);
  const sky = createSky(presets.day, { fogColor: new THREE.Color(presets.day.sky.horizon) });
  const ocean = createOcean({ waves, preset: presets.day, normalMap, foamMap });
  ocean.mesh.material.side = THREE.DoubleSide;                // seen from below during the Fishman dive
  scene.add(sky.mesh, ocean.mesh);
  const cloudG = await load('environment/env_clouds.glb');
  const cv = cloudVariantsFromGLTF(cloudG), cm = cloudMaterial(presets.day);
  const clouds = scatterClouds(cv, cm, { count: 420, area: 40000 });               // thin layer along the whole route
  const cloudsStart = scatterClouds(cv, cm, { count: 260, area: 7000, alt: [260, 560], seed: 21 });  // dense deck over the opening (sky descent)
  scene.add(clouds.group, cloudsStart.group);
  const rt = await createRuntime(ktx2, presets.day);

  // ---------------------------------------------------------------- islands (near + far) with resolved spawns
  const [trees, coral] = await Promise.all([load('environment/env_trees.glb'), load('environment/env_coral.glb')]);
  await rt.apply(coral.scene);                                 // kelp sway on the kit material before instancing
  const RADIUS = { marineford: 300, skypiea: 520, fishman: 300, wano: 320, elbaf: 1500 };
  const islands = {};
  for (const [k, I] of Object.entries(route.islands)) {
    const root = new THREE.Group(); root.name = `WORLD_${k}`;
    root.position.set(...I.position); root.rotation.y = I.rotation_y;
    const [near, far] = await Promise.all([load(I.glb), load(I.glb_far)]);
    await rt.apply(near.scene); await rt.apply(far.scene);
    const sp = resolveSpawns(near.scene, [trees.scene, coral.scene]);
    near.scene.add(sp.group);
    root.add(near.scene, far.scene);
    scene.add(root);
    islands[k] = { root, near: near.scene, far: far.scene, I, radius: RADIUS[k], spawns: sp.count, missing: sp.missing };
  }

  // ---------------------------------------------------------------- ship (+ bubble coat)
  const shipG = await load('ship/shp_sunny.glb');
  const SS = route.ship?.scale ?? 1;                           // world display scale of the Sunny (asset stays at real size)
  const ship = new THREE.Group(); ship.name = 'SHIP'; ship.add(shipG.scene); ship.scale.setScalar(SS); scene.add(ship);
  const shipMixer = new THREE.AnimationMixer(shipG.scene);
  const idleSails = shipG.animations.filter((c) => /_Idle$/.test(c.name)).map((c) => shipMixer.clipAction(c));
  idleSails.forEach((a) => a.play());
  const bubG = await load('ship/shp_sunny_bubble.glb');
  await rt.apply(bubG.scene);
  // the coat gets its own, more visible film (the shared dome setting is nearly invisible face-on) and 12 % extra
  // clearance around the rigging/figurehead
  const { bubbleMaterial } = await import('./env/bubble.js');
  const coatMat = bubbleMaterial(presets.underwater, { base: 0.16, film: 1.25 });
  bubG.scene.traverse((o) => { if (o.isMesh) { o.material = coatMat; o.renderOrder = 6; } });
  bubG.scene.scale.setScalar(1.12); bubG.scene.position.y = -1.2;
  ship.add(bubG.scene); bubG.scene.visible = false;
  const bubMixer = new THREE.AnimationMixer(bubG.scene);
  const bubForm = bubMixer.clipAction(bubG.animations.find((c) => c.name === 'SHP_Bubble_Form'));
  bubForm.setLoop(THREE.LoopOnce); bubForm.clampWhenFinished = true; bubForm.play();

  // ---------------------------------------------------------------- parchments (one per island)
  const prmG = await load('parchment/prm_parchment.glb');
  const parch = {};
  for (const [k, I] of Object.entries(route.islands)) {
    const root = SkeletonUtils.clone(prmG.scene);
    const [title, sub] = TOPICS[k];
    await rt.apply(root, { slide: (ctx, w, h) => drawIslandSlide(ctx, w, h, title, sub) });
    const prmNode = root.getObjectByName('PRM_Parchment');       // extras live on the PRM_Parchment node, not the scene root
    const hide = I.parchment.mode === 'hanging' ? JSON.parse(prmNode?.userData.rp_modes || '{}').hanging || [] : [];
    root.traverse((o) => {
      if (o.name === 'PRM_Parchment_Dock') o.visible = I.parchment.show_dock;
      if (hide.includes(o.name)) o.visible = false;           // hanging on the island's main structure: no easel
      if (o.isMesh && o.material?.name === 'M_PRM_Accent') { o.material = o.material.clone(); o.material.color.set(I.parchment.accent); }
    });
    root.position.set(...I.parchment.position); root.rotation.y = I.parchment.rotation_y; root.scale.setScalar(I.parchment.scale || 1);
    scene.add(root);
    const mixer = new THREE.AnimationMixer(root);
    const unroll = mixer.clipAction(prmG.animations.find((c) => c.name === 'PRM_Unroll'));
    const flutter = mixer.clipAction(prmG.animations.find((c) => c.name === 'PRM_Idle_Flutter'));
    const arrival = TL.find((e) => e.name === `arrival_${k}`);
    parch[k] = { root, mixer, unroll, flutter, t0: arrival.t0, dUn: unroll.getClip().duration, dFl: flutter.getClip().duration };
  }

  // ---------------------------------------------------------------- moons (sky dome, Elbaf leg)
  const moonG = await load('environment/env_moons.glb');
  await rt.apply(moonG.scene);
  scene.add(moonG.scene);

  // ---------------------------------------------------------------- baked cameras
  const camG = await load('cameras/cameras.glb');
  scene.add(camG.scene);
  const camMixer = new THREE.AnimationMixer(camG.scene);
  const camByName = {};
  camG.scene.traverse((o) => { if (o.isCamera) { const n = /CAM_\d\d_[A-Za-z]+(_\d)?/.exec(o.name) || /CAM_\d\d_[A-Za-z]+(_\d)?/.exec(o.parent?.name || ''); if (n) camByName[n[0]] = o; } });
  const clipByName = Object.fromEntries(camG.animations.map((c) => [c.name, c]));
  const shipAnchor = camG.scene.getObjectByName('CAM_03_ShipAnchor');

  // ---------------------------------------------------------------- route + ship schedule
  const S = route.route.samples;
  const v = (a) => new THREE.Vector3(...a);
  function routeAt(s) {
    const i = Math.min(S.length - 2, Math.max(0, Math.floor(s / route.route.step)));
    const f = clamp01((s - S[i].s) / (S[i + 1].s - S[i].s));
    return { p: v(S[i].p).lerp(v(S[i + 1].p), f), t: v(S[i].t).lerp(v(S[i + 1].t), f).normalize() };
  }
  const dive = route.fishman_dive.points.map(v);
  function catmull(pts, u) {
    const n = pts.length - 1, x = u * n, i = Math.min(Math.floor(x), n - 1), f = x - i;
    const p0 = i > 0 ? pts[i - 1] : pts[0].clone().multiplyScalar(2).sub(pts[1]);
    const p1 = pts[i], p2 = pts[i + 1];
    const p3 = i + 2 <= n ? pts[i + 2] : pts[n].clone().multiplyScalar(2).sub(pts[n - 1]);
    const r = new THREE.Vector3();
    for (const c of ['x', 'y', 'z']) r[c] = 0.5 * ((2 * p1[c]) + (-p0[c] + p2[c]) * f + (2 * p0[c] - 5 * p1[c] + 4 * p2[c] - p3[c]) * f * f + (-p0[c] + 3 * p1[c] - 3 * p2[c] + p3[c]) * f ** 3);
    return r;
  }
  function shipState(e, tl) {
    const sh = e.ship, u = (easeFns[sh.ease || 'linear'])(clamp01(tl / e.dur));
    if (sh.mode === 'route') { const r = routeAt(sh.s0 + (sh.s1 - sh.s0) * u); return { p: r.p, yaw: Math.atan2(-r.t.x, -r.t.z), surface: true }; }
    if (sh.mode === 'dive') return { p: catmull(sh.reverse ? [...dive].reverse() : dive, u), yaw: route.islands.fishman.rotation_y, surface: false };
    return { p: v(sh.pos), yaw: sh.yaw, surface: sh.pos[1] > -1 };
  }
  const entryAt = (t) => { let i = TL.length - 1; while (i > 0 && TL[i].t0 > t) i--; return i; };

  // ---------------------------------------------------------------- preset blending
  const C = (h) => new THREE.Color(h);
  function presetState(name, fogDensity) {
    const p = presets[name];
    return { name, exposure: p.exposure, env: p.env_strength, sunI: p.sun_intensity_three, sunC: C(p.sun_color), sunD: v(p.sun_dir_three).normalize(),
      fogC: C(p.sky.horizon).lerp(C(p.fog.color), 0.5), fogD: fogDensity ?? p.fog.density,
      zen: C(p.sky.zenith), hor: C(p.sky.horizon), deep: C(p.ocean.deep), shal: C(p.ocean.shallow), foam: C(p.ocean.foam) };
  }
  function mix(a, b, w) {
    const o = { name: w < 0.5 ? a.name : b.name };
    for (const k of Object.keys(a)) {
      if (k === 'name') continue;
      o[k] = a[k].isColor ? a[k].clone().lerp(b[k], w) : a[k].isVector3 ? a[k].clone().lerp(b[k], w).normalize() : a[k] + (b[k] - a[k]) * w;
    }
    return o;
  }
  function applyPreset(P, underwater) {
    renderer.toneMappingExposure = P.exposure;
    scene.environment = envTex[P.name]; scene.environmentIntensity = P.env;
    scene.fog.color.copy(P.fogC); scene.fog.density = P.fogD;
    sun.color.copy(P.sunC); sun.intensity = P.sunI; sun.position.copy(P.sunD).multiplyScalar(1000);
    const su = sky.uniforms;
    su.uZenith.value.copy(P.zen); su.uHorizon.value.copy(P.hor); su.uGround.value.copy(P.fogC);
    su.uSunDir.value.copy(P.sunD); su.uSunColor.value.copy(P.sunC); su.uSunSize.value = underwater ? 0 : 0.9995;
    const ou = ocean.uniforms;
    ou.uDeep.value.copy(P.deep); ou.uShallow.value.copy(P.shal); ou.uFoamColor.value.copy(P.foam);
    ou.uSunDir.value.copy(P.sunD); ou.uSunColor.value.copy(P.sunC);
    renderer.setClearColor(P.fogC);
  }
  function presetAt(t, i) {
    const e = TL[i], prev = TL[Math.max(0, i - 1)];
    const isl = e.island ? route.islands[e.island] : null;
    const cur = presetState(e.preset, e.preset === 'underwater' ? isl?.fog_density : undefined);
    if (prev.preset === e.preset || i === 0) return cur;
    const pv = presetState(prev.preset, prev.preset === 'underwater' ? route.islands.fishman.fog_density : undefined);
    return mix(pv, cur, easeFns.smooth(clamp01((t - e.t0) / Math.min(e.dur, 4))));
  }

  // ---------------------------------------------------------------- per-frame evaluation
  const tmpQ = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0);
  function evaluate(t) {
    t = Math.min(Math.max(t, 0), api.duration - 1e-3);
    const i = entryAt(t), e = TL[i], tl = t - e.t0;
    // ship
    const st = shipState(e, tl);
    ship.position.copy(st.p); ship.rotation.set(0, st.yaw, 0);
    if (st.surface) {
      const h = (x, z) => sampleOcean(waves, x, z, t).height;
      const fwd = new THREE.Vector3(-Math.sin(st.yaw), 0, -Math.cos(st.yaw)), right = new THREE.Vector3(fwd.z * -1, 0, fwd.x);
      const c = h(st.p.x, st.p.z);
      const L2 = 11 * SS, B2 = 6 * SS;                          // hull sample points scale with the ship
      const bow = h(st.p.x + fwd.x * L2, st.p.z + fwd.z * L2), stern = h(st.p.x - fwd.x * L2, st.p.z - fwd.z * L2);
      const port = h(st.p.x - right.x * B2, st.p.z - right.z * B2), stbd = h(st.p.x + right.x * B2, st.p.z + right.z * B2);
      ship.position.y = st.p.y + c;
      ship.rotateX(Math.atan2(bow - stern, 2 * L2) * 0.8); ship.rotateZ(Math.atan2(port - stbd, 2 * B2) * 0.8);
    }
    shipMixer.setTime(t);
    const dE = TL.find((x) => x.name === 'fishman_dive'), rE = TL.find((x) => x.name === 'fishman_resurface');
    const bubOn = t >= dE.t0 && t < rE.t0 + rE.dur;
    bubG.scene.visible = bubOn;
    // a LoopOnce + clampWhenFinished action is PAUSED once it finishes, and mixer.setTime() then never advances it again
    // (the coat stayed at scale 0) → drive the action time explicitly every frame
    if (bubOn) { bubForm.enabled = true; bubForm.paused = false; bubForm.time = Math.min(t - dE.t0, bubForm.getClip().duration); bubMixer.update(0); }
    ship.updateMatrixWorld(true);
    // camera
    let fovSet = false;
    camMixer.stopAllAction();
    if (e.cam.startsWith('CAM_')) {
      const a = camMixer.clipAction(clipByName[e.cam]); a.play(); a.time = Math.min(tl, clipByName[e.cam].duration);
      if (e.cam === 'CAM_03_ShipReveal') { shipAnchor.position.copy(ship.position); shipAnchor.quaternion.copy(ship.quaternion); }   // offsets already baked at ship scale
      camMixer.update(0);
      const c = camByName[e.cam]; camG.scene.updateMatrixWorld(true);
      c.getWorldPosition(camera.position); c.getWorldQuaternion(camera.quaternion);
      camera.fov = c.fov; fovSet = true;
    } else if (e.cam === 'present') {
      const P = route.islands[e.island].parchment;
      camera.position.copy(v(P.present_camera)); camera.lookAt(v(P.slide_center));
      camera.fov = camByName[`CAM_07_IslandArrival_${route.islands[e.island].order}`].fov; fovSet = true;
    } else {                                                    // runtime follow cam (deterministic: no damping)
      const fp = route.follow_presets.high_34;
      const off = v(fp.offset).applyAxisAngle(up, st.yaw);
      camera.position.copy(ship.position).add(off);
      const look = ship.position.clone().add(new THREE.Vector3(-Math.sin(st.yaw), 0, -Math.cos(st.yaw)).multiplyScalar(fp.look_ahead)).add(new THREE.Vector3(0, 6, 0));
      if (!st.surface) camera.position.y = Math.min(camera.position.y, st.p.y + 20 * SS);
      camera.lookAt(look);
    }
    if (!fovSet) camera.fov = 40;
    camera.updateProjectionMatrix();
    // preset + underwater
    const under = camera.position.y < 0;
    let P = presetAt(t, i);
    if (under) P = presetState('underwater', route.islands.fishman.fog_density);
    else if (P.name === 'underwater') P = presetState('day');
    applyPreset(P, under);
    sky.mesh.visible = !under;
    clouds.group.visible = !under; cloudsStart.group.visible = !under;
    moonG.scene.visible = !under && e.preset === 'twilight';
    moonG.scene.position.copy(camera.position);
    // islands: near/far by distance; Fishman only when the camera is below the surface
    for (const [k, I] of Object.entries(islands)) {
      const d = camera.position.distanceTo(I.root.position);
      const isNear = d < 900 + I.radius;
      I.near.visible = isNear; I.far.visible = !isNear;
      I.root.visible = d < 7000 + I.radius;                    // fully fogged beyond ~7 km (exp2 ≥ 0.0003) → free to skip
      if (k === 'fishman') { I.root.visible = camera.position.y < 4; }
    }
    // parchments: rolled until arrival, unroll, then idle flutter
    for (const pc of Object.values(parch)) {
      pc.mixer.stopAllAction();
      const tp = t - pc.t0;
      if (tp < pc.dUn) { pc.unroll.play(); pc.unroll.time = Math.max(0, tp); }
      else { pc.flutter.play(); pc.flutter.time = (tp - pc.dUn) % pc.dFl; }
      pc.mixer.update(0);
    }
    // environment animation
    rt.update(t); coatMat.uniforms.uTime.value = t; ocean.update(t, camera); sky.update(camera); clouds.update(camera, true); cloudsStart.update(camera, true);
    if (st.surface) ocean.setFoamSources([{ x: ship.position.x, z: ship.position.z, r: 9 * SS, s: 1 }]); else ocean.setFoamSources([]);
    const isl = e.island ? `P${route.islands[e.island].order} ${e.island[0].toUpperCase()}${e.island.slice(1)}` : 'Opening';
    const mm = Math.floor(t / 60), ss = (t % 60).toFixed(1).padStart(4, '0');
    label.innerHTML = `<b>${isl}</b> · ${e.name} · ${e.cam} · ${mm}:${ss}`;
    api.current = { t, entry: e.name, cam: e.cam, underwater: under };
  }

  api.debug = { THREE, ship, bubble: bubG.scene, bubForm, scene, camera };
  api.renderAt = (t) => { evaluate(t); renderer.render(scene, camera); return api.current; };
  // Stage 7 performance probe: real GPU cost of one frame at time t (forced sync via a 1-px readback).
  api.perf = (t, n = 30) => {
    evaluate(t); renderer.render(scene, camera);
    const gl = renderer.getContext(), px = new Uint8Array(4);
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
    const t0 = performance.now();
    for (let i = 0; i < n; i++) { evaluate(t + i / 60); renderer.render(scene, camera); }
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
    const ms = (performance.now() - t0) / n;
    const r = renderer.info;
    return { t, entry: api.current.entry, cam: api.current.cam, ms: +ms.toFixed(2), calls: r.render.calls, triangles: r.render.triangles,
      geometries: r.memory.geometries, textures: r.memory.textures, programs: r.programs?.length ?? null,
      heapMB: performance.memory ? +(performance.memory.usedJSHeapSize / 1e6).toFixed(1) : null };
  };
  api.info = { islands: Object.fromEntries(Object.entries(islands).map(([k, I]) => [k, { spawns: I.spawns, missing: I.missing }])),
    cameras: Object.keys(camByName).length, clips: camG.animations.length, duration: api.duration };

  // ---------------------------------------------------------------- playback
  let t = params.has('t') ? +params.get('t') : 0, playing = !params.has('t'), last = performance.now();
  addEventListener('keydown', (ev) => {
    if (ev.code === 'Space') playing = !playing;
    if (ev.code === 'ArrowRight' || ev.code === 'ArrowLeft') {
      const i = entryAt(t) + (ev.code === 'ArrowRight' ? 1 : -1);
      t = TL[Math.min(TL.length - 1, Math.max(0, i))].t0 + 0.01;
    }
  });
  function loop(now) {
    if (playing) t = (t + (now - last) / 1000) % api.duration;
    last = now;
    api.renderAt(t);
    requestAnimationFrame(loop);
  }
  if (params.get('capture') !== '1') requestAnimationFrame(loop); else api.renderAt(t);
  return api.info;
})().catch((e) => { errors.push(String(e.stack || e)); label.textContent = `error: ${e}`; throw e; });

function drawIslandSlide(ctx, w, h, title, sub) {
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = '#000'; ctx.strokeStyle = '#000';
  ctx.font = `bold ${h * 0.07}px Georgia, serif`;
  ctx.fillText(title, w * 0.06, h * 0.14, w * 0.88);
  ctx.lineWidth = h * 0.005;
  ctx.beginPath(); ctx.moveTo(w * 0.06, h * 0.18); ctx.lineTo(w * 0.94, h * 0.18); ctx.stroke();
  ctx.font = `${h * 0.05}px Georgia, serif`;
  ctx.fillText(sub, w * 0.06, h * 0.3, w * 0.88);
  ctx.lineWidth = h * 0.004;
  for (let j = 0; j < 4; j++) {
    ctx.beginPath(); ctx.moveTo(w * 0.1, h * (0.42 + j * 0.12)); ctx.lineTo(w * 0.1 + h * 0.025, h * (0.42 + j * 0.12)); ctx.stroke();
    ctx.font = `${h * 0.042}px Georgia, serif`;
    ctx.fillText(['Motivation', 'Design', 'Security & cost', 'Takeaway'][j], w * 0.14, h * (0.435 + j * 0.12));
  }
}
