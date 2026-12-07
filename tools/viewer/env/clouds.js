// Instanced cumulus clouds from env_clouds.glb (COLOR_0 = baked self-occlusion × base→crown gradient, see
// assets/blender/scripts/env/make_clouds.py). Semi-real shading (user choice 2026-11-21):
//   soft physical wrap terminator for the sun, hemisphere sky ambient (bases stay grey whatever the sun does),
//   procedural micro-billows (derivative bump from 2-octave value noise in object space → cauliflower texture
//   at zero triangle cost; uDetail = 0 turns it off), backlit silver lining, fog, and the dithered near-camera
//   fade that lets the camera fly THROUGH clouds (opening cloud reveal).
// Shared by the sky kit AND island meshes tagged rp_runtime_material="cloud" (Skypiea cloud sea, Elbaf banks).
import * as THREE from 'three';

export function cloudMaterial(preset, { detail = 1 } = {}) {
  const uniforms = THREE.UniformsUtils.merge([THREE.UniformsLib.fog, {
    uSunDir: { value: new THREE.Vector3(...preset.sun_dir_three).normalize() },
    uSunColor: { value: new THREE.Color(preset.sun_color) },
    uShadow: { value: new THREE.Color(preset.sky.zenith).lerp(new THREE.Color(preset.sky.horizon), 0.45) },
    uSunIntensity: { value: 1.0 },
    uFadeNear: { value: 25 },
    uFadeFar: { value: 120 },
    uDetail: { value: detail },          // micro-billow strength (0 = off, e.g. low-end GPUs)
    uBillow: { value: 0.16 },           // billow frequency in object metres (≈ 6 m cells)
  }]);
  return new THREE.ShaderMaterial({
    name: 'M_ENV_Cloud_Runtime',
    uniforms,
    vertexColors: true,
    fog: true,
    extensions: { derivatives: true },
    vertexShader: /* glsl */ `
#include <common>
#include <color_pars_vertex>
#include <fog_pars_vertex>
varying vec3 vN;
varying vec3 vW;
varying vec3 vL;
void main() {
  #include <color_vertex>
  #include <beginnormal_vertex>
  #include <defaultnormal_vertex>
  #include <begin_vertex>
  #include <project_vertex>
  vL = position;                                   // object space: billows stick to the cloud
  vec4 wp = vec4(transformed, 1.0);
  #ifdef USE_INSTANCING
  wp = instanceMatrix * wp;
  vL += instanceMatrix[3].xyz * 0.013;             // de-correlate instances that share a mesh
  #endif
  wp = modelMatrix * wp;
  vW = wp.xyz;
  vN = normalize(inverseTransformDirection(transformedNormal, viewMatrix));
  #include <fog_vertex>
}`,
    fragmentShader: /* glsl */ `
#include <common>
#include <color_pars_fragment>
#include <fog_pars_fragment>
uniform vec3 uSunDir, uSunColor, uShadow;
uniform float uSunIntensity, uFadeNear, uFadeFar, uDetail, uBillow;
varying vec3 vN;
varying vec3 vW;
varying vec3 vL;
float h31(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float vnoise(vec3 x) {
  vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(h31(i), h31(i + vec3(1,0,0)), f.x), mix(h31(i + vec3(0,1,0)), h31(i + vec3(1,1,0)), f.x), f.y),
             mix(mix(h31(i + vec3(0,0,1)), h31(i + vec3(1,0,1)), f.x), mix(h31(i + vec3(0,1,1)), h31(i + vec3(1,1,1)), f.x), f.y), f.z);
}
// derivative bump (Mikkelsen surface-gradient), one height sample per pixel
vec3 bump(vec3 pos, vec3 N, float h) {
  vec3 dpx = dFdx(pos), dpy = dFdy(pos);
  float dhx = dFdx(h), dhy = dFdy(h);
  vec3 r1 = cross(dpy, N), r2 = cross(N, dpx);
  float det = dot(dpx, r1);
  vec3 g = sign(det) * (dhx * r1 + dhy * r2);
  return normalize(abs(det) * N - g);
}
void main() {
  vec3 N = normalize(vN);
  vec3 V = normalize(cameraPosition - vW);
  float dist = length(cameraPosition - vW);
  float keep = smoothstep(uFadeNear, uFadeFar, dist);              // near-camera dithered fade (fly-through)
  if (keep < 1.0) {
    float n = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
    if (n > keep) discard;
  }
  float occl = 1.0;
  if (uDetail > 0.001) {
    // puffy billows: rounded cells (1 - |n|) + a finer octave; fades out with distance (no shimmer far away)
    vec3 p = vL * uBillow;
    float b = 1.0 - abs(vnoise(p) * 2.0 - 1.0);
    float b2 = vnoise(p * 2.3 + 7.1);
    float fade = uDetail * (1.0 - smoothstep(900.0, 3500.0, dist));
    float h = (b * 0.7 + b2 * 0.3) * 2.2 * fade;
    N = bump(vW, N, h);
    occl = mix(1.0, 0.8 + 0.2 * b, fade);                          // crevices between billows a touch darker
  }
  // sun: soft physical wrap; sky: hemisphere ambient (upward = brighter); vColor = baked albedo × self-occlusion
  float ndl = dot(N, uSunDir);
  float wrap = clamp((ndl + 0.35) / 1.35, 0.0, 1.0);
  wrap = wrap * wrap * (3.0 - 2.0 * wrap);
  float hemi = 0.5 + 0.5 * N.y;
  vec3 ambient = mix(uShadow * 0.5, uShadow * 1.05 + vec3(0.06), hemi);
  vec3 lit = ambient + uSunColor * uSunIntensity * wrap * 0.9;
  vec3 col = lit * vColor.rgb * occl;
  // silver lining when backlit + faint forward scatter through thin edges
  float rim = pow(1.0 - clamp(dot(N, V), 0.0, 1.0), 3.0);
  float back = pow(clamp(dot(-V, uSunDir), 0.0, 1.0), 4.0);
  col += uSunColor * rim * (0.18 + 1.2 * back);
  gl_FragColor = vec4(col, 1.0);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
  #include <fog_fragment>
}`,
  });
}

