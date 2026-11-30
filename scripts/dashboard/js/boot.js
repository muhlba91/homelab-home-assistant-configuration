/* Boot: publishes window.Origami once per page load and reloads a stale page at most once per live version.
   origamiBoot(version, config, env): version = build ID, config = the registry config, env = the factories (createRegistry, createUi, createRoomPage,
   createEnergy, createAttention, createTech), hass and win; returns the version. window.Origami.registry is the alert registry, .view adds all helpers. */
/* the registration key of the Home dashboard in sites/vie/configuration/lovelace/dashboards.yaml: it is the first path segment of the Home pages
   (/lovelace/...) and has no url_path of its own */
const LOVELACE_KEY = 'lovelace';
function origamiBoot(version, config, env) {
  const win = env.win;
  const O = (win.Origami = win.Origami || {});
  if (O.version !== version) {
    O.version = version;
    O.config = config;
    O.createRegistry = env.createRegistry;
    O.registry = (states, hass) => env.createRegistry(config, {states, hass});
    const build = (states, hass) => {
      const R = O.registry(states, hass);
      const ui = env.createUi(R, config, {win});
      return Object.assign({}, R, ui, {
        ui,
        page: env.createRoomPage(R, ui, config),
        energy: env.createEnergy(R, ui, config),
        attention: env.createAttention(R, ui, config),
        tech: env.createTech(R, ui, config, win, hass)
      });
    };
    /* every card field of one update asks for the view with the same states and hass objects: build it once per pair */
    const views = new WeakMap();
    O.view = (states, hass) => {
      const keyed = states !== null && typeof states === 'object' && hass !== null && typeof hass === 'object';
      if (!keyed) return build(states, hass);
      const hit = views.get(states);
      if (hit && hit.hass === hass) return hit.view;
      const view = build(states, hass);
      views.set(states, {hass, view});
      return view;
    };
    O.checked = false;
  }
  /* ask the server which version is live: once per page load, then again when the page becomes visible after at least ten minutes; a failed call or a
     missing key never reloads */
  const check = () => {
    O.checkedAt = Date.now();
    const first = String(win.location.pathname).split('/')[1];
    env.hass.callWS({type: 'lovelace/config', url_path: first === LOVELACE_KEY ? null : first, force: true}).then((live) => {
      const next = live && live.origami_version;
      if (!next || next === version) return;
      /* the guard: one reload per live version, so a page that stays stale (cache) cannot loop */
      try { if (win.sessionStorage.getItem('origami_reload') === next) return; win.sessionStorage.setItem('origami_reload', next); } catch { return; }
      win.location.reload();
    }).catch(() => {});
  };
  const hass = env.hass;
  if (hass && typeof hass.callWS === 'function') {
    if (!O.checked) {
      O.checked = true;
      check();
      if (win.document && typeof win.document.addEventListener === 'function') {
        win.document.addEventListener('visibilitychange', () => {
          if (win.document.visibilityState === 'visible' && Date.now() - O.checkedAt > 600000) check();
        });
      }
    }
  }
  return version;
}
if (typeof module !== 'undefined' && module.exports) module.exports = {origamiBoot};
