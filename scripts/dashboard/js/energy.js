/* Energy page helpers: the values and texts of the Energy view.
   createEnergy(R, ui, config): returns energy(), the values of the moment. */
function createEnergy(R, ui, config) {
  const N = R.N, ok = R.ok, fmt = R.fmt;
  return () => {
    const E = config.energy;
    const v = (e) => (ok(e) ? N(e) : null);
    const imp = v(config.house.grid_import_power), exp = v(config.house.grid_export_power), pv = v(E.solar_power);
    /* the inverter is unavailable at night (no solar values); with solar production the own use needs its sensor or the export to subtract from */
    const ownKnown = v(E.own_use_power) !== null || pv === null || pv <= 0 || exp !== null;
    const metered = imp !== null && ownKnown;
    const impW = imp || 0, expW = exp || 0;
    const sun = pv !== null && pv > 10;
    const ownW = v(E.own_use_power) !== null ? v(E.own_use_power) : (pv !== null ? Math.max(0, pv - expW) : 0);
    /* the house consumes what the solar panels deliver to it plus what comes from the grid, never below zero */
    const house = Math.max(0, ownW + impW);
    const kw = (w) => (w >= 1000 ? fmt(w / 1000, 1) + ' kW' : (w >= 10 ? Math.round(w) : fmt(w, 1)) + ' W');
    const kwh = (x) => (x === null ? '–' : fmt(x, 1) + ' kWh');
    const produced = v(E.produced_today), own = v(E.own_use_today), exported = v(E.exported_today), imported = v(E.imported_today);
    const bigW = (t) => { const m = t.split(' '); return m[0] + '<span style="font-size:.42em;font-weight:600;margin-left:6px">' + m[1] + '</span>'; };
    const share = house > 0 ? Math.round(100 * Math.min(ownW, house) / house) : 0;
    const sub = !metered ? 'No meter data' : (house < 1 ? 'standby' : (share >= 1 ? share + ' % from solar' : 'from grid'));
    const headline = (name) => {
      const alert = R.issHeadline(R.issStatus(), name, null);
      if (alert) return alert;
      if (!metered) return 'No meter data';
      if (sun) return expW > 10 ? 'Exporting ' + kw(expW) + ' to the grid' : (impW > 10 ? 'Solar and grid' : 'Running on solar');
      return 'Running on grid power';
    };
    /* the three legend cards, same colors as the graph; the solar card says "Asleep" at night instead of a meaningless 0 W */
    const legend = {
      solar: () => (!sun && ownW < 10 ? 'Asleep' : kw(ownW)),
      grid: () => (!metered ? '–' : kw(impW)),
      export: (short) => (!metered ? '–' : (expW > 10 ? kw(expW) : (short ? 'None' : 'Not exporting'))),
    };
    const todayRows = () => {
      const row = ui.row;
      const consumed = own === null || imported === null ? null : own + imported;
      const solarShare = consumed !== null && consumed > 0.05 ? Math.round(100 * own / consumed) + ' %' : '–';
      return row('mdi:home-lightning-bolt-outline', '--teal-color', 'Consumption', kwh(consumed), 'ok', true)
        + row('mdi:solar-power-variant', '--amber-color', 'From solar', kwh(own), 'ok', false)
        + row('mdi:transmission-tower-import', '--blue-color', 'From grid', kwh(imported), 'ok', false)
        + row('mdi:transmission-tower-export', '--green-color', 'Exported', kwh(exported), 'ok', false)
        + row('mdi:solar-power', '--orange-color', 'Produced', kwh(produced), 'ok', false)
        + row('mdi:percent-outline', '--teal-color', 'Solar share', solarShare, 'ok', false);
    };
    /* the devices, ranked by their live watts, highest first; unreadable values go last */
    const deviceRows = () => {
      const list = E.devices.map((d) => ({d, w: v(d.entity)}));
      list.sort((a, b) => (b.w === null ? -1 : b.w) - (a.w === null ? -1 : a.w));
      return list.map((x, i) => ui.row(x.d.icon, '--' + x.d.color + '-color', x.d.name, x.w === null ? '–' : kw(x.w), 'ok', i === 0)).join('');
    };
    return {metered, sun, pv, impW, expW, ownW, house, kw, bigW, sub, headline, legend, todayRows, deviceRows};
  };
}
if (typeof module !== 'undefined' && module.exports) module.exports = {createEnergy};
