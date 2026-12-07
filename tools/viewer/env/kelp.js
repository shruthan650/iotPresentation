// Kelp sway (ENV_Coral_Kelp_A in env_coral.glb, extras.rp_runtime_material = "kelp_sway").
// Keeps the GLB's MeshStandardMaterial (texture, vertex colour, lighting, fog) and patches the vertex stage:
// local +Z is up in Blender but glTF converts to +Y, so the bend uses local position.y (0 at the root).
// Bend grows with height^1.6; phase varies per instance (instanceMatrix translation) so a forest never
// moves in lock-step. Shared uTime uniform: call kelpUniforms.uTime.value = t each frame.
import * as THREE from 'three';

export const kelpUniforms = { uTime: { value: 0 }, uAmp: { value: 0.35 }, uHeight: { value: 4.5 } };

export function applyKelpSway(material) {
  const m = material.clone();
  m.name = (material.name || 'M_ENV_Kelp') + '_Sway';
  m.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, kelpUniforms);
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nuniform float uTime, uAmp, uHeight;')
      .replace('#include <begin_vertex>', /* glsl */ `
#include <begin_vertex>
{
  vec3 seedP = vec3(0.0);
  #ifdef USE_INSTANCING
  seedP = instanceMatrix[3].xyz;
  #endif
  float ph = dot(seedP, vec3(0.13, 0.0, 0.07)) + position.x * 0.8;
  float h = clamp(position.y / uHeight, 0.0, 1.0);
  float bend = pow(h, 1.6) * uAmp * uHeight;
  transformed.x += bend * sin(uTime * 0.9 + ph);
  transformed.z += bend * 0.6 * sin(uTime * 0.7 + ph * 1.7);
}`);
  };
  m.customProgramCacheKey = () => 'kelp_sway';
  return m;
}
