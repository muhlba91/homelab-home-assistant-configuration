"""The spec of the dashboard config: value checks and the shape of every section."""

import re
from dataclasses import dataclass, field
from typing import Any

ENTITY_ID = re.compile(r"^[a-z_]+\.[a-z0-9_]+$")
LOCAL_PATH = re.compile(r"^/\S+$")
HTTPS_URL = re.compile(r"^https://\S+$")
# the text is written unquoted into a Jinja template: no opening delimiter, no trailing opening brace, one line
TEMPLATE_TEXT = re.compile(r"^(?:[^{\r\n]|\{(?![{%#]|\Z))+\Z")
TEMPLATE_TEXT_HINT = "one line of text without {{, {% or {#, it is written into a Jinja template"
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def _hinted(text: str, hint: str) -> str:
    """Return a problem text with the hint in parentheses, if there is one.

    text: the problem text
    hint: why the rule exists, or empty
    """
    return f"{text} ({hint})" if hint else text


@dataclass
class Str:
    """A string, optionally matching a pattern."""

    pattern: re.Pattern | None = None
    hint: str = ""

    def check(self, value: Any, path: str, problems: list[str]):
        """Append a problem when value is not a matching string.

        value: the parsed YAML value
        path: its YAML path
        problems: list to append to
        """
        if not isinstance(value, str) or not value:
            problems.append(f"{path}: expected a non-empty string, got {value!r}")
        elif self.pattern and not self.pattern.match(value):
            problems.append(f"{path}: expected {self.hint}, got {value!r}")


@dataclass
class Int:
    """An integer in a closed range."""

    low: int
    high: int

    def check(self, value: Any, path: str, problems: list[str]):
        """Append a problem when value is not an integer in range.

        value: the parsed YAML value
        path: its YAML path
        problems: list to append to
        """
        if isinstance(value, bool) or not isinstance(value, int):
            problems.append(f"{path}: expected an integer, got {value!r}")
        elif not self.low <= value <= self.high:
            problems.append(f"{path}: expected {self.low} to {self.high}, got {value}")


@dataclass
class Regex:
    """A string that compiles as a regular expression."""

    def check(self, value: Any, path: str, problems: list[str]):
        """Append a problem when value is not a string that compiles as a regular expression.

        value: the parsed YAML value
        path: its YAML path
        problems: list to append to
        """
        if not isinstance(value, str) or not value:
            problems.append(f"{path}: expected a non-empty string, got {value!r}")
            return
        try:
            re.compile(value)
        except re.error as ex:
            problems.append(f"{path}: not a regular expression: {ex}")


@dataclass
class Bool:
    """A boolean."""

    def check(self, value: Any, path: str, problems: list[str]):
        """Append a problem when value is not a boolean.

        value: the parsed YAML value
        path: its YAML path
        problems: list to append to
        """
        if not isinstance(value, bool):
            problems.append(f"{path}: expected true or false, got {value!r}")


@dataclass
class Choice:
    """One of a fixed set of strings."""

    options: tuple[str, ...]

    def check(self, value: Any, path: str, problems: list[str]):
        """Append a problem when value is not one of the options.

        value: the parsed YAML value
        path: its YAML path
        problems: list to append to
        """
        if value not in self.options:
            problems.append(f"{path}: expected one of {', '.join(self.options)}, got {value!r}")


@dataclass
class Tagged:
    """A mapping whose key picks one of several specs."""

    key: str
    variants: dict[str, Any]

    def check(self, value: Any, path: str, problems: list[str]):
        """Append a problem for a non-mapping, an unknown tag or any problem of the chosen spec.

        value: the parsed YAML value
        path: its YAML path
        problems: list to append to
        """
        if not isinstance(value, dict):
            problems.append(f"{path}: expected a mapping, got {type(value).__name__}")
        elif value.get(self.key) not in self.variants:
            problems.append(
                f"{path}.{self.key}: expected one of {', '.join(self.variants)}, got {value.get(self.key)!r}"
            )
        else:
            self.variants[value[self.key]].check(value, path, problems)


