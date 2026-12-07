// Showcase capture: drives the REAL website through the whole voyage at normal speed and records every rendered frame
// with Chrome's screencast (CDP Page.startScreencast) — 3D world, DOM overlays, slides, the Blender outro, everything.
//   node scripts/showcase-capture.mjs [--test 20]        (--test N: just N seconds of the landing+opening, to check fps)
// Writes D:\RogerPirates\showcase\_raw\NNNNNN.jpg + frames.json (wall-clock timestamps) + marks.json (scene markers).
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import { chromium } from 'playwright-core';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const OUT = path.resolve(ROOT, '..', 'showcase', '_raw');
fs.rmSync(OUT, { recursive: true, force: true }); fs.mkdirSync(OUT, { recursive: true });
const args = process.argv.slice(2);
const TEST = args.includes('--test') ? +args[args.indexOf('--test') + 1] : 0;
const SPEED = 0.5;                                      // the site runs at quarter speed while recording
const W = (ms) => ms / SPEED;                            // dwell times are given in APP seconds

const server = await createServer({ configFile: path.join(ROOT, 'vite.config.js'), logLevel: 'error' }); await server.listen();
const base = server.resolvedUrls.local[0].replace(/\/$/, '');
const browser = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true,
  args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11', '--force_high_performance_gpu', '--autoplay-policy=no-user-gesture-required'] });
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
const errs = []; page.on('pageerror', (e) => errs.push(e.message));
const cdp = await page.context().newCDPSession(page);
const frames = []; let n = 0;
cdp.on('Page.screencastFrame', async ({ data, metadata, sessionId }) => {
  const f = `${String(n++).padStart(6, '0')}.jpg`;
  fs.writeFile(path.join(OUT, f), Buffer.from(data, 'base64'), () => {});
  frames.push({ f, t: metadata.timestamp });
  try { await cdp.send('Page.screencastFrameAck', { sessionId }); } catch { /* closing */ }
});
const marks = [];
const mark = (name) => { marks.push({ name, t: Date.now() / 1000 }); console.log(`${((Date.now() - t0) / 1000).toFixed(1).padStart(6)}  ${name}`); };
const waitState = (s, timeout = W(300000)) => page.waitForFunction((x) => window.__RP.store.state === x, s, { timeout, polling: 100 });
const seen = (s, i) => page.waitForFunction(([x, k]) => window.__RP.store.history.some((h) => h.to === x && h.presenterIndex === k), [s, i], { timeout: W(300000), polling: 100 });
const t0 = Date.now();

await page.goto(base + `/?speed=${SPEED}&dpr=1`);
await cdp.send('Animation.enable'); await cdp.send('Animation.setPlaybackRate', { playbackRate: SPEED });   // CSS slows too
await page.waitForTimeout(1500);
await cdp.send('Page.startScreencast', { format: 'jpeg', quality: 82, maxWidth: 1920, maxHeight: 1080, everyNthFrame: 1 });
mark('landing');
await page.waitForTimeout(W(4500));
await page.keyboard.press('Enter'); mark('intro');
await page.waitForTimeout(W(9000));                        // a taste of the intro film
await page.keyboard.press('Escape');
await waitState('OPENING_CINEMATIC', W(120000)); mark('opening');
if (TEST) { await page.waitForTimeout(W(TEST * 1000)); }
else {
  await page.waitForFunction(() => document.querySelector('#labels').classList.contains('show'), null, { timeout: W(120000) }); mark('route_reveal');
  await waitState('READY_TO_SAIL'); mark('ready'); await page.waitForTimeout(W(2500));
  const N = await page.evaluate(() => window.__RP.store.presenterCount);
  for (let i = 0; i < N; i++) {
    await page.locator('#btnSail').click(); mark(`sail_${i}`);
    await seen('PRESENTER_INTRO', i); mark(`presenter_${i}`);
    await seen('ISLAND_REVEAL', i); mark(`reveal_${i}`);
    await waitState('READY_TO_PRESENT'); mark(`arrival_${i}`); await page.waitForTimeout(W(2500));
    if (i === 0) {                                     // show the Spyglass once
      await page.locator('#btnSurvey').click(); mark('spyglass');
      await waitState('READY_TO_PRESENT'); mark('spyglass_done'); await page.waitForTimeout(W(1500));
    }
    await page.locator('#btnView').click(); mark(`slides_${i}`);
    await page.waitForFunction(() => !document.getElementById('deckBar').hidden, null, { timeout: W(60000) });
    const count = await page.evaluate(() => +document.getElementById('slideCounter').textContent.split('/')[1]);
    for (let k = 0; k < count; k++) {
      await page.waitForTimeout(W(3600)); mark(`slide_${i}_${k}`);
      await page.keyboard.press('ArrowRight');
    }
    if (i < N - 1) { await waitState('READY_TO_SAIL'); mark(`closed_${i}`); await page.waitForFunction(() => !document.getElementById('btnSail').hidden, null, { timeout: W(60000) }); await page.waitForTimeout(W(1500)); }
  }
  await waitState('OUTRO_PLAYING', W(120000)); mark('outro');
  await waitState('PRESENTATION_FINISHED', W(120000)); mark('finished');
  await page.waitForTimeout(W(1500));
}
await cdp.send('Page.stopScreencast');
await page.waitForTimeout(500);
mark('end');
fs.writeFileSync(path.join(OUT, 'frames.json'), JSON.stringify(frames));
fs.writeFileSync(path.join(OUT, 'marks.json'), JSON.stringify(marks, null, 1));
fs.writeFileSync(path.join(OUT, 'meta.json'), JSON.stringify({ speed: SPEED, start: frames[0]?.t }));
const span = frames.at(-1).t - frames[0].t;
console.log(`frames ${frames.length} over ${span.toFixed(1)} s wall = ${(span * SPEED).toFixed(1)} s app → ${(frames.length / (span * SPEED)).toFixed(1)} fps of app time; errors ${JSON.stringify(errs)}`);
await browser.close(); await server.close();
