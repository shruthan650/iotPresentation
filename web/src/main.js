// Roger Pirates — Phase 2 website. One renderer, one render loop, one keydown listener, one click listener.
import './styles.css';
import * as THREE from 'three';
import { PRESENTERS, SITE } from './config/presenters.js';
import { slidesFor } from './content/slides.js';
import { S, createStore } from './core/stateMachine.js';
import { createInput } from './core/input.js';
import { createWorld } from './world/world.js';
import { createSequences } from './sequences/sequences.js';
import { createSlideDeck } from './slides/renderer.js';
import { createUI } from './ui/ui.js';
import { SPEED } from './core/time.js';
import { createMusic } from './audio/music.js';
import { ISLAND_NAMES } from './config/presenters.js';

// ---------------------------------------------------------------- renderer (no logarithmic depth — see docs)
const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
renderer.toneMapping = THREE.NeutralToneMapping;
renderer.setSize(innerWidth, innerHeight);
document.getElementById('stage').appendChild(renderer.domElement);

const store = createStore(PRESENTERS.length);
const input = createInput(store);
const ui = createUI();
const deck = createSlideDeck();
const world = createWorld(renderer);
const music = createMusic();
const params = new URLSearchParams(location.search);
const FIXED_DPR = params.has('dpr');
const JUMP = params.has('jump') ? Math.min(PRESENTERS.length, Math.max(1, +params.get('jump'))) - 1 : -1;   // rehearsal: ?jump=3 → Fishman
let seq = null;
const errors = [];
addEventListener('error', (e) => errors.push(String(e.message)));
addEventListener('unhandledrejection', (e) => errors.push(String(e.reason?.stack || e.reason)));

// ---------------------------------------------------------------- adaptive resolution (keeps iGPUs usable)
const DPR_MAX = Math.min(window.devicePixelRatio || 1, 1.5), DPR_MIN = 0.6;
let dpr = Math.min(1, DPR_MAX), frameAvg = 16, sinceAdjust = 0, presenting = false;
if (FIXED_DPR) dpr = +params.get('dpr');
// while a slide is on screen the scene is nearly static → render sharper (supersampled) text, adaptive cap 1.75
const DPR_READ = 1.75;
renderer.setPixelRatio(dpr);
function resize() {
  renderer.setSize(innerWidth, innerHeight);
  world.camera.aspect = innerWidth / innerHeight; world.camera.updateProjectionMatrix();
}
addEventListener('resize', resize);

// ---------------------------------------------------------------- world loading starts immediately (behind the landing)
const worldReady = world.load({ contentUniforms: deck.uniforms, onProgress: (p) => ui.loadingProgress(p) })
  .then(() => { seq = createSequences(world, ui); return world; })
  .catch((e) => { errors.push(String(e.stack || e)); throw e; });

// ---------------------------------------------------------------- the single loop
let last = performance.now(), render3D = false;
let rafId = 0;
function loop(now) {
  const dt = Math.min(0.1, (now - last) / 1000); last = now;
  ui.update(dt);
  if (world.ready && render3D) {
    deck.update(dt * Math.min(SPEED, 1));
    world.update(dt);
    world.render();
    // adaptive pixel ratio from the measured frame interval
    frameAvg = frameAvg * 0.95 + (dt * 1000) * 0.05; sinceAdjust += dt;
    if (sinceAdjust > 2) {
      if (FIXED_DPR) { /* showcase capture: resolution pinned */ }
      else if (frameAvg > 22 && dpr > DPR_MIN) { dpr = Math.max(DPR_MIN, dpr - 0.1); renderer.setPixelRatio(dpr); sinceAdjust = 0; }
      else if (frameAvg < 13 && dpr < (presenting ? DPR_READ : DPR_MAX)) { dpr = Math.min(presenting ? DPR_READ : DPR_MAX, dpr + 0.25); renderer.setPixelRatio(dpr); sinceAdjust = 0; }
      else if (!presenting && dpr > DPR_MAX) { dpr = DPR_MAX; renderer.setPixelRatio(dpr); sinceAdjust = 0; }
    }
    if (labelsActive) ui.updateLabels(project);
  }
  rafId = requestAnimationFrame(loop);
}
rafId = requestAnimationFrame(loop);

