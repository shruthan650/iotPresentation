// Runtime material swap shared by the asset viewer (main.js) and the animatic (animatic.js) — the same mechanism the
// website uses: a mesh (or its parent) whose glTF node extras carry rp_runtime_material gets the matching shader.
//
//   const rt = await createRuntime(ktx2, preset);      // once per page (shared shader instances + clocks)
//   const swapped = await rt.apply(root, { slide });   // per loaded glTF scene; slide = optional draw fn for parchments
//   rt.update(t);                                      // every frame
//
// Tags: waterfall, waterfall_pool, cloud, moon, lava, bubble_thinfilm, lightshaft, kelp_sway, parchment, rainbow.
import * as THREE from 'three';

export async function createRuntime(ktx2, preset) {
  const { createWaterfallMaterials, applyRuntimeMaterials } = await import('./waterfall.js');
  const mask = await ktx2.loadAsync('/assets/exports/web/environment/textures/T_ENV_Waterfall_MASK.ktx2');
  const wf = createWaterfallMaterials(mask, preset);
  const cloudMat = preset ? (await import('./clouds.js')).cloudMaterial(preset) : null;
  const mats = { rainbow: null, lava: null, bubble: null, shaft: null };
  let kelpU = null;

  // parchmentUniforms: shared content uniforms (parchment.js makeContentUniforms) — the website drives every scroll
  // from one slide texture pair instead of a canvas per scroll.
  async function apply(root, { slide = null, parchmentUniforms = null } = {}) {
    let has = false;
    root.traverse((o) => { if (o.userData?.rp_runtime_material) has = true; });
    if (!has) return [];
    const swapped = applyRuntimeMaterials(root, wf);
    const meshes = [];
    root.traverse((o) => { if (o.isMesh) meshes.push(o); });
    for (const o of meshes) {
      const tag = o.userData.rp_runtime_material ?? o.parent?.userData?.rp_runtime_material;
      if (tag === 'cloud' && cloudMat) { o.material = cloudMat; swapped.push(o.name); }
      else if (tag === 'moon') {
        o.material = (await import('./moons.js')).moonMaterial(o.material.map, preset); swapped.push(o.name);
      } else if (tag === 'lava') {
        mats.lava ??= (await import('./lava.js')).lavaMaterial();
        o.material = mats.lava; swapped.push(o.name);
      } else if (tag === 'bubble_thinfilm') {
        mats.bubble ??= (await import('./bubble.js')).bubbleMaterial(preset);
        o.material = mats.bubble; o.renderOrder = 4; swapped.push(o.name);
      } else if (tag === 'lightshaft') {
        mats.shaft ??= (await import('./lightshaft.js')).lightShaftMaterial();
        o.material = mats.shaft; o.renderOrder = 5; swapped.push(o.name);
      } else if (tag === 'kelp_sway') {
        const k = await import('./kelp.js'); kelpU = k.kelpUniforms;
        o.material = k.applyKelpSway(o.material); swapped.push(o.name);
      } else if (tag === 'parchment') {
        const pm = await import('./parchment.js');
        o.material = parchmentUniforms
          ? pm.applyParchmentContent(o, o.material, parchmentUniforms.uContent.value, { uniforms: parchmentUniforms })
          : pm.applyParchmentContent(o, o.material, pm.makeSlideTexture(slide || pm.drawTestSlide));
        swapped.push(o.name);
      } else if (tag === 'rainbow') {
        mats.rainbow ??= (await import('./rainbow.js')).rainbowMaterial();
        o.material = mats.rainbow; o.renderOrder = 3; swapped.push(o.name);
      }
    }
    return swapped;
  }

  function update(t) {
    wf.update(t);
    for (const m of Object.values(mats)) if (m) m.uniforms.uTime.value = t;
    if (kelpU) kelpU.uTime.value = t;
  }

  return { apply, update, wf, cloudMat, mats };
}

/** Resolve rp_instance_of spawn empties (trees, corals) into InstancedMeshes from kit GLB scenes (LOD0). */
export function resolveSpawns(root, kitScenes) {
  const protos = new Map();
  for (const ks of kitScenes) {
    ks.updateMatrixWorld(true);
    ks.traverse((o) => {
      const m = /^(ENV_(Tree|Coral)_[A-Za-z]+_[A-Z])_LOD0$/.exec(o.name);
      if (!m || protos.has(m[1])) return;
      const inv = new THREE.Matrix4().copy(o.matrixWorld).invert();
      const parts = [];
      o.traverse((c) => { if (c.isMesh) parts.push({ mesh: c, rel: new THREE.Matrix4().multiplyMatrices(inv, c.matrixWorld) }); });
      if (parts.length) protos.set(m[1], parts);
    });
  }
  root.updateMatrixWorld(true);
  const groups = new Map();
  root.traverse((o) => {
    const kind = o.userData?.rp_instance_of;
    if (!kind) return;
    if (!groups.has(kind)) groups.set(kind, []);
    groups.get(kind).push(o.matrixWorld.clone());
  });
  const out = new THREE.Group(); out.name = 'RP_Spawns';
  const tmp = new THREE.Matrix4();
  let count = 0, missing = [];
  for (const [kind, mats] of groups) {
    const parts = protos.get(kind);
    if (!parts) { missing.push(kind); continue; }
    for (const { mesh, rel } of parts) {
      const im = new THREE.InstancedMesh(mesh.geometry, mesh.material, mats.length);
      mats.forEach((m, i) => im.setMatrixAt(i, tmp.multiplyMatrices(m, rel)));
      im.instanceMatrix.needsUpdate = true;
      im.computeBoundingSphere();
      im.name = `${kind}_Inst`;
      out.add(im);
    }
    count += mats.length;
  }
  return { group: out, count, missing };
}
