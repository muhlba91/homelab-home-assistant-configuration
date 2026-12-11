# Home Dashboard

Origami is the name of the Home dashboard and of the theme it is built on; the dashboard and the admin Tech Hub are generated from one config at deploy time, and this document explains why it works the way it does and how to change it. It needs a git checkout, [mise](https://mise.jdx.dev), network access on first use and, for the render gate, podman or docker with Chrome.

## Contents

- [Quick Start](#quick-start)
- [How It Is Built](#how-it-is-built)
- [Pages](#pages)
- [Design Decisions](#design-decisions)
- [Config Reference](#config-reference)
- [Recipes](#recipes)
- [Checks and the Render Gate](#checks-and-the-render-gate)
- [Deploying](#deploying)
- [Rolling Back](#rolling-back)
- [Known Pitfalls](#known-pitfalls)
- [Open Topics](#open-topics)

The backend sensors (generated list and safety sensors, energy, washing machine, weather) are described in [`docs/sensors.md`](docs/sensors.md).

## Quick Start

- Set up the tools as described under Development in `README.md`; the files never to edit are listed in `AGENTS.md`.
- Change the dashboard through `sites/vie/dashboard/config.yaml` ([Config Reference](#config-reference)), then render it:

```bash
# writes dashboards, themes and the module list into build/dashboard; exit 2 lists every config problem with its YAML path, exit 1 is a crash with a traceback
mise exec -- python3 -I scripts/dashboard --site vie --out build/dashboard
# writes only the generated backend package (packages/dashboard_backend.yaml)
mise exec -- python3 -I scripts/dashboard --site vie --packages-out build/packages
```

## How It Is Built

`scripts/dashboard/` (Python standard library and PyYAML) validates the config, then writes the output. `lifecycle/render.sh` runs it on every deploy into `dashboard_generated/`; `lifecycle/configuration.sh` runs it with `--packages-out` to stage the backend package with the other packages.

| Output                                          | Content                                                                                                                                |
| ----------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| `dashboard_generated/dashboards/home.yaml`      | Overview, one view per room, Energy and Attention, plus the `origami_boot` and `origami_style_*` templates                             |
| `dashboard_generated/dashboards/tech-hub.yaml`  | The admin Tech Hub, with its own `origami_boot` and `origami_style_*` templates                                                        |
| `dashboard_generated/themes/origami.yaml`       | The forked base theme `Origami`                                                                                                        |
| `dashboard_generated/themes/origami_page.yaml`  | `origami_page` (base plus `theme/page.yaml`) and the section themes `origami_tiles`, `origami_group`, `origami_greet`, `origami_rooms` |
| `dashboard_generated/modules/extra_module_url/` | The frontend module list, from `common/components/components.yaml`                                                                     |
| `dashboard_generated/modules/resources/`        | The font stylesheet resource, from the same file                                                                                       |
| `packages/dashboard_backend.yaml`               | The Tech Hub list sensors, the room and house safety sensors and the three safety groups                                               |

- The build ID (`0.1.0+<12 hex>`: the generator version plus a hash of the generator files, the config, the components manifest and the base theme) names the exact inputs of a render. Only the two dashboard files carry it, in their header and as `origami_version`; the package header is fixed, so an unrelated edit does not change the package and reloads nothing.
- `common/configuration/configuration.yaml` reaches `dashboard_generated/` only through directory includes (`!include_dir_merge_named`, `!include_dir_merge_list`): a missing or empty folder leaves the core config valid.
- `sites/vie/configuration/lovelace/dashboards.yaml` registers `lovelace` (Home, replaces the built-in Overview at `/lovelace`) and `tech-hub` (`require_admin: true`), both in YAML mode with `filename:` pointing into `dashboard_generated/dashboards/`.

| Module                                         | Builds                                                                                           |
| ---------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| `__main__.py`                                  | The command line: `--site`, then `--out` or `--packages-out`, optional `--www-root`              |
| `schema/spec.py`, `checks.py`, `entities.py`   | The strict spec, the cross-checks, the entity walk and the entries derived from the rooms        |
| `build.py`                                     | Loads and validates the config, computes the build ID, writes every file                         |
| `overview.py`, `energy.py`, `attention.py`     | The views of their name                                                                          |
| `rooms/page.py`                                | Room page layout: hero, card rows of three, A/C, Power and Status                                |
| `rooms/controls.py`, `climate.py`, `tables.py` | Light, shutter, toggle, media and washer cards; heroes and the A/C card; Power and Status tables |
| `rooms/devices.py`                             | `DEVICE_KINDS`: which builder a device kind uses (card, Status row or both)                      |
| `tech.py`                                      | The Tech Hub                                                                                     |
| `cards.py`, `plotly.py`, `diorama.py`          | Shared button-card builders and style templates, the Plotly graph heroes, the weather diorama    |
| `themes.py`, `theme/`                          | Page and section themes from the forked base theme                                               |
| `backend.py`                                   | The backend package                                                                              |
| `boot.py`, `js/`                               | The `origami_boot` template: the embedded scripts and the config they read (`js/README.md`)      |

## Pages

| Page      | Path                  | Content                                                                                                                            |
| --------- | --------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| Overview  | `/lovelace/overview`  | Greeting band with headline and pill, weather diorama, Home table, washer and presence tiles, power tile, room cards, footer       |
| Room      | `/lovelace/<id>`      | Greeting band, climate hero (Garden: the two station heroes), card rows, A/C, Power table, Status table                            |
| Energy    | `/lovelace/energy`    | House power graph, the three source cards, Today and Devices tables                                                                |
| Attention | `/lovelace/attention` | Every active alert, low batteries and maintenance, in lists that disappear when empty                                              |
| Tech Hub  | `/tech-hub/tech-hub`  | Admin only: power graph, UPS, AdGuard, Z-Wave and Backup cards, unavailable devices, updates, missing entities, integration errors |

- Room card rows follow `CARD_ORDER` in `rooms/page.py` (washer, media, lights, shutters, toggles), three cards per row; a kind moves to a new row unless it fits completely into the free slots. On phones the lights become half-width copies in the first light row.
- Vacuum and printer devices are rows of the Status table, not cards.
- The Overview and the Tech Hub end with the source link and the license name (AGPL-3.0 section 13).

## Design Decisions

Each entry gives the decision and its reason, and what was rejected where alternatives were weighed. Check here before changing a rule.

### Config and Generator

- One config with a strict schema. `sites/vie/dashboard/config.yaml` is data only; `schema/` rejects unknown keys, missing keys, wrong types, bad entity IDs, out-of-range numbers, invalid regular expressions and colors Home Assistant lacks, and reports every problem at once with its YAML path (`config.rooms[1].lights[1].entitty: unknown key, allowed: entity, hint, name`). A typo must fail at generate time, not as a blank card on a tablet. Rejected: hand-written views (the same logic drifted across a dozen tabs and every upgrade needed manual edits).
- Cross-checks for facts stated twice (`schema/checks.py`):
  - Safety: every smoke or leak sensor of `registry.safety` has a status row of its kind in its room and the other way round; a Z-Wave node of a safety sensor uses the same last-seen entity; every `registry.safety` and `registry.doors` entity has a status row in at least one room that lists a battery; safety sensors are distinct `binary_sensor` IDs, unique IDs are not reused, the three groups are distinct `group.` IDs and none would be empty.
  - Doors and motion: a contact row is a door of `registry.doors` for that room and the other way round; `armed_motion` sensors are motion sensors of that room.
  - Rooms: every room name in the registry names a room or tab; room IDs are not `overview`, `energy` or `attention`; every room has exactly one `summary` status row whose entity is its `safety` sensor; a battery belongs to one room; at most one printer, vacuum and washer per room; `registry.inverter.room` is `Energy`.
  - Text: text that ends up in generated Jinja (room `name`, status `alert`, `registry.doors` names) holds no `{{`, `{%`, `{#`, trailing `{` or line break; quotes are fine.
- No entity IDs in code. Python and JavaScript take every entity, name and map from the config; `test_code_has_no_entity_id_literals` scans the top-level modules, `schema/`, `rooms/` and `js/*.js`. The entity walk (`schema/entities.py`) finds every entity leaf of the spec, so a new entity key needs no list update; an unknown spec type raises instead of hiding entities.
- Generated output is never committed: one source of truth, and the build ID tells which inputs wrote a file. Rejected: stored goldens and pixel diffs as a gate.
- A failed render keeps the previous output. The generator exits 2 for a config problem (with every problem listed) and 1 with a traceback for any other error; callers treat any non-zero exit as a failure. `sync.sh` stages the render and the generated package in `.sync_staging` and swaps them in only after `check_config` passed; a failing generator fails the step and the live tree stays.
- What is generated: both dashboards, the themes, the module list, and the backend package (list sensors, the house and room safety sensors, the three safety groups, the four fault entries of every plug and the battery list per room). Hand-written: the alarm and battery-low automations' sensor lists, the template sensors for energy, weather, washer, A/C and media, and everything else in `sites/vie/configuration/`.
- Room safety sensors are generated so that a room's facts (smoke and leak sensors, contacts, armed motion sensors) live once in the config, and the room sensor, the house sensor's groups, the alert registry and the cross-checks cannot drift apart. The hand-written Jinja per room was the old source of drift: the same lists were copied up to six times across two files.
- Safety sensors keep their original unique IDs as config data (`house.safety_unique_id`, `rooms[].safety_unique_id`), so the entity registry keeps history, names and customizations. A room without one gets a stable UUID5 derived from its `id`; changing the `id` then creates a new entity.

### Button-Card JavaScript and the Alert Registry

- [button-card](https://github.com/custom-cards/button-card) is a custom card whose fields are JavaScript templates. The cards compute headline, pill, grouping and alert state from live states, the time and the config, which native cards cannot template. Rejected: native cards with templated names (the hand-written version), a frontend module of our own (a restart per change, a second release channel).
- One alert registry, `js/registry.js`, decides what needs attention, so the headline, the pill, the room tabs, Attention and the Tech Hub cannot disagree, and a rule takes its entity maps from the config instead of naming entities. Its maps come from `registry:`, its thresholds from `thresholds:`, its texts from `js/words.json`. A battery is a battery by one rule, `isBattery`: listed in `rooms[].batteries` or `registry.bat_names`, or `device_class: battery`, and no `registry.bat_skip` rule matches. A safety sensor that is missing from the states, unavailable or silent for `safety_silent_hours` reads as "no report", never as "all clear".
- A failing rule is visible: the registry catches a throwing rule, logs `status rule failed` and adds a "Status check incomplete" alert; if every rule fails the cards show an orange "Status unavailable". The render gate treats those console warnings as errors.
- Alert order: critical (alarm, smoke, leak, motion while armed away, UPS battery low) first, then the washer while it is active and presence simulation while it is on as one tier (`info` and `presence` in `SR_LEVEL`), then `high` (a silent safety sensor, the UPS on battery), then `warn`. A low battery is a `warn` that stays off the Overview pill (`ov: false`): the Overview table counts it, the room tab and Attention list it. These two rows are not alerts: the headline ignores them (`issHl`), but when nothing is critical the pill leads with them, so an active washer is the first thing the pill shows. Rejected: the washer after the warnings (it was then only reachable through the dropdown behind them).
- Pointer events in the popup: button-card binds a non-passive `touchend` listener that calls `preventDefault` on its card, so on a touch device the browser never sends the click that follows and an inline `onclick` inside a card does nothing. The pills (status and sun), the popup rows and the list rows use `onpointerup`, the outside-tap closer listens to `pointerup`, and a popup row hides one tick later so that the click of a mouse does not land on the card below. A new inline handler in a field must do the same; only the touch test of the gate catches a miss.
- Text in tables and lists is selectable: button-card sets `user-select: none` on every card and `pointer-events: none` on a card without an action, so the mouse never reaches its text. `table()` and `lists_card()` set `user-select: text` and `pointer-events: auto` on their field (the same way the pill does), so you can copy an entity ID from the Tech Hub. Tappable cards stay unselectable on purpose; a long press or a drag there should act, not select. A list row with an entity opens its dialog on a tap.
- Pill stacking: the pill card has `z-index: 3`, above the cards below it (its popup must cover them) and below the fixed header of the frontend (`z-index: 4`). It was 60 and covered the header on a phone while scrolling.
- The presence row switches off with `homeassistant.turn_off`, not a toggle: it is listed only while the simulation is on, so a tap must not turn it back on. The washer and presence tiles of the Home section are native conditional tiles and work on touch without any of the above.
- Embedded, not loaded: `boot.py` concatenates the files of `SOURCES` and the config JSON into the variable `boot` of the button-card template `origami_boot` at dashboard level, so a change ships with the dashboard file (no module, no `/local` cache, no restart). The variable has `force_eval: true`, the documented button-card way to run code on every render: it runs before the fields of each card that uses the template and publishes `window.Origami`. A field takes only the helpers it names (`view_field` in `boot.py`). The validator requires `force_eval` and rejects a field that reads `window.Origami` outside a card with the template or a card nested in one. Rejected: a `variables.boot;` prefix and the full helper list in every field (a fifth of the Home file). The embedding rules are in `js/README.md`.
- Shared style templates: `share_styles` in `cards.py` runs on each built dashboard and moves the leading constant style rules that two or more button-cards repeat into a template `origami_style_<hash>`; a card then lists it after `origami_boot` and keeps only the rules from its first JavaScript rule on. button-card v7 merges templates before the card and joins style lists template first, so the merged styles keep their order and stay the same (only the render gate proves it); a builder keeps writing its full style lists. The Plotly graph card's height is not a shared style template: `share_styles` moves only leading constant style rules of button-cards, and the hero cards carry two fixed Plotly configs, `spark` and `sparkp`, hidden by CSS. It cut the Home file from 775 KB to 595 KB. Rejected: a hand-written template per card kind (a second copy of every style constant), YAML anchors (Home Assistant expands them, so the config the browser loads stays the same size).
- No `triggers_update`: button-card v7 ignores it and re-renders a card when an entity its templates read changes.
- One view per update: `window.Origami.view(states, hass)` is memoized per pair of `states` and `hass` objects, so the fields of one update share one registry run, one battery scan and one set of helpers.

### Tablets Reload Themselves

- `origami_boot` asks the server for the live `origami_version` (websocket `lovelace/config` with `force: true`) once per page load and again when the page becomes visible after at least 10 minutes, and reloads the page on a mismatch.
- At most one reload per live version (`sessionStorage` key `origami_reload`), so a tablet that keeps getting a cached file cannot loop; a failed call or a missing key never reloads.
- YAML dashboards re-read their file when its modification time changes; a deploy swaps in freshly written files, so they carry a new modification time. Rejected: a version sensor, polling every minute, a manual refresh after each deploy.

### Theme and Look

- Origami fork: `scripts/dashboard/theme/origami.yaml` is a one-time fork of [hazymorning/origami](https://github.com/hazymorning/origami) V3.0 (AGPL-3.0); upstream is not tracked. The repository is AGPL-3.0 because of it; `NOTICE`, the header of the theme file, the source link on the Overview and Tech Hub and the notice guard (`.ci/lint/notice_guard.py`) keep that complete.
- `origami_page` is the base plus `theme/page.yaml` (status tokens, light and dark palettes, diorama paper colors); every view uses it. Four section themes from `themes.py` set row heights, gaps and the shared text sizes.
- Theme tokens only: `card-mod` targets frontend internals that change between releases, and tokens keep light and dark consistent. The validator checks the generated output only: it rejects any `card-mod` and, outside the generated `themes/` folder, a hex value in a color-like property (`color`, `background`, `fill`, `stroke`, `border`, `shadow`, `outline`, `gradient`, or a `--custom` property).
- The [Plotly graph card](https://github.com/dbuezas/lovelace-plotly-graph-card) draws every graph: the owner prefers a maintained standard component to hand-made charts. Rejected: a hand-drawn SVG energy graph and the native sensor card with a scaled-box trick.
- Graph hover: the drawn line carries the tooltip, so it shows the smoothed value; the base and cap traces are excluded. Plotly 3 ignores `hoverinfo` once a trace has a `hovertemplate`, so the time label at the x axis cannot be switched off: the layout hoverlabel (which that label uses) is transparent and each hovered trace carries the visible tooltip style. A tap on a hero opens no dialog: the graph has its own readout. On Energy the filled traces carry the hover (stacked values). Rejected: a hidden raw 5-minute trace per entity (its noise stretched the axis, so the line sat higher or lower in the plot box from graph to graph), min and max labels (cluttered next to the axis), Plotly's spike line (it draws an opaque white outline under the line, wrong in dark mode, and no setting removes it), a hover box of our own (needs hover events the card does not expose).
- Graph touch: a tap flashes the tooltip and a press of 300 ms keeps it and follows the finger. That is the card default `extended_touch_support.hold_to_scan` (v4.0.2, not set by us), and no option makes a tap persist. Re-check it when the card is upgraded.
- Graph axes: the y axes of the room, station and Tech Hub graphs carry the unit, read from the entity state. `nticks` is only a hint, so a narrow range can yield ticks that a fixed decimal count rounds to the same label; the left axis uses `~f` (no trailing zeros). The right axis (humidity) reuses the left ticks, which are not round, so it uses `.0f`. Energy keeps its hidden axis. A 3-hour x axis step needs the width of a wide card, so compact cards keep five ticks.
- Graph smoothing: the newest 5-minute bucket is still filling and the moving average shrinks its window at the ends; both curled the line ends. `PAD` drops the newest bucket and extends both ends with the edge values before the smoothing; `TRIM` cuts the extension afterwards, so each line ends 5 minutes before the newest bucket. Rejected: the moving average's `extended: true` mode alone (the curl stays), a fixed x range (hides the data at the end).
- The Overview weather is the [origami_weather](https://github.com/hazymorning/origami_weather) card with the Origami diorama images, configured by `diorama.yaml`.
- The scripts rely on the frontend internals `HUI-SECTION`, `home-assistant.hass`, `location-changed` and `history.pushState`; they are not a public API, so the render gate opens every page on all three channels.

### Lights

- Every light listed on a room page counts in that room's Overview card. Living Room lists the two hallway lights (`switch.fds1_2`, `switch.fs4_1`) as well, so they count there and in Hallways. The Rooms heading counts each light once.
- Lights are relay switches (`switch.fs*_1`, `switch.fds*_*`), not `light.*`.
- Garden: only `switch.fds4_2` (Pergola) is a light; `switch.fds3_2` is a wall switch that `automation/switch_passthrough/garden_switch_1_to_outlet.yaml` mirrors into it.
- Kitchen: the dashboard uses `switch.fs12_1`, never the wall switch `switch.fs9_1`, which `automation/switch_passthrough/kitchen_switch_to_light.yaml` mirrors into it.

### Alerts and Backend Sensors

- Dashboard-critical alerts never depend on backend list sensors: smoke, leak, alarm, doors, batteries, faults and maintenance come from live states in the registry. The list sensors are trigger-based and feed only the Tech Hub.
- Low batteries come from the registry, not a sensor: the pill, the room pages, Attention and the Tech Hub need the same per-room, real-time list, and a second source could disagree. The old `sensor.house_battery_status` was removed.
- Ignore rules live in the config, so a new orphan or flaky entity is one line, not a template edit. The safety sensors of `registry.safety` are always skipped by the unavailable list, because the registry already reports them as "no report".
- The alarm automations `armed_away` and `armed_home` (`sites/vie/configuration/automation/alarm/`) trigger with `not_from: [unavailable, unknown]`, because the panel returns from `unavailable` at every Home Assistant start and a restart must not re-lock the door or close covers.
- Safety sensors are state-based and react at once; the house sensor reads the three generated groups with `expand()` and reports "Safety groups missing" instead of "All clear" while a group is empty.
- One alarm blueprint, `common/configuration/blueprints/automation/security/alarm.yaml`, with a `kind` input (`flood`, `smoke`); `automation/security/flood.yaml` covers both leak sensors (kitchen sink `ffs1`, utility room `ffs2`).
- OIDC login (`packages/auth_oidc.yaml`) uses `require_existing_user: true`: SSO links to existing users and never creates one.

### Deploy and Availability

The order of priority is Home Assistant core and its automations, then the startup path, then the nightly sync, then the dashboard. Dashboard breakage may last; breakage of the first three must not. The run-by-run behavior is under [Deploying](#deploying).

- Stage, check, swap (steps in `README.md`, [Deploying in One Pass](README.md#deploying-in-one-pass)): Home Assistant can only check a complete config folder, so the check runs on the staged tree with the live entries it does not manage symlinked in, and a failed step or check leaves `/config` untouched. Rejected: swap, check, then restore a snapshot (a second copy of the config and a set of unconfirmed paths to keep), and `rm -rf` plus copy (a window with no config).
- Default restart: a changed path outside the `NO_RESTART` list restarts Home Assistant; a missed reload is worse than an extra restart.
- The marker `restart_needed` is written at the swap and deleted by `sync.sh started` when Home Assistant starts, so a restart that never happened is posted again by every later run.
- REST, not a webhook: `shell_command` has a 60 s limit, so the nightly sync runs detached and talks to Home Assistant itself with a long-lived token (secret `sync_ha_token`): it sets `input_datetime.sync_last_result` and posts `homeassistant.restart`. Failures go straight to ntfy.
- Watchdog on a helper: every run sets the helper, so a sync that never ran or could not report (no token, Home Assistant unreachable) shows as one alarm.
- Startup never fails the pod: `sync.sh true` always exits 0, makes no REST call and leaves the live tree as it was on any error. It cannot report a Home Assistant that does not boot, since there is nothing to post to; the owner's monitoring outside Home Assistant covers that.
- Components keep the previous version, so a tablet with an old dashboard still finds its module files.
- No fallbacks that hide errors: errors go to ntfy or the log; nothing switches silently to a degraded mode.

### Components

- Cards, the font and the diorama images are downloaded at deploy time from `common/components/components.yaml` and never committed. Entries pin a version plus a digest (file SHA-256 or tag commit SHA); the Plotly card's release assets are checked against the digests the GitHub API returns.
- Renovate keeps the versions current. The shared Renovate config merges patch and minor updates on a green gate and leaves major updates to review, for frontend components (`target: www_components`) and integrations (`target: custom_components`) alike. A new component needs a `# renovate:` comment directly above its `target:` and `version:` lines (add `versioning=loose` for tags with an uppercase `V`), nothing else.
- Load only what the dashboard uses; this is enforced by review only. Never add:
  - `vacuum-card` (denysdovhan): registers `ha-icon-button` a second time and breaks the whole frontend, every dashboard included (upstream issue 699).
  - `timer-bar-card` (rianadon): with it loaded, a normal reload with the service worker active opened `/home/overview` instead of this dashboard (found by testing module sets on 2026-11-25).
  - Any card the generated output does not use: each module costs load time and can break the whole frontend.

### CI and Tooling

- A render gate on every Home Assistant channel, because frontend and card upgrades are the main breakage risk and Renovate merges updates on a green gate ([Checks and the Render Gate](#checks-and-the-render-gate)).
- pytest with pytest-playwright and the system Chrome: one language for the generator and its gate, and maintained runners, fixtures and failure screenshots instead of a hand-written harness. Rejected: `puppeteer-core` with a second dependency tree.
- Node for the browser scripts: ESLint and the Node test runner for `js/`, and `mise run test:python`, which syntax-checks the generated JavaScript fields with Node.
- mise as the single tool source: `mise.toml` pins the tools and defines every task, pre-commit hooks and workflows call the same tasks.

## Config Reference

Everything a page shows is config: a light, shutter, plug, device, room, status row, battery, alert, threshold or ignore rule is an entry in `sites/vie/dashboard/config.yaml`. Only a new kind of card is code ([Add a New Card Kind](#add-a-new-card-kind)); a smoke, leak or alerting battery also needs an automation entry (see its recipe).

| Section           | Holds                                                                                                                                    |
| ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `dashboard`       | Title, Attention path, the empty headline phrase, the source URL of the footer                                                           |
| `weather`         | The weather entity of the diorama and detail tiles                                                                                       |
| `thresholds`      | The limits below                                                                                                                         |
| `ignore`          | What the Tech Hub lists skip: `entities`, `platforms`, `patterns`, `restored_patterns`, `night_platforms`                                |
| `registry`        | Every map the alert registry reads (below)                                                                                               |
| `weather_details` | Today's low and high, the update time, the stale flag                                                                                    |
| `outdoor`         | Exactly two weather stations (the Garden shows them as halves)                                                                           |
| `house`           | A/C summary, grid import and export power, outside temperature, the house safety sensor and its unique ID                                |
| `energy`          | Solar and grid sensors of the Energy page and its device list                                                                            |
| `tech`            | The Tech Hub cards: power, UPS load, AdGuard, backup (`backup_max_hours` 1 to 720), Z-Wave nodes, integration states, `row_cap` 1 to 100 |
| `rooms`           | One entry per room page, in tab order                                                                                                    |

Thresholds and their allowed ranges: `battery_low_percent` and `device_low_percent` 1 to 99 (in %), `grace_minutes` 0 to 1440 and `list_interval_minutes` 1 to 59 (in min), `maintenance_due_hours` and `safety_silent_hours` 1 to 720 (in h), `comfort.cold_c` and `warm_c` 0 to 40 (in °C), `comfort.dry_pct` and `humid_pct` 0 to 100 (in %), `list_cap` 1 to 100.

A room entry, with every key it may have (values are descriptions):

```yaml
- id: lowercase id and URL path (not overview, energy or attention)
  name: display name, also the name the registry uses for this room
  icon: mdi icon of the tab and the Overview card
  color: Home Assistant color name of the card well (e.g. amber, deep-orange)
  safety: entity ID of the generated room safety sensor (binary_sensor.<id>_safety_status)
  safety_unique_id: unique ID of that sensor (optional, default: derived from id)
  outdoor: true for the Garden: station heroes instead of the room hero (optional)
  climate: {temperature: sensor, humidity: sensor} (optional, no hero without it)
  armed_motion: motion sensors that alarm while the alarm is armed away (optional)
  batteries: battery entities of the room, each in one room only (optional)
  lights: list of {name, entity, hint (optional text after On or Off)}
  shutters: list of {name, entity, named (optional: show the name for a single shutter)}
  ac: {entity: climate entity, inside: inside temperature sensor} (optional)
  plugs: list of {name, entity, power, fault_prefix, toggle, icon, color}
  devices: list of devices, tagged by kind: media, vacuum, printer, toggle, washer
  attn: list of {entity, rules: [{states, text, tone: info|warn|bad}]} for the Overview card text (optional)
  status: list of {kind: smoke|leak|contact|lock|motion|summary, name, entity, alert (optional)}, exactly one summary row
```

`registry` keys: `presence`, `frontdoor_room`, `tabs` (Attention and Tech Hub tab names), `kinds` (labels of smoke and leak), `pill` (alarm, lock, the three generated groups, sun), `safety` (smoke and leak sensors with room, kind and last-seen entity), `doors`, `motion`, `ups`, `bat_names`, `bat_skip`, `faults`, `maint`, `washer`, `inverter`. The generator adds `bat_rooms` (from `rooms[].batteries`) and the plug faults before it hands the registry to the scripts (`js/README.md`).

Maintenance items (`registry.maint`) by kind:

- `left`: a time-left sensor; due below `maintenance_due_hours`.
- `pct`: a percent sensor; low below `battery_low_percent`.
- `flag`: a binary sensor; on shows `value`.
- `bad`: any state not in `ok`.

`headline: false` keeps an item off the headline; `title` replaces the default `<device>: <name>` title.

## Recipes

What deploys after a config change (details under [Deploying](#deploying)): a change to the dashboard files alone needs no restart (tablets reload themselves); any other changed path, the backend package and the themes included, restarts Home Assistant once. The recipes name only exceptions.

Adding a smoke sensor or a battery breaks only `TestAlarmAutomations` and `TestBatteryAutomation` (both in `tests/test_safety.py`) plus the checks a recipe names; the other tests do not depend on specific rooms or entity IDs (`tests/support.py` holds their helpers). After each recipe: render, run `mise run check`, then the render gate. An entity of a domain the gate has never seen needs an entry in `.ci/render/fixtures/attributes.yaml`. Entity IDs starting with `example` are placeholders.

### Add a Light

Add an entry under `rooms[].lights` of every room page that should show it:

```yaml
lights:
  - name: Ceiling
    entity: switch.example_ceiling
  - name: Reading
    entity: switch.example_reading
    hint: Auto
```

- The room page gets a card and a half-width phone copy; the Overview card and the Rooms heading count it.
- Labels: a room with one light shows the title `Light` and the value `On` or `Off`. With two or more, each card shows its own `name` and the value `Light · On`, followed by `· <hint>` when `hint` is set (`Light · On · Auto`). Adding a second light therefore also relabels the first.

### Add a Shutter

Add `{name, entity}` under `rooms[].shutters`. A room with one shutter shows the title `Shutter` unless `named: true` is set.

### Add a Metered Plug

```yaml
plugs:
  - name: Lamp
    entity: switch.example_plug_lamp
    power: sensor.example_plug_lamp_power
    fault_prefix: binary_sensor.example_plug_lamp
    toggle: true
    icon: mdi:lamp
    color: amber
```

- The four fault entries `<fault_prefix>_overheating`, `_overpowering`, `_overvoltage` and `_overcurrent` are derived; do not list them under `registry.faults` (an entry there with the same entity only replaces the derived title).
- `toggle: false` shows a lock instead of the power button (plugs that must stay on, such as network gear).
- To show it in the Energy device list too, add `{name, entity: <power sensor>, icon, color}` under `energy.devices`.

### Add a Device Card

Add an entry under `rooms[].devices`. Every device needs `kind` and `name`, plus the keys of its kind (`DEVICES` in `schema/spec.py`; all listed keys are required unless marked optional):

```yaml
devices:
  - kind: media
    name: Media System
    entity: switch.example_media_system
    receiver: media_player.example_receiver
    off_script: script.example_media_off
    icon: mdi:television-play
    color: purple
  - kind: vacuum                          # a Status table row, not a card
    name: Vacuum
    entity: vacuum.example
    battery: sensor.example_vacuum_battery
    consumables:
      - entity: sensor.example_vacuum_filter_time_left
        text: replace filter
    icon: mdi:robot-vacuum
    color: teal
  - kind: printer                         # a Status table row, not a card
    name: Printer
    status: sensor.example_printer_status
    status_alt: sensor.example_printer_status_text
    toner: sensor.example_printer_toner
    drum: sensor.example_printer_drum
    prefix: binary_sensor.example_printer_
    bins:
      - suffix: paper_jam                 # reads binary_sensor.example_printer_paper_jam
        text: paper jam
    icon: mdi:printer-outline
    color: indigo
  - kind: toggle
    name: Presence simulation
    entity: switch.example_toggle
    icon: mdi:account-clock
    color: purple
    confirm_on: Switch it on?             # optional
  - kind: washer
    name: Washing machine
    entity: sensor.example_washer_status
    active: binary_sensor.example_washer_active
    end: sensor.example_washer_end_time
    temperature: sensor.example_washer_temperature
    spin: sensor.example_washer_spin
    course: sensor.example_washer_course
    pre_wash: binary_sensor.example_washer_pre_wash
    intensive: binary_sensor.example_washer_intensive
    error: binary_sensor.example_washer_error
    message: sensor.example_washer_error_message
    icon: mdi:washing-machine
    color: teal
    wide: true                            # optional: two-thirds wide card
```

At most one printer, vacuum and washer per room. Alerts for a device (consumables, errors) are separate entries under `registry.maint`; the washer alert also reads `registry.washer`. A dishwasher or dryer follows the washer: a phase sensor that groups the raw states, a status sensor and an active sensor (see Washing Machine in `docs/sensors.md`).

### Add a Status Row

Add `{kind, name, entity}` under `rooms[].status`. `lock` and `motion` rows need nothing else; `smoke`, `leak` and `contact` rows are cross-checked (next recipes); the one `summary` row shows the room safety sensor. `alert` replaces the default text in the room sensor's summary (`Smoke detected`, `Water leak`, `<door name> open`).

### Add a Smoke or Leak Sensor

1. Add it to `registry.safety` with `name`, `room` (a room name), `kind` (the label in `registry.kinds`), `entity` and `last` (its last-seen sensor).
1. Add a status row of kind `smoke` or `leak` with the same entity to that room.
1. Add its battery to that room's `batteries`; the schema requires at least one room that has a status row for the sensor and lists a battery.
1. Optional: a Z-Wave card entry under `tech.zwave` with `name`, `status` (required: the node status sensor; the names vary, for example `sensor.ass1_node_status` but `sensor.node_42_node_status` for the Bedroom detector), `last` and `entity`. When present, `last` must equal the `last` of `registry.safety`.
1. Add the entity to `sites/vie/configuration/automation/security/smoke.yaml` or `flood.yaml`; `TestAlarmAutomations` fails until the lists match.
1. Add its battery to the first automation of `sites/vie/configuration/automation/battery/low.yaml`, "Battery: Security-Related Devices" (threshold 30 %); without it no ntfy is sent for that battery. `TestBatteryAutomation` requires every numeric battery of a room in one of the two automations, except `sensor.ring_keypad_battery` and `sensor.tea_room_roborock_battery`, which are not alerted on purpose (an empty vacuum is no emergency; the keypad is not the alarm itself, and a phone does the same).

Generated from these lines: the room safety sensor, the membership of `group.safety_smoke_detectors` or `group.safety_water_leak_sensors` (and so the house sensor), the alert and "no report" rules, the missing-entity check, and the skip in the unavailable list.

### Add a Door or Window Contact

1. Add it to `registry.doors` as `<entity>: {name, rooms: [<room names>]}`; the first room owns the alert.
1. Add a `contact` status row to each listed room.
1. Add its battery to one room's `batteries` (and to the battery-low automation, as above); at least one room with a contact row for it must list a battery.

The doors group, the room sensors (`<name> open`, never red) and the house sensor follow. A motion sensor goes into `registry.motion` (`<entity>: <room>`) and, to alarm while armed away, into that room's `armed_motion`.

### Add a Battery

Add the entity to one room's `batteries` (the schema rejects a second room) and, for a numeric sensor, to `automation/battery/low.yaml`: security devices into "Battery: Security-Related Devices", the others into "Battery: Other Devices" (both 15 %). Any entity with `device_class: battery` is found anyway; listing it assigns the room. `registry.bat_names` gives a display name, `registry.bat_skip` excludes by pattern or platform. A binary battery flag counts as low while on; a percentage counts below `thresholds.battery_low_percent`.

### Add a Room

Append the entry to `rooms`; the list order is the tab order and the order of the Overview cards, so a new room goes last unless the owner wants it elsewhere. `color` is one of the Home Assistant color names the schema accepts: `red`, `pink`, `purple`, `deep-purple`, `indigo`, `blue`, `light-blue`, `cyan`, `teal`, `green`, `light-green`, `lime`, `yellow`, `amber`, `orange`, `deep-orange`, `brown`, `grey`, `blue-grey`.

```yaml
- id: guest_room
  name: Guest Room
  icon: mdi:bed-outline
  color: green
  safety: binary_sensor.guest_room_safety_status
  # needed once the room has a smoke, leak or contact row
  batteries:
    - sensor.example_guest_smoke_battery
  lights:
    - name: Light
      entity: switch.example_guest_light
  status:
    - kind: summary
      name: Safety
      entity: binary_sensor.guest_room_safety_status
```

- Generated: the view `/lovelace/guest_room`, its Overview card, the room safety sensor with a stable unique ID, and the entity checks.
- Registry entries are needed only for what the room has: `registry.safety` (plus status rows and the alarm automation) for each smoke or leak sensor, `registry.doors` (plus a contact row) for each contact, `registry.motion` for motion sensors, optional `tech.zwave` nodes. A room with only lights and shutters needs none.
- Not generated: areas and devices in Home Assistant, automations, and the alarm and battery-low automation lists.
- Leave out `safety_unique_id` for a new room; set it only to adopt an existing sensor's registry entry.

### Change an Outdoor Station

`outdoor` must hold exactly two stations; replace an entry, do not add one. Its battery goes into the Garden's `batteries`, its display name into `registry.bat_names`.

### Add an Energy Device

Add `{name, entity, icon, color}` under `energy.devices`; `entity` is a power sensor in W. The Devices table ranks them by live watts.

### Exclude Something from the Tech Hub

The ignore rules end up in the generated backend package. All rules filter `sensor.dashboard_unavailable_devices`; `entities`, `platforms` and `night_platforms` also filter `sensor.dashboard_updates`.

- `ignore.entities`: exact entity IDs.
- `ignore.platforms`: integrations; every entity of the integration is skipped.
- `ignore.patterns`: regular expressions matched from the start of the entity ID.
- `ignore.restored_patterns`: the same, but only while the state is restored (orphaned registry entries).
- `ignore.night_platforms`: integrations skipped while the sun is not above the horizon (such as `fronius`).

The list groups unavailable entities per device: excluding one entity removes only that entity, and the device stays listed while another of its entities is unavailable. The gate seeds one entity per rule (`list_sensors` in `.ci/render/fixtures/attributes.yaml`; for example `sensor.ass8_smoke_alarm_sensor_status` and `sensor.ass9_smoke_alarm_sensor_status`, which are not the smoke detectors but exist to test `restored_patterns`), and `assemble.py` checks them against the config, so a changed pattern can require a new seeded entity. The gate also needs at least one `ignore.entities` entry.

### Change a Threshold or Wording

These are dashboard-only changes unless noted:

- `thresholds.battery_low_percent`, `maintenance_due_hours`, `safety_silent_hours`, `device_low_percent`, `comfort`, `tech.row_cap`, `tech.backup_max_hours`.
- `thresholds.grace_minutes`, `list_cap`, `list_interval_minutes`: part of the backend package.
- `dashboard.empty`: the headline when nothing needs attention (`All quiet`).
- Alert titles and phrases: `scripts/dashboard/js/words.json`, read by `registry.js` (a removed key shows `undefined`).
- Room sensor texts: `alert` on a status row, or `ALERT_TEXTS`, `MOTION_TEXT` and `CLEAR_TEXT` in `backend.py` (backend package). `boot.py` hands `CLEAR_TEXT` to the scripts as `words.all_clear`, so the pages compare against the same text.
- Page texts in the scripts, not configurable: for example `Nothing needs attention` (Attention page, `js/attention.js`) and `All OK` (batteries, `js/ui.js` and `js/room.js`); change them with their Node tests.

Every low battery means below 15 %: the dashboard (`thresholds.battery_low_percent` and `device_low_percent`) and the ntfy automations (`automation/battery/low.yaml` and the blueprint default). The automation limits are set apart from the dashboard ones, so change both together.

### Change the Theme

- Status tokens, palettes and paper colors: `scripts/dashboard/theme/page.yaml`, under `modes.light` and `modes.dark`. The gate renders both modes. `modes.<mode>.primary-text-color` there also sets the text color of the section themes (`text_colors` in `themes.py`; removing it fails the build); the secondary text color stays in `SECONDARY_TEXT` of `themes.py`.
- Section row heights, gaps and text sizes: `SECTIONS` and `SECTION_COMMON` in `themes.py`.
- The base `theme/origami.yaml`: keep the fork header; add every change to its `# Changes:` lines (the notice guard checks the markers).
- Use tokens in cards (`var(--blue-color)`, `var(--warn-tint-hue)`), never hex values or `card-mod`.
- What deploys: the themes change, which restarts Home Assistant, and the dashboards change too (the build ID hashes the base theme). Look at both modes with `SHOTS` (below).

### Add a New Card Kind

A new kind of card is code. The steps for a device kind, here a hypothetical `fan`:

1. Schema: add the variant to `DEVICES` in `schema/spec.py` with `_device("fan", {...required...}, {...optional...})`. Entity keys are walked automatically; an entity ID built from parts (like the printer's `prefix` plus `suffix`) must be added in `device_entities` in `schema/entities.py`. If only one per room makes sense, add the kind to the count check in `_room_problems` of `schema/checks.py`.
1. JS helper: add a named helper to `js/room.js` that takes the entity (`fanLine(entity)`) and list it in the object `createRoomPage` returns, so a field can call `P.fanLine(...)`; the Python builder holds no markup logic.
1. Builder: copy `toggle_card` in `rooms/controls.py` (`well`, `background`, `tile_styles`, `TILE_GRID`, `CARD_BG`, `without_background`); `button_card` passes every JavaScript body through `view_field()`, which prepends the helpers it names; a style or nested card that reads helpers calls `view_field()` itself. Put constant style rules before the JavaScript ones: only the rules before the first JavaScript rule of a list go into a shared style template.
1. Registration: add `"fan": DeviceKind(card=...)` (a card), `DeviceKind(row=...)` (a Status table row) or both to `DEVICE_KINDS` in `rooms/devices.py`. `card` is a builder `Callable[[dict, dict], dict]` (room, device) that returns one card dict: one card per device, unless it needs two (a hero plus a detail card); then register two kinds. `test_every_device_kind_of_the_schema_has_a_builder` keeps `DEVICE_KINDS` equal to `DEVICES.variants`.
1. Layout, for a kind with a card: add it to `CARD_ORDER` in `rooms/page.py` and to the hand-written `items` dict in `card_sections` of the same file (`"fan": [("fan", d) for d in devices if d["kind"] == "fan"]`); without the `items` entry the build fails with a `KeyError`. A row-only kind needs neither.
1. Theme: tokens only; new tokens go into `theme/page.yaml` for both modes.
1. Gate fixture: once the config holds a `fan.*` entity, the gate stops with `no entry for domain` until `.ci/render/fixtures/attributes.yaml` has a `fan` entry; unit tests do not trigger this.
1. Tests: a Python test in `tests/test_views.py` and a Node test in `js/test_room.mjs`. A whole new script file also needs an entry in `SOURCES` of `boot.py`, a `create*` argument in the `origamiBoot` call and in `build` of `js/boot.js`, the name in `VIEW_NAMES` of `boot.py`, and fixtures in `js/fixtures/`.
1. Docs: add the kind to [Add a Device Card](#add-a-device-card), to the `devices` line of the room entry under [Config Reference](#config-reference), and to the card order sentence under [Pages](#pages).

```python
def test_a_fan_in_the_config_gets_its_card(self):
    config = yaml.safe_load(yaml.safe_dump(CONFIG))
    office = next(r for r in config["rooms"] if r["id"] == "office")
    office["devices"].append(
        {"kind": "fan", "name": "Fan", "entity": "fan.example", "icon": "mdi:fan", "color": "teal"}
    )
    validate(config)
    cards = [n for n in walk(room_view(config, office)) if n.get("entity") == "fan.example"]
    self.assertTrue(cards)
```

```js
test("fanLine: an idle fan reads Off", () => {
  const s = QUIET();
  s["fan.example"] = st("off");
  const { R, ui, win } = build(s);
  assert.equal(createRoomPage(R, ui, CONFIG, win)("office").fanLine("fan.example"), "Off");
});
```

```bash
# the Python suites; mise.toml shows the unittest discover commands (-t scripts for the generator)
mise run test:python
# the Node suites (yarn test, every js/test_*.mjs)
mise run test:js
```

Then add the device to the config and look at it:

```bash
# screenshots land in build/shots: overview-<tablet|phone>-<light|dark>.png, <view>-tablet-light.png, <view>-tablet-dark.png, <view>-phone-light.png, tech-hub-tablet-<light|dark>.png
SHOTS=build/shots mise exec -- .ci/render/run.sh stable
```

What deploys: dashboards only, unless the kind needs a new frontend component, which changes the module list and restarts.

## Checks and the Render Gate

`mise run check` runs every linter and test (about 3 minutes; the lifecycle suite alone takes about 2, since its tool timeouts of 120 s run out). Setup and the other commands are under Development in `README.md`. The render gate runs one Home Assistant container per channel (`stable`, `beta`, `dev`); in CI all three block, each has 20 minutes, an infrastructure failure is retried once and a failed check never:

```bash
# render, check_config, boot and browser checks in one Home Assistant container; beta and dev work the same way
mise exec -- .ci/render/run.sh stable
```

- Needs: podman or docker (on macOS a running `podman machine`), Google Chrome (found through Playwright's `chrome` channel; set `CHROME_PATH` for another binary such as Chromium), port 8123 (`PORT`), pytest, pytest-playwright and Playwright (`mise run install:gate`) and network: it pulls `ghcr.io/home-assistant/home-assistant:<channel>`, installs packages in the container and downloads the components, partly through the GitHub API (set `GITHUB_TOKEN` against its rate limit).
- Environment: `SITE`, `STARTUP_TIMEOUT` (in s, default `180`), `HA_IMAGE`, `PORT`, `CHROME_PATH`, `GITHUB_TOKEN`, `SIZE_BUDGET_KB` (the validator default is 4096 KiB, CI sets 1900, so a local run can pass and CI fail), `SHOTS` (read on the host side only; a folder for full-page screenshots, names in [Add a New Card Kind](#add-a-new-card-kind)).
- It writes only to the git-ignored `build/`. The exit trap removes the container and `build/render` on every exit; there is no option to keep them. A failed browser test leaves a full-page screenshot under `build/gate/`.
- Arguments after the channel go to pytest. The setup always runs in full; `-k` selects tests by name (pytest exits 5 when it selects none, which counts as a failed check):

```bash
# only the Overview tests, with a Playwright trace of each failed test under build/gate/
mise exec -- .ci/render/run.sh stable -k overview --tracing retain-on-failure
```

### What the Gate Does

1. Starts the image of the channel and runs `configuration.sh`, `prepare.sh` (real downloads) and `render.sh` in it.
1. Runs the output validator and `check_config` on the merged tree with the fixtures `.ci/secrets.yaml` (stand-in secrets) and `.ci/env` (stand-in `!env_var` values); `nightly.sh` sources `.ci/env` too, since the nightly check has no placeholders. Add an entry there when the configuration starts to read a new secret or variable.
1. `assemble.py` builds a CI config folder (`.ci/render/configuration.yaml` with a sqlite recorder and a template weather entity, plus the real generated folder, packages, automations, blueprints, shell and rest commands and `lovelace/`) and writes `plan.json`: a fake state per configured entity from `fixtures/attributes.yaml` (graph series posted twice, Plotly needs two points), the quiet registry scenario from `fixtures/quiet.yaml` (states in which no alert is active), seeded entities for the list sensors, theme variables and services.
1. Boots Home Assistant, onboards a user and posts the states.
1. The pytest tests in `.ci/render/gate/` check, in this order (`test_backend.py`, `test_browser.py`, `test_nightly.py`; `conftest.py` onboards and posts the states, `common.py` holds the REST helpers; each browser test opens its own page):
   - Sync: the Start and Watchdog automations load; every shell command the sync automations call exists as a service; the watchdog condition, rendered through `/api/template`, is true for a result from yesterday or midnight today and false for one after tonight's start (it reads the start time from the condition and uses the later of now and start plus 1 minute, correct because the CI config runs in UTC).
   - Backend sensors: the package sensors exist; the list sensors list a seeded outage and update and skip the entities their ignore rules match; every module is served; blueprint automations load.
   - Groups and room sensors: the generated groups hold the registry sensors; every room sensor turns on with the exact text of each alarm row and reads `All clear` again, stays off with the summary naming an open contact, and alarms for `armed_motion` while the alarm panel is `armed_away`.
   - House sensor: it reacts to a smoke and a leak event (entities from `plan.json`, none hard-coded).
   - Overview: modules, version, headline, pill, popup open and close with a mouse and with a tap on a phone context, a running washer (pill, popup, tile) and an alarm taking the pill, the presence row sending `homeassistant.turn_off`, weather, room cards, no NaN, the license link.
   - Themes: a set of theme variables resolves in light and dark for `Origami` and `origami_page`.
   - Views: every view draws, the first room draws its Plotly graph, the Tech Hub draws.
   - Console: no error, including the registry's swallowed rule warnings.
   - Nightly flow (`nightly.sh`): a new automation goes through `sync.sh run` (check, swap, one restart POST with the token to a stub endpoint), `input_datetime.sync_last_result` changes, the real `shell_command.sync_configuration_started` clears the marker through a stand-in `/scripts/sync_configuration.sh`, and a second run finds nothing to change.

### What It Cannot Check

- Renamed or removed entities: it posts a state for every configured ID. On the real instance `sensor.dashboard_missing_entities` lists them on the Tech Hub.
- Real data, history, forecasts and hand-written template sensors (`template/` is not loaded; posted states stand in).
- Layout, long texts and the look: check screenshots (`SHOTS`) and the tablet.
- A wrong text constant: the expected texts come from the same constants as the generator.
- Notifications that blueprints send: the smoke and moisture triggers need more than a state posted over REST.

### Reading a Failure

- Exit codes of `run.sh`: 0 pass; 1 a check or lifecycle step failed, or the setup is wrong (unknown channel, no container runtime, a pytest usage or collection error), never retried; 3 image pull, startup timeout, component download, onboarding or state posting failure, retried once. pytest also exits 3 on an internal error, which is retried too.
- `[ci] step <name> exit code: 2`: a lifecycle step failed; the lines above it name the cause (`invalid config ...` lists the YAML paths).
- `[validate] ...`: an output rule broke, with file and line.
- `check_config` output: a configuration error in the merged tree, often a secret or `!env_var` the `.ci/` fixtures lack.
- pytest output: one `PASSED`, `FAILED`, `SKIPPED` or `ERROR` line per test, the assertion of each failure with its message, the 5 slowest steps and a summary, then the last 40 lines of the Home Assistant log. A console error fails the browser test at teardown (`ERROR at teardown`) and names the message and the script URL. `infrastructure failure: ...` names the request that failed during the onboarding.
- `test_theme` failing with empty variables is a race between the stored theme and the reload, not a slow runner: a passing run takes about 6 s and a failing one stays empty for the whole 20 s. The test reloads up to three times with an 8 s poll each, and a failure prints the stored theme, the frontend's selected theme and the theme names it knows.
- A failure on `beta` or `dev` only, with `stable` green and no related change in the branch, is an upstream Home Assistant or frontend change: adapt the dashboard so it works on the new version (and still on stable); never mute or loosen a check. A failure on every channel is a repository bug.

### Offline Partial Check

Without podman, Chrome or network, the lifecycle steps, the validator and the assembly still run against empty folders under `build/`. This is a partial check: prepare is skipped, so render warns about missing components, and nothing boots.

```bash
# a fresh data folder
rm -rf build/offline && mkdir -p build/offline/data
# merge the configuration into the data folder, as container.sh does (the output folder must be empty; exit 2 is an error)
mise exec -- bash lifecycle/configuration.sh "$PWD/build/offline/data" "$PWD" vie "$PWD/build/offline/data"
# render the dashboard (exit 2 is an error; warns about the uninstalled components)
SITE=vie mise exec -- bash lifecycle/render.sh "$PWD/build/offline/data" "$PWD"
# the output rules with the CI size budget
mise exec -- python3 -I .ci/validate/validate_output.py build/offline/data/dashboard_generated --max-size-kb 1900
# the CI config folder and plan.json, as the gate builds them
cp .ci/secrets.yaml build/offline/data/secrets.yaml
PYTHONPATH="$PWD/scripts" mise exec -- python3 -P .ci/render/assemble.py --repo "$PWD" --data build/offline/data --ci build/offline/ci --info build/offline/info --site vie
```

A scratch copy of the repository for experiments must leave out `gcp-*.json`, `local.env`, `sites/*/configuration/secrets.yaml` and `.git`.

## Deploying

Merging to `main` is the deploy. git-sync (a sidecar in the pod that pulls the repository) follows `main`; when it pulls is set in the cluster apps repository, not here. The nightly run applies whatever git-sync has pulled by then; a branch push or a draft PR never reaches the pod. Times are Home Assistant's, Europe/Vienna.

### Nightly Run

At 00:01:10 the automation `System: Sync Configuration Start` runs `shell_command.sync_configuration`, which starts `/bin/sh /scripts/sync_configuration.sh run` detached. The wrapper (cluster apps repository) decrypts the secrets and calls `lifecycle/sync.sh run`. The steps (stage, compare, check, swap, marker), the `NO_RESTART` list and the env variables are under [Deploying in One Pass](README.md#deploying-in-one-pass) in `README.md`; the output is `sync.log` in the state folder. The pod start runs `sync.sh true` in the init container: the same deploy without REST calls, always exit 0.

- `run` always sets `input_datetime.sync_last_result` first, then restarts if `restart_needed` exists, so a failed post is retried by the next run; the restart is one POST of `homeassistant.restart` with the token, Home Assistant refuses it on an invalid config, and the failure notice follows.
- Without the token (secret `sync_ha_token`, or `SYNC_HA_TOKEN`), `run` logs the error and, when a restart is due, notifies to restart by hand.
- A usage error of `sync.sh` exits 2 and prints the usage; `true` ignores extra arguments with a warning.

Automations in `common/configuration/automation/system/sync_configuration.yaml`:

- `System: Sync Configuration Start`: at 00:01:10 (id `nightly`) runs `shell_command.sync_configuration`; at every Home Assistant start (id `start`) runs `shell_command.sync_configuration_started`, which deletes the marker because a start applies the files on disk.
- `System: Sync Configuration Watchdog`: at 00:46:10 notifies when the `timestamp` attribute of `input_datetime.sync_last_result` (`common/configuration/input_datetime/sync_configuration.yaml`) is not a number or is earlier than today's 00:01:10, with no tolerance; the 45 minutes cover the step limits (prepare 15, check 3), and the Vienna DST changes at 02:00 and 03:00 fall outside the window. The helper's initial value alarms too. The message ends "check the cluster wrapper, the secret sync_ha_token or the helper".

Both shell commands call the wrapper through `/bin/sh /scripts/sync_configuration.sh`. `.ci/render/nightly.sh` installs a stand-in wrapper so `started` runs in CI.

### The Check

- `check_config.sh` fails on a non-zero exit or an output line starting with `ERROR:`. The full log goes to `check_config.log` and, on failure, to stderr (the pod log).
- The notice holds at most 3 problem lines of the log: lines with `Authorization`, `Bearer` followed by a space, or `://user:pass@` are dropped, each line is cut at the first whitespace-delimited `got` (case-insensitive, the value voluptuous prints), the text after `password`, `token`, `secret` or `key` followed by `=` or `:` is redacted, and each line is cut to 160 characters.
- The default command runs under `timeout -k 10 <CHECK_CONFIG_TIMEOUT>` (default 180 s); exit codes 124, 137 and 143 read as "timed out or was killed". A timeout leaves the live tree untouched, so a change cannot deploy until the check finishes in time.
- `prepare.sh` runs under `timeout -k 10 <PREPARE_TIMEOUT>`, so a blackholed network cannot stall the start.
- Accepted gaps: components are installed live before the check, so a failed check does not undo a component update (a failed download or digest keeps the old version); a component-only change with a failed check gets no restart; a crash in the middle of the swap leaves a mixed tree until the next run, which puts the aside entries back first.

### State Files

- State folder (`STATE_PATH`, exported by the wrapper; default `<CONFIG_PATH>/.sync_state` with `CONFIG_PATH` `/config`): `sync.log` (output of the last nightly run), `sync.lock`, `check_config.log`, `<step>.err` (stderr of a step), `tree.manifest`, `tree.manifest.new` (temporary), `changes` (paths that `prepare.sh` reports), `restart_needed` (the marker) and the component state of `prepare.sh`.
- Config folder: `.sync_staging/` and `.sync_aside/` (temporary, during a deploy or swap).

### Running a Deploy by Hand

This needs the owner's approval for that action (`AGENTS.md`). After git-sync has the commit:

```bash
# the nightly flow now; it prints nothing, the output goes to sync.log in the state folder
kubectl exec <pod> -c home-assistant -- /bin/sh /scripts/sync_configuration.sh run
```

If no restart follows, read `sync.log` and `check_config.log`.

## Rolling Back

The wrapper calls `lifecycle/sync.sh` without a fallback, so a tree without it breaks the nightly run (exit 127 under `set -eu`) and the init container. Never revert the merge or the wrapper alone. Roll back with a forward-fix commit that restores the previous dashboard files and keeps `lifecycle/`.

Entities that only the reverted version generated stay in the entity registry as orphans (for example `sensor.dashboard_*`); delete them under Settings, Entities. The safety sensors keep their unique IDs across versions.

If Home Assistant is down or in recovery mode: fix forward as above, then delete the pod (`kubectl delete pod <pod>`, the owner's cluster access). A new pod re-runs every init container and git-sync clones the newest `main`; a revert alone is not enough, because Kubernetes retries only the failed init container and does not re-run git-sync. The owner's monitoring outside Home Assistant reports an outage.

## Known Pitfalls

| Symptom                                                 | Cause                                                                                                                        | Fix                                                                                                                                       |
| ------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| No dashboard loads at all, not even the default         | A card registers a frontend element twice (`vacuum-card`)                                                                    | Remove it from `components.yaml`; add cards one at a time                                                                                 |
| The render stops with "invalid config"                  | A typo or missing entry in `config.yaml`                                                                                     | Each listed problem names its YAML path                                                                                                   |
| A card shows "Custom element doesn't exist"             | A module failed to load or was omitted                                                                                       | Check the generator warnings and `components.yaml`; the gate fails on it                                                                  |
| A tablet shows the old dashboard                        | It has not checked the version yet                                                                                           | Reload once; it checks again when shown after 10 minutes                                                                                  |
| A renamed entity shows "no report" or an empty value    | The config still names the old ID; the gate cannot see it                                                                    | Search the repository for the old ID; the Tech Hub lists missing entities                                                                 |
| A room or the house reports "Safety groups missing"     | A generated group is empty or the package did not load                                                                       | Check `packages/dashboard_backend.yaml` and the group reload                                                                              |
| A JavaScript field breaks after a script change         | A missing semicolon between concatenated files, or `]]]`                                                                     | Run `mise run lint:js`; `boot.py` refuses `]]]`                                                                                           |
| "Status check incomplete" on every page                 | A registry rule throws (often a changed state shape)                                                                         | The browser console names the rule; the gate fails on it too                                                                              |
| New template entities never appear                      | `template:` included with `!include_dir_merge_named`                                                                         | Template files are lists: keep `!include_dir_merge_list`                                                                                  |
| `lovelace: mode: yaml` has no effect                    | Removed in Home Assistant 2026.8                                                                                             | Register dashboards under `dashboards:`; the key `lovelace` replaces the Overview                                                         |
| "Template loop detected", state and attributes disagree | A state-based template iterates its own domain                                                                               | Make it trigger-based                                                                                                                     |
| A value lags one update behind                          | The template reads `this`                                                                                                    | Compute every field from live states                                                                                                      |
| Today values `unknown` after deploying                  | New utility meters have no reading yet                                                                                       | Display sensors count unknown as 0; `utility_meter.calibrate` once                                                                        |
| `as_timestamp got invalid input 'None'`                 | A sun attribute is missing at startup                                                                                        | Pass a default: `as_timestamp(value, none)`                                                                                               |
| A notification is sent twice                            | A state trigger fires on every transition into the state                                                                     | `to` plus `not_from`; make the template sensor unavailable with its source                                                                |
| A device is listed as unavailable that is no problem    | A flaky diagnostic entity or an orphaned registry entry                                                                      | Add it to `ignore.entities` or a pattern                                                                                                  |
| The gate stops with "no entry for domain"               | A configured entity of a domain the CI fixture lacks                                                                         | Add the domain to `.ci/render/fixtures/attributes.yaml`                                                                                   |
| The gate stops with "no entry in fixtures/quiet.yaml"   | A new entity under `registry.pill`, `ups`, `washer` or `inverter`                                                            | Add its quiet state to `.ci/render/fixtures/quiet.yaml`                                                                                   |
| The gate stops with `list_sensors.<role> ... ignore`    | An `ignore` rule changed, so a seeded entity no longer fits its role                                                         | Change the entity under `list_sensors` in `attributes.yaml` or the rule                                                                   |
| The Watchdog alarms although the sync ran               | The secret `sync_ha_token` is missing or revoked, so the helper was not set; or the helper is missing; or the wrapper failed | Read `sync.log` and [Sync Token](README.md#sync-token); it alarms only if the nightly run failed or never ran, and then the alarm is real |

## Open Topics

Open ideas. Check here and under Design Decisions before proposing something; it may have been decided.

| Topic                                   | Status  | Notes                                                                                                                         |
| --------------------------------------- | ------- | ----------------------------------------------------------------------------------------------------------------------------- |
| Alert rules in the backend              | Planned | Move the registry rules to backend sensors together with notifications; this removes `registry.js` and its tests              |
| Sidebar contents for all users          | Parked  | Stored per user; no system setting. `custom-sidebar` would patch the frontend                                                 |
| `utility_meter/` include folder         | Future  | Worth it beyond the three energy meters                                                                                       |
| Start presence simulation automatically | Idea    | Turn it on when armed away, off when disarmed                                                                                 |
| Washing machine energy                  | Idea    | `sensor.lg_washer_energy` resets per run; could go into the Energy dashboard as a device                                      |
| Outdoor temperature from a station      | Idea    | The Overview temperature is a Met.no model value; Ecowitt North is a measurement                                              |
