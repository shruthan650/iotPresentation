// Shared easing + tiny tween helpers driven by the single render loop (no setTimeout-based animation).
export const clamp01 = (x) => Math.min(1, Math.max(0, x));
export const ease = {
  linear: (t) => t,
  smooth: (t) => t * t * (3 - 2 * t),
  smoother: (t) => t * t * t * (t * (t * 6 - 15) + 10),
  out: (t) => 1 - (1 - t) ** 2,
  in: (t) => t * t,
  inOutCubic: (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2),
};

// Test hook: ?fast=1 compresses cinematic time (used by the automated end-to-end test only).
const params = new URLSearchParams(location.search);
// ?speed=0.25 (showcase capture only): everything runs at quarter speed so a screen recorder catches every frame;
// CSS transitions are slowed separately by the recorder (CDP Animation.setPlaybackRate).
export const SPEED = params.get('fast') === '1' ? 8 : params.has('speed') ? Math.min(1, Math.max(0.05, +params.get('speed'))) : 1;
export const SLOWMO = SPEED < 1;

/** Wait for `seconds` of loop time (respects SPEED); resolves via the world's per-frame ticker. */
export function makeWaiter(ticker) {
  return (seconds) => new Promise((resolve) => {
    let t = 0;
    const off = ticker((dt) => { t += dt; if (t >= seconds) { off(); resolve(); } });
  });
}
