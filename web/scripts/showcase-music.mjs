// Renders the site's own generative music offline (same code as the live soundtrack) → showcase/soundtrack.wav
//   node scripts/showcase-music.mjs <seconds>
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import { chromium } from 'playwright-core';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const secs = +process.argv[2];
const server = await createServer({ configFile: path.join(ROOT, 'vite.config.js'), logLevel: 'error' }); await server.listen();
const base = server.resolvedUrls.local[0].replace(/\/$/, '');
const browser = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true });
const page = await browser.newPage();
await page.goto(base + '/');
await page.waitForFunction(() => window.__RP?.renderMusicWav, null, { timeout: 60000 });
const b64 = await page.evaluate((s) => window.__RP.renderMusicWav(s), secs);
const out = path.resolve(ROOT, '..', 'showcase', 'soundtrack.wav');
fs.writeFileSync(out, Buffer.from(b64, 'base64'));
console.log(`wrote ${out} (${(fs.statSync(out).size / 1e6).toFixed(1)} MB, ${secs} s)`);
await browser.close(); await server.close();
