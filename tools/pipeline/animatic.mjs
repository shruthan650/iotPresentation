// Stage 6 animatic capture (deterministic, frame by frame) from tools/viewer/animatic.html.
//
//   node pipeline/animatic.mjs [--fps 12] [--size 960x540] [--shots-only] [--from s] [--to s]
//
// Writes assets/blender/renders/stage6/:
//   shots/<nn>_<entry>.jpg     one frame per timeline entry (65 % through the entry)
//   animatic_contact.png       contact sheet of those frames (labelled)
//   animatic.avi               MJPEG AVI of the whole route (plays in VLC / Windows Media Player / browsers via VLC)
//   animatic_report.json       timings, per-island spawn counts, page errors
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import { chromium } from 'playwright-core';

const here = path.dirname(fileURLToPath(import.meta.url));
const TOOLS = path.resolve(here, '..');
const OUT = path.resolve(TOOLS, '..', 'assets', 'blender', 'renders', 'stage6');
const args = process.argv.slice(2);
const opt = (k, d) => (args.includes(k) ? args[args.indexOf(k) + 1] : d);
const fps = +opt('--fps', 12);
const [W, H] = opt('--size', '960x540').split('x').map(Number);
const shotsOnly = args.includes('--shots-only');
const CHROME = ['C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', 'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe']
  .find((p) => fs.existsSync(p));

