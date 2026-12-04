/* Basic tests of energy.js: the values and texts of the Energy page, with and without a meter. */
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { CONFIG, QUIET, build, st } from "./fixtures/pages.mjs";

const require = createRequire(import.meta.url);
const { createEnergy } = require("./energy.js");
const energy = (states) => { const { R, ui } = build(states); return createEnergy(R, ui, CONFIG)(); };

test.before(() => { console.warn = () => {}; });

test("night on the grid: house power is the import, no solar", () => {
  const e = energy(QUIET());
  assert.equal(e.metered, true);
  assert.equal(e.sun, false);
  assert.equal(e.house, 500);
  assert.equal(e.headline("Energy"), "Running on grid power");
  assert.equal(e.legend.solar(), "Asleep");
});

test("sun with export: house is own use plus import, headline names the export", () => {
  const s = QUIET();
  Object.assign(s, { "sensor.pv": st("3000"), "sensor.own": st("1800"), "sensor.imp": st("0"), "sensor.exp": st("1200") });
  const e = energy(s);
  assert.equal(e.house, 1800);
  assert.equal(e.headline("Energy"), "Exporting 1.2 kW to the grid");
  assert.equal(e.legend.export(false), "1.2 kW");
  assert.equal(e.sub, "100 % from solar");
});

test("sun without own use and export: no meter data instead of a fabricated zero export", () => {
  const s = QUIET();
  Object.assign(s, { "sensor.pv": st("3000"), "sensor.own": st("unavailable"), "sensor.imp": st("0"), "sensor.exp": st("unavailable") });
  const e = energy(s);
  assert.equal(e.metered, false);
  assert.equal(e.sub, "No meter data");
});

test("night with the inverter and its own use unavailable stays metered", () => {
  const s = QUIET();
  Object.assign(s, { "sensor.pv": st("unavailable"), "sensor.own": st("unavailable"), "sensor.imp": st("5"), "sensor.exp": st("unavailable") });
  const e = energy(s);
  assert.equal(e.metered, true);
  assert.equal(e.legend.solar(), "Asleep");
});

test("house power never goes below zero", () => {
  const s = QUIET();
  Object.assign(s, { "sensor.own": st("-50"), "sensor.imp": st("-100") });
  assert.equal(energy(s).house, 0);
});

test("an unavailable meter shows No meter data and dashes, never unavailable", () => {
  const s = QUIET();
  Object.assign(s, { "sensor.imp": st("unavailable"), "sensor.exp": st("unavailable") });
  const e = energy(s);
  assert.equal(e.metered, false);
  assert.equal(e.headline("Energy"), "No meter data");
  assert.equal(e.legend.grid(), "–");
  assert.equal(e.sub, "No meter data");
});

test("solar own use falls back to production minus export", () => {
  const s = QUIET();
  Object.assign(s, { "sensor.pv": st("2000"), "sensor.own": st("unavailable"), "sensor.exp": st("500") });
  assert.equal(energy(s).ownW, 1500);
});
