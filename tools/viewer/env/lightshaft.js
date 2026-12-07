// Volumetric-looking light shaft (Fishman sun-tree column; reusable for god-rays).
// Mesh from Blender: open cone/cylinder, UV u = around, v = 0 at the bottom → 1 at the surface.
// Additive, no depth write; brightest near the surface and the shaft axis (fresnel-inverted), fades out at
// the bottom, with slow drifting ray streaks. Selected by extras.rp_runtime_material = "lightshaft".
import * as THREE from 'three';

export function lightShaftMaterial({ color = 0xeaffc8, intensity = 0.55 } = {}) {
  return new THREE.ShaderMaterial({
    name: 'M_ENV_LightShaft_Runtime',
    uniforms: { uTime: { value: 0 }, uColor: { value: new THREE.Color(color) }, uIntensity: { value: intensity } },
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    blending: THREE.AdditiveBlending,
    vertexShader: /* glsl */ `
varying vec2 vUv;
varying vec3 vN;
varying vec3 vV;
void main() {
  vUv = uv;
  vec4 wp = modelMatrix * vec4(position, 1.0);
  vN = normalize(mat3(modelMatrix) * normal);
  vV = normalize(cameraPosition - wp.xyz);
  gl_Position = projectionMatrix * viewMatrix * wp;
}`,
    fragmentShader: /* glsl */ `
uniform float uTime, uIntensity;
uniform vec3 uColor;
varying vec2 vUv;
varying vec3 vN;
varying vec3 vV;
void main() {
  float facing = abs(dot(normalize(vN), normalize(vV)));     // 1 where we look through the shaft's core
  float core = pow(facing, 2.0);
  float rays = 0.6 + 0.4 * sin(vUv.x * 62.83 + uTime * 0.4) * sin(vUv.x * 25.13 - uTime * 0.27 + vUv.y * 3.0);
  float fade = smoothstep(0.0, 0.55, vUv.y);                  // dies out toward the bottom
  float a = core * rays * fade * uIntensity;
  gl_FragColor = vec4(uColor * a, 1.0);
}`,
  });
}
