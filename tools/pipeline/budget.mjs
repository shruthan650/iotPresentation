// Budget checker / GLB inspector (plan §10 step 5, §8 budgets).
//
//   node pipeline/budget.mjs <file.glb|dir> [--profile hero_ship|hero_island|kit|parchment|cameras|test] [--json out.json]
//
// Reports per-file: size, triangles (instancing-aware), draw-call estimate, materials,
// textures (dims, mime, est. GPU memory), morph targets, animation clips + channels.
// Exits 1 if any file exceeds its profile budget.
import fs from 'node:fs';
import path from 'node:path';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { MeshoptDecoder } from 'meshoptimizer';

export const PROFILES = {
  // tris = max LOD0 triangles rendered, mb = max GLB size, tex = max texture edge, mats = max materials
  hero_ship:   { tris: 400_000, mb: 18, tex: 4096, mats: 10, draws: 60 },  // raised 12→18 MB (Stage 2c): always-on hero, 4K UASTC colour atlas kept for figurehead/paint fidelity
  hero_island: { tris: 800_000, mb: 18, tex: 4096, mats: 14, draws: 150 },
  island_far:  { tris: 40_000,  mb: 3,  tex: 2048, mats: 10, draws: 14 },  // reuses SHARED kit textures (no extra download)
  kit:         { tris: 300_000, mb: 5,  tex: 2048, mats: 12, draws: 80 },
  parchment:   { tris: 80_000,  mb: 3,  tex: 2048, mats: 4,  draws: 10 },  // 8→10 (Stage 6): TopRod split into its own node (wood/brass/accent) for the hanging mode; hanging draws ≈6
  cameras:     { tris: 0,       mb: 0.2, tex: 0,   mats: 0,  draws: 0 },
  test:        { tris: 10_000,  mb: 2,  tex: 1024, mats: 4,  draws: 10 },
  lookdev:     { tris: 200_000, mb: 30, tex: 1024, mats: 20, draws: 25 },  // Stage 1 material balls (not shipped)
};

function profileFor(file) {
  const b = path.basename(file).toLowerCase();
  if (b.startsWith('shp_')) return 'hero_ship';
  if (b.startsWith('isl_') && b.includes('_far')) return 'island_far';
  if (b.startsWith('isl_')) return 'hero_island';
  if (b.startsWith('env_')) return 'kit';
  if (b.startsWith('prm_')) return 'parchment';
  if (b.startsWith('cameras')) return 'cameras';
  return 'test';
}

function bytesPerPixel(mime) {
  // KTX2 (Basis) transcodes to BC7/ASTC/ETC2 ≈ 1 byte/px; uncompressed RGBA8 = 4.
  return mime === 'image/ktx2' ? 1 : 4;
}

export async function inspectGLB(file) {
  await MeshoptDecoder.ready;
  const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.decoder': MeshoptDecoder });
  const doc = await io.read(file);
  const root = doc.getRoot();

  // instancing-aware triangle count: walk scene nodes
  let tris = 0, draws = 0;
  const meshUse = new Map();
  const lodTris = {};
  for (const scene of root.listScenes()) {
    scene.traverse((node) => {
      const mesh = node.getMesh();
      if (!mesh) return;
      const inst = node.getExtension('EXT_mesh_gpu_instancing');
      let count = 1;
      if (inst) {
        const attr = inst.listAttributes()[0];
        count = attr ? attr.getCount() : 1;
      }
      let meshTris = 0;
      for (const prim of mesh.listPrimitives()) {
        const idx = prim.getIndices();
        const pos = prim.getAttribute('POSITION');
        const n = idx ? idx.getCount() : pos.getCount();
        meshTris += Math.floor(n / 3);
        draws += 1;
      }
      // Only count LOD0 (or non-LOD) nodes toward the rendered-triangle budget.
      const lod = /_LOD(\d)/.exec(node.getName());
      const lodLevel = lod ? Number(lod[1]) : 0;
      lodTris[lodLevel] = (lodTris[lodLevel] || 0) + meshTris * count;
      if (lodLevel === 0) tris += meshTris * count;
      meshUse.set(mesh.getName(), { tris: meshTris, instances: (meshUse.get(mesh.getName())?.instances || 0) + count });
    });
  }

  const morphs = root.listMeshes().flatMap((m) =>
    m.listPrimitives().flatMap((p) => p.listTargets().length ? [{ mesh: m.getName(), targets: p.listTargets().length, names: m.getExtras()?.targetNames || [] }] : []));

  const textures = root.listTextures().map((t) => {
    const size = t.getSize() || [0, 0];
    const mime = t.getMimeType();
    const gpu = size[0] * size[1] * bytesPerPixel(mime) * 4 / 3; // + mip chain
    return { name: t.getName(), mime, size, bytes: t.getImage()?.byteLength || 0, gpuMB: +(gpu / 2 ** 20).toFixed(2) };
  });

  const animations = root.listAnimations().map((a) => {
    let dur = 0;
    const channels = a.listChannels().map((c) => {
      const inp = c.getSampler().getInput();
      dur = Math.max(dur, inp.getMax([0])[0]);
      return `${c.getTargetNode()?.getName()}.${c.getTargetPath()}`;
    });
    return { name: a.getName(), duration: +dur.toFixed(3), channels };
  });

  const materials = root.listMaterials().map((m) => ({
    name: m.getName(), doubleSided: m.getDoubleSided(), alphaMode: m.getAlphaMode(),
    slots: Object.entries({
      bc: m.getBaseColorTexture(), n: m.getNormalTexture(), mr: m.getMetallicRoughnessTexture(),
      ao: m.getOcclusionTexture(), e: m.getEmissiveTexture(),
    }).filter(([, t]) => t).map(([k, t]) => `${k}=${t.getName()}`),
  }));

  return {
    file: path.basename(file),
    sizeMB: +(fs.statSync(file).size / 2 ** 20).toFixed(3),
    extensions: root.listExtensionsUsed().map((e) => e.extensionName),
    tris, lodTris, draws,
    meshes: Object.fromEntries(meshUse),
    morphs, materials, textures,
    textureGpuMB: +textures.reduce((s, t) => s + t.gpuMB, 0).toFixed(2),
    animations,
  };
}

