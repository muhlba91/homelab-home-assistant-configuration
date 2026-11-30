/* Unit tests of boot.js against a fake window and hass (no network, no browser): node --test 'scripts/dashboard/js/test_*.mjs' */
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { origamiBoot } = require("./boot.js");

const createRegistry = (config, env) => ({ config, env });
const setup = ({ live, fail = false, stored = null, path = "/tech-hub/overview", broken = false } = {}) => {
  const calls = [];
  const store = new Map(stored === null ? [] : [["origami_reload", stored]]);
  const listeners = [];
  const win = {
    document: { visibilityState: "visible", addEventListener: (name, fn) => listeners.push([name, fn]) },
    listeners,
    location: { pathname: path, reloads: 0, reload() { this.reloads += 1; } },
    sessionStorage: broken
      ? { getItem() { throw new Error("blocked"); }, setItem() { throw new Error("blocked"); } }
      : { getItem: (key) => store.get(key) ?? null, setItem: (key, value) => store.set(key, value) },
  };
  const hass = {
    callWS: (message) => {
      calls.push(message);
      return fail ? Promise.reject(new Error("unknown_command")) : Promise.resolve(live === undefined ? {} : { origami_version: live });
    },
  };
  return { win, hass, calls, store };
};
const settle = () => new Promise((resolve) => setTimeout(resolve, 0));
const createUi = (R) => ({ ui: true, R });
const createRoomPage = () => (id) => ({ id });
const createEnergy = () => () => ({ energy: true });
const createAttention = () => () => ({ attention: true });
const createTech = () => () => ({ tech: true });
const boot = (t, version = "1+a") => origamiBoot(version, { low: 15 }, { createRegistry, createUi, createRoomPage, createEnergy, createAttention, createTech, hass: t.hass, win: t.win });

test("publishes the version, the config and a registry factory", () => {
  const t = setup({ live: "1+a" });
  assert.equal(boot(t), "1+a");
  assert.equal(t.win.Origami.version, "1+a");
  assert.deepEqual(t.win.Origami.config, { low: 15 });
  const registry = t.win.Origami.registry({ s: 1 }, { h: 2 });
  assert.deepEqual(registry, { config: { low: 15 }, env: { states: { s: 1 }, hass: { h: 2 } } });
});

test("view merges the registry api with the ui helpers", () => {
  const t = setup({ live: "1+a" });
  boot(t);
  const view = t.win.Origami.view({ s: 1 }, { h: 2 });
  assert.equal(view.ui.ui, true);
  assert.deepEqual(view.config, { low: 15 });
  assert.deepEqual(view.R.config, { low: 15 });
  assert.deepEqual(view.page("office"), { id: "office" });
  assert.deepEqual(view.energy(), { energy: true });
  assert.deepEqual(view.attention(), { attention: true });
  assert.deepEqual(view.tech(), { tech: true });
});

test("asks the server once per page load, not once per field", async () => {
  const t = setup({ live: "1+a" });
  boot(t); boot(t); boot(t);
  await settle();
  assert.equal(t.calls.length, 1);
  assert.deepEqual(t.calls[0], { type: "lovelace/config", url_path: "tech-hub", force: true });
});

test("the default dashboard is asked with a null url path", async () => {
  const t = setup({ live: "1+a", path: "/lovelace/attention" });
  boot(t);
  await settle();
  assert.equal(t.calls[0].url_path, null);
});

test("same version: no reload", async () => {
  const t = setup({ live: "1+a" });
  boot(t);
  await settle();
  assert.equal(t.win.location.reloads, 0);
});

test("newer live version: reloads once and remembers it", async () => {
  const t = setup({ live: "1+b" });
  boot(t);
  await settle();
  assert.equal(t.win.location.reloads, 1);
  assert.equal(t.store.get("origami_reload"), "1+b");
});

test("a page that stays stale after its reload does not loop", async () => {
  const t = setup({ live: "1+b", stored: "1+b" });
  boot(t);
  await settle();
  assert.equal(t.win.location.reloads, 0);
});

test("a later live version reloads again", async () => {
  const t = setup({ live: "1+c", stored: "1+b" });
  boot(t);
  await settle();
  assert.equal(t.win.location.reloads, 1);
});

test("a failed call never reloads", async () => {
  const t = setup({ fail: true });
  boot(t);
  await settle();
  assert.equal(t.win.location.reloads, 0);
});

test("a config without the version key never reloads", async () => {
  const t = setup({});
  boot(t);
  await settle();
  assert.equal(t.win.location.reloads, 0);
});

test("blocked session storage never reloads", async () => {
  const t = setup({ live: "1+b", broken: true });
  boot(t);
  await settle();
  assert.equal(t.win.location.reloads, 0);
});

test("without hass the boot still publishes and does not throw", () => {
  const t = setup({ live: "1+b" });
  assert.equal(origamiBoot("1+a", {}, { createRegistry, createUi, createRoomPage, createEnergy, createAttention, createTech, win: t.win }), "1+a");
  assert.equal(t.calls.length, 0);
});

test("a new version in the same page replaces the published one and checks again", async () => {
  const t = setup({ live: "1+b" });
  boot(t, "1+a");
  await settle();
  boot(t, "1+b");
  await settle();
  assert.equal(t.win.Origami.version, "1+b");
  assert.equal(t.calls.length, 2);
});

test("a hidden page does not ask", async () => {
  const t = setup({ live: "1+a" });
  boot(t);
  await settle();
  t.win.document.visibilityState = "hidden";
  const [, onVisible] = t.win.listeners.find(([name]) => name === "visibilitychange");
  const realNow = Date.now;
  Date.now = () => realNow() + 11 * 60000;
  try {
    onVisible();
    await settle();
  } finally {
    Date.now = realNow;
  }
  assert.equal(t.calls.length, 1);
});
