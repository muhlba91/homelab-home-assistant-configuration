/* Unit tests of registry.js and fixtures/hooks.js against fake states (no network, no browser): node --test 'scripts/dashboard/js/test_*.mjs' */
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { WORDS } from "./fixtures/words.mjs";

const require = createRequire(import.meta.url);
const { createRegistry } = require("./registry.js");
const { createTestHooks, forceSafety } = require("./fixtures/hooks.js");
const CFG = { ...JSON.parse(readFileSync(new URL("../../../build/registry.json", import.meta.url), "utf8")), words: WORDS };

const build = (states, hass = { entities: {} }, ov = null) => createRegistry(CFG, { states, hass, hooks: ov ? createTestHooks(ov, {}) : undefined });
const st = (state, attributes = {}) => ({ state, attributes });
/* every safety sensor of the config reports quietly just now: a sensor that is missing from the states reads as no report */
const quiet = (states) => {
  for (const item of CFG.safety) {
    states[item.entity] = st("off");
    if (item.last) states[item.last] = st(new Date().toISOString());
  }
  return states;
};
const BASE = () => quiet({
  "alarm_control_panel.ring_control_panel": st("disarmed"), "lock.entrance_door_lock": st("locked"), "sun.sun": st("above_horizon", { elevation: 20 }),
  "group.safety_smoke_detectors": st("off", { entity_id: ["binary_sensor.ass1_smoke_detected", "binary_sensor.ass2_smoke_detected"] }),
  "group.safety_water_leak_sensors": st("off", { entity_id: ["binary_sensor.ffs1_water_alarm_water_leak_detected"] }),
  "group.safety_doors_and_windows": st("off", { entity_id: ["binary_sensor.ring_rcs1", "binary_sensor.ring_rcs3"] }),
  "binary_sensor.ring_rcs1": st("off"), "binary_sensor.ring_rcs3": st("off"),
});
const SILENT = "2024-09-18T10:00:00+00:00";
const levels = (R) => R.list.map((i) => i.level);

test.before(() => { console.warn = () => {}; });

test("front door amber only while the unlock alert is active", () => {
  const mk = (sun, lock) => { const s = BASE(); s["sun.sun"] = st(sun, { elevation: sun === "below_horizon" ? -20 : 20 }); s["lock.entrance_door_lock"] = st(lock); return build(s).issActive("frontdoor"); };
  assert.equal(mk("above_horizon", "unlocked"), false);
  assert.equal(mk("below_horizon", "unlocked"), true);
  assert.equal(mk("below_horizon", "locked"), false);
});

test("empty state: ok, no issues, headline is the empty phrase", () => {
  const api = build(BASE()); const R = api.issStatus();
  assert.equal(R.ok, true); assert.equal(R.list.length, 0);
  assert.equal(api.issHeadline(R, null, CFG.empty), "All quiet");
});

/* everything wrong at once */
const ALL = () => Object.assign(BASE(), {
  "sensor.ass1_battery": st("9", { device_class: "battery", friendly_name: "Office smoke battery" }),
  "binary_sensor.ring_rcs1": st("on"), "group.safety_doors_and_windows": st("on", { entity_id: ["binary_sensor.ring_rcs1"] }),
  "binary_sensor.office_plug_tech_overheating": st("on"),
  "binary_sensor.washing_machine_active": st("on"), "switch.presence_simulation": st("on"),
  "sensor.ass7_last_seen": st(SILENT), "binary_sensor.ass7_smoke_detected": st("off"),
  "sensor.tech_hub_ups_status_data": st("OL OB"), "sensor.tech_hub_ups_battery_charge": st("80"), "sensor.tech_hub_low_battery_setpoint": st("20"),
  "binary_sensor.ass2_smoke_detected": st("on"), "binary_sensor.ffs1_water_alarm_water_leak_detected": st("on"),
  "alarm_control_panel.ring_control_panel": st("triggered"),
});

