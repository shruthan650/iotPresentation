// Diagram painters for slides whose PDF text calls for a visual. Each illustrates ONLY what the slide states.
// Signature: (ctx, x, y, w, h, u) where u = unit size (≈ body font size). Black ink on transparent.
import { drawInline } from './richText.js';

function box(ctx, x, y, w, h, label, size, { bold = false, dashed = false, lw = 4 } = {}) {
  ctx.lineWidth = lw; ctx.setLineDash(dashed ? [14, 10] : []);
  ctx.strokeRect(x, y, w, h); ctx.setLineDash([]);
  if (label) drawInline(ctx, label, x + w / 2, y + h / 2 + size * 0.34, size, { bold, align: 'center' });
}
function arrow(ctx, x1, y1, x2, y2, s = 18, lw = 4) {
  ctx.lineWidth = lw;
  ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
  const a = Math.atan2(y2 - y1, x2 - x1);
  ctx.beginPath(); ctx.moveTo(x2, y2);
  ctx.lineTo(x2 - s * Math.cos(a - 0.45), y2 - s * Math.sin(a - 0.45));
  ctx.lineTo(x2 - s * Math.cos(a + 0.45), y2 - s * Math.sin(a + 0.45)); ctx.closePath(); ctx.fill();
}
function xorSym(ctx, cx, cy, r, lw = 4) {
  ctx.lineWidth = lw; ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(cx - r, cy); ctx.lineTo(cx + r, cy); ctx.moveTo(cx, cy - r); ctx.lineTo(cx, cy + r); ctx.stroke();
}

