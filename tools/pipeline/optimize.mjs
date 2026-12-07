// Web optimization pass (plan §10 step 2).
//
//   node pipeline/optimize.mjs <raw.glb> <web.glb> [--hero] [--no-ktx2] [--no-meshopt]
//
// dedup → prune → weld → (keep EXT_mesh_gpu_instancing) → meshopt (quantize + compress)
// → KTX2 via toktx:  normals + packed ORM = UASTC (linear) ; baseColor = UASTC if --hero else ETC1S (sRGB)
//                    emissive = ETC1S (sRGB)
// If toktx is not installed the KTX2 step is SKIPPED and the output is flagged as not web-final.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS, KHRTextureBasisu, KHRTextureTransform } from '@gltf-transform/extensions';
import { dedup, prune, weld, meshopt } from '@gltf-transform/functions';
import { MeshoptEncoder, MeshoptDecoder } from 'meshoptimizer';

const TOKTX_CANDIDATES = [
  process.env.TOKTX,
  'C:\\Program Files\\KTX-Software\\bin\\toktx.exe',
  path.join(os.homedir(), 'Tools', 'KTX-Software', 'bin', 'toktx.exe'),
  'toktx',
].filter(Boolean);

export function findToktx() {
  for (const c of TOKTX_CANDIDATES) {
    try { execFileSync(c, ['--version'], { stdio: 'pipe' }); return c; } catch { /* next */ }
  }
  return null;
}

function slotsOf(doc, texture) {
  const slots = new Set();
  for (const mat of doc.getRoot().listMaterials()) {
    if (mat.getBaseColorTexture() === texture) slots.add('baseColor');
    if (mat.getEmissiveTexture() === texture) slots.add('emissive');
    if (mat.getNormalTexture() === texture) slots.add('normal');
    if (mat.getOcclusionTexture() === texture) slots.add('occlusion');
    if (mat.getMetallicRoughnessTexture() === texture) slots.add('metallicRoughness');
  }
  return slots;
}

function encodeKTX2(toktx, texture, slots, hero, tmp, opts = {}) {
  const srgb = slots.has('baseColor') || slots.has('emissive');
  // ETC1S stores luminance + low-precision chroma: fine for colour, but it bleeds UNCORRELATED packed
  // data channels into each other (verified: ORM metal channel picked up AO/roughness detail -> metallic
  // speckle on wood). So normals AND packed ORM/occlusion/metalRough always use UASTC.
  const packedData = slots.has('metallicRoughness') || slots.has('occlusion');
  let uastc = slots.has('normal') || packedData || (hero && slots.has('baseColor'));
  // per-asset rules from assets.json: [{ match: "regex on texture name", max, encode: "uastc"|"etc1s", rdo }]
  const rule = (opts.rules || []).find((r) => new RegExp(r.match).test(texture.getName() || ''));
  if (rule?.encode === 'etc1s' && !packedData && !slots.has('normal')) uastc = false;  // never ETC1S for data maps
  if (rule?.encode === 'uastc') uastc = true;
  const ext = texture.getMimeType() === 'image/jpeg' ? '.jpg' : '.png';
  const src = path.join(tmp, `in${ext}`);
  const dst = path.join(tmp, 'out.ktx2');
  fs.writeFileSync(src, texture.getImage());
  const args = ['--t2', '--genmipmap', '--assign_oetf', srgb ? 'srgb' : 'linear'];
  // per-asset caps: data maps (normal / packed ORM) rarely need the colour map's resolution
  const size = texture.getSize() || [0, 0];
  let cap = slots.has('normal') ? opts.normalMax : (packedData ? opts.ormMax : (slots.has('baseColor') ? opts.colorMax : null));
  if (rule?.max) cap = cap ? Math.min(cap, rule.max) : rule.max;
  if (cap && Math.max(...size) > cap) args.push('--resize', `${cap}x${cap}`);
  if (uastc) {
    args.push('--encode', 'uastc', '--uastc_quality', '2');
    // RDO trades a little quality for much better zstd compression (lower lambda for normals)
    const rdo = rule?.rdo ?? opts.rdo;
    if (rdo) args.push('--uastc_rdo_l', String(slots.has('normal') ? Math.min(rdo, 1.0) : rdo));
    args.push('--zcmp', '18');
  }
  else args.push('--encode', 'etc1s', '--clevel', '2', '--qlevel', '160');
  // NOTE: never pass toktx --normal_mode: it repacks normals as RGB=X, A=Y, but Three.js
  // samples normal maps from .rgb (verified: produced streaky garbage normals in the viewer).
  args.push(dst, src);
  execFileSync(toktx, args, { stdio: 'pipe' });
  texture.setImage(new Uint8Array(fs.readFileSync(dst))).setMimeType('image/ktx2');
  if (texture.getURI()) texture.setURI(texture.getURI().replace(/\.(png|jpe?g)$/i, '.ktx2'));
  return uastc ? 'uastc' : 'etc1s';
}

