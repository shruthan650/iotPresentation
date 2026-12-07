// ONE keydown listener for the whole site, dispatched by the current state. Handlers are registered per state, so
// keys never reach anything else: while PRESENTATION is active, arrows/Escape are consumed here (preventDefault +
// stopImmediatePropagation) and nothing else in the page can react to them.
export function createInput(store) {
  const handlers = new Map();               // state → (event) => boolean (true = handled)
  const onKey = (ev) => {
    if (ev.repeat && ev.key !== 'ArrowRight' && ev.key !== 'ArrowLeft') return;   // no auto-repeat triggers
    const h = handlers.get(store.state);
    if (!h) return;
    if (h(ev)) { ev.preventDefault(); ev.stopImmediatePropagation(); }
  };
  window.addEventListener('keydown', onKey, { capture: true });
  return {
    on(state, fn) { handlers.set(state, fn); },
    dispose() { window.removeEventListener('keydown', onKey, { capture: true }); handlers.clear(); },
  };
}
