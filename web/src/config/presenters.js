// ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────
// PRESENTERS — edit this file to rename, reorder or retopic presenters. Nothing about presenters lives in the 3D models.
//
//   name     shown on the presenter-introduction title card
//   island   key into assets/data/route.json → islands (marineford | skypiea | fishman | wano | elbaf); the sailing
//            route, island reveal, scroll and lighting are all looked up from it
//   topic    as assigned in pptContent/Lightweight Cryptography Presentation Plan.pdf (presenter table, page 1)
//   slides   [first, last] slide numbers from the same table; the slide bodies live in src/content/slides.js
// ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────
export const PRESENTERS = [
  { name: 'Inchara',  island: 'marineford', topic: 'Traditional vs. Lightweight Security Architectures', slides: [1, 4] },
  { name: 'Diksha',   island: 'skypiea',    topic: 'Introduction to Lightweight Cryptography',            slides: [5, 7] },
  { name: 'Shruthan', island: 'fishman',    topic: 'Symmetric-Key LWC Algorithms, TEA & SEA',            slides: [8, 14] },
  { name: 'Prajwal',  island: 'wano',       topic: 'PRESENT & HIGHT Ciphers',                            slides: [15, 18] },
  { name: 'Manya',    island: 'elbaf',      topic: 'Comparison of Symmetric LWC Algorithms',             slides: [19, 21] },
];

export const ISLAND_NAMES = {
  marineford: 'Marineford', skypiea: 'Skypiea', fishman: 'Fishman Island', wano: 'Wano', elbaf: 'Elbaf',
};

export const SITE = {
  title: 'ROGER PIRATES',
  deck: 'IoT Security Architectures & Lightweight Cryptography',
  // Introduction video (supplied separately). Put the file at web/public/media/intro.mp4 or change this path.
  // If it is missing, a short title card is shown instead and the experience continues.
  introVideo: '/media/intro.mp4',
  // Phase 3 ending, rendered in Blender (assets/blender/scripts/outro/make_outro.py -> roger_pirates_outro.mp4).
  outroVideo: '/media/outro.mp4',
};