/**
 * World-tiled UVs (kit textures, UV in metres / tile) leave [0,1], so gltf-transform's quantize() SKIPS them and
 * they ship as float32. KHR_mesh_quantization also allows NON-normalized int16 TEXCOORD: store round(uv·step) and
 * put ONE uniform KHR_texture_transform scale (1/step) on every texture of the affected materials. Materials that
 * share a UV accessor form one group with one step; UVs are re-centred by whole tiles first (REPEAT samplers). Also drops TANGENT (three.js derives the TBN from screen-space derivatives
 * when it is absent; GLTFLoader flips normalScale.y accordingly). Meshes on nodes tagged rp_runtime_material keep
 * raw float UVs (their runtime shaders read them directly).
 *   opts = { maxStep: 256, minStep: 128 (precision floor: ≤ 1/256-tile rounding), dropTangents: true }
 */
function quantizeTiledUVs(doc, opts, notes) {
  const root = doc.getRoot();
  const runtimeMeshes = new Set();
  for (const n of root.listNodes()) {
    const tagged = (x) => x && x.getExtras && x.getExtras()?.rp_runtime_material;
    if (n.getMesh() && (tagged(n) || tagged(n.getParentNode?.()))) runtimeMeshes.add(n.getMesh());
  }
  const texInfos = (m) => [m.getBaseColorTextureInfo(), m.getNormalTextureInfo(), m.getOcclusionTextureInfo(),
    m.getMetallicRoughnessTextureInfo(), m.getEmissiveTextureInfo()].filter((ti, i) => ti && [m.getBaseColorTexture(),
    m.getNormalTexture(), m.getOcclusionTexture(), m.getMetallicRoughnessTexture(), m.getEmissiveTexture()][i]);
  let prims = [];
  const blocked = new Set();                                         // materials also used by prims we must NOT touch
  for (const mesh of root.listMeshes()) {
    if (runtimeMeshes.has(mesh)) continue;
    for (const p of mesh.listPrimitives()) {
      const m = p.getMaterial(), uv = p.getAttribute('TEXCOORD_0');
      if (!m || !texInfos(m).length) continue;
      if (!uv || uv.getComponentSize() < 4 || p.getAttribute('TEXCOORD_1')) { blocked.add(m); continue; }
      prims.push(p);
    }
  }
  prims = prims.filter((p) => !blocked.has(p.getMaterial()));
  if (!prims.length) return;
  // 1) group materials that SHARE a UV accessor (merged meshes split per material reuse one vertex stream) —
  //    a group gets one step and every accessor is converted exactly once (no duplicated streams)
  const parent = new Map();
  const find = (m) => { while (parent.get(m) !== m) m = parent.get(m); return m; };
  const union = (a, b) => { parent.set(find(a), find(b)); };
  const accMats = new Map();
  for (const p of prims) {
    const m = p.getMaterial(), a = p.getAttribute('TEXCOORD_0');
    if (!parent.has(m)) parent.set(m, m);
    if (!accMats.has(a)) accMats.set(a, new Set());
    accMats.get(a).add(m);
  }
  for (const ms of accMats.values()) { const [first, ...rest] = [...ms]; for (const m of rest) union(first, m); }
  const groups = new Map();                                          // root material → { mats:Set, accs:Set, prims:[] }
  for (const p of prims) {
    const g = find(p.getMaterial());
    if (!groups.has(g)) groups.set(g, { mats: new Set(), accs: new Set(), prims: [] });
    const G = groups.get(g); G.mats.add(p.getMaterial()); G.accs.add(p.getAttribute('TEXCOORD_0')); G.prims.push(p);
  }
  const ext = doc.createExtension(KHRTextureTransform);
  const report = [];
  let verts = 0, tangents = 0, skipped = 0;
  for (const G of groups.values()) {
    // 2) re-centre each accessor by a WHOLE number of tiles (invisible: every kit sampler is REPEAT)
    const shift = new Map();
    let anyTiled = false;
    for (const a of G.accs) {
      const arr = a.getArray(); const lo = [Infinity, Infinity], hi = [-Infinity, -Infinity];
      for (let i = 0; i < arr.length; i += 2) for (const k of [0, 1]) { lo[k] = Math.min(lo[k], arr[i + k]); hi[k] = Math.max(hi[k], arr[i + k]); }
      const inUnit = lo[0] >= 0 && lo[1] >= 0 && hi[0] <= 1 && hi[1] <= 1;
      if (!inUnit) anyTiled = true;
      shift.set(a, inUnit ? [0, 0] : [Math.round((lo[0] + hi[0]) / 2), Math.round((lo[1] + hi[1]) / 2)]);
    }
    if (!anyTiled) continue;                                         // pure atlas group → quantize()'s normalized u16
    // 3) one step per group: largest power of two in [minStep, maxStep] keeping |uv·step| inside int16
    let maxAbs = 0;
    for (const a of G.accs) {
      const arr = a.getArray(), [du, dv] = shift.get(a);
      for (let i = 0; i < arr.length; i += 2) maxAbs = Math.max(maxAbs, Math.abs(arr[i] - du), Math.abs(arr[i + 1] - dv));
    }
    let step = opts.maxStep || 256;
    while (step > (opts.minStep || 128) && maxAbs * step > 32000) step /= 2;
    if (maxAbs * step > 32000) { skipped++; continue; }              // beyond the precision floor: keep float
    const conv = new Map();
    for (const a of G.accs) {
      const arr = a.getArray(), [du, dv] = shift.get(a), out = new Int16Array(arr.length);
      for (let i = 0; i < arr.length; i += 2) { out[i] = Math.round((arr[i] - du) * step); out[i + 1] = Math.round((arr[i + 1] - dv) * step); }
      conv.set(a, a.clone().setArray(out).setNormalized(false)); verts += arr.length / 2;
    }
    for (const p of G.prims) {
      p.setAttribute('TEXCOORD_0', conv.get(p.getAttribute('TEXCOORD_0')));
      if (opts.dropTangents !== false && p.getAttribute('TANGENT')) { p.setAttribute('TANGENT', null); tangents++; }
    }
    for (const m of G.mats) {
      for (const ti of texInfos(m)) {
        const prev = ti.getExtension('KHR_texture_transform');
        const s = prev ? prev.getScale() : [1, 1];
        ti.setExtension('KHR_texture_transform', ext.createTransform().setScale([s[0] / step, s[1] / step])
          .setOffset(prev ? prev.getOffset() : [0, 0]).setRotation(prev ? prev.getRotation() : 0));
      }
    }
    for (const a of G.accs) if (!a.listParents().some((x) => x !== root)) a.dispose();
    report.push(`${[...G.mats].map((m) => m.getName().replace('M_ENV_', '')).join('+')}:1/${step}`);
  }
  // TANGENT is useless wherever the material has no normal map (e.g. alpha-card leaves) — drop it there too; and an
  // UNTEXTURED material never samples its UVs (prune keeps them when the file also has runtime-shader meshes)
  let uvDropped = 0;
  for (const mesh of root.listMeshes()) {
    if (runtimeMeshes.has(mesh)) continue;
    for (const p of mesh.listPrimitives()) {
      const m = p.getMaterial();
      if (opts.dropTangents !== false && p.getAttribute('TANGENT') && !m?.getNormalTexture()) { p.setAttribute('TANGENT', null); tangents++; }
      if (m && !texInfos(m).length) {
        for (const sem of p.listSemantics()) if (sem.startsWith('TEXCOORD_')) { p.setAttribute(sem, null); uvDropped++; }
      }
    }
  }
  if (uvDropped) report.push(`(${uvDropped} unused UV sets removed)`);
  notes.push(`uv-quant: ${verts.toLocaleString()} UVs → int16, tangents dropped on ${tangents} prims; steps ${report.join(' ')}${skipped ? `; ${skipped} material(s) kept float (range)` : ''}`);
}

