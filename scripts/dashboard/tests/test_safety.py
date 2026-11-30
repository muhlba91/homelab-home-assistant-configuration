"""Tests for the generated safety sensors and groups."""

import copy
import re
import tempfile
import unittest
import uuid
from pathlib import Path

import yaml

from dashboard import backend
from dashboard.backend import (
    house_safety,
    package,
    room_safety,
    safety_entities,
    safety_groups,
)
from dashboard.build import build, load_config, write_package
from dashboard.schema import SchemaException, expand, validate
from dashboard.tests.support import add_plug, add_room, add_smoke_detector, move_washer

REPO = Path(__file__).resolve().parents[3]
CONFIG_PATH = REPO / "sites" / "vie" / "dashboard" / "config.yaml"
SITE = REPO / "sites" / "vie" / "configuration"


def config() -> dict:
    return load_config(CONFIG_PATH)


def raw() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def registered(cfg: dict, kind: str) -> list[str]:
    """Return the entities of the registry safety entries of a kind.

    cfg: a validated config
    kind: smoke or leak
    """
    registry = cfg["registry"]
    return [item["entity"] for item in registry["safety"] if item["kind"] == registry["kinds"][kind]]


class TestGeneratedSensors(unittest.TestCase):
    """The generated sensors and groups follow the config, whatever rooms and sensors it lists."""

    def setUp(self):
        self.config = config()
        self.sensors = package(self.config)["template"][2]["binary_sensor"]

    def test_the_sensors_keep_the_unique_ids_stored_in_the_config(self):
        by_entity = {s["default_entity_id"]: s["unique_id"] for s in self.sensors}
        self.assertEqual(by_entity[self.config["house"]["safety"]], self.config["house"]["safety_unique_id"])
        for room in self.config["rooms"]:
            if "safety_unique_id" in room:
                self.assertEqual(by_entity[room["safety"]], room["safety_unique_id"], room["id"])

    def test_every_room_has_a_sensor_and_every_unique_id_is_unique(self):
        self.assertEqual(len(self.sensors), len(self.config["rooms"]) + 1)
        ids = [s["unique_id"] for s in self.sensors]
        self.assertEqual(len(set(ids)), len(ids))
        for sensor in self.sensors:
            self.assertEqual(sensor["device_class"], "safety")

    def test_a_smoke_sensor_and_a_room_added_to_a_copy_of_the_config_pass_everything(self):
        cfg = raw()
        room = add_room(cfg, "zz_test_room", "ZZ Test Room")
        add_smoke_detector(cfg, room, "zz_test")
        add_plug(room, "Lamp", "switch.zz_test_plug_lamp")
        move_washer(cfg, room)
        validate(cfg)
        written = cfg
        cfg = expand(cfg)
        sensors = package(cfg)["template"][2]["binary_sensor"]
        self.assertEqual(len(sensors), len(self.sensors) + 1)
        ids = [s["unique_id"] for s in sensors]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertIn("binary_sensor.zz_test_smoke_detected", safety_groups(cfg)["safety_smoke_detectors"]["entities"])
        with tempfile.TemporaryDirectory() as out:
            config_file = Path(out) / "config.yaml"
            config_file.write_text(yaml.safe_dump(written), encoding="utf-8")
            build(config_file, Path(out) / "generated")
            write_package(config_file, Path(out) / "package")
            home = (Path(out) / "generated" / "dashboards" / "home.yaml").read_text(encoding="utf-8")
            self.assertIn("zz_test_room", home)
            self.assertIn("sensor.zz_test_plug_lamp_power", home)
            packages = [p.read_text(encoding="utf-8") for p in (Path(out) / "package").rglob("*.yaml")]
            self.assertIn("binary_sensor.zz_test_room_safety_status", "".join(packages))


class TestNoHandWrittenCopies(unittest.TestCase):
    """Home Assistant refuses a duplicate group key and makes a second entity for a second sensor."""

    def test_groups_come_only_from_the_generated_package(self):
        """No group key in the main configuration and no group folder, whose files would load nowhere."""
        text = (REPO / "common/configuration/configuration.yaml").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^group\s*:", text, re.MULTILINE))
        folders = sorted(REPO.glob("*/configuration/group")) + sorted(REPO.glob("*/*/configuration/group"))
        self.assertEqual(folders, [])

    def test_no_template_file_defines_a_generated_sensor(self):
        entities = safety_entities(config())
        generated = set(entities["sensors"] + entities["groups"])
        for path in sorted(REPO.glob("*/*/configuration/template/*.yaml")) + sorted(
            REPO.glob("common/configuration/template/*.yaml")
        ):
            text = path.read_text(encoding="utf-8")
            for entity in generated:
                self.assertFalse(f"default_entity_id: {entity}\n" in text, (path, entity))


