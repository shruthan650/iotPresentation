// Central application state. presenterIndex and slideIndex live ONLY here.
// Every transition is checked against ALLOWED; an invalid or duplicate transition is refused (returns false) and
// logged, so double-clicks / key repeats can never start a sequence twice.
export const S = Object.freeze({
  INTRO: 'INTRO',
  INTRO_VIDEO: 'INTRO_VIDEO',
  WORLD_LOADING: 'WORLD_LOADING',
  OPENING_CINEMATIC: 'OPENING_CINEMATIC',
  READY_TO_SAIL: 'READY_TO_SAIL',
  SAILING: 'SAILING',
  PRESENTER_INTRO: 'PRESENTER_INTRO',
  ISLAND_REVEAL: 'ISLAND_REVEAL',
  ISLAND_ARRIVAL: 'ISLAND_ARRIVAL',
  READY_TO_PRESENT: 'READY_TO_PRESENT',
  PRESENTATION: 'PRESENTATION',
  PRESENTATION_COMPLETE: 'PRESENTATION_COMPLETE',      // fifth presenter's final slide done
  CLOSING_PARCHMENT: 'CLOSING_PARCHMENT',
  FINAL_PRESENTATION_COMPLETE: 'FINAL_PRESENTATION_COMPLETE',
  OUTRO_PLAYING: 'OUTRO_PLAYING',                      // the Blender-rendered ending MP4
  CLEANUP: 'CLEANUP',
  PRESENTATION_FINISHED: 'PRESENTATION_FINISHED',      // terminal: page stays open, completely inactive
});

const ALLOWED = {
  INTRO: ['INTRO_VIDEO'],
  INTRO_VIDEO: ['WORLD_LOADING', 'OPENING_CINEMATIC'],
  WORLD_LOADING: ['OPENING_CINEMATIC'],
  OPENING_CINEMATIC: ['READY_TO_SAIL'],
  READY_TO_SAIL: ['SAILING', 'ISLAND_REVEAL'],                 // ISLAND_REVEAL = survey this island again / return to the previous one
  SAILING: ['PRESENTER_INTRO'],
  PRESENTER_INTRO: ['ISLAND_REVEAL'],
  ISLAND_REVEAL: ['ISLAND_ARRIVAL'],
  ISLAND_ARRIVAL: ['READY_TO_PRESENT'],
  READY_TO_PRESENT: ['PRESENTATION', 'SAILING', 'ISLAND_REVEAL'],
  PRESENTATION: ['READY_TO_SAIL', 'PRESENTATION_COMPLETE'],
  PRESENTATION_COMPLETE: ['CLOSING_PARCHMENT'],
  CLOSING_PARCHMENT: ['FINAL_PRESENTATION_COMPLETE'],
  FINAL_PRESENTATION_COMPLETE: ['OUTRO_PLAYING'],
  OUTRO_PLAYING: ['CLEANUP'],
  CLEANUP: ['PRESENTATION_FINISHED'],
  PRESENTATION_FINISHED: [],
};

export function createStore(presenterCount) {
  const listeners = new Set();
  const store = {
    state: S.INTRO,
    presenterIndex: -1,          // -1 until the first SAIL; then the presenter being sailed to / presented
    slideIndex: 0,
    history: [],
    presenterCount,
    can(to) { return ALLOWED[store.state].includes(to); },
    go(to, patch = {}) {
      if (!store.can(to)) {
        console.warn(`[state] refused ${store.state} → ${to}`);
        return false;
      }
      const from = store.state;
      Object.assign(store, patch);
      store.state = to;
      store.history.push({ from, to, at: +performance.now().toFixed(0), presenterIndex: store.presenterIndex });
      for (const l of listeners) l(to, from, store);
      return true;
    },
    subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn); },
  };
  return store;
}
