// Runtime stylized ocean (plan §4 'Ocean'): Gerstner waves (waves.js), scrolling detail normals,
// crest + ship foam, deep/shallow colour, PBR reflections of scene.environment, fog.
// Built on MeshStandardMaterial via onBeforeCompile so lighting/fog/tone mapping stay standard.
//
//   const ocean = createOcean({ waves, preset, normalMap, foamMap });
//   scene.add(ocean.mesh);
//   ocean.update(timeSeconds, camera);          // every frame
//   ocean.setFoamSources([{ x, z, r, s }])      // ship hull / wake points (≤ 16)
import * as THREE from 'three';
import { wavesGLSL } from './waves.js';

const MAX_FOAM = 16;

/** Concentric-ring disc: dense near the camera, coarse at the horizon. */
export function oceanGeometry({ radius = 16000, rings = 150, segments = 256, inner = 1.5 } = {}) {
  const growth = Math.pow(radius / inner, 1 / rings);
  const pos = [0, 0, 0];
  const idx = [];
  for (let r = 0; r <= rings; r++) {
    const rad = inner * Math.pow(growth, r);
    for (let s = 0; s < segments; s++) {
      const a = (s / segments) * Math.PI * 2;
      pos.push(Math.cos(a) * rad, 0, Math.sin(a) * rad);
    }
  }
  for (let s = 0; s < segments; s++) idx.push(0, 1 + ((s + 1) % segments), 1 + s);
  for (let r = 0; r < rings; r++) {
    const a0 = 1 + r * segments, a1 = 1 + (r + 1) * segments;
    for (let s = 0; s < segments; s++) {
      const s1 = (s + 1) % segments;
      idx.push(a0 + s, a0 + s1, a1 + s, a0 + s1, a1 + s1, a1 + s);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('normal', new THREE.Float32BufferAttribute(new Array(pos.length).fill(0).map((_, i) => (i % 3 === 1 ? 1 : 0)), 3));
  g.setIndex(idx);
  g.boundingSphere = new THREE.Sphere(new THREE.Vector3(), radius * 2); // never frustum-cull
  return g;
}

export function createOcean({ waves, preset, normalMap, foamMap, radius = 16000 }) {
  normalMap.wrapS = normalMap.wrapT = THREE.RepeatWrapping;
  foamMap.wrapS = foamMap.wrapT = THREE.RepeatWrapping;
  const oc = preset.ocean;
  const uniforms = {
    uTime: { value: 0 },
    uDeep: { value: new THREE.Color(oc.deep) },
    uShallow: { value: new THREE.Color(oc.shallow) },
    uFoamColor: { value: new THREE.Color(oc.foam) },
    uSunDir: { value: new THREE.Vector3(...preset.sun_dir_three).normalize() },
    uSunColor: { value: new THREE.Color(preset.sun_color) },
    uNormalMap: { value: normalMap },
    uFoamMap: { value: foamMap },
    uDetail: { value: 0.35 },
    uFoamSrc: { value: Array.from({ length: MAX_FOAM }, () => new THREE.Vector4(0, 0, 0, 0)) },
    uFoamCount: { value: 0 },
  };

  // envMapIntensity < 1: the sky dome is anime-saturated but the HDRI is a real (paler) sky;
  // full-strength HDRI reflections washed the sea out to milky blue.
  const mat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.09, metalness: 0.0, envMapIntensity: 0.55 });
  mat.name = 'M_ENV_Ocean_Runtime';
  mat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', `#include <common>
uniform float uTime;
varying vec3 vOWorld;
varying vec3 vONormal;
varying float vCrest;
${wavesGLSL(waves)}`)
      .replace('#include <beginnormal_vertex>', `
vec3 oWorld0 = (modelMatrix * vec4(position, 1.0)).xyz;
vec3 gN;
vec3 gDisp = gerstnerAll(oWorld0.xz, uTime, length(position.xz), gN);  // r = distance from camera-centred origin
vec3 objectNormal = gN;   // mesh has no rotation/scale (translation only)
#ifdef USE_TANGENT
vec3 objectTangent = vec3(1.0, 0.0, 0.0);
#endif`)
      .replace('#include <begin_vertex>', `
vec3 transformed = position + gDisp;
vOWorld = oWorld0 + gDisp;
vONormal = gN;
vCrest = gDisp.y / gerstnerMaxAmp();`);

    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>
uniform float uTime, uDetail;
uniform vec3 uDeep, uShallow, uFoamColor, uSunDir, uSunColor;
uniform sampler2D uNormalMap, uFoamMap;
uniform vec4 uFoamSrc[${MAX_FOAM}];
uniform int uFoamCount;
varying vec3 vOWorld;
varying vec3 vONormal;
varying float vCrest;
float oFoam;
vec3 oN;`)
      .replace('#include <color_fragment>', `#include <color_fragment>
// --- detail normal: two scrolling layers in world XZ
vec2 uvA = vOWorld.xz / 23.0 + vec2(uTime * 0.021, uTime * 0.013);
vec2 uvB = vOWorld.xz / 9.0 + vec2(-uTime * 0.017, uTime * 0.027);
vec3 dA = texture2D(uNormalMap, uvA).xyz * 2.0 - 1.0;
vec3 dB = texture2D(uNormalMap, uvB).xyz * 2.0 - 1.0;
float camDist = length(cameraPosition - vOWorld);
float detailFade = 1.0 - smoothstep(400.0, 2500.0, camDist) * 0.75;  // mips handle minification; keep some sparkle far out
vec2 dXZ = (dA.xy + dB.xy) * uDetail * detailFade;
oN = normalize(vONormal + vec3(dXZ.x, 0.0, dXZ.y));
// --- foam: wave crests + ship/wake sources, broken up by the foam texture
float fTex = texture2D(uFoamMap, vOWorld.xz / 14.0 + vec2(uTime * 0.01, 0.0)).r;
float fTex2 = texture2D(uFoamMap, vOWorld.xz / 5.0 - vec2(0.0, uTime * 0.02)).r;
float fBreak = fTex * 0.55 + fTex2 * 0.55;
float crest = smoothstep(0.62, 0.95, vCrest) * smoothstep(0.55, 0.75, fBreak);   // only true crests
float ship = 0.0;
for (int i = 0; i < ${MAX_FOAM}; i++) {
  if (i >= uFoamCount) break;
  vec4 s = uFoamSrc[i];                                   // xz, radius, strength
  float d = length(vOWorld.xz - s.xy) / max(s.z, 0.01);
  float ring = exp(-pow((d - 0.82) / 0.16, 2.0));         // churned band at the hull / wake edge
  float fill = (1.0 - smoothstep(0.3, 0.85, d)) * 0.45;   // lighter turbulence inside
  ship = max(ship, s.w * max(ring, fill));
}
ship *= smoothstep(0.35, 0.6, fBreak * 0.8 + ship * 0.25);  // texture-broken, never a flat disc
oFoam = clamp(max(crest * detailFade, ship), 0.0, 1.0);
oFoam = smoothstep(0.25, 0.55, oFoam);                      // crisp anime foam edges
// --- stylized water colour: deep → shallow only at crests / grazing angles (anime two-tone)
vec3 V = normalize(cameraPosition - vOWorld);
float facing = clamp(dot(oN, V), 0.0, 1.0);
float shallowMix = smoothstep(0.2, 1.0, pow(1.0 - facing, 2.0) * 0.5 + clamp(vCrest, 0.0, 1.0) * 0.6);
vec3 water = mix(uDeep, uShallow, shallowMix);
diffuseColor.rgb = mix(water, uFoamColor, oFoam);`)
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
normal = normalize((viewMatrix * vec4(oN, 0.0)).xyz);`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
roughnessFactor = mix(roughnessFactor, 0.85, oFoam);`)
      .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
// subsurface glow: sun shining through thin crests toward the viewer
float sss = pow(clamp(dot(normalize(-uSunDir + oN * 0.4), -V), 0.0, 1.0), 4.0) * clamp(vCrest, 0.0, 1.0);
totalEmissiveRadiance += uShallow * uSunColor * sss * 0.6 * (1.0 - oFoam);`);
  };

  const mesh = new THREE.Mesh(oceanGeometry({ radius }), mat);
  mesh.name = 'ENV_Ocean';
  mesh.receiveShadow = true;
  mesh.frustumCulled = false;

  const SNAP = 8; // move the disc with the camera in fixed steps → vertices never swim
  return {
    mesh,
    uniforms,
    update(t, camera) {
      uniforms.uTime.value = t;
      mesh.position.set(Math.round(camera.position.x / SNAP) * SNAP, 0, Math.round(camera.position.z / SNAP) * SNAP);
    },
    setFoamSources(list) {
      const n = Math.min(list.length, MAX_FOAM);
      for (let i = 0; i < n; i++) uniforms.uFoamSrc.value[i].set(list[i].x, list[i].z, list[i].r, list[i].s ?? 1);
      uniforms.uFoamCount.value = n;
    },
  };
}
