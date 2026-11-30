"""Tests for the boot template and the registry config."""

import copy
import json
import re
import unittest
from pathlib import Path

from dashboard.backend import CLEAR_TEXT
from dashboard.boot import (
    JS_DIR,
    WORDS_FILE,
    BootException,
    boot_js,
    boot_template,
    field,
    registry_config,
    view_field,
)
from dashboard.schema import PLUG_FAULTS, entity_ids, expand, registry_entities
from dashboard.tests.support import expanded_config, real_config, room_with

REPO = Path(__file__).resolve().parents[3]


class TestRegistryConfig(unittest.TestCase):
    def setUp(self):
        self.config = expanded_config()

    def test_thresholds_dashboard_and_wording_are_mapped(self):
        result = registry_config(self.config)
        thresholds = self.config["thresholds"]
        self.assertEqual(result["low"], thresholds["battery_low_percent"])
        self.assertEqual(result["due_s"], thresholds["maintenance_due_hours"] * 3600)
        self.assertEqual(result["silent_h"], thresholds["safety_silent_hours"])
        self.assertEqual(result["attn"], self.config["dashboard"]["attention_path"])
        self.assertEqual(result["empty"], self.config["dashboard"]["empty"])
        self.assertIn("alarm_title", result["words"])

    def test_the_words_carry_the_backend_all_clear_text(self):
        self.assertEqual(registry_config(self.config)["words"]["all_clear"], CLEAR_TEXT)
        self.assertNotIn("all_clear", json.loads(WORDS_FILE.read_text(encoding="utf-8")))
        self.assertIn(f'all_clear: "{CLEAR_TEXT}"', (JS_DIR / "fixtures" / "words.mjs").read_text(encoding="utf-8"))

    def test_battery_rooms_come_from_the_rooms(self):
        result = registry_config(self.config)
        self.assertEqual(
            result["bat_rooms"],
            {r["name"]: r["batteries"] for r in self.config["rooms"] if r.get("batteries")},
        )

    def test_every_plug_gets_four_faults_and_listed_faults_stay(self):
        faults = registry_config(self.config)["faults"]
        by_entity = {f["entity"]: f for f in faults}
        self.assertEqual(len(by_entity), len(faults))
        room = room_with(self.config, "plugs")
        plug = room["plugs"][0]
        self.assertEqual(
            by_entity[f"{plug['fault_prefix']}_overpowering"],
            {
                "entity": f"{plug['fault_prefix']}_overpowering",
                "room": room["name"],
                "title": f"{plug['name']} plug: overpower",
            },
        )
        plugs = sum(len(r.get("plugs", [])) for r in self.config["rooms"])
        listed = real_config()["registry"]["faults"]
        self.assertEqual(len(faults), plugs * len(PLUG_FAULTS) + len(listed))
        for fault in listed:
            self.assertEqual(by_entity[fault["entity"]], fault)

    def test_a_listed_fault_wins_over_the_derived_one(self):
        config = real_config()
        room = room_with(config, "plugs")
        entity = f"binary_sensor.{room['plugs'][0]['entity'].split('.', 1)[1]}_overheating"
        own = {"entity": entity, "room": room["name"], "title": "Own title"}
        config["registry"]["faults"].append(own)
        faults = registry_config(expand(config))["faults"]
        self.assertEqual([f for f in faults if f["entity"] == entity], [own])

    def test_the_derived_entities_are_alert_entities(self):
        listed = registry_entities(registry_config(self.config))
        for room in self.config["rooms"]:
            for entity in room.get("batteries", []):
                self.assertIn(entity, listed)
            for plug in room.get("plugs", []):
                self.assertIn(f"{plug['fault_prefix']}_overcurrent", listed)

    def test_the_registry_entities_are_part_of_the_config_entities(self):
        listed = registry_entities(self.config["registry"])
        self.assertTrue(set(listed) <= set(entity_ids(self.config)))
        self.assertIn(self.config["registry"]["pill"]["alarm"], listed)
        for pattern in self.config["registry"]["bat_skip"]["skip"]:
            self.assertNotIn(pattern, listed)


class TestConfigKeys(unittest.TestCase):
    def test_registry_keys_do_not_collide_with_the_other_keys(self):
        config = expanded_config()
        merged = registry_config(config)
        own = set(merged) - set(config["registry"])
        self.assertEqual(len(merged), len(own) + len(config["registry"]))
        self.assertFalse(own & set(config["registry"]))


class TestJavaScriptKeys(unittest.TestCase):
    def test_every_backend_key_the_scripts_read_is_in_the_config(self):
        config = registry_config(expanded_config())
        used = set()
        for path in (REPO / "scripts" / "dashboard" / "js").glob("*.js"):
            used |= set(re.findall(r"config\.backend\.(\w+)", path.read_text(encoding="utf-8")))
        self.assertTrue(used)
        self.assertLessEqual(used, set(config["backend"]))


class TestBootTemplate(unittest.TestCase):
    def setUp(self):
        self.config = expanded_config()

    def test_one_template_that_embeds_the_sources_and_the_call(self):
        text = boot_js("1.0+abc", self.config)
        self.assertTrue(text.startswith("[[[\n"))
        self.assertTrue(text.endswith("\n]]]\n"))
        self.assertEqual(text.count("]]]"), 1)
        self.assertIn("function createRegistry(", text)
        self.assertIn("function origamiBoot(", text)
        self.assertIn('return origamiBoot("1.0+abc", {', text)

    def test_no_test_hooks_in_production_output(self):
        text = boot_js("1.0+abc", self.config)
        for name in ("createTestHooks", "forceSafety", "__now", "OVA"):
            self.assertNotIn(name, text)

    def test_a_nested_list_that_closes_the_template_is_refused(self):
        config = copy.deepcopy(self.config)
        config["registry"]["bat_skip"]["skip"] = [["x"]]
        config["registry"]["bat_skip"]["skip_platforms"] = [[["y"]]]
        with self.assertRaises(BootException):
            boot_js("1.0+abc", config)

    def test_the_boot_variable_runs_before_every_render(self):
        boot = boot_template("1.0+abc", self.config)["origami_boot"]["variables"]["boot"]
        self.assertEqual(boot, {"force_eval": True, "value": boot_js("1.0+abc", self.config)})

    def test_a_field_is_the_body_alone(self):
        self.assertEqual(field("return 1;"), "[[[ return 1; ]]]")

    def test_a_view_field_takes_only_the_helpers_it_names(self):
        self.assertEqual(
            view_field("return ok('x') ? C.empty : ui.y;"),
            "[[[ const C = window.Origami.config; const {ok, ui} = window.Origami.view(states, hass); "
            "return ok('x') ? C.empty : ui.y; ]]]",
        )

    def test_a_view_field_without_helpers_reads_nothing(self):
        self.assertEqual(view_field("return 'Mode';"), "[[[ return 'Mode'; ]]]")


if __name__ == "__main__":
    unittest.main()
