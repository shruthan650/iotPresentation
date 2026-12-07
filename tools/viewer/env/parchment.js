// Parchment slide content (prm_parchment.glb, mesh PRM_Parchment_Sheet, extras.rp_runtime_material = "parchment").
// Keeps the GLB paper material (aged albedo, torn alpha edges, fibre normal, lighting, fog, skinning) and inks a
// slide canvas over it through TEXCOORD_1 (three: geometry attribute 'uv1'): the 16:9 slide maps to [0,1]^2, and
// anything outside is masked. Ink = canvas alpha → dark sepia, slightly feathered and mottled by the paper itself.
//
//   const tex = makeSlideTexture(drawFn)        // drawFn(ctx, w, h) draws the slide (black on transparent)
//   mesh.material = applyParchmentContent(mesh, mesh.material, tex)
//   tex.needsUpdate = true                       // after redrawing the canvas for the next slide
import * as THREE from 'three';

export function makeSlideTexture(draw, { width = 1920, height = 1080 } = {}) {
  const canvas = document.createElement('canvas');
  canvas.width = width; canvas.height = height;
  const ctx = canvas.getContext('2d');
  draw(ctx, width, height);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  tex.flipY = false;                            // glTF UV convention: v = 0 at the top of the slide
  return tex;
}

/** Test slide: title, protocol-stack table (slide 1 style) and the symmetric flow diagram (slide 8 style). */
export function drawTestSlide(ctx, w, h) {
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = '#000'; ctx.strokeStyle = '#000';
  ctx.font = `bold ${h * 0.075}px Georgia, serif`;
  ctx.fillText('Traditional vs Lightweight Security', w * 0.06, h * 0.13);
  ctx.lineWidth = h * 0.004;
  ctx.beginPath(); ctx.moveTo(w * 0.06, h * 0.16); ctx.lineTo(w * 0.94, h * 0.16); ctx.stroke();
  const cols = ['Layer', 'Traditional', 'Lightweight'];
  const rows = [['Application', 'TLS 1.3', 'DTLS / OSCORE'], ['Network', 'IPsec', '6LoWPAN sec.'], ['Cipher', 'AES-256', 'PRESENT / SEA']];
  const x0 = w * 0.06, y0 = h * 0.22, cw = w * 0.29, rh = h * 0.09;
  ctx.font = `bold ${h * 0.04}px Georgia, serif`;
  cols.forEach((c, i) => ctx.fillText(c, x0 + i * cw + 12, y0 + rh * 0.65));
  ctx.font = `${h * 0.038}px Georgia, serif`;
  rows.forEach((r, j) => r.forEach((c, i) => ctx.fillText(c, x0 + i * cw + 12, y0 + (j + 1) * rh + rh * 0.65)));
  for (let j = 0; j <= rows.length + 1; j++) { ctx.beginPath(); ctx.moveTo(x0, y0 + j * rh); ctx.lineTo(x0 + 3 * cw, y0 + j * rh); ctx.stroke(); }
  for (let i = 0; i <= 3; i++) { ctx.beginPath(); ctx.moveTo(x0 + i * cw, y0); ctx.lineTo(x0 + i * cw, y0 + (rows.length + 1) * rh); ctx.stroke(); }
  const fy = h * 0.82, labels = ['m', 'E_k{m}', 'c', 'Network', 'D_k{c}', 'm'];
  ctx.font = `${h * 0.042}px Georgia, serif`;
  labels.forEach((t, i) => {
    const x = w * (0.07 + i * 0.155);
    ctx.strokeRect(x, fy - h * 0.05, w * 0.11, h * 0.08); ctx.fillText(t, x + w * 0.012, fy + h * 0.005);
    if (i < labels.length - 1) {
      ctx.beginPath(); ctx.moveTo(x + w * 0.11, fy - h * 0.01); ctx.lineTo(x + w * 0.155, fy - h * 0.01); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(x + w * 0.155, fy - h * 0.01); ctx.lineTo(x + w * 0.145, fy - h * 0.025); ctx.lineTo(x + w * 0.145, fy + h * 0.005); ctx.fill();
    }
  });
}

