// Quick smoke check: start the flow and capture screenshots at given seconds (dev aid).
//   node scripts/smoke.mjs [seconds,…] [--fast]
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import { chromium } from 'playwright-core';

const here = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(here, '..');
const OUT = path.join(ROOT, 'test-output', 'smoke'); fs.mkdirSync(OUT, { recursive: true });
const times = (process.argv[2] || '3,8').split(',').map(Number);
const fast = process.argv.includes('--fast');
const server = await createServer({ configFile: path.join(ROOT, 'vite.config.js'), logLevel: 'error' });
await server.listen();
const base = server.resolvedUrls.local[0].replace(/\/$/, '');
const browser = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true,
  args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11', '--force_high_performance_gpu', '--autoplay-policy=no-user-gesture-required'] });
const page = await browser.newPage({ viewport: { width: 1600, height: 900 } });
const errs = [];
page.on('pageerror', (e) => errs.push(e.message));
page.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errs.push(`${m.type()}: ${m.text()}`); });
await page.goto(`${base}/?fast=${fast ? 1 : 0}`);
await page.waitForTimeout(1000);
await page.keyboard.press('Enter');
await page.waitForFunction(() => window.__RP.store.state === 'OPENING_CINEMATIC', null, { timeout: 600000 });
const t0 = Date.now();
for (const t of times) {
  const dt = t * 1000 - (Date.now() - t0); if (dt > 0) await page.waitForTimeout(dt);
  const s = await page.evaluate(() => ({ state: window.__RP.store.state, r: window.__RP.renderer() }));
  await page.screenshot({ path: path.join(OUT, `t${String(t).padStart(3, '0')}.jpg`), type: 'jpeg', quality: 80 });
  console.log(t, JSON.stringify(s));
}
console.log('errors:', JSON.stringify(errs.slice(0, 10)));
await browser.close(); await server.close();
