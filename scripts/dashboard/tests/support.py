"""Helpers that find parts of the real config by property, so the tests survive edits of the config."""

from pathlib import Path

import yaml

from dashboard.schema import expand, validate

CONFIG_PATH = Path(__file__).resolve().parents[3] / "sites" / "vie" / "dashboard" / "config.yaml"


def real_config() -> dict:
    """Return a fresh copy of the real dashboard config, as written."""
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def expanded_config() -> dict:
    """Return a fresh copy of the real dashboard config, validated and with the derived values, as the views read it."""
    config = real_config()
    validate(config)
    return expand(config)


def room_with(config: dict, *keys: str) -> dict:
    """Return the first room that has a non-empty value for every key.

    config: the dashboard config
    keys: room keys such as plugs or batteries
    """
    return next(room for room in config["rooms"] if all(room.get(key) for key in keys))


def room_named(config: dict, name: str) -> dict:
    """Return the room with this name.

    config: the dashboard config
    name: the room name
    """
    return next(room for room in config["rooms"] if room["name"] == name)


def index_of(config: dict, room: dict) -> int:
    """Return the position of a room, which the problem texts name as rooms[n].

    config: the dashboard config
    room: a room of the config
    """
    return next(i for i, other in enumerate(config["rooms"]) if other is room)


def smoke_item(config: dict) -> dict:
    """Return the first smoke detector of the registry.

    config: the dashboard config
    """
    kind = config["registry"]["kinds"]["smoke"]
    return next(item for item in config["registry"]["safety"] if item["kind"] == kind)


def other_room(config: dict, room: dict) -> dict:
    """Return the first room that is not the given one.

    config: the dashboard config
    room: a room of the config
    """
    return next(other for other in config["rooms"] if other is not room)


def add_room(config: dict, room_id: str, name: str) -> dict:
    """Append a room with only the required keys, as the add-a-room recipe writes it, and return it.

    config: the dashboard config as written
    room_id: the room id
    name: the room name
    """
    room = {"id": room_id, "name": name, "icon": "mdi:book", "color": "green"}
    config["rooms"].append(room)
    return room


def add_plug(room: dict, name: str, entity: str) -> dict:
    """Append a plug, as the add-a-plug recipe writes it, and return it.

    room: a room of the config as written
    name: the plug name
    entity: the switch of the plug, whose object ID names the power and fault sensors
    """
    plug = {"name": name, "entity": entity, "toggle": True, "icon": "mdi:lamp", "color": "amber", "energy": True}
    room.setdefault("plugs", []).append(plug)
    return plug


def add_smoke_detector(config: dict, room: dict, base: str) -> dict:
    """Register a smoke detector in a room, as the add-a-smoke-detector recipe writes it, and return the registry entry.

    The room gets the status row and the battery the cross-checks ask for.

    config: the dashboard config as written
    room: a room of that config
    base: the object ID prefix of the detector's entities
    """
    item = {
        "name": f"{room['name']} smoke detector",
        "room": room["name"],
        "kind": config["registry"]["kinds"]["smoke"],
        "last": f"sensor.{base}_last_seen",
        "entity": f"binary_sensor.{base}_smoke_detected",
        "zwave": {"name": f"{room['name']} smoke", "status": f"sensor.{base}_node_status"},
    }
    config["registry"]["safety"].append(item)
    room.setdefault("status", []).append({"kind": "smoke", "name": "Smoke detector", "entity": item["entity"]})
    room.setdefault("batteries", []).append(f"sensor.{base}_battery")
    return item


def move_washer(config: dict, room: dict) -> dict:
    """Move the washer device into another room, as a site with its washer elsewhere writes it, and return it.

    config: the dashboard config as written
    room: the new room of the washer
    """
    for other in config["rooms"]:
        washers = [d for d in other.get("devices", []) if d["kind"] == "washer"]
        if washers:
            other["devices"] = [d for d in other["devices"] if d["kind"] != "washer"]
            if not other["devices"]:
                other.pop("devices")
            room.setdefault("devices", []).append(washers[0])
            return washers[0]
    raise LookupError("no washer device in the config")