export async function optimize(input, output, { hero = false, ktx2 = true, compress = true, textures = {}, meshoptLevel = 'medium', externalTextures = null, webQuant = null } = {}) {
  await Promise.all([MeshoptEncoder.ready, MeshoptDecoder.ready]);
  const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({
    'meshopt.encoder': MeshoptEncoder, 'meshopt.decoder': MeshoptDecoder,
  });
  const doc = await io.read(input);
  const before = fs.statSync(input).size;

  // Meshes driven by runtime shaders (extras.rp_runtime_material: waterfalls, bubble…) need their UVs even
  // though no glTF texture references them; prune's default would strip them (verified: invisible falls).
  const hasRuntime = doc.getRoot().listNodes().some((n) => n.getExtras()?.rp_runtime_material);
  await doc.transform(dedup(), prune({ keepExtras: true, keepAttributes: hasRuntime }), weld());

  const notes = [];
  if (webQuant) quantizeTiledUVs(doc, webQuant, notes);
  if (ktx2) {
    const toktx = findToktx();
    if (!toktx) {
      notes.push('KTX2 SKIPPED: toktx not found (install KTX-Software). Output is NOT web-final.');
    } else {
      const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'rp-ktx-'));
      for (const tex of doc.getRoot().listTextures()) {
        if (tex.getMimeType() === 'image/ktx2') continue;
        const mode = encodeKTX2(toktx, tex, slotsOf(doc, tex), hero, tmp, textures);
        notes.push(`ktx2 ${mode}: ${tex.getName()}`);
      }
      fs.rmSync(tmp, { recursive: true, force: true });
      doc.createExtension(KHRTextureBasisu).setRequired(true);
    }
  }

  if (compress) {
    await doc.transform(meshopt({ encoder: MeshoptEncoder, level: meshoptLevel }));
    // Quantization moves meshes of animated nodes onto a new unnamed child node (to hold the
    // dequantize transform) and retargets morph-weight channels to it. Name those children so
    // clip bindings and debugging stay readable in Three.js.
    for (const node of doc.getRoot().listNodes()) {
      for (const child of node.listChildren()) {
        if (!child.getName() && child.getMesh()) child.setName(`${node.getName()}_Mesh`);
      }
    }
  }

  fs.mkdirSync(path.dirname(output), { recursive: true });
  if (externalTextures?.match) {
    const notesExt = await writeGLBExternal(io, doc, output, externalTextures);
    notes.push(...notesExt);
  } else {
    await io.write(output, doc);
  }
  const after = fs.statSync(output).size;
  return { input, output, before, after, notes };
}

