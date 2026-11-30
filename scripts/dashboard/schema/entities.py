"""Entity enumeration by walking the spec of the expanded config."""

from typing import Any

from dashboard.schema.spec import (
    DEVICES,
    ENTITY_ID,
    FULL_CONFIG,
    FULL_REGISTRY,
    FULL_ROOM,
    Bool,
    Choice,
    Int,
    List,
    Map,
    Obj,
    Regex,
    Str,
    Tagged,
)

# the plug fault suffixes of the entity IDs and their titles
PLUG_FAULT_TITLES = {
    "overheating": "overheating",
    "overpowering": "overpower",
    "overvoltage": "overvoltage",
    "overcurrent": "overcurrent",
}
PLUG_FAULTS = tuple(PLUG_FAULT_TITLES)
# the config keys whose entity IDs the dashboard does not read
UNREAD_KEYS = ("ignore",)


def walk(spec: Any, value: Any) -> list[str]:
    """Return every entity ID at an entity leaf of the spec, in document order.

    Missing keys and values of the wrong type are skipped, so a partial config can be walked.
    An unknown spec type raises, so a new spec class cannot hide entities.

    spec: the spec of the value
    value: the parsed YAML value
    """
    if isinstance(spec, Str):
        entity = spec.pattern is ENTITY_ID and isinstance(value, str)
        return [value] if entity else []
    if isinstance(spec, (Int, Regex, Bool, Choice)):
        return []
    if isinstance(spec, List):
        items = value if isinstance(value, list) else []
        return [e for item in items for e in walk(spec.item, item)]
    if isinstance(spec, Map):
        pairs = value.items() if isinstance(value, dict) else []
        found = []
        for key, entry in pairs:
            if spec.key is not None:
                found += walk(spec.key, key)
            found += walk(spec.value, entry)
        return found
    if isinstance(spec, Obj):
        known = spec.known
        pairs = value.items() if isinstance(value, dict) else []
        return [e for key, entry in pairs if key in known for e in walk(known[key], entry)]
    if isinstance(spec, Tagged):
        if not isinstance(value, dict) or value.get(spec.key) not in spec.variants:
            return []
        return walk(spec.variants[value[spec.key]], value)
    raise TypeError(f"no entity walk for spec type {type(spec).__name__}")


def fault_entities(plug: dict) -> list[str]:
    """Return the fault entity IDs of a plug, one per suffix of PLUG_FAULTS.

    plug: a plug of an expanded room
    """
    return [f"{plug['fault_prefix']}_{suffix}" for suffix in PLUG_FAULTS]


def device_entities(device: dict) -> list[str]:
    """Return every entity ID a device card reads.

    device: a device of a room
    """
    found = walk(DEVICES, device)
    found += [f"{device['prefix']}{item['suffix']}" for item in device.get("bins", [])]
    return found


def registry_entities(registry: dict) -> list[str]:
    """Return the sorted unique entity IDs the alert registry reads.

    The battery skip patterns are regular expressions, not entity IDs, and are left out.

    registry: the registry section of an expanded config
    """
    return sorted(set(walk(FULL_REGISTRY, registry)))


def room_entities(room: dict) -> list[str]:
    """Return every entity ID a room page and its Overview card read.

    room: a room of an expanded config
    """
    found = walk(FULL_ROOM, room)
    for plug in room.get("plugs", []):
        found += fault_entities(plug)
    for device in room.get("devices", []):
        found += device_entities(device)
    return sorted(set(found))


def entity_ids(config: dict) -> list[str]:
    """Return the sorted unique entity IDs the dashboard reads, ignore lists excluded.

    config: an expanded config
    """
    read = {key: value for key, value in config.items() if key not in UNREAD_KEYS}
    found = set(walk(FULL_CONFIG, read))
    for room in config.get("rooms", []):
        found.update(room_entities(room))
    return sorted(found)
