// DOM layer: landing, intro video, loading bar, title cards, captions, island labels, buttons, fades.
// All button clicks go through ONE delegated listener (no per-button listeners, nothing accumulates).
import { SPEED, SLOWMO } from '../core/time.js';

const $ = (id) => document.getElementById(id);
const wait = (ms) => new Promise((r) => setTimeout(r, ms / SPEED));

export function createUI() {
  const el = {
    landing: $('landing'), embers: $('embers'), video: $('video'), introVideo: $('introVideo'), fallback: $('videoFallback'),
    loading: $('loading'), bar: document.querySelector('#loading .bar i'), labels: $('labels'), card: $('card'), caption: $('caption'),
    btnSail: $('btnSail'), btnView: $('btnView'), btnSurvey: $('btnSurvey'), btnBack: $('btnBack'), btnMusic: $('btnMusic'), deckBar: $('deckBar'), counter: $('slideCounter'), fade: $('fade'), ui: $('ui'),
  };
  const actions = new Map();
  const onClick = (ev) => {
    const b = ev.target.closest('[data-action]');
    if (!b || b.disabled) return;
    const fn = actions.get(b.dataset.action);
    if (fn) fn(b);
  };
  el.ui.addEventListener('click', onClick);
  el.btnMusic.addEventListener('click', onClick);

  // ---- landing embers (drawn from the main loop while the landing is visible)
  const ectx = el.embers.getContext('2d');
  const embers = Array.from({ length: 70 }, () => ({ x: Math.random(), y: Math.random(), r: 0.6 + Math.random() * 2.2, s: 0.01 + Math.random() * 0.03, p: Math.random() * 6.28 }));
  let landingOn = true;
  function drawEmbers(dt) {
    if (!landingOn) return;
    const c = el.embers, w = (c.width = innerWidth), h = (c.height = innerHeight);
    ectx.clearRect(0, 0, w, h);
    // drifting sea-fog bands
    for (let i = 0; i < 3; i++) {
      const g = ectx.createLinearGradient(0, h * (0.55 + i * 0.12), 0, h * (0.75 + i * 0.12));
      g.addColorStop(0, 'rgba(120,150,200,0)'); g.addColorStop(0.5, `rgba(120,150,200,${0.035 + i * 0.01})`); g.addColorStop(1, 'rgba(120,150,200,0)');
      ectx.fillStyle = g; ectx.fillRect(0, 0, w, h);
    }
    for (const e of embers) {
      e.y -= e.s * dt; e.p += dt;
      if (e.y < -0.02) { e.y = 1.02; e.x = Math.random(); }
      const x = (e.x + Math.sin(e.p * 0.7) * 0.01) * w, y = e.y * h, a = 0.35 + 0.35 * Math.sin(e.p * 2);
      ectx.fillStyle = `rgba(255,${170 + 40 * Math.sin(e.p)},90,${a})`;
      ectx.beginPath(); ectx.arc(x, y, e.r, 0, Math.PI * 2); ectx.fill();
    }
  }

  const ui = {
    el,
    on(action, fn) { actions.set(action, fn); },
    update(dt) { drawEmbers(dt); },
    hideLanding() { landingOn = false; el.landing.classList.remove('show'); setTimeout(() => ectx.clearRect(0, 0, el.embers.width, el.embers.height), 1000); },

    /** Full-screen intro video. Resolves when it ends (or after a short title card if the file can't play). */
    playVideo(src, fallbackText) {
      return new Promise((resolve) => {
        const v = el.introVideo;
        let done = false;
        const finish = async () => {
          if (done) return; done = true;
          el.video.classList.remove('show');
          await wait(900);
          v.pause(); v.removeAttribute('src'); v.load();        // release the decoder + buffers
          resolve();
        };
        const fail = async () => {
          if (done) return;
          el.fallback.querySelector('p').textContent = fallbackText;
          el.fallback.classList.add('show');
          await wait(3000);
          finish();
        };
        v.onended = finish; v.onerror = fail;
        v.controls = false; v.src = src;
        el.video.classList.add('show');
        v.play().catch(() => {                                  // autoplay with sound blocked → retry muted
          v.muted = true; v.play().catch(fail);
        });
        ui.skipVideo = finish;
        if (SPEED > 1) setTimeout(finish, 1500);                // automated test: don't sit through the whole film
        if (SLOWMO) v.playbackRate = SPEED;                    // showcase capture
      });
    },

    /** Phase 3 ending: the pre-rendered Blender MP4, full-screen in the same video layer as the intro (16:9, contain,
     *  no controls). Resolves { ended: true } ONLY on the native 'ended' event; { ended: false, error } on failure:
     *  never a fake completion. */
    /** Buffer the ending early (idle video element, layer still hidden) so playback starts without a cold decode. */
    preloadOutro(src) {
      const v = el.introVideo;
      if (v.dataset.preloaded === src) return;
      v.preload = 'auto'; v.muted = true; v.src = src; v.load(); v.dataset.preloaded = src;
      // warm the hardware decoder (hidden): a brief muted play → pause → rewind removes the start-up hitch later
      v.addEventListener('canplay', () => { v.play().then(() => setTimeout(() => { if (v.dataset.outro !== '1') { v.pause(); v.currentTime = 0; } }, 250)).catch(() => {}); }, { once: true });
    },
    playOutro(src, { onNearEnd = null, onCovered = null } = {}) {
      return new Promise((resolve) => {
        const v = el.introVideo;
        let settled = false;
        const done = (r) => { if (!settled) { settled = true; v.onended = v.onerror = v.ontimeupdate = null; resolve(r); } };
        v.onended = () => done({ ended: true });
        let near = false;
        v.ontimeupdate = () => { if (!near && v.duration - v.currentTime < 2.2) { near = true; onNearEnd?.(); } };
        v.onerror = () => done({ ended: false, error: `video error ${v.error?.code ?? '?'}: ${v.error?.message ?? ''}` });
        el.fallback.classList.remove('show');
        v.controls = false; v.loop = false; v.muted = true;            // the ending is silent; the ship's music carries it
        v.dataset.outro = '1';                                        // the warm-up must not pause the real playback
        if (v.dataset.preloaded !== src) v.src = src;
        v.currentTime = 0;
        v.addEventListener('playing', () => onCovered?.(), { once: true });   // video is running → hidden 3D can stop
        if (SPEED > 1) v.playbackRate = 8;                            // automated test only: still a real, native 'ended'
        if (SLOWMO) v.playbackRate = SPEED;                           // showcase capture
        el.video.classList.add('show');
        v.play().catch((e) => done({ ended: false, error: `play() rejected: ${e.message}` }));
      });
    },
    /** After the ending: stop + release the video and remove every piece of UI. */
    teardown() {
      const v = el.introVideo;
      v.pause(); v.removeAttribute('src'); v.load();
      el.ui.removeEventListener('click', onClick); el.btnMusic.removeEventListener('click', onClick);
      actions.clear(); landingOn = false;
      el.video.classList.remove('show');
      for (const id of ['video', 'ui', 'btnMusic', 'labels', 'card', 'caption', 'loading', 'landing']) document.getElementById(id)?.remove();
    },

    loadingProgress(p) { el.bar.style.width = `${(p * 100).toFixed(0)}%`; },
    showLoading(on) { el.loading.classList.toggle('show', on); },

    async fadeOut(ms = 450) { el.fade.style.transitionDuration = `${ms / Math.max(SPEED, 1)}ms`; el.fade.style.opacity = '1'; await wait(ms); },
    async fadeIn(ms = 450) { el.fade.style.transitionDuration = `${ms / Math.max(SPEED, 1)}ms`; el.fade.style.opacity = '0'; await wait(ms); },

    showCard({ kicker, name, topic, slides }) {
      el.card.querySelector('.card-kicker').textContent = kicker;
      el.card.querySelector('.card-name').textContent = name;
      el.card.querySelector('.card-topic').textContent = topic;
      el.card.querySelector('.card-slides').textContent = slides;
      el.card.classList.add('show');
    },
    hideCard() { el.card.classList.remove('show'); },

    showCaption(title, sub) { el.caption.innerHTML = `${sub ? `<small>${sub}</small>` : ''}${title}`; el.caption.classList.add('show'); },
    hideCaption() { el.caption.classList.remove('show'); },

    /** Island labels during the route reveal: items = [{ text, sub, world: Vector3 }], project(v) → {x,y,visible}. */
    setLabels(items) {
      el.labels.innerHTML = '';
      ui._labels = items.map((it) => { const d = document.createElement('div'); d.className = 'lbl'; d.innerHTML = `${it.text}<small>${it.sub}</small>`; el.labels.appendChild(d); return { ...it, d }; });
    },
    updateLabels(project) {
      for (const l of ui._labels || []) {
        const p = project(l.world);
        l.d.style.display = p.visible ? '' : 'none';
        l.d.style.left = `${p.x}px`; l.d.style.top = `${p.y}px`;
      }
    },
    showLabels(on) { el.labels.classList.toggle('show', on); },

    sailButton(on, enabled = true) { el.btnSail.hidden = !on; el.btnSail.disabled = !enabled; },
    viewButton(on, enabled = true) { el.btnView.hidden = !on; el.btnView.disabled = !enabled; },
    /** Island navigation beside Set Sail: survey = this island (name), back = previous island (name or null). */
    navButtons(survey, back) {
      el.btnSurvey.hidden = !survey; el.btnBack.hidden = !back;
      if (survey) { el.btnSurvey.textContent = `🔭 Spyglass on ${survey}`; el.btnSurvey.disabled = false; }
      if (back) { el.btnBack.textContent = `🗺 Return to ${back}`; el.btnBack.disabled = false; }
    },
    hideAllButtons() { for (const b of [el.btnSail, el.btnView, el.btnSurvey, el.btnBack]) b.hidden = true; },
    musicButton(show, on) { el.btnMusic.hidden = !show; el.btnMusic.setAttribute('aria-pressed', String(on)); el.btnMusic.querySelector('.lbl').textContent = on ? 'Music' : 'Muted'; },
    deckBar(on) { el.deckBar.hidden = !on; },
    counter(i, n) { el.counter.textContent = `${i + 1} / ${n}`; },
    deckButtons(i, n, isLastPresenter) {
      el.deckBar.querySelector('[data-action="prev"]').disabled = i === 0;
      el.deckBar.querySelector('[data-action="next"]').textContent = i === n - 1 ? (isLastPresenter ? 'Finish ▶' : 'Done ▶') : 'Next ▶';
    },
  };
  return ui;
}
