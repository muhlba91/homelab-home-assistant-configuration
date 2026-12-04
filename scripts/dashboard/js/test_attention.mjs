/* Basic tests of attention.js: the lists appear only with rows, the headline counts the items. */
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { CONFIG, QUIET, build, st } from "./fixtures/pages.mjs";

const require = createRequire(import.meta.url);
const { createAttention } = require("./attention.js");
const attention = (states) => { const { R, ui } = build(states); return createAttention(R, ui, CONFIG)(); };

test.before(() => { console.warn = () => {}; });

test("a quiet house: nothing needs attention and the empty state is drawn", () => {
  const a = attention(QUIET());
  assert.equal(a.items.length, 0);
  assert.equal(a.headline(), "Nothing needs attention");
  assert.match(a.lists(), /Everything is in order/);
});

test("one low battery: the headline names it and its list is drawn", () => {
  const s = QUIET();
  s["sensor.ass1_battery"] = st("5", { device_class: "battery" });
  const a = attention(s);
  assert.equal(a.items.length, 1);
  assert.match(a.headline(), /battery is low/);
  assert.match(a.lists(), /Low batteries/);
  assert.doesNotMatch(a.lists(), /Everything is in order/);
});

test("a silent safety sensor is listed and counted with the other items", () => {
  const s = QUIET();
  s["sensor.ass1_last_seen"] = st("2026-11-20T10:00:00Z");
  s["sensor.ass1_battery"] = st("5", { device_class: "battery" });
  const a = attention(s);
  assert.equal(a.items.length, 2);
  assert.equal(a.headline(), "2 things need attention");
  assert.match(a.lists(), /Safety sensors not reporting/);
});

test("a failing registry rule is listed and the page never claims an all-clear", () => {
  const { R, ui } = build(QUIET());
  const boom = [["boom", () => { throw new Error("rule broke"); }]];
  const a = createAttention({ ...R, issStatus: () => R.issStatus(boom) }, ui, CONFIG)();
  assert.match(a.lists(), /Maintenance/);
  assert.doesNotMatch(a.lists(), /Everything is in order/);
});

test("while a critical event is active the lists carry one calm line and the headline is the event", () => {
  const s = QUIET();
  s["alarm_control_panel.ring_control_panel"] = st("triggered");
  const a = attention(s);
  assert.match(a.lists(), /live alerts top right/);
  assert.match(a.headline(), /Alarm triggered/);
});

test("a failing registry shows the unavailable row and never an all clear", () => {
  const { R, ui } = build(null);
  const a = createAttention(R, ui, CONFIG)();
  assert.match(a.lists(), /Status unavailable/);
  assert.doesNotMatch(a.lists(), /Everything is in order/);
});
