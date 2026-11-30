/* Room page helpers: the texts and states the room cards show.
   createRoomPage(R, ui, config): returns page(id), the helpers of one room page. */
function createRoomPage(R, ui, config) {
  const S = R.S, A = R.A, N = R.N, ok = R.ok, fmt = R.fmt;
  const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : '');
  const HV = {off: 'Off', heat_cool: 'Auto', cool: 'Cool', dry: 'Dry', fan_only: 'Fan', heat: 'Heat'};
  const CW = {ok: 'Comfortable', cold: 'Cold', warm: 'Warm', dry: 'Dry air', humid: 'Humid air'};
  const AC_ACTION = {cooling: 'Cooling', heating: 'Heating', drying: 'Drying', fan: 'Fan on'};
  const FAULTS = [['overheating', 'overheating'], ['overpowering', 'overpower'], ['overvoltage', 'overvoltage'], ['overcurrent', 'overcurrent']];
  const good = (e) => S(e) && S(e) !== 'unavailable' && S(e) !== 'unknown';
  const nOn = (list) => list.filter((x) => S(x.entity) === 'on').length;
  const nOpen = (list) => list.filter((x) => S(x.entity) !== 'closed').length;
  /* the outside temperature: the house sensor, then each outdoor station, then the weather entity */
  const outside = () => {
    const sensors = [config.house.outside_temperature].concat(config.outdoor.map((x) => x.temperature));
    const found = sensors.find((e) => ok(e));
    if (found) return fmt(N(found), 1);
    const t = A(config.weather, 'temperature');
    return t === undefined ? null : fmt(t, 1);
  };
  /* the state line of a shutter: Closed, Open, N % open, with the tilt when the cover supports it */
  const shutterText = (e) => {
    const s = S(e); const pos = A(e, 'current_position'); const tilt = A(e, 'current_tilt_position');
    let t;
    if (s === 'opening') t = 'Opening…';
    else if (s === 'closing') t = 'Closing…';
    else if (s === 'closed' || (pos !== undefined && pos !== null && pos <= 5)) t = 'Closed';
    else if (pos === undefined || pos === null || pos >= 95) t = 'Open';
    else t = Math.round(pos) + ' % open';
    if ((Number(A(e, 'supported_features')) & 128) && tilt !== undefined && tilt !== null && !isNaN(tilt)) t += ' · Tilt ' + Math.round(tilt) + ' %';
    return t;
  };
  return (id) => {
    const rc = config.rooms.find((r) => r.id === id);
    const climate = rc.climate && !rc.outdoor ? rc.climate : null;
    const ac = rc.ac ? rc.ac.entity : null;
    const tv = climate && ok(climate.temperature) ? N(climate.temperature) : null;
    const hv = climate && ok(climate.humidity) ? N(climate.humidity) : null;
    const comfort = ui.comfort(tv, hv);
    const device = (kind) => (rc.devices || []).find((d) => d.kind === kind) || null;
    const lights = rc.lights || [];
    const shutters = rc.shutters || [];
    const acLine = () => {
      const st = S(ac);
      const act = A(ac, 'hvac_action');
      const m = {cooling: 'cooling', heating: 'heating', drying: 'drying', fan: 'fan on'};
      return 'A/C ' + (st === 'off' ? 'off' : (m[act] || 'on, ' + (HV[st] || st).toLowerCase()));
    };
    /* the greeting headline: the tab's own alerts, else a summary of lights, A/C and shutters */
    const headline = (empty) => {
      const alert = R.issHeadline(R.issStatus(), rc.name, null);
      if (alert) return alert;
      const parts = [];
      if (lights.length) {
        const n = nOn(lights);
        const L = lights.length;
        parts.push(L === 1 ? 'Light ' + (n ? 'on' : 'off') : (n === 0 ? 'Lights off' : (n === L ? 'All lights on' : n + ' of ' + L + ' lights on')));
      }
      if (ac) parts.push(acLine());
      if (shutters.length === 1) {
        const e = shutters[0].entity;
        const cs = S(e);
        const pos = A(e, 'current_position');
        parts.push('shutter ' + (cs === 'open' && pos !== undefined && pos < 100 ? 'at ' + pos + ' %' : (cs || 'n/a')));
      }
      else if (shutters.length > 1) {
        const o = nOpen(shutters);
        parts.push(o === shutters.length ? 'shutters open' : (o === 0 ? 'shutters closed' : o + ' of ' + shutters.length + ' shutters open'));
      }
      return cap(parts.join(', ')) || empty;
    };
    /* A/C card texts */
    const acName = () => { const st = S(ac); const act = A(ac, 'hvac_action'); return st === 'off' ? 'Off' : (AC_ACTION[act] || (HV[st] || st) + ', idle'); };
    const acInside = () => {
      const e = rc.ac.inside;
      const v = ok(e) ? N(e) : parseFloat(A(ac, 'current_temperature'));
      return isNaN(v) ? '' : 'Inside ' + fmt(v, 1) + '°';
    };
    /* plugs: the fault word of the first active fault entity */
    const plugFault = (p) => { const hit = FAULTS.find((f) => S(p.fault_prefix + '_' + f[0]) === 'on'); return hit ? hit[1] : null; };
    /* printer */
    const printer = () => {
      const p = device('printer');
      const issue = () => p.bins.find((b) => S(p.prefix + b.suffix) === 'on') || null;
      const status = () => {
        const raw = good(p.status) ? S(p.status) : S(p.status_alt);
        const m = {sleep: 'Sleeping', idle: 'Ready', printing: 'Printing', unavailable: 'Offline', unknown: 'Offline'};
        return m[raw] || cap(raw || 'Offline');
      };
      const drumLow = () => ok(p.drum) && N(p.drum) < config.device_low;
      return {p, issue, status, drumLow};
    };
    /* vacuum: the first consumable that is due, or null */
    const vacuumDue = () => { const d = device('vacuum'); return (d.consumables || []).find((c) => R.leftS(c.entity) < config.due_s) || null; };
    /* washer: one object with everything the card shows */
    const washer = () => {
      const W = device('washer');
      const bad = (v) => v === undefined || v === null || v === '' || ['unknown', 'unavailable', 'Not selected'].includes(v);
      const act = S(W.active) === 'on';
      const st = bad(S(W.entity)) ? 'Off' : S(W.entity);
      const endT = Date.parse(S(W.end));
      const endTxt = act && !isNaN(endT) && endT > R.srNow ? new Date(endT).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit', hour12: false}) : '';
      const unit = (v, u) => (/^\d+$/.test(v) ? v + ' ' + u : v);
      const tmp = act && !bad(S(W.temperature)) ? unit(S(W.temperature), '°C') : '';
      const spin = act && !bad(S(W.spin)) ? (S(W.spin) === 'Max' ? 'Max spin' : unit(S(W.spin), 'rpm')) : '';
      const crs = act && !bad(S(W.course)) ? S(W.course) : '';
      const pw = act && S(W.pre_wash) === 'on';
      const iw = act && S(W.intensive) === 'on';
      const werr = S(W.error) === 'on' || st === 'Error';
      const wrun = act && !werr && !['Off', 'Standby', 'End', 'Demo', 'Paused', 'Delayed'].includes(st);
      let line = st + (endTxt ? ' · done ' + endTxt : '');
      if (werr) line = !bad(S(W.message)) && S(W.message) !== 'OK' ? S(W.message) : 'Error';
      return {W, act, st, endTxt, tmp, spin, crs, pw, iw, werr, wrun, line};
    };
    /* the vacuum row of the Status table: the due consumable, else the state, with the battery when it is low */
    const vacuumRow = () => {
      const d = device('vacuum');
      const due = vacuumDue();
      const act = ['cleaning', 'returning'].includes(S(d.entity));
      const low = !act && ok(d.battery) && N(d.battery) < config.device_low;
      const state = cap(String(S(d.entity) || 'n/a').replace(/_/g, ' ')) + (low ? ' · ' + Math.round(N(d.battery)) + ' %' : '');
      const hue = `var(--${d.color}-color)`;
      const active = `color-mix(in srgb, ${hue} 85%, var(--primary-text-color))`;
      const color = due ? 'var(--amber-text)' : (act ? active : 'var(--primary-text-color)');
      return ui.deviceRow(d.icon, hue, d.name, due ? cap(due.text) : state, color);
    };
    /* the printer row of the Status table: the open issue, else a low drum, else the status with the toner level */
    const printerRow = () => {
      const x = printer();
      const p = x.p;
      const issue = x.issue();
      const low = x.drumLow();
      const toner = ok(p.toner) ? ' · toner ' + Math.round(N(p.toner)) + ' %' : '';
      const txt = issue ? cap(issue.text) : (low ? 'Drum ' + Math.round(N(p.drum)) + ' %' : x.status() + toner);
      return ui.deviceRow('mdi:printer-outline', 'var(--indigo-color)', p.name, txt, issue || low ? 'var(--amber-text)' : 'var(--primary-text-color)');
    };
    /* one row of the Power table: name, watts while on, and the state or the fault word; entity picks the plug of the room */
    const plugRow = (entity) => {
      const p = rc.plugs.find((x) => x.entity === entity);
      const fault = plugFault(p);
      const on = S(p.entity) === 'on';
      const w = N(p.power);
      const tone = ui.TONE[fault ? 'warn' : 'ok'];
      const watts = on && !isNaN(w) ? fmt(w, w < 10 ? 1 : 0) + ' W' : '';
      return `<div style="display:flex;align-items:center;gap:16px;width:100%">`
        + `<ha-icon icon="${p.icon}" style="--mdc-icon-size:24px;color:var(--${p.color}-color);flex:none"></ha-icon>`
        + `<span style="flex:1;min-width:0;font-size:var(--origami-fs-row, 16px);font-weight:var(--origami-w-row, 500);text-align:left;`
        + `color:${tone}">${p.name}</span>`
        + `<span style="font-size:13px;font-weight:400;color:var(--secondary-text-color);white-space:nowrap">${watts}</span>`
        + `<span style="min-width:34px;text-align:right;font-size:var(--origami-fs-row, 16px);font-weight:var(--origami-w-val, 600);color:${tone};`
        + `white-space:nowrap">${cap(fault) || (on ? 'On' : 'Off')}</span></div>`;
    };
    const washerChip = (icon, text) => '<span style="display:inline-flex;align-items:center;gap:6px;padding:5px 12px 5px 8px;border-radius:999px;'
      + 'background:color-mix(in srgb, var(--primary-text-color) 7%, transparent);font-size:13px;font-weight:500;white-space:nowrap">'
      + `<ha-icon icon="${icon}" style="--mdc-icon-size:16px;color:var(--secondary-text-color);display:flex"></ha-icon>${text}</span>`;
    /* the chips of the washer card: end time, temperature, spin, course and options; justify is the CSS justify-content of the row */
    const washerChips = (w, justify) => {
      const c = [];
      if (w.endTxt) c.push(washerChip('mdi:clock-outline', 'Done at ' + w.endTxt));
      if (w.tmp) c.push(washerChip('mdi:thermometer', w.tmp));
      if (w.spin) c.push(washerChip('mdi:autorenew', w.spin));
      if (w.crs) c.push(washerChip('mdi:washing-machine', w.crs));
      if (w.pw) c.push(washerChip('mdi:water-sync', 'Pre-wash'));
      if (w.iw) c.push(washerChip('mdi:washing-machine-alert', 'Intensive'));
      return c.length ? `<div style="display:flex;flex-wrap:wrap;gap:8px;justify-content:${justify}">${c.join('')}</div>` : '';
    };
    /* the state line of a shutter card: the "Shutter · " prefix only when prefer holds and every shutter of the row fits on one line */
    const shutterLine = (entity, group, prefer) => {
      const fits = group.every((e) => ('Shutter · ' + shutterText(e)).length <= 22);
      return (prefer && ui.narrow() === false && fits ? 'Shutter · ' : '') + shutterText(entity);
    };
    /* the state line of a media card: switching off, off, or on with the receiver volume */
    const mediaLine = (entity, receiver, script) => {
      if (S(script) === 'on') return 'Switching off…';
      if (S(entity) !== 'on') return 'Off';
      const name = S(receiver);
      const vol = A(receiver, 'volume_level');
      const known = name && name !== 'off' && vol !== undefined && vol !== null && !isNaN(vol);
      return 'On' + (known ? ' · Volume ' + Math.round(vol * 100) + ' %' : '');
    };
    /* the comfort label of the climate hero: a colored dot and the word */
    const comfortLabel = () => `<span style="display:inline-flex;align-items:center">`
      + `<span style="width:10px;height:10px;border-radius:50%;background:${ui.comfortDot[comfort]};margin-right:8px"></span>${CW[comfort]}</span>`;
    /* the Status table: one row per configured sensor, then the batteries of the room from the registry */
    const statusRows = () => {
      const row = ui.row;
      const rows = [];
      const lastOf = (e) => (config.safety.find((x) => x.entity === e) || {}).last;
      rc.status.forEach((s) => {
        const e = s.entity; const first = rows.length === 0; const on = S(e) === 'on';
        if (s.kind === 'smoke' || s.kind === 'leak') {
          const smoke = s.kind === 'smoke'; const nr = R.srNoReport(e, lastOf(e));
          rows.push(row(smoke ? 'mdi:smoke-detector-variant' : 'mdi:water-alert-outline', smoke ? '--green-color' : '--blue-color', s.name,
            on ? (smoke ? 'Detected' : 'Leak') : (nr.no ? config.words.noreport_val : (smoke ? 'Clear' : 'Dry')), on ? 'bad' : (nr.no ? 'warn' : 'ok'), first));
        } else if (s.kind === 'lock') {
          const l = S(e);
          rows.push(row(l === 'locked' ? 'mdi:door-closed-lock' : 'mdi:lock-open-variant-outline', '--orange-color', s.name,
            l === 'locked' ? 'Locked' : (l === 'unlocked' ? 'Unlocked' : cap(String(l || 'n/a'))),
            (l === 'locked' || !R.issActive('frontdoor')) ? 'ok' : 'warn', first));
        } else if (s.kind === 'motion') {
          rows.push(row('mdi:motion-sensor', '--teal-color', s.name, on ? 'Motion' : 'Clear', 'ok', first));
        } else if (s.kind === 'contact') {
          rows.push(row('mdi:window-closed-variant', '--teal-color', s.name, on ? 'Open' : 'Closed', on ? 'warn' : 'ok', first));
        } else {
          const sum = A(e, 'summary');
          rows.push(row('mdi:shield-home', '--green-color', s.name, R.srShort(sum || (on ? 'Alert' : config.words.all_clear)),
            on ? 'bad' : (sum && sum !== config.words.all_clear ? 'warn' : 'ok'), first));
        }
      });
      const bats = (config.bat_rooms[rc.name] || []).filter(R.isBattery);
      if (bats.length) {
        const lowEntities = R.issBatteries().map((b) => b.ent);
        const low = bats.filter((e) => lowEntities.includes(e)).length;
        rows.push(row('mdi:battery-heart-variant', '--brown-color', 'Batteries', low ? low + ' low' : 'All OK (' + bats.length + ')', low ? 'warn' : 'ok',
          rows.length === 0));
      }
      return rows.join('');
    };
    return {
      rc, cap, climate, ac, tv, hv, comfort, HV, outside, shutterText, headline, acName, acInside, plugFault,
      printer, vacuumDue, washer, statusRows, device, lights, shutters, narrow: ui.narrow,
      vacuumRow, printerRow, plugRow, washerChips, shutterLine, mediaLine, comfortLabel
    };
  };
}
if (typeof module !== 'undefined' && module.exports) module.exports = {createRoomPage};
