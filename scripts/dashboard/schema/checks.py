"""Validation: the spec check, then the cross-checks of facts the config states in two places."""

from typing import Any

from dashboard.schema.derive import expand
from dashboard.schema.spec import CONFIG

ENERGY_TAB = "Energy"
RESERVED_ROOM_IDS = ("overview", "energy", "attention")
SAFETY_STATUS_KINDS = ("smoke", "leak")
# the safety groups by pill key; the schema owns it, the backend names the group sensors with it
GROUP_NAMES = {
    "smoke": "Safety: Smoke Detectors",
    "leak": "Safety: Water Leak Sensors",
    "doors": "Safety: Doors and Windows",
}


class SchemaException(Exception):
    """Raised with every problem found in the config, one per line."""

    def __init__(self, problems: list[str]):
        """Keep the problem list.

        problems: readable messages, each starting with the YAML path
        """
        super().__init__("\n".join(problems))
        self.problems = problems


def validate(config: Any) -> None:
    """Validate a parsed config and raise with every problem found.

    config: the parsed YAML document
    """
    problems: list[str] = []
    CONFIG.check(config, "config", problems)
    if not problems:
        seen = set()
        for index, room in enumerate(config["rooms"]):
            if room["id"] in seen:
                problems.append(f"config.rooms[{index}].id: duplicate room id {room['id']!r}")
            seen.add(room["id"])
    if not problems:
        problems.extend(_maint_problems(config))
    if not problems:
        expanded = expand(config)
        problems.extend(_name_problems(expanded))
        problems.extend(_safety_problems(expanded))
        problems.extend(_room_problems(expanded))
        problems.extend(_generated_problems(expanded))
    if problems:
        raise SchemaException(problems)


def _name_problems(config: dict) -> list[str]:
    """Return a problem for each room name in the registry that names no room or tab.

    Such a name silently drops the alerts of that room.

    config: an expanded config
    """
    registry = config["registry"]
    names = {room["name"] for room in config["rooms"]} | set(registry["tabs"].values()) | {ENERGY_TAB}
    named = [("frontdoor_room", registry["frontdoor_room"])]
    named += [(f"safety[{i}].room", x["room"]) for i, x in enumerate(registry["safety"])]
    named += [(f"doors.{k}.rooms", r) for k, v in registry["doors"].items() for r in v["rooms"]]
    named += [(f"motion.{k}", v) for k, v in registry["motion"].items()]
    named += [(f"faults[{i}].room", x["room"]) for i, x in enumerate(registry["faults"])]
    named += [("inverter.room", registry["inverter"]["room"])]
    problems = [
        f"config.registry.{where}: {name!r} is no room name or tab, known: {', '.join(sorted(names))}"
        for where, name in named
        if name not in names
    ]
    if registry["inverter"]["room"] != ENERGY_TAB:
        problems.append(f"config.registry.inverter.room: expected {ENERGY_TAB!r}, the name of the Energy view")
    return problems


def _safety_problems(config: dict) -> list[str]:
    """Return the problems of the safety sensors: registry and room status rows must agree.

    Every smoke or leak sensor of the registry has a status row of its kind in its room and the
    other way round; a contact row is a door of the registry listed for that room and the other
    way round. The Tech Hub needs at least one Z-Wave node.

    config: an expanded config
    """
    registry = config["registry"]
    labels = {label: kind for kind, label in registry["kinds"].items()}
    problems = []
    registered = {}
    for index, item in enumerate(registry["safety"]):
        where = f"config.registry.safety[{index}]"
        if item["kind"] not in labels:
            problems.append(f"{where}.kind: expected one of {', '.join(labels)} (registry.kinds), got {item['kind']!r}")
        if item["entity"] in registered:
            problems.append(f"{where}.entity: {item['entity']} is listed twice")
        registered[item["entity"]] = (labels.get(item["kind"]), item["room"])
    rows = {
        (row["entity"], row["kind"], room["name"])
        for room in config["rooms"]
        for row in room["status"]
        if row["kind"] in SAFETY_STATUS_KINDS
    }
    for entity, (kind, room) in registered.items():
        if kind and (entity, kind, room) not in rows:
            problems.append(f"config.registry.safety: {entity} has no {kind} status row in room {room!r}")
    for entity, kind, room in sorted(rows):
        if registered.get(entity) != (kind, room):
            problems.append(
                f"config.rooms: {kind} status row {entity} of {room!r} "
                f"is no {kind} entry of registry.safety for that room"
            )
    doors = registry["doors"]
    contacts = {
        (row["entity"], room["name"]) for room in config["rooms"] for row in room["status"] if row["kind"] == "contact"
    }
    listed = {(entity, room) for entity, door in doors.items() for room in door["rooms"]}
    rooms = {room["name"] for room in config["rooms"]}
    problems += [
        f"config.rooms: contact status row {entity} of {room!r} is no door of registry.doors for that room"
        for entity, room in sorted(contacts - listed)
    ]
    problems += [
        f"config.registry.doors.{entity}: room {room!r} has no contact status row for it"
        for entity, room in sorted(listed - contacts)
        if room in rooms
    ]
    if not config["tech"]["zwave"]:
        problems.append("config.registry.safety: no entry has a zwave node, the Tech Hub shows a Z-Wave card")
    return problems


