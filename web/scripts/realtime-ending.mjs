// Real-time (normal speed) test of the Phase 3 ending: ?jump=5 → Manya's slides → Finish → scroll closes → world →
// Blender outro MP4 at 1× → native 'ended' → PRESENTATION_FINISHED. Saves the world's last frame and the video's first.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import { chromium } from 'playwright-core';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const OUT = path.join(ROOT, 'test-output', 'realtime_ending'); fs.mkdirSync(OUT, { recursive: true });
const server = await createServer({ configFile: path.join(ROOT, 'vite.config.js'), logLevel: 'error' }); await server.listen();
const base = server.resolvedUrls.local[0].replace(/\/$/, '');
const browser = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true,
  args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11', '--force_high_performance_gpu', '--autoplay-policy=no-user-gesture-required'] });
const page = await browser.newPage({ viewport: { width: 1600, height: 900 } });
const errs = []; page.on('pageerror', (e) => errs.push(e.message)); page.on('console', (m) => { if (m.type() === 'error') errs.push(m.text()); });
const t0 = Date.now(); const log = (...a) => console.log(((Date.now() - t0) / 1000).toFixed(1).padStart(6), ...a);
await page.goto(`${base}/?jump=5`); await page.waitForTimeout(800); await page.keyboard.press('Enter');
await page.waitForFunction(() => window.__RP.store.state === 'READY_TO_PRESENT', null, { timeout: 240000 });
await page.locator('#btnView').click();
await page.waitForFunction(() => !document.getElementById('deckBar').hidden, null, { timeout: 60000 });
for (let k = 0; k < 2; k++) { await page.keyboard.press('ArrowRight'); await page.waitForTimeout(900); }
log('on the last slide → Finish');
await page.keyboard.press('ArrowRight');
await page.waitForFunction(() => window.__RP.store.state === 'OUTRO_PLAYING', null, { timeout: 60000 });
await page.screenshot({ path: path.join(OUT, '1_world_before_outro.jpg'), type: 'jpeg', quality: 85 });
const tOutro = Date.now(); log('OUTRO_PLAYING');
await page.evaluate(() => {                         // count frames the video actually presents (smoothness probe)
  const v = document.getElementById('introVideo'); window.__vf = { n: 0, gaps: [], last: 0 };
  const cb = (now, md) => { const f = window.__vf; if (f.last) { f.gaps.push(now - f.last); if (now - f.last > 70) (f.long ||= []).push([+md.mediaTime.toFixed(2), Math.round(now - f.last)]); } f.last = now; f.n++; if (!v.ended && v.isConnected) v.requestVideoFrameCallback(cb); };
  v.requestVideoFrameCallback(cb);
});
const SHOTS = !process.argv.includes('--measure');          // screenshots stall the page → skip them when measuring
if (SHOTS) {
  await page.waitForTimeout(1300);
  await page.screenshot({ path: path.join(OUT, '2_outro_start.jpg'), type: 'jpeg', quality: 85 });
  await page.waitForTimeout(3500); await page.screenshot({ path: path.join(OUT, '3_outro_camera_move.jpg'), type: 'jpeg', quality: 85 });
  await page.waitForTimeout(6800); await page.screenshot({ path: path.join(OUT, '4_outro_the_end.jpg'), type: 'jpeg', quality: 85 });
} else {
  await page.waitForTimeout(3000);
  const r0 = await page.evaluate(() => window.__RP.renderer().frames); await page.waitForTimeout(1000);
  const r1 = await page.evaluate(() => window.__RP.renderer().frames);
  log(`3D frames rendered during 1 s of outro: ${r1 - r0}`);
  await page.waitForTimeout(8000);
}
const q = await page.evaluate(() => { const v = document.getElementById('introVideo'); const pq = v.getVideoPlaybackQuality(); const g = window.__vf.gaps.slice().sort((a, b) => a - b);
  return { presented: window.__vf.n, dropped: pq.droppedVideoFrames, total: pq.totalVideoFrames, p95gapMs: +g[Math.floor(g.length * 0.95)].toFixed(1), maxGapMs: +g[g.length - 1].toFixed(1), long: window.__vf.long || [], render3D: window.__RP.renderer().calls }; });
log('video smoothness so far', JSON.stringify(q));
await page.waitForFunction(() => window.__RP.store.state === 'PRESENTATION_FINISHED', null, { timeout: 60000 });
log(`PRESENTATION_FINISHED after ${((Date.now() - tOutro) / 1000).toFixed(1)} s of outro (video 15.8 s)`);
await page.screenshot({ path: path.join(OUT, '5_finished.jpg'), type: 'jpeg', quality: 85 });
console.log('history tail:', JSON.stringify(await page.evaluate(() => window.__RP.store.history.slice(-7).map((h) => h.to))));
console.log('errors:', JSON.stringify(errs));
await browser.close(); await server.close();
