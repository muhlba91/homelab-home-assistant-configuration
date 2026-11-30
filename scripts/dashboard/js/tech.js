/* Tech Hub page helpers: the state of the four system cards and the lists of the admin dashboard.
   createTech(R, ui, config, win, hass): returns tech(card), the values of the moment. */
function createTech(R, ui, config, win, hass) {
  const S = R.S, A = R.A, N = R.N, ok = R.ok, fmt = R.fmt;
  const T = config.tech;
  const good = R.srGood;
  const dur = R.srDur;
  const cap = (t) => (t ? t.charAt(0).toUpperCase() + t.slice(1) : '');
  const kfmt = (x) => (x >= 1e6 ? fmt(x / 1e6, 2) + ' M' : (x >= 1e3 ? Math.round(x / 1e3) + ' k' : String(Math.round(x))));
  const attr = (e, a) => (A(e, a) || []);
  return (card) => {
    const O = win.Origami;
    const ST = (O.techState = O.techState || {cards: new Set()});
    if (card) ST.cards.add(card);
    const now = R.srNow;
    const ts = (e) => Date.parse(S(e));
    const rel = (t) => (isNaN(t) ? '–' : (t > now ? 'in ' + dur(t - now) : dur(now - t) + ' ago'));
    /* the config entries, read once in five minutes; a failure waits a minute before the next try */
    if (!ST.busy && !(ST.entries && Date.now() - ST.t < 300000) && !(ST.err && Date.now() - ST.t < 60000)) {
      ST.busy = true;
      const done = (entries, err) => {
        ST.entries = entries || ST.entries;
        ST.err = err;
        ST.t = Date.now();
        ST.busy = false;
        ST.cards.forEach((c) => c.requestUpdate());
      };
      hass.callWS({type: 'config_entries/get'}).then((r) => done(r, false)).catch(() => done(null, true));
    }
    const entries = (ST.entries || []).filter((x) => T.entry_bad.includes(x.state));
    const U = Object.assign({}, config.ups, {load: T.ups_load});
    const upsParts = String(S(U.data) || '').split(/\s+/);
    const upsKnown = good(U.status) || good(U.data);
    const onBattery = upsParts.includes('OB');
    const upsLow = upsParts.includes('LB') || (onBattery && ok(U.charge) && ok(U.setpoint) && N(U.charge) <= N(U.setpoint));
    const upsWarn = onBattery || upsLow || upsParts.includes('RB') || !upsKnown;
    const upsRun = ok(U.runtime) ? Math.round(N(U.runtime) / 60) : null;
    const upsOther = 'UPS ' + String(S(U.status) || '').toLowerCase();
    const upsState = !upsKnown
      ? 'UPS unavailable'
      : (upsLow ? 'UPS battery low' : (onBattery ? 'UPS on battery' : (upsParts.includes('OL') ? 'UPS online' : upsOther)));
    const AG = T.adguard;
    const agKnown = good(AG.protection);
    const agOn = S(AG.protection) === 'on';
    const agWarn = !agKnown || !agOn;
    const BK = T.backup;
    const backupLast = ts(BK.last);
    const backupHave = !isNaN(backupLast);
    const backupAge = backupHave ? now - backupLast : null;
    const backupWarn = !backupHave || backupAge > T.backup_max_hours * 3600000;
    const nodes = T.zwave.map((n) => {
      const t = ts(n.last);
      return {n, t, dead: S(n.status) === 'dead', gone: !good(n.status), silent: !isNaN(t) && now - t > config.silent_h * 3600000,
        noent: S(n.entity) === 'unavailable' || S(n.entity) === 'unknown'};
    });
    const nodeProblems = nodes.filter((x) => x.dead || x.gone || x.silent || x.noent);
    const nodeWhy = (x) => (x.dead ? 'dead' : (x.gone ? 'no report' : (x.silent ? 'no report for ' + dur(now - x.t) : 'no report')));
    const ages = nodes.filter((x) => !isNaN(x.t)).map((x) => now - x.t);
    /* the four cards: icon, status line, up to six facts, warning and critical flags */
    const pct = (e) => (ok(e) ? Math.round(N(e)) + ' %' : '–');
    const cards = {
      ups: {
        icon: 'mdi:power-plug-battery-outline', status: upsKnown ? String(S(U.status) || '').replace(/, /g, ' · ') : 'Unavailable',
        warn: upsWarn, crit: upsLow,
        facts: [
          ['Battery', pct(U.charge)],
          ['Runtime', upsRun !== null ? upsRun + ' min' : '–'],
          ['Load', pct(U.load)],
          ['Status', S(U.data) && good(U.data) ? S(U.data) : '–'],
          ['Low at', pct(U.setpoint)]
        ]
      },
      adguard: {
        icon: agKnown && !agOn ? 'mdi:shield-off-outline' : 'mdi:shield-check-outline',
        status: !agKnown ? 'Unavailable' : (agOn ? 'Protection on' : 'Protection off'), warn: agWarn, crit: false,
        facts: [
          ['Queries', ok(AG.queries) ? kfmt(N(AG.queries)) : '–'],
          ['Blocked', ok(AG.blocked) ? kfmt(N(AG.blocked)) : '–'],
          ['Share', ok(AG.ratio) ? fmt(N(AG.ratio), 1) + ' %' : '–'],
          ['Speed', ok(AG.speed) ? fmt(N(AG.speed), 1) + ' ms' : '–'],
          ['Filtering', good(AG.filtering) ? (S(AG.filtering) === 'on' ? 'On' : 'Off') : '–']
        ]
      },
      zwave: {
        icon: 'mdi:z-wave', warn: nodeProblems.length > 0, crit: false,
        status: nodeProblems.length
          ? nodeProblems[0].n.name + ' · ' + cap(nodeWhy(nodeProblems[0])) + (nodeProblems.length > 1 ? ' · +' + (nodeProblems.length - 1) + ' more' : '')
          : 'All nodes reachable',
        facts: [
          ['Nodes', nodes.length],
          ['Alive', nodes.filter((x) => !x.dead && !x.gone).length],
          ['Dead', nodes.filter((x) => x.dead).length],
          ['No report', nodes.filter((x) => x.silent || x.noent).length],
          ['Quietest', ages.length ? dur(Math.max(...ages)) : '–'],
          ['Latest', ages.length ? dur(Math.min(...ages)) + ' ago' : '–']
        ]
      },
      backup: {
        icon: backupWarn ? 'mdi:backup-restore' : 'mdi:cloud-check-outline',
        status: backupHave ? 'Last backup ' + dur(backupAge) + ' ago' : 'No backup reported', warn: backupWarn, crit: false,
        facts: [
          ['Last backup', backupHave ? rel(backupLast) : 'None'],
          ['Next', rel(ts(BK.next))],
          ['Size', ok(BK.size) ? fmt(N(BK.size), 0) + ' ' + (A(BK.size, 'unit_of_measurement') || '') : '–'],
          ['Last attempt', rel(ts(BK.attempted))],
          ['Manager', good(BK.state) ? cap(S(BK.state)) : '–'],
          ['Automation', rel(Date.parse(A(BK.automation, 'last_triggered')))]
        ]
      }
    };
    const devices = attr(config.backend.unavailable, 'devices');
    const updates = attr(config.backend.updates, 'updates');
    const missing = attr(config.backend.missing, 'entities');
    const batteries = R.issBatteries();
    /* the page's own rules, shown on this page only (scope tech); UPS and safety alerts come from the registry */
    const rules = [
      ['ups-gone', (add) => {
        if (!upsKnown) add({level: 'warn', scope: 'tech', icon: 'mdi:power-plug-off-outline', title: 'UPS unavailable', entity: U.status});
      }],
      ['adguard', (add) => {
        if (agWarn) add({level: 'warn', scope: 'tech', icon: 'mdi:shield-off-outline', title: agKnown ? 'AdGuard protection off' : 'AdGuard unavailable',
          entity: AG.protection});
      }],
      ['zwave', (add) => {
        if (nodeProblems.length) add({level: 'warn', scope: 'tech', icon: 'mdi:z-wave',
          title: nodeProblems.length === 1 ? nodeProblems[0].n.name + ' ' + nodeWhy(nodeProblems[0]) : nodeProblems.length + ' Z-Wave nodes need a look',
          entity: nodeProblems[0].n.status});
      }],
      ['backup', (add) => {
        if (backupWarn) add({level: 'warn', scope: 'tech', icon: 'mdi:backup-restore',
          title: backupHave ? 'Backup is ' + dur(backupAge) + ' old' : 'No backup reported', entity: BK.last});
      }],
      ['entries', (add) => {
        if (entries.length) add({level: 'warn', scope: 'tech', icon: 'mdi:puzzle-remove-outline',
          title: entries.length === 1 ? (T.entry_names[entries[0].domain] || entries[0].domain) + ' not loading' : entries.length + ' integrations failing'});
      }],
      ['unavailable', (add) => {
        if (devices.length) add({level: 'warn', scope: 'tech', icon: 'mdi:lan-disconnect',
          title: devices.length === 1 ? '1 device unavailable' : devices.length + ' devices unavailable'});
      }],
      ['missing', (add) => {
        if (missing.length) add({level: 'warn', scope: 'tech', icon: 'mdi:help-circle-outline',
          title: missing.length === 1 ? '1 entity does not exist' : missing.length + ' entities do not exist'});
      }],
      ['batteries', (add) => {
        if (batteries.length) add({level: 'warn', scope: 'tech', icon: 'mdi:battery-alert',
          title: batteries.length === 1 ? 'Battery low' : batteries.length + ' batteries low', entity: batteries[0].ent});
      }],
    ];
    const status = R.issStatus(rules);
    const probs = status.ok ? R.issHl(status, config.tabs.tech) : [];
    const count = probs.length === 0
      ? 'All systems OK'
      : (probs.length === 1 ? R.issTtl(probs[0], config.tabs.tech) : probs.length + ' systems need attention');
    /* while a critical event owns the band headline, this page's own count moves into the label of the hero */
    const label = R.issCrit(status) ? 'Tech Hub · ' + count : 'Tech Hub';
    const headline = () => {
      if (!status.ok) return R.issHeadline(status, config.tabs.tech, '');
      return R.issCrit(status) ? R.issCritHeadline(R.issStatus(), config.tabs.tech) : count;
    };
    const bigW = (w) => {
      const k = w >= 1000;
      return (k ? fmt(w / 1000, 1) : Math.round(w)) + '<span style="font-size:.42em;font-weight:600;margin-left:6px">' + (k ? 'kW' : 'W') + '</span>';
    };
    const SECONDARY = 'color:var(--secondary-text-color);font-weight:400';
    const NAMES = {setup_retry: 'Retrying', setup_error: 'Setup error', migration_error: 'Migration error', failed_unload: 'Unload failed'};
    const deviceName = (g) => '<span style="display:flex;min-width:0">'
      + '<span style="flex:0 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis">' + g.name + '</span>'
      + (g.entities > 1 ? '<span style="flex:none;white-space:pre"> (' + g.entities + ')</span>' : '') + '</span>';
    const lists = () => ui.listBlocks([
      {title: 'Low batteries', cap: T.row_cap,
        rows: batteries.map((b) => ({icon: 'mdi:battery-alert-variant-outline', color: '--orange-color', name: b.name, val: b.txt, tone: 'warn', ent: b.ent}))},
      {title: 'Unavailable devices', cap: T.row_cap,
        rows: devices.map((g) => ({icon: 'mdi:lan-disconnect', color: '--orange-color', tone: 'warn', val: dur(Math.max(0, now - Date.parse(g.since))),
          name: deviceName(g)}))},
      {title: 'Integration errors', cap: T.row_cap,
        rows: entries.map((x) => ({icon: 'mdi:puzzle-remove-outline', color: '--orange-color', tone: 'warn', val: NAMES[x.state] || x.state,
          name: (T.entry_names[x.domain] || cap(x.domain.replace(/_/g, ' ')))
            + (x.title ? ' <span style="' + SECONDARY + '">· ' + x.title + '</span>' : '')}))},
      {title: 'Missing entities', cap: T.row_cap,
        rows: missing.map((e) => ({icon: 'mdi:help-circle-outline', color: '--orange-color', name: e, val: 'Does not exist', tone: 'warn'}))},
      {title: 'Updates', cap: T.row_cap, tone: 'info',
        rows: updates.map((u) => ({icon: 'mdi:update', color: '--blue-color', name: u.name, val: u.latest || 'Update'}))},
    ], '', '');
    return {cards, label, headline, bigW, lists, upsState, upsRun, upsKnown, nodes, probs, status};
  };
}
if (typeof module !== 'undefined' && module.exports) module.exports = {createTech};