@dataclass
class List:
    """A list whose items share one spec."""

    item: Any
    unique: bool = False
    minimum: int = 0
    maximum: int | None = None
    hint: str = ""

    def check(self, value: Any, path: str, problems: list[str]):
        """Append a problem for a non-list, a wrong length or any bad item.

        value: the parsed YAML value
        path: its YAML path
        problems: list to append to
        """
        if not isinstance(value, list):
            problems.append(f"{path}: expected a list, got {type(value).__name__}")
            return
        count = len(value)
        if self.minimum == self.maximum and count != self.minimum:
            problems.append(
                _hinted(
                    f"{path}: expected exactly {self.minimum} entries, got {count}",
                    self.hint,
                )
            )
        elif count < self.minimum:
            problems.append(
                _hinted(
                    f"{path}: expected at least {self.minimum} entries, got {count}",
                    self.hint,
                )
            )
        elif self.maximum is not None and count > self.maximum:
            problems.append(
                _hinted(
                    f"{path}: expected at most {self.maximum} entries, got {count}",
                    self.hint,
                )
            )
        for index, entry in enumerate(value):
            self.item.check(entry, f"{path}[{index}]", problems)
        if self.unique and isinstance(self.item, Str):
            seen = set()
            for index, entry in enumerate(value):
                if entry in seen:
                    problems.append(f"{path}[{index}]: duplicate entry {entry!r}")
                seen.add(entry)


@dataclass
class Map:
    """A mapping with free keys, optionally checked by a key spec, and one value spec."""

    value: Any
    key: Any = None

    def check(self, value: Any, path: str, problems: list[str]):
        """Append a problem for a non-mapping, a bad key or any bad value.

        value: the parsed YAML value
        path: its YAML path
        problems: list to append to
        """
        if not isinstance(value, dict):
            problems.append(f"{path}: expected a mapping, got {type(value).__name__}")
            return
        for key, entry in value.items():
            if self.key is not None:
                self.key.check(key, f"{path} key {key!r}", problems)
            self.value.check(entry, f"{path}.{key}", problems)


@dataclass
class Obj:
    """A mapping with fixed keys; unknown keys are rejected."""

    required: dict[str, Any]
    optional: dict[str, Any] = field(default_factory=dict)
    hint: str = ""

    def check(self, value: Any, path: str, problems: list[str]):
        """Append a problem for a non-mapping, a missing, unknown or bad key.

        value: the parsed YAML value
        path: its YAML path
        problems: list to append to
        """
        if not isinstance(value, dict):
            problems.append(f"{path}: expected a mapping, got {type(value).__name__}")
            return
        known = self.known
        for key in self.required:
            if key not in value:
                problems.append(_hinted(f"{path}.{key}: missing required key", self.hint))
        for key, entry in value.items():
            if key not in known:
                problems.append(
                    _hinted(
                        f"{path}.{key}: unknown key, allowed: {', '.join(sorted(known))}",
                        self.hint,
                    )
                )
            else:
                known[key].check(entry, f"{path}.{key}", problems)

    @property
    def known(self) -> dict[str, Any]:
        """Return the specs of every allowed key."""
        return {**self.required, **self.optional}


ENTITY = Str(ENTITY_ID, "an entity ID like light.name")
ICON = Str(re.compile(r"^mdi:[a-z0-9-]+$"), "an icon like mdi:sofa")
HA_COLORS = (
    "red",
    "pink",
    "purple",
    "deep-purple",
    "indigo",
    "blue",
    "light-blue",
    "cyan",
    "teal",
    "green",
    "light-green",
    "lime",
    "yellow",
    "amber",
    "orange",
    "deep-orange",
    "brown",
    "grey",
    "blue-grey",
)
COLOR = Choice(HA_COLORS)
CLIMATE = Obj({"temperature": ENTITY, "humidity": ENTITY})
TONES = ("info", "warn", "bad")
ATTN_RULE = Obj({"states": List(Str()), "text": Str(), "tone": Choice(TONES)})
SAFETY_UNIQUE_ID = Str(UUID, "a lowercase UUID like 7cdb286b-e59f-4b23-9d4c-a2021288fae3")


def _device(kind: str, required: dict, optional: dict | None = None) -> Obj:
    """Return the spec of one device kind.

    kind: the kind tag
    required: the required keys besides kind
    optional: the optional keys
    """
    return Obj({"kind": Choice((kind,)), "name": Str(), **required}, optional or {})


