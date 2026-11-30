"""Generated backend package: the Tech Hub list sensors, the safety sensors and the safety groups."""

import copy
import json
import uuid

from dashboard.schema import GROUP_NAMES, entity_ids

MISSING_SENSOR_ID = "dashboard_missing_entities"
UNAVAILABLE_SENSOR_ID = "dashboard_unavailable_devices"
UPDATES_SENSOR_ID = "dashboard_updates"

DEVICE_NAME = (
    "((device_attr(device, 'name_by_user') or device_attr(device, 'name')) if device else none) or s.name | string"
)

IGNORED = """\
{%- set platforms = PLATFORMS -%}
{%- set night = [] if is_state(SUN_ENTITY, 'above_horizon') else NIGHT_LIST -%}
{{ ENTITIES + ((platforms + night) | map('integration_entities') | sum(start=[])) }}
"""

MISSING = """\
{%- set ids = IDS -%}
{%- set existing = states | map(attribute='entity_id') | list -%}
{{ ids | reject('in', existing) | list }}
"""

# Entities of one device count once, named after the device, since the oldest outage.
UNAVAILABLE = """\
{%- set grace_minutes = GRACE_MINUTES -%}
{%- set limit = now().timestamp() - grace_minutes * 60 -%}
{%- set pattern = IGNORE_PATTERN -%}
{%- set restored_pattern = RESTORED_PATTERN -%}
{%- set ns = namespace(devices={}) -%}
{%- for s in states if s.state == 'unavailable' and s.entity_id not in ignored
    and not (s.entity_id | regex_match(pattern))
    and not (s.attributes.get('restored') and s.entity_id | regex_match(restored_pattern))
    and s.last_changed.timestamp() < limit -%}
  {%- set device = device_id(s.entity_id) -%}
  {%- set key = device or s.entity_id -%}
  {%- set name = DEVICE_NAME -%}
  {%- set known = ns.devices.get(key) -%}
  {%- set since = s.last_changed.isoformat() -%}
  {%- set entry = {'name': name, 'entities': (known['entities'] if known else 0) + 1,
      'since': ([known['since'], since] | min) if known else since} -%}
  {%- set ns.devices = ns.devices | combine({key: entry}) -%}
{%- endfor -%}
{{ ns.devices.values() | sort(attribute='since') | list }}
"""

# the house sensor reads the generated groups; an empty one means a configuration error,
# so the pill says so in orange instead of reporting "All clear" while checking nothing
HOUSE_ALARM = "is_state(ALARM, 'triggered') or expand(SMOKE, LEAK) | selectattr('state', 'eq', 'on') | list | count > 0"
HOUSE_MISSING = "(expand(SMOKE) | count == 0 or expand(LEAK) | count == 0 or expand(DOORS) | count == 0)"
HOUSE_ICON = (
    "{% if HOUSE_ALARM %}mdi:alert"
    " {% elif HOUSE_MISSING %}mdi:shield-alert-outline"
    " {% elif expand(DOORS) | selectattr('state', 'eq', 'on') | list | count > 0 %}mdi:door-open"
    " {% else %}mdi:shield-check{% endif %}"
)
HOUSE_SUMMARY = (
    "{% set smoke = expand(SMOKE) | selectattr('state', 'eq', 'on') | list | count %}"
    " {% set leak = expand(LEAK) | selectattr('state', 'eq', 'on') | list | count %}"
    " {% set open = expand(DOORS) | selectattr('state', 'eq', 'on') | list | count %}"
    " {% if is_state(ALARM, 'triggered') %}Alarm triggered"
    " {% elif smoke > 0 %}Smoke detected"
    " {% elif leak > 0 %}Water leak"
    " {% elif HOUSE_MISSING %}Safety groups missing"
    " {% elif open > 0 %}{{ open }} door/window open"
    " {% else %}All clear{% endif %}"
)
ALERT_TEXTS = {"smoke": "Smoke detected", "leak": "Water leak"}
MOTION_TEXT = "Motion while armed"
CLEAR_TEXT = "All clear"
# seeds the unique ID of a safety sensor whose config gives none
SAFETY_NAMESPACE = uuid.UUID("5b0f4a52-6c1e-4d0a-9f3e-2a7c8d1e6b90")

UPDATES = """\
{%- set ns = namespace(items=[]) -%}
{%- for s in states.update if s.state == 'on' and s.entity_id not in ignored -%}
  {%- set ns.items = ns.items + [{'name': s.name, 'entity': s.entity_id,
      'installed': s.attributes.get('installed_version'),
      'latest': s.attributes.get('latest_version')}] -%}
{%- endfor -%}
{{ ns.items | sort(attribute='name') | list }}
"""


def _fill(template: str, **values: str) -> str:
    """Replace the upper-case placeholders of a Jinja template with literal values.

    template: the Jinja text
    values: placeholder name to the text that replaces it
    """
    for name, text in values.items():
        if name not in template:
            raise ValueError(f"placeholder {name} is not in the template")
        template = template.replace(name, text)
    return template.strip()


