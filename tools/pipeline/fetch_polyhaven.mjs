// Download CC0 textures + HDRIs listed in pipeline/polyhaven.json from the Poly Haven public API.
//   node pipeline/fetch_polyhaven.mjs
// -> assets/textures/source/polyhaven/<slug>/<slug>_<map>_<res>.<ext>
// -> assets/textures/source/hdri/<slug>_<res>.hdr
// Skips files already present with matching md5. Writes polyhaven/_fetched.json (record of what/when).
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const SRC = path.resolve(here, '..', '..', 'assets', 'textures', 'source');
const cfg = JSON.parse(fs.readFileSync(path.join(here, 'polyhaven.json'), 'utf8'));
const UA = { 'User-Agent': 'asset-pipeline/1.0' };

const md5 = (buf) => crypto.createHash('md5').update(buf).digest('hex');

async function getJSON(url) {
  const r = await fetch(url, { headers: UA });
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return r.json();
}

async function download(entry, dest) {
  if (fs.existsSync(dest) && md5(fs.readFileSync(dest)) === entry.md5) return 'cached';
  const r = await fetch(entry.url, { headers: UA });
  if (!r.ok) throw new Error(`${entry.url}: HTTP ${r.status}`);
  const buf = Buffer.from(await r.arrayBuffer());
  if (entry.md5 && md5(buf) !== entry.md5) throw new Error(`${entry.url}: md5 mismatch`);
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  fs.writeFileSync(dest, buf);
  return `${(buf.length / 2 ** 20).toFixed(1)} MB`;
}

const record = { fetchedAt: new Date().toISOString(), license: 'CC0 1.0 (polyhaven.com)', textures: {}, hdris: {} };

const t = cfg.textures;
for (const slug of Object.keys(t.assets)) {
  const files = await getJSON(`https://api.polyhaven.com/files/${slug}`);
  record.textures[slug] = { use: t.assets[slug], files: [] };
  for (const map of t.maps) {
    const entry = files[map]?.[t.res]?.[t.format];
    if (!entry) { console.log(`  ! ${slug}: no ${map} ${t.res} ${t.format}`); continue; }
    const dest = path.join(SRC, 'polyhaven', slug, `${slug}_${map}_${t.res}.${t.format}`);
    const st = await download(entry, dest);
    record.textures[slug].files.push(path.relative(SRC, dest).split(path.sep).join('/'));
    console.log(`  ${slug} ${map}: ${st}`);
  }
}

const h = cfg.hdris;
for (const slug of Object.keys(h.assets)) {
  const files = await getJSON(`https://api.polyhaven.com/files/${slug}`);
  record.hdris[slug] = { use: h.assets[slug], files: [] };
  for (const res of h.res) {
    const entry = files.hdri?.[res]?.[h.format];
    if (!entry) { console.log(`  ! ${slug}: no ${res} ${h.format}`); continue; }
    const dest = path.join(SRC, 'hdri', `${slug}_${res}.${h.format}`);
    const st = await download(entry, dest);
    record.hdris[slug].files.push(path.relative(SRC, dest).split(path.sep).join('/'));
    console.log(`  ${slug} ${res}: ${st}`);
  }
}

fs.writeFileSync(path.join(SRC, 'polyhaven', '_fetched.json'), JSON.stringify(record, null, 2));
console.log('done');