let labelsActive = false;
const pv = new THREE.Vector3();
function project(p) {
  pv.copy(p).project(world.camera);
  return { x: (pv.x * 0.5 + 0.5) * innerWidth, y: (-pv.y * 0.5 + 0.5) * innerHeight, visible: pv.z < 1 && Math.abs(pv.x) < 1.1 && Math.abs(pv.y) < 1.1 };
}

// ---------------------------------------------------------------- flow
const current = () => PRESENTERS[store.presenterIndex];
let deckSlides = [];

async function start() {
  if (!store.go(S.INTRO_VIDEO)) return;
  ui.hideLanding();
  music.start(); music.duck(true);                       // user gesture → audio allowed; silent under the film's own sound
  ui.musicButton(true, music.enabled);
  if (JUMP < 0) await ui.playVideo(SITE.introVideo, 'introduction video not found — continuing');
  music.duck(false);
  if (!world.ready) {
    store.go(S.WORLD_LOADING);
    ui.showLoading(true);
    await worldReady;
    ui.showLoading(false);
  }
  store.go(S.OPENING_CINEMATIC);
  render3D = true;
  await ui.fadeIn(1);
  if (JUMP >= 0) {                                       // rehearsal shortcut: straight to presenter N's island arrival
    store.go(S.READY_TO_SAIL);
    await goToIsland(JUMP);
    return;
  }
  labelsActive = true;
  await seq.opening();
  labelsActive = false;
  store.go(S.READY_TO_SAIL);
  showNav();
}

/** Buttons for the current state: Set Sail (next island) · Spyglass (this island again) · Return to (previous island). */
function showNav() {
  const i = store.presenterIndex, next = PRESENTERS[i + 1], cur = PRESENTERS[i], prev = PRESENTERS[i - 1];
  ui.hideAllButtons();
  if (store.state === S.READY_TO_PRESENT) ui.viewButton(true);
  if (store.state !== S.READY_TO_SAIL && store.state !== S.READY_TO_PRESENT) return;
  if (next) { ui.sailButton(true); ui.el.btnSail.textContent = `⚓ Set Sail for ${ISLAND_NAMES[next.island]}`; }
  ui.navButtons(cur ? ISLAND_NAMES[cur.island] : null, prev ? ISLAND_NAMES[prev.island] : null);
}

/** Spyglass (same island) or Return to Port (an earlier island): replay that island's approved reveal + arrival. */
async function goToIsland(index) {
  if (store.state !== S.READY_TO_SAIL && store.state !== S.READY_TO_PRESENT) return;
  const p = PRESENTERS[index];
  const moving = index !== store.presenterIndex;
  ui.hideAllButtons();
  if (!store.go(S.ISLAND_REVEAL, { presenterIndex: index, slideIndex: 0 })) return;
  if (moving) { await ui.fadeOut(500); world.placeShipAt(p.island); }
  await seq.islandReveal(p);
  store.go(S.ISLAND_ARRIVAL);
  await seq.islandArrival(p);
  store.go(S.READY_TO_PRESENT);
  showNav();
}

async function sail() {
  const next = store.presenterIndex + 1;
  if (next >= PRESENTERS.length) return;
  if (!store.go(S.SAILING, { presenterIndex: next, slideIndex: 0 })) return;
  ui.sailButton(true, false);
  setTimeout(() => ui.hideAllButtons(), 250);
  const p = PRESENTERS[next], prev = PRESENTERS[next - 1];
  await seq.sail(p.island, prev?.island);
  store.go(S.PRESENTER_INTRO);
  await seq.presenterIntro(p, next);
  store.go(S.ISLAND_REVEAL);
  await seq.islandReveal(p);
  store.go(S.ISLAND_ARRIVAL);
  await seq.islandArrival(p);
  store.go(S.READY_TO_PRESENT);
  showNav();
}

