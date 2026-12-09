/* Unit tests of ui.js against fake states and a fake window (no network, no browser): node --test 'scripts/dashboard/js/test_*.mjs' */
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { WORDS } from "./fixtures/words.mjs";

const require = createRequire(import.meta.url);
const { createRegistry } = require("./registry.js");
const { createUi } = require("./ui.js");
const CFG = { ...JSON.parse(readFileSync(new URL("../../../build/registry.json", import.meta.url), "utf8")), words: WORDS };

const st = (state, attributes = {}) => ({ state, attributes });
const NOW = Date.parse("2026-11-29T12:00:00Z");
const quiet = () => ({
  "alarm_control_panel.ring_control_panel": st("disarmed"),
  "lock.entrance_door_lock": st("locked"),
  "sun.sun": st("above_horizon", { elevation: 20, next_rising: "2026-11-30T06:30:00Z", next_setting: "2026-11-29T15:30:00Z" }),
  "group.safety_smoke_detectors": st("off", { entity_id: ["binary_sensor.ass1_smoke_detected"] }),
  "group.safety_water_leak_sensors": st("off", { entity_id: [] }),
  "group.safety_doors_and_windows": st("off", { entity_id: [] }),
  "binary_sensor.ass1_smoke_detected": st("off"),
  "sensor.ass1_last_seen": st("2026-11-29T11:59:00Z"),
});
const fakeWindow = (width = 1280) => {
  const listeners = [];
  return {
    innerWidth: width,
    location: { pathname: "/lovelace/overview" },
    Origami: {},
    document: { addEventListener: (name, fn) => listeners.push([name, fn]), querySelectorAll: () => [] },
    addEventListener: () => {},
    listeners,
  };
};
const build = (states, width) => {
  const win = fakeWindow(width);
  const R = createRegistry(CFG, { states, hass: { entities: {} }, hooks: { now: () => NOW } });
  return { ui: createUi(R, CFG, { win }), R, win };
};
test.before(() => { console.warn = () => {}; });

const alarmed = () => ({ ...quiet(), "alarm_control_panel.ring_control_panel": st("triggered") });

test("row: a bad tone paints the icon red, a warn tone turns a green icon orange, the value takes the tone", () => {
  const { ui } = build(quiet());
  const bad = ui.row("mdi:x", "--green-color", "Alarm", "Triggered", "bad", true);
  assert.match(bad, /color:var\(--red-color\);flex:none/);
  assert.ok(!bad.includes("border-top"));
  const warn = ui.row("mdi:x", "--green-color", "Smoke", "No report", "warn", false);
  assert.match(warn, /color:var\(--orange-color\);flex:none/);
  assert.match(warn, /color:var\(--amber-text\)/);
  assert.ok(warn.includes("border-top:1px solid var(--divider-color)"));
  assert.match(ui.row("mdi:x", "--teal-color", "A", "B", "ok", true), /color:var\(--teal-color\)/);
});

test("room: comfort dot by temperature and humidity, outdoor stays neutral", () => {
  const states = { ...quiet(), "binary_sensor.r": st("off", { summary: "All clear" }), t: st("27.8"), h: st("45"), "switch.a": st("on"), "switch.b": st("off") };
  const { ui } = build(states);
  const warm = ui.room({ st: "binary_sensor.r", t: "t", h: "h", lights: ["switch.a", "switch.b"] });
  assert.equal(warm.dot, "var(--dot-warm)");
  assert.equal(warm.text, "45 % humidity");
  assert.deepEqual([warm.lit, warm.nl, warm.t], [true, 1, 27.8]);
  assert.equal(ui.room({ st: "binary_sensor.r", t: "t", h: "h", outdoor: true }).dot, "var(--dot-neutral)");
  assert.equal(ui.room({ st: "binary_sensor.r" }).text, "All clear");
});

test("room: the all-clear text comes from the config words", () => {
  const states = { ...quiet(), "binary_sensor.r": st("off") };
  const cfg = { ...CFG, words: { ...WORDS, all_clear: "Quiet" } };
  const R = createRegistry(cfg, { states, hass: { entities: {} }, hooks: { now: () => NOW } });
  const ui = createUi(R, cfg, { win: fakeWindow() });
  assert.equal(ui.room({ st: "binary_sensor.r" }).text, "Quiet");
  const quietSummary = { ...quiet(), "binary_sensor.r": st("off", { summary: "Quiet" }) };
  assert.equal(createUi(createRegistry(cfg, { states: quietSummary, hass: { entities: {} }, hooks: { now: () => NOW } }), cfg, { win: fakeWindow() })
    .room({ st: "binary_sensor.r" }).text, "Quiet");
});

