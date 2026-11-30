# Dashboard JS

`registry.js` is the alert registry: it decides what needs attention and how it is worded. `ui.js` has the shared rows, wells, pill and band, `room.js`, `energy.js`, `attention.js` and `tech.js` the texts of one page each, and `boot.js` publishes them as `window.Origami` and reloads a stale page. `fixtures/hooks.js` holds the test overrides that only the Node tests use.

`window.Origami.view(states, hass)` is built once per pair of `states` and `hass` objects, so the card fields of one update share one registry and one set of helpers. Cards call the texts they show as named helpers (`P.vacuumRow()`, `ui.houseTable()`), the Python builders hold no markup logic.

## Embedding

The files are classic scripts without module syntax, so the generator embeds them verbatim: it only strips trailing whitespace from each line, and line comments are kept. The embedded text must not contain the closing triple bracket of a button-card template; the generator refuses it.

- `scripts/dashboard/boot.py` puts the sources listed in `SOURCES` into the `boot` variable of the `origami_boot` button-card template, then calls `origamiBoot(version, config, {createRegistry, createUi, createRoomPage, createEnergy, createAttention, createTech, hass, win})`. The variable has `force_eval: true`, so button-card runs it on every render of a card before its fields. A field then takes the helpers it names: `const {S, ok} = window.Origami.view(states, hass);` (`view_field` and `VIEW_NAMES` in `boot.py`).
- The config object is the `registry:` section of `config.yaml` plus the thresholds, the attention path, the empty phrase, the comfort and device limits, `weather`, `house`, `outdoor`, `rooms`, `energy`, `tech`, the backend sensor IDs and `words.json`.
- No generated output contains hooks. `fixtures/hooks.js` holds the test overrides that only the Node tests load (`test_registry.mjs`: `createTestHooks`, `forceSafety`); `SOURCES` does not list it, and the output validator refuses its names (`createTestHooks`, `forceSafety`, `'__now'`, `'__bat'`).
- Node loads the same files with `require`. The local `package.json` pins this folder to CommonJS because the root `package.json` is `"type": "module"`. `mise run lint:js` (which runs `yarn lint`) checks them with ESLint (`eslint.config.mjs`): semicolons are required and a line may hold at most 160 characters (lines with long strings, templates, regular expressions or comments are exempt), so keep one statement per line. `mise run test:js` (which runs `yarn test`) runs the Node tests.

## Hooks

`env.hooks` is optional and every member is optional: `hasState`, `getState`, `hasAttr`, `getAttr`, `now`, `parseTime`, `since`, `batteries`. `createTestHooks(ov, ova)` implements them from override tables; `forceSafety(config, ov, ova, since)` returns `[ov, ova]` with the room safety status forced for every smoke or leak sensor that is on; `since` is the age in hours given to a forced sensor or a triggered alarm without one (optional, default: `0.2`).

## Config

`registry_config` in `scripts/dashboard/boot.py` builds the object. `low`, `due_s`, `silent_h`, `attn`, `comfort`, `device_low` and `empty` are derived from `thresholds` and `dashboard`; `weather`, `house`, `outdoor`, `rooms`, `energy` and `tech` are the sections of `config.yaml`; `backend` holds the generated sensor IDs; the registry keys from `presence` on are the `registry:` section plus the derived `bat_rooms` and plug faults; `words` comes from `words.json`.

```text
low: battery limit in % (a flag battery that is on counts as low)
due_s: a consumable with fewer seconds left is due
silent_h: a safety sensor without a report for this many hours is silent
attn: path of the attention page
comfort: {cold_c, warm_c, dry_pct, humid_pct} limits of the comfort classes
device_low: percent below which a room page flags a printer drum or a vacuum battery as low
weather: weather entity id
house: {ac_status, grid_import_power, grid_export_power, outside_temperature, safety, safety_unique_id} entity ids of the house
outdoor: list of {name, temperature, humidity, color} outdoor sensors
rooms: the validated rooms list of config.yaml, as the room pages read it
energy: {solar_power, own_use_power, produced_today, own_use_today, exported_today, imported_today, devices} entity ids of the energy page
tech: {power, ups_load, adguard, ...} entity ids of the Tech Hub, grouped by card
backend: {unavailable, updates, missing} entity ids of the backend list sensors
empty: the empty headline phrase (passed by the caller, not read by the rules)
presence: entity id of the presence simulation switch
frontdoor_room: tab of the front door unlocked alert
tabs: {attention: tab name of the attention page, tech: tab name of the tech page}
kinds: {smoke: kind label of smoke detectors, leak: kind label of leak sensors}
safety: list of {name, room, kind, entity, last} (entity and last-seen entity)
ups: {data, charge, setpoint, runtime, status} entity ids
pill: {alarm, lock, smoke, leak, doors, sun} entity ids
doors: {entity id: {name, rooms}}
motion: {entity id: room}
bat_rooms: {room: [battery entity ids]} (derived from rooms[].batteries)
bat_names: {entity id: display name}
bat_skip: {skip: [entity id regexes], skip_platforms: [platform names]}
faults: list of {entity, room, title} (the four faults of every plug derived from rooms[].plugs, then registry.faults)
maint: list of {kind left|pct|flag|bad, entity, name, device, room, icon, text, ...}
washer: {room, err, msg, active, status}
inverter: {room, status, err}
words: every title, sub and phrase the rules print (`words.json`, merged in by the generator and by the tests, plus `all_clear` from `backend.CLEAR_TEXT`)
```

`mise run test:js` generates the test fixture `build/registry.json` from the real config (`scripts/dashboard/tests/registry_json.py`): the registry config without the words.

## Tests

```bash
# runs yarn test: node --test 'scripts/dashboard/js/test_*.mjs'
mise run test:js
```

`node --test scripts/dashboard/js/` finds nothing: the default patterns do not match `test_*`.
