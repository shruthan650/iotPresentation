// Inline rich text on a 2D canvas: *italic*, _{subscript}, ^{superscript}; runs can be bold (labels).
// Everything is drawn in black — the parchment shader turns canvas alpha into sepia ink.
export const FONT = '"EB Garamond", Georgia, "Times New Roman", serif';

export function parseInline(str, { bold = false, italic = false } = {}) {
  const runs = [];
  let i = 0, buf = '', it = italic;
  const flush = (extra = {}) => { if (buf) runs.push({ text: buf, bold, italic: it, ...extra }); buf = ''; };
  while (i < str.length) {
    const c = str[i];
    if ((c === '_' || c === '^') && str[i + 1] === '{') {
      const end = str.indexOf('}', i + 2);
      flush();
      runs.push({ text: str.slice(i + 2, end), bold, italic: it, shift: c === '_' ? 'sub' : 'sup' });
      i = end + 1; continue;
    }
    if (c === '*') { flush(); it = !it; i++; continue; }
    buf += c; i++;
  }
  flush();
  return runs;
}

function fontOf(r, size) {
  const s = r.shift ? size * 0.66 : size;
  return `${r.italic ? 'italic ' : ''}${r.bold ? '700' : '500'} ${s.toFixed(1)}px ${FONT}`;
}

/** Split runs into word tokens (keeping styles) so lines can wrap at spaces. Sub/sup stick to the previous word. */
function tokens(runs) {
  const out = [];
  for (const r of runs) {
    if (r.shift) { (out.length ? out[out.length - 1] : out[out.push([]) - 1]).push(r); continue; }
    const parts = r.text.split(/(\s+)/);
    for (const p of parts) {
      if (!p) continue;
      if (/^\s+$/.test(p)) { out.push(' '); continue; }
      if (out.length && out[out.length - 1] !== ' ' && Array.isArray(out[out.length - 1])) out[out.length - 1].push({ ...r, text: p });
      else out.push([{ ...r, text: p }]);
    }
  }
  return out;
}

/** Lay out runs into lines no wider than maxW. Returns lines of positioned pieces. */
export function layout(ctx, runs, maxW, size, indent2 = 0) {
  const toks = tokens(runs);
  const lines = [[]];
  let x = 0, first = true;
  const spaceW = (ctx.font = fontOf({}, size), ctx.measureText(' ').width);
  const wordW = (w) => w.reduce((a, r) => { ctx.font = fontOf(r, size); return a + ctx.measureText(r.text).width; }, 0);
  let pendingSpace = false;
  for (const t of toks) {
    if (t === ' ') { pendingSpace = true; continue; }
    const w = wordW(t);
    const limit = first ? maxW : maxW - indent2;
    const sp = pendingSpace && x > 0 ? spaceW : 0;
    if (x + sp + w > limit && x > 0) { lines.push([]); x = 0; first = false; pendingSpace = false; }
    else if (sp) x += sp;
    pendingSpace = false;
    let cx = x;
    for (const r of t) {
      ctx.font = fontOf(r, size);
      lines[lines.length - 1].push({ ...r, x: cx + (lines.length > 1 ? indent2 : 0) });
      cx += ctx.measureText(r.text).width;
    }
    x = cx;
  }
  return lines;
}

export function drawLines(ctx, lines, x, y, size, lineH) {
  ctx.textBaseline = 'alphabetic';
  lines.forEach((line, li) => {
    for (const p of line) {
      ctx.font = fontOf(p, size);
      const dy = p.shift === 'sub' ? size * 0.22 : p.shift === 'sup' ? -size * 0.38 : 0;
      ctx.fillText(p.text, x + p.x, y + li * lineH + dy);
    }
  });
  return lines.length * lineH;
}

/** Draw a short rich string in one line, centred or left-aligned at (x, y). Returns its width. */
export function drawInline(ctx, str, x, y, size, { bold = false, align = 'left' } = {}) {
  const runs = parseInline(str, { bold });
  const lines = layout(ctx, runs, 1e9, size);
  const w = lines[0].reduce((a, p) => { ctx.font = fontOf(p, size); return Math.max(a, p.x + ctx.measureText(p.text).width); }, 0);
  drawLines(ctx, lines, align === 'center' ? x - w / 2 : x, y, size, size);
  return w;
}
