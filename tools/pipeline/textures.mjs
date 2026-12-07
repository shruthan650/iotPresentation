// Publish standalone runtime textures (not embedded in a GLB) as KTX2.
//   node pipeline/textures.mjs
// Entries: [source PNG (relative to assets/textures/source), web output (relative to assets/exports/web), mode, colour, size]
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { findToktx } from './optimize.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const ASSETS = path.resolve(here, '..', '..', 'assets');
const ENTRIES = [
  ['kit/T_KIT_Water_N.png', 'environment/textures/T_ENV_Water_N.ktx2', 'uastc', 'linear', 1024],
  ['kit/T_KIT_Foam_MASK.png', 'environment/textures/T_ENV_Foam_MASK.ktx2', 'uastc', 'linear', 1024],
  ['kit/T_ENV_Waterfall_MASK.png', 'environment/textures/T_ENV_Waterfall_MASK.ktx2', 'uastc', 'linear', null],
  ['kit/T_ENV_Mist_MASK.png', 'environment/textures/T_ENV_Mist_MASK.ktx2', 'uastc', 'linear', null],
];

const toktx = findToktx();
if (!toktx) { console.error('toktx not found'); process.exit(1); }
for (const [src, dst, mode, oetf, size] of ENTRIES) {
  const s = path.join(ASSETS, 'textures', 'source', src);
  const d = path.join(ASSETS, 'exports', 'web', dst);
  fs.mkdirSync(path.dirname(d), { recursive: true });
  const args = ['--t2', '--genmipmap', '--assign_oetf', oetf];
  if (size) args.push('--resize', `${size}x${size}`);
  if (mode === 'uastc') args.push('--encode', 'uastc', '--uastc_quality', '2', '--zcmp', '18');
  else args.push('--encode', 'etc1s', '--clevel', '2', '--qlevel', '160');
  execFileSync(toktx, [...args, d, s], { stdio: 'pipe' });
  console.log(`${src} -> ${dst} (${(fs.statSync(d).size / 1024).toFixed(0)} KB, ${mode})`);
}
