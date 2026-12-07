// Slide renderer: paints structured slides (src/content/slides.js) onto a 2560×1440 canvas that the parchment shader
// inks onto the real 3D scroll (16:9 slide area = ContentUV [0,1]²). Two canvases/textures ping-pong so a change of
// slide cross-fades (uContentPrev → uContent, uMix 0 → 1).
import * as THREE from 'three';
import { makeContentUniforms } from '@env/parchment.js';
import { parseInline, layout, drawLines, drawInline, FONT } from './richText.js';
import { DIAGRAMS } from './diagrams.js';

const W = 2560, H = 1440, M = 150;                 // margins keep text clear of the torn, burnt scroll edges

function makeCanvasTexture() {
  const c = document.createElement('canvas'); c.width = W; c.height = H;
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8; tex.flipY = false;
  tex.generateMipmaps = true; tex.minFilter = THREE.LinearMipmapLinearFilter;
  return { c, ctx: c.getContext('2d'), tex };
}

/** Measure + draw bullets in a column; returns the height used. Auto-fits by shrinking the font if needed. */
function bulletsBlock(ctx, bullets, x, y, w, hMax, draw) {
  for (let size = 68; size >= 40; size -= 2) {        // body ≥ 40 px on 1440 → readable from the back of a room
    const lineH = size * 1.32, gap = size * 0.72;
    let hh = 0;
    const plan = [];
    for (const b of bullets) {
      const runs = [...parseInline(b.label, { bold: true }), ...(b.label && b.text ? [{ text: ' ' }] : []), ...parseInline(b.text)];
      const lines = layout(ctx, runs, w - size * 1.1, size);
      plan.push({ lines, x: x + size * 1.1, y: hh, size, lineH, dot: true });
      hh += lines.length * lineH;
      for (const s of b.sub || []) {
        const sr = [...parseInline(s.label, { bold: true }), ...(s.label ? [{ text: ' ' }] : []), ...parseInline(s.text)];
        const sl = layout(ctx, sr, w - size * 2.4, size * 0.92);
        plan.push({ lines: sl, x: x + size * 2.4, y: hh + size * 0.2, size: size * 0.92, lineH: size * 0.92 * 1.3, dot: false });
        hh += sl.length * size * 0.92 * 1.3 + size * 0.2;
      }
      hh += gap;
    }
    hh -= gap;
    if (hh <= hMax || size === 40) {
      if (draw) for (const p of plan) {
        if (p.dot) { ctx.beginPath(); ctx.arc(p.x - p.size * 0.62, y + p.y + p.size * 0.0 - p.size * 0.3, p.size * 0.16, 0, Math.PI * 2); ctx.fill(); }
        else { ctx.lineWidth = 4; ctx.beginPath(); ctx.arc(p.x - p.size * 0.6, y + p.y - p.size * 0.3, p.size * 0.14, 0, Math.PI * 2); ctx.stroke(); }
        drawLines(ctx, p.lines, p.x, y + p.y, p.size, p.lineH);
      }
      return { h: hh, size };
    }
  }
  return { h: 0, size: 40 };
}

function drawTable(ctx, table, x, y, w, hMax) {
  const cols = table.head.length;
  const wts = [1.1, 1.0, 1.15, 0.95, 1.05, 2.35];
  const sum = wts.reduce((a, b) => a + b, 0);
  const cw = wts.map((k) => (k / sum) * w);
  const size = 44, lineH = size * 1.2, pad = 18;
  const cellLines = (txt, i, bold) => layout(ctx, parseInline(txt, { bold }), cw[i] - pad * 2, size);
  const rows = [table.head, ...table.rows];
  const heights = rows.map((r, ri) => Math.max(...r.map((t, i) => cellLines(t, i, ri === 0 || i === 0).length)) * lineH + pad * 1.6);
  let cy = y;
  ctx.lineWidth = 4;
  rows.forEach((r, ri) => {
    let cx = x;
    r.forEach((t, i) => {
      drawLines(ctx, cellLines(t, i, ri === 0 || i === 0), cx + pad, cy + pad + size * 0.92, size, lineH);
      cx += cw[i];
    });
    ctx.lineWidth = ri === 0 ? 6 : 3;
    ctx.beginPath(); ctx.moveTo(x, cy); ctx.lineTo(x + w, cy); ctx.stroke();
    cy += heights[ri];
  });
  ctx.lineWidth = 6; ctx.beginPath(); ctx.moveTo(x, cy); ctx.lineTo(x + w, cy); ctx.stroke();
  ctx.lineWidth = 3; let cx = x;
  for (let i = 1; i < cols; i++) { cx += cw[i - 1]; ctx.beginPath(); ctx.moveTo(cx, y); ctx.lineTo(cx, cy); ctx.stroke(); }
  return cy - y;
}

