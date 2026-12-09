# Backend Sensors

The template entities behind the dashboard: the ones the generator writes into `packages/dashboard_backend.yaml`, and the hand-written ones in `sites/vie/configuration/`. The dashboard itself is described in [`DASHBOARD.md`](../DASHBOARD.md).

## Generated List Sensors

`scripts/dashboard/backend.py` writes two trigger-based template blocks: one holds `sensor.dashboard_missing_entities`, the other `sensor.dashboard_unavailable_devices` and `sensor.dashboard_updates`. Both run every `thresholds.list_interval_minutes`, at start and on `event_template_reloaded`.

| Entity                                 | State                                           | Attribute                                  |
| -------------------------------------- | ----------------------------------------------- | ------------------------------------------ |
| `sensor.dashboard_missing_entities`    | Configured entity IDs that do not exist         | `entities`                                 |
| `sensor.dashboard_unavailable_devices` | Devices unavailable longer than `grace_minutes` | `devices`: name, entities, since           |
| `sensor.dashboard_updates`             | Update entities that are on                     | `updates`: name, entity, installed, latest |

- The state is the full count; the attribute holds the first `list_cap` items. `tech.row_cap` limits the rows the Tech Hub draws before "+N more".
- Entities of one device count once, named after the device, with the oldest outage as a raw ISO timestamp.
- The missing-entities sensor has its own block, so an error in a list template cannot freeze it. Right after a start it can list entities of integrations that are still loading.
- The recorder excludes `sensor.dashboard_*` (`RECORDER_GLOB` must match `common/configuration/configuration.yaml`).
- The integration error list is not a sensor: `js/tech.js` reads `config_entries/get` (admin only) and caches it for 5 minutes.

## Generated Safety Sensors and Groups

| Entity                               | Built from                                                                            |
| ------------------------------------ | ------------------------------------------------------------------------------------- |
| `binary_sensor.house_safety_status`  | Alarm panel triggered, or a member of the smoke or leak group on                      |
| `binary_sensor.<room>_safety_status` | The room's smoke and leak rows, its `armed_motion` while armed away, its contact rows |
| `group.safety_smoke_detectors`       | `registry.safety` entries of kind `Smoke detector`                                    |
| `group.safety_water_leak_sensors`    | `registry.safety` entries of kind `Leak sensor`                                       |
| `group.safety_doors_and_windows`     | `registry.doors`                                                                      |

- Device class `safety`: on means unsafe. Icon `mdi:alert` for an alarm, `mdi:door-open` for an open contact, else `mdi:shield-check`.
- `attributes.summary` names the first alarm in the order smoke, leak, armed motion, then the first open contact, else exactly `All clear`. A sensor that is off with another summary is an attention item, so the text must stay byte-identical. Rows of one kind are named in their config order: when both Hallways smoke detectors alarm, the entrance one is named first (the old hand-written sensor named the hallway one first; a deliberate change).
- Contacts never turn a sensor on; a room with only contacts (Garden) has the state `false` and turns orange through its summary only.
- The house sensor counts open doors (`2 door/window open`) and reports `Safety groups missing` while a group is empty, so it never says "All clear" while checking nothing. A real alarm still wins.

## A/C Status

`template/ac_status.yaml` defines `sensor.house_ac_status` over every `climate` entity, so a new air conditioner needs no list. State: running units (any state but `off`, `unavailable`, `unknown`). Attributes: `summary` (`1 cooling · 1 heating`, or `All AC off`; `heat_cool` reads as auto) and an icon by mode. Never use `this` in these templates (it lags one update), and never let a state-based template iterate its own domain ("Template loop detected").

## Energy

`packages/energy.yaml` holds three daily utility meters (a package because `utility_meter` has no include folder); `template/energy.yaml` derives the display sensors.

| Entity                        | What                         | Source                                             |
| ----------------------------- | ---------------------------- | -------------------------------------------------- |
| `sensor.solar_energy_today`   | Daily meter, Wh              | `sensor.pv_inverter_energy_total_fronius_inverter` |
| `sensor.grid_import_today`    | Daily meter, kWh             | `sensor.energy_meter_tpi`                          |
| `sensor.grid_export_today`    | Daily meter, kWh             | `sensor.energy_meter_tpo`                          |
| `sensor.solar_produced_today` | Produced today, kWh          | solar meter / 1000                                 |
| `sensor.grid_exported_today`  | Exported today, kWh          | export meter                                       |
| `sensor.grid_imported_today`  | Imported today, kWh          | import meter                                       |
| `sensor.solar_own_use_power`  | Own use now, W               | solar power minus export power, never below 0      |
| `sensor.solar_own_use_today`  | Own use today, kWh           | produced minus exported, never below 0             |
| `sensor.house_power`          | House consumption now, W     | own use power plus `sensor.energy_meter_p`         |
| `sensor.house_consumed_today` | House consumption today, kWh | own use today plus imported today                  |