async function viewContent() {
  if (store.state !== S.READY_TO_PRESENT) return;
  ui.viewButton(true, false);
  const p = current();
  deckSlides = slidesFor(p);
  if (store.presenterIndex === PRESENTERS.length - 1) ui.preloadOutro(SITE.outroVideo);   // warm the ending while Manya presents
  store.slideIndex = 0;
  showSlide(true);
  if (!store.go(S.PRESENTATION)) return;
  ui.hideAllButtons();
  deck.reading(true); presenting = true;
  await seq.openPresentation(p);
  if (store.state === S.PRESENTATION) { ui.deckBar(true); refreshDeckUI(); }
}

function meta(i) {
  const p = current();
  return { presenterNo: store.presenterIndex + 1, name: p.name, topic: p.topic, index: i, count: deckSlides.length };
}
function showSlide(instant = false) {
  deck.show(deckSlides[store.slideIndex], meta(store.slideIndex), { instant });
  refreshDeckUI();
}
function refreshDeckUI() {
  ui.counter(store.slideIndex, deckSlides.length);
  ui.deckButtons(store.slideIndex, deckSlides.length, store.presenterIndex === PRESENTERS.length - 1);
}
function nextSlide() {
  if (store.state !== S.PRESENTATION) return;
  if (store.slideIndex < deckSlides.length - 1) { store.slideIndex++; showSlide(); }
  else closePresentation();
}
function prevSlide() {
  if (store.state !== S.PRESENTATION || store.slideIndex === 0) return;
  store.slideIndex--; showSlide();
}
let closing = false;
async function closePresentation() {
  if (store.state !== S.PRESENTATION || closing) return;
  closing = true;
  ui.deckBar(false);
  deck.reading(false); presenting = false;
  const p = current();
  const last = store.presenterIndex === PRESENTERS.length - 1;
  if (last) { await finale(p); return; }
  await world.closeScroll(p.island);
  deck.clear();
  store.go(S.READY_TO_SAIL);
  await seq.returnToWorld();
  showNav();
  closing = false;
}

// ---------------------------------------------------------------- Phase 3: the ending (runs exactly once)
// PRESENTATION_COMPLETE -> CLOSING_PARCHMENT -> FINAL_PRESENTATION_COMPLETE -> OUTRO_PLAYING (Blender MP4)
// -> native 'ended' -> CLEANUP -> PRESENTATION_FINISHED.  JavaScript only plays the video and shuts the app down.
let finaleStarted = false, finished = false;
async function finale(p) {
  if (finaleStarted) return;                              // exactly once
  finaleStarted = true;
  ui.hideAllButtons(); ui.deckBar(false);
  store.go(S.PRESENTATION_COMPLETE);
  store.go(S.CLOSING_PARCHMENT);                          // the scroll rolls up; slides can never reopen
  await world.closeScroll(p.island);
  deck.clear();
  await seq.returnToWorld();                              // the normal world: ship + Elbaf (= the video's first frame)
  store.go(S.FINAL_PRESENTATION_COMPLETE);
  window.dispatchEvent(new CustomEvent('rp:phase3-handoff', { detail: { presenterIndex: store.presenterIndex, island: p.island, state: store.state } }));
  store.go(S.OUTRO_PLAYING);
  ui.musicButton(false, music.enabled);                  // no UI over the ending (the music itself keeps playing)
  const result = await ui.playOutro(SITE.outroVideo, {
    onNearEnd: () => music.duck(true),                    // music fades with the picture
    onCovered: () => { render3D = false; },               // video playing → freeze the 3D world behind it (it fades out under the video) for smooth playback
  });
  if (!result.ended) {                                    // never pretend the ending completed
    console.error('[outro] playback failed:', result.error);
    errors.push(`outro: ${result.error}`);
    window.__RP.outroError = result.error;
    return;                                               // stays in OUTRO_PLAYING; nothing is torn down
  }
  completeEnding();
}

