// Underwater life for Fishman Island: reef-fish schools, striped schools, mantas, sharks and bubble columns.
// Driven by glTF node extras on empties in the island GLB (written by islands/fishman.py):
//   extras.rp_fx = "fish_school" | "manta" | "shark" | "bubbles" | "keepout" (sphere no animal enters),  extras.rp_fx_radius = metres
// Web budget: tiny procedural meshes (reef fish ~70 tris, manta ~130, shark ~110), ONE InstancedMesh per kind
// (≤ 5 draw calls for the whole sea life), CPU work = one matrix per animal per frame. Swimming (tail wag / wing
// flap) is a vertex-stage patch on MeshStandardMaterial, so fish keep scene lighting + the underwater fog.
//
//   import { createFish } from '@env/fish.js';
//   const fish = createFish(islandScene);          // null when the scene has no rp_fx spawns
//   if (fish) islandScene.add(fish.group);  …  fish.update(clockSeconds)
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

// ------------------------------------------------------------------ geometry (length 1, head +Z, up +Y)
function tri(points) {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(points.flat(), 3));
  g.computeVertexNormals();
  return g;
}

function finish(parts, bendOf, colorOf) {
  const g = mergeGeometries(parts.map((p) => { const q = p.index ? p.toNonIndexed() : p; q.deleteAttribute('uv'); return q; }));
  const pos = g.attributes.position, n = pos.count;
  const bend = new Float32Array(n), col = new Float32Array(n * 3), v = new THREE.Vector3();
  for (let i = 0; i < n; i++) {
    v.fromBufferAttribute(pos, i);
    bend[i] = bendOf(v);
    const c = colorOf(v); col[i * 3] = c; col[i * 3 + 1] = c; col[i * 3 + 2] = c;
  }
  g.setAttribute('aBend', new THREE.BufferAttribute(bend, 1));
  g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  return g;
}

function reefFishGeometry(striped) {
  const body = new THREE.SphereGeometry(0.5, 10, 7); body.scale(0.32, 0.5, 1.0);
  const tail = tri([[0, 0, -0.42], [0, 0.34, -0.86], [0, 0, -0.68], [0, 0, -0.42], [0, 0, -0.68], [0, -0.34, -0.86]]);
  const fin = tri([[0, 0.23, 0.18], [0, 0.42, -0.04], [0, 0.2, -0.26]]);
  return finish([body, tail, fin],
    (p) => THREE.MathUtils.clamp((0.45 - p.z) / 1.3, 0, 1),
    (p) => {
      let c = p.y < -0.05 ? 1.0 : 0.82;                                  // pale belly, darker back
      if (striped && ((p.z > 0.12 && p.z < 0.24) || (p.z > -0.16 && p.z < -0.05) || p.z < -0.6)) c = 0.08;   // bands
      if (p.z > 0.43) c *= 0.55;                                         // darker snout
      return c;
    });
}

function mantaGeometry() {
  // wing sheet: u ∈ [-1,1] across (span 2), v ∈ [-1,1] along; swept-back diamond with a body hump
  const U = 12, V = 6, verts = [];
  const P = (u, v) => [u * (1 - 0.72 * Math.abs(v)), 0.09 * (1 - u * u) * (1 - v * v), v * 0.55 - 0.18 * u * u];
  for (let j = 0; j < V; j++) for (let i = 0; i < U; i++) {
    const u0 = -1 + 2 * i / U, u1 = -1 + 2 * (i + 1) / U, v0 = -1 + 2 * j / V, v1 = -1 + 2 * (j + 1) / V;
    verts.push(P(u0, v0), P(u1, v0), P(u1, v1), P(u0, v0), P(u1, v1), P(u0, v1));
  }
  const sheet = tri(verts);
  const tail = tri([[-0.02, 0.02, -0.5], [0.02, 0.02, -0.5], [0, 0.0, -1.25]]);
  const horns = tri([[-0.14, 0.03, 0.55], [-0.06, 0.03, 0.5], [-0.12, 0.0, 0.72], [0.14, 0.03, 0.55], [0.12, 0.0, 0.72], [0.06, 0.03, 0.5]]);
  return finish([sheet, tail, horns], (p) => THREE.MathUtils.clamp(Math.abs(p.x), 0, 1), (p) => (p.y > 0.03 ? 0.75 : 0.95));
}

