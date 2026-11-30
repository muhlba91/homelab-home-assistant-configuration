/* Basic tests of tech.js: system cards, lists and the integration error call, success and failure. */
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { CONFIG, QUIET, build, st } from "./fixtures/pages.mjs";

const require = createRequire(import.meta.url);
const { createTech } = require("./tech.js");

const TECH = () => ({
  ...QUIET(),
  "sensor.hub_power": st("120"), "sensor.ups_load": st("20"), "sensor.tech_hub_ups_status_data": st("OL"), "sensor.tech_hub_ups_status": st("Online"),
  "sensor.tech_hub_ups_battery_charge": st("100"), "sensor.tech_hub_low_battery_setpoint": st("10"), "sensor.tech_hub_battery_runtime": st("1800"),
  "switch.ag": st("on"), "switch.ag_f": st("on"), "sensor.ag_q": st("1500"), "sensor.ag_b": st("300"), "sensor.ag_r": st("20"), "sensor.ag_s": st("5"),
  "sensor.bk_last": st("2026-11-29T06:00:00Z"), "sensor.bk_next": st("2026-11-30T06:00:00Z"), "sensor.bk_att": st("2026-11-29T06:00:00Z"), "sensor.bk_size": st("400", { unit_of_measurement: "MB" }),
  "sensor.bk_state": st("idle"), "automation.bk": st("on", { last_triggered: "2026-11-29T06:00:00Z" }),
  "sensor.node_status": st("alive"),
  "sensor.dashboard_unavailable_devices": st("0", { devices: [] }), "sensor.dashboard_updates": st("0", { updates: [] }), "sensor.dashboard_missing_entities": st("0", { entities: [] }),
});
const run = (states, entries = []) => {
  const calls = [];
  const hass = { entities: {}, callWS: (message) => { calls.push(message); return entries instanceof Error ? Promise.reject(entries) : Promise.resolve(entries); } };
  const { R, ui, win } = build(states, { hass });
  const card = { requestUpdate() { this.updated = (this.updated || 0) + 1; } };
  const tech = createTech(R, ui, CONFIG, win, hass);
  return { tech, card, calls, win };
};
const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

test.before(() => { console.warn = () => {}; });

test("a healthy hub: no problem cards, all systems OK", () => {
  const { tech, card } = run(TECH());
  const t = tech(card);
  assert.equal(t.probs.length, 0);
  assert.equal(t.headline(), "All systems OK");
  assert.equal(t.cards.ups.warn, false);
  assert.equal(t.cards.backup.status.startsWith("Last backup"), true);
});

test("protection off and a missing backup warn and are counted", () => {
  const s = TECH();
  s["switch.ag"] = st("off"); delete s["sensor.bk_last"];
  const t = run(s).tech();
  assert.equal(t.cards.adguard.warn, true);
  assert.equal(t.cards.backup.warn, true);
  assert.equal(t.headline(), "2 systems need attention");
});

test("the UPS on battery warns, low battery is critical", () => {
  const s = TECH();
  Object.assign(s, { "sensor.tech_hub_ups_status_data": st("OB DISCHRG"), "sensor.tech_hub_ups_battery_charge": st("5") });
  const t = run(s).tech();
  assert.equal(t.cards.ups.warn, true);
  assert.equal(t.cards.ups.crit, true);
});

test("a dead Z-Wave node is a problem with its reason", () => {
  const s = TECH();
  s["sensor.node_status"] = st("dead");
  const t = run(s).tech();
  assert.equal(t.cards.zwave.warn, true);
  assert.match(t.cards.zwave.status, /Office smoke · Dead/);
});

test("the lists come from the backend sensors, and an empty page draws nothing", () => {
  assert.equal(run(TECH()).tech().lists(), "");
  const s = TECH();
  s["sensor.dashboard_unavailable_devices"] = st("1", { devices: [{ name: "Camera", entities: 3, since: "2026-11-29T10:00:00Z" }] });
  s["sensor.dashboard_updates"] = st("1", { updates: [{ name: "Core", latest: "2026.12" }] });
  s["sensor.dashboard_missing_entities"] = st("1", { entities: ["sensor.gone"] });
  const html = run(s).tech().lists();
  assert.match(html, /Camera/);
  assert.match(html, /\(3\)/);
  assert.match(html, /2026\.12/);
  assert.match(html, /sensor\.gone/);
});

test("a missing entity is listed as one that does not exist", () => {
  const s = TECH();
  s["sensor.dashboard_missing_entities"] = st("1", { entities: ["sensor.gone"] });
  const html = run(s).tech().lists();
  assert.match(html, /Missing entities/);
  assert.match(html, /Does not exist/);
});

test("low batteries come from the alert registry, are listed and are one problem", () => {
  const s = TECH();
  s["sensor.ass1_battery"] = st("5", { device_class: "battery" });
  assert.match(run(s).tech().lists(), /Low batteries/);
  assert.equal(run(s).tech().probs.length, 1);
});

test("the config entries are read once and failing ones become a list and a problem", async () => {
  const entries = [{ domain: "shelly", title: "plug", state: "setup_retry", entry_id: "a" }, { domain: "mqtt", title: "broker", state: "loaded", entry_id: "b" }];
  const { tech, card, calls } = run(TECH(), entries);
  tech(card);
  tech(card);
  await settle();
  assert.equal(calls.length, 1);
  assert.deepEqual(calls[0], { type: "config_entries/get" });
  assert.equal(card.updated, 1);
  const t = tech(card);
  assert.match(t.lists(), /Shelly/);
  assert.match(t.lists(), /Retrying/);
  assert.equal(t.probs.length, 1);
});

test("a failing config entries call neither throws nor retries at once", async () => {
  const { tech, card, calls } = run(TECH(), new Error("unauthorized"));
  tech(card);
  await settle();
  tech(card);
  await settle();
  assert.equal(calls.length, 1);
  assert.equal(tech(card).probs.length, 0);
});
