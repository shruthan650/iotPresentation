// Lava (Elbaf volcano crater + flows). Meshes tagged extras.rp_runtime_material = "lava".
// Unlit emissive: flowing cracked-crust pattern along UV v (flows) / radial (crater), pulsing glow.
// Bright enough to bloom if the website adds a bloom pass; fog-tinted so it sits in the twilight haze.
import * as THREE from 'three';

export function lavaMaterial({ hot = 0xffc24a, mid = 0xff4a12, crust = 0x2a0d08 } = {}) {
  return new THREE.ShaderMaterial({
    name: 'M_ISL_Lava_Runtime',
    uniforms: THREE.UniformsUtils.merge([THREE.UniformsLib.fog, {
      uTime: { value: 0 },
      uHot: { value: new THREE.Color(hot) }, uMid: { value: new THREE.Color(mid) }, uCrust: { value: new THREE.Color(crust) },
    }]),
    fog: true,
    vertexShader: /* glsl */ `
#include <fog_pars_vertex>
varying vec2 vUv;
varying vec3 vW;
void main() {
  vUv = uv;
  vec4 wp = modelMatrix * vec4(position, 1.0);
  vW = wp.xyz;
  vec4 mvPosition = viewMatrix * wp;
  gl_Position = projectionMatrix * mvPosition;
  #include <fog_vertex>
}`,
    fragmentShader: /* glsl */ `
#include <fog_pars_fragment>
uniform float uTime;
uniform vec3 uHot, uMid, uCrust;
varying vec2 vUv;
varying vec3 vW;
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float vnoise(vec2 p) {
  vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
void main() {
  vec2 p = vW.xz * 0.06 + vec2(0.0, uTime * 0.15);
  float n = vnoise(p) * 0.6 + vnoise(p * 2.7 + 3.1) * 0.3 + vnoise(p * 6.3 - uTime * 0.3) * 0.1;
  float cracks = smoothstep(0.42, 0.62, n);                 // 0 = crust, 1 = molten
  float pulse = 0.85 + 0.15 * sin(uTime * 1.7 + vW.y * 0.05);
  vec3 col = mix(uCrust, mix(uMid, uHot, smoothstep(0.6, 1.0, n)), cracks) * pulse * 1.6;
  gl_FragColor = vec4(col, 1.0);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
  #include <fog_fragment>
}`,
  });
}
