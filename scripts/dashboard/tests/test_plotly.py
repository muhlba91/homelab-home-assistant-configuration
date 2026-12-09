"""Tests for the Plotly graph heroes."""

import unittest

from dashboard.cards import NO_ACTION
from dashboard.plotly import GEOMETRY, STATION_GEOMETRY, energy_graph, hub_graph, room_graph, station_graph
from dashboard.rooms.climate import hero_card, station_hero
from dashboard.tests.support import expanded_config

CONFIG = expanded_config()


def room(phone: bool = False) -> dict:
    """Return the room graph card, wide or phone layout."""
    return room_graph("sensor.t", "sensor.h", GEOMETRY[phone])


class TestPlotlyGraphs(unittest.TestCase):
    def test_graphs_are_interactive(self):
        for card in (
            room(),
            station_graph("sensor.t", STATION_GEOMETRY[False]),
            hub_graph("sensor.p"),
            energy_graph("sensor.a", "sensor.b", "sensor.c"),
        ):
            self.assertNotIn("staticPlot", card["config"])
            self.assertEqual(card["layout"]["hovermode"], "x")

    def test_room_graph_hovers_on_its_two_lines_only(self):
        hovered = [e for e in room()["entities"] if e.get("hovertemplate")]
        self.assertEqual([(t["yaxis"], t["fill"]) for t in hovered], [("y", "tonexty"), ("y2", "tonexty")])

    def test_base_and_cap_traces_stay_out_of_the_hover(self):
        for entity in room()["entities"] + station_graph("sensor.t", STATION_GEOMETRY[False])["entities"]:
            if entity.get("fill") != "tonexty":
                self.assertEqual(entity["hoverinfo"], "skip")
                self.assertIsNone(entity["hovertemplate"])

    def test_y_axes_carry_the_unit_and_the_grid_follows_the_left_one(self):
        layout = room()["layout"]
        for axis, entity in (("yaxis", "sensor.t"), ("yaxis2", "sensor.h")):
            self.assertTrue(layout[axis]["showticklabels"])
            self.assertIn(f"hass.states['{entity}']", layout[axis]["ticksuffix"])
        self.assertTrue(layout["yaxis"]["showgrid"])
        self.assertFalse(layout["yaxis2"]["showgrid"])

    def test_room_station_and_hub_graphs_label_their_y_axes(self):
        for card in (
            room(),
            station_graph("sensor.t", STATION_GEOMETRY[False]),
            hub_graph("sensor.p"),
        ):
            self.assertTrue(card["layout"]["yaxis"]["showticklabels"])
            self.assertIn("hass.states[", card["layout"]["yaxis"]["ticksuffix"])
        self.assertEqual(room()["layout"]["yaxis2"]["tickformat"], ".0f")

    def test_energy_hover_labels_the_stacked_values(self):
        card = energy_graph("sensor.a", "sensor.b", "sensor.c")
        self.assertEqual([t["stackgroup"] for t in card["entities"]], ["pos", "pos", "neg"])
        for trace, label in zip(card["entities"], ("solar", "house", "export"), strict=True):
            self.assertIn(label, trace["hovertemplate"])

    def test_time_label_at_the_axis_is_invisible_and_the_tooltip_has_its_own_style(self):
        for card in (room(), energy_graph("sensor.a", "sensor.b", "sensor.c"), hub_graph("sensor.p")):
            self.assertEqual(card["layout"]["hoverlabel"]["bgcolor"], "rgba(0,0,0,0)")
            self.assertEqual(card["layout"]["hoverlabel"]["font"]["color"], "rgba(0,0,0,0)")
            hovered = [e for e in card["entities"] if e.get("hovertemplate")]
            self.assertTrue(hovered)
            for entity in hovered:
                self.assertNotEqual(entity["hoverlabel"]["bgcolor"], "rgba(0,0,0,0)")

    def test_wide_cards_label_every_three_hours_and_compact_ones_five_ticks(self):
        wide, compact = room()["layout"]["xaxis"], room(phone=True)["layout"]["xaxis"]
        self.assertEqual(wide["dtick"], 3 * 3600 * 1000)
        self.assertNotIn("nticks", wide)
        self.assertEqual(compact["nticks"], 5)
        self.assertNotIn("dtick", compact)

    def test_heroes_do_not_open_the_dialog_on_tap(self):
        room_config = next(r for r in CONFIG["rooms"] if r.get("climate"))
        self.assertEqual(hero_card(room_config)["tap_action"], NO_ACTION)
        self.assertEqual(station_hero(CONFIG, 0)["tap_action"], NO_ACTION)