/** Final shutdown after the native 'ended' event. Idempotent. */
function completeEnding() {
  if (finished) return;
  finished = true;
  store.go(S.CLEANUP);
  music.dispose();
  ui.teardown();                                          // video stopped + released, all UI removed, click handlers off
  input.dispose();                                        // the one keydown listener is gone -> no further interaction
  cancelAnimationFrame(rafId); rafId = 0;                 // no more render loop
  removeEventListener('resize', resize);
  // release GPU + memory: every geometry / material / texture in the world, then the WebGL context itself
  const textures = new Set();
  world.scene.traverse((o) => {
    o.geometry?.dispose();
    for (const m of [].concat(o.material || [])) {
      for (const val of Object.values(m)) if (val?.isTexture) textures.add(val);
      for (const u of Object.values(m.uniforms || {})) if (u?.value?.isTexture) textures.add(u.value);
      m.dispose();
    }
  });
  for (const u of Object.values(deck.uniforms)) if (u?.value?.isTexture) textures.add(u.value);
  if (world.scene.environment) textures.add(world.scene.environment);
  textures.forEach((t) => t.dispose());
  world.scene.clear();
  renderer.renderLists.dispose();
  renderer.dispose();
  renderer.forceContextLoss();
  renderer.domElement.remove();
  document.body.style.background = '#000';
  store.go(S.PRESENTATION_FINISHED);
  window.__RP.finishedInfo = { textures: textures.size, at: +performance.now().toFixed(0) };
}

// ---------------------------------------------------------------- input (state-scoped)
input.on(S.INTRO, (ev) => { if (ev.key === 'Enter' || ev.key === 'ArrowDown') { start(); return true; } return false; });
input.on(S.READY_TO_SAIL, (ev) => { if (ev.key === 'Enter') { sail(); return true; } return false; });
input.on(S.READY_TO_PRESENT, (ev) => { if (ev.key === 'Enter') { viewContent(); return true; } return false; });
input.on(S.PRESENTATION, (ev) => {
  if (ev.key === 'ArrowRight') { nextSlide(); return true; }
  if (ev.key === 'ArrowLeft') { prevSlide(); return true; }
  if (ev.key === 'Escape') { closePresentation(); return true; }
  return ['ArrowUp', 'ArrowDown', 'Enter', ' ', 'PageUp', 'PageDown', 'Home', 'End'].includes(ev.key);   // swallow everything else
});
// during the ending every key is swallowed (no reopening, no navigation); after PRESENTATION_FINISHED the listener is removed
for (const st of [S.PRESENTATION_COMPLETE, S.CLOSING_PARCHMENT, S.FINAL_PRESENTATION_COMPLETE, S.OUTRO_PLAYING, S.CLEANUP]) input.on(st, () => true);
input.on(S.INTRO_VIDEO, (ev) => { if (ev.key === 'Escape' && ui.skipVideo) { ui.skipVideo(); return true; } return false; });

ui.on('sail', () => sail());
ui.on('view', () => viewContent());
ui.on('next', () => nextSlide());
ui.on('prev', () => prevSlide());
ui.on('close', () => closePresentation());
ui.on('survey', () => goToIsland(store.presenterIndex));
ui.on('back', () => goToIsland(store.presenterIndex - 1));
ui.on('music', () => { music.setEnabled(!music.enabled); if (store.state !== S.INTRO) music.start(); ui.musicButton(true, music.enabled); });

// ---------------------------------------------------------------- test / debug hooks (read-only views of the state)
window.__RP = {
  store, errors, worldReady,
  info: () => (world.ready ? world.info() : null),
  scene: () => world.scene,
  cameraPos: () => world.camera.position.clone(),
  renderer: () => ({ frames: renderer.info.render.frame, dpr, frameAvg: +frameAvg.toFixed(1), calls: renderer.info.render.calls, geometries: renderer.info.memory.geometries, textures: renderer.info.memory.textures }),
  deckCanvas: () => deck.canvas(),
  music: () => ({ enabled: music.enabled }),
  // showcase soundtrack: the same generative music rendered offline → base64 WAV
  renderMusicWav: async (seconds, rate = 32000) => { const b = await createMusic().renderWav(seconds, rate); let s = ''; for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode(...b.subarray(i, i + 0x8000)); return btoa(s); },
  scrollState: (k) => world.parch?.[k] ? { mode: world.parch[k].mode, t: +world.parch[k].t.toFixed(2), read: +deck.uniforms.uRead.value.toFixed(2) } : null,
};