DEVICE_LOOK = {"icon": ICON, "color": COLOR}
# the maintenance rows a printer or vacuum adds to the alert registry besides the consumables
DEVICE_MAINT = {
    "maint": List(
        Obj(
            {"kind": Choice(("pct", "flag", "bad")), "name": Str(), "entity": ENTITY, "text": Str()},
            {"title": Str(), "value": Str(), "ok": List(Str()), "icon": ICON},
        )
    ),
    "headline": Bool(),
}
DEVICES = Tagged(
    "kind",
    {
        "printer": _device(
            "printer",
            {
                "status": ENTITY,
                "status_alt": ENTITY,
                "toner": ENTITY,
                "drum": ENTITY,
                "prefix": Str(),
                "bins": List(Obj({"suffix": Str(), "text": Str()})),
                **DEVICE_LOOK,
            },
            DEVICE_MAINT,
        ),
        "media": _device(
            "media",
            {
                "entity": ENTITY,
                "receiver": ENTITY,
                "off_script": ENTITY,
                **DEVICE_LOOK,
            },
        ),
        "vacuum": _device(
            "vacuum",
            {
                "entity": ENTITY,
                "battery": ENTITY,
                "consumables": List(Obj({"entity": ENTITY, "text": Str(), "alert": Str()})),
                **DEVICE_LOOK,
            },
            DEVICE_MAINT,
        ),
        "toggle": _device("toggle", {"entity": ENTITY, **DEVICE_LOOK}, {"confirm_on": Str()}),
        "washer": _device(
            "washer",
            {
                "entity": ENTITY,
                "active": ENTITY,
                "end": ENTITY,
                "temperature": ENTITY,
                "spin": ENTITY,
                "course": ENTITY,
                "pre_wash": ENTITY,
                "intensive": ENTITY,
                "error": ENTITY,
                "message": ENTITY,
                **DEVICE_LOOK,
            },
        ),
    },
)
# the summary row of the room's safety sensor is added by the generator
STATUS_KINDS = ("smoke", "leak", "contact", "lock", "motion")
PLUG = Obj(
    {"name": Str(), "entity": ENTITY, "toggle": Bool(), "icon": ICON, "color": COLOR},
    {"energy": Bool()},
)
ROOM = Obj(
    {
        "id": Str(re.compile(r"^[a-z][a-z0-9_]*$"), "a lowercase id like living_room"),
        "name": Str(TEMPLATE_TEXT, TEMPLATE_TEXT_HINT),
        "icon": ICON,
        "color": COLOR,
    },
    {
        "status": List(
            Obj(
                {"kind": Choice(STATUS_KINDS), "name": Str(), "entity": ENTITY},
                {"alert": Str(TEMPLATE_TEXT, TEMPLATE_TEXT_HINT)},
            )
        ),
        "safety_unique_id": SAFETY_UNIQUE_ID,
        "armed_motion": List(ENTITY, unique=True),
        "batteries": List(ENTITY, unique=True),
        "climate": CLIMATE,
        "ac": Obj({"entity": ENTITY, "inside": ENTITY}),
        "outdoor": Bool(),
        "attn": List(Obj({"entity": ENTITY, "rules": List(ATTN_RULE)})),
        "lights": List(Obj({"name": Str(), "entity": ENTITY}, {"hint": Str()})),
        "shutters": List(Obj({"name": Str(), "entity": ENTITY}, {"named": Bool()})),
        "devices": List(DEVICES),
        "plugs": List(PLUG),
    },
)
REGISTRY = Obj(
    {
        "presence": ENTITY,
        "frontdoor_room": Str(),
        "tabs": Obj({"attention": Str(), "tech": Str()}),
        "kinds": Obj({"smoke": Str(), "leak": Str()}),
        "pill": Obj(
            {
                "alarm": ENTITY,
                "lock": ENTITY,
                "smoke": ENTITY,
                "leak": ENTITY,
                "doors": ENTITY,
                "sun": ENTITY,
            }
        ),
        "safety": List(
            Obj(
                {
                    "name": Str(),
                    "room": Str(),
                    "kind": Str(),
                    "entity": ENTITY,
                    "last": ENTITY,
                },
                {"zwave": Obj({"name": Str(), "status": ENTITY})},
            )
        ),
        "doors": Map(Obj({"name": Str(TEMPLATE_TEXT, TEMPLATE_TEXT_HINT), "rooms": List(Str())}), ENTITY),
        "motion": Map(Str(), ENTITY),
        "ups": Obj(
            {
                "data": ENTITY,
                "charge": ENTITY,
                "setpoint": ENTITY,
                "runtime": ENTITY,
                "status": ENTITY,
            }
        ),
        "bat_names": Map(Str(), ENTITY),
        "bat_skip": Obj({"skip": List(Regex()), "skip_platforms": List(Str())}),
        "faults": List(Obj({"entity": ENTITY, "room": Str(), "title": Str()})),
        "inverter": Obj({"room": Str(), "status": ENTITY, "err": ENTITY}),
    }
)
TECH = Obj(
    {
        "power": ENTITY,
        "ups_load": ENTITY,
        "adguard": Obj(
            {
                key: ENTITY
                for key in (
                    "protection",
                    "filtering",
                    "queries",
                    "blocked",
                    "ratio",
                    "speed",
                )
            }
        ),
        "backup": Obj(
            {
                key: ENTITY
                for key in (
                    "state",
                    "last",
                    "next",
                    "attempted",
                    "size",
                    "automation",
                )
            }
        ),
        "backup_max_hours": Int(1, 720),
        "entry_bad": List(Str()),
        "entry_names": Map(Str()),
        "row_cap": Int(1, 100),
    }
)
CONFIG = Obj(
    {
        "dashboard": Obj(
            {
                "title": Str(),
                "attention_path": Str(LOCAL_PATH, "a path like /lovelace/attention"),
                "empty": Str(),
                "source_url": Str(HTTPS_URL, "an https URL"),
            }
        ),
        "weather": ENTITY,
        "thresholds": Obj(
            {
                "battery_low_percent": Int(1, 99),
                "grace_minutes": Int(0, 1440),
                "maintenance_due_hours": Int(1, 720),
                "safety_silent_hours": Int(1, 720),
                "device_low_percent": Int(1, 99),
                "comfort": Obj(
                    {
                        "cold_c": Int(0, 40),
                        "warm_c": Int(0, 40),
                        "dry_pct": Int(0, 100),
                        "humid_pct": Int(0, 100),
                    }
                ),
                "list_cap": Int(1, 100),
                "list_interval_minutes": Int(1, 59),
            }
        ),
        "ignore": Obj(
            {
                "entities": List(ENTITY, unique=True),
                "platforms": List(Str(), unique=True),
            },
            {
                "patterns": List(Regex()),
                "restored_patterns": List(Regex()),
                "night_platforms": List(Str(), unique=True),
            },
        ),
        "weather_details": Obj(
            {
                "today_low": ENTITY,
                "today_high": ENTITY,
                "updated": ENTITY,
                "stale": ENTITY,
            }
        ),
        "outdoor": List(
            Obj(
                {
                    "name": Str(),
                    "temperature": ENTITY,
                    "humidity": ENTITY,
                    "color": COLOR,
                }
            ),
            minimum=2,
            maximum=2,
            hint="the Garden page shows them as two halves",
        ),
        "house": Obj(
            {
                "ac_status": ENTITY,
                "grid_import_power": ENTITY,
                "grid_export_power": ENTITY,
                "outside_temperature": ENTITY,
                "safety": ENTITY,
            },
            {"safety_unique_id": SAFETY_UNIQUE_ID},
        ),
        "energy": Obj(
            {
                "solar_power": ENTITY,
                "own_use_power": ENTITY,
                "produced_today": ENTITY,
                "own_use_today": ENTITY,
                "exported_today": ENTITY,
                "imported_today": ENTITY,
            },
            {"devices": List(Obj({"name": Str(), "entity": ENTITY, "icon": ICON, "color": COLOR}))},
        ),
        "tech": TECH,
        "registry": REGISTRY,
        "rooms": List(ROOM, minimum=1),
    }
)
# the shapes the generator hands on, with the derived keys (dashboard.schema.derive); used to walk the entities
FULL_REGISTRY = Obj(
    {
        **REGISTRY.required,
        "maint": List(
            Obj(
                {
                    "kind": Choice(("left", "pct", "flag", "bad")),
                    "entity": ENTITY,
                    "name": Str(),
                    "device": Str(),
                    "room": Str(),
                    "icon": ICON,
                    "text": Str(),
                },
                {"title": Str(), "headline": Bool(), "value": Str(), "ok": List(Str())},
            )
        ),
        "washer": Obj({"room": Str(), "err": ENTITY, "msg": ENTITY, "active": ENTITY, "status": ENTITY}),
    },
    {**REGISTRY.optional, "bat_rooms": Map(List(ENTITY), Str())},
)
FULL_TECH = Obj(
    {
        **TECH.required,
        "zwave": List(Obj({"name": Str(), "status": ENTITY, "last": ENTITY, "entity": ENTITY})),
    }
)
FULL_ROOM = Obj(
    {**ROOM.required, "safety": ENTITY},
    {
        **ROOM.optional,
        "plugs": List(Obj({**PLUG.required, "power": ENTITY, "fault_prefix": Str()})),
    },
)
FULL_CONFIG = Obj(
    {**CONFIG.required, "tech": FULL_TECH, "registry": FULL_REGISTRY, "rooms": List(FULL_ROOM)},
)
