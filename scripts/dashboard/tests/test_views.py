"""Tests for the room, Energy, Attention and Tech Hub views."""

import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from dashboard.attention import attention_view
from dashboard.boot import boot_js, registry_config
from dashboard.build import build
from dashboard.energy import energy_view
from dashboard.overview import overview
from dashboard.rooms import room_view
from dashboard.rooms.devices import DEVICE_KINDS
from dashboard.schema import DEVICES, expand, validate
from dashboard.tech import tech_hub
from dashboard.tests.support import add_plug, add_room, expanded_config, real_config, room_with
from dashboard.themes import PAGE_NAME, SECTIONS, section_theme_name

REPO = Path(__file__).resolve().parents[3]
CONFIG_PATH = REPO / "sites" / "vie" / "dashboard" / "config.yaml"
CONFIG = expanded_config()
_SPEC = importlib.util.spec_from_file_location("validate_output", REPO / ".ci" / "validate" / "validate_output.py")
VALIDATOR = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(VALIDATOR)
VERSION = "1.0+test"
ADDED_ENTITIES = (
    "switch.zz_test_spot",
    "cover.zz_test_blind",
    "switch.zz_test_plug_lamp",
    "binary_sensor.zz_test_window",
    "switch.zz_test_light",
    "sensor.fridge_power",
)


def views() -> dict[str, dict]:
    result = {room["id"]: room_view(CONFIG, room) for room in CONFIG["rooms"]}
    result["energy"] = energy_view(CONFIG)
    result["attention"] = attention_view(CONFIG)
    result["tech-hub"] = tech_hub(CONFIG, VERSION)["views"][0]
    return result


def walk(node):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from walk(value)


def parse_errors(views: list[dict], extra: list[str]) -> str:
    """Return the syntax errors of every generated JavaScript field.

    The result is empty when all parse or node is missing (an error on CI).

    views: the views whose fields are checked
    extra: more field bodies, such as the boot template
    """
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CI"):
            return "node is missing on a CI runner"
        return ""
    fields = [
        value[3:-3]
        for view in views
        for item in walk(view)
        for value in item.values()
        if isinstance(value, str) and value.startswith("[[[")
    ] + extra
    script = (
        "const fields = JSON.parse(require('fs').readFileSync(0, 'utf8')); let bad = 0;"
        "fields.forEach((body, i) => { try { new Function('states', 'hass', 'entity', 'variables', 'html', 'user', 'config', body); }"
        " catch (e) { bad++; console.error(i + ': ' + e.message + ' :: ' + body.slice(0, 120)); } });"
        "process.exit(bad ? 1 : 0);"
    )
    run = subprocess.run(
        [node, "-e", script],
        input=json.dumps(fields),
        capture_output=True,
        text=True,
        check=False,
    )
    return run.stderr[:2000] if run.returncode else ""


class TestViews(unittest.TestCase):
    def setUp(self):
        self.views = views()

    def test_one_view_per_room_plus_the_three_pages(self):
        self.assertEqual(
            set(self.views),
            {room["id"] for room in CONFIG["rooms"]} | {"energy", "attention", "tech-hub"},
        )
        for path, view in self.views.items():
            self.assertEqual(view["path"], path)
            self.assertEqual(view["theme"], PAGE_NAME)

    def test_the_rendered_tree_passes_the_output_validator(self):
        with tempfile.TemporaryDirectory() as out:
            build(CONFIG_PATH, Path(out))
            self.assertEqual(VALIDATOR.validate(Path(out), 4096), [])

    def test_every_device_kind_of_the_schema_has_a_builder(self):
        self.assertEqual(set(DEVICE_KINDS), set(DEVICES.variants))
        for kind, builders in DEVICE_KINDS.items():
            self.assertTrue(builders.card or builders.row, kind)

    def test_every_section_theme_is_defined(self):
        defined = {section_theme_name(section) for section in SECTIONS}
        home = overview(CONFIG, VERSION, "/local/components/origami-dioramas/V9")["views"][0]
        self.assertEqual(home["theme"], PAGE_NAME)
        for path, view in {**self.views, "home": home}.items():
            used = {s["theme"] for s in view["sections"] if "theme" in s}
            self.assertTrue(used <= defined, (path, used - defined))

    def test_every_generated_javascript_field_parses(self):
        self.assertEqual(
            parse_errors(list(self.views.values()), [boot_js(VERSION, CONFIG)[3:-4]]),
            "",
        )

    def test_an_extended_config_builds_and_every_javascript_field_parses(self):
        validate(self.extended_raw())
        config = self.extended()
        views = [room_view(config, room) for room in config["rooms"]] + [energy_view(config)]
        text = yaml.safe_dump(views) + json.dumps(registry_config(config))
        for entity in ADDED_ENTITIES:
            self.assertIn(entity, text)
        self.assertIn("zz_test_room", [view["path"] for view in views])
        self.assertEqual(parse_errors(views, [boot_js(VERSION, config)[3:-4]]), "")

    @staticmethod
    def extended_raw() -> dict:
        """The config as written with a light, a shutter, a plug, a status row, a room and an energy device added."""
        config = real_config()
        host = room_with(config, "batteries", "status")
        host.setdefault("lights", []).append({"name": "Spot", "entity": "switch.zz_test_spot"})
        host.setdefault("shutters", []).append({"name": "Blind", "entity": "cover.zz_test_blind"})
        add_plug(host, "Lamp", "switch.zz_test_plug_lamp")
        config["registry"]["doors"]["binary_sensor.zz_test_window"] = {"name": "Window", "rooms": [host["name"]]}
        host["status"].append({"kind": "contact", "name": "Window", "entity": "binary_sensor.zz_test_window"})
        config["rooms"] = [room for room in config["rooms"] if room["id"] != "zz_test_room"]
        add_room(config, "zz_test_room", "ZZ Test Room")["lights"] = [
            {"name": "Light", "entity": "switch.zz_test_light"}
        ]
        config.setdefault("energy", {}).setdefault("devices", []).append(
            {"name": "Fridge", "entity": "sensor.fridge_power", "icon": "mdi:fridge", "color": "teal"}
        )
        return config

    @classmethod
    def extended(cls) -> dict:
        """The extended config, validated and with the derived values, as the views read it."""
        config = cls.extended_raw()
        validate(config)
        return expand(config)


if __name__ == "__main__":
    unittest.main()
