// The 3D world: every completed asset placed from assets/data/route.json, plus the shot machinery.
// Ported from the approved Stage 6 sequencer (tools/viewer/animatic.js) — same loaders, presets, ship buoyancy, bubble
// coat, near/far islands, spawns, scrolls, moons and baked-camera evaluation — but driven by REAL time through
// "controllers" so the website can stop, wait for the presenter and continue.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import * as SkeletonUtils from 'three/addons/utils/SkeletonUtils.js';
import { WAVE_SETS, prepareWaves, sampleOcean } from '@env/waves.js';
import { createOcean } from '@env/ocean.js';
import { createSky } from '@env/sky.js';
import { cloudMaterial, scatterClouds, cloudVariantsFromGLTF } from '@env/clouds.js';
import { createRuntime, resolveSpawns } from '@env/runtime.js';
import { bubbleMaterial } from '@env/bubble.js';
import { createFish } from '@env/fish.js';
import { clamp01, ease, SPEED, SLOWMO } from '../core/time.js';

const A = '/assets/exports/web/';
const RADIUS = { marineford: 300, skypiea: 520, fishman: 300, wano: 320, elbaf: 1500 };
const up = new THREE.Vector3(0, 1, 0);
const v = (a) => new THREE.Vector3(...a);

export function createWorld(renderer) {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, innerWidth / innerHeight, 0.8, 60000);
  const W = { scene, camera, ready: false };
  const tickers = new Set();
  W.ticker = (fn) => { tickers.add(fn); return () => tickers.delete(fn); };

  W.load = async ({ onProgress = () => {}, contentUniforms }) => {
    let done = 0; const TOTAL = 27;
    const step = (what) => { done++; onProgress(Math.min(1, done / TOTAL), what); };
    const route = await (await fetch('/assets/data/route.json')).json();
    const allP = await (await fetch('/assets/data/lighting_presets.json')).json();
    const presets = Object.fromEntries(Object.entries(allP.presets).map(([k, p]) => [k, { ...p, name: k }]));
    W.route = route; W.presets = presets;
    const TL = route.animatic.timeline;
    W.entry = (name) => { const e = TL.find((x) => x.name === name); if (!e) throw new Error(`no timeline entry ${name}`); return e; };
    step('route');

    const ktx2 = new KTX2Loader().setTranscoderPath('/basis/').detectSupport(renderer);
    const loader = new GLTFLoader().setKTX2Loader(ktx2).setMeshoptDecoder(MeshoptDecoder);
    const load = async (p) => { const g = await loader.loadAsync(A + p); step(p); return g; };

    // ---- lighting environments (one PMREM per preset)
    const pmrem = new THREE.PMREMGenerator(renderer);
    const hdrLoader = new HDRLoader();
    const envTex = {};
    await Promise.all(Object.entries(presets).map(async ([k, p]) => {
      const hdr = await hdrLoader.loadAsync(`${A}environment/hdri/${p.hdri_file}`);
      hdr.mapping = THREE.EquirectangularReflectionMapping;
      envTex[k] = pmrem.fromEquirectangular(hdr).texture; hdr.dispose(); step(`hdri ${k}`);
    }));
    pmrem.dispose();
    scene.environmentRotation.set(0, allP.three_env_rotation_y, 0);
    scene.fog = new THREE.FogExp2(0xffffff, 0.0003);
    const sun = new THREE.DirectionalLight(0xffffff, 1.5); scene.add(sun);

    // ---- ocean, sky, clouds
    const [normalMap, foamMap] = await Promise.all([ktx2.loadAsync(`${A}environment/textures/T_ENV_Water_N.ktx2`), ktx2.loadAsync(`${A}environment/textures/T_ENV_Foam_MASK.ktx2`)]);
    step('ocean textures');
    const waves = prepareWaves(WAVE_SETS.sea);
    const sky = createSky(presets.day, { fogColor: new THREE.Color(presets.day.sky.horizon) });
    const ocean = createOcean({ waves, preset: presets.day, normalMap, foamMap });
    ocean.mesh.material.side = THREE.DoubleSide;               // seen from below during the Fishman dive
    scene.add(sky.mesh, ocean.mesh);
    const cloudG = await load('environment/env_clouds.glb');
    const cv = cloudVariantsFromGLTF(cloudG), cm = cloudMaterial(presets.day);
    const clouds = scatterClouds(cv, cm, { count: 420, area: 40000 });
    const cloudsStart = scatterClouds(cv, cm, { count: 260, area: 7000, alt: [260, 560], seed: 21 });
    scene.add(clouds.group, cloudsStart.group);
    const rt = await createRuntime(ktx2, presets.day);

    // ---- islands (near + far) with resolved tree/coral spawns
    const [trees, coral] = await Promise.all([load('environment/env_trees.glb'), load('environment/env_coral.glb')]);
    await rt.apply(coral.scene);
    const islands = {};
    const seaLife = [];                                        // animated fish/mantas/sharks/bubbles (rp_fx spawns)
    await Promise.all(Object.entries(route.islands).map(async ([k, I]) => {
      const [near, far] = await Promise.all([load(I.glb), load(I.glb_far)]);
      await rt.apply(near.scene); await rt.apply(far.scene);
      const sp = resolveSpawns(near.scene, [trees.scene, coral.scene]);
      near.scene.add(sp.group);
      const fish = createFish(near.scene);
      if (fish) near.scene.add(fish.group);
      const root = new THREE.Group(); root.name = `WORLD_${k}`;
      root.position.set(...I.position); root.rotation.y = I.rotation_y;
      root.add(near.scene, far.scene); scene.add(root);
      islands[k] = { root, near: near.scene, far: far.scene, I, radius: RADIUS[k], spawns: sp.count, fish: fish?.count ?? 0 };
      if (fish) seaLife.push({ fish, I: islands[k] });
    }));
    W.islands = islands;

    // ---- ship + bubble coat
    const shipG = await load('ship/shp_sunny.glb');
    const SS = route.ship?.scale ?? 1;
    const ship = new THREE.Group(); ship.name = 'SHIP'; ship.add(shipG.scene); ship.scale.setScalar(SS); scene.add(ship);
    const shipMixer = new THREE.AnimationMixer(shipG.scene);
    shipG.animations.filter((c) => /_Idle$/.test(c.name)).forEach((c) => shipMixer.clipAction(c).play());
    const bubG = await load('ship/shp_sunny_bubble.glb');
    const coatMat = bubbleMaterial(presets.underwater, { base: 0.16, film: 1.25 });
    bubG.scene.traverse((o) => { if (o.isMesh) { o.material = coatMat; o.renderOrder = 6; } });
    bubG.scene.scale.setScalar(1.12); bubG.scene.position.y = -1.2; bubG.scene.visible = false;
    ship.add(bubG.scene);
    const bubMixer = new THREE.AnimationMixer(bubG.scene);
    const bubForm = bubMixer.clipAction(bubG.animations.find((c) => c.name === 'SHP_Bubble_Form'));
    bubForm.setLoop(THREE.LoopOnce); bubForm.clampWhenFinished = true; bubForm.play();
    W.ship = ship; W.SS = SS;

    // ---- scrolls (one per island, hanging on its main structure; all share ONE slide-content uniform set)
    const prmG = await load('parchment/prm_parchment.glb');
    // PRM_Idle_Flutter's FIRST sample (t = 0.033 s) holds the ROLLED pose (export sampled frame 1 with the stashed unroll
    // strip active) and the clip starts at 0.033, not 0 → every loop wrap flashed the rolled-up scroll for one frame.
    // Drop that frame: frames 2…121 form a seamless loop (frame 2 ≡ frame 121).
    const rawFl = prmG.animations.find((c) => c.name === 'PRM_Idle_Flutter');
    const flutterClip = THREE.AnimationUtils.subclip(rawFl, 'PRM_Idle_Flutter', 2, 122, 30);
    const parch = {};
    for (const [k, I] of Object.entries(route.islands)) {
      const root = SkeletonUtils.clone(prmG.scene);
      await rt.apply(root, { parchmentUniforms: contentUniforms });
      const prmNode = root.getObjectByName('PRM_Parchment');
      const hide = I.parchment.mode === 'hanging' ? JSON.parse(prmNode?.userData.rp_modes || '{}').hanging || [] : [];
      root.traverse((o) => {
        if (o.name === 'PRM_Parchment_Dock') o.visible = I.parchment.show_dock;
        if (hide.includes(o.name)) o.visible = false;
        if (o.isMesh && o.material?.name === 'M_PRM_Accent') { o.material = o.material.clone(); o.material.color.set(I.parchment.accent); }
      });
      root.position.set(...I.parchment.position); root.rotation.y = I.parchment.rotation_y; root.scale.setScalar(I.parchment.scale || 1);
      scene.add(root);
      const mixer = new THREE.AnimationMixer(root);
      const unroll = mixer.clipAction(prmG.animations.find((c) => c.name === 'PRM_Unroll'));
      const flutter = mixer.clipAction(flutterClip);
      parch[k] = { root, mixer, unroll, flutter, mode: 'rolled', t: 0, dUn: unroll.getClip().duration, dFl: flutter.getClip().duration, resolve: null };
    }
    W.parch = parch;

    // ---- moons (sky dome) + baked cameras
    const moonG = await load('environment/env_moons.glb');
    await rt.apply(moonG.scene); scene.add(moonG.scene);
    const camG = await load('cameras/cameras.glb');
    scene.add(camG.scene);
    const camMixer = new THREE.AnimationMixer(camG.scene);
    const camByName = {};
    camG.scene.traverse((o) => { if (o.isCamera) { const n = /CAM_\d\d_[A-Za-z]+(_\d)?/.exec(o.name) || /CAM_\d\d_[A-Za-z]+(_\d)?/.exec(o.parent?.name || ''); if (n) camByName[n[0]] = o; } });
    const clipByName = Object.fromEntries(camG.animations.map((c) => [c.name, c]));
    const shipAnchor = camG.scene.getObjectByName('CAM_03_ShipAnchor');

    // ---- route + ship schedule (identical maths to the animatic)
    const RS = route.route.samples;
    function routeAt(s) {
      const i = Math.min(RS.length - 2, Math.max(0, Math.floor(s / route.route.step)));
      const f = clamp01((s - RS[i].s) / (RS[i + 1].s - RS[i].s));
      return { p: v(RS[i].p).lerp(v(RS[i + 1].p), f), t: v(RS[i].t).lerp(v(RS[i + 1].t), f).normalize() };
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
      const sh = e.ship, u = (ease[sh.ease || 'linear'])(clamp01(tl / e.dur));
      if (sh.mode === 'route') { const r = routeAt(sh.s0 + (sh.s1 - sh.s0) * u); return { p: r.p, yaw: Math.atan2(-r.t.x, -r.t.z), surface: true }; }
      if (sh.mode === 'dive') return { p: catmull(sh.reverse ? [...dive].reverse() : dive, u), yaw: route.islands.fishman.rotation_y, surface: false };
      return { p: v(sh.pos), yaw: sh.yaw, surface: sh.pos[1] > -1 };
    }
    W.shipStateOf = shipState;

    // ---- presets (smooth crossfade between any two; underwater forced below the surface)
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
      scene.fog.color.copy(P.fogC); scene.fog.density = P.fogD * W.fx.fogScale;
      sun.color.copy(P.sunC); sun.intensity = P.sunI; sun.position.copy(P.sunD).multiplyScalar(1000);
      const su = sky.uniforms;
      su.uZenith.value.copy(P.zen); su.uHorizon.value.copy(P.hor); su.uGround.value.copy(P.fogC);
      su.uSunDir.value.copy(P.sunD); su.uSunColor.value.copy(P.sunC); su.uSunSize.value = underwater ? 0 : 0.9995;
      const ou = ocean.uniforms;
      ou.uDeep.value.copy(P.deep); ou.uShallow.value.copy(P.shal); ou.uFoamColor.value.copy(P.foam);
      ou.uSunDir.value.copy(P.sunD); ou.uSunColor.value.copy(P.sunC);
      renderer.setClearColor(P.fogC);
    }
    let presetFrom = presetState('day'), presetTo = presetFrom, presetT = 1, presetDur = 1;
    W.setPreset = (name, dur = 3, fogDensity) => {
      const fd = fogDensity ?? (name === 'underwater' ? route.islands.fishman.fog_density : undefined);
      if (presetTo.name === name && presetTo.fogD === presetState(name, fd).fogD) return;
      presetFrom = mix(presetFrom, presetTo, ease.smooth(clamp01(presetT / presetDur)));
      presetTo = presetState(name, fd); presetT = 0; presetDur = Math.max(dur, 0.001);
    };
    W.fx = { fogScale: 1, cullDist: 7000, forceFar: false };       // overrides for the route-reveal shot

    // ---- controllers: ONE active camera/ship driver at a time ------------------------------------------------
    // A controller is { update(dt) → { ship?: {p,yaw,surface}, cam: {pos, quat?|look?, fov} } , done?: bool }.
    let ctrl = null, ctrlResolve = null;
    let shipHold = { ...shipState(W.entry('sky_descent'), 0) };
    W.shipHold = () => shipHold;
    const camPose = { pos: new THREE.Vector3(), quat: new THREE.Quaternion(), fov: 40 };
    W.camPose = () => ({ pos: camPose.pos.clone(), quat: camPose.quat.clone(), fov: camPose.fov });

    function bakedCam(name, tl) {
      camMixer.stopAllAction();
      const clip = clipByName[name];
      const a = camMixer.clipAction(clip); a.play(); a.time = Math.min(tl, clip.duration);
      if (name === 'CAM_03_ShipReveal') { shipAnchor.position.copy(ship.position); shipAnchor.quaternion.copy(ship.quaternion); }
      camMixer.update(0); camG.scene.updateMatrixWorld(true);
      const c = camByName[name];
      return { pos: c.getWorldPosition(new THREE.Vector3()), quat: c.getWorldQuaternion(new THREE.Quaternion()), fov: c.fov };
    }
    W.bakedCam = bakedCam;
    W.cameraFov = (name) => camByName[name]?.fov ?? 40;

    function followCam(st) {
      const fp = route.follow_presets.high_34;
      const pos = ship.position.clone().add(v(fp.offset).applyAxisAngle(up, st.yaw));
      if (!st.surface) pos.y = Math.min(pos.y, st.p.y + 20 * SS);
      const look = ship.position.clone().add(new THREE.Vector3(-Math.sin(st.yaw), 0, -Math.cos(st.yaw)).multiplyScalar(fp.look_ahead)).add(new THREE.Vector3(0, 6, 0));
      return { pos, look, fov: 40 };
    }
    W.followCam = () => followCam(shipHold);

    /** Play one approved timeline entry from route.json (baked clip / follow / present) in real time. */
    W.playEntry = (name) => {
      const e = W.entry(name);
      if (e.preset) W.setPreset(e.preset, Math.min(e.dur, 4));
      for (const ev of e.events || []) if (ev.do === 'ship_bubble_form') W.bubble(true, true);
      if (name === 'fishman_resurface') W.bubble(true, false);
      let tl = 0;
      return W.run({
        update(dt) {
          tl += dt;
          const st = shipState(e, Math.min(tl, e.dur));
          const sh = { ship: st };
          W._placeShip(st);
          let cam;
          if (e.cam.startsWith('CAM_')) cam = bakedCam(e.cam, tl);
          else if (e.cam === 'present') {
            const P = route.islands[e.island].parchment;
            cam = { pos: v(P.present_camera), look: v(P.slide_center), fov: W.cameraFov(`CAM_07_IslandArrival_${route.islands[e.island].order}`) };
          } else cam = followCam(st);
          if (tl >= e.dur) { this.done = true; if (name === 'fishman_resurface') W.bubble(false); }
          return { ...sh, cam };
        },
      });
    };

    /** Play part of an approved entry: [from, to) seconds of its clip (to = null → to the end). */
    W.playEntryRange = (name, from, to) => {
      const e = W.entry(name), end = to ?? e.dur;
      let tl = from;
      return W.run({
        update(dt) {
          tl = Math.min(tl + dt, end);
          const st = shipState(e, tl); W._placeShip(st);
          const cam = e.cam.startsWith('CAM_') ? bakedCam(e.cam, tl) : followCam(st);
          if (tl >= end) this.done = true;
          return { ship: st, cam };
        },
      });
    };

    /** Run a custom shot: { dur, cam(u, dt) → {pos, look|quat, fov}, ship?(u) → state }. */
    W.playCustom = ({ dur, cam, ship: shipFn }) => {
      let t = 0;
      return W.run({
        update(dt) {
          t += dt; const u = clamp01(t / dur);
          const st = shipFn ? shipFn(u) : shipHold;
          W._placeShip(st);
          if (t >= dur) this.done = true;
          return { ship: st, cam: cam(u, dt) };
        },
      });
    };

    /** Hold: ship bobs at its last pose, camera keeps a pose (or follows a function) until another shot starts. */
    W.hold = (camFn) => { ctrl = { hold: true, update() { W._placeShip(shipHold); return { ship: shipHold, cam: camFn ? camFn() : null }; } }; ctrlResolve = null; };

    W.run = (c) => new Promise((resolve) => {
      if (ctrlResolve) ctrlResolve('interrupted');
      ctrl = c; ctrlResolve = resolve;
    });

    let shipT = 0;
    W._placeShip = (st) => {
      shipHold = st;
      ship.position.copy(st.p); ship.rotation.set(0, st.yaw, 0);
      if (st.surface) {                                        // buoyancy: the subtle rocking on the live waves
        const h = (x, z) => sampleOcean(waves, x, z, clock).height;
        const fwd = new THREE.Vector3(-Math.sin(st.yaw), 0, -Math.cos(st.yaw)), right = new THREE.Vector3(-fwd.z, 0, fwd.x);
        const L2 = 11 * SS, B2 = 6 * SS;
        const bow = h(st.p.x + fwd.x * L2, st.p.z + fwd.z * L2), stern = h(st.p.x - fwd.x * L2, st.p.z - fwd.z * L2);
        const port = h(st.p.x - right.x * B2, st.p.z - right.z * B2), stbd = h(st.p.x + right.x * B2, st.p.z + right.z * B2);
        ship.position.y = st.p.y + h(st.p.x, st.p.z);
        ship.rotateX(Math.atan2(bow - stern, 2 * L2) * 0.8); ship.rotateZ(Math.atan2(port - stbd, 2 * B2) * 0.8);
      }
      ship.updateMatrixWorld(true);
    };

    // ---- bubble coat
    let bubOn = false, bubT = 0;
    /** Teleport the ship to where it rests while island k is being presented (used by "previous island"). */
    W.placeShipAt = (k) => {
      const st = shipState(W.entry(`intro_${k}`), 0);
      W._placeShip(st);
      W.bubble(k === 'fishman');
      W.setPreset(st.surface ? route.islands[k].preset : 'underwater', 0.01);
    };
    W.bubble = (on, restart = false) => { bubOn = on; if (restart) bubT = 0; else if (on) bubT = Math.max(bubT, bubForm.getClip().duration); bubG.scene.visible = on; };

    // ---- scrolls
    W.openScroll = (k) => new Promise((resolve) => { const pc = parch[k]; pc.mode = 'opening'; pc.t = Math.max(0, pc.t); pc.resolve = resolve; });
    W.closeScroll = (k) => new Promise((resolve) => { const pc = parch[k]; pc.mode = 'closing'; pc.t = Math.min(pc.t, pc.dUn); pc.resolve = resolve; });

    // ---- per-frame update -------------------------------------------------------------------------------------
    let clock = 0;
    const lookTmp = new THREE.PerspectiveCamera();            // camera lookAt convention (−Z forward), same as glTF cameras
    W.update = (dtReal) => {
      const dt = dtReal * SPEED;
      clock += SLOWMO ? dt : dtReal;                       // waves/shaders slow down too in showcase capture
      for (const fn of [...tickers]) fn(dt);
      // active controller → ship + camera
      if (ctrl) {
        const out = ctrl.update(dt);
        if (out?.cam) {
          const c = out.cam;
          camPose.pos.copy(c.pos);
          if (c.quat) camPose.quat.copy(c.quat);
          else { lookTmp.position.copy(c.pos); lookTmp.lookAt(c.look); camPose.quat.copy(lookTmp.quaternion); }
          camPose.fov = c.fov ?? 40;
        }
        if (ctrl.done) { const r = ctrlResolve; ctrlResolve = null; W.hold(); r?.('done'); }
      }
      camera.position.copy(camPose.pos); camera.quaternion.copy(camPose.quat);
      if (camera.fov !== camPose.fov) { camera.fov = camPose.fov; camera.updateProjectionMatrix(); }
      shipMixer.update(SLOWMO ? dt : dtReal);
      if (bubOn) { bubT += dt; bubForm.enabled = true; bubForm.paused = false; bubForm.time = Math.min(bubT, bubForm.getClip().duration); bubMixer.update(0); }
      // presets + underwater
      presetT += dt;
      const under = camera.position.y < 0;
      let P = mix(presetFrom, presetTo, ease.smooth(clamp01(presetT / presetDur)));
      if (under) P = presetState('underwater', route.islands.fishman.fog_density);
      else if (P.name === 'underwater') P = presetState('day');
      applyPreset(P, under);
      sky.mesh.visible = !under; clouds.group.visible = !under; cloudsStart.group.visible = !under;
      moonG.scene.visible = !under && presetTo.name === 'twilight';
      moonG.scene.position.copy(camera.position);
      // islands: near/far, distance cull, Fishman only below the surface
      for (const [k, I] of Object.entries(islands)) {
        const d = camera.position.distanceTo(I.root.position);
        const isNear = !W.fx.forceFar && d < 900 + I.radius;
        I.near.visible = isNear; I.far.visible = !isNear;
        I.root.visible = d < W.fx.cullDist + I.radius;
        if (k === 'fishman') I.root.visible = camera.position.y < 4;
      }
      // scrolls: rolled / unrolling / open (flutter) / rolling up
      for (const pc of Object.values(parch)) {
        pc.mixer.stopAllAction();
        if (pc.mode === 'opening') { pc.t += dt; if (pc.t >= pc.dUn) { pc.mode = 'open'; pc.t = pc.dUn; pc.ft = 0; pc.resolve?.(); pc.resolve = null; } }
        else if (pc.mode === 'closing') { pc.t -= dt * 1.4; if (pc.t <= 0) { pc.mode = 'rolled'; pc.t = 0; pc.resolve?.(); pc.resolve = null; } }
        if (pc.mode === 'open') { pc.ft = (pc.ft || 0) + dt; pc.flutter.play(); pc.flutter.time = pc.ft % pc.dFl; }
        else { pc.unroll.play(); pc.unroll.time = Math.max(0, Math.min(pc.t, pc.dUn - 1e-3)); }
        pc.mixer.update(0);
      }
      // environment animation
      rt.update(clock); coatMat.uniforms.uTime.value = clock;
      for (const s of seaLife) if (s.I.root.visible && s.I.near.visible) s.fish.update(clock);   // only while seen
      ocean.update(clock, camera); sky.update(camera); clouds.update(camera); cloudsStart.update(camera);
      ocean.setFoamSources(shipHold.surface ? [{ x: ship.position.x, z: ship.position.z, r: 9 * SS, s: 1 }] : []);
    };

    W.render = () => renderer.render(scene, camera);
    W.info = () => ({ islands: Object.fromEntries(Object.entries(islands).map(([k, I]) => [k, { spawns: I.spawns, fish: I.fish }])),
      cameras: Object.keys(camByName).length, scrolls: Object.keys(parch).length, ship: !!ship });

    // initial pose: start of the approved sky descent
    const c0 = bakedCam('CAM_01_SkyDescent', 0);
    camPose.pos.copy(c0.pos); camPose.quat.copy(c0.quat); camPose.fov = c0.fov;
    W._placeShip(shipHold);
    W.ready = true;
    return W;
  };
  return W;
}
