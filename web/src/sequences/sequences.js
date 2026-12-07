// Cinematic sequences, all data-driven by presenter index → island key (src/config/presenters.js + route.json).
//   opening        approved CAM_01 SkyDescent · CAM_02 CloudReveal · CAM_03 ShipReveal, then a route reveal of all
//                  five islands (new runtime camera — required by the brief), settling behind the ship
//   sail           the APPROVED Stage 6 sailing, replayed exactly: [fishman_resurface] → leg_<island> (follow cam)
//                  → approach_<island> (CAM_05) → [fishman_dive (CAM_08)]. No new sailing cutscene.
//   presenterIntro new cinematic: slow orbit around the ship at its stop with the island behind + title card
//   islandReveal   approved CAM_06 PresenterIntro_<n> (hero landmark sweep) → CAM_07 IslandArrival_<n> (settle on the
//                  hanging scroll)
import * as THREE from 'three';
import { ease, clamp01 } from '../core/time.js';
import { ISLAND_NAMES } from '../config/presenters.js';

const v3 = (a) => new THREE.Vector3(...a);
const tmpCam = new THREE.PerspectiveCamera();

function forwardOf(quat) { return new THREE.Vector3(0, 0, -1).applyQuaternion(quat); }

/** Smoothly move camera from pose A to pose B (positions + look targets interpolated, optional arc height). */
function poseTween(A, B, { arc = 0, easeFn = ease.inOutCubic } = {}) {
  return (u) => {
    const k = easeFn(u);
    const pos = A.pos.clone().lerp(B.pos, k); pos.y += Math.sin(Math.PI * k) * arc;
    const look = A.look.clone().lerp(B.look, k);
    return { pos, look, fov: A.fov + (B.fov - A.fov) * k };
  };
}
const poseFromCam = (W, dist = 200) => { const c = W.camPose(); return { pos: c.pos, look: c.pos.clone().add(forwardOf(c.quat).multiplyScalar(dist)), fov: c.fov }; };

