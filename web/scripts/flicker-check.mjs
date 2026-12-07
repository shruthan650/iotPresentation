// Real-time flicker check: open a scroll (?jump=N) and screenshot it every 100 ms for ~9 s, then report the largest
// frame-to-frame change (a one-frame "rolled scroll" flash shows up as a huge spike).
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import { chromium } from 'playwright-core';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const N = +process.argv[2] || 5;
const server = await createServer({ configFile: path.join(ROOT, 'vite.config.js'), logLevel: 'error' }); await server.listen();
const base = server.resolvedUrls.local[0].replace(/\/$/, '');
const browser = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true, args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11', '--force_high_performance_gpu'] });
const page = await browser.newPage({ viewport: { width: 640, height: 360 } });
await page.goto(`${base}/?jump=${N}`); await page.waitForTimeout(800); await page.keyboard.press('Enter');
await page.waitForFunction(() => window.__RP.store.state === 'READY_TO_PRESENT', null, { timeout: 240000 });
await page.locator('#btnView').click();
await page.waitForFunction(() => !document.getElementById('deckBar').hidden, null, { timeout: 60000 });
await page.waitForTimeout(1500);
// sample the open scroll's bottom-rod bone (closest to the camera) every rendered frame for 9 s
const r = await page.evaluate(() => new Promise((resolve) => {
  const sc = window.__RP.scene(); const cam = sc.children.find(() => false);
  const rods = []; sc.traverse((o) => { if (o.isBone && o.name === 'PRM_RodBottom') rods.push(o); });
  const camPos = window.__RP.cameraPos();
  const V = (o) => { const v = o.getWorldPosition(o.position.clone()); return v; };
  rods.sort((a, b) => V(a).distanceTo(camPos) - V(b).distanceTo(camPos));
  const rod = rods[0], ys = []; const t0 = performance.now();
  (function f() { ys.push(V(rod).y); if (performance.now() - t0 < 9000) requestAnimationFrame(f); else resolve({ n: ys.length, min: Math.min(...ys), max: Math.max(...ys), jumps: ys.slice(1).map((y, k) => Math.abs(y - ys[k])).sort((a, b) => b - a).slice(0, 3) }); })();
}));
console.log(`frames ${r.n} · rod height range ${(r.max - r.min).toFixed(3)} m · biggest frame-to-frame jumps ${r.jumps.map((x) => x.toFixed(3)).join(', ')} m · ${r.jumps[0] > 0.5 ? 'FLASH DETECTED' : 'no flash'}`);
await browser.close(); await server.close();
