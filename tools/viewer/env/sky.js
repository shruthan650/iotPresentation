// Stylized gradient sky dome + sun disc/glow (plan §4 'Sky'). Colours from lighting presets.
// Reflections still come from the preset HDRI (scene.environment); this dome is what the camera sees.
import * as THREE from 'three';

export function createSky(preset, { radius = 9000, fogColor = null } = {}) {
  const s = preset.sky;
  const uniforms = {
    uZenith: { value: new THREE.Color(s.zenith) },
    uHorizon: { value: new THREE.Color(s.horizon) },
    // below the horizon the dome must match the fogged far ocean, else a seam shows from altitude
    uGround: { value: fogColor ? fogColor.clone() : new THREE.Color(s.horizon) },
    uSunDir: { value: new THREE.Vector3(...preset.sun_dir_three).normalize() },
    uSunColor: { value: new THREE.Color(preset.sun_color) },
    uSunSize: { value: preset.name === 'underwater' ? 0.0 : 0.9995 },
  };
  const mat = new THREE.ShaderMaterial({
    name: 'M_ENV_Sky_Runtime',
    uniforms,
    side: THREE.BackSide,
    depthWrite: false,
    vertexShader: /* glsl */ `
varying vec3 vDir;
void main() {
  vDir = normalize(position);
  vec4 p = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  gl_Position = p.xyww;   // pin to the far plane
}`,
    fragmentShader: /* glsl */ `
uniform vec3 uZenith, uHorizon, uGround, uSunDir, uSunColor;
uniform float uSunSize;
varying vec3 vDir;
void main() {
  vec3 d = normalize(vDir);
  float h = d.y;
  // anime sky: quick fall-off from a bright horizon band into a saturated zenith
  vec3 col = mix(uHorizon, uZenith, pow(smoothstep(0.0, 0.85, h), 0.55));
  col = mix(col, uGround, smoothstep(0.02, -0.02, h));
  float sd = dot(d, uSunDir);
  col += uSunColor * pow(max(sd, 0.0), 24.0) * 0.35;          // wide glow
  col += uSunColor * pow(max(sd, 0.0), 300.0) * 0.8;          // tight halo
  if (uSunSize > 0.0) col = mix(col, uSunColor * 6.0, smoothstep(uSunSize, uSunSize + 0.0002, sd));
  gl_FragColor = vec4(col, 1.0);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`,
  });
  const mesh = new THREE.Mesh(new THREE.SphereGeometry(radius, 48, 24), mat);
  mesh.name = 'ENV_Sky';
  mesh.frustumCulled = false;
  mesh.renderOrder = -1;
  return { mesh, uniforms, update(camera) { mesh.position.copy(camera.position); } };
}