// opts.uniforms: pass ONE shared object to several scrolls so a single pair of slide textures drives all of them
// (website: only the open scroll shows ink). uContentPrev + uMix cross-fade two slides (uMix 1 = only uContent).
export function makeContentUniforms(texture, { ink = 0x2a1608, strength = 0.92 } = {}) {
  // uRead 0..1 = "reading mode" (website, while presenting): stains under the slide are flattened to clean parchment and
  // the sheet fades to even, unlit light, so scene lighting / underwater tint / fibre normals never muddy the text.
  return { uContent: { value: texture }, uContentPrev: { value: texture }, uMix: { value: 1 },
    uInk: { value: new THREE.Color(ink) }, uStrength: { value: strength }, uRead: { value: 0 },
    uPaper: { value: new THREE.Color(0xf3e3bd) } };
}

export function applyParchmentContent(mesh, material, texture, { ink = 0x2a1608, strength = 0.92, uniforms = null } = {}) {
  const g = mesh.geometry;
  if (g.getAttribute('uv1') && !g.getAttribute('contentUv')) g.setAttribute('contentUv', g.getAttribute('uv1'));
  const m = material.clone();
  m.name = (material.name || 'M_PRM_Paper') + '_Content';
  // single pass, alpha-tested: a transparent double-sided material is drawn in two passes (back pass with flipped
  // winding), where gl_FrontFacing is true on BOTH sides and the slide would bleed through to the back.
  m.transparent = false; m.alphaTest = Math.max(material.alphaTest || 0, 0.5); m.side = THREE.DoubleSide; m.forceSinglePass = true;
  m.userData.content = uniforms || makeContentUniforms(texture, { ink, strength });
  m.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, m.userData.content);
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nattribute vec2 contentUv;\nvarying vec2 vContentUv;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvContentUv = contentUv;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', '#include <common>\nuniform sampler2D uContent, uContentPrev;\nuniform vec3 uInk, uPaper;\nuniform float uStrength, uMix, uRead;\nvarying vec2 vContentUv;')
      .replace('#include <map_fragment>', /* glsl */ `
#include <map_fragment>
float rpFront = float(gl_FrontFacing);
{
  vec2 cuv = vContentUv;
  float inside = step(0.0, cuv.x) * step(cuv.x, 1.0) * step(0.0, cuv.y) * step(cuv.y, 1.0)
               * float(gl_FrontFacing);                    // slide side only; the back of the scroll stays blank
  // slide change = ink fades out, then the new slide inks in (no double-exposure of two slides)
  float a = (texture2D(uContentPrev, cuv).a * (1.0 - smoothstep(0.0, 0.5, uMix))
           + texture2D(uContent, cuv).a * smoothstep(0.5, 1.0, uMix)) * inside;
  // reading mode: clean, even parchment under the slide (keeps a faint hint of the original paper)
  float soft = smoothstep(-0.04, 0.03, cuv.x) * smoothstep(1.04, 0.97, cuv.x)    // feathered edge, no hard card outline
             * smoothstep(-0.06, 0.04, cuv.y) * smoothstep(1.06, 0.96, cuv.y) * rpFront;
  diffuseColor.rgb = mix(diffuseColor.rgb, mix(uPaper, diffuseColor.rgb * 1.15, 0.18), uRead * soft);
  float mottle = mix(0.85 + 0.15 * diffuseColor.r, 1.0, uRead);   // ink soaks unevenly into the fibres (off when reading)
  diffuseColor.rgb = mix(diffuseColor.rgb, uInk * mottle, a * uStrength);
}`)
      .replace('#include <opaque_fragment>', /* glsl */ `
outgoingLight = mix(outgoingLight, diffuseColor.rgb, uRead * rpFront);   // reading light: even, unlit front face
#include <opaque_fragment>`);
  };
  m.customProgramCacheKey = () => 'parchment_content';
  return m;
}