export function checkBudget(info, profileName) {
  const p = PROFILES[profileName];
  const fails = [];
  if (info.tris > p.tris) fails.push(`tris ${info.tris.toLocaleString()} > ${p.tris.toLocaleString()}`);
  if (info.sizeMB > p.mb) fails.push(`size ${info.sizeMB} MB > ${p.mb} MB`);
  if (info.materials.length > p.mats) fails.push(`materials ${info.materials.length} > ${p.mats}`);
  if (info.draws > p.draws) fails.push(`draw calls ~${info.draws} > ${p.draws}`);
  for (const t of info.textures) if (Math.max(...t.size) > p.tex) fails.push(`texture ${t.name} ${t.size.join('x')} > ${p.tex}`);
  return fails;
}

// ---------------------------------------------------------------- CLI
const isMain = (process.argv[1] || '').endsWith('budget.mjs');  // safe when imported (e.g. node -e)
if (isMain) {
  const args = process.argv.slice(2);
  const target = args.find((a) => !a.startsWith('--'));
  const prof = args.includes('--profile') ? args[args.indexOf('--profile') + 1] : null;
  const jsonOut = args.includes('--json') ? args[args.indexOf('--json') + 1] : null;
  if (!target) { console.error('usage: budget.mjs <file.glb|dir> [--profile name] [--json out]'); process.exit(2); }
  const files = fs.statSync(target).isDirectory()
    ? fs.readdirSync(target, { recursive: true }).filter((f) => f.endsWith('.glb')).map((f) => path.join(target, f))
    : [target];
  let failed = false;
  const results = [];
  for (const f of files) {
    const info = await inspectGLB(f);
    const profileName = prof || profileFor(f);
    const fails = checkBudget(info, profileName);
    results.push({ ...info, profile: profileName, budgetFailures: fails });
    console.log(`\n== ${info.file}  [${profileName}]  ${info.sizeMB} MB`);
    console.log(`   tris(LOD0) ${info.tris.toLocaleString()}  byLOD ${JSON.stringify(info.lodTris)}  draws~${info.draws}  extensions ${info.extensions.join(', ') || '-'}`);
    for (const m of info.materials) console.log(`   material  ${m.name}${m.doubleSided ? ' (double-sided)' : ''} ${m.alphaMode} ${m.slots.join(' ')}`);
    console.log(`   textures  ${info.textures.map((t) => `${t.name} ${t.size.join('x')} ${t.mime.split('/')[1]}`).join(', ') || '-'}  gpu≈${info.textureGpuMB} MB`);
    console.log(`   morphs    ${info.morphs.map((m) => `${m.mesh}:${m.targets}[${m.names.join('|')}]`).join(', ') || '-'}`);
    for (const a of info.animations) console.log(`   clip      ${a.name} ${a.duration}s  ${a.channels.join(', ')}`);
    if (fails.length) { failed = true; console.log(`   BUDGET FAIL: ${fails.join('; ')}`); } else console.log('   budget OK');
  }
  if (jsonOut) fs.writeFileSync(jsonOut, JSON.stringify(results, null, 2));
  process.exit(failed ? 1 : 0);
}