test("critical and high items lead, in the same order every time, also inside a tab and when a rule adds one last", () => {
  const api0 = build(ALL()); const R = api0.issStatus(); assert.equal(R.ok, true);
  const lv = levels(R); const rank = { critical: 0, info: 1, presence: 1, high: 2, warn: 3 };
  for (let i = 1; i < lv.length; i++) assert.ok(rank[lv[i - 1]] <= rank[lv[i]], "order broken at " + i + ": " + lv.join(","));
  const kinds = R.list.map((i) => i.kind);
  for (const k of ["alarm", "smoke", "leak"]) assert.ok(kinds.indexOf(k) < kinds.indexOf("battery"), k + " before battery");
  assert.deepEqual(lv.slice(0, 3), ["critical", "critical", "critical"]);
  assert.deepEqual(kinds.slice(3, 5), ["washer", "presence"], "washer and presence share one tier right after the critical rows");
  assert.ok(kinds.indexOf("presence") < kinds.indexOf("noreport") && kinds.indexOf("presence") < kinds.indexOf("doors"), "before high and warn");
  assert.ok(!api0.issHl(R, null).some((i) => i.kind === "washer" || i.kind === "presence") && api0.issHl(R, null).length, "the headline ignores them");
  assert.ok(kinds.indexOf("noreport") < kinds.indexOf("doors") && kinds.indexOf("ups") < kinds.indexOf("doors"), "no report and UPS lead the warnings");
  assert.deepEqual(build(ALL()).issStatus().list.map((i) => i.title + i.entity), R.list.map((i) => i.title + i.entity));
  const late = build(ALL()).issues([["late", (add) => add({ level: "critical", scope: "global", icon: "x", title: "Late critical", entity: "x.y" })]]);
  assert.ok(late.list.slice(0, 4).some((i) => i.title === "Late critical"));
  const s = ALL(); s["binary_sensor.ass7_smoke_detected"] = st("on");
  s["binary_sensor.ass6_smoke_detected"] = st("on"); s["sensor.ass6_battery"] = st("5", { device_class: "battery" }); s["binary_sensor.fs5_heat_alarm_overheat_detected"] = st("on");
  const api = build(s);
  assert.equal(api.issVis(api.issStatus(), "Tea Room")[0].level, "critical");
});

test("a failing rule, bad data or a dead registry never shows an all clear", () => {
  const boom = [["boom", (add) => { add({ level: "critical", scope: "global", icon: "x", title: "Partial", entity: "x.y" }); throw new Error("rule broke"); }]];
  const bad = ALL(); bad["group.safety_doors_and_windows"] = st("on", { entity_id: "not-a-list" });
  const dead = new Proxy({}, { get() { throw new Error("no states"); }, has() { throw new Error("no states"); }, ownKeys() { throw new Error("no states"); } });
  const logged = []; const warn = console.warn; console.warn = (...a) => { logged.push(a.join(" ")); };
  try {
    const R = build(ALL()).issStatus(boom);
    assert.equal(R.ok, true);
    assert.ok(!R.list.some((i) => i.title === "Partial"), "partial output of the failed rule is dropped");
    assert.ok(R.list.some((i) => i.kind === "registry"), "the failure is visible as an issue, not all clear");
    assert.ok(logged.some((l) => l.includes("boom")), "logged to the console");
    for (const r of [R, build(bad).issStatus()]) assert.ok(r.list.some((i) => i.kind === "smoke") && r.list.some((i) => i.kind === "alarm"));
  } finally { console.warn = warn; }
  const api = build(dead); const D = api.issStatus();
  assert.equal(D.ok, false);
  assert.match(api.issHeadline(D, null, "All quiet"), /Status unavailable/);
  assert.doesNotMatch(api.issHeadline(D, null, "All quiet"), /All quiet/);
});

test("battery limit is 15: 14 is low, 15 is not", () => {
  const s = BASE(); s["sensor.ass1_battery"] = st("14", { device_class: "battery" }); s["sensor.ass2_battery"] = st("15", { device_class: "battery" });
  const b = build(s).issStatus().list.filter((i) => i.kind === "battery");
  assert.equal(b.length, 1); assert.equal(b[0].room, "Office");
});

