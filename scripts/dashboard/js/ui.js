/* UI helpers shared by every card: rows, wells, the greeting band, the pill and its popup, the room summary.
   createUi(R, config, env): env = {win}; returns the helpers. */
function createUi(R, config, env) {
  const win = env.win;
  const S = R.S, A = R.A, N = R.N, ok = R.ok;
  const TONE = {ok: 'var(--primary-text-color)', info: 'var(--primary-text-color)', warn: 'var(--amber-text)', bad: 'var(--red-color)'};
  const DOT = {ok: 'var(--secondary-text-color)', info: 'var(--blue-color)', warn: 'var(--orange-color)', bad: 'var(--red-color)'};
  const cc = (c) => (c.startsWith('--') ? `var(${c})` : c);
  /* one table row: icon, name left, value right; tone colors the value, bad also the icon, warn turns a green or blue icon orange */
  const row = (icon, ic, name, val, tone, first) => {
    const iconColor = tone === 'bad'
      ? 'var(--red-color)'
      : (tone === 'warn' && (ic === '--green-color' || ic === '--blue-color') ? 'var(--orange-color)' : cc(ic));
    return `<div style="display:flex;align-items:center;gap:16px;padding:16px 0;${first ? '' : 'border-top:1px solid var(--divider-color);'}">`
      + `<ha-icon icon="${icon}" style="--mdc-icon-size:24px;color:${iconColor};flex:none"></ha-icon>`
      + `<span style="flex:1 1 auto;min-width:0;font-size:var(--origami-fs-row, 16px);font-weight:var(--origami-w-row, 500);text-align:left;`
      + `white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${name}</span>`
      + `<span style="flex:0 1 auto;min-width:0;max-width:58%;overflow:hidden;text-overflow:ellipsis;font-size:var(--origami-fs-row, 16px);`
      + `font-weight:var(--origami-w-val, 600);color:${TONE[tone || 'ok']};white-space:nowrap">${val}</span></div>`;
  };
  /* an icon in a rounded well; c is a color token or '--off' for a neutral gray well; active gives the well the stronger wash (an amber glyph turns into
     the amber text color) */
  const ACTIVE_WELL = 40;
  const well = (icon, c, size, isz, active) => {
    const bg = c === '--off' ? 'var(--off-well-bg)' : `color-mix(in srgb, var(${c}) 20%, var(--ha-card-background))`;
    const ic = c === '--off' ? 'var(--off-well-glyph)' : `color-mix(in srgb, var(${c}) 85%, var(--primary-text-color))`;
    const html = `<div style="position:relative;width:${size}px;height:${size}px;border-radius:${Math.round(size * 0.35)}px;flex:none;display:flex;`
      + `align-items:center;justify-content:center;background:${bg};box-shadow:var(--chip-shadow)">`
      + `<ha-icon icon="${icon}" style="--mdc-icon-size:${isz}px;color:${ic};display:flex"></ha-icon></div>`;
    if (!active) return html;
    return html.replace(' 20%,', ` ${ACTIVE_WELL}%,`).replace('color-mix(in srgb, var(--amber-color) 85%, var(--primary-text-color))', 'var(--amber-text)');
  };
  const narrow = () => win.innerWidth < 700;
  /* the line above a headline: the page name and today's date */
  const eyebrow = (name) => {
    const d = new Date(R.srNow);
    return name + ' · ' + d.toLocaleDateString('en-GB', {weekday: 'short'}) + ' ' + d.getDate() + ' ' + d.toLocaleDateString('en-GB', {month: 'short'});
  };
  /* the comfort of a room: temperature first, then humidity (also when the temperature is unknown) */
  const comfort = (t, h) => {
    const K = config.comfort;
    if (t !== null && t < K.cold_c) return 'cold';
    if (t !== null && t > K.warm_c) return 'warm';
    if (h !== null && h < K.dry_pct) return 'dry';
    if (h !== null && h > K.humid_pct) return 'humid';
    return 'ok';
  };
  const comfortDot = {ok: 'var(--dot-ok)', cold: 'var(--dot-cold)', dry: 'var(--dot-cold)', warm: 'var(--dot-warm)', humid: 'var(--dot-humid)'};
  /* the summary of one room card: temperature, light count, the status dot and its text; c = {st, t, h, lights, attn, outdoor} */
  const room = (c) => {
    const clear = config.words.all_clear;
    const sm = A(c.st, 'summary') || clear;
    const probs = [];
    if (sm !== clear) probs.push({tone: S(c.st) === 'on' ? 'bad' : 'warn', text: sm});
    (c.attn || []).forEach((a) => { const r = a.rules.find((x) => x.states.includes(S(a.entity))); if (r) probs.push({tone: r.tone, text: r.text}); });
    const rank = {bad: 0, warn: 1, info: 2};
    probs.sort((x, y) => rank[x.tone] - rank[y.tone]);
    const p = probs[0];
    const t = c.t && ok(c.t) ? N(c.t) : null;
    const h = c.h && ok(c.h) ? N(c.h) : null;
    const key = !c.outdoor && (t !== null || h !== null) ? comfort(t, h) : 'ok';
    const nl = (c.lights || []).filter((e) => S(e) === 'on').length;
    let dot, text;
    if (p) { dot = DOT[p.tone]; text = p.text; }
    else if (c.t) { dot = c.outdoor ? 'var(--dot-neutral)' : comfortDot[key]; text = h !== null ? Math.round(h) + ' % humidity' : 'No humidity'; }
    else { dot = 'var(--dot-neutral)'; text = clear; }
    return {t, lit: nl > 0, nl, dot, text, tone: p ? p.tone : 'ok'};
  };
  /* the page-wide state of the pill popup lives on window.Origami, so one listener set serves every card of the page */
  const pop = () => {
    const O = win.Origami;
    if (!O.pill) {
      O.pill = {open: '', listening: false};
    }
    const P = O.pill;
    const walk = (root, fn) => { fn(root); root.querySelectorAll('*').forEach((e) => { if (e.shadowRoot) walk(e.shadowRoot, fn); }); };
    P.close = () => { P.open = ''; walk(win.document, (r) => r.querySelectorAll('[data-pop]').forEach((e) => { e.style.display = 'none'; })); };
    if (!P.listening) {
      P.listening = true;
      const has = (path, attr) => path.some((e) => e.hasAttribute && e.hasAttribute(attr));
      win.document.addEventListener('pointerup', (ev) => {
        const path = ev.composedPath();
        if (P.open && (has(path, 'data-scrim') || !has(path, 'data-pop-wrap'))) P.close();
      }, true);
      win.document.addEventListener('keydown', (ev) => { if (ev.key === 'Escape' && P.open) P.close(); }, true);
      ['location-changed', 'popstate'].forEach((name) => win.addEventListener(name, () => { if (P.open) P.close(); }));
    }
    return P;
  };
  /* the action behind a popup row: open the entity, switch it off, or go to a page */
  const act = (i) => {
    const t = i.tap || {a: 'more-info'};
    if (t.a === 'navigate') return `history.pushState(null, '', '${t.path}');`
      + ` window.dispatchEvent(new CustomEvent('location-changed', {detail: {replace: false}}));`;
    if (t.a === 'off') return `document.querySelector('home-assistant').hass.callService('homeassistant', 'turn_off', {entity_id: '${i.entity}'});`;
    if (t.a === 'none') return '';
    return `this.dispatchEvent(new CustomEvent('hass-more-info', {detail: {entityId: '${i.entity}'}, bubbles: true, composed: true}));`;
  };
  /* severity ladder (theme tokens sev-*, band-*, pop-*): critical red, warn amber (warn and high levels), neutral for the rest */
  const sevOf = (i) => (i.level === 'critical' ? 'crit' : (i.level === 'high' || i.level === 'warn' ? 'warn' : 'neutral'));
  const sevWell = (icon, sv, size, isz) => `<div style="position:relative;width:${size}px;height:${size}px;border-radius:${Math.round(size * 0.35)}px;`
    + `flex:none;display:flex;align-items:center;justify-content:center;background:var(--${sv}-well);box-shadow:var(--chip-shadow)">`
    + `<ha-icon icon="${icon}" style="--mdc-icon-size:${isz}px;color:var(--${sv}-glyph);display:flex"></ha-icon></div>`;
  const TIMED = ['smoke', 'leak', 'alarm', 'motion'];
  const pillColor = (i) => i.col || (i.level === 'critical' ? '--red-color' : '--orange-color');
  /* the sub line of a popup row: the time since an event, or for the first row the room it belongs to */
  const popSub = (i, k, tab) => {
    const since = TIMED.includes(i.kind) ? R.srSince(i.entity) : null;
    const parts = [narrow() ? String(i.sub || '').replace(/ (detector|sensor)$/, '') : (i.sub || '')];
    if (since !== null) parts.push(R.srDur(Math.max(0, R.srNow - since)) + ' ' + config.words.ago);
    else if (k === 0 && i.room && i.room !== tab && i.sub !== i.room && !R.issTtl(i, tab).includes(i.room)) parts.push(i.room);
    return parts.filter(Boolean).join(' · ');
  };
  const popRows = (list, tab) => list.map((i, k) => {
    const sv = sevOf(i);
    const wl = sv === 'neutral' ? well(i.icon, pillColor(i), 40, 22) : sevWell(i.icon, 'sev-' + sv, 40, 22);
    const go = (i.tap || {a: 'more-info'}).a;
    const chev = go === 'off' || go === 'none' ? ''
      : '<ha-icon icon="mdi:chevron-right" style="--mdc-icon-size:20px;opacity:.5;flex:none;display:flex"></ha-icon>';
    /* the popup hides one tick later: with a mouse the click after pointerup must not land on the card below it */
    return `<div onpointerup="const p = this.parentNode.parentNode; setTimeout(() => { p.style.display = 'none'; }, 0);`
      + ` window.Origami.pill.open = ''; ${act(i)}"`
      + ` style="display:flex;align-items:center;gap:12px;padding:12px 0;cursor:pointer;${k ? 'border-top:1px solid var(--divider-color);' : ''}">${wl}`
      + `<div style="min-width:0;flex:1;display:flex;flex-direction:column;text-align:left;line-height:1.3">`
      + `<span style="font-size:15px;font-weight:600;color:var(--primary-text-color);white-space:${narrow() ? 'normal' : 'nowrap'};overflow:hidden;`
      + `text-overflow:ellipsis">${R.issTtl(i, tab)}</span>`
      + `<span style="font-size:13px;font-weight:400;color:var(--pop-sub);white-space:normal;overflow-wrap:anywhere">${popSub(i, k, tab)}</span></div>`
      + chev + '</div>';
  }).join('');
  /* the popup: a scrim over the page and the raised panel; both close with the wrapper */
  const popup = (list, tab, open) => `<div data-pop="1" style="display:${open ? 'block' : 'none'};position:absolute;`
    + `top:calc(100% + 8px);${narrow() ? 'left:0' : 'right:0'};z-index:50;width:min(460px, calc(100vw - 32px))">`
    + '<div data-scrim="1" style="position:fixed;left:0;top:0;width:100vw;height:100vh;background:var(--pop-scrim);z-index:0"></div>'
    + `<div style="position:relative;z-index:1;box-sizing:border-box;padding:4px 16px;border-radius:24px;background:var(--pop-bg);`
    + `border:1px solid var(--pop-border);box-shadow:var(--shadow-elevated);max-height:60vh;overflow-y:auto">${popRows(list, tab)}</div></div>`;
  const OPEN = "const p = this.nextElementSibling; const o = p.style.display === 'none'; p.style.display = o ? 'block' : 'none';"
    + " window.Origami.pill.open = o ? location.pathname : '';";
  const pillBox = (a, n, list, band, tab, open) => {
    const sv = band ? 'band-pill' : 'sev-' + sevOf(a);
    const wl = a.col && sevOf(a) === 'neutral' ? well(a.icon, a.col, 44, 24) : sevWell(a.icon, sv, 44, 24);
    const nar = narrow();
    const sub = a.crit ? (n > 1 ? n + ' alerts' : (a.sub || '')) : (a.psub || a.sub || '') + (n > 1 ? ((a.psub || a.sub) ? ' · ' : '') + n + ' alerts' : '');
    return `<div data-pop-wrap="1" data-sev="${band ? 'band' : sevOf(a)}" style="position:relative;display:flex;`
      + `justify-content:${nar ? 'flex-start' : 'flex-end'};`
      + `${nar ? 'max-width:calc(100vw - 48px);box-sizing:border-box;' : ''}${band && !nar ? 'padding:16px 20px 0 0' : ''}">`
      + `<div onpointerup="${OPEN}" style="display:flex;align-items:center;justify-content:flex-end;gap:12px;padding:6px 16px 6px 8px;border-radius:999px;`
      + `cursor:pointer;width:fit-content;max-width:${nar ? 'calc(100vw - 48px)' : '100%'};box-sizing:border-box;position:relative;z-index:60;`
      + `background:var(--${sv}-bg)">${wl}`
      + `<div style="display:flex;flex-direction:column;text-align:left;line-height:1.3;min-width:0">`
      + `<span style="font-size:16px;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${a.title}</span>`
      + `<span style="font-size:13px;font-weight:400;color:var(--sev-sub);overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${sub}</span></div>`
      + `<ha-icon icon="mdi:chevron-down" style="--mdc-icon-size:20px;opacity:.6;flex:none;display:flex"></ha-icon></div>${popup(list, tab, open)}</div>`;
  };
  /* the pill: the first alert of this tab (tap lists all of them), or the daylight pill when nothing is wrong; tab = room name or null for the Overview */
  const pill = (tab) => {
    const P = pop();
    const open = P.open === win.location.pathname;
    const status = R.issStatus();
    if (!status.ok) return pillBox({icon: 'mdi:alert-outline', title: config.words.unavailable, sub: 'Check the browser console', level: 'warn'}, 1, [], false,
      tab, false);
    const list = R.issVis(status, tab);
    if (list.length) { const a = list[0]; return pillBox(Object.assign({}, a, {title: R.issTtl(a, tab)}), list.length, list, !!a.crit, tab, open); }
    const sunId = config.pill.sun;
    const sun = S(sunId);
    const nr = new Date(A(sunId, 'next_rising'));
    const ns = new Date(A(sunId, 'next_setting'));
    const up = sun === 'above_horizon';
    const now = new Date(R.srNow);
    const early = !up && nr.getTime() - now.getTime() < 86400000 && nr.getDate() === now.getDate();
    const rise = up ? new Date(nr.getTime() - 86400000) : nr;
    const set = up || early ? ns : new Date(ns.getTime() - 86400000);
    const clock = (d) => d.toLocaleTimeString([], {hour: '2-digit', minute: '2-digit', hour12: false});
    const hm = (ms) => { const m = Math.round(ms / 60000); return Math.floor(m / 60) + ' h ' + String(m % 60).padStart(2, '0') + ' min'; };
    const title = up ? 'Daylight ' + hm(set - rise) : 'Sunrise in ' + hm(nr - now);
    const sub = up ? 'Sunrise ' + clock(rise) + ' · Sunset ' + clock(set) : 'Sunset ' + clock(set) + ' · Sunrise ' + clock(nr);
    return `<div style="display:flex;justify-content:${narrow() ? 'flex-start' : 'flex-end'}">`
      + `<div onpointerup="this.dispatchEvent(new CustomEvent('hass-more-info', {detail: {entityId: '${sunId}'}, bubbles: true, composed: true}))" `
      + `style="display:flex;align-items:center;gap:12px;padding:6px 16px 6px 8px;border-radius:999px;background:var(--sev-neutral-bg);`
      + `cursor:pointer">${well(up ? 'mdi:weather-sunset' : 'mdi:weather-night', up ? '--amber-color' : '--indigo-color', 44, 24)}`
      + `<div style="display:flex;flex-direction:column;text-align:left;line-height:1.3"><span style="font-size:16px;font-weight:600">${title}</span>`
      + `<span style="font-size:13px;font-weight:400;color:var(--sev-sub)">${sub}</span></div></div></div>`;
  };
  /* the critical band: while a smoke, leak or alarm event is active the header row sits in a rounded inset band and the headline turns red. The eyebrow
     field draws the band (absolute, behind the text, as wide as the section minus 8 px, measured from the section and kept in step by a ResizeObserver); on
     the phone it is a plain block */
  const BAND = 'box-sizing:border-box;border-radius:22px;background:var(--band-bg);border:1px solid var(--band-border);';
  const crit = () => { const status = R.issStatus(); const on = R.issCrit(status); return {on, item: on ? status.list.find((i) => i.crit) : null}; };
  const sectionOf = (card) => {
    let node = card;
    for (let k = 0; node && k < 16; k++) {
      if (node.tagName === 'HUI-SECTION') return node;
      node = node.parentNode && node.parentNode.host ? node.parentNode.host : node.parentNode;
    }
    return null;
  };
  const bandSmall = (card, text) => {
    const c = crit();
    if (!c.on) return text;
    if (narrow()) {
      const w = card.getBoundingClientRect().width;
      return `<div style="position:relative;z-index:1;${BAND}margin:0 0 0 -4px;width:${w || 340}px;padding:12px 16px 0 16px;height:100%;`
        + `border-bottom-left-radius:0;border-bottom-right-radius:0;border-bottom:none">${text}</div>`;
    }
    const section = sectionOf(card);
    const width = section ? section.getBoundingClientRect().width : 0;
    if (section && card.__origamiRO !== section) {
      card.__origamiRO = section;
      try {
        if (card.__origamiObserver) card.__origamiObserver.disconnect();
        let frame = 0;
        const fix = () => {
          const band = card.shadowRoot && card.shadowRoot.querySelector('[data-band]');
          if (band) band.style.width = (section.getBoundingClientRect().width - 8) + 'px';
        };
        card.__origamiObserver = new win.ResizeObserver(() => { win.cancelAnimationFrame(frame); frame = win.requestAnimationFrame(fix); });
        card.__origamiObserver.observe(section);
        win.setTimeout(fix, 400);
      } catch { /* the band keeps its first width */ }
    }
    return `<div style="position:relative"><div data-band="1" style="position:absolute;left:0;top:-2px;width:${width ? (width - 8) + 'px' : '99%'};`
      + `height:88px;${BAND}z-index:0"></div><div style="position:relative;z-index:1;padding:14px 0 0 28px">${text}</div></div>`;
  };
  const bandHead = (card, text) => {
    const c = crit();
    if (!c.on) return text;
    if (narrow()) {
      const w = card.getBoundingClientRect().width;
      return `<div style="position:relative;z-index:1;box-sizing:border-box;margin:-14px 0 0 -4px;width:${w || 340}px;padding:4px 16px 14px 16px;`
        + `background:var(--band-bg);border:1px solid var(--band-border);border-top:none;border-radius:0 0 22px 22px;display:flex;align-items:center;gap:10px;`
        + `font-size:22px;font-weight:500;line-height:1.25;color:var(--band-text)">`
        + `<ha-icon icon="${c.item.icon}" style="--mdc-icon-size:20px;flex:none;display:flex"></ha-icon><span>${text}</span></div>`;
    }
    return `<div style="position:relative;z-index:1;display:flex;align-items:center;gap:12px;margin-top:-8px;padding:0 0 11px 28px;font-size:28px;`
      + `font-weight:500;line-height:1.25;color:var(--band-text)"><ha-icon icon="${c.item.icon}" style="--mdc-icon-size:22px;flex:none;display:flex">`
      + `</ha-icon><span>${text}</span></div>`;
  };
  /* one table row of a list page: icon, name left, value right; a row with ent opens that entity on a tap */
  const listRow = (r, first) => `<div ${r.ent ? `onpointerup="this.dispatchEvent(new CustomEvent('hass-more-info', {detail: {entityId: '${r.ent}'}, bubbles: `
    + `true, composed: true}))"` : ''} style="display:flex;align-items:center;gap:16px;`
    + `padding:16px 0;${r.ent ? 'cursor:pointer;' : ''}${first ? '' : 'border-top:1px solid var(--divider-color);'}">`
    + `<ha-icon icon="${r.icon}" style="--mdc-icon-size:24px;color:${cc(r.color)};flex:none"></ha-icon>`
    + `<span style="flex:1;min-width:0;font-size:var(--origami-fs-row, 16px);font-weight:var(--origami-w-row, 500);text-align:left;white-space:nowrap;`
    + `overflow:hidden;text-overflow:ellipsis">${r.name}</span>`
    + `<span style="flex:none;max-width:58%;overflow:hidden;text-overflow:ellipsis;font-size:var(--origami-fs-row, 16px);`
    + `font-weight:var(--origami-w-val, 600);color:${TONE[r.tone || 'ok']};white-space:nowrap">${r.val}</span></div>`;
  /* a titled list with a count chip, at most cap rows and "+N more"; nothing at all when it has no rows */
  const listBlock = (title, rows, cap, tone) => {
    if (!rows.length) return '';
    const shown = rows.slice(0, cap);
    const more = rows.length - shown.length;
    const body = shown.map((r, i) => listRow(r, i === 0)).join('')
      + (more > 0 ? listRow({icon: 'mdi:dots-horizontal', color: '--secondary-text-color', name: '+' + more + ' more', val: ''}, false) : '');
    const chip = '<span style="display:inline-flex;align-items:center;justify-content:center;min-width:24px;height:24px;box-sizing:border-box;padding:0 8px;'
      + 'border-radius:999px;font-size:13px;font-weight:600;line-height:1;'
      + (tone === 'warn'
        ? 'background:color-mix(in srgb, var(--orange-color) 20%, transparent);color:color-mix(in srgb, var(--orange-color) 75%, var(--primary-text-color))'
        : 'background:color-mix(in srgb, var(--primary-text-color) 8%, transparent);color:var(--secondary-text-color)')
      + '">'
      + rows.length
      + '</span>';
    return `<div style="min-width:0"><div style="display:flex;align-items:center;gap:10px;padding:6px 4px 27px 4px;text-align:left;line-height:24px">`
      + `<span style="font-size:var(--ha-heading-card-title-font-size, 18px);`
      + `font-weight:var(--ha-heading-card-title-font-weight, 700)">${title}</span>${chip}</div>`
      + `<div style="background:var(--card-item-background);border-radius:24px;padding:4px 20px">${body}</div></div>`;
  };
  /* the lists of a page in as many one-third columns as fit; spec = [{title, rows, cap, tone}]; empty is shown when no list has a row, top above the lists */
  const listBlocks = (spec, empty, top) => {
    const all = spec.map((t) => listBlock(t.title, t.rows, t.cap, t.tone || 'warn')).join('');
    if (!all) return (top || '') + empty;
    return (top || '')
      + `<div style="display:grid;grid-template-columns:repeat(auto-fill, minmax(min(100%, 360px), 1fr));column-gap:24px;row-gap:28px;align-items:start;`
      + `width:100%">${all}</div>`;
  };
  /* a compact row of a Status table: icon (any CSS color), name left, value right in valColor */
  const deviceRow = (icon, color, name, val, valColor) => `<div style="display:flex;align-items:center;gap:16px;width:100%">`
    + `<ha-icon icon="${icon}" style="--mdc-icon-size:24px;color:${color};flex:none"></ha-icon>`
    + `<span style="flex:none;font-size:var(--origami-fs-row, 16px);font-weight:var(--origami-w-row, 500);text-align:left">${name}</span>`
    + `<span style="flex:1;min-width:0;text-align:right;font-size:var(--origami-fs-note, 14px);font-weight:var(--origami-w-val, 600);line-height:1.25;`
    + `color:${valColor}">${val}</span></div>`;
  /* the humidity figure of a climate hero in the given CSS size and weight; '' when the reading is null */
  const humidityBlock = (value, size, weight) => (value === null ? '' : `<div style="font-size:${size};font-weight:${weight};`
    + `line-height:1.05">${Math.round(value)} %</div><div style="font-size:13px;color:var(--secondary-text-color);margin-top:4px">humidity</div>`);
  /* the target temperature of a climate entity, with an Off badge while it is off */
  const targetTemp = (entity) => {
    const tg = A(entity, 'temperature');
    const badge = '<span style="font-size:13px;font-weight:500;line-height:1;padding:3px 8px;border-radius:999px;'
      + 'background:color-mix(in srgb, var(--primary-text-color) 10%, transparent);color:var(--secondary-text-color)">Off</span>';
    return `<span style="display:inline-flex;align-items:center;gap:8px">${tg ? R.fmt(tg, 1) + '°' : '–'}${S(entity) === 'off' ? badge : ''}</span>`;
  };
  /* the greeting above the Overview headline; hour is the local hour (default: now) */
  const greeting = (card, hour) => {
    const hr = hour === undefined ? new Date().getHours() : hour;
    const g = hr < 5 ? 'Still awake?' : (hr < 11 ? 'Good morning' : (hr < 18 ? 'Hello there' : (hr < 22 ? 'Good evening' : 'Good night')));
    return bandSmall(card, eyebrow(g));
  };
  /* the House table of the Overview: alarm, front door, smoke, leaks, doors and windows, batteries */
  const houseTable = () => {
    const P = config.pill;
    const al = S(P.alarm); const lk = S(P.lock); const sm = S(P.smoke) === 'on'; const lw = S(P.leak) === 'on';
    const o = (A(P.doors, 'entity_id') || []).filter((e) => S(e) === 'on').length;
    const nrs = R.issues().list.filter((i) => i.kind === 'noreport' && i.icon === 'mdi:smoke-detector-variant-off').length;
    const nb = R.issBatteries().length; const low = nb > 0; const bat = low ? nb + ' low' : 'All OK';
    const alv = al === 'disarmed' ? 'Disarmed' : (al === 'triggered' ? 'Triggered' : (al || 'n/a').replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase()));
    const doorOk = lk === 'locked' || !R.issActive('frontdoor');
    const smokeIcon = sm ? 'mdi:smoke-detector-variant-alert' : (nrs ? 'mdi:smoke-detector-variant-off' : 'mdi:smoke-detector-variant');
    return row('mdi:shield-home', '--green-color', 'Alarm', alv, al === 'triggered' ? 'bad' : 'ok', true)
      + row(lk === 'locked' ? 'mdi:door-closed-lock' : 'mdi:lock-open-variant-outline', '--orange-color', 'Front door', lk === 'locked' ? 'Locked' : 'Unlocked',
        doorOk ? 'ok' : 'warn')
      + row(smokeIcon, '--green-color', 'Smoke', sm ? 'Detected' : (nrs ? 'No report (' + nrs + ')' : 'Clear'), sm ? 'bad' : (nrs ? 'warn' : 'ok'))
      + row('mdi:water-alert-outline', '--blue-color', 'Water leaks', lw ? 'Leak' : 'Dry', lw ? 'bad' : 'ok')
      + row('mdi:window-closed-variant', '--teal-color', 'Doors and windows', o === 0 ? 'Closed' : o + ' open', o === 0 ? 'ok' : 'warn')
      + row('mdi:battery-heart-variant', '--brown-color', 'Batteries', bat, low ? 'warn' : 'ok');
  };
  /* the right side of the Rooms heading: lights on across the house and the A/C summary */
  const CHIP = '<span style="display:inline-flex;align-items:center;gap:6px;font-size:13px;font-weight:400;color:var(--secondary-text-color)">';
  const roomsRight = (lightEntities, acEntity) => {
    const n = lightEntities.filter((e) => S(e) === 'on').length;
    const lights = `${CHIP}<ha-icon icon="mdi:lightbulb-outline" style="--mdc-icon-size:18px;display:flex">`
      + `</ha-icon>${n ? n + (n === 1 ? ' light on' : ' lights on') : 'All lights off'}</span>`;
    const s = A(acEntity, 'summary') || '';
    return `<span style="display:inline-flex;align-items:center;gap:18px">${lights}${CHIP}<ha-icon icon="mdi:air-conditioner" style="--mdc-icon-size:18px;`
      + `display:flex"></ha-icon>${s}</span></span>`;
  };
  /* the sub line of a room card on the Overview: status dot and text, then the lights on; r = room(cfg) */
  const LIGHT_COLOR = 'color-mix(in srgb, var(--yellow-color) 55%, var(--orange-color))';
  const roomSub = (r) => {
    const nar = narrow();
    const text = r.tone === 'ok' ? (nar ? r.text.replace(' humidity', '') : r.text) : `<span style="color:${TONE[r.tone]};font-weight:600">${r.text}</span>`;
    const lights = (r.nl && (!nar || r.tone === 'ok')) ? `<span style="flex:none;opacity:.45;margin:0 7px">|</span>`
      + `<ha-icon icon="mdi:lightbulb-on" style="flex:none;--mdc-icon-size:16px;display:inline-flex;color:${LIGHT_COLOR}"></ha-icon>`
      + `<span style="flex:none;margin-left:3px">${r.nl}${nar ? '' : ' on'}</span>` : '';
    return `<div style="display:flex;align-items:center;width:100%;min-width:0">`
      + `<span style="flex:none;width:10px;height:10px;border-radius:50%;background:${r.dot};margin-right:8px"></span>`
      + `<span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${text}</span>${lights}</div>`;
  };
  /* the Power now line: the net draw from the grid, with a 20 W dead band */
  const gridBalance = (importEntity, exportEntity) => {
    const imp = ok(importEntity) ? N(importEntity) : 0;
    const exp = ok(exportEntity) ? N(exportEntity) : 0;
    const net = imp - exp;
    if (net > 20) return 'Drawing ' + (net / 1000).toFixed(1) + ' kW from the grid';
    if (net < -20) return 'Sending ' + (-net / 1000).toFixed(1) + ' kW to the grid';
    return 'Balanced with the grid';
  };
  return {TONE, DOT, cc, row, well, room, pill, bandSmall, bandHead, narrow, eyebrow, comfort, comfortDot, listBlocks,
    deviceRow, humidityBlock, targetTemp, greeting, houseTable, roomsRight, roomSub, gridBalance};
}
if (typeof module !== 'undefined' && module.exports) module.exports = {createUi};
