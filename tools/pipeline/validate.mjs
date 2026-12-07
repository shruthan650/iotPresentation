// Three.js validation runner (plan §12).
//
//   node pipeline/validate.mjs <web.glb|dir> [--views threequarter,front,side,top] [--out <dir>]
//
// Starts the viewer (Vite), opens each GLB in real Chrome (GPU-accelerated headless),
// and records: load errors, geometry/triangle/draw counts, bbox (scale/orientation),
// texture loading + estimated GPU memory, every animation clip (bound + actually animating),
// LOD groups, frame time, GL renderer string. Screenshots per view and per clip mid-pose.
// Writes <out>/<asset>/report.json + PNGs. Exit 1 if any asset fails a hard check.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import { chromium } from 'playwright-core';

const here = path.dirname(fileURLToPath(import.meta.url));
const TOOLS = path.resolve(here, '..');
const ASSETS = path.resolve(TOOLS, '..', 'assets');
const CHROME = [
  process.env.CHROME_PATH,
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
].filter(Boolean).find((p) => fs.existsSync(p));

const args = process.argv.slice(2);
const target = args.find((a) => !a.startsWith('--') && !/^(threequarter|front|side|back|top)/.test(a));
const views = (args.includes('--views') ? args[args.indexOf('--views') + 1] : 'threequarter,front,side,top').split(',');
const outRoot = args.includes('--out') ? path.resolve(args[args.indexOf('--out') + 1]) : path.join(ASSETS, 'blender', 'renders', 'validation');
// --preset-shots day,twilight : extra screenshots lit by lighting presets, framed by the GLB's own camera,
// at 1600x900 (same as Blender lookdev renders) for side-by-side comparison.
const presetShots = args.includes('--preset-shots') ? args[args.indexOf('--preset-shots') + 1].split(',') : [];
if (!target) { console.error('usage: validate.mjs <web.glb|dir> [--views a,b] [--out dir]'); process.exit(2); }

const files = fs.statSync(target).isDirectory()
  ? fs.readdirSync(target, { recursive: true }).filter((f) => f.endsWith('.glb')).map((f) => path.resolve(target, f))
  : [path.resolve(target)];

const server = await createServer({ configFile: path.join(TOOLS, 'viewer', 'vite.config.js'), logLevel: 'error' });
await server.listen();
const base = server.resolvedUrls.local[0].replace(/\/$/, '');

const browser = await chromium.launch({
  executablePath: CHROME,
  headless: true,
  args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11', '--enable-webgl', '--enable-unsafe-swiftshader'],
});

