// Real-time (no fast mode) check of one island: ?jump=N → arrival → View Content → step slides → close (Esc or Done)
// → the navigation buttons must come back. Also exercises Spyglass and Return to Port.
//   node scripts/realtime-island.mjs 3            (3 = Fishman)  [--done]  close via the last slide's Done button
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import { chromium } from 'playwright-core';

const here = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(here, '..');
const N = +process.argv[2] || 3, viaDone = process.argv.includes('--done'), full = process.argv.includes('--full');
const OUT = path.join(ROOT, 'test-output', `realtime_${N}`); fs.mkdirSync(OUT, { recursive: true });
const server = await createServer({ configFile: path.join(ROOT, 'vite.config.js'), logLevel: 'error' });
await server.listen();
const base = server.resolvedUrls.local[0].replace(/\/$/, '');
const browser = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true,
  args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11', '--force_high_performance_gpu', '--autoplay-policy=no-user-gesture-required'] });
const page = await browser.newPage({ viewport: { width: 1600, height: 900 } });
const errs = [];
page.on('pageerror', (e) => errs.push(e.message));
page.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errs.push(`${m.type()}: ${m.text()}`); });
const st = () => page.evaluate(() => window.__RP.store.state);
const vis = (id) => page.evaluate((i) => !document.getElementById(i).hidden, id);
const log = (...a) => console.log(((Date.now() - t0) / 1000).toFixed(1).padStart(6), ...a);
let t0 = Date.now();
await page.goto(full ? `${base}/` : `${base}/?jump=${N}`);
await page.waitForTimeout(800);
await page.keyboard.press('Enter');
if (full) {                                   // the real voyage: intro video, opening, then sail + present every island up to N
  await page.waitForFunction(() => window.__RP.store.state === 'INTRO_VIDEO', null, { timeout: 10000 });
  await page.keyboard.press('Escape');        // skip the film
  for (let i = 0; i < N; i++) {
    await page.waitForFunction(() => !document.getElementById('btnSail').hidden && window.__RP.store.state === 'READY_TO_SAIL', null, { timeout: 300000 });
    log('READY_TO_SAIL before presenter', i + 1);
    await page.locator('#btnSail').click();
    await page.waitForFunction(() => window.__RP.store.state === 'READY_TO_PRESENT', null, { timeout: 300000 });
    if (i === N - 1) break;
    await page.locator('#btnView').click();
    await page.waitForFunction(() => !document.getElementById('deckBar').hidden, null, { timeout: 60000 });
    await page.keyboard.press('Escape');
    log('closed presenter', i + 1);
  }
}
await page.waitForFunction(() => window.__RP.store.state === 'READY_TO_PRESENT', null, { timeout: 240000 });
log('READY_TO_PRESENT', JSON.stringify({ view: await vis('btnView'), sail: await vis('btnSail'), survey: await vis('btnSurvey'), back: await vis('btnBack') }));
await page.screenshot({ path: path.join(OUT, '1_arrival_buttons.jpg'), type: 'jpeg', quality: 80 });
await page.locator('#btnView').click();
await page.waitForFunction(() => !document.getElementById('deckBar').hidden, null, { timeout: 60000 });
log('presentation open');
const n = await page.evaluate(() => +document.getElementById('slideCounter').textContent.split('/')[1]);
for (let k = 1; k < n; k++) { await page.keyboard.press('ArrowRight'); await page.waitForTimeout(1200); }
await page.screenshot({ path: path.join(OUT, '2_last_slide.jpg'), type: 'jpeg', quality: 80 });
if (viaDone) { await page.keyboard.press('ArrowRight'); log('pressed → on last slide (Done)'); }
else { await page.keyboard.press('Escape'); log('pressed Esc'); }
let ok = false;
for (let i = 0; i < 60; i++) {
  await page.waitForTimeout(500);
  if (await vis('btnSail') || await vis('btnSurvey')) { ok = true; break; }
}
log('after close', await st(), JSON.stringify({ sail: await vis('btnSail'), survey: await vis('btnSurvey'), back: await vis('btnBack') }), ok ? 'BUTTONS BACK' : 'NO BUTTONS');
await page.screenshot({ path: path.join(OUT, '3_after_close.jpg'), type: 'jpeg', quality: 80 });
if (ok && await vis('btnSurvey')) {
  await page.locator('#btnSurvey').click();
  await page.waitForFunction(() => window.__RP.store.state === 'ISLAND_REVEAL', null, { timeout: 5000 });
  await page.waitForFunction(() => window.__RP.store.state === 'READY_TO_PRESENT', null, { timeout: 120000 });
  log('spyglass replayed → READY_TO_PRESENT');
  if (await vis('btnBack')) {
    await page.locator('#btnBack').click();
    await page.waitForFunction(() => window.__RP.store.state === 'READY_TO_PRESENT', null, { timeout: 120000 });
    log('returned to port →', await page.evaluate(() => window.__RP.store.presenterIndex));
    await page.screenshot({ path: path.join(OUT, '4_previous_island.jpg'), type: 'jpeg', quality: 80 });
  }
}
console.log('history:', JSON.stringify(await page.evaluate(() => window.__RP.store.history.map((h) => `${h.to}#${h.presenterIndex}`))));
console.log('errors:', JSON.stringify(errs.slice(0, 10)));
await browser.close(); await server.close();
process.exit(ok && !errs.length ? 0 : 1);
