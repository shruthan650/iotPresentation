// Final turntable + LOD distance check for a web GLB (Stage 2e review gate).
//   node pipeline/turntable.mjs <web.glb> [--preset day] [--out dir]
// -> <out>/turn_<az>.png (8 azimuths), lod_<dist>m.png + turntable_report.json (rendered tris per distance)
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import { chromium } from 'playwright-core';

const here = path.dirname(fileURLToPath(import.meta.url));
const TOOLS = path.resolve(here, '..');
const ASSETS = path.resolve(TOOLS, '..', 'assets');
const a = process.argv.slice(2);
const file = path.resolve(a.find((x) => x.endsWith('.glb')));
const preset = a.includes('--preset') ? a[a.indexOf('--preset') + 1] : 'day';
const name = path.basename(file, '.glb');
const out = a.includes('--out') ? path.resolve(a[a.indexOf('--out') + 1]) : path.join(ASSETS, 'blender', 'renders', 'turntable', name);
fs.mkdirSync(out, { recursive: true });

const server = await createServer({ configFile: path.join(TOOLS, 'viewer', 'vite.config.js'), logLevel: 'error' });
await server.listen();
const base = server.resolvedUrls.local[0].replace(/\/$/, '');
const CHROME = ['C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'].find((p) => fs.existsSync(p));
const browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11'] });
const page = await browser.newPage({ viewport: { width: 960, height: 720 } });
const errors = [];
page.on('pageerror', (e) => errors.push(e.message));
const rel = path.relative(ASSETS, file).split(path.sep).join('/');
await page.goto(`${base}/index.html?file=/assets/${rel}&hud=0&human=0&preset=${preset}&ground=1`);
const info = await page.evaluate(() => window.__RP.ready);

const report = { asset: rel, preset, turntable: [], lod: [], errors };
for (let az = 0; az < 360; az += 45) {
  const r = await page.evaluate((x) => window.__RP.orbit(x, 14), az);
  const f = path.join(out, `turn_${String(az).padStart(3, '0')}.png`);
  await page.screenshot({ path: f });
  report.turntable.push({ az, ...r, file: path.basename(f) });
}
for (const d of [40, 120, 320]) {
  const r = await page.evaluate((dd) => window.__RP.orbit(315, 12, dd), d);
  const f = path.join(out, `lod_${d}m.png`);
  await page.screenshot({ path: f });
  report.lod.push({ distance: d, ...r, file: path.basename(f) });
  console.log(`LOD @ ${d} m: rendered tris ${r.triangles.toLocaleString()}, draw calls ${r.calls}`);
}
report.frameMs = await page.evaluate(() => window.__RP.frameTime(60));
report.loadMs = info.loadMs;
fs.writeFileSync(path.join(out, 'turntable_report.json'), JSON.stringify(report, null, 2));
console.log(`turntable: ${report.turntable.length} views, errors ${errors.length}, load ${info.loadMs} ms -> ${out}`);
await browser.close();
await server.close();
process.exit(errors.length ? 1 : 0);
