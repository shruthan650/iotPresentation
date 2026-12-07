// Ambient music for the presentation — generated live with the Web Audio API (original, no audio files, no licences).
// Layers: rolling ocean swells (filtered brown noise + slow LFO) · slow D-minor pad (Dm – B♭ – F – C, 8 s per chord,
// detuned triangle/saw voices through a low-pass) · soft bass root · sparse music-box notes from D minor pentatonic.
// Everything runs through a generated-impulse reverb and one master gain (fades on toggle / ducking).
//
//   const music = createMusic();  music.start()  (must be called from a user gesture: Enter on the landing)
//   music.setEnabled(bool)  music.duck(bool)   (duck = silent while the intro video plays its own soundtrack)
const NOTE = (n) => 440 * 2 ** ((n - 69) / 12);          // MIDI → Hz
const CHORDS = [[50, 53, 57, 62], [46, 50, 53, 58], [53, 57, 60, 65], [48, 52, 55, 60]];   // Dm, B♭, F, C
const MELODY = [62, 65, 67, 69, 72, 74, 77, 79];          // D minor pentatonic, upper register
const CHORD_LEN = 8, VOLUME = 0.2;

export function createMusic() {
  let ctx = null, master = null, enabled = true, ducked = false, timer = null, nextChord = 0, ci = 0, nextNote = 0;
  try { const v = localStorage.getItem('rp-music'); if (v !== null) enabled = v === 'on'; } catch { /* storage unavailable */ }

  function target() { return enabled && !ducked ? VOLUME : 0; }
  function ramp(sec = 1.5) { if (!master) return; const t = ctx.currentTime; master.gain.cancelScheduledValues(t); master.gain.setValueAtTime(master.gain.value, t); master.gain.linearRampToValueAtTime(target(), t + sec); }

  function build(offline = null) {
    ctx = offline || new (window.AudioContext || window.webkitAudioContext)();
    master = ctx.createGain(); master.gain.value = 0;
    const comp = ctx.createDynamicsCompressor(); comp.threshold.value = -18; comp.ratio.value = 3;
    master.connect(comp).connect(ctx.destination);
    // reverb (generated impulse: 4.5 s decaying stereo noise)
    const ir = ctx.createBuffer(2, ctx.sampleRate * 4.5, ctx.sampleRate);
    for (let c = 0; c < 2; c++) { const d = ir.getChannelData(c); for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / d.length) ** 3; }
    const verb = ctx.createConvolver(); verb.buffer = ir;
    const wet = ctx.createGain(); wet.gain.value = 0.55; verb.connect(wet).connect(master);
    const dry = ctx.createGain(); dry.gain.value = 0.6; dry.connect(master);
    ctx._verb = verb; ctx._dry = dry;
    // ocean: brown noise → low-pass → swell LFO
    const nb = ctx.createBuffer(1, ctx.sampleRate * 6, ctx.sampleRate), nd = nb.getChannelData(0);
    let last = 0; for (let i = 0; i < nd.length; i++) { last = (last + 0.02 * (Math.random() * 2 - 1)) / 1.02; nd[i] = last * 3.2; }
    const sea = ctx.createBufferSource(); sea.buffer = nb; sea.loop = true;
    const lp = ctx.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 520;
    const swell = ctx.createGain(); swell.gain.value = 0.32;
    const lfo = ctx.createOscillator(); lfo.frequency.value = 0.075; const lfoAmt = ctx.createGain(); lfoAmt.gain.value = 0.22;
    lfo.connect(lfoAmt).connect(swell.gain);
    sea.connect(lp).connect(swell); swell.connect(dry); swell.connect(verb);
    sea.start(); lfo.start();
  }

  function voice(freq, t0, dur, { type = 'triangle', gain = 0.05, cutoff = 900, detune = 0, attack = 2.5, release = 3 } = {}) {
    const o = ctx.createOscillator(); o.type = type; o.frequency.value = freq; o.detune.value = detune;
    const f = ctx.createBiquadFilter(); f.type = 'lowpass'; f.frequency.value = cutoff;
    const g = ctx.createGain(); g.gain.setValueAtTime(0, t0);
    g.gain.linearRampToValueAtTime(gain, t0 + attack); g.gain.setValueAtTime(gain, t0 + dur - release);
    g.gain.linearRampToValueAtTime(0, t0 + dur);
    o.connect(f).connect(g); g.connect(ctx._dry); g.connect(ctx._verb);
    o.start(t0); o.stop(t0 + dur + 0.1);
  }
  function chime(freq, t0) {                               // music-box: sine + octave partial, quick decay
    for (const [m, a] of [[1, 0.05], [2, 0.012]]) {
      const o = ctx.createOscillator(); o.type = 'sine'; o.frequency.value = freq * m;
      const g = ctx.createGain(); g.gain.setValueAtTime(0, t0); g.gain.linearRampToValueAtTime(a, t0 + 0.01); g.gain.exponentialRampToValueAtTime(0.0001, t0 + 2.6);
      o.connect(g); g.connect(ctx._verb); g.connect(ctx._dry); o.start(t0); o.stop(t0 + 2.7);
    }
  }

  function schedule(until = null) {
    const horizon = until ?? ctx.currentTime + 2.5;
    while (nextChord < horizon) {
      const ch = CHORDS[ci % CHORDS.length], dur = CHORD_LEN + 2.5;            // chords overlap for a seamless pad
      ch.forEach((n, k) => {
        voice(NOTE(n), nextChord, dur, { gain: 0.034, detune: -6 + 4 * k });
        voice(NOTE(n), nextChord, dur, { type: 'sawtooth', gain: 0.012, cutoff: 700, detune: 7 - 3 * k });
      });
      voice(NOTE(ch[0] - 12), nextChord, dur, { type: 'sine', gain: 0.07, cutoff: 300, attack: 3 });
      nextChord += CHORD_LEN; ci++;
    }
    while (nextNote < horizon) {
      if (Math.random() < 0.7) chime(NOTE(MELODY[Math.floor(Math.random() * MELODY.length)]), nextNote);
      nextNote += 1.4 + Math.random() * 2.4;
    }
  }

  const api = {
    get enabled() { return enabled; },
    start() {
      if (!ctx) { build(); nextChord = ctx.currentTime + 0.1; nextNote = nextChord + 3; timer = setInterval(schedule, 500); schedule(); }
      if (ctx.state === 'suspended') ctx.resume();
      ramp(3);
    },
    setEnabled(on) {
      enabled = on;
      try { localStorage.setItem('rp-music', on ? 'on' : 'off'); } catch { /* ignore */ }
      if (ctx) { if (on && ctx.state === 'suspended') ctx.resume(); ramp(1.2); }
    },
    duck(on) { ducked = on; ramp(on ? 0.8 : 3); },
    dispose() { clearInterval(timer); ctx?.close(); },
    /** Render `seconds` of the same music offline (showcase soundtrack) → 16-bit stereo WAV bytes. */
    async renderWav(seconds, rate = 44100) {
      const off = new OfflineAudioContext(2, Math.ceil(seconds * rate), rate);
      build(off);
      master.gain.setValueAtTime(0, 0); master.gain.linearRampToValueAtTime(VOLUME, 3);
      master.gain.setValueAtTime(VOLUME, seconds - 4); master.gain.linearRampToValueAtTime(0, seconds - 0.5);
      nextChord = 0.1; nextNote = 3; ci = 0;
      schedule(seconds);
      const buf = await off.startRendering();
      const n = buf.length, out = new DataView(new ArrayBuffer(44 + n * 4));
      const str = (o, t) => { for (let i = 0; i < t.length; i++) out.setUint8(o + i, t.charCodeAt(i)); };
      str(0, 'RIFF'); out.setUint32(4, 36 + n * 4, true); str(8, 'WAVEfmt '); out.setUint32(16, 16, true);
      out.setUint16(20, 1, true); out.setUint16(22, 2, true); out.setUint32(24, rate, true); out.setUint32(28, rate * 4, true);
      out.setUint16(32, 4, true); out.setUint16(34, 16, true); str(36, 'data'); out.setUint32(40, n * 4, true);
      const L = buf.getChannelData(0), Rr = buf.getChannelData(1);
      for (let i = 0; i < n; i++) {
        out.setInt16(44 + i * 4, Math.max(-1, Math.min(1, L[i] * 1.6)) * 32767, true);
        out.setInt16(46 + i * 4, Math.max(-1, Math.min(1, Rr[i] * 1.6)) * 32767, true);
      }
      return new Uint8Array(out.buffer);
    },
  };
  return api;
}
