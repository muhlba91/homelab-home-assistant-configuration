/* Shared fixtures for the page helper tests: a small config with one room of every interesting kind and fake states. */
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { WORDS } from "./words.mjs";

const require = createRequire(import.meta.url);
const { createRegistry } = require("../registry.js");
const { createUi } = require("../ui.js");
const BASE = JSON.parse(readFileSync(new URL("../../../../build/registry.json", import.meta.url), "utf8"));

export const NOW = Date.parse("2026-11-29T12:00:00Z");
export const st = (state, attributes = {}) => ({ state, attributes });

export const CONFIG = {
  ...BASE,
  words: WORDS,
  weather: "weather.home",
  house: { outside_temperature: "sensor.out_a", grid_import_power: "sensor.imp", grid_export_power: "sensor.exp" },
  outdoor: [{ name: "South", temperature: "sensor.out_a", humidity: "sensor.out_h", color: "blue" }, { name: "North", temperature: "sensor.out_b", humidity: "sensor.out_h2", color: "green" }],
  energy: {
    solar_power: "sensor.pv", own_use_power: "sensor.own", produced_today: "sensor.t_prod", own_use_today: "sensor.t_own", exported_today: "sensor.t_exp", imported_today: "sensor.t_imp",
    devices: [{ name: "Lab", entity: "sensor.dev_a", icon: "mdi:lan", color: "blue" }, { name: "Desk", entity: "sensor.dev_b", icon: "mdi:monitor", color: "teal" }],
  },
  tech: {
    power: "sensor.hub_power", ups_load: "sensor.ups_load", backup_max_hours: 48, row_cap: 8, entry_bad: ["setup_retry"], entry_names: { shelly: "Shelly" },
    adguard: { protection: "switch.ag", filtering: "switch.ag_f", queries: "sensor.ag_q", blocked: "sensor.ag_b", ratio: "sensor.ag_r", speed: "sensor.ag_s" },
    backup: { state: "sensor.bk_state", last: "sensor.bk_last", next: "sensor.bk_next", attempted: "sensor.bk_att", size: "sensor.bk_size", automation: "automation.bk" },
    zwave: [{ name: "Office smoke", status: "sensor.node_status", last: "sensor.ass1_last_seen", entity: "binary_sensor.ass1_smoke_detected" }],
  },
  backend: { unavailable: "sensor.dashboard_unavailable_devices", updates: "sensor.dashboard_updates", missing: "sensor.dashboard_missing_entities" },
  rooms: [
    {
      id: "office", name: "Office", icon: "mdi:desk", color: "orange", safety: "binary_sensor.office_safety",
      climate: { temperature: "sensor.o_t", humidity: "sensor.o_h" }, ac: { entity: "climate.office", inside: "sensor.o_in" },
      lights: [{ name: "Light", entity: "switch.l1" }, { name: "Spot", entity: "switch.l2" }],
      shutters: [{ name: "Shutter", entity: "cover.c1" }],
      devices: [
        { kind: "printer", name: "Printer", status: "sensor.p_st", status_alt: "sensor.p_st2", toner: "sensor.p_toner", drum: "sensor.p_drum", prefix: "binary_sensor.p_", icon: "mdi:printer", color: "indigo", bins: [{ suffix: "jam", text: "paper jam" }] },
        { kind: "vacuum", name: "Robot", entity: "vacuum.r", battery: "sensor.r_bat", icon: "mdi:robot", color: "teal", consumables: [{ entity: "sensor.r_brush", text: "replace brush" }] },
        { kind: "washer", name: "Washer", entity: "sensor.w", active: "binary_sensor.w_on", end: "sensor.w_end", temperature: "sensor.w_t", spin: "sensor.w_s", course: "sensor.w_c", pre_wash: "binary_sensor.w_p", intensive: "binary_sensor.w_i", error: "binary_sensor.w_e", message: "sensor.w_m", icon: "mdi:washing-machine", color: "teal" },
      ],
      plugs: [{ name: "Tech", entity: "switch.pl", power: "sensor.pl_w", fault_prefix: "binary_sensor.pl", toggle: false, icon: "mdi:lan", color: "blue" }],
      status: [{ kind: "smoke", name: "Smoke", entity: "binary_sensor.ass1_smoke_detected" }, { kind: "summary", name: "Safety", entity: "binary_sensor.office_safety" }],
    },
  ],
};
CONFIG.bat_rooms = { Office: ["sensor.ass1_battery", "binary_sensor.office_batt_flag"] };
CONFIG.due_s = 86400;
CONFIG.silent_h = 48;