function sharkGeometry() {
  const body = new THREE.SphereGeometry(0.5, 12, 8); body.scale(0.22, 0.26, 1.0);
  const dorsal = tri([[0, 0.11, 0.12], [0, 0.34, -0.04], [0, 0.11, -0.12]]);
  const tail = tri([[0, 0, -0.44], [0, 0.36, -0.72], [0, 0.02, -0.56], [0, 0, -0.44], [0, 0.02, -0.56], [0, -0.18, -0.64]]);
  const pecs = tri([[0.09, -0.06, 0.12], [0.36, -0.16, -0.06], [0.09, -0.06, -0.02], [-0.09, -0.06, 0.12], [-0.09, -0.06, -0.02], [-0.36, -0.16, -0.06]]);
  return finish([body, dorsal, tail, pecs],
    (p) => THREE.MathUtils.clamp((0.35 - p.z) / 1.1, 0, 1),
    (p) => (p.y < -0.04 ? 1.0 : 0.6));                                    // counter-shaded: grey back, white belly
}

// ------------------------------------------------------------------ swimming material
function swimMaterial(mode, amp, freq, extra = {}) {
  const U = { uTime: { value: 0 }, uAmp: { value: amp }, uFreq: { value: freq } };
  const m = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.5, metalness: 0.0, side: THREE.DoubleSide, ...extra });
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, U);
    const motion = mode === 'flap'
      ? 'transformed.y += sin(uTime * uFreq + aPhase) * uAmp * pow(aBend, 1.5);'
      : 'transformed.x += sin(uTime * uFreq + aPhase - aBend * 2.6) * uAmp * aBend * aBend;';
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nattribute float aBend;\nattribute float aPhase;\nuniform float uTime, uAmp, uFreq;')
      .replace('#include <begin_vertex>', `#include <begin_vertex>\n${motion}`);
  };
  m.customProgramCacheKey = () => `rp_swim_${mode}_${amp}_${freq}`;
  m.userData.swim = U;
  return m;
}

function instanced(geo, mat, count, name) {
  const g = geo.clone();
  g.setAttribute('aPhase', new THREE.InstancedBufferAttribute(new Float32Array(count), 1));
  const mesh = new THREE.InstancedMesh(g, mat, count);
  mesh.name = name; mesh.frustumCulled = false;                           // instances span hundreds of metres
  mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  return mesh;
}

// ------------------------------------------------------------------ palettes
const PLAIN = [['#ff8a3d', '#ffb15c'], ['#ffd23f', '#fff07a'], ['#3fa9f5', '#86d6ff'], ['#ff5d73', '#ffa0ae'], ['#9b6bff', '#cbb0ff']];
const STRIPED = [['#ffe14d', '#fff6c2'], ['#f4f4f0', '#ffffff']];

function rng(seed) { let s = seed >>> 0; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }

/** Build the sea life for one island scene (three.js space). Returns null if the scene has no rp_fx spawns. */
export function createFish(root, { seed = 7, density = 1 } = {}) {
  root.updateMatrixWorld(true);
  const inv = new THREE.Matrix4().copy(root.matrixWorld).invert();
  const spawns = [];
  root.traverse((o) => {
    const kind = o.userData?.rp_fx;
    if (!kind) return;
    const p = o.getWorldPosition(new THREE.Vector3()).applyMatrix4(inv);
    spawns.push({ kind, p, r: +o.userData.rp_fx_radius || 20 });
  });
  if (!spawns.some((s) => s.kind !== 'keepout')) return null;
  // keep-out spheres (rp_fx = "keepout", e.g. Fishman's AIR dome): animals are pushed back onto the surface
  const keep = spawns.filter((s) => s.kind === 'keepout');
  const tmpK = new THREE.Vector3();
  const keepOut = (p) => { for (const k of keep) { tmpK.subVectors(p, k.p); const d = tmpK.length(); if (d < k.r) p.copy(k.p).addScaledVector(tmpK, k.r / Math.max(d, 1e-3)); } };
  const R = rng(seed);
  const group = new THREE.Group(); group.name = 'RP_SeaLife';
  const C = new THREE.Color(), dummy = new THREE.Object3D();

  // ---- reef fish (plain + striped schools share the motion code)
  const schools = spawns.filter((s) => s.kind === 'fish_school');
  const fish = { plain: [], striped: [] };
  schools.forEach((s, si) => {
    const striped = si % 3 === 2;
    const pal = striped ? STRIPED[si % STRIPED.length] : PLAIN[si % PLAIN.length];
    const n = Math.round(THREE.MathUtils.clamp(s.r * 2.4, 28, 80) * density);
    const dir = si % 2 ? 1 : -1, speed = 5 + R() * 2;
    for (let i = 0; i < n; i++) {
      (striped ? fish.striped : fish.plain).push({
        s, si, dir, rr: s.r * (0.4 + 0.6 * Math.sqrt(R())), th: R() * Math.PI * 2, y: (R() - 0.5) * s.r * 0.45,
        v: speed * (0.9 + 0.2 * R()), size: 1.4 + R() * 1.1, ph: R() * 6.28, col: C.set(pal[0]).lerp(new THREE.Color(pal[1]), R()).clone(),
      });
    }
  });
  const meshes = [];
  const mkFish = (list, striped) => {
    if (!list.length) return null;
    const m = instanced(reefFishGeometry(striped), swimMaterial('wag', 0.09, 11), list.length, striped ? 'RP_FishStriped' : 'RP_Fish');
    list.forEach((f, i) => { m.setColorAt(i, f.col); m.geometry.attributes.aPhase.setX(i, f.ph); });
    group.add(m); meshes.push(m);
    return m;
  };
  const plainMesh = mkFish(fish.plain, false), stripedMesh = mkFish(fish.striped, true);

  // ---- mantas + sharks: one animal per spawn, circling
  const mantas = spawns.filter((s) => s.kind === 'manta').map((s) => ({ s, th: R() * 6.28, dir: R() < 0.5 ? 1 : -1, v: 3.0, size: 14, ph: R() * 6.28 }));
  const sharks = spawns.filter((s) => s.kind === 'shark').map((s) => ({ s, th: R() * 6.28, dir: R() < 0.5 ? 1 : -1, v: 4.5, size: 12, ph: R() * 6.28 }));
  let mantaMesh = null, sharkMesh = null;
  if (mantas.length) {
    mantaMesh = instanced(mantaGeometry(), swimMaterial('flap', 0.28, 1.5), mantas.length, 'RP_Manta');
    mantas.forEach((a, i) => { mantaMesh.setColorAt(i, C.set('#2f3d55')); mantaMesh.geometry.attributes.aPhase.setX(i, a.ph); });
    group.add(mantaMesh); meshes.push(mantaMesh);
  }
  if (sharks.length) {
    sharkMesh = instanced(sharkGeometry(), swimMaterial('wag', 0.05, 3.2), sharks.length, 'RP_Shark');
    sharks.forEach((a, i) => { sharkMesh.setColorAt(i, C.set('#8fa6b8')); sharkMesh.geometry.attributes.aPhase.setX(i, a.ph); });
    group.add(sharkMesh); meshes.push(sharkMesh);
  }

  // ---- bubble columns (rise, wobble, grow; wrap at the top)
  const cols = spawns.filter((s) => s.kind === 'bubbles');
  const bubbles = [];
  cols.forEach((s) => { for (let i = 0; i < 28; i++) bubbles.push({ s, off: R() * 70, v: 4 + R() * 3, jx: (R() - 0.5) * 4, jz: (R() - 0.5) * 4, ph: R() * 6.28, size: 0.35 + R() * 0.5 }); });
  let bubbleMesh = null;
  if (bubbles.length) {
    const bm = new THREE.MeshStandardMaterial({ color: '#e8f8ff', emissive: '#7fc8ff', emissiveIntensity: 0.25, roughness: 0.1, transparent: true, opacity: 0.4, depthWrite: false });
    bubbleMesh = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(0.5, 1), bm, bubbles.length);
    bubbleMesh.name = 'RP_Bubbles'; bubbleMesh.frustumCulled = false; bubbleMesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    group.add(bubbleMesh); meshes.push(bubbleMesh);
  }
  meshes.forEach((m) => { if (m.instanceColor) m.instanceColor.needsUpdate = true; });

  // ---- per-frame motion
  const drift = new THREE.Vector3();
  function circle(m, list, t, roll) {
    list.forEach((a, i) => {
      const th = a.th + a.dir * a.v * t / a.s.r;
      dummy.position.set(a.s.p.x + Math.cos(th) * a.s.r, a.s.p.y + Math.sin(t * 0.25 + a.ph) * 3, a.s.p.z + Math.sin(th) * a.s.r);
      const tx = -Math.sin(th) * a.dir, tz = Math.cos(th) * a.dir;
      keepOut(dummy.position);
      dummy.rotation.set(0, Math.atan2(tx, tz), roll * a.dir, 'YXZ');
      dummy.scale.setScalar(a.size); dummy.updateMatrix(); m.setMatrixAt(i, dummy.matrix);
    });
    m.instanceMatrix.needsUpdate = true;
  }
  function update(t) {
    for (const m of meshes) if (m.material.userData.swim) m.material.userData.swim.uTime.value = t;
    for (const [m, list] of [[plainMesh, fish.plain], [stripedMesh, fish.striped]]) {
      if (!m) continue;
      list.forEach((f, i) => {
        const s = f.s, k = f.si * 1.7;
        drift.set(Math.sin(t * 0.07 + k) * s.r * 0.5, Math.sin(t * 0.11 + k) * s.r * 0.12, Math.cos(t * 0.05 + k) * s.r * 0.5);
        const th = f.th + f.dir * f.v * t / f.rr;
        dummy.position.set(s.p.x + drift.x + Math.cos(th) * f.rr, s.p.y + drift.y + f.y + Math.sin(t * 0.6 + f.ph) * 1.2, s.p.z + drift.z + Math.sin(th) * f.rr);
        const tx = -Math.sin(th) * f.dir, tz = Math.cos(th) * f.dir;
        keepOut(dummy.position);
        dummy.rotation.set(0, Math.atan2(tx, tz), 0);
        dummy.scale.setScalar(f.size); dummy.updateMatrix(); m.setMatrixAt(i, dummy.matrix);
      });
      m.instanceMatrix.needsUpdate = true;
    }
    if (mantaMesh) circle(mantaMesh, mantas, t, -0.22);
    if (sharkMesh) circle(sharkMesh, sharks, t, -0.12);
    if (bubbleMesh) {
      bubbles.forEach((b, i) => {
        const h = (b.off + t * b.v) % 70;
        dummy.position.set(b.s.p.x + b.jx + Math.sin(t * 2 + b.ph) * 0.6, b.s.p.y + h, b.s.p.z + b.jz + Math.cos(t * 1.7 + b.ph) * 0.6);
        dummy.rotation.set(0, 0, 0); dummy.scale.setScalar(b.size * (1 + h / 70)); dummy.updateMatrix(); bubbleMesh.setMatrixAt(i, dummy.matrix);
      });
      bubbleMesh.instanceMatrix.needsUpdate = true;
    }
  }
  update(0);
  const count = fish.plain.length + fish.striped.length + mantas.length + sharks.length;
  return { group, update, count, bubbles: bubbles.length };
}