test("room: the worst problem wins and a page rule sets its tone", () => {
  const states = { ...quiet(), "binary_sensor.r": st("on", { summary: "Smoke detected" }), "sensor.w": st("Error") };
  const { ui } = build(states);
  const r = ui.room({ st: "binary_sensor.r", attn: [{ entity: "sensor.w", rules: [{ states: ["Error"], text: "Washer error", tone: "warn" }] }] });
  assert.deepEqual([r.tone, r.text, r.dot], ["bad", "Smoke detected", "var(--red-color)"]);
});

test("pill: a quiet house shows the daylight pill, closed popup not rendered", () => {
  const { ui } = build(quiet());
  const html = ui.pill(null);
  assert.match(html, /Daylight 9 h 00 min/);
  assert.ok(!html.includes("data-pop"));
});

test("pill: an alert shows its title, the count, a closed popup with every row", () => {
  const { ui } = build(alarmed());
  const html = ui.pill(null);
  assert.ok(html.includes(WORDS.alarm_title));
  assert.ok(html.includes('data-pop-wrap="1"') && html.includes('data-sev="band"'));
  assert.match(html, /data-pop="1" style="display:none/);
  assert.equal((html.match(/<div onpointerup="const p = this\.parentNode/g) || []).length, 1);
  assert.ok(!html.includes("onclick"), "button-card eats the synthesized click on touch, so only pointer events work");
});

test("pill: the popup opens again after a re-render while it is open", () => {
  const { ui, win } = build(alarmed());
  ui.pill(null);
  win.Origami.pill.open = win.location.pathname;
  assert.match(ui.pill(null), /data-pop="1" style="display:block/);
});

test("pill: one listener set per page however often the pill renders", () => {
  const { ui, win } = build(alarmed());
  ui.pill(null); ui.pill(null); ui.pill(null);
  assert.equal(win.listeners.filter(([name]) => name === "pointerup").length, 1);
  assert.equal(win.listeners.filter(([name]) => name === "keydown").length, 1);
});

test("pill: the washer leads when nothing is critical, a critical alert still wins", () => {
  const calm = { ...quiet(), "binary_sensor.washing_machine_active": st("on"), "switch.presence_simulation": st("on") };
  const html = build(calm).ui.pill(null);
  assert.ok(html.indexOf(WORDS.washer_title) > -1 && html.indexOf(WORDS.washer_title) < html.indexOf(WORDS.presence_title));
  assert.ok(html.slice(0, html.indexOf('data-pop="1"')).includes(WORDS.washer_title), "the pill itself shows the washer");
  const hot = build({ ...calm, ...alarmed() }).ui.pill(null);
  assert.ok(hot.slice(0, hot.indexOf('data-pop="1"')).includes(WORDS.alarm_title));
});

test("popup: the presence row switches off with homeassistant.turn_off and has no chevron", () => {
  const html = build({ ...quiet(), "switch.presence_simulation": st("on"), ...alarmed() }).ui.pill(null);
  const rows = html.split('<div onpointerup="const p = this.parentNode').slice(1);
  const presence = rows.find((r) => r.includes(WORDS.presence_title));
  assert.match(presence, /callService\('homeassistant', 'turn_off', \{entity_id: 'switch\.presence_simulation'\}\)/);
  assert.ok(!presence.includes("chevron-right"));
  assert.ok(rows.find((r) => r.includes(WORDS.alarm_title)).includes("chevron-right"));
});

test("pill: a failing registry shows the unavailable pill instead of an all clear", () => {
  const broken = createRegistry(CFG, { states: null, hass: { entities: {} } });
  const html = createUi(broken, CFG, { win: fakeWindow() }).pill(null);
  assert.ok(html.includes(WORDS.unavailable));
  assert.ok(!html.includes("Daylight"));
});

test("band: plain text without a critical event, a band with one", () => {
  const card = { getBoundingClientRect: () => ({ width: 600 }), tagName: "DIV" };
  const calm = build(quiet());
  assert.equal(calm.ui.bandSmall(card, "Hello"), "Hello");
  assert.equal(calm.ui.bandHead(card, "All quiet"), "All quiet");
  const hot = build(alarmed());
  assert.match(hot.ui.bandHead(card, "Alarm triggered"), /color:var\(--band-text\)/);
  assert.match(hot.ui.bandSmall(card, "Hello"), /data-band="1"/);
  const phone = build(alarmed(), 390);
  assert.match(phone.ui.bandSmall(card, "Hello"), /width:600px/);
});

test("houseTable: a quiet house reads clear, an open alarm shows Triggered", () => {
  const { ui } = build(quiet());
  const html = ui.houseTable();
  assert.match(html, /Disarmed/);
  assert.match(html, /Locked/);
  assert.match(html, /All OK/);
  assert.ok(!html.includes("Triggered"));
  const alarm = build(alarmed()).ui.houseTable();
  assert.match(alarm, /Triggered/);
});
