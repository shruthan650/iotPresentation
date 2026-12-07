// Sky moons (env_moons.glb, shared). Meshes tagged extras.rp_runtime_material = "moon".
// Textured (crater albedo from the GLB), lit by the preset sun with a soft terminator plus a
// sky-tinted ambient floor and faint rim glow; fog-free so they read through Elbaf's twilight haze.
// The GLB root "ENV_Moons" is meant to follow the camera (sky-dome): call followCamera(root, camera).
import * as THREE from 'three';

export function moonMaterial(map, preset) {
  const sun = preset ? new THREE.Vector3(...preset.sun_dir_three).normalize() : new THREE.Vector3(0.3, 0.6, -0.7).normalize();
  const amb = preset ? new THREE.Color(preset.sky.zenith) : new THREE.Color(0x6f7fb0);
  return new THREE.ShaderMaterial({
    name: 'M_ENV_Moon_Runtime',
    uniforms: { uMap: { value: map }, uSunDir: { value: sun }, uAmbient: { value: amb }, uGlow: { value: 0.35 } },
    fog: false,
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
uniform sampler2D uMap;
uniform vec3 uSunDir, uAmbient;
uniform float uGlow;
varying vec2 vUv;
varying vec3 vN;
varying vec3 vV;
void main() {
  vec3 alb = texture2D(uMap, vUv).rgb;
  float lit = smoothstep(-0.15, 0.45, dot(normalize(vN), uSunDir));
  vec3 col = alb * mix(uAmbient * 0.55, vec3(1.0), lit);
  float rim = pow(1.0 - clamp(dot(normalize(vN), vV), 0.0, 1.0), 3.0);
  col += uGlow * rim * vec3(0.75, 0.82, 1.0);
  gl_FragColor = vec4(col, 1.0);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`,
  });
}

export function followCamera(root, camera) {
  root.position.copy(camera.position);
}