export const DIAGRAMS = {
  // Slide 1 — textbook Figure 5.2 "Comparison of Internet and IoT security protocols" (reproduced exactly:
  // layer names on the left, Internet of Things column, Internet column, footer labels, no arrows)
  protocolStacks(ctx, x, y, w, h, u) {
    const layers = ['Application', 'Transport', 'Network', 'Link', 'Physical'];
    const iot = ['CoAPs', 'DTLS', 'IP/IPSec/HIP', 'MAC', 'PHY'];
    const inet = ['HTTPs', 'TLS', 'IP/IPSec/HIP', 'MAC', 'PHY'];
    const labW = w * 0.26, gap = w * 0.05, colW = (w - labW - gap) / 2;
    const capH = u * 2.6, footH = u * 1.8;
    const rh = Math.min((h - capH - footH) / 5, u * 2.5);
    const top = y + u * 0.4;
    const cx1 = x + labW, cx2 = cx1 + colW + gap;
    layers.forEach((l, j) => drawInline(ctx, `*${l}*`, x + labW / 2 - u * 0.2, top + j * rh + rh / 2 + u * 0.36, u * 1.0, { align: 'center' }));
    iot.forEach((t, j) => box(ctx, cx1, top + j * rh, colW, rh, t, u * 1.02, { lw: 4 }));
    inet.forEach((t, j) => box(ctx, cx2, top + j * rh, colW, rh, t, u * 1.02, { lw: 4 }));
    const fy = top + 5 * rh + u * 1.25;
    drawInline(ctx, 'Layers', x + labW / 2 - u * 0.2, fy, u * 0.95, { bold: true, align: 'center' });
    drawInline(ctx, 'Internet of Things', cx1 + colW / 2, fy, u * 0.95, { bold: true, align: 'center' });
    drawInline(ctx, 'Internet', cx2 + colW / 2, fy, u * 0.95, { bold: true, align: 'center' });
    drawInline(ctx, '*Figure 5.2  Comparison of Internet and IoT security protocols.*', x + w / 2, fy + u * 1.7, u * 0.78, { align: 'center' });
  },

  // Slide 6 — security / cost / performance trade-off triangle
  trilemma(ctx, x, y, w, h, u) {
    const cx = x + w / 2, top = y + u * 2.2, bot = y + h - u * 2.6, half = Math.min(w * 0.36, (bot - top) * 0.62);
    const P = [[cx, top], [cx - half, bot], [cx + half, bot]];
    ctx.lineWidth = 5; ctx.beginPath(); ctx.moveTo(...P[0]); ctx.lineTo(...P[1]); ctx.lineTo(...P[2]); ctx.closePath(); ctx.stroke();
    for (const p of P) { ctx.beginPath(); ctx.arc(p[0], p[1], u * 0.32, 0, Math.PI * 2); ctx.fill(); }
    drawInline(ctx, 'Security level', cx, top - u * 0.8, u * 1.05, { bold: true, align: 'center' });
    drawInline(ctx, 'Cost', P[1][0], bot + u * 1.4, u * 1.05, { bold: true, align: 'center' });
    drawInline(ctx, '(area/memory)', P[1][0], bot + u * 2.5, u * 0.85, { align: 'center' });
    drawInline(ctx, 'Performance', P[2][0], bot + u * 1.4, u * 1.05, { bold: true, align: 'center' });
    drawInline(ctx, '(speed/power)', P[2][0], bot + u * 2.5, u * 0.85, { align: 'center' });
    drawInline(ctx, 'balance', cx, (top + bot) / 2 + u * 0.9, u * 0.95, { align: 'center' });
  },

  // Slide 7 — taxonomy of LWC primitives (focus: symmetric ciphers)
  taxonomy(ctx, x, y, w, h, u) {
    const rootW = w * 0.6, rootH = u * 2.2, rx = x + (w - rootW) / 2;
    box(ctx, rx, y, rootW, rootH, 'LWC primitives', u * 1.05, { bold: true, lw: 5 });
    const items = ['Symmetric ciphers', 'Asymmetric ciphers', 'Cryptographic hash functions', 'Privacy homomorphism'];
    const bh = Math.min(u * 2.1, (h - rootH - u * 2) / 4.4), gx = x + w * 0.16, bw = w * 0.84;
    ctx.lineWidth = 4; ctx.beginPath(); ctx.moveTo(gx - w * 0.08, y + rootH); ctx.lineTo(gx - w * 0.08, y + rootH + u * 1.5 + 3.5 * bh * 1.1 + bh / 2); ctx.stroke();
    items.forEach((t, i) => {
      const by = y + rootH + u * 1.5 + i * bh * 1.1;
      arrow(ctx, gx - w * 0.08, by + bh / 2, gx - 6, by + bh / 2, 16, 4);
      box(ctx, gx, by, bw, bh, t, u * 0.95, { bold: i === 0, lw: i === 0 ? 7 : 3 });
    });
    drawInline(ctx, '← focus of this session', gx + bw / 2, y + rootH + u * 1.5 + bh + u * 1.15, u * 0.8, { align: 'center' });
  },

  // Slide 8 — textbook Figure 5.3 "Secure communication with symmetric-key cryptographic algorithms" (reproduced exactly):
  //   m → E_k{m} → c            (top row)
  //        ↑ k ↓     ↓ cloud ↓   (shared key k feeds E and D; c crosses the network)
  //   m ← D_k{c} ← c            (bottom row)
  symmetricFlow(ctx, x, y, w, h, u) {
    const lw = 4;
    const sW = w * 0.15, bW = w * 0.3, gx = w * 0.09;           // small box (m, c, k), big box (E/D), horizontal gap
    const bh = u * 2.3;
    const xm = x + w * 0.04, xE = xm + sW + gx, xc = xE + bW + gx;
    const yTop = y + u * 0.6, yBot = y + h - bh - u * 3.2;
    const yK = (yTop + yBot) / 2 - bh / 2;
    const s = u * 1.15;
    box(ctx, xm, yTop, sW, bh, '*m*', s, { lw });
    box(ctx, xE, yTop, bW, bh, 'E_{k}{*m*}', s, { lw });
    box(ctx, xc, yTop, sW, bh, '*c*', s, { lw });
    box(ctx, xm, yBot, sW, bh, '*m*', s, { lw });
    box(ctx, xE, yBot, bW, bh, 'D_{k}{*c*}', s, { lw });
    box(ctx, xc, yBot, sW, bh, '*c*', s, { lw });
    const kx = xE + bW / 2 - sW / 2;
    box(ctx, kx, yK, sW, bh, '*k*', s, { lw });
    // top row arrows →, bottom row arrows ←
    arrow(ctx, xm + sW, yTop + bh / 2, xE - 4, yTop + bh / 2, 18, lw);
    arrow(ctx, xE + bW, yTop + bh / 2, xc - 4, yTop + bh / 2, 18, lw);
    arrow(ctx, xc, yBot + bh / 2, xE + bW + 4, yBot + bh / 2, 18, lw);
    arrow(ctx, xE, yBot + bh / 2, xm + sW + 4, yBot + bh / 2, 18, lw);
    // key: up into E_k{m}, down into D_k{c}
    arrow(ctx, xE + bW / 2, yK, xE + bW / 2, yTop + bh + 4, 18, lw);
    arrow(ctx, xE + bW / 2, yK + bh, xE + bW / 2, yBot - 4, 18, lw);
    // network cloud between the two c boxes
    const ccx = xc + sW / 2, ccy = (yTop + bh + yBot) / 2, cr = Math.min(sW * 0.5, (yBot - yTop - bh) * 0.24);
    // cloud = clean union outline: stroke every puff at 2×lw, then erase every puff's interior (also erases the inner arcs)
    const puffs = [[0, 0.02, 0.6], [-0.72, 0.12, 0.42], [-0.33, -0.36, 0.46], [0.3, -0.4, 0.48], [0.74, 0.04, 0.42], [0.34, 0.44, 0.46], [-0.3, 0.46, 0.44]];
    ctx.lineWidth = lw * 2;
    for (const [dx, dy, r] of puffs) { ctx.beginPath(); ctx.arc(ccx + dx * cr, ccy + dy * cr, r * cr, 0, Math.PI * 2); ctx.stroke(); }
    ctx.save(); ctx.globalCompositeOperation = 'destination-out';
    for (const [dx, dy, r] of puffs) { ctx.beginPath(); ctx.arc(ccx + dx * cr, ccy + dy * cr, r * cr, 0, Math.PI * 2); ctx.fill(); }
    ctx.restore();
    const cTop = ccy - 0.88 * cr - lw, cBot = ccy + 0.9 * cr + lw;     // outer extents of the top / bottom puffs
    arrow(ctx, ccx, yTop + bh, ccx, cTop, 18, lw);
    arrow(ctx, ccx, cBot, ccx, yBot - 4, 18, lw);
    drawInline(ctx, '*Figure 5.3  Secure communication with symmetric-key cryptographic algorithms.*', x + w / 2, yBot + bh + u * 1.9, u * 0.78, { align: 'center' });
  },

  // Slide 9 — fixed-length blocks (+ padding) vs. digit-by-digit keystream
  blockVsStream(ctx, x, y, w, h, u) {
    const half = h / 2;
    drawInline(ctx, 'Block cipher', x, y + u * 1.0, u, { bold: true });
    const bw = w * 0.2, by = y + u * 1.7, bh = u * 1.8;
    for (let i = 0; i < 4; i++) box(ctx, x + i * (bw + 8), by, bw, bh, i < 3 ? 'block' : '', u * 0.85, { lw: 4 });
    ctx.save(); ctx.setLineDash([10, 8]); ctx.lineWidth = 3; ctx.strokeRect(x + 3 * (bw + 8) + bw * 0.55, by + 6, bw * 0.45 - 6, bh - 12); ctx.restore();
    drawInline(ctx, 'data', x + 3 * (bw + 8) + bw * 0.28, by + bh / 2 + u * 0.3, u * 0.8, { align: 'center' });
    drawInline(ctx, 'padding', x + 3 * (bw + 8) + bw * 0.78, by + bh + u * 0.95, u * 0.75, { align: 'center' });
    const sy = y + half + u * 0.6;
    drawInline(ctx, 'Stream cipher', x, sy, u, { bold: true });
    const n = 10, cw = (w * 0.86) / n, ry = sy + u * 0.9, rh = u * 1.5;
    const rows = [['plaintext', '1011001101'], ['keystream', '0110101001']];
    rows.forEach(([lab, bits], r) => {
      drawInline(ctx, lab, x, ry + r * (rh + u * 1.3) + rh * 0.68, u * 0.75);
      for (let i = 0; i < n; i++) box(ctx, x + w * 0.14 + i * cw, ry + r * (rh + u * 1.3), cw - 6, rh, bits[i], u * 0.85, { lw: 3 });
    });
    xorSym(ctx, x + w * 0.14 + 0.5 * cw - 3, ry + rh + u * 0.65, u * 0.42, 3);
    drawInline(ctx, 'one digit at a time', x + w * 0.57, ry + rh + u * 0.95, u * 0.75, { align: 'center' });
  },

  // Slide 11 — TEA: 64-bit block = two 32-bit halves, 128-bit key, add / XOR / shift
  teaBlock(ctx, x, y, w, h, u) {
    drawInline(ctx, '64-bit data block', x + w / 2, y + u * 1.0, u, { bold: true, align: 'center' });
    const bh = u * 2.2, by = y + u * 1.6;
    box(ctx, x, by, w / 2 - 6, bh, '32-bit unsigned', u * 0.9);
    box(ctx, x + w / 2 + 6, by, w / 2 - 6, bh, '32-bit unsigned', u * 0.9);
    const ky = by + bh + u * 2.2;
    drawInline(ctx, '128-bit key', x + w / 2, ky, u, { bold: true, align: 'center' });
    for (let i = 0; i < 4; i++) box(ctx, x + i * (w / 4) + 4, ky + u * 0.6, w / 4 - 8, u * 1.8, '32 bits', u * 0.8, { lw: 3 });
    const oy = ky + u * 4.4;
    drawInline(ctx, 'operations:  addition  ·  XOR  ·  bit shifts', x + w / 2, oy, u * 0.95, { align: 'center' });
    drawInline(ctx, 'no lookup tables', x + w / 2, oy + u * 1.4, u * 0.95, { bold: true, align: 'center' });
  },

  // Slides 15/16 — PRESENT round: key-mixing ⊕ → 16 × (4×4) S-boxes → bit permutation; ×31, then ⊕ 32nd subkey
  presentRound(ctx, x, y, w, h, u) {
    const lw = 4, rowH = u * 1.6;
    drawInline(ctx, '64-bit state', x + w / 2, y + u * 0.95, u * 0.95, { bold: true, align: 'center' });
    let cy = y + u * 1.6;
    ctx.lineWidth = lw; ctx.strokeRect(x, cy, w, rowH * 0.7);
    cy += rowH * 0.7;
    arrow(ctx, x + w / 2, cy, x + w / 2, cy + u * 0.9, 14, lw); cy += u * 0.9;
    xorSym(ctx, x + w / 2, cy + u * 0.5, u * 0.5, lw);
    drawInline(ctx, 'key-mixing (round subkey)', x + w / 2 + u * 0.9, cy + u * 0.82, u * 0.8);
    cy += u * 1.3;
    arrow(ctx, x + w / 2, cy, x + w / 2, cy + u * 0.8, 14, lw); cy += u * 0.8;
    const n = 16, sw = w / n;
    for (let i = 0; i < n; i++) box(ctx, x + i * sw + 2, cy, sw - 4, rowH, 'S', u * 0.75, { lw: 3 });
    drawInline(ctx, '16 parallel 4×4 S-boxes', x + w / 2, cy + rowH + u * 1.0, u * 0.8, { align: 'center' });
    cy += rowH + u * 1.4;
    ctx.lineWidth = 2;
    const py0 = cy, py1 = cy + u * 2.2;
    for (let b = 0; b < 32; b++) {
      const src = b, dst = b === 31 ? 31 : (b * 8) % 31;                    // illustrative bit-level wire crossing
      ctx.beginPath(); ctx.moveTo(x + (src + 0.5) * (w / 32), py0); ctx.lineTo(x + (dst + 0.5) * (w / 32), py1); ctx.stroke();
    }
    drawInline(ctx, 'bit-level permutation', x + w / 2, py1 + u * 1.0, u * 0.8, { align: 'center' });
    cy = py1 + u * 1.5;
    ctx.lineWidth = lw; ctx.strokeRect(x, cy, w, rowH * 0.7);
    drawInline(ctx, '× 31 rounds, then ⊕ 32nd round subkey (post-whitening)', x + w / 2, cy + rowH * 0.7 + u * 1.15, u * 0.85, { bold: true, align: 'center' });
  },

  // Slide 17 — generalized Feistel network over a 64-bit block, 128-bit key, 32 rounds
  feistel(ctx, x, y, w, h, u) {
    const n = 8, cw = w / n, bh = u * 1.5;
    drawInline(ctx, '64-bit block (generalized Feistel)', x + w / 2, y + u * 0.95, u * 0.95, { bold: true, align: 'center' });
    const r0 = y + u * 1.6, r1 = r0 + bh + u * 3.6;
    for (let i = 0; i < n; i++) { box(ctx, x + i * cw + 3, r0, cw - 6, bh, '', u, { lw: 3 }); box(ctx, x + i * cw + 3, r1, cw - 6, bh, '', u, { lw: 3 }); }
    for (let p = 0; p < n; p += 2) {
      const a = x + (p + 0.5) * cw, b = x + (p + 1.5) * cw, fy = r0 + bh + u * 1.2;
      ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(a, r0 + bh); ctx.lineTo(a, fy); ctx.stroke();
      box(ctx, a - cw * 0.32, fy, cw * 0.64, u * 1.3, 'F', u * 0.85, { bold: true, lw: 3 });
      arrow(ctx, a + cw * 0.32, fy + u * 0.65, b - u * 0.5, fy + u * 0.65, 12, 3);
      xorSym(ctx, b, fy + u * 0.65, u * 0.45, 3);
      ctx.beginPath(); ctx.moveTo(b, r0 + bh); ctx.lineTo(b, fy + u * 0.2); ctx.stroke();
      arrow(ctx, b, fy + u * 1.1, x + ((p + 2) % n + 0.5) * cw, r1 - 4, 12, 3);
      arrow(ctx, a, fy + u * 1.3, x + (p + 1 + 0.5) * cw - cw, r1 - 4, 12, 3);
    }
    drawInline(ctx, '128-bit secret key  ·  32 rounds', x + w / 2, r1 + bh + u * 1.3, u * 0.95, { bold: true, align: 'center' });
  },
};
