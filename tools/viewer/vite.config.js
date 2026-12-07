// Validation viewer dev server.
//   /assets/*  -> D:\RogerPirates\assets\*        (GLBs, textures, data)
//   /basis/*   -> three/examples/jsm/libs/basis/*  (KTX2 transcoder)
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';

const here = path.dirname(fileURLToPath(import.meta.url));
const ASSETS = path.resolve(here, '..', '..', 'assets');
const BASIS = path.resolve(here, '..', 'node_modules', 'three', 'examples', 'jsm', 'libs', 'basis');

const MIME = { '.glb': 'model/gltf-binary', '.gltf': 'model/gltf+json', '.json': 'application/json',
  '.png': 'image/png', '.jpg': 'image/jpeg', '.ktx2': 'image/ktx2', '.js': 'text/javascript', '.wasm': 'application/wasm' };

function staticDir(prefix, dir) {
  return (req, res, next) => {
    if (!req.url.startsWith(prefix)) return next();
    const rel = decodeURIComponent(req.url.slice(prefix.length).split('?')[0]);
    const file = path.resolve(dir, rel);
    if (!file.startsWith(dir) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.statusCode = 404; return res.end('not found'); }
    res.setHeader('Content-Type', MIME[path.extname(file)] || 'application/octet-stream');
    res.setHeader('Cache-Control', 'no-store');
    fs.createReadStream(file).pipe(res);
  };
}

export default defineConfig({
  root: here,
  server: { port: 5174, strictPort: false },
  plugins: [{
    name: 'rp-static',
    configureServer(server) {
      server.middlewares.use(staticDir('/assets/', ASSETS));
      server.middlewares.use(staticDir('/basis/', BASIS));
    },
  }],
});