class TestRoomSafety(unittest.TestCase):
    def setUp(self):
        self.config = config()
        registry = self.config["registry"]
        self.door = next(iter(registry["doors"]))
        self.door_name = registry["doors"][self.door]["name"]
        self.smoke = registered(self.config, "smoke")[0]
        self.leak = registered(self.config, "leak")[0]
        self.motion = list(registry["motion"])
        self.room = {
            "id": "zz_test_room",
            "name": "ZZ Test Room",
            "icon": "mdi:book",
            "color": "green",
            "safety": "binary_sensor.zz_test_room_safety_status",
            "status": [{"kind": "contact", "name": "Window", "entity": self.door}],
        }

    def test_a_new_room_gets_a_unique_id_derived_from_its_id(self):
        sensor = room_safety(self.config, self.room)
        self.assertEqual(sensor["unique_id"], room_safety(self.config, self.room)["unique_id"])
        self.assertEqual(uuid.UUID(sensor["unique_id"]).version, 5)
        other = room_safety(self.config, {**self.room, "id": "den"})
        self.assertNotEqual(sensor["unique_id"], other["unique_id"])
        self.assertEqual(sensor["name"], "ZZ Test Room: Safety Status")
        self.assertEqual(sensor["default_entity_id"], "binary_sensor.zz_test_room_safety_status")
        self.assertEqual(sensor["device_class"], "safety")

    def test_contacts_alone_never_turn_the_sensor_on(self):
        sensor = room_safety(self.config, self.room)
        self.assertEqual(sensor["state"], "{{ false }}")
        self.assertIn("mdi:door-open", sensor["icon"])
        self.assertIn(
            f"%}}{self.door_name} open {{% else %}}All clear{{% endif %}}",
            sensor["attributes"]["summary"],
        )

    def test_a_row_alert_replaces_the_default_text(self):
        self.room["status"][0]["alert"] = "ZZ window open"
        summary = room_safety(self.config, self.room)["attributes"]["summary"]
        self.assertIn("ZZ window open", summary)
        self.assertNotIn(f"{self.door_name} open", summary)

    def test_smoke_alarms_before_leak_before_motion_before_contacts(self):
        self.room["status"][:0] = [
            {
                "kind": "leak",
                "name": "Leak",
                "entity": self.leak,
            },
            {
                "kind": "smoke",
                "name": "Smoke",
                "entity": self.smoke,
            },
        ]
        self.room["armed_motion"] = self.motion[:1]
        sensor = room_safety(self.config, self.room)
        summary = sensor["attributes"]["summary"]
        order = [
            summary.index(t)
            for t in (
                "Smoke detected",
                "Water leak",
                "Motion while armed",
                f"{self.door_name} open",
                "All clear",
            )
        ]
        self.assertEqual(order, sorted(order))
        self.assertIn("armed_away", sensor["state"])
        self.assertIn(self.smoke, sensor["state"])
        self.assertNotIn(self.door, sensor["state"])

    def test_several_armed_motion_sensors_are_grouped(self):
        self.room["armed_motion"] = self.motion[:2]
        state = room_safety(self.config, self.room)["state"]
        for entity in self.motion[:2]:
            self.assertIn(entity, state)


class TestTemplateText(unittest.TestCase):
    """Text from the config is written into Jinja templates, so it cannot hold template syntax."""

    def problems(self, cfg: dict) -> list[str]:
        try:
            validate(cfg)
        except SchemaException as ex:
            return ex.problems
        return []

    def field_problems(self, set_text, where: str, text: str) -> list[str]:
        cfg = raw()
        set_text(cfg, text)
        return [p for p in self.problems(cfg) if where in p and "Jinja" in p]

    def set_alert(self, cfg: dict, text: str) -> None:
        cfg["rooms"][0]["status"][0]["alert"] = text

    def set_room(self, cfg: dict, text: str) -> None:
        cfg["rooms"][0]["name"] = text

    def set_door(self, cfg: dict, text: str) -> None:
        cfg["registry"]["doors"][next(iter(cfg["registry"]["doors"]))]["name"] = text

    def fields(self):
        return (
            (self.set_alert, "status[0].alert"),
            (self.set_room, "rooms[0].name"),
            (self.set_door, ".name"),
        )

    def test_template_syntax_is_rejected_in_each_field(self):
        for text in ("{{ 1 }}", "a {% if %}", "x {# c #}", "ends with {", "two\nlines", "cr\rlf"):
            for set_text, where in self.fields():
                self.assertTrue(self.field_problems(set_text, where, text), (where, text))

    def test_harmless_text_is_accepted_in_each_field(self):
        for text in ("Children's room", 'Say "hi"', "back\\slash", "a { b } c", "100 % done"):
            for set_text, where in self.fields():
                self.assertEqual(self.field_problems(set_text, where, text), [], (where, text))

    def test_the_real_texts_pass(self):
        self.assertEqual(self.problems(raw()), [])