fs.mkdirSync(path.join(OUT, 'shots'), { recursive: true });
const server = await createServer({ configFile: path.join(TOOLS, 'viewer', 'vite.config.js'), logLevel: 'error' });
await server.listen();
const base = server.resolvedUrls.local[0].replace(/\/$/, '');
const browser = await chromium.launch({ executablePath: CHROME, headless: true,
  args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11', '--enable-webgl', ...(args.includes('--dgpu') ? ['--force_high_performance_gpu'] : [])] });
const page = await browser.newPage({ viewport: { width: W, height: H } });
const consoleMsgs = [];
page.on('console', (m) => { if (['error', 'warning'].includes(m.type())) consoleMsgs.push(`${m.type()}: ${m.text()}`); });
page.on('pageerror', (e) => consoleMsgs.push(`pageerror: ${e.message}`));
const t0 = Date.now();
await page.goto(`${base}/animatic.html?capture=1&ui=0`);
const info = await page.evaluate(() => window.__RP.ready);
const loadS = (Date.now() - t0) / 1000;
const { duration, timeline } = await page.evaluate(() => ({ duration: window.__RP.duration, timeline: window.__RP.timeline }));
console.log(`animatic loaded in ${loadS.toFixed(1)} s · ${duration.toFixed(1)} s · ${timeline.length} entries`, JSON.stringify(info));

// ---- optional: stills at given times (--stills 120.5,126 --stills-dir <dir>) then exit
if (args.includes('--stills')) {
  const dir = path.resolve(opt('--stills-dir', path.join(OUT, 'stills'))); fs.mkdirSync(dir, { recursive: true });
  for (const t of opt('--stills', '').split(',').map(Number)) {
    const cur = await page.evaluate((tt) => window.__RP.renderAt(tt), t);
    fs.writeFileSync(path.join(dir, `t${t.toFixed(2).padStart(7, '0')}.jpg`), await page.screenshot({ type: 'jpeg', quality: 88 }));
    console.log(t, JSON.stringify(cur));
  }
  await browser.close(); await server.close(); process.exit(0);
}
// ---- optional: performance sweep (--perf): GPU frame time + draw calls + memory at the middle of every timeline entry
if (args.includes('--perf')) {
  const res = [];
  for (const e of timeline) res.push(await page.evaluate(([tt]) => window.__RP.perf(tt, 40), [e.t0 + e.dur * 0.5]));
  const ms = res.map((r) => r.ms).sort((a, b) => a - b);
  const summary = { size: [W, H], entries: res.length, medianMs: ms[Math.floor(ms.length / 2)], p90Ms: ms[Math.floor(ms.length * 0.9)], maxMs: ms[ms.length - 1],
    maxCalls: Math.max(...res.map((r) => r.calls)), maxTriangles: Math.max(...res.map((r) => r.triangles)),
    maxGeometries: Math.max(...res.map((r) => r.geometries)), maxTextures: Math.max(...res.map((r) => r.textures)),
    programs: Math.max(...res.map((r) => r.programs || 0)), heapMB: Math.max(...res.map((r) => r.heapMB || 0)), loadSeconds: loadS,
    gl: await page.evaluate(() => { const g = document.querySelector('canvas').getContext('webgl2'); const d = g.getExtension('WEBGL_debug_renderer_info'); return d ? g.getParameter(d.UNMASKED_RENDERER_WEBGL) : 'unknown'; }) };
  const outDir = path.resolve(TOOLS, '..', 'assets', 'blender', 'renders', 'stage7'); fs.mkdirSync(outDir, { recursive: true });
  fs.writeFileSync(path.join(outDir, 'perf_report.json'), JSON.stringify({ summary, perEntry: res }, null, 1));
  console.log(JSON.stringify(summary));
  for (const r of res) console.log(`  ${r.entry.padEnd(20)} ${String(r.ms).padStart(6)} ms  ${String(r.calls).padStart(4)} calls  ${r.triangles.toLocaleString().padStart(10)} tris`);
  await browser.close(); await server.close(); process.exit(0);
}
// ---- one frame per shot + contact sheet
const shots = [];
for (const [i, e] of (args.includes('--skip-shots') ? [] : timeline.entries())) {
  const t = e.t0 + e.dur * 0.65;
  const cur = await page.evaluate((tt) => window.__RP.renderAt(tt), t);
  const file = path.join(OUT, 'shots', `${String(i).padStart(2, '0')}_${e.name}.jpg`);
  fs.writeFileSync(file, await page.screenshot({ type: 'jpeg', quality: 85 }));
  shots.push({ i, name: e.name, cam: e.cam, t: +t.toFixed(2), file: path.basename(file), underwater: cur.underwater });
}
if (shots.length) {
const cells = shots.map((s) => `<figure><img src="data:image/jpeg;base64,${fs.readFileSync(path.join(OUT, 'shots', s.file)).toString('base64')}"><figcaption>${s.i} · ${s.name} · ${s.cam} · ${s.t}s</figcaption></figure>`).join('');
const sheet = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
await sheet.setContent(`<html><body style="margin:0;background:#141210;font:12px Georgia,serif;color:#f3e6c8">
<h2 style="margin:10px 14px">Roger Pirates — route animatic · ${timeline.length} shots · ${duration.toFixed(0)} s</h2>
<div style="display:grid;grid-template-columns:repeat(5,1fr);gap:6px;padding:0 10px 10px">${cells}</div>
<style>figure{margin:0}img{width:100%;display:block;border:1px solid #3a2a1e}figcaption{padding:2px 0 4px}</style></body></html>`);
await sheet.screenshot({ path: path.join(OUT, 'animatic_contact.png'), fullPage: true });
await sheet.close();
console.log(`shots + contact sheet → ${OUT}`);
}

// ---- full frame sequence → MJPEG AVI
let frames = 0, aviBytes = 0, wall = 0;
if (!shotsOnly) {
  const from = +opt('--from', 0), to = Math.min(+opt('--to', duration), duration);
  const n = Math.floor((to - from) * fps);
  // frames go to disk as they are captured (resumable: existing frames are skipped). A screenshot that times out
  // (Chrome/GPU stall on the heavy Elbaf frames) is retried once, then the page is reloaded and the frame redone.
  const FR = path.join(OUT, '_frames'); fs.mkdirSync(FR, { recursive: true });
  const fname = (f) => path.join(FR, `f${String(f).padStart(5, '0')}.jpg`);
  const tStart = Date.now();
  let reloads = 0;
  for (let f = 0; f < n; f++) {
    if (fs.existsSync(fname(f))) continue;
    for (let attempt = 0; ; attempt++) {
      try {
        await page.evaluate((tt) => window.__RP.renderAt(tt), from + f / fps);
        fs.writeFileSync(fname(f), await page.screenshot({ type: 'jpeg', quality: 78, timeout: 20000 }));
        break;
      } catch (err) {
        if (attempt >= 3) throw err;
        console.log(`  frame ${f}: ${err.name} → ${attempt === 0 ? 'retry' : 'reload page'}`);
        if (attempt >= 1) { reloads++; await page.goto(`${base}/animatic.html?capture=1&ui=0`); await page.evaluate(() => window.__RP.ready); }
      }
    }
    if (f % 120 === 0) console.log(`  frame ${f}/${n} (${((Date.now() - tStart) / 1000).toFixed(0)} s)`);
  }
  const jpgs = Array.from({ length: n }, (_, f) => fs.readFileSync(fname(f)));
  console.log(`  page reloads: ${reloads}`);
  wall = (Date.now() - tStart) / 1000;
  const avi = mjpegAvi(jpgs, W, H, fps);
  fs.writeFileSync(path.join(OUT, 'animatic.avi'), avi);
  frames = jpgs.length; aviBytes = avi.length;
  fs.rmSync(FR, { recursive: true, force: true });
  console.log(`animatic.avi: ${frames} frames @ ${fps} fps, ${(avi.length / 1e6).toFixed(1)} MB, captured in ${wall.toFixed(0)} s`);
}
const pageErrors = await page.evaluate(() => window.__RP.errors);
fs.writeFileSync(path.join(OUT, 'animatic_report.json'), JSON.stringify({ duration, fps, size: [W, H], loadSeconds: loadS, info,
  shots, frames, aviMB: +(aviBytes / 1e6).toFixed(2), captureSeconds: wall, pageErrors, consoleMsgs: consoleMsgs.slice(0, 40) }, null, 1));
await browser.close(); await server.close();
process.exit(pageErrors.length ? 1 : 0);

// Minimal RIFF/AVI 1.0 writer: one MJPEG video stream, every frame a keyframe, idx1 index.
function mjpegAvi(jpgs, w, h, rate) {
  const u32 = (v) => { const b = Buffer.alloc(4); b.writeUInt32LE(v >>> 0); return b; };
  const fcc = (s) => Buffer.from(s, 'ascii');
  const chunk = (id, data) => Buffer.concat([fcc(id), u32(data.length), data, data.length % 2 ? Buffer.alloc(1) : Buffer.alloc(0)]);
  const list = (type, parts) => { const body = Buffer.concat([fcc(type), ...parts]); return Buffer.concat([fcc('LIST'), u32(body.length), body]); };
  const maxSz = Math.max(...jpgs.map((j) => j.length));
  const avih = Buffer.alloc(56);
  avih.writeUInt32LE(Math.round(1e6 / rate), 0); avih.writeUInt32LE(maxSz * rate, 4); avih.writeUInt32LE(0x10, 12);
  avih.writeUInt32LE(jpgs.length, 16); avih.writeUInt32LE(1, 24); avih.writeUInt32LE(maxSz, 28); avih.writeUInt32LE(w, 32); avih.writeUInt32LE(h, 36);
  const strh = Buffer.alloc(56);
  fcc('vids').copy(strh, 0); fcc('MJPG').copy(strh, 4); strh.writeUInt32LE(1, 20); strh.writeUInt32LE(rate, 24);
  strh.writeUInt32LE(jpgs.length, 32); strh.writeUInt32LE(maxSz, 36); strh.writeInt32LE(-1, 40);
  strh.writeInt16LE(w, 52); strh.writeInt16LE(h, 54);
  const strf = Buffer.alloc(40);
  strf.writeUInt32LE(40, 0); strf.writeInt32LE(w, 4); strf.writeInt32LE(h, 8); strf.writeUInt16LE(1, 12); strf.writeUInt16LE(24, 14);
  fcc('MJPG').copy(strf, 16); strf.writeUInt32LE(w * h * 3, 20);
  const hdrl = list('hdrl', [chunk('avih', avih), list('strl', [chunk('strh', strh), chunk('strf', strf)])]);
  const movi = []; const idx = []; let off = 4;                     // offsets relative to the 'movi' fourcc
  for (const j of jpgs) {
    const c = chunk('00dc', j); movi.push(c);
    const e = Buffer.alloc(16); fcc('00dc').copy(e, 0); e.writeUInt32LE(0x10, 4); e.writeUInt32LE(off, 8); e.writeUInt32LE(j.length, 12);
    idx.push(e); off += c.length;
  }
  const body = Buffer.concat([fcc('AVI '), hdrl, list('movi', movi), chunk('idx1', Buffer.concat(idx))]);
  return Buffer.concat([fcc('RIFF'), u32(body.length), body]);
}