let anyFail = false;
const summary = [];
for (const f of files) {
  const rel = path.relative(ASSETS, f).split(path.sep).join('/');
  const name = path.basename(f, '.glb');
  const outDir = path.join(outRoot, name);
  fs.mkdirSync(outDir, { recursive: true });

  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  const consoleMsgs = [];
  page.on('console', (m) => { if (['error', 'warning'].includes(m.type())) consoleMsgs.push(`${m.type()}: ${m.text()}`); });
  page.on('pageerror', (e) => consoleMsgs.push(`pageerror: ${e.message}`));

  const url = `${base}/index.html?file=/assets/${rel}&hud=0`;
  await page.goto(url);
  let info;
  try {
    info = await page.evaluate(() => window.__RP.ready);
  } catch (e) {
    info = null;
    consoleMsgs.push(`load failed: ${e.message}`);
  }

  const shots = [];
  const fails = [];
  if (info) {
    for (const v of views) {
      await page.evaluate((vv) => window.__RP.setView(vv), v);
      const p = path.join(outDir, `view_${v}.png`);
      await page.screenshot({ path: p });
      shots.push(path.relative(ASSETS, p));
    }
    await page.evaluate(() => window.__RP.setView('threequarter'));
    for (const c of info.clips) {
      await page.evaluate(({ n, t }) => window.__RP.poseClip(n, t), { n: c.name, t: c.duration / 2 });
      const p = path.join(outDir, `clip_${c.name}.png`);
      await page.screenshot({ path: p });
      shots.push(path.relative(ASSETS, p));
    }
    info.frameMs = await page.evaluate(() => window.__RP.frameTime(90));
    info.pageErrors = await page.evaluate(() => window.__RP.errors);

    // camera-only assets (cameras.glb) legitimately carry no geometry; they must carry cameras + animated clips instead
    const cameraOnly = info.triangles === 0 && info.cameras > 0 && info.clips.length > 0;
    if (info.triangles === 0 && !cameraOnly) fails.push('no geometry');
    if (info.textures.missing.length) fails.push(`missing textures: ${info.textures.missing.join(', ')}`);
    for (const c of info.clips) {
      if (c.unbound.length) fails.push(`clip ${c.name}: unbound tracks ${c.unbound.join(', ')}`);
      if (!c.animates) fails.push(`clip ${c.name}: tracks are constant (does not animate)`);
    }
    const sz = info.bbox.size;
    if (!cameraOnly && (Math.max(...sz) > 5000 || Math.max(...sz) < 0.01)) fails.push(`suspicious scale: bbox ${sz.join('x')} m`);
  } else {
    fails.push('failed to load');
  }
  const hardErrors = consoleMsgs.filter((m) => /error/i.test(m) && !/GPU stall|WebGL-|swiftshader/i.test(m));
  if (hardErrors.length) fails.push(...hardErrors.map((m) => `console ${m}`));

  for (const preset of presetShots) {
    const pp = await browser.newPage({ viewport: { width: 1600, height: 900 } });
    pp.on('pageerror', (e) => fails.push(`preset ${preset}: ${e.message}`));
    await pp.goto(`${base}/index.html?file=/assets/${rel}&hud=0&human=0&ground=1&cam=gltf&preset=${preset}`);
    try {
      await pp.evaluate(() => window.__RP.ready);
      await pp.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
      const p = path.join(outDir, `preset_${preset}.png`);
      await pp.screenshot({ path: p });
      shots.push(path.relative(ASSETS, p));
    } catch (e) {
      fails.push(`preset ${preset}: ${e.message}`);
    }
    await pp.close();
  }

  const report = { asset: rel, info, consoleMsgs, screenshots: shots, fails, pass: fails.length === 0, validatedAt: new Date().toISOString() };
  fs.writeFileSync(path.join(outDir, 'report.json'), JSON.stringify(report, null, 2));
  await page.close();

  if (fails.length) anyFail = true;
  summary.push(report);
  console.log(`\n== ${rel}  ${fails.length ? 'FAIL' : 'PASS'}`);
  if (info) {
    console.log(`   gl: ${info.glRenderer}`);
    console.log(`   load ${info.loadMs} ms | tris ${info.triangles.toLocaleString()} | draws ${info.drawCalls} | meshes ${info.meshes} (instanced ${info.instancedMeshes}, morph ${info.morphMeshes}) | frame ${info.frameMs} ms`);
    console.log(`   bbox size ${info.bbox.size.join(' x ')} m  min ${info.bbox.min.join(',')}  max ${info.bbox.max.join(',')}`);
    console.log(`   textures ${info.textures.list.map((t) => `${t.name} ${t.w}x${t.h}${t.compressed ? ' ktx2' : ''}`).join(', ') || '-'}  gpu≈${info.textures.gpuMB} MB`);
    console.log(`   materials ${info.materials.join(', ')}`);
    for (const c of info.clips) console.log(`   clip ${c.name} ${c.duration}s tracks=${c.tracks} animates=${c.animates} unbound=${c.unbound.length}`);
    if (info.lods.length) console.log(`   LOD groups ${info.lods.map((l) => `${l.name}[${l.levels}]`).join(', ')}`);
  }
  for (const x of fails) console.log(`   ! ${x}`);
  console.log(`   screenshots -> ${path.relative(process.cwd(), outDir)}`);
}

await browser.close();
await server.close();
fs.writeFileSync(path.join(outRoot, 'summary.json'), JSON.stringify(summary.map((s) => ({ asset: s.asset, pass: s.pass, fails: s.fails })), null, 2));
process.exit(anyFail ? 1 : 0);
