/* Test hooks for the registry (test builds only, never in production output): overrides for states (ov) and attributes (ova), a clock, ages and a battery list.
   Override keys: '<entity>' state, '<entity>|since' age in hours, '<entity>|<attribute>' in ova, '__now' clock, '__bat' battery list; a state 'rel:<N>h' is
   N hours before the clock. */
function createTestHooks(ov, ova) {
  const OV = ov || {};
  const OVA = ova || {};
  return {
    hasState: (e) => e in OV,
    getState: (e) => OV[e],
    hasAttr: (e, a) => (e + '|' + a) in OVA,
    getAttr: (e, a) => OVA[e + '|' + a],
    now: () => ('__now' in OV ? new Date(OV.__now).getTime() : undefined),
    parseTime: (v, now) => { const m = /^rel:(-?[0-9.]+)h$/.exec(String(v)); return m ? now - parseFloat(m[1]) * 3600000 : undefined; },
    since: (e, now) => { const k = e + '|since'; if (k in OV) return now - OV[k] * 3600000; if (e in OV) return null; return undefined; },
    batteries: () => ('__bat' in OV ? OV.__bat : undefined)
  };
}
/* a smoke or leak sensor forced on also forces its room's safety status (state and summary, so the Status table agrees with the rows) and gets an age in
   hours for the popup */
function forceSafety(config, ov, ova, since) {
  const age = since === undefined ? 0.2 : since;
  const o = Object.assign({}, ov);
  const a = Object.assign({}, ova);
  const text = {[config.kinds.smoke]: 'Smoke detected', [config.kinds.leak]: 'Water leak detected'};
  const rooms = {};
  config.safety.forEach((x) => { if (o[x.entity] === 'on') {
    (rooms[x.room] = rooms[x.room] || []).push(x);
    if (!((x.entity + '|since') in o)) o[x.entity + '|since'] = age;
  } });
  Object.keys(rooms).forEach((r) => {
    const e = 'binary_sensor.' + r.toLowerCase().replace(/ /g, '_') + '_safety_status';
    o[e] = 'on'; a[e + '|summary'] = Array.from(new Set(rooms[r].map((x) => text[x.kind]))).join(', ');
  });
  if (o[config.pill.alarm] === 'triggered' && !((config.pill.alarm + '|since') in o)) o[config.pill.alarm + '|since'] = age;
  return [o, a];
}
if (typeof module !== 'undefined' && module.exports) module.exports = {createTestHooks, forceSafety};
