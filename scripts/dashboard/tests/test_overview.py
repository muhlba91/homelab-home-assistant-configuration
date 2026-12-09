"""Tests for the Overview view."""

import unittest
from pathlib import Path

from dashboard.cards import lists_card, table
from dashboard.overview import overview
from dashboard.tests.support import expanded_config

REPO = Path(__file__).resolve().parents[3]
CONFIG = expanded_config()
DIORAMA_URL = "/local/components/origami-dioramas/V9"


def build() -> dict:
    return overview(CONFIG, "1.0+test", DIORAMA_URL)


def cards(view: dict) -> list[dict]:
    return [c for s in view["views"][0]["sections"] for c in s["cards"]]


def walk(node):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from walk(value)


class TestOverview(unittest.TestCase):
    def setUp(self):
        self.view = build()
        self.sections = self.view["views"][0]["sections"]

    def test_every_light_of_a_room_page_is_counted_in_its_room_card(self):
        for room in CONFIG["rooms"]:
            card = next(
                c
                for c in cards(self.view)
                if c.get("tap_action", {}).get("navigation_path") == f"/lovelace/{room['id']}"
            )
            self.assertEqual(
                card["variables"]["cfg"]["lights"],
                [i["entity"] for i in room.get("lights", [])],
            )

    def test_the_weather_card_reads_the_installed_diorama_folder(self):
        weather = next(c for c in cards(self.view) if c["type"] == "custom:origami-weather")
        self.assertEqual(weather["weather_entity"], CONFIG["weather"])
        self.assertEqual(weather["weather_image_path"], f"{DIORAMA_URL}/light/")
        self.assertEqual(weather["weather_image_path_dark"], f"{DIORAMA_URL}/dark/")


class TestWasherTile(unittest.TestCase):
    def test_the_washer_tile_shows_only_while_the_washer_is_active(self):
        washer = CONFIG["registry"]["washer"]
        tile = next(c for c in cards(build()) if c.get("card", {}).get("name") == "Washing machine")
        self.assertEqual(tile["conditions"], [{"condition": "state", "entity": washer["active"], "state": "on"}])
        self.assertEqual(tile["card"]["entity"], washer["status"])
        self.assertEqual(tile["card"]["state_content"], ["overview"])


class TestSelectableText(unittest.TestCase):
    def test_tables_and_lists_allow_selecting_text(self):
        for card in (table("return '';"), lists_card("return '';")):
            field = card["styles"]["custom_fields"]["t"]
            self.assertIn({"user-select": "text"}, field)
            self.assertIn({"pointer-events": "auto"}, field)


class TestPowerTile(unittest.TestCase):
    def test_the_power_tile_opens_the_generated_energy_view(self):
        tile = next(
            c
            for s in build()["views"][0]["sections"]
            for c in s["cards"]
            if c.get("tap_action", {}).get("navigation_path") == "/lovelace/energy"
        )
        self.assertEqual(tile["grid_options"], {"columns": "full"})


if __name__ == "__main__":
    unittest.main()
