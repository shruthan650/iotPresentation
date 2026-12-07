// Runtime waterfall + pool materials (plan §4 'Waterfalls'). Applied to nodes whose glTF extras carry
// rp_runtime_material = "waterfall" | "waterfall_pool" (see applyRuntimeMaterials).
//   const wf = createWaterfallMaterials(mask, mistTex, preset);  applyRuntimeMaterials(gltf.scene, wf);  wf.update(t)
import * as THREE from 'three';

export function createWaterfallMaterials(maskTex, preset) {
  maskTex.wrapS = maskTex.wrapT = THREE.RepeatWrapping;
  const deep = new THREE.Color(preset?.ocean?.shallow ?? '#2a9fd6');
  const common = THREE.UniformsUtils.merge([THREE.UniformsLib.fog, {
    uTime: { value: 0 }, uMask: { value: maskTex },
    uDeep: { value: deep }, uFoam: { value: new THREE.Color('#ffffff') },
    uSpeed: { value: 0.9 }, uLength: { value: 30 },
  }]);
  const vert = /* glsl */ `
#include <common>
#include <fog_pars_vertex>
varying vec2 vUv;
void main() {
  vUv = uv;
  #include <begin_vertex>
  #include <project_vertex>
  #include <fog_vertex>
}`;
  const fall = new THREE.ShaderMaterial({
    name: 'M_ENV_Waterfall_Runtime', uniforms: THREE.UniformsUtils.clone(common), transparent: true, depthWrite: false,
    side: THREE.DoubleSide, fog: true, vertexShader: vert,
    fragmentShader: /* glsl */ `
#include <common>
#include <fog_pars_fragment>
uniform float uTime, uSpeed, uLength;
uniform sampler2D uMask;
uniform vec3 uDeep, uFoam;
varying vec2 vUv;
void main() {
  // metres down the fall. Blender's ribbon UV v = metres down, but the glTF exporter writes v' = 1 − v, so in three
  // vUv.y runs 1 (lip) → 1 − length (bottom). Undo the flip, else the water scrolls UPHILL and the lip/impact foam
  // lands in the wrong place.
  float v = 1.0 - vUv.y;
  vec2 uvA = vec2(vUv.x * 1.0, v / 9.0 - uTime * uSpeed);
  vec2 uvB = vec2(vUv.x * 1.7 + 0.3, v / 5.0 - uTime * uSpeed * 1.6);
  float s = texture2D(uMask, uvA).r * 0.6 + texture2D(uMask, uvB).r * 0.4;
  float foamBreak = texture2D(uMask, uvB * vec2(1.0, 0.5)).g;
  float lip = 1.0 - smoothstep(0.0, 2.5, v);           // churn at the lip
  float impact = smoothstep(uLength - 5.0, uLength, v); // churn at the bottom
  float foam = clamp(smoothstep(0.55, 0.8, s) + (lip + impact) * smoothstep(0.3, 0.7, foamBreak), 0.0, 1.0);
  vec3 col = mix(uDeep, uFoam, foam * 0.85 + 0.15 * s);
  float edge = smoothstep(0.0, 0.12, vUv.x) * smoothstep(1.0, 0.88, vUv.x);   // soft side edges
  float alpha = edge * (0.55 + 0.45 * foam);
  gl_FragColor = vec4(col, alpha);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
  #include <fog_fragment>
}`,
  });
  const pool = new THREE.ShaderMaterial({
    name: 'M_ENV_WaterfallPool_Runtime', uniforms: THREE.UniformsUtils.clone(common), transparent: true, depthWrite: false,
    fog: true, vertexShader: vert,
    fragmentShader: /* glsl */ `
#include <common>
#include <fog_pars_fragment>
uniform float uTime;
uniform sampler2D uMask;
uniform vec3 uDeep, uFoam;
varying vec2 vUv;
void main() {
  vec2 d = vUv - 0.5;
  float r = length(d) * 2.0;
  float ang = atan(d.y, d.x) / 6.2831853;
  float rings = texture2D(uMask, vec2(ang * 3.0, r * 1.5 - uTime * 0.35)).g;
  float foam = smoothstep(0.35, 0.75, rings) * (1.0 - smoothstep(0.55, 1.0, r));
  vec3 col = mix(uDeep, uFoam, foam);
  float alpha = (1.0 - smoothstep(0.75, 1.0, r)) * (0.35 + 0.6 * foam);
  gl_FragColor = vec4(col, alpha);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
  #include <fog_fragment>
}`,
  });
  return {
    fall, pool,
    update(t) { fall.uniforms.uTime.value = t; pool.uniforms.uTime.value = t; },
  };
}

/** Swap materials on every mesh whose node (or parent) extras name a runtime material. */
export function applyRuntimeMaterials(root, wf) {
  const swapped = [];
  root.traverse((o) => {
    if (!o.isMesh) return;
    const tag = o.userData.rp_runtime_material ?? o.parent?.userData?.rp_runtime_material;
    if (tag === 'waterfall') {
      const m = wf.fall.clone();
      m.uniforms = THREE.UniformsUtils.clone(wf.fall.uniforms);
      m.uniforms.uLength.value = o.userData.fall_length ?? o.parent?.userData?.fall_length ?? 30;
      m.uniforms.uTime = wf.fall.uniforms.uTime;           // share the clock
      m.uniforms.uMask = wf.fall.uniforms.uMask;
      o.material = m;
      o.renderOrder = 2;
      swapped.push(o.name);
    } else if (tag === 'waterfall_pool') {
      o.material = wf.pool;
      o.renderOrder = 1;
      swapped.push(o.name);
    }
  });
  return swapped;
}
