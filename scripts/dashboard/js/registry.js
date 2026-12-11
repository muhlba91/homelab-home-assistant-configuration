/* Alert registry: the one place that decides what needs attention.
   createRegistry(config, env): config = every entity map, name, threshold and wording; env = {states, hass, hooks}, hooks optional. */
/* the battery list per states object and hass: the cards of one update share both, and button-card keeps one states proxy per card across updates, so a
   new hass must rescan */
const batteryLists = new WeakMap();
function createRegistry(config, env) {
  const SC = config;
  const W = SC.words;
  const states = env.states;
  const hass = env.hass || {entities: {}};
  const H = env.hooks || {};
  const S = (e) => (H.hasState && H.hasState(e) ? H.getState(e) : (states[e] || {}).state);
  const A = (e, a) => (H.hasAttr && H.hasAttr(e, a) ? H.getAttr(e, a) : ((states[e] || {}).attributes || {})[a]);
  const N = (e) => parseFloat(S(e));
  const ok = (e) => !isNaN(N(e));
  /* seconds left of a time-left sensor: the unit attribute decides (s, min, h, d) */
  const leftS = (e) => { const k = {s: 1, min: 60, h: 3600, d: 86400}[String(A(e, 'unit_of_measurement') || 's')] || 1; return ok(e) ? N(e) * k : NaN; };
  const fmt = (x, p) => { const v = Number(x).toFixed(p); return v.replace(/^-0(\.0*)?$/, '0$1'); };
  const nm = (e) => {
    let x = null;
    try { x = A(e, 'friendly_name'); } catch { /* no state: fall back to the registry name */ }
    if (!x) {
      try {
        const r = hass.entities[e];
        x = r && (r.name || r.original_name);
      } catch { /* not in the registry: fall back to the entity ID */ }
    }
    return String(x || String(e).split('.').pop().replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase()));
  };
  const nowHook = H.now ? H.now() : undefined;
  const srNow = nowHook === undefined || nowHook === null ? Date.now() : nowHook;
  const srTs = (e) => { const v = S(e); const h = H.parseTime ? H.parseTime(v, srNow) : undefined; return h !== undefined ? h : Date.parse(v); };
  const srGood = (e) => { const v = S(e); return v !== undefined && v !== 'unavailable' && v !== 'unknown' && v !== ''; };
  const srDur = (ms) => {
    const h = ms / 3600000;
    if (h < 1) return Math.max(1, Math.round(h * 60)) + ' min';
    if (h < 72) return Math.round(h) + ' h';
    const d = h / 24;
    if (d < 60) return Math.round(d) + ' days';
    if (d < 730) return Math.round(d / 30.4) + ' months';
    return fmt(d / 365, 1) + ' years';
  };
  /* when a state last changed (ms), or null when unknown; a hook may answer first */
  const srSince = (e) => {
    const o = H.since ? H.since(e, srNow) : undefined;
    if (o !== undefined) return o;
    const t = Date.parse((states[e] || {}).last_changed);
    return isNaN(t) ? null : t;
  };
  /* a safety sensor without a report: silent for silent_h (last_seen entity), unavailable or not in the states at all (renamed or removed); {no, ms: age of
     the silence or 0}; the one test for room tables, the pill rule and the Z-Wave card */
  const srNoReport = (e, last) => {
    const t = srTs(last);
    const silent = !isNaN(t) && srNow - t > SC.silent_h * 3600000;
    return {no: silent || !srGood(e), ms: silent ? srNow - t : 0};
  };
  /* a backend summary with two or more hazards reads "N hazards" in a table value; one stays as written */
  const srShort = (t) => { const n = String(t).split(/\s*,\s*/).filter(Boolean).length; return n > 1 ? n + ' ' + W.hazards : t; };
  /* popup facts from last_changed: "Open for 5 min"; "Unlocked since 22:14" (with the weekday when not today); without a timestamp the fallback */
  const srAge = (e, pre, fb) => { const t = srSince(e); return t === null ? fb : pre + srDur(Math.max(0, srNow - t)); };
  const srClock = (e, pre, fb) => {
    const t = srSince(e);
    if (t === null) return fb;
    const d = new Date(t);
    const n = new Date(srNow);
    const hm = d.toLocaleTimeString('en-GB', {hour: '2-digit', minute: '2-digit', hour12: false});
    if (srNow - t < 86400000) return pre.replace(/ since $/, ' ') + srDur(Math.max(0, srNow - t)) + ' ' + W.ago;
    const day = d.toDateString() === n.toDateString() ? '' : d.toLocaleDateString('en-GB', {weekday: 'short'}) + ' ';
    return pre + day + hm;
  };
  const srRoomOf = (e) => Object.keys(SC.bat_rooms).find((r) => SC.bat_rooms[r].includes(e)) || null;
  /* an entity counts as a battery when it is configured for a room or reports the battery device class, and no skip rule matches it; the one test for the
     lists and the room tables */
  const listed = new Set(Object.values(SC.bat_rooms).flat().concat(Object.keys(SC.bat_names)));
  const isBattery = (e) => {
    if (SC.bat_skip.skip.some((r) => new RegExp(r).test(e))) return false;
    let pl = null; try { pl = hass.entities[e].platform; } catch { /* no registry entry: no platform */ }
    return !SC.bat_skip.skip_platforms.includes(pl) && (listed.has(e) || A(e, 'device_class') === 'battery');
  };
  /* every battery below the limit, found by device_class (flag batteries that are on count as low); shared by the rules and the list pages */
  const issBatteries = () => {
    if (H.batteries) {
      const b = H.batteries();
      if (b !== undefined) return b;
    }
    const hit = batteryLists.get(states);
    if (hit && hit.hass === hass) return hit.list;
    const out = [];
    Object.keys(states).forEach((e) => {
      if (!isBattery(e)) return;
      const name = SC.bat_names[e] || nm(e).replace(/ - Battery$| Battery( level| charge)?$/i, '').replace(/: /g, ' ');
      if (e.startsWith('binary_sensor.')) {
        if (S(e) === 'on') out.push({name: name, v: -1, txt: W.low, ent: e});
      } else if (ok(e) && N(e) < SC.low) {
        out.push({name: name, v: N(e), txt: Math.round(N(e)) + ' %', ent: e});
      }
    });
    const list = out.sort((a, b) => a.v - b.v);
    batteryLists.set(states, {hass, list});
    return list;
  };
  /* info (washer) and presence share tier 1: after the critical rows, before high and warn */
  const SR_LEVEL = {critical: 0, info: 1, presence: 1, high: 2, warn: 3};
  const rowName = (name, dev) => name + '<span class="srdev" style="color:var(--secondary-text-color);font-weight:400"> · ' + dev + '</span>';
  /* the hazard sensors of one kind: the pill group members plus every configured safety sensor of that kind, each once, only while on */
  const hazards = (groupEntity, kind) => {
    const seen = {};
    const ids = (A(groupEntity, 'entity_id') || []).concat(SC.safety.filter((x) => x.kind === kind).map((x) => x.entity));
    return ids.filter((e) => {
      if (seen[e] || S(e) !== 'on') return false;
      seen[e] = 1;
      return true;
    });
  };
  const ISS_RULES = [
    ['alarm', (add) => {
      if (S(SC.pill.alarm) === 'triggered') {
        add({level: 'critical', scope: 'global', icon: 'mdi:shield-alert', title: W.alarm_title, sub: W.alarm_sub, crit: true, entity: SC.pill.alarm});
      }
    }],
    ['smoke', (add) => {
      hazards(SC.pill.smoke, SC.kinds.smoke).forEach((e) => {
        const x = SC.safety.find((y) => y.entity === e);
        add({level: 'critical', scope: 'room', room: x ? x.room : null, icon: 'mdi:smoke-detector-variant-alert', title: W.smoke_title,
          sub: x ? x.name : nm(e), crit: true, entity: e});
      });
    }],
    ['leak', (add) => {
      hazards(SC.pill.leak, SC.kinds.leak).forEach((e) => {
        const x = SC.safety.find((y) => y.entity === e);
        add({level: 'critical', scope: 'room', room: x ? x.room : null, icon: 'mdi:water-alert', title: W.leak_title,
          sub: x ? x.name : nm(e), crit: true, entity: e});
      });
    }],
    ['motion', (add) => {
      if (S(SC.pill.alarm) !== 'armed_away') return;
      Object.keys(SC.motion).forEach((e) => {
        if (S(e) === 'on') {
          add({level: 'critical', scope: 'room', room: SC.motion[e], icon: 'mdi:motion-sensor', title: W.motion_title, sub: W.motion_sub, entity: e});
        }
      });
    }],
    ['ups', (add) => {
      const U = SC.ups;
      const T = String(S(U.data) || '').split(/\s+/);
      const low = T.includes('LB') || (T.includes('OB') && ok(U.charge) && ok(U.setpoint) && N(U.charge) <= N(U.setpoint));
      if (!low && !T.includes('OB')) return;
      const runtime = ok(U.runtime) ? Math.round(N(U.runtime) / 60) + W.ups_runtime : SC.tabs.tech;
      add({level: low ? 'critical' : 'high', scope: 'global', room: SC.tabs.tech, bare: true,
        icon: low ? 'mdi:battery-alert-variant-outline' : 'mdi:battery-arrow-down-outline', title: low ? W.ups_low : W.ups_ob,
        sub: runtime + (ok(U.charge) ? ' · ' + Math.round(N(U.charge)) + ' %' : ''), entity: U.status});
    }],
    ['noreport', (add) => {
      const silentFirst = SC.safety.slice().sort((a, b) => srNoReport(b.entity, b.last).ms - srNoReport(a.entity, a.last).ms);
      silentFirst.forEach((x) => {
        const nr = srNoReport(x.entity, x.last);
        if (!nr.no) return;
        const t = srTs(x.last);
        const silent = nr.ms > 0;
        const age = silent ? srDur(nr.ms) : W.offline;
        let short = x.name;
        W.noreport_strip.forEach((p) => { short = short.replace(p[0], p[1]); });
        add({level: 'high', scope: 'room', room: x.room, ov: false, surf: ['attention', 'tech'], icon: 'mdi:smoke-detector-variant-off',
          title: x.kind + W.noreport_suffix, psub: x.name, sub: x.name + ' · ' + (silent ? W.noreport_for + age : W.noreport_offline), entity: x.entity,
          tap: {a: 'navigate', path: SC.attn},
          row: {icon: x.kind === SC.kinds.smoke ? 'mdi:smoke-detector-variant-off' : 'mdi:water-off-outline', color: '--orange-color',
            name: rowName(short, age), val: W.noreport_val, tone: 'warn', ent: x.entity, txt: x.name + W.noreport_suffix, age: silent ? srNow - t : 0}});
      });
    }],
    ['doors', (add) => {
      (A(SC.pill.doors, 'entity_id') || []).forEach((e) => {
        if (S(e) !== 'on') return;
        const d = SC.doors[e] || {rooms: []};
        add({level: 'warn', scope: 'room', room: d.rooms[0] || null, also: d.rooms.slice(1), icon: 'mdi:door-open',
          title: (d.name || nm(e)) + W.door_open_suffix, sub: srAge(e, W.door_open_pre, d.rooms[0] || ''), entity: e});
      });
    }],
    ['frontdoor', (add) => {
      if (S(SC.pill.sun) === 'below_horizon' && S(SC.pill.lock) === 'unlocked') {
        add({level: 'warn', scope: 'room', room: SC.frontdoor_room, bare: true, icon: 'mdi:lock-open-alert', title: W.frontdoor_title,
          sub: srClock(SC.pill.lock, W.frontdoor_pre, SC.frontdoor_room), entity: SC.pill.lock});
      }
    }],
    ['battery', (add) => {
      const g = {};
      issBatteries().forEach((b) => {
        const r = srRoomOf(b.ent) || '';
        (g[r] = g[r] || []).push(b);
      });
      Object.keys(g).forEach((r) => {
        const L = g[r];
        add({level: 'warn', scope: 'room', room: r || null, ov: false, icon: 'mdi:battery-alert', title: L.length === 1 ? W.battery_one : L.length + W.battery_many,
          sub: L[0].name + (L.length > 1 ? W.battery_more + (L.length - 1) : ''), entity: L[0].ent, tap: {a: 'navigate', path: SC.attn},
          surf: ['attention'], items: L});
      });
    }],
    ['faults', (add) => {
      SC.faults.forEach((f) => {
        if (S(f.entity) === 'on') {
          add({level: 'warn', scope: 'room', room: f.room, icon: 'mdi:flash-alert', title: f.title, sub: W.fault_sub, entity: f.entity});
        }
      });
    }],
    ['maint', (add) => {
      SC.maint.forEach((m) => {
        const e = m.entity;
        if (!srGood(e)) return;
        let val = null;
        if (m.kind === 'left') {
          const t = leftS(e);
          if (!isNaN(t) && t < SC.due_s) val = t <= 0 ? W.due_now : srDur(t * 1000) + W.left_suffix;
        } else if (m.kind === 'pct') {
          if (ok(e) && N(e) < SC.low) val = Math.round(N(e)) + ' %';
        } else if (m.kind === 'flag') {
          if (S(e) === 'on') val = m.value;
        } else if (!m.ok.includes(S(e))) {
          val = String(S(e)).replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
        }
        if (val === null) return;
        add({level: 'warn', scope: 'room', room: m.room, icon: m.icon, title: m.title || m.device + ': ' + m.name.toLowerCase(), sub: W.maint_sub,
          entity: e, hl: !!m.headline, kind: 'maint', surf: ['attention'],
          row: {icon: m.icon, color: '--orange-color', name: rowName(m.name, m.device), val: val, tone: 'warn', ent: e, txt: m.text}});
      });
    }],
    ['washer', (add) => {
      const X = SC.washer;
      if (S(X.err) === 'on') {
        const m = S(X.msg);
        const known = m && m !== 'OK' && m !== 'unknown' && m !== 'unavailable';
        add({level: 'warn', scope: 'room', room: X.room, icon: 'mdi:washing-machine-alert', title: W.washer_title + ': ' + (known ? m : W.washer_error),
          sub: W.washer_title, entity: X.err});
      }
      if (S(X.active) === 'on') {
        add({level: 'info', scope: 'home', icon: A(X.status, 'icon') || 'mdi:washing-machine', title: W.washer_title,
          sub: A(X.status, 'overview') || W.washer_running, entity: X.status, col: '--blue-color'});
      }
    }],
    ['presence', (add) => {
      if (S(SC.presence) === 'on') {
        add({level: 'presence', scope: 'home', icon: 'mdi:account-clock', title: W.presence_title, sub: W.presence_sub, entity: SC.presence,
          tap: {a: 'off'}, col: '--purple-color'});
      }
    }],
    ['inverter', (add) => {
      const I = SC.inverter;
      const sc = parseInt(S(I.status));
      const ec = parseInt(S(I.err));
      if (S(SC.pill.sun) === 'above_horizon' && Number(A(SC.pill.sun, 'elevation')) > 5 && sc === 10) {
        add({level: 'warn', scope: 'room', room: I.room, bare: true, icon: 'mdi:solar-power-variant-outline', title: W.inverter_title,
          sub: W.inverter_error + (isNaN(ec) ? W.unknown : ec), entity: I.status});
      }
    }]
  ];
  /* all active issues, sorted by level then rule order; a throwing rule is skipped (its partial output too) and logged; extra = page rules [[id, fn]].
     Without extra rules and test hooks the result is kept: every card of one update asks for it */
  let issuesCache = null;
  const issues = (extra) => {
    const shared = !extra && !env.hooks;
    if (shared && issuesCache) return issuesCache;
    const out = [];
    let ord = 0;
    let bad = 0;
    const rules = ISS_RULES.concat(extra || []);
    rules.forEach((r) => {
      const part = [];
      try {
        r[1]((i) => part.push(Object.assign({kind: r[0], scope: 'room', room: null, hl: true, tap: {a: 'more-info'}}, i)));
      } catch (x) {
        bad++;
        console.warn('status rule failed: ' + r[0], x);
        return;
      }
      part.forEach((i) => { i.ord = ord++; out.push(i); });
    });
    if (bad) {
      out.push({kind: 'registry', level: 'warn', scope: 'global', room: null, icon: 'mdi:alert-outline', title: W.registry_title,
        sub: bad + (bad === 1 ? W.rule_one : W.rule_many) + W.registry_tail, hl: true, tap: {a: 'none'}, ord: ord++});
    }
    const result = {list: out.sort((a, b) => (SR_LEVEL[a.level] - SR_LEVEL[b.level]) || (a.ord - b.ord)), bad: bad, all: rules.length};
    if (shared) issuesCache = result;
    return result;
  };
  /* the result the cards use: {ok, list}; ok is false only when the registry itself fails (every rule fails or the sort throws): the cards then show an
     orange "Status unavailable", never "all clear" */
  const issStatus = (extra) => {
    try {
      const r = issues(extra);
      if (r.bad >= r.all) throw new Error('all rules failed');
      return {ok: true, list: r.list};
    } catch (x) {
      console.warn('status registry failed', x);
      return {ok: false, list: []};
    }
  };
  const issActive = (kind) => { try { return issues().list.some((i) => i.kind === kind); } catch { return false; } };
  /* where an issue shows: crit items (smoke, leak, alarm) show everywhere; a room tab shows only its own issues (room or also); the overview (tab null)
     shows every issue except those with ov false; the attention and tech pages show the issues that list them in surf (the tech page also scope tech) */
  const issHere = (i, tab) => {
    if (i.kind === 'registry' || i.crit) return true;
    if (tab === null) return i.ov !== false && i.scope !== 'tech';
    const surface = tab === SC.tabs.attention ? 'attention' : (tab === SC.tabs.tech ? 'tech' : '');
    return i.room === tab || (i.also || []).includes(tab) || (i.surf || []).includes(surface) || (tab === SC.tabs.tech && i.scope === 'tech');
  };
  const issVis = (R, tab) => R.list.filter((i) => issHere(i, tab));
  /* a live smoke, leak or alarm event: shown on every tab, the header turns into the critical band */
  const issCrit = (R) => R.ok && R.list.some((i) => i.crit);
  /* headline list: visible, no info rows, none flagged hl false; the tech page counts only its own rules and the UPS */
  const issHl = (R, tab) => issVis(R, tab).filter((i) => {
    const own = tab !== SC.tabs.tech || i.scope === 'tech' || i.room === SC.tabs.tech || i.kind === 'registry';
    return i.hl && SR_LEVEL[i.level] !== SR_LEVEL.info && own;
  });
  const issTtl = (i, mown) => {
    const show = i.room && !i.bare && (i.crit || (i.room !== mown && !(i.also || []).includes(mown)));
    if (show && i.kind === 'noreport' && typeof window !== 'undefined' && window.innerWidth < 700) {
      let t = i.title;
      W.phone_strip.forEach((p) => {
        t = t.replace(p[0], p[1]);
      });
      return i.room + ' ' + t;
    }
    return i.title + (show ? ' ' + W.in + ' ' + i.room : '');
  };
  const more = (n) => ' ' + W.and + ' ' + n + ' ' + W.more;
  /* band headline while a critical event is active: critical items first, then the rest of the pill list, so "and N more" equals the pill count minus one */
  const issCritHeadline = (R, tab) => {
    const V = issVis(R, tab);
    const L = V.filter((i) => i.crit).concat(V.filter((i) => !i.crit));
    return issTtl(L[0], tab) + (L.length > 1 ? more(L.length - 1) : '');
  };
  const issHeadline = (R, mown, empty) => {
    if (!R.ok) return '<span style="color:var(--orange-color)">' + W.unavailable + '</span>';
    const L = issHl(R, mown);
    return L.length ? issTtl(L[0], mown) + (L.length > 1 ? more(L.length - 1) : '') : empty;
  };
  return {S, A, N, ok, fmt, leftS, nm, isBattery, srNow, srTs, srGood, srDur, srSince, srNoReport, srShort,
    issBatteries, issues, issStatus, issActive, issVis, issCrit, issHl, issTtl, issCritHeadline, issHeadline};
}
if (typeof module !== 'undefined' && module.exports) module.exports = {createRegistry};
