// Roger Pirates website (Phase 2).
//   dev:      /assets/exports/web/*  → D:\RogerPirates\assets\exports\web\*   (GLBs, KTX2, HDRIs)
//             /assets/data/*         → D:\RogerPirates\assets\data\*          (route.json, lighting_presets.json)
//             /basis/*               → three's KTX2 (Basis) transcoder
//   build:    the same files are copied into dist/ so `npm run preview` (or any static server) works fully offline.
// The runtime environment modules are REUSED from tools/viewer/env via the @env alias; 'three' is pinned to this app's
// copy so the env modules and the app share ONE three instance.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';

const here = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(here, '..');
const THREE_DIR = path.join(here, 'node_modules', 'three');
const SERVE = [
  ['/assets/exports/web/', path.join(ROOT, 'assets', 'exports', 'web')],
  ['/assets/data/', path.join(ROOT, 'assets', 'data')],
  ['/basis/', path.join(THREE_DIR, 'examples', 'jsm', 'libs', 'basis')],
];
const MIME = { '.glb': 'model/gltf-binary', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.ktx2': 'image/ktx2',
  '.hdr': 'application/octet-stream', '.js': 'text/javascript', '.wasm': 'application/wasm', '.mp4': 'video/mp4', '.webm': 'video/webm' };
const SKIP = /(^|[\\/])(tests|env_lookdev\.glb)$/;          // dev-only exports are not shipped

function staticDir(prefix, dir) {
  return (req, res, next) => {
    if (!req.url.startsWith(prefix)) return next();
    const rel = decodeURIComponent(req.url.slice(prefix.length).split('?')[0]);
    const file = path.resolve(dir, rel);
    if (!file.startsWith(dir) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.statusCode = 404; return res.end('not found'); }
    res.setHeader('Content-Type', MIME[path.extname(file)] || 'application/octet-stream');
    fs.createReadStream(file).pipe(res);
  };
}

function copyTree(src, dst) {
  fs.mkdirSync(dst, { recursive: true });
  for (const e of fs.readdirSync(src, { withFileTypes: true })) {
    const s = path.join(src, e.name), d = path.join(dst, e.name);
    if (SKIP.test(s)) continue;
    if (e.isDirectory()) copyTree(s, d); else fs.copyFileSync(s, d);
  }
}

export default defineConfig({
  root: here,
  resolve: {
    alias: [
      { find: '@env', replacement: path.join(ROOT, 'tools', 'viewer', 'env') },
      { find: /^three$/, replacement: path.join(THREE_DIR, 'build', 'three.module.js') },
      { find: /^three\/addons\/(.*)$/, replacement: path.join(THREE_DIR, 'examples', 'jsm').replace(/\\/g, '/') + '/$1' },
    ],
    dedupe: ['three'],
  },
  server: { port: 5180, strictPort: false, fs: { allow: [ROOT] } },
  preview: { port: 5181 },
  build: { target: 'es2022', chunkSizeWarningLimit: 1500 },
  plugins: [{
    name: 'rp-assets',
    configureServer(server) { for (const [p, d] of SERVE) server.middlewares.use(staticDir(p, d)); },
    configurePreviewServer(server) { for (const [p, d] of SERVE) server.middlewares.use(staticDir(p, d)); },
    closeBundle() {
      const out = path.join(here, 'dist');
      if (!fs.existsSync(out)) return;
      for (const [p, d] of SERVE) copyTree(d, path.join(out, p));
    },
  }],
});
