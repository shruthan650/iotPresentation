// Thin-film soap-bubble shell (Fishman dome, Ryugu inner bubble, Sunny's bubble coat).
// Selected by extras.rp_runtime_material = "bubble_thinfilm". Transparent, double-sided, no depth write.
//  - Fresnel: almost invisible face-on, bright rim at grazing angles (reads as a sphere through fog)
//  - Thin-film iridescence: hue shifts with view angle + slowly drifting film-thickness noise
//  - Fake environment reflection: sky-tinted streak band + a soft sun glint
// Update uTime each frame. Render after opaque geometry (renderOrder 4).
import * as THREE from 'three';

// base = face-on film opacity (dome 0.04: almost invisible from inside/through; ship coat ~0.16 so it reads as a shell),
// film = iridescence strength, tint = faint body colour of the film.
export function bubbleMaterial(preset, { opacity = 1.0, base = 0.04, film = 1.0, tint = 0x9fe8ff } = {}) {
  const sun = preset ? new THREE.Vector3(...preset.sun_dir_three).normalize() : new THREE.Vector3(0.15, 0.98, 0.1).normalize();
  const sky = preset ? new THREE.Color(preset.sky.horizon) : new THREE.Color(0x1a6aa8);
  return new THREE.ShaderMaterial({
    name: 'M_ENV_Bubble_Runtime',
    uniforms: { uTime: { value: 0 }, uSun: { value: sun }, uSky: { value: sky }, uOpacity: { value: opacity },
      uBase: { value: base }, uFilm: { value: film }, uTint: { value: new THREE.Color(tint) } },
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    vertexShader: /* glsl */ `
varying vec3 vN;
varying vec3 vV;
varying vec3 vP;
void main() {
  vec4 wp = modelMatrix * vec4(position, 1.0);
  vN = normalize(mat3(modelMatrix) * normal);
  vV = normalize(cameraPosition - wp.xyz);
  vP = position;
  gl_Position = projectionMatrix * viewMatrix * wp;
}`,
    fragmentShader: /* glsl */ `
uniform float uTime, uOpacity, uBase, uFilm;
uniform vec3 uSun, uSky, uTint;
varying vec3 vN;
varying vec3 vV;
varying vec3 vP;
vec3 thinfilm(float d) {                       // cheap spectral approximation of interference colours
  return 0.5 + 0.5 * cos(6.2831 * (d + vec3(0.0, 0.33, 0.67)));
}
void main() {
  vec3 N = normalize(vN);
  if (!gl_FrontFacing) N = -N;
  vec3 V = normalize(vV);
  float ndv = clamp(abs(dot(N, V)), 0.0, 1.0);
  float fres = pow(1.0 - ndv, 3.0);
  float swirl = sin(vP.x * 0.045 + uTime * 0.25) * sin(vP.y * 0.05 - uTime * 0.2) * sin(vP.z * 0.04 + uTime * 0.15);
  vec3 film = thinfilm(ndv * 1.6 + swirl * 0.35 + uTime * 0.02);
  vec3 R = reflect(-V, N);
  float band = smoothstep(0.55, 0.9, R.y) * 0.6 + smoothstep(-0.2, 0.2, R.y) * 0.15;
  float glint = pow(max(dot(R, uSun), 0.0), 120.0) * 2.5;
  vec3 col = mix(uSky * 1.4, vec3(1.0), 0.35) * band + film * uFilm * (0.35 + 0.65 * fres) + uTint * uBase + glint;
  float a = clamp(uBase + 0.6 * fres + band * 0.12 + glint, 0.0, 0.92) * uOpacity;
  gl_FragColor = vec4(col, a);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`,
  });
}
