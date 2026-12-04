/* Attention page helpers: what needs a human, in lists that disappear when empty.
   createAttention(R, ui, config): returns attention(), the three lists and the texts of the moment. */
function createAttention(R, ui, config) {
  const W = config.words;
  return () => {
    const status = R.issStatus();
    const issues = status.ok ? status.list : [];
    /* a row name that carries its device ("Clean strainer · Roborock") shows the device on a second line */
    const stack = (row) => {
      const device = '<br><span style="color:var(--secondary-text-color);font-weight:400;font-size:13px">$1</span>';
      return Object.assign({}, row, {name: row.name.replace(/<span class="srdev"[^>]*> · (.*?)<\/span>/, device)});
    };
    const warnRow = (name) => ({icon: 'mdi:alert-outline', color: '--orange-color', name, val: 'See the console', tone: 'warn', txt: name});
    /* a failed rule leaves the status ok but incomplete: it is listed so that the page never claims an all-clear */
    const maintenance = status.ok ? issues.filter((i) => i.kind === 'maint').map((i) => stack(i.row)).concat(issues.filter((i) => i.kind === 'registry')
      .map((i) => warnRow(i.title))) : [warnRow(W.unavailable)];
    const batteries = status.ok ? R.issBatteries().map((b) => ({icon: 'mdi:battery-alert-variant-outline', color: '--orange-color', name: b.name, val: b.txt,
      tone: 'warn', ent: b.ent, txt: b.name + ' battery is low'})) : [];
    const silent = issues.filter((i) => i.kind === 'noreport').map((i) => stack(i.row)).sort((a, b) => b.age - a.age);
    const items = maintenance.concat(batteries, silent);
    const count = items.length === 0 ? 'Nothing needs attention' : (items.length === 1 ? items[0].txt : items.length + ' things need attention');
    /* while a live smoke, leak or alarm event is active, one calm line above the lists; the event itself is in the pill and the band */
    const calm = status.ok && R.issCrit(status)
      ? '<div style="display:flex;align-items:center;justify-content:flex-start;gap:10px;width:100%;box-sizing:border-box;text-align:left;'
        + 'padding:0 4px 24px 4px;font-size:14px;color:var(--secondary-text-color)">'
        + '<ha-icon icon="mdi:bell-ring-outline" style="--mdc-icon-size:20px;flex:none;display:flex;margin:0"></ha-icon><span>'
        + count
        + ' · live alerts top right</span></div>'
      : '';
    const headline = () => {
      if (!status.ok) return R.issHeadline(status, config.tabs.attention, '');
      return R.issCrit(status) ? R.issCritHeadline(status, config.tabs.attention) : count;
    };
    const empty = '<div style="display:flex;flex-direction:column;align-items:center;gap:12px;padding:72px 0 24px 0;color:var(--secondary-text-color)">'
      + '<ha-icon icon="mdi:check-circle-outline" style="--mdc-icon-size:48px;color:color-mix(in srgb, var(--green-color) 60%, var(--secondary-text-color));'
      + 'display:flex"></ha-icon><span style="font-size:16px">Everything is in order</span></div>';
    const lists = () => ui.listBlocks([
      {title: 'Maintenance', rows: maintenance},
      {title: 'Low batteries', rows: batteries},
      {title: 'Safety sensors not reporting', rows: silent}
    ], empty, calm);
    return {items, headline, lists};
  };
}
if (typeof module !== 'undefined' && module.exports) module.exports = {createAttention};