/* every safety sensor of the config reports quietly a minute ago: a sensor that is missing from the states reads as no report */
const quiet = (states) => {
  for (const item of CONFIG.safety) {
    states[item.entity] = st("off");
    if (item.last) states[item.last] = st("2026-11-29T11:59:00Z");
  }
  return states;
};

export const QUIET = () => quiet({
  "alarm_control_panel.ring_control_panel": st("disarmed"), "lock.entrance_door_lock": st("locked"),
  "sun.sun": st("above_horizon", { elevation: 20, next_rising: "2026-11-30T06:30:00Z", next_setting: "2026-11-29T15:30:00Z" }),
  "group.safety_smoke_detectors": st("off", { entity_id: ["binary_sensor.ass1_smoke_detected"] }), "group.safety_water_leak_sensors": st("off", { entity_id: [] }),
  "group.safety_doors_and_windows": st("off", { entity_id: [] }),
  "binary_sensor.ass1_smoke_detected": st("off"), "sensor.ass1_last_seen": st("2026-11-29T11:59:00Z"), "sensor.ass1_battery": st("80", { device_class: "battery" }),
  "binary_sensor.office_batt_flag": st("off", { device_class: "battery" }), "binary_sensor.office_safety": st("off", { summary: "All clear" }),
  "sensor.o_t": st("21.5"), "sensor.o_h": st("45"), "climate.office": st("heat", { hvac_action: "idle", temperature: 22 }), "sensor.o_in": st("21.0"),
  "switch.l1": st("off"), "switch.l2": st("off"), "cover.c1": st("closed", { current_position: 0 }),
  "sensor.out_a": st("3.4"), "sensor.p_st": st("idle"), "sensor.p_toner": st("80"), "sensor.p_drum": st("90"), "binary_sensor.p_jam": st("off"),
  "vacuum.r": st("docked"), "sensor.r_bat": st("90"), "sensor.r_brush": st("500000", { unit_of_measurement: "s" }),
  "sensor.w": st("Off"), "binary_sensor.w_on": st("off"), "binary_sensor.w_e": st("off"), "sensor.w_m": st("OK"),
  "switch.pl": st("off"), "sensor.pl_w": st("0"),
  "sensor.imp": st("500"), "sensor.exp": st("0"), "sensor.pv": st("0"), "sensor.own": st("0"),
  "sensor.t_prod": st("10"), "sensor.t_own": st("6"), "sensor.t_exp": st("2"), "sensor.t_imp": st("4"),
  "sensor.dev_a": st("30"), "sensor.dev_b": st("120"),
});

export const fakeWindow = (width = 1280) => ({
  innerWidth: width, location: { pathname: "/lovelace/office" }, Origami: {}, ResizeObserver: class { observe() {} disconnect() {} },
  document: { addEventListener: () => {}, querySelectorAll: () => [] }, addEventListener: () => {},
  requestAnimationFrame: (fn) => fn(), cancelAnimationFrame: () => {}, setTimeout: () => 0,
});

export const build = (states, { width = 1280, hass = { entities: {}, callWS: () => Promise.resolve([]) }, config = CONFIG } = {}) => {
  const win = fakeWindow(width);
  const R = createRegistry(config, { states, hass, hooks: { now: () => NOW } });
  const ui = createUi(R, config, { win });
  return { R, ui, win, hass };
};
