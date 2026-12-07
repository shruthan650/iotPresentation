// One-command asset build:  generate (.blend) -> export (raw GLB) -> optimize (web GLB) -> budget -> validate
//
//   node pipeline/build.mjs <asset-id> [--skip-generate] [--skip-post] [--skip-validate]
//   node pipeline/build.mjs --all
//
// Asset ids and paths live in pipeline/assets.json.
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { optimize } from './optimize.mjs';
import { inspectGLB, checkBudget } from './budget.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const ASSETS = path.resolve(here, '..', '..', 'assets');
const BLENDER = process.env.BLENDER || 'C:\\Program Files\\Blender Foundation\\Blender 5.3\\blender.exe';
const manifest = JSON.parse(fs.readFileSync(path.join(here, 'assets.json'), 'utf8'));

const args = process.argv.slice(2);
const ids = args.includes('--all') ? Object.keys(manifest).filter((k) => !k.startsWith('$')) : args.filter((a) => !a.startsWith('--'));
if (!ids.length) { console.error(`usage: build.mjs <id...>|--all   ids: ${Object.keys(manifest).filter((k) => !k.startsWith('$')).join(', ')}`); process.exit(2); }

function blender(blendArgs, label) {
  const t0 = Date.now();
  const r = spawnSync(BLENDER, blendArgs, { encoding: 'utf8', maxBuffer: 64 * 2 ** 20 });
  const out = (r.stdout || '') + (r.stderr || '');
  const rpLines = out.split(/\r?\n/).filter((l) => /\[RP\]|Traceback|Error:|WARNING/.test(l));
  console.log(`-- ${label} (${((Date.now() - t0) / 1000).toFixed(1)} s)`);
  rpLines.forEach((l) => console.log('   ' + l));
  if (r.status !== 0 || /Traceback/.test(out)) {
    console.log(out.split(/\r?\n/).slice(-40).join('\n'));
    throw new Error(`${label} failed (exit ${r.status})`);
  }
  if (/LINT: \d+ problem/.test(out)) throw new Error(`${label}: lint problems (see above)`);
}

let failed = false;
for (const id of ids) {
  const a = manifest[id];
  if (!a) { console.error(`unknown asset id '${id}'`); failed = true; continue; }
  const P = (p) => path.join(ASSETS, p);
  console.log(`\n=========== ${id}`);
  try {
    if (!args.includes('--skip-generate')) blender(['-b', '--factory-startup', '-P', P(a.script)], 'generate');
    // optional post step run on the generated .blend (e.g. ship atlas bake)
    if (a.post && !args.includes('--skip-post')) {
      for (const step of [].concat(a.post)) blender(['-b', P(a.blend), '-P', P(step), '--', ...(a.postArgs || [])], `post ${path.basename(step)}`);
    }
    blender(['-b', P(a.blend), '-P', P('blender/scripts/export/export_glb.py'), '--', a.collection, P(a.raw), ...(a.animMode ? ['--anim-mode', a.animMode] : [])], 'export');
    const r = await optimize(P(a.raw), P(a.web), { hero: !!a.hero, textures: a.textures || {}, meshoptLevel: a.meshopt || 'medium', externalTextures: a.externalTextures || null, webQuant: a.webQuant || null });
    console.log(`-- optimize  ${(r.before / 1024).toFixed(0)} KB -> ${(r.after / 1024).toFixed(0)} KB`);
    r.notes.forEach((n) => console.log('   ' + n));
    const info = await inspectGLB(P(a.web));
    const fails = checkBudget(info, a.profile || 'test');
    console.log(`-- budget [${a.profile || 'test'}] tris ${info.tris.toLocaleString()} draws~${info.draws} mats ${info.materials.length} ${fails.length ? 'FAIL: ' + fails.join('; ') : 'OK'}`);
    if (fails.length) failed = true;
    if (!args.includes('--skip-validate')) {
      const v = spawnSync(process.execPath, [path.join(here, 'validate.mjs'), P(a.web)], { stdio: 'inherit' });
      if (v.status !== 0) failed = true;
    }
  } catch (e) {
    console.error(`!! ${id}: ${e.message}`);
    failed = true;
  }
}
process.exit(failed ? 1 : 0);