export function createSequences(W, ui) {
  const R = W.route;

  async function opening() {
    W.setPreset('day', 0.01);
    await W.playEntry('sky_descent');
    await W.playEntry('cloud_reveal');
    await W.playEntry('ship_reveal');
    // ---- route reveal: crane up and back to see the whole sea road with all five islands, then settle behind the ship
    const start = poseFromCam(W);
    const keys = Object.keys(R.islands);
    const xs = keys.map((k) => R.islands[k].position[0]);
    const mid = new THREE.Vector3((Math.min(...xs) + Math.max(...xs)) / 2, 0, 0);
    const high = { pos: new THREE.Vector3(-5600, 2900, 4200), look: mid.clone().add(new THREE.Vector3(1200, 0, -300)), fov: 42 };
    W.fx.forceFar = true; W.fx.cullDist = 40000;
    ui.setLabels(keys.map((k) => ({ text: ISLAND_NAMES[k], sub: k === 'fishman' ? 'beneath the waves' : `island ${R.islands[k].order}`,
      world: k === 'fishman' ? v3(R.islands[k].position).setY(30) : v3(R.islands[k].landmark).setY(Math.max(R.islands[k].landmark[1], 120) + 140) })));
    const fogFrom = W.fx.fogScale;
    const toHigh = poseTween(start, high, { arc: 400 });
    await W.playCustom({ dur: 7, cam: (u) => { W.fx.fogScale = fogFrom + (0.14 - fogFrom) * ease.smooth(u); if (u > 0.7) ui.showLabels(true); return toHigh(u); } });
    await W.playCustom({ dur: 4.5, cam: (u) => { const p = toHigh(1); p.look.x += u * 300; return p; } });
    ui.showLabels(false);
    const settle = { ...W.followCam() };
    const back = poseTween({ ...toHigh(1), look: toHigh(1).look.clone().add(new THREE.Vector3(300, 0, 0)) }, settle, { arc: 0 });
    await W.playCustom({ dur: 6, cam: (u) => { W.fx.fogScale = 0.14 + (1 - 0.14) * ease.smooth(u); return back(u); } });
    W.fx.forceFar = false; W.fx.cullDist = 7000; W.fx.fogScale = 1;
    W.hold(() => W.followCam());
  }

  async function sail(k, prevK) {
    if (prevK === 'fishman') await W.playEntry('fishman_resurface');
    await W.playEntry(`leg_${k}`);
    await W.playEntry(`approach_${k}`);
    if (k === 'fishman') await W.playEntry('fishman_dive');
  }

  async function presenterIntro(p, idx) {
    const I = R.islands[p.island];
    const SS = W.SS;
    const st = W.shipHold();
    const center = st.p.clone().setY((st.surface ? 0 : st.p.y) + 9 * SS);
    const landmark = v3(I.landmark);
    // orbit frame faces the island (not the ship's heading, which can point along the coast): the camera then always
    // stays on the open-sea side of the ship and never runs into the island's cliffs
    const toIsl = new THREE.Vector3(I.position[0] - st.p.x, 0, I.position[2] - st.p.z);
    const frameYaw = Math.atan2(-toIsl.x, -toIsl.z);
    // orbit in the ship frame: θ = 0 behind the ship (bow is −Z); start off the starboard bow, end behind-port
    const orbit = (u) => {
      const k = ease.smoother(u);
      const th = THREE.MathUtils.degToRad(95 - 130 * k), r = (36 + 22 * k) * SS, h = (6 + 9 * k) * SS;
      const off = new THREE.Vector3(Math.sin(th) * r, h, Math.cos(th) * r).applyAxisAngle(new THREE.Vector3(0, 1, 0), frameYaw);
      const pos = center.clone().add(off);
      if (!st.surface) pos.y = Math.min(pos.y, st.p.y + 14 * SS);       // stay inside the dive's water column
      // look toward the landmark but never tilt up more than ~12° (tall landmarks close to the stop, e.g. Wano)
      const tgt = center.clone().lerp(landmark, 0.18 + 0.32 * k);
      const horiz = Math.hypot(tgt.x - pos.x, tgt.z - pos.z);
      tgt.y = Math.min(tgt.y, pos.y + horiz * 0.21);
      const look = tgt;
      return { pos, look, fov: 38 };
    };
    W.setPreset(st.surface ? I.preset : 'underwater', 2);
    await ui.fadeOut(450);
    W.run({ update: () => ({ cam: orbit(0) }) });
    await ui.fadeIn(600);
    let shown = false, hidden = false;
    await W.playCustom({ dur: 9, cam: (u) => {
      if (!shown && u > 0.08) { shown = true; ui.showCard({ kicker: `Presenter ${idx + 1} of 5`, name: p.name, topic: p.topic, slides: `Slides ${p.slides[0]}–${p.slides[1]}  ·  ${ISLAND_NAMES[p.island]}` }); }
      if (!hidden && u > 0.86) { hidden = true; ui.hideCard(); }
      return orbit(u);
    } });
    ui.hideCard();
  }

  async function islandReveal(p) {
    const I = R.islands[p.island];
    await ui.fadeOut(450);
    const intro = W.playEntry(`intro_${p.island}`);
    await ui.fadeIn(500);
    ui.showCaption(ISLAND_NAMES[p.island], `Island ${I.order}`);
    await intro;
    ui.hideCaption();
  }

  // The approved CAM_07 IslandArrival shot is split at ARRIVAL_SPLIT: its first part is the arrival settle (the rolled
  // scroll hanging on the structure, framed wide); the rest plays on VIEW CONTENT while the scroll unrolls, ending on
  // the presenter view — the same camera path as approved, just paused for the presenter in between.
  const ARRIVAL_SPLIT = 0.6;
  async function islandArrival(p) { await W.playEntryRange(`arrival_${p.island}`, 0, ARRIVAL_SPLIT); }
  async function openPresentation(p) { await Promise.all([W.playEntryRange(`arrival_${p.island}`, ARRIVAL_SPLIT, null), W.openScroll(p.island)]); }

  /** Camera back to the open-sea view behind the ship (after closing a presentation). */
  async function returnToWorld() {
    const from = poseFromCam(W, 50);
    const to = W.followCam();
    const tw = poseTween(from, to, { arc: 20 });
    await W.playCustom({ dur: 3.2, cam: (u) => tw(u) });
    W.hold(() => W.followCam());
  }

  return { opening, sail, presenterIntro, islandReveal, islandArrival, openPresentation, returnToWorld };
}