/**
 * Scatter instanced clouds. variants: [{ lods: [Mesh LOD0, LOD1, LOD2], kind }] from the GLB.
 * Web budget: each variant has one InstancedMesh per LOD; every `repartitionEvery` frames instances are binned by
 * camera distance (LOD0 < lod[0], LOD1 < lod[1], LOD2 beyond, culled past maxDistance — fully fogged anyway).
 * Empty bins are hidden (no draw call).
 */
export function scatterClouds(variants, material, { count = 70, area = 7000, alt = [220, 520], scale = [1.2, 3.2], seed = 7,
  lod = [1200, 4000], maxDistance = 26000, repartitionEvery = 15,
  weights = { cumulus: 1.0, congestus: 0.8, puff: 0.9, stratus: 0.25 } } = {}) {
  let s = seed;
  const rnd = () => ((s = (s * 16807) % 2147483647) / 2147483647);
  const group = new THREE.Group();
  group.name = 'ENV_Clouds';
  const placements = variants.map(() => []);
  // weighted pick: mostly cumulus/congestus (reference photos); flat stratus decks only occasionally
  const w = variants.map((v) => weights[v.kind] ?? 1), wSum = w.reduce((a, b) => a + b, 0);
  const pick = () => { let r = rnd() * wSum; for (let i = 0; i < w.length; i++) { if ((r -= w[i]) <= 0) return i; } return w.length - 1; };
  for (let i = 0; i < count; i++) {
    const v = pick();
    const kind = variants[v].kind;
    const m = new THREE.Matrix4().compose(
      new THREE.Vector3((rnd() - 0.5) * area, alt[0] + rnd() * (alt[1] - alt[0]) + (kind === 'stratus' ? 120 : 0), (rnd() - 0.5) * area),
      new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), rnd() * Math.PI * 2),
      new THREE.Vector3().setScalar((scale[0] + rnd() * (scale[1] - scale[0])) * (kind === 'puff' ? 1.4 : 1)),
    );
    placements[v].push(m);
  }
  const sets = variants.map((v, i) => {
    const n = Math.max(1, placements[i].length);
    const meshes = v.lods.map((l, k) => {
      const im = new THREE.InstancedMesh(l.geometry, material, n);
      im.name = `${v.name}_LOD${k}`; im.frustumCulled = false; im.count = 0; im.visible = false;
      group.add(im);
      return im;
    });
    return { meshes, mats: placements[i] };
  });
  const p = new THREE.Vector3();
  let frame = 0;
  function update(camera, force = false) {
    if (!force && frame++ % repartitionEvery) return;
    for (const set of sets) {
      const c = set.meshes.map(() => 0);
      for (const m of set.mats) {
        p.setFromMatrixPosition(m);
        const d = p.distanceTo(camera.position);
        if (d > maxDistance) continue;
        const k = Math.min(set.meshes.length - 1, d < lod[0] ? 0 : d < lod[1] ? 1 : 2);
        set.meshes[k].setMatrixAt(c[k]++, m);
      }
      set.meshes.forEach((im, k) => { im.count = c[k]; im.visible = c[k] > 0; if (c[k]) im.instanceMatrix.needsUpdate = true; });
    }
  }
  return { group, update };
}

/** Pull LOD0..LOD2 meshes for each cloud variant out of env_clouds.glb. */
export function cloudVariantsFromGLTF(gltf) {
  const byBase = new Map();
  gltf.scene.traverse((o) => {
    const m = /^(ENV_Cloud_(Cumulus|Congestus|Puff|Stratus)_[A-Z])_LOD(\d)$/.exec(o.name);
    if (!m) return;
    const mesh = o.isMesh ? o : o.children.find((c) => c.isMesh);
    if (!mesh) return;
    if (!byBase.has(m[1])) byBase.set(m[1], { name: m[1], kind: m[2].toLowerCase(), lods: [] });
    byBase.get(m[1]).lods[+m[3]] = mesh;
  });
  // Meshopt quantization stores a dequantize scale/offset on the node; preview layout adds a
  // translation. Bake the full world matrix into the geometry, then recentre on the base centre.
  gltf.scene.updateMatrixWorld(true);
  for (const v of byBase.values()) {
    v.lods = v.lods.filter(Boolean).map((src) => {
      const g = src.geometry.clone();
      for (const name of Object.keys(g.attributes)) {  // de-normalize quantized attributes
        const a = g.attributes[name];
        if (a.normalized || !(a.array instanceof Float32Array)) {
          const f = new Float32Array(a.count * a.itemSize);
          for (let i = 0; i < a.count; i++) for (let c = 0; c < a.itemSize; c++) f[i * a.itemSize + c] = a.getComponent(i, c);
          g.setAttribute(name, new THREE.BufferAttribute(f, a.itemSize));
        }
      }
      g.applyMatrix4(src.matrixWorld);
      g.computeBoundingBox();
      const b = g.boundingBox;
      g.translate(-(b.min.x + b.max.x) / 2, -b.min.y, -(b.min.z + b.max.z) / 2);
      g.computeBoundingSphere();
      return new THREE.Mesh(g, src.material);
    });
    v.lod0 = v.lods[0]; v.lod1 = v.lods[1];                  // back-compat for older callers
  }
  return [...byBase.values()].filter((v) => v.lods.length >= 2);
}
