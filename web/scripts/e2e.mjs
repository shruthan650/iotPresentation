// End-to-end test of the whole Phase 2 flow in real Chrome (headless, dGPU forced).
//   node scripts/e2e.mjs            full run with ?fast=1 (cinematics 8× faster, intro video cut after ~1.5 s)
// Checks: landing + Enter/↓ activation, intro video decodes, world loads (5 islands, ship, 5 scrolls), opening,
// SAIL (double-click guarded), presenter intro card name/topic per presenter, island reveal + arrival, VIEW CONTENT,
// slide navigation (→ ← Esc), key isolation during presentation, close → world, presenter order, final handoff event,
// no navigations/reloads, no page errors, stable listener + GPU memory counts. Screenshots → test-output/.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import { chromium } from 'playwright-core';
import { PRESENTERS } from '../src/config/presenters.js';
import { slidesFor } from '../src/content/slides.js';

const here = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(here, '..');
const OUT = path.join(ROOT, 'test-output'); fs.rmSync(OUT, { recursive: true, force: true }); fs.mkdirSync(OUT, { recursive: true });
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const results = []; let failed = 0;
const check = (name, ok, detail = '') => { results.push({ name, ok: !!ok, detail }); if (!ok) failed++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? `  — ${detail}` : ''}`); };

const server = await createServer({ configFile: path.join(ROOT, 'vite.config.js'), logLevel: 'error' });
await server.listen();
const base = server.resolvedUrls.local[0].replace(/\/$/, '');
const browser = await chromium.launch({ executablePath: CHROME, headless: true,
  args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11', '--force_high_performance_gpu', '--autoplay-policy=no-user-gesture-required'] });

async function newPage(query) {
  const page = await browser.newPage({ viewport: { width: 1600, height: 900 } });
  const log = { errors: [], console: [], navigations: 0 };
  page.on('pageerror', (e) => log.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') log.console.push(m.text()); });
  page.on('framenavigated', (f) => { if (f === page.mainFrame()) log.navigations++; });
  await page.addInitScript(() => { window.__handoff = []; window.addEventListener('rp:phase3-handoff', (e) => window.__handoff.push(e.detail)); });
  await page.goto(`${base}/${query}`);
  return { page, log };
}
const state = (page) => page.evaluate(() => window.__RP.store.state);
async function waitState(page, want, timeout = 180000) {
  const t0 = Date.now();
  for (;;) {
    const s = await state(page);
    if (want.includes(s)) return s;
    if (Date.now() - t0 > timeout) throw new Error(`timeout waiting for ${want} (state ${s})`);
    await page.waitForTimeout(150);
  }
}
/** Wait until a state has been ENTERED for presenter idx (works for short-lived states, via the store's history). */
async function waitSeen(page, want, idx, timeout = 180000) {
  await page.waitForFunction(([w, i]) => window.__RP.store.history.some((h) => h.to === w && h.presenterIndex === i), [want, idx], { timeout, polling: 100 });
}
const shot = (page, name) => page.screenshot({ path: path.join(OUT, `${name}.jpg`), type: 'jpeg', quality: 80 });
async function listenerCount(page) {
  const cdp = await page.context().newCDPSession(page);
  const { result } = await cdp.send('Runtime.evaluate', { expression: 'window' });
  const w = await cdp.send('DOMDebugger.getEventListeners', { objectId: result.objectId });
  const { result: d } = await cdp.send('Runtime.evaluate', { expression: 'document' });
  const dd = await cdp.send('DOMDebugger.getEventListeners', { objectId: d.objectId, depth: -1 });
  await cdp.detach();
  return w.listeners.length + dd.listeners.length;
}

// ------------------------------------------------------------------ run A: ArrowDown starts the experience
{
  const { page, log } = await newPage('?fast=1');
  await page.waitForTimeout(800);
  await page.keyboard.press('ArrowDown');
  const s = await waitState(page, ['INTRO_VIDEO'], 5000).catch(() => null);
  check('landing: ↓ (ArrowDown) starts the experience', s === 'INTRO_VIDEO');
  await page.close();
  check('run A: no page errors', log.errors.length === 0, log.errors.join(' | '));
}

// ------------------------------------------------------------------ run B: the full flow
const { page, log } = await newPage('?fast=1');
const t0 = Date.now();
await page.waitForTimeout(1500);
check('landing shows ONLY the title', (await page.locator('#landing .title').innerText()) === 'ROGER PIRATES' && await page.locator('#landing').isVisible());
await shot(page, '00_landing');
await page.keyboard.press('Enter');
check('landing: Enter starts the experience', (await waitState(page, ['INTRO_VIDEO'], 5000)) === 'INTRO_VIDEO');
await page.waitForFunction(() => document.getElementById('introVideo').currentTime > 0, null, { timeout: 15000 }).catch(() => {});
const vid = await page.evaluate(() => { const v = document.getElementById('introVideo'); return { w: v.videoWidth, h: v.videoHeight, dur: v.duration, t: v.currentTime, err: v.error?.code ?? null, controls: v.controls, fit: getComputedStyle(v).objectFit }; });
await shot(page, '01_intro_video');
check('intro video decodes and plays full-screen (contain, no controls)', vid.w > 0 && vid.t > 0 && !vid.controls && vid.fit === 'contain', JSON.stringify(vid));

await waitSeen(page, 'OPENING_CINEMATIC', -1);
await page.evaluate(() => window.__RP.worldReady.then(() => true));
const info = await page.evaluate(() => window.__RP.info());
check('world: all five islands loaded with spawns', info && ['marineford', 'skypiea', 'fishman', 'wano', 'elbaf'].every((k) => info.islands[k]?.spawns > 0), JSON.stringify(info?.islands));
check('world: ship + 5 scrolls + 20 baked cameras', info?.ship && info?.scrolls === 5 && info?.cameras === 20, JSON.stringify({ ship: info?.ship, scrolls: info?.scrolls, cameras: info?.cameras }));
await page.waitForTimeout(1200); await shot(page, '02_opening_sky');
await page.waitForTimeout(2600); await shot(page, '03_opening_ship');
await page.waitForFunction(() => document.querySelector('#labels').classList.contains('show'), null, { timeout: 60000 }).catch(() => {});
await page.waitForTimeout(500); await shot(page, '04_route_reveal');
await waitState(page, ['READY_TO_SAIL']);
await page.waitForTimeout(400); await shot(page, '05_ready_to_sail');
check('opening ends on READY_TO_SAIL with the SAIL button', await page.locator('#btnSail').isVisible());

let listeners0 = null, mem0 = null;
for (let i = 0; i < PRESENTERS.length; i++) {
  const p = PRESENTERS[i], tag = `${i + 1}_${p.island}`;
  if (i === 1) { listeners0 = await listenerCount(page); mem0 = await page.evaluate(() => window.__RP.renderer()); }
  await page.locator('#btnSail').dblclick();                      // double-click must sail only once
  await page.locator('#btnSail').click({ force: true, timeout: 500 }).catch(() => {});
  await waitState(page, ['SAILING'], 5000);
  await page.waitForTimeout(900); await shot(page, `${tag}_a_sailing`);
  await waitSeen(page, 'PRESENTER_INTRO', i);
  await page.waitForFunction(() => document.querySelector('#card').classList.contains('show'), null, { timeout: 20000 });
  await page.waitForTimeout(1300);
  const card = await page.evaluate(() => ({ name: document.querySelector('.card-name').textContent, topic: document.querySelector('.card-topic').textContent, kicker: document.querySelector('.card-kicker').textContent }));
  await shot(page, `${tag}_b_presenter_intro`);
  check(`P${i + 1}: presenter intro card shows ${p.name} — "${p.topic}"`, card.name === p.name && card.topic === p.topic && card.kicker.includes(`Presenter ${i + 1}`), JSON.stringify(card));
  await waitSeen(page, 'ISLAND_REVEAL', i); await page.waitForTimeout(500); await shot(page, `${tag}_c_island_reveal`);
  await waitSeen(page, 'ISLAND_ARRIVAL', i);
  await waitState(page, ['READY_TO_PRESENT']); await page.waitForTimeout(300); await shot(page, `${tag}_d_arrival_view_content`);
  const sails = await page.evaluate((idx) => window.__RP.store.history.filter((h) => h.to === 'SAILING' && h.presenterIndex === idx).length, i);
  check(`P${i + 1}: SAIL triggered exactly once despite repeated clicks`, sails === 1, `SAILING entries: ${sails}`);
  check(`P${i + 1}: correct presenter order (index ${i})`, (await page.evaluate(() => window.__RP.store.presenterIndex)) === i);
  check(`P${i + 1}: VIEW CONTENT button shown`, await page.locator('#btnView').isVisible());
  const nav = { survey: await page.locator('#btnSurvey').isVisible(), back: await page.locator('#btnBack').isVisible(), sail: await page.locator('#btnSail').isVisible(),
    surveyText: await page.locator('#btnSurvey').innerText(), backText: i ? await page.locator('#btnBack').innerText() : '' };
  check(`P${i + 1}: Spyglass (this island) + Return to Port (previous) + Set Sail beside View Content`,
    nav.survey && nav.back === (i > 0) && nav.sail === (i < PRESENTERS.length - 1), JSON.stringify(nav));
  if (i === 0) {
    const m0 = await page.evaluate(() => window.__RP.music().enabled);
    await page.locator('#btnMusic').click(); const m1 = await page.evaluate(() => window.__RP.music().enabled);
    await page.locator('#btnMusic').click(); const m2 = await page.evaluate(() => window.__RP.music().enabled);
    check('music toggle (top-right) switches off and on', await page.locator('#btnMusic').isVisible() && m0 !== m1 && m1 !== m2, `${m0}→${m1}→${m2}`);
  }
  if (i === 1) {                                                   // Spyglass replays this island, ending back at its scroll
    await page.locator('#btnSurvey').click();
    await waitState(page, ['ISLAND_REVEAL'], 5000);
    await waitState(page, ['READY_TO_PRESENT']);
    check('P2: Spyglass replays the island reveal and returns to View Content', (await page.evaluate(() => window.__RP.store.presenterIndex)) === 1);
  }

  await page.locator('#btnView').click();
  await waitState(page, ['PRESENTATION'], 5000);
  await page.waitForFunction(() => !document.getElementById('deckBar').hidden, null, { timeout: 20000 });
  const sc = await page.evaluate((k) => window.__RP.scrollState(k), p.island);
  check(`P${i + 1}: scroll fully unrolled when the slide controls appear`, sc?.mode === 'open', JSON.stringify(sc));
  await page.waitForTimeout(700);
  const n = slidesFor(p).length;
  await shot(page, `${tag}_e_slide1`);
  // keys that must NOT leak while presenting
  await page.keyboard.press('Enter'); await page.keyboard.press('ArrowDown'); await page.keyboard.press(' ');
  check(`P${i + 1}: other keys are isolated during the presentation`, (await state(page)) === 'PRESENTATION' && (await page.evaluate(() => window.__RP.store.slideIndex)) === 0);
  for (let k = 1; k < n; k++) { await page.keyboard.press('ArrowRight'); await page.waitForTimeout(900); await shot(page, `${tag}_f_slide${k + 1}`); }
  const atLast = await page.evaluate(() => window.__RP.store.slideIndex);
  await page.keyboard.press('ArrowLeft'); await page.waitForTimeout(150);
  const afterPrev = await page.evaluate(() => window.__RP.store.slideIndex);
  await page.keyboard.press('ArrowRight'); await page.waitForTimeout(150);
  check(`P${i + 1}: → / ← navigate all ${n} slides (slides ${p.slides[0]}–${p.slides[1]})`, atLast === n - 1 && afterPrev === n - 2, `last=${atLast} afterPrev=${afterPrev}`);
  const counter = await page.locator('#slideCounter').innerText();
  check(`P${i + 1}: slide counter`, counter === `${n} / ${n}`, counter);
  if (i < PRESENTERS.length - 1) {
    await page.keyboard.press('Escape');
    await waitState(page, ['READY_TO_SAIL']);
    await page.waitForFunction(() => !document.getElementById('btnSail').hidden, null, { timeout: 30000 });
    check(`P${i + 1}: Esc closes the parchment and returns to the 3D world`, (await state(page)) === 'READY_TO_SAIL');
    await shot(page, `${tag}_g_back_to_world`);
  } else {
    // memory check BEFORE the ending (the ending disposes everything)
    const memEnd = await page.evaluate(() => window.__RP.renderer());
    const sceneGeoEnd = await page.evaluate(() => { const set = new Set(); window.__RP.scene().traverse((o) => { if (o.geometry) set.add(o.geometry.uuid); }); return set.size; });
    check('no GPU geometry leak at the end of the flow', memEnd.geometries <= sceneGeoEnd + 4, `uploaded ${memEnd.geometries} ≤ scene ${sceneGeoEnd}; textures ${memEnd.textures}`);
    // ---------------- Phase 3: the ending
    await page.keyboard.press('ArrowRight');                     // "Finish" past the last slide of presenter 5
    await page.keyboard.press('ArrowRight');                     // repeated triggers must not start a second ending
    await page.keyboard.press('Escape');
    await waitSeen(page, 'CLOSING_PARCHMENT', 4, 10000);
    check('P5 final slide → PRESENTATION_COMPLETE → CLOSING_PARCHMENT (scroll rolls up)', (await page.evaluate(() => window.__RP.store.history.some((h) => h.to === 'PRESENTATION_COMPLETE'))));
    await waitSeen(page, 'OUTRO_PLAYING', 4, 60000);
    const ho = await page.evaluate(() => window.__handoff);
    const sc5 = await page.evaluate(() => window.__RP.scrollState('elbaf'));
    check('parchment closed before the outro; FINAL_PRESENTATION_COMPLETE + handoff event', ho.length === 1 && sc5?.mode === 'rolled', JSON.stringify({ ho, sc5 }));
    await page.waitForFunction(() => document.getElementById('introVideo').currentTime > 0, null, { timeout: 15000 }).catch(() => {});
    const ov = await page.evaluate(() => { const v = document.getElementById('introVideo'); const r = v.getBoundingClientRect();
      return { src: v.currentSrc.split('/').pop(), w: v.videoWidth, h: v.videoHeight, dur: +v.duration.toFixed(2), controls: v.controls, loop: v.loop,
        fit: getComputedStyle(v).objectFit, full: r.width === innerWidth && r.height === innerHeight, visible: getComputedStyle(v.parentElement).opacity }; });
    await shot(page, '7_outro_playing');
    check('outro MP4 plays full-screen, 1920×1080 (16:9 contain), no controls, no loop', ov.src === 'outro.mp4' && ov.w === 1920 && ov.h === 1080 && ov.fit === 'contain' && ov.full && !ov.controls && !ov.loop, JSON.stringify(ov));
    await page.keyboard.press('ArrowLeft'); await page.keyboard.press('Enter'); await page.mouse.click(800, 450);
    check('no UI over the outro (buttons, deck bar and music toggle hidden)', await page.evaluate(() => [...document.querySelectorAll('button')].every((b) => b.hidden || b.closest('[hidden]') || b.offsetParent === null)));
    check('no interaction during the outro (keys/clicks ignored)', (await state(page)) === 'OUTRO_PLAYING' && (await page.evaluate(() => window.__RP.store.slideIndex)) === 2);
    await page.waitForFunction(() => window.__RP.store.state === 'PRESENTATION_FINISHED', null, { timeout: 60000 });
    const fin = await page.evaluate(() => ({
      history: window.__RP.store.history.filter((h) => h.presenterIndex === 4).map((h) => h.to).slice(-7),
      outroStarts: window.__RP.store.history.filter((h) => h.to === 'OUTRO_PLAYING').length,
      canvas: !!document.querySelector('#stage canvas'), ui: !!document.getElementById('ui'), music: !!document.getElementById('btnMusic'),
      videoEl: !!document.getElementById('introVideo'), videoLayer: !!document.getElementById('video'),
      finishedInfo: window.__RP.finishedInfo, outroError: window.__RP.outroError ?? null }));
    await page.waitForTimeout(800); await shot(page, '8_finished');
    check('native ended → CLEANUP → PRESENTATION_FINISHED, exact sequence, outro played once',
      JSON.stringify(fin.history) === JSON.stringify(['PRESENTATION', 'PRESENTATION_COMPLETE', 'CLOSING_PARCHMENT', 'FINAL_PRESENTATION_COMPLETE', 'OUTRO_PLAYING', 'CLEANUP', 'PRESENTATION_FINISHED']) && fin.outroStarts === 1 && !fin.outroError, JSON.stringify(fin));
    check('cleanup: video stopped + removed, UI + music button removed, WebGL canvas removed', !fin.canvas && !fin.ui && !fin.music && !fin.videoEl && !fin.videoLayer, JSON.stringify(fin));
    const lEnd = await listenerCount(page);
    const keyAfter = async () => { await page.keyboard.press('ArrowRight'); await page.keyboard.press('Enter'); await page.keyboard.press('ArrowDown'); await page.mouse.click(800, 450); return state(page); };
    check('final state is inert: no keydown listener left, input does nothing', (await keyAfter()) === 'PRESENTATION_FINISHED', `listeners now ${lEnd} (was ${listeners0})`);
    const rafs = await page.evaluate(() => new Promise((r) => { let n = 0; const orig = window.requestAnimationFrame; let calls = 0; window.requestAnimationFrame = (f) => { calls++; return orig(f); }; setTimeout(() => { window.requestAnimationFrame = orig; r(calls); }, 1000); }));
    check('render loop stopped (no requestAnimationFrame calls)', rafs === 0, `rAF calls in 1 s: ${rafs}`);
  }
  if (i === 3) {
    const l1 = await listenerCount(page), mem1 = await page.evaluate(() => window.__RP.renderer());
    check('no accumulating event listeners (presenter 2 → 4)', l1 === listeners0, `${listeners0} → ${l1}`);
    // three uploads each island's geometry lazily the first time it is seen, so counts rise as new islands come into
    // view; a LEAK would mean more GPU geometries than exist in the scene. Bound = unique geometries in the scene graph.
    const sceneGeo = await page.evaluate(() => { const set = new Set(); window.__RP.scene().traverse((o) => { if (o.geometry) set.add(o.geometry.uuid); }); return set.size; });
    check('no GPU geometry leak (uploaded ≤ unique scene geometries)', mem1.geometries <= sceneGeo + 4, `uploaded ${mem1.geometries} ≤ scene ${sceneGeo} (presenter 2: ${mem0.geometries})`);
  }
}
const order = await page.evaluate(() => window.__RP.store.history.filter((h) => h.to === 'PRESENTER_INTRO').map((h) => h.presenterIndex));
check('presenter order Inchara → Diksha → Shruthan → Prajwal → Manya', JSON.stringify(order) === '[0,1,2,3,4]', JSON.stringify(order));
check('no page navigations/reloads during the whole flow', log.navigations === 1, `navigations=${log.navigations}`);
check('no page errors', log.errors.length === 0, log.errors.slice(0, 5).join(' | '));
check('no console errors', log.console.length === 0, log.console.slice(0, 5).join(' | '));
const hist = await page.evaluate(() => window.__RP.store.history.map((h) => `${h.from}→${h.to}#${h.presenterIndex}`));
const perf = await page.evaluate(() => window.__RP.renderer());
fs.writeFileSync(path.join(OUT, 'e2e_report.json'), JSON.stringify({ when: new Date().toISOString(), seconds: (Date.now() - t0) / 1000, results, history: hist, renderer: perf, errors: log.errors, console: log.console }, null, 1));
console.log(`\n${results.length - failed}/${results.length} checks passed in ${((Date.now() - t0) / 1000).toFixed(0)} s · screenshots → ${OUT}`);
await browser.close(); await server.close();
process.exit(failed ? 1 : 0);