def _room_problems(config: dict) -> list[str]:
    """Return the problems of single rooms: reserved ids, device counts, motion while armed and batteries.

    config: an expanded config
    """
    rooms = config["rooms"]
    registry = config["registry"]
    motion = registry["motion"]
    problems = [
        f"config.rooms[{i}].id: {room['id']!r} is the path of another view"
        for i, room in enumerate(rooms)
        if room["id"] in RESERVED_ROOM_IDS
    ]
    problems += [
        f"config.rooms[{i}].devices: at most one {kind} device per room, the page shows one"
        for i, room in enumerate(rooms)
        for kind in ("printer", "vacuum")
        if [d["kind"] for d in room.get("devices", [])].count(kind) > 1
    ]
    washers = [d for room in rooms for d in room.get("devices", []) if d["kind"] == "washer"]
    if len(washers) != 1:
        problems.append(
            f"config.rooms: expected exactly one washer device, the alert registry reads it, got {len(washers)}"
        )
    problems += [
        f"config.rooms[{i}].armed_motion: {entity} is no motion sensor of registry.motion for {room['name']!r}"
        for i, room in enumerate(rooms)
        for entity in room.get("armed_motion", [])
        if motion.get(entity) != room["name"]
    ]
    monitored = {
        row["entity"]
        for room in rooms
        if room.get("batteries")
        for row in room["status"]
        if row["kind"] in (*SAFETY_STATUS_KINDS, "contact")
    }
    problems += [
        f"config.rooms: {entity} has no status row in a room that lists a battery, add a battery to that room"
        for entity in dict.fromkeys([item["entity"] for item in registry["safety"]] + list(registry["doors"]))
        if entity not in monitored
    ]
    owner = {}
    for i, room in enumerate(rooms):
        for entity in room.get("batteries", []):
            if entity in owner:
                problems.append(f"config.rooms[{i}].batteries: {entity} is listed in rooms[{owner[entity]}] already")
            owner.setdefault(entity, i)
    return problems


def _generated_problems(config: dict) -> list[str]:
    """Return the problems of the generated safety sensors and groups.

    The sensors need distinct binary sensor entity IDs and unique IDs; the groups need distinct
    group entity IDs and at least one member each, else the house sensor reports missing groups.

    config: an expanded config
    """
    house = config["house"]["safety"]
    problems = []
    if not house.startswith("binary_sensor."):
        problems.append(f"config.house.safety: expected a binary_sensor entity ID, got {house!r}")
    problems += [
        f"config.rooms[{i}].id: its safety sensor {room['safety']} is the house safety sensor"
        for i, room in enumerate(config["rooms"])
        if room["safety"] == house
    ]
    unique_ids = [config["house"].get("safety_unique_id")]
    unique_ids += [room.get("safety_unique_id") for room in config["rooms"]]
    given = [uid for uid in unique_ids if uid]
    problems += [
        f"config: safety_unique_id {uid} is used twice"
        for uid in sorted({uid for uid in given if given.count(uid) > 1})
    ]
    registry = config["registry"]
    pill = registry["pill"]
    groups = [pill[key] for key in GROUP_NAMES]
    for key in GROUP_NAMES:
        if not pill[key].startswith("group."):
            problems.append(
                f"config.registry.pill.{key}: expected a group entity ID, "
                f"the generator writes that group, got {pill[key]!r}"
            )
        if groups.count(pill[key]) > 1:
            problems.append(f"config.registry.pill.{key}: {pill[key]} names another group too")
    kinds = {item["kind"] for item in registry["safety"]}
    for key in ("smoke", "leak"):
        if registry["kinds"][key] not in kinds:
            problems.append(
                f"config.registry.safety: no {registry['kinds'][key]!r} entry, the group {pill[key]} would be empty"
            )
    if not registry["doors"]:
        problems.append(f"config.registry.doors: no door, the group {pill['doors']} would be empty")
    return problems


def _maint_problems(config: dict) -> list[str]:
    """Return a problem for each maintenance row of a device that lacks the key its kind needs.

    config: a config that passed the spec check
    """
    needs = {"flag": "value", "bad": "ok"}
    return [
        f"config.rooms[{i}].devices[{j}].maint[{k}].{needs[row['kind']]}: missing, required for kind {row['kind']}"
        for i, room in enumerate(config["rooms"])
        for j, device in enumerate(room.get("devices", []))
        for k, row in enumerate(device.get("maint", []))
        if row["kind"] in needs and needs[row["kind"]] not in row
    ]