def _pattern(patterns: list[str]) -> str:
    """Return one regular expression, as a Jinja string literal, that matches when any pattern does.

    An empty list gives an expression that never matches.

    patterns: regular expressions matched from the start of an entity ID
    """
    joined = "|".join(f"(?:{pattern})" for pattern in patterns) or "(?!)"
    return json.dumps(joined)


def _sensor(name: str, unique_id: str, variable: str, attribute: str, cap: int) -> dict:
    """Return one list sensor: the state counts the list, the attribute holds its first items.

    name: the display name
    unique_id: the unique ID, also the entity ID suffix
    variable: the trigger variable that holds the list
    attribute: the attribute name of the capped list
    cap: the number of list items kept
    """
    return {
        "name": name,
        "unique_id": unique_id,
        "default_entity_id": f"sensor.{unique_id}",
        "state": f"{{{{ {variable} | count }}}}",
        "attributes": {attribute: f"{{{{ {variable}[:{cap}] }}}}"},
    }


def _quoted(entity: str) -> str:
    """Return an entity ID as a Jinja string literal; entity IDs hold no quotes.

    entity: a validated entity ID
    """
    return f"'{entity}'"


def _any_on(entities: list[str]) -> str:
    """Return a Jinja test that is true while one of the entities is on.

    entities: the entity IDs
    """
    listed = ", ".join(_quoted(entity) for entity in entities)
    return f"[{listed}] | select('is_state', 'on') | list | count > 0"


def _is_on(entity: str) -> str:
    """Return a Jinja test that is true while the entity is on.

    entity: the entity ID
    """
    return f"is_state({_quoted(entity)}, 'on')"


def _armed_motion(entities: list[str], alarm: str) -> str:
    """Return a Jinja test that is true while one of the motion sensors is on and the alarm is armed away.

    entities: the motion sensor entity IDs
    alarm: the alarm panel entity ID
    """
    motion = _is_on(entities[0]) if len(entities) == 1 else f"({_any_on(entities)})"
    return f"{motion} and is_state({_quoted(alarm)}, 'armed_away')"


def _choose(branches: list[tuple[str, str]], last: str) -> str:
    """Return a Jinja if chain that prints the text of the first true test, else the last text.

    branches: pairs of a Jinja test and its text, in priority order
    last: the text when no test is true
    """
    parts = [f"{{% {'if' if index == 0 else 'elif'} {test} %}}{text}" for index, (test, text) in enumerate(branches)]
    parts.append(f"{{% else %}}{last}{{% endif %}}" if parts else last)
    return " ".join(parts)


def _unique_id(given: str | None, seed: str) -> str:
    """Return the configured unique ID, or one derived from the seed that stays the same on every run.

    given: the configured unique ID or None
    seed: a name unique among the safety sensors
    """
    return given or str(uuid.uuid5(SAFETY_NAMESPACE, seed))


def _safety_sensor(name: str, entity: str, unique_id: str, state: str, icon: str, summary: str) -> dict:
    """Return one template binary sensor of the safety device class.

    name: the display name
    entity: the entity ID
    unique_id: the unique ID that ties it to the entity registry
    state: the state template
    icon: the icon template
    summary: the template of the summary attribute
    """
    return {
        "unique_id": unique_id,
        "name": name,
        "default_entity_id": entity,
        "device_class": "safety",
        "state": state,
        "icon": icon,
        "attributes": {"summary": summary},
    }


def house_safety(config: dict) -> dict:
    """Return the house safety sensor, which reads the generated safety groups.

    config: an expanded config
    """
    pill = config["registry"]["pill"]
    house = config["house"]
    alarm, smoke, leak, doors = (_quoted(pill[key]) for key in ("alarm", "smoke", "leak", "doors"))
    alarming = _fill(HOUSE_ALARM, ALARM=alarm, SMOKE=smoke, LEAK=leak)
    missing = _fill(HOUSE_MISSING, SMOKE=smoke, LEAK=leak, DOORS=doors)
    return _safety_sensor(
        "House: Safety Status",
        house["safety"],
        _unique_id(house.get("safety_unique_id"), "house"),
        _fill("{{ HOUSE_ALARM }}", HOUSE_ALARM=alarming),
        _fill(HOUSE_ICON, HOUSE_ALARM=alarming, HOUSE_MISSING=missing, DOORS=doors),
        _fill(HOUSE_SUMMARY, HOUSE_MISSING=missing, ALARM=alarm, SMOKE=smoke, LEAK=leak, DOORS=doors),
    )


