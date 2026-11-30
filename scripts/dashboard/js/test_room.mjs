/* Basic tests of room.js: the texts and states of a room page, the success and the error paths. */
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { CONFIG, QUIET, build, st } from "./fixtures/pages.mjs";

const require = createRequire(import.meta.url);
const { createRoomPage } = require("./room.js");
const office = (states) => { const { R, ui, win } = build(states); return createRoomPage(R, ui, CONFIG, win)("office"); };

test.before(() => { console.warn = () => {}; });

test("headline: a quiet room summarizes lights, A/C and shutter", () => {
  assert.equal(office(QUIET()).headline("All quiet"), "Lights off, A/C on, heat, shutter closed");
});

test("headline: lights on and a half-open shutter change the words", () => {
  const s = QUIET();
  s["switch.l1"] = st("on");
  s["cover.c1"] = st("open", { current_position: 40 });
  assert.equal(office(s).headline("x"), "1 of 2 lights on, A/C on, heat, shutter at 40 %");
});

test("headline: an alert of this room wins over the summary", () => {
  const s = QUIET();
  s["alarm_control_panel.ring_control_panel"] = st("triggered");
  assert.match(office(s).headline("x"), /Alarm triggered/);
});

test("comfort: cold, warm and humid readings, unknown ones do not throw and stay ok", () => {
  const read = (t, h) => { const s = QUIET(); s["sensor.o_t"] = st(t); s["sensor.o_h"] = st(h); return office(s).comfort; };
  for (const [t, h, want] of [["21", "45", "ok"], ["15", "45", "cold"], ["28", "45", "warm"], ["21", "80", "humid"], ["unavailable", "unknown", "ok"]]) {
    assert.equal(read(t, h), want, `${t} ${h}`);
  }
});

test("outside: first sensor, then the weather entity, then nothing", () => {
  assert.equal(office(QUIET()).outside(), "3.4");
  const s = QUIET();
  delete s["sensor.out_a"];
  s["weather.home"] = st("sunny", { temperature: 7 });
  assert.equal(office(s).outside(), "7.0");
  delete s["weather.home"];
  assert.equal(office(s).outside(), null);
});

test("plugFault names the first active fault", () => {
  const s = QUIET();
  s["binary_sensor.pl_overvoltage"] = st("on");
  const p = office(s);
  assert.equal(p.plugFault(CONFIG.rooms[0].plugs[0]), "overvoltage");
  assert.equal(office(QUIET()).plugFault(CONFIG.rooms[0].plugs[0]), null);
});

test("printer: an issue wins, a low drum is flagged, an unavailable status reads Offline", () => {
  const s = QUIET();
  s["binary_sensor.p_jam"] = st("on");
  assert.equal(office(s).printer().issue().text, "paper jam");
  const d = QUIET();
  d["sensor.p_drum"] = st("10");
  assert.equal(office(d).printer().drumLow(), true);
  const o = QUIET();
  o["sensor.p_st"] = st("unavailable"); o["sensor.p_st2"] = st("unavailable");
  assert.equal(office(o).printer().status(), "Offline");
});

test("vacuumDue: a consumable with little time left is due, plenty is not", () => {
  assert.equal(office(QUIET()).vacuumDue(), null);
  const s = QUIET();
  s["sensor.r_brush"] = st("3600", { unit_of_measurement: "s" });
  assert.equal(office(s).vacuumDue().text, "replace brush");
});

test("washer: idle, running with end time and chips, error with its message", () => {
  assert.equal(office(QUIET()).washer().line, "Off");
  const run = QUIET();
  Object.assign(run, { "sensor.w": st("Washing"), "binary_sensor.w_on": st("on"), "sensor.w_end": st("2026-11-29T13:00:00Z"), "sensor.w_t": st("40"), "sensor.w_s": st("1200"), "sensor.w_c": st("Cotton") });
  const w = office(run).washer();
  assert.equal(w.wrun, true);
  assert.equal(w.tmp, "40 °C");
  assert.equal(w.spin, "1200 rpm");
  assert.match(w.line, /Washing · done /);
  const bad = QUIET();
  Object.assign(bad, { "binary_sensor.w_e": st("on"), "sensor.w_m": st("Door open") });
  const e = office(bad).washer();
  assert.deepEqual([e.werr, e.line], [true, "Door open"]);
});

test("statusRows: sensor rows, then the batteries of the room; a low battery is counted", () => {
  const html = office(QUIET()).statusRows();
  assert.match(html, /Smoke/);
  assert.match(html, /Clear/);
  assert.match(html, /All OK \(2\)/);
  const s = QUIET();
  s["sensor.ass1_battery"] = st("5", { device_class: "battery" });
  s["binary_sensor.office_batt_flag"] = st("on", { device_class: "battery" });
  assert.match(office(s).statusRows(), /2 low/);
});

test("statusRows: a silent smoke detector reads No report instead of Clear", () => {
  const s = QUIET();
  s["sensor.ass1_last_seen"] = st("2026-11-20T10:00:00Z");
  assert.match(office(s).statusRows(), /No report/);
});

test("statusRows: a skipped low battery is not counted", () => {
  const config = { ...CONFIG, bat_skip: { skip: ["^sensor\\.ass1_battery$"], skip_platforms: [] } };
  const s = QUIET();
  s["sensor.ass1_battery"] = st("5", { device_class: "battery" });
  const { R, ui, win } = build(s, { config });
  assert.match(createRoomPage(R, ui, config, win)("office").statusRows(), /All OK \(1\)/);
});

test("statusRows: a configured battery without a device class still counts as low", () => {
  const s = QUIET();
  s["sensor.ass1_battery"] = st("5");
  assert.match(office(s).statusRows(), /1 low/);
});

test("rows: vacuum, printer and plug show their state, a due or issue turns amber", () => {
  const entity = CONFIG.rooms[0].plugs[0].entity;
  const row = (name, patch) => office({ ...QUIET(), ...patch })[name](entity);
  const amber = /color:var\(--amber-text\)/;
  assert.match(row("vacuumRow", {}), />Docked</);
  assert.match(row("vacuumRow", { "sensor.r_bat": st("12") }), /Docked · 12 %/);
  const due = row("vacuumRow", { "sensor.r_brush": st("3600", { unit_of_measurement: "s" }) });
  assert.match(due, />Replace brush</);
  assert.match(due, amber);
  assert.match(row("vacuumRow", { "vacuum.r": st("cleaning"), "sensor.r_bat": st("12") }), />Cleaning</);
  assert.match(row("printerRow", {}), /Ready · toner 80 %/);
  const jam = row("printerRow", { "binary_sensor.p_jam": st("on") });
  assert.match(jam, />Paper jam</);
  assert.match(jam, amber);
  assert.match(row("printerRow", { "sensor.p_drum": st("10") }), />Drum 10 %</);
  assert.match(row("plugRow", {}), />Off</);
  assert.match(row("plugRow", { "switch.pl": st("on"), "sensor.pl_w": st("7.25") }), />7\.3 W</);
  const fault = row("plugRow", { "switch.pl": st("on"), "sensor.pl_w": st("120"), "binary_sensor.pl_overheating": st("on") });
  assert.match(fault, />Overheating</);
  assert.match(fault, amber);
});