export function drawSlide(ctx, slide, meta) {
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = '#000'; ctx.strokeStyle = '#000';
  // header: slide number + title
  ctx.font = `600 44px ${FONT}`;
  ctx.fillText(`Slide ${slide.n}`, M, M + 10);
  const tLines = layout(ctx, parseInline(slide.title, { bold: true }), W - 2 * M, 84);
  const tSize = tLines.length > 1 ? 80 : 94;
  const tl = layout(ctx, parseInline(slide.title, { bold: true }), W - 2 * M, tSize);
  drawLines(ctx, tl, M, M + 10 + tSize * 1.25, tSize, tSize * 1.15);
  let y = M + 10 + tSize * 1.25 + (tl.length - 1) * tSize * 1.15 + 40;
  ctx.lineWidth = 6; ctx.beginPath(); ctx.moveTo(M, y); ctx.lineTo(W - M, y); ctx.stroke();
  ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(M, y + 14); ctx.lineTo(W - M, y + 14); ctx.stroke();
  y += 90;
  const footY = H - M + 30, bodyH = footY - 80 - y;
  if (slide.table) {
    const th = drawTable(ctx, slide.table, M, y, W - 2 * M, bodyH * 0.72);
    bulletsBlock(ctx, slide.bullets, M, y + th + 90, W - 2 * M, bodyH - th - 90, true);
  } else if (slide.diagram && DIAGRAMS[slide.diagram]) {
    const colW = (W - 2 * M) * 0.53, dx = M + colW + 90, dw = W - M - dx;
    const r = bulletsBlock(ctx, slide.bullets, M, y, colW, bodyH, true);
    DIAGRAMS[slide.diagram](ctx, dx, y - 40, dw, bodyH + 20, Math.max(40, r.size * 0.85));
  } else {
    bulletsBlock(ctx, slide.bullets, M, y, W - 2 * M, bodyH, true);
  }
  // footer
  ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(M, footY - 56); ctx.lineTo(W - M, footY - 56); ctx.stroke();
  ctx.font = `italic 500 38px ${FONT}`;
  ctx.fillText(`Presenter ${meta.presenterNo} · ${meta.name} — ${meta.topic}`, M, footY);
  drawInline(ctx, `${meta.index + 1} / ${meta.count}`, W - M - 90, footY, 40, { bold: true });
}

export function createSlideDeck() {
  const a = makeCanvasTexture(), b = makeCanvasTexture();
  const uniforms = makeContentUniforms(a.tex, { ink: 0x140902, strength: 1.0 });   // near-black sepia, full strength
  let cur = a, nxt = b, fadeT = 1, readTarget = 0;
  const FADE = 0.7;
  const deck = {
    uniforms,
    canvas: () => cur.c,
    /** Show a slide (cross-fade from the current one unless instant). */
    show(slide, meta, { instant = false } = {}) {
      drawSlide(nxt.ctx, slide, meta);
      nxt.tex.needsUpdate = true;
      uniforms.uContentPrev.value = instant ? nxt.tex : cur.tex;
      uniforms.uContent.value = nxt.tex;
      [cur, nxt] = [nxt, cur];
      fadeT = instant ? FADE : 0;
      uniforms.uMix.value = instant ? 1 : 0;
    },
    clear() {
      for (const t of [a, b]) { t.ctx.clearRect(0, 0, W, H); t.tex.needsUpdate = true; }
      uniforms.uMix.value = 1;
    },
    /** Reading mode (clean, evenly lit parchment) eases toward `on`. */
    reading(on) { readTarget = on ? 1 : 0; },
    update(dt) {
      const r = uniforms.uRead; r.value += Math.sign(readTarget - r.value) * Math.min(Math.abs(readTarget - r.value), dt * 1.6);
      if (fadeT < FADE) { fadeT += dt; uniforms.uMix.value = Math.min(1, fadeT / FADE); }
    },
  };
  deck.clear();
  return deck;
}