- The meters use the sources of the Energy dashboard, so the values match it.
- Daily meters, not the devices' day counters: the inverter's counter is unavailable at night, and the meters reset together at local midnight.
- A meter that is `unknown` counts as 0 (nothing counted yet); `unavailable` makes the display sensor unavailable, so a broken meter is never hidden behind a 0.
- Meters restore their value across restarts; they start from zero only when created or when their `unique_id` changes, so never change those IDs. New meters can be filled once with `utility_meter.calibrate`.

## Washing Machine

`template/washing_machine.yaml` turns the LG integration's raw entities into what the dashboard and the notifications use.

| Entity                                 | What                                                                                |
| -------------------------------------- | ----------------------------------------------------------------------------------- |
| `sensor.washing_machine_phase`         | The raw status grouped into a phase; the only place the raw values are listed       |
| `sensor.washing_machine_status`        | Status text ("Washing · 11 min left") with `color`, `overview` and an icon by phase |
| `sensor.washing_machine_end_time`      | When the cycle ends; trigger-based                                                  |
| `binary_sensor.washing_machine_active` | On while running, paused or in error                                                |

| Phase     | Raw status                                                                                        |
| --------- | ------------------------------------------------------------------------------------------------- |
| running   | Detecting, Washing, Rinsing, Spinning, Drying, Cool down, Rinse hold, Refreshing, Steam softening |
| paused    | Paused                                                                                            |
| error     | Error, or `binary_sensor.lg_washer_error` on                                                      |
| scheduled | Delayed                                                                                           |
| finished  | End                                                                                               |
| idle      | Anything else, including a new value after an integration update                                  |

- `overview` (attribute of `sensor.washing_machine_status`) is the text of the pill, the popup and the washer tile: "Washing · 11 min left · done at 17:40 · 40 °C". The remaining time appears only while the machine reports one, and not in the error phase.
- The phase sensor is unavailable while the integration is, so a recovery does not look like a new cycle to the notifications (`not_from: unavailable`).
- The end time is recalculated only when the remaining time or the phase changes: it stays steady during the countdown and follows the machine's re-estimates.
- Settings are shown only while a cycle is active; course and doses keep the last run's values.
- `automation/utility_room/washing_machine.yaml` sends Started, Completed and Error to ntfy, triggered on the phase sensor with `to` and `not_from`. Started waits up to 3 minutes for temperature, spin and remaining time, then 60 s, because the machine first reports an estimate of about 52 minutes. Error waits up to 1 minute for the message, which carries the code in brackets ("Water drain error (OE)").
- No energy figure: the machine's counter resets per run and is not metered.

## Weather

The dashboard reads `weather.home` (Met.no); `template/weather.yaml` adds what the entity lacks.

| Entity                             | What                                                                     |
| ---------------------------------- | ------------------------------------------------------------------------ |
| `sensor.weather_today_low`         | Today's low from the daily forecast                                      |
| `sensor.weather_today_high`        | Today's high                                                             |
| `sensor.weather_updated`           | When any value of `weather.home` last changed                            |
| `binary_sensor.weather_data_stale` | On after 90 minutes without a change, or while the entity is unavailable |

- Met.no is a forecast service: its current values are the model's values for this hour, so the page says "Updated", never "Measured".
- The age comes from `last_updated` (any attribute change); `last_changed` follows only the condition.
- Forecasts must be requested with `weather.get_forecasts`, so low and high are trigger-based (entity change, every 30 minutes, template reload) and keep their last value when a request fails. Today's entry is found by its local date; without one the sensors are unknown.

## Entity Patterns of This Installation

| Kind             | Pattern                                                                                                                          |
| ---------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| Lights           | `switch.fs*_1`, `switch.fds*_*` (relay modules)                                                                                  |
| Room climate     | `sensor.<room>_<room>_temperature_humidity_temperature` and `_humidity`                                                          |
| Smoke            | `binary_sensor.ass<N>_smoke_detected`, `sensor.ass<N>_battery`, `sensor.ass<N>_last_seen`                                        |
| Leak             | `binary_sensor.ffs1_water_alarm_water_leak_detected`, `binary_sensor.ffs2_water_leak_detected`, `sensor.ffs<N>_battery_level`    |
| Motion           | `binary_sensor.fms<N>_home_security_motion_detection`, `binary_sensor.ring_rms1`, `binary_sensor.living_room_ring_motion_sensor` |
| Contacts         | `binary_sensor.ring_rcs<N>`, `sensor.ring_rcs<N>_*_battery`                                                                      |
| Weather stations | `sensor.ecowitt_temp<N>`, `sensor.ecowitt_humidity<N>`, `binary_sensor.ecowitt_batt<N>` (1 South, 2 North)                       |

Never use the temperatures of air conditioners, leak or smoke detectors for room climate.