class TestNoUnreplacedPlaceholders(unittest.TestCase):
    """A placeholder that is missing from the values stays in the text and breaks the template at runtime."""

    def placeholders(self) -> set[str]:
        constants = [
            backend.IGNORED,
            backend.MISSING,
            backend.UNAVAILABLE,
            backend.HOUSE_ALARM,
            backend.HOUSE_MISSING,
            backend.HOUSE_ICON,
            backend.HOUSE_SUMMARY,
        ]
        return set(re.findall(r"\b[A-Z][A-Z_]{2,}\b", "\n".join(constants)))

    def test_the_generated_package_holds_none(self):
        self.assertTrue(self.placeholders())
        text = yaml.safe_dump(package(config()))
        for name in self.placeholders():
            self.assertIsNone(re.search(rf"\b{name}\b", text), name)

    def test_a_missing_value_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "placeholder DOORS"):
            backend._fill(backend.HOUSE_ALARM, ALARM="'a'", SMOKE="'s'", LEAK="'l'", DOORS="'d'")


class TestHouseSafety(unittest.TestCase):
    def test_the_house_sensor_reads_the_groups_and_guards_against_an_empty_one(self):
        cfg = config()
        sensor = house_safety(cfg)
        summary = sensor["attributes"]["summary"]
        for key in ("smoke", "leak", "doors"):
            self.assertIn(f"expand('{cfg['registry']['pill'][key]}') | count == 0", summary)
        self.assertIn("Safety groups missing", summary)
        self.assertIn("mdi:shield-alert-outline", sensor["icon"])
        self.assertEqual(sensor["default_entity_id"], cfg["house"]["safety"])
        self.assertEqual(sensor["unique_id"], cfg["house"]["safety_unique_id"])

    def test_without_a_configured_unique_id_one_is_derived(self):
        cfg = copy.deepcopy(config())
        cfg["house"].pop("safety_unique_id")
        self.assertEqual(uuid.UUID(house_safety(cfg)["unique_id"]).version, 5)


class TestGroups(unittest.TestCase):
    def test_the_groups_follow_the_registry(self):
        cfg = copy.deepcopy(config())
        cfg["registry"]["safety"].append(
            {
                "name": "ZZ test smoke detector",
                "room": "ZZ Test Room",
                "kind": "Smoke detector",
                "last": "sensor.zz_test_last_seen",
                "entity": "binary_sensor.zz_test_smoke_detected",
            }
        )
        groups = safety_groups(cfg)
        pill = cfg["registry"]["pill"]
        self.assertIn(
            "binary_sensor.zz_test_smoke_detected",
            groups["safety_smoke_detectors"]["entities"],
        )
        self.assertEqual(
            groups["safety_doors_and_windows"]["entities"],
            list(cfg["registry"]["doors"]),
        )
        self.assertEqual(groups[pill["smoke"].split(".", 1)[1]]["entities"], registered(cfg, "smoke"))
        self.assertEqual(groups[pill["leak"].split(".", 1)[1]]["entities"], registered(cfg, "leak"))

    def test_the_package_writes_the_groups(self):
        self.assertEqual(package(config())["group"], safety_groups(config()))


class TestAlarmAutomations(unittest.TestCase):
    """The smoke and flood automations alarm for exactly the sensors the registry lists."""

    def sensors(self, name: str) -> set[str]:
        path = SITE / "automation" / "security" / name
        (automation,) = yaml.safe_load(path.read_text(encoding="utf-8"))
        return set(automation["use_blueprint"]["input"]["sensor_target"]["entity_id"])

    def registered(self, kind: str) -> set[str]:
        registry = config()["registry"]
        return {i["entity"] for i in registry["safety"] if i["kind"] == registry["kinds"][kind]}

    def test_the_smoke_automation_lists_the_smoke_sensors(self):
        self.assertEqual(self.sensors("smoke.yaml"), self.registered("smoke"))

    def test_the_flood_automation_lists_the_leak_sensors(self):
        self.assertEqual(self.sensors("flood.yaml"), self.registered("leak"))


class TestBatteryAutomation(unittest.TestCase):
    """The low-battery automations alert for the battery sensors of the rooms, not for every listed battery.

    The automations take numeric sensors only: the weather station flags are binary sensors, and the vacuum battery
    and the keypad battery are not alerted on purpose. Any other battery of a room that the automations miss, and any
    automation sensor that no room lists, fails the test.
    """

    # on purpose: an empty vacuum is no emergency, and the keypad is not the alarm itself (a phone does the same)
    NOT_ALERTED = {"sensor.tea_room_roborock_battery", "sensor.ring_keypad_battery"}

    def alerted(self) -> set[str]:
        path = SITE / "automation" / "battery" / "low.yaml"
        automations = yaml.safe_load(path.read_text(encoding="utf-8"))
        return {
            entity
            for automation in automations
            for entity in automation["use_blueprint"]["input"]["sensor_target"]["entity_id"]
        }

    def listed(self) -> set[str]:
        return {entity for room in config()["rooms"] for entity in room.get("batteries", [])}

    def test_every_alerted_sensor_is_a_battery_of_a_room(self):
        self.assertEqual(self.alerted() - self.listed(), set())

    def test_the_numeric_batteries_are_alerted_except_the_listed_ones(self):
        numeric = {entity for entity in self.listed() if entity.startswith("sensor.")}
        self.assertEqual(numeric - self.alerted(), self.NOT_ALERTED)


if __name__ == "__main__":
    unittest.main()