test("scope: critical (smoke, leak, alarm) on EVERY tab and room-named, everything else stays tab-bound", () => {
  const api = build(ALL()); const R = api.issStatus();
  const titles = (m) => api.issVis(R, m).map((i) => api.issTtl(i, m));
  for (const m of [null, "Office", "Bedroom", "Utility", "Garden", "Energy", "Attention", "Tech Hub"]) {
    assert.ok(titles(m).includes("Smoke in Bedroom"), "smoke on " + m); assert.ok(titles(m).includes("Water leak in Living Room"), "leak on " + m); assert.ok(titles(m).includes("Alarm triggered"), "alarm on " + m);
  }
  assert.ok(!titles("Office").some((x) => x.startsWith("UPS")) && !titles("Bedroom").some((x) => x.startsWith("UPS")), "UPS is not a room item");
  assert.ok(!titles("Bedroom").some((x) => x.startsWith("Battery low")) && titles("Office").some((x) => x.startsWith("Battery low")), "battery stays on its own tab");
  assert.ok(titles(null).includes("UPS on battery") && titles(null).includes("Washing machine") && !titles(null).some((x) => x.startsWith("Battery low")), "battery stays off the Overview pill");
  assert.ok(!titles("Office").includes("Washing machine"), "washer running is Overview only");
  assert.ok(!titles("Utility").some((x) => x.startsWith("Front door")), "door warnings stay on their tab");
  assert.ok(titles("Hallways").some((x) => x.startsWith("Front door open")) && !titles("Office").some((x) => x.startsWith("Front door")));
});

test("motion while away stays Overview and its own tab (not critical on every tab)", () => {
  const s = ALL(); s["alarm_control_panel.ring_control_panel"] = st("armed_away"); s["binary_sensor.ring_rms1"] = st("on");
  const api = build(s); const R = api.issStatus(); const titles = (m) => api.issVis(R, m).map((i) => i.title);
  assert.ok(titles(null).includes("Motion while away") && titles("Hallways").includes("Motion while away") && !titles("Office").includes("Motion while away") && !titles("Bedroom").includes("Motion while away"));
  assert.ok(api.issVis(R, "Office").filter((i) => i.crit).length >= 2 && !api.issVis(R, "Office").some((i) => i.kind === "motion"));
});

test("UPS low stays Overview and Tech Hub", () => {
  const s = BASE(); s["sensor.tech_hub_ups_status_data"] = st("OL LB"); const api = build(s); const R = api.issStatus();
  assert.ok(api.issVis(R, null).some((i) => i.kind === "ups") && api.issVis(R, "Tech Hub").some((i) => i.kind === "ups") && !api.issVis(R, "Office").some((i) => i.kind === "ups"));
  assert.equal(api.issCrit(R), false);
});

test("no report: never on the Overview, always on its room, Attention and Tech Hub; not critical", () => {
  const api = build(ALL()); const R = api.issStatus(); const nr = (m) => api.issVis(R, m).filter((i) => i.kind === "noreport").length;
  assert.equal(nr(null), 0); assert.equal(nr("Hallways"), 1); assert.equal(nr("Office"), 0); assert.equal(nr("Attention"), 1); assert.equal(nr("Tech Hub"), 1);
  assert.ok(!api.issHeadline(R, null, "All quiet").includes("no report"));
  const only = BASE(); only["sensor.ass7_last_seen"] = st(SILENT); const a2 = build(only); const R2 = a2.issStatus();
  assert.equal(a2.issCrit(R2), false); assert.equal(a2.issVis(R2, "Office").length, 0, "no report is not on other room tabs");
});

