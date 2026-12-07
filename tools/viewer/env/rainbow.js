// Rainbow arc (Skypiea). Mesh from Blender: COLOR_0 = band colour, UV u = along the arc (0..1),
// v = across the bands (0..1). Unlit, soft edges across the band, fades at both feet,
// with drifting sparkles. Alpha-blended (additive washes out to white against the bright haze sky).
import * as THREE from 'three';

export function rainbowMaterial({ opacity = 0.55 } = {}) {
  return new THREE.ShaderMaterial({
    name: 'M_ISL_Rainbow_Runtime',
    uniforms: { uTime: { value: 0 }, uOpacity: { value: opacity } },
    vertexColors: true,
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    blending: THREE.NormalBlending,
    vertexShader: /* glsl */ `
#include <color_pars_vertex>
varying vec2 vUv;
void main() {
  #include <color_vertex>
  vUv = uv;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
}`,
    fragmentShader: /* glsl */ `
#include <color_pars_fragment>
uniform float uTime, uOpacity;
varying vec2 vUv;
float hash(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5453); }
void main() {
  float across = smoothstep(0.0, 0.12, vUv.y) * smoothstep(1.0, 0.88, vUv.y);
  float feet = smoothstep(0.0, 0.12, vUv.x) * smoothstep(1.0, 0.88, vUv.x);
  vec2 cell = floor(vec2(vUv.x * 900.0 - uTime * 6.0, vUv.y * 24.0));
  float tw = step(0.985, hash(cell)) * (0.5 + 0.5 * sin(uTime * 4.0 + hash(cell + 7.0) * 40.0));
  vec3 col = vColor.rgb * (1.0 + 1.5 * tw);
  gl_FragColor = vec4(col, uOpacity * across * feet);
}`,
  });
}