def room_safety(config: dict, room: dict) -> dict:
    """Return the safety sensor of a room, built from its status rows and its motion sensors armed away.

    The state is on while a smoke or leak row or an armed motion sensor alarms; the summary
    names the first alarm in the order smoke, leak, motion, then the first open contact.

    config: an expanded config
    room: a room of an expanded config
    """
    registry = config["registry"]
    rows = room["status"]
    alarms = [row for kind in ALERT_TEXTS for row in rows if row["kind"] == kind]
    contacts = [row for row in rows if row["kind"] == "contact"]
    motion = room.get("armed_motion", [])
    tests = [_any_on([row["entity"] for row in alarms])] if alarms else []
    if motion:
        tests.append(_armed_motion(motion, registry["pill"]["alarm"]))
    alarm = " or ".join(tests)
    icons = [(alarm, "mdi:alert")] if alarm else []
    if contacts:
        icons.append((_any_on([row["entity"] for row in contacts]), "mdi:door-open"))
    texts = [(_is_on(row["entity"]), row.get("alert", ALERT_TEXTS[row["kind"]])) for row in alarms]
    if motion:
        texts.append((_armed_motion(motion, registry["pill"]["alarm"]), MOTION_TEXT))
    texts += [
        (
            _is_on(row["entity"]),
            row.get("alert", f"{registry['doors'][row['entity']]['name']} open"),
        )
        for row in contacts
    ]
    return _safety_sensor(
        f"{room['name']}: Safety Status",
        room["safety"],
        _unique_id(room.get("safety_unique_id"), f"room:{room['id']}"),
        f"{{{{ {alarm or 'false'} }}}}",
        _choose(icons, "mdi:shield-check"),
        _choose(texts, CLEAR_TEXT),
    )


def safety_groups(config: dict) -> dict:
    """Return the safety groups by object ID: smoke and leak sensors of the registry, and its doors.

    config: an expanded config
    """
    registry = config["registry"]
    members = {
        kind: [item["entity"] for item in registry["safety"] if item["kind"] == registry["kinds"][kind]]
        for kind in ("smoke", "leak")
    }
    members["doors"] = list(registry["doors"])
    return {
        registry["pill"][key].split(".", 1)[1]: {
            "name": GROUP_NAMES[key],
            "entities": entities,
        }
        for key, entities in members.items()
    }


def safety_entities(config: dict) -> dict[str, list[str]]:
    """Return the entity IDs of the generated safety sensors and of the generated safety groups.

    config: an expanded config
    """
    pill = config["registry"]["pill"]
    return {
        "sensors": [config["house"]["safety"], *(room["safety"] for room in config["rooms"])],
        "groups": [pill[key] for key in GROUP_NAMES],
    }


def ignored_entities(config: dict) -> list[str]:
    """Return the entities the lists skip: the configured ones and every safety sensor.

    A smoke or leak sensor that goes silent is reported by the alert registry as "no report",
    so it must not show up a second time as an unavailable device.

    config: an expanded config
    """
    safety = [item["entity"] for item in config["registry"]["safety"]]
    return list(dict.fromkeys([*config["ignore"]["entities"], *safety]))


def package(config: dict) -> dict:
    """Return the package with the trigger-based list sensors, the safety sensors and the safety groups.

    The missing entities sensor has its own trigger block, so an error in one of the
    list templates cannot freeze it. The safety sensors are state-based and update at once.

    config: an expanded config
    """
    thresholds = config["thresholds"]
    ignore = config["ignore"]
    cap = thresholds["list_cap"]
    triggers = [
        {
            "trigger": "time_pattern",
            "minutes": f"/{thresholds['list_interval_minutes']}",
        },
        {"trigger": "homeassistant", "event": "start"},
        {"trigger": "event", "event_type": "event_template_reloaded"},
    ]
    variables = {
        "ignored": _fill(
            IGNORED,
            ENTITIES=json.dumps(ignored_entities(config)),
            PLATFORMS=json.dumps(ignore["platforms"]),
            NIGHT_LIST=json.dumps(ignore.get("night_platforms", [])),
            SUN_ENTITY=json.dumps(config["registry"]["pill"]["sun"]),
        ),
        "unavailable": _fill(
            UNAVAILABLE,
            GRACE_MINUTES=str(thresholds["grace_minutes"]),
            IGNORE_PATTERN=_pattern(ignore.get("patterns", [])),
            RESTORED_PATTERN=_pattern(ignore.get("restored_patterns", [])),
            DEVICE_NAME=DEVICE_NAME,
        ),
        "updates": UPDATES.strip(),
    }
    lists = [
        (
            "Dashboard Unavailable Devices",
            UNAVAILABLE_SENSOR_ID,
            "unavailable",
            "devices",
        ),
        ("Dashboard Updates", UPDATES_SENSOR_ID, "updates", "updates"),
    ]
    # copies, so the YAML dump has no anchors and aliases
    return {
        "template": [
            {
                "triggers": copy.deepcopy(triggers),
                "variables": {"missing": _fill(MISSING, IDS=json.dumps(entity_ids(config)))},
                "sensor": [
                    _sensor(
                        "Dashboard Missing Entities",
                        MISSING_SENSOR_ID,
                        "missing",
                        "entities",
                        cap,
                    )
                ],
            },
            {
                "triggers": copy.deepcopy(triggers),
                "variables": variables,
                "sensor": [_sensor(*entry, cap) for entry in lists],
            },
            {
                "binary_sensor": [
                    house_safety(config),
                    *(room_safety(config, room) for room in config["rooms"]),
                ]
            },
        ],
        "group": safety_groups(config),
    }