test("no report vocabulary: title, popup sub with the real age, Attention row, unavailable entity of a living device", () => {
  const s = BASE(); s["sensor.ass7_last_seen"] = st(SILENT); s["sensor.ass4_last_seen"] = st("2026-11-27T15:00:00+00:00"); s["binary_sensor.ass4_smoke_detected"] = st("unavailable");
  const api = build(s, undefined, { __now: "2026-11-28T12:00:00Z" }); const R = api.issStatus(); const nr = R.list.filter((i) => i.kind === "noreport");
  assert.equal(nr.length, 2); for (const i of nr) assert.equal(i.title, "Smoke detector: no report");
  const a7 = nr.find((i) => i.entity.includes("ass7")); const a4 = nr.find((i) => i.entity.includes("ass4"));
  assert.match(a7.sub, /^Hallway smoke detector · No report for \d+(\.\d)? (years|months)$/); assert.doesNotMatch(a7.sub, /48/);
  assert.equal(a4.sub, "Entrance smoke detector · No report · offline");
  assert.equal(a7.row.val, "No report"); assert.equal(a4.row.val, "No report"); assert.match(a7.row.name, /· \d/); assert.match(a4.row.name, /offline/);
  assert.equal(a7.row.txt, "Hallway smoke detector: no report");
});

test("headline: critical leads on every tab with room name and 'and N more' counting the tab's other items", () => {
  const api = build(ALL()); const R = api.issStatus();
  assert.equal(api.issHeadline(R, null, "All quiet"), "Alarm triggered and\u00a0" + (api.issHl(R, null).length - 1) + "\u00a0more");
  const s = BASE(); s["binary_sensor.ass5_smoke_detected"] = st("on"); s["sensor.bedroom_bedroom_temperature_humidity_battery"] = st("12", { device_class: "battery" });
  const a2 = build(s); const R2 = a2.issStatus();
  assert.equal(a2.issHeadline(R2, "Bedroom", "x"), "Smoke in Utility and\u00a01\u00a0more");
  assert.equal(a2.issHeadline(R2, "Office", "x"), "Smoke in Utility");
  assert.equal(a2.issHeadline(R2, "Utility", "x"), "Smoke in Utility");
  assert.equal(a2.issHeadline(R2, null, "All quiet"), "Smoke in Utility");
  assert.equal(a2.issCrit(R2), true);
  const s3 = BASE(); s3["sensor.ass7_last_seen"] = st(SILENT); const a3 = build(s3); const R3 = a3.issStatus();
  assert.equal(a3.issHeadline(R3, null, "All quiet"), "All quiet"); assert.equal(a3.issHeadline(R3, "Hallways", "All quiet"), "Smoke detector: no report");
  assert.equal(a3.issHeadline(R3, "Office", null), null);
});

test("a smoke event is critical and flagged crit", () => {
  const s = BASE(); s["binary_sensor.ass5_smoke_detected"] = st("on"); s["binary_sensor.ass5_smoke_detected"].last_changed = new Date(Date.now() - 12 * 60000).toISOString();
  const api = build(s); const i = api.issStatus().list.find((x) => x.kind === "smoke");
  assert.ok(api.issStatus().list.length === 1 && i.crit === true);
});

test("forceSafety (test hooks) gives the test build the room status and an age", () => {
  const [o, a] = forceSafety(CFG, { "binary_sensor.ass5_smoke_detected": "on", "binary_sensor.ffs2_water_leak_detected": "on" }, {});
  assert.equal(o["binary_sensor.utility_safety_status"], "on"); assert.equal(a["binary_sensor.utility_safety_status|summary"], "Smoke detected, Water leak detected");
  assert.equal(o["binary_sensor.ass5_smoke_detected|since"], 0.2);
});

test("band headline: the critical sentence on Attention and Tech Hub too, own count unchanged without a critical event", () => {
  const s = BASE(); s["binary_sensor.ass5_smoke_detected"] = st("on"); s["sensor.ass1_battery"] = st("9", { device_class: "battery" }); s["sensor.ass7_last_seen"] = st(SILENT);
  const api = build(s); const R = api.issStatus();
  assert.ok(api.issCrit(R)); assert.match(api.issCritHeadline(R, "Attention"), /^Smoke in Utility and\u00a0\d+\u00a0more$/); assert.match(api.issCritHeadline(R, "Tech Hub"), /^Smoke in Utility( and\u00a0\d+\u00a0more)?$/);
  const q = BASE(); q["sensor.ass1_battery"] = st("9", { device_class: "battery" }); const aq = build(q); assert.equal(aq.issCrit(aq.issStatus()), false);
});

