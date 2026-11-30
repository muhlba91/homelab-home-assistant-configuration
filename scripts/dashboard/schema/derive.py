"""The values the generator derives from the config, so the config states each fact once."""

import copy

from dashboard.schema.entities import PLUG_FAULT_TITLES, PLUG_FAULTS

SUMMARY_NAME = "Safety"


def _capitalized(text: str) -> str:
    """Return the text with its first letter in upper case.

    text: a lowercase phrase like clean strainer
    """
    return text[:1].upper() + text[1:]


def room_safety(room: dict) -> str:
    """Return the entity ID of the generated safety sensor of a room.

    room: a room of the config
    """
    return f"binary_sensor.{room['id']}_safety_status"


def plug_entities(plug: dict) -> dict:
    """Return the power sensor and the fault prefix of a plug, both named after the object ID of its switch.

    plug: a plug of a room
    """
    base = plug["entity"].split(".", 1)[1]
    return {"power": f"sensor.{base}_power", "fault_prefix": f"binary_sensor.{base}"}


def plug_faults(room: dict) -> list[dict]:
    """Return the four fault entries of every plug of an expanded room, for the alert registry.

    room: a room with derived plugs
    """
    return [
        {
            "entity": f"{plug['fault_prefix']}_{suffix}",
            "room": room["name"],
            "title": f"{plug['name']} plug: {PLUG_FAULT_TITLES[suffix]}",
        }
        for plug in room.get("plugs", [])
        for suffix in PLUG_FAULTS
    ]


def energy_device(room: dict, plug: dict) -> dict:
    """Return the Energy view entry of a plug: the room name with the plug name, and the look of the plug.

    room: a room of the config
    plug: a plug of that room
    """
    return {
        "name": f"{room['name']} {plug['name'][:1].lower()}{plug['name'][1:]}",
        "entity": plug_entities(plug)["power"],
        "icon": plug["icon"],
        "color": plug["color"],
    }


def maint_rows(room: dict, device: dict) -> list[dict]:
    """Return the maintenance rows of a printer or vacuum for the alert registry.

    A consumable becomes a row of kind left, then the rows of the device's maint list follow. Every row
    is placed in the device's room, uses the alert icon of the device unless it names its own, and a flag
    row counts for the band headline when the device sets headline.

    room: a room of the config
    device: a printer or vacuum of that room
    """
    icon = device["icon"].removesuffix("-outline") + "-alert"
    where = {"room": room["name"], "device": device["name"]}
    rows = [
        {
            "kind": "left",
            "name": _capitalized(item["text"]),
            "icon": icon,
            "entity": item["entity"],
            "text": item["alert"],
            **where,
        }
        for item in device.get("consumables", [])
    ]
    for row in device.get("maint", []):
        item = {"icon": icon, **row, **where}
        if row["kind"] == "flag":
            item["headline"] = device.get("headline", False)
        rows.append(item)
    return rows


def washer_entry(room: dict, washer: dict) -> dict:
    """Return the washer entry of the alert registry.

    room: the room of the washer
    washer: the washer device
    """
    return {
        "room": room["name"],
        "err": washer["error"],
        "msg": washer["message"],
        "active": washer["active"],
        "status": washer["entity"],
    }


def _device(device: dict) -> dict:
    """Return a device without the keys the registry takes over: its maintenance rows and consumable alerts.

    device: a device of a room
    """
    result = {key: value for key, value in device.items() if key not in ("maint", "headline")}
    if "consumables" in device:
        result["consumables"] = [{k: v for k, v in item.items() if k != "alert"} for item in device["consumables"]]
    return result


def _room(room: dict) -> dict:
    """Return a room with its safety sensor, the summary row of it, and the plug entities.

    room: a room of the config
    """
    safety = room_safety(room)
    result = {**room, "safety": safety}
    result["status"] = [*room.get("status", []), {"kind": "summary", "name": SUMMARY_NAME, "entity": safety}]
    if "plugs" in room:
        result["plugs"] = [
            {**{k: v for k, v in plug.items() if k != "energy"}, **plug_entities(plug)} for plug in room["plugs"]
        ]
    if "devices" in room:
        result["devices"] = [_device(device) for device in room["devices"]]
    return result


def expand(config: dict) -> dict:
    """Return a copy of a validated config with every derived value in the place the generator reads it.

    Rooms get their safety sensor and its summary row, plugs their power sensor and fault prefix, the
    Energy view the plugs marked energy before its own devices, the Tech Hub the Z-Wave nodes of
    registry.safety, and the registry the battery rooms, the plug faults (a listed fault with the same
    entity wins), the maintenance rows of the devices and the washer.

    config: a validated config
    """
    source = copy.deepcopy(config)
    expanded = {**source, "rooms": [_room(room) for room in source["rooms"]]}
    energy = [
        energy_device(room, plug) for room in source["rooms"] for plug in room.get("plugs", []) if plug.get("energy")
    ]
    expanded["energy"] = {**source["energy"], "devices": energy + source["energy"].get("devices", [])}
    safety = source["registry"]["safety"]
    nodes = [
        {
            "name": item["zwave"]["name"],
            "status": item["zwave"]["status"],
            "last": item["last"],
            "entity": item["entity"],
        }
        for item in safety
        if "zwave" in item
    ]
    expanded["tech"] = {**source["tech"], "zwave": nodes}
    registry = {**source["registry"], "safety": [{k: v for k, v in item.items() if k != "zwave"} for item in safety]}
    listed = {item["entity"] for item in registry["faults"]}
    derived = [fault for room in expanded["rooms"] for fault in plug_faults(room) if fault["entity"] not in listed]
    registry["faults"] = derived + registry["faults"]
    devices = [(room, device) for room in source["rooms"] for device in room.get("devices", [])]
    registry["maint"] = [
        row for room, device in devices if device["kind"] in ("printer", "vacuum") for row in maint_rows(room, device)
    ]
    washers = [washer_entry(room, device) for room, device in devices if device["kind"] == "washer"]
    if washers:
        registry["washer"] = washers[0]
    registry["bat_rooms"] = {room["name"]: list(room["batteries"]) for room in source["rooms"] if room.get("batteries")}
    expanded["registry"] = registry
    return expanded
