// Screenshot the environment lookdev page (sky/ocean/clouds) per preset x view, with frozen time.
//   node pipeline/env_shots.mjs [--presets day,haze,painterly,twilight] [--views low,deck,aerial,clouds] [--t 20] [--ship]
// -> assets/blender/renders/stage1/env/<preset>_<view>.png + env_report.json
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import { chromium } from 'playwright-core';

const here = path.dirname(fileURLToPath(import.meta.url));
const TOOLS = path.resolve(here, '..');
const OUT = path.resolve(TOOLS, '..', 'assets', 'blender', 'renders', 'stage1', 'env');
const a = process.argv.slice(2);
const opt = (k, d) => (a.includes(k) ? a[a.indexOf(k) + 1] : d);
const presets = opt('--presets', 'day,haze,painterly,twilight').split(',');
const views = opt('--views', 'low,deck,aerial,clouds').split(',');
const t = +opt('--t', '20');
const shipQ = a.includes('--ship') ? '&ship=1' : '';
const prefix = a.includes('--ship') ? 'ship_' : '';
fs.mkdirSync(OUT, { recursive: true });

const server = await createServer({ configFile: path.join(TOOLS, 'viewer', 'vite.config.js'), logLevel: 'error' });
await server.listen();
const base = server.resolvedUrls.local[0].replace(/\/$/, '');
const CHROME = ['C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'].find((p) => fs.existsSync(p));
const browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11'] });

const report = [];
let fail = false;
for (const p of presets) {
  const page = await browser.newPage({ viewport: { width: 1600, height: 900 } });
  const msgs = [];
  page.on('console', (m) => { if (m.type() === 'error') msgs.push(m.text()); });
  page.on('pageerror', (e) => msgs.push(e.message));
  await page.goto(`${base}/environment.html?preset=${p}&t=${t}&hud=0&view=${views[0]}${shipQ}`);
  let info = null;
  try { info = await page.evaluate(() => window.__RP.ready); } catch (e) { msgs.push(`ready: ${e.message}`); }
  const shots = {};
  if (info) {
    for (const v of views) {
      await page.evaluate((vv) => window.__RP.setView(vv), v);
      const f = path.join(OUT, `${prefix}${p}_${v}.png`);
      await page.screenshot({ path: f });
      shots[v] = path.basename(f);
    }
    info.frameMs = await page.evaluate(() => window.__RP.frameTime(60));
  }
  const ok = !!info && msgs.length === 0;
  if (!ok) fail = true;
  report.push({ preset: p, ok, info, errors: msgs, shots });
  console.log(`${ok ? 'PASS' : 'FAIL'} ${p}  ${info ? `draws ${info.drawCalls} tris ${info.triangles} residual ${info.maxSampleResidual_m} m frame ${info.frameMs} ms` : ''}`);
  msgs.forEach((m) => console.log('   ! ' + m.slice(0, 400)));
  await page.close();
}
fs.writeFileSync(path.join(OUT, 'env_report.json'), JSON.stringify(report, null, 2));
await browser.close();
await server.close();
process.exit(fail ? 1 : 0);