test("popup facts: Open for <age>, Unlocked since <time>, room name without a timestamp", () => {
  const s = BASE(); const now = Date.now(); s["binary_sensor.ring_rcs1"] = st("on"); s["binary_sensor.ring_rcs1"].last_changed = new Date(now - 5 * 60000).toISOString();
  s["group.safety_doors_and_windows"] = st("on", { entity_id: ["binary_sensor.ring_rcs1", "binary_sensor.ring_rcs3"] }); s["binary_sensor.ring_rcs3"] = st("on");
  const L = build(s).issStatus().list;
  assert.equal(L.find((i) => i.entity === "binary_sensor.ring_rcs1").sub, "Open for 5 min");
  assert.equal(L.find((i) => i.entity === "binary_sensor.ring_rcs3").sub, "Living Room");
});

test("isBattery: the device class or a room list makes one, a skip rule or a skipped platform wins", () => {
  const listed = CFG.bat_rooms[Object.keys(CFG.bat_rooms)[0]][0];
  const plain = build({ ...BASE(), "sensor.x_battery": st("50", { device_class: "battery" }), "sensor.y": st("50") });
  for (const [id, want] of [["sensor.x_battery", true], ["sensor.y", false], [listed, true]]) assert.equal(plain.isBattery(id), want, id);
  const config = { ...CFG, bat_skip: { skip: ["^sensor\\.skipped_battery$", `^${listed.replace(/\./g, "\\.")}$`], skip_platforms: ["mobile_app"] } };
  const states = { ...BASE(), "sensor.skipped_battery": st("5", { device_class: "battery" }), "sensor.phone_battery": st("5", { device_class: "battery" }) };
  const R = createRegistry(config, { states, hass: { entities: { "sensor.phone_battery": { platform: "mobile_app" } } } });
  for (const id of ["sensor.skipped_battery", listed, "sensor.phone_battery"]) assert.equal(R.isBattery(id), false, id);
});

test("issBatteries: one list per states object and hass, a new states object or a new hass is scanned again", () => {
  const states = { ...BASE(), "sensor.x_battery": st("5", { device_class: "battery" }) };
  const hass = { entities: {} };
  const first = build(states, hass).issBatteries();
  assert.equal(first.length, 1);
  assert.equal(build(states, hass).issBatteries(), first);
  const next = { ...states, "sensor.x_battery": st("90", { device_class: "battery" }) };
  assert.equal(build(next, hass).issBatteries().length, 0);
  /* button-card keeps its states proxy across updates and passes a new hass */
  states["sensor.x_battery"] = st("90", { device_class: "battery" });
  assert.equal(build(states, { entities: {} }).issBatteries().length, 0);
});

test("a safety sensor that is missing from the states reads as no report", () => {
  const states = BASE();
  const gone = CFG.safety[0].entity;
  delete states[gone];
  const R = build(states).issStatus();
  assert.equal(R.list.filter((i) => i.kind === "noreport").length, 1);
});

test("issues: one update shares the result, extra rules and hooks are never shared", () => {
  const api = build(BASE());
  assert.equal(api.issues(), api.issues());
  const extra = [["extra", (add) => add({ level: "info", title: "Extra" })]];
  assert.notEqual(api.issues(extra), api.issues());
  assert.ok(api.issues(extra).list.some((i) => i.title === "Extra"));
  assert.ok(!api.issues().list.some((i) => i.title === "Extra"));
  const hooked = build(BASE(), { entities: {} }, { "lock.entrance_door_lock": "locked" });
  assert.notEqual(hooked.issues(), hooked.issues());
});