/**
 * Write a GLB whose matching textures are EXTERNAL shared files (e.g. the tileable kit textures used by
 * rocks, trees and every island) so the browser downloads each once and caches it across assets.
 * rules = { match: "regex on texture name", dir: "textures/kit" (relative to assets/exports/web) }.
 * The glTF spec allows image URIs inside a GLB; Three's GLTFLoader resolves them relative to the GLB.
 */
async function writeGLBExternal(io, doc, output, rules) {
  const WEB = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..', 'assets', 'exports', 'web');
  const sharedDir = path.join(WEB, rules.dir);
  fs.mkdirSync(sharedDir, { recursive: true });
  const re = new RegExp(rules.match);
  const notes = [];
  const externalUris = new Set();
  for (const tex of doc.getRoot().listTextures()) {
    if (!re.test(tex.getName() || '')) continue;
    const ext = tex.getMimeType() === 'image/ktx2' ? '.ktx2' : tex.getMimeType() === 'image/png' ? '.png' : '.jpg';
    const file = path.join(sharedDir, `${tex.getName()}${ext}`);
    fs.writeFileSync(file, tex.getImage());
    const uri = path.relative(path.dirname(output), file).split(path.sep).join('/');
    tex.setURI(uri);
    externalUris.add(uri);
    notes.push(`external: ${tex.getName()}${ext}`);
  }
  const base = path.basename(output, '.glb');
  const { json, resources } = await io.writeJSON(doc, { format: 'glb', basename: base });
  // main buffer → BIN chunk; shared images stay external; any OTHER image (e.g. an asset-specific
  // impostor atlas, which writeJSON gave an auto URI) is embedded into BIN as a bufferView.
  let bin = new Uint8Array(0);
  if (json.buffers?.length) {
    const b0 = json.buffers[0];
    if (b0.uri && resources[b0.uri]) { bin = resources[b0.uri]; delete b0.uri; }
  }
  const parts = [bin];
  let length = bin.length;
  json.bufferViews = json.bufferViews || [];
  const MIME = { '.ktx2': 'image/ktx2', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp' };
  for (const img of json.images || []) {
    if (!img.uri || externalUris.has(img.uri)) continue;
    const bytes = resources[img.uri];
    if (!bytes) throw new Error(`embedded image ${img.uri} has no data`);
    const padLen = (4 - (length % 4)) % 4;
    if (padLen) { parts.push(new Uint8Array(padLen)); length += padLen; }
    json.bufferViews.push({ buffer: 0, byteOffset: length, byteLength: bytes.length });
    img.bufferView = json.bufferViews.length - 1;
    img.mimeType = MIME[path.extname(img.uri).toLowerCase()] || 'application/octet-stream';
    delete img.uri;
    parts.push(bytes); length += bytes.length;
  }
  if (parts.length > 1) {
    bin = new Uint8Array(length);
    let o = 0;
    for (const p of parts) { bin.set(p, o); o += p.length; }
  }
  if (json.buffers?.length) json.buffers[0].byteLength = bin.length;
  else if (bin.length) json.buffers = [{ byteLength: bin.length }];
  const enc = new TextEncoder();
  let jsonBytes = enc.encode(JSON.stringify(json));
  const pad = (n) => (4 - (n % 4)) % 4;
  const jsonPad = new Uint8Array(jsonBytes.length + pad(jsonBytes.length)).fill(0x20); jsonPad.set(jsonBytes);
  const binPad = new Uint8Array(bin.length + pad(bin.length)); binPad.set(bin);
  const total = 12 + 8 + jsonPad.length + (binPad.length ? 8 + binPad.length : 0);
  const out = Buffer.alloc(total);
  out.writeUInt32LE(0x46546c67, 0); out.writeUInt32LE(2, 4); out.writeUInt32LE(total, 8);
  out.writeUInt32LE(jsonPad.length, 12); out.writeUInt32LE(0x4e4f534a, 16); Buffer.from(jsonPad).copy(out, 20);
  if (binPad.length) {
    const o = 20 + jsonPad.length;
    out.writeUInt32LE(binPad.length, o); out.writeUInt32LE(0x004e4942, o + 4); Buffer.from(binPad).copy(out, o + 8);
  }
  fs.writeFileSync(output, out);
  return notes;
}

// ---------------------------------------------------------------- CLI
if (process.argv[1].endsWith('optimize.mjs')) {
  const a = process.argv.slice(2);
  const [input, output] = a.filter((x) => !x.startsWith('--'));
  if (!input || !output) { console.error('usage: optimize.mjs <raw.glb> <web.glb> [--hero] [--no-ktx2] [--no-meshopt]'); process.exit(2); }
  const r = await optimize(input, output, { hero: a.includes('--hero'), ktx2: !a.includes('--no-ktx2'), compress: !a.includes('--no-meshopt') });
  console.log(`${path.basename(input)}: ${(r.before / 1024).toFixed(1)} KB -> ${(r.after / 1024).toFixed(1)} KB`);
  for (const n of r.notes) console.log(`  ${n}`);
}
