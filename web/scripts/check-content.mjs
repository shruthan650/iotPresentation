// Content check: presenter config + slide data against the PDF slide plan (pptContent/…Presentation Plan.pdf).
// The expected values below are copied from the PDF's presenter table and slide headings.
import { PRESENTERS } from '../src/config/presenters.js';
import { SLIDES, slidesFor } from '../src/content/slides.js';

const PDF = {
  presenters: [
    ['Traditional vs. Lightweight Security Architectures', 1, 4],
    ['Introduction to Lightweight Cryptography', 5, 7],
    ['Symmetric-Key LWC Algorithms, TEA & SEA', 8, 14],
    ['PRESENT & HIGHT Ciphers', 15, 18],
    ['Comparison of Symmetric LWC Algorithms', 19, 21],
  ],
  headings: {
    1: 'Traditional Internet vs. IoT Security Protocol Stacks', 2: 'Network-Layer Security — IPSec & Host Identity Protocol (HIP)',
    3: 'Transport-Layer Security — TLS vs. DTLS in IoT', 4: 'Application-Layer Security & End-to-End Trade-offs',
    5: 'IoT Growth & Resource-Constrained Smart Objects', 6: 'Defining Lightweight Cryptography (LWC)', 7: 'LWC Landscape & Presentation Roadmap',
    8: 'Fundamentals of Symmetric-Key Cryptography', 9: 'Block Ciphers vs. Stream Ciphers', 10: 'Key Design Goals for Lightweight Symmetric Ciphers',
    11: 'Tiny Encryption Algorithm (TEA) — Architecture & Design', 12: 'TEA Weaknesses & Evolution (XTEA and Variants)',
    13: 'Scalable Encryption Algorithm (SEA) — Parameterized Design', 14: 'SEA — Advantages, Trade-offs & TEA vs. SEA Recap',
    15: 'PRESENT Cipher — Hardware-Oriented SPN Design', 16: 'PRESENT — 31-Round Internal Structure', 17: 'HIGHT Cipher — Generalized Feistel Architecture',
    18: 'HIGHT — Operations & On-the-Fly Key Schedule', 19: 'When to Choose LWC Over Conventional Ciphers (AES)', 20: 'Hardware vs. Software Evaluation Metrics',
    21: 'Comparative Summary Matrix & Conclusion',
  },
};
let fail = 0;
const ok = (c, m) => { console.log(`${c ? 'PASS' : 'FAIL'}  ${m}`); if (!c) fail++; };
ok(PRESENTERS.length === 5, '5 presenters configured');
PRESENTERS.forEach((p, i) => {
  const [topic, a, b] = PDF.presenters[i];
  ok(p.topic === topic && p.slides[0] === a && p.slides[1] === b, `Presenter ${i + 1} ${p.name}: "${p.topic}" slides ${p.slides.join('–')}`);
  ok(slidesFor(p).length === b - a + 1, `  ${b - a + 1} slides present`);
});
ok(Object.keys(SLIDES).length === 21, '21 slides in total');
for (const [n, h] of Object.entries(PDF.headings)) ok(SLIDES[n]?.title === h, `slide ${n} heading matches the PDF`);
for (const [n, s] of Object.entries(SLIDES)) ok(s.bullets.length > 0 && s.bullets.every((b) => b.text !== undefined), `slide ${n} has bullet content`);
console.log(fail ? `\n${fail} check(s) FAILED` : '\nall content checks passed');
process.exit(fail ? 1 : 0);
