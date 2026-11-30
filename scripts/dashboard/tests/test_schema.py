"""Tests for the config schema."""

import copy
import re
import unittest

from dashboard.schema import (
    ENTITY,
    ENTITY_ID,
    Int,
    List,
    Obj,
    SchemaException,
    Str,
    entity_ids,
    expand,
    validate,
    walk,
)
from dashboard.tests.support import (
    add_plug,
    add_room,
    add_smoke_detector,
    expanded_config,
    index_of,
    move_washer,
    other_room,
    real_config,
    room_named,
    room_with,
    smoke_item,
)


def problems_of(config: dict) -> list[str]:
    with unittest.TestCase().assertRaises(SchemaException) as caught:
        validate(config)
    return caught.exception.problems


class TestCrossChecks(unittest.TestCase):
    def test_a_registry_room_that_no_room_has_is_rejected(self):
        config = real_config()
        config["registry"]["safety"][0]["room"] = "Offce"
        self.assertTrue(any("safety[0].room: 'Offce' is no room name or tab" in p for p in problems_of(config)))

    def test_a_battery_in_two_rooms_is_rejected(self):
        config = real_config()
        first = room_with(config, "batteries")
        second = next(r for r in config["rooms"] if r is not first and r.get("batteries"))
        first_at, second_at = sorted((index_of(config, first), index_of(config, second)))
        owner, later = config["rooms"][first_at], config["rooms"][second_at]
        later["batteries"].append(owner["batteries"][0])
        self.assertTrue(
            any(
                f"rooms[{second_at}].batteries: " in p and f"listed in rooms[{first_at}] already" in p
                for p in problems_of(config)
            )
        )

    def test_a_smoke_sensor_without_a_status_row_is_rejected(self):
        config = real_config()
        item = smoke_item(config)
        room = room_named(config, item["room"])
        room["status"] = [row for row in room["status"] if row["entity"] != item["entity"]]
        self.assertTrue(
            any(f"{item['entity']} has no smoke status row in room '{room['name']}'" in p for p in problems_of(config))
        )

    def test_a_smoke_row_in_another_room_than_the_registry_says_is_rejected(self):
        config = real_config()
        item = smoke_item(config)
        owner = room_named(config, item["room"])
        other = other_room(config, owner)
        row = next(r for r in owner["status"] if r["entity"] == item["entity"])
        owner["status"].remove(row)
        other["status"].insert(0, row)
        problems = problems_of(config)
        self.assertTrue(any(f"has no smoke status row in room '{owner['name']}'" in p for p in problems))
        self.assertTrue(any(f"{item['entity']} of '{other['name']}' is no smoke entry" in p for p in problems))

    def test_a_status_row_that_the_registry_does_not_know_is_rejected(self):
        config = real_config()
        room_with(config, "status")["status"].append(
            {"kind": "smoke", "name": "Extra", "entity": "binary_sensor.extra_smoke"}
        )
        self.assertTrue(any("is no smoke entry of registry.safety" in p for p in problems_of(config)))

    def test_a_safety_kind_that_the_kinds_lack_is_rejected(self):
        config = real_config()
        config["registry"]["safety"][0]["kind"] = "Smoke"
        self.assertTrue(any("safety[0].kind: expected one of" in p for p in problems_of(config)))

    def test_a_zwave_node_is_optional_for_a_registered_sensor(self):
        config = real_config()
        item = smoke_item(config)
        item.pop("zwave")
        validate(config)
        self.assertNotIn(item["entity"], [node["entity"] for node in expand(config)["tech"]["zwave"]])

    def test_a_contact_row_that_is_no_registered_door_is_rejected(self):
        config = real_config()
        room = room_with(config, "status")
        room["status"].append({"kind": "contact", "name": "Window", "entity": "binary_sensor.zz_test_window"})
        self.assertTrue(any(f"zz_test_window of '{room['name']}' is no door" in p for p in problems_of(config)))

    def test_a_door_without_a_contact_row_in_its_room_is_rejected(self):
        config = real_config()
        door, spec = next(iter(config["registry"]["doors"].items()))
        room = next(r for r in config["rooms"] if r["name"] not in spec["rooms"])
        spec["rooms"].append(room["name"])
        self.assertTrue(
            any(f"doors.{door}: room '{room['name']}' has no contact status row" in p for p in problems_of(config))
        )

    def test_armed_motion_must_be_a_motion_sensor_of_the_room(self):
        config = real_config()
        sensor, home = next(iter(config["registry"]["motion"].items()))
        room = next(r for r in config["rooms"] if r["name"] != home)
        room["armed_motion"] = [sensor]
        at = index_of(config, room)
        self.assertTrue(any(f"rooms[{at}].armed_motion: {sensor}" in p for p in problems_of(config)))

    def test_a_room_id_that_is_the_path_of_another_view_is_rejected(self):
        config = real_config()
        config["rooms"][0]["id"] = "energy"
        self.assertTrue(any("is the path of another view" in p for p in problems_of(config)))


class TestIgnorePatterns(unittest.TestCase):
    def test_an_invalid_regular_expression_is_rejected(self):
        config = real_config()
        config["ignore"]["patterns"].append("(unclosed")
        self.assertTrue(any("ignore.patterns[" in p and "not a regular expression" in p for p in problems_of(config)))


class TestValueChecks(unittest.TestCase):
    def test_a_color_that_home_assistant_lacks_is_rejected(self):
        config = real_config()
        config["rooms"][0]["color"] = "purle"
        self.assertTrue(any("rooms[0].color" in p for p in problems_of(config)))

    def test_an_invalid_battery_skip_pattern_is_rejected(self):
        config = real_config()
        config["registry"]["bat_skip"]["skip"].append("(unclosed")
        self.assertTrue(any("bat_skip.skip[" in p and "not a regular expression" in p for p in problems_of(config)))


class TestRoomSafetyRows(unittest.TestCase):
    def test_a_summary_row_in_the_config_is_rejected(self):
        config = real_config()
        room = room_with(config, "status")
        room["status"].append(
            {"kind": "summary", "name": "Safety", "entity": f"binary_sensor.{room['id']}_safety_status"}
        )
        at = index_of(config, room)
        self.assertTrue(
            any(
                p.startswith(f"config.rooms[{at}].status[") and "kind: expected one of" in p
                for p in problems_of(config)
            )
        )

    def test_a_detector_in_no_room_with_a_battery_is_rejected(self):
        config = real_config()
        for room in config["rooms"]:
            room.pop("batteries", None)
        problems = [p for p in problems_of(config) if "has no status row in a room that lists a battery" in p]
        monitored = {i["entity"] for i in config["registry"]["safety"]} | set(config["registry"]["doors"])
        self.assertEqual(len(problems), len(monitored))

    def test_a_door_needs_a_battery_in_one_of_its_rooms_only(self):
        config = real_config()
        door, spec = next(iter(config["registry"]["doors"].items()))
        keep = room_named(config, spec["rooms"][0])
        other = other_room(config, keep)
        # make the door a shared one: a second room shows it too
        if other["name"] not in spec["rooms"]:
            spec["rooms"].append(other["name"])
        if not any(row["entity"] == door for row in other["status"]):
            other["status"].append({"kind": "contact", "name": "Shared", "entity": door})
        # drop the batteries of every room but one that shows the door
        for room in config["rooms"]:
            if room is not keep:
                room.pop("batteries", None)
        problems = [p for p in problems_of(config) if door in p and "lists a battery" in p]
        self.assertEqual(problems, [])


class TestGeneratedSafety(unittest.TestCase):
    def test_a_room_whose_safety_sensor_is_the_house_one_is_rejected(self):
        config = real_config()
        config["rooms"][1]["id"] = "house"
        self.assertTrue(any("rooms[1].id: " in p and "is the house safety sensor" in p for p in problems_of(config)))

    def test_a_safety_sensor_must_be_a_binary_sensor(self):
        config = real_config()
        config["house"]["safety"] = "sensor.house_safety_status"
        self.assertTrue(any("house.safety: expected a binary_sensor entity ID" in p for p in problems_of(config)))

    def test_a_unique_id_used_twice_is_rejected(self):
        config = real_config()
        config["rooms"][1]["safety_unique_id"] = config["rooms"][0]["safety_unique_id"]
        self.assertTrue(any("is used twice" in p for p in problems_of(config)))

    def test_the_groups_must_be_group_entities(self):
        config = real_config()
        config["registry"]["pill"]["doors"] = "binary_sensor.doors"
        self.assertTrue(any("pill.doors: expected a group entity ID" in p for p in problems_of(config)))

    def test_an_empty_group_is_rejected(self):
        config = real_config()
        leak = config["registry"]["kinds"]["leak"]
        config["registry"]["safety"] = [i for i in config["registry"]["safety"] if i["kind"] != leak]
        for room in config["rooms"]:
            room["status"] = [r for r in room.get("status", []) if r["kind"] != "leak"]
        self.assertTrue(any("group.safety_water_leak_sensors would be empty" in p for p in problems_of(config)))


class TestDevices(unittest.TestCase):
    def test_the_config_needs_exactly_one_washer(self):
        config = real_config()
        washer = next(r for r in config["rooms"] if any(d["kind"] == "washer" for d in r.get("devices", [])))
        washer["devices"] = washer["devices"] * 2
        self.assertTrue(any("expected exactly one washer device" in p and "got 2" in p for p in problems_of(config)))
        washer.pop("devices")
        self.assertTrue(any("expected exactly one washer device" in p and "got 0" in p for p in problems_of(config)))

    def test_a_flag_row_without_a_value_is_rejected(self):
        config = real_config()
        room = room_with(config, "devices")
        at = index_of(config, room)
        device = next(d for d in room["devices"] if any(row["kind"] == "flag" for row in d.get("maint", [])))
        row = next(row for row in device["maint"] if row["kind"] == "flag")
        row.pop("value")
        self.assertTrue(
            any(
                p.startswith(f"config.rooms[{at}].devices[") and ".value: missing, required for kind flag" in p
                for p in problems_of(config)
            )
        )

    def test_the_inverter_room_must_be_the_energy_view(self):
        config = real_config()
        config["registry"]["inverter"]["room"] = config["rooms"][0]["name"]
        self.assertTrue(any("inverter.room: expected 'Energy'" in p for p in problems_of(config)))


class TestListLimits(unittest.TestCase):
    def test_outdoor_needs_exactly_two_stations(self):
        for stations in (1, 3):
            config = real_config()
            config["outdoor"] = (config["outdoor"] * 2)[:stations]
            self.assertTrue(
                any(
                    p.startswith("config.outdoor: expected exactly 2 entries")
                    and p.endswith("(the Garden page shows them as two halves)")
                    for p in problems_of(config)
                ),
                stations,
            )

    def test_the_tech_hub_needs_a_zwave_node(self):
        config = real_config()
        for item in config["registry"]["safety"]:
            item.pop("zwave", None)
        self.assertIn(
            "config.registry.safety: no entry has a zwave node, the Tech Hub shows a Z-Wave card", problems_of(config)
        )


class TestEntityIds(unittest.TestCase):
    # keys whose values look like entity IDs but are prefixes the generator completes
    PREFIX_KEYS = ("fault_prefix", "prefix")

    def entity_strings(self, value, key=""):
        if isinstance(value, dict):
            for k, v in value.items():
                if isinstance(k, str) and ENTITY_ID.match(k):
                    yield k
                yield from self.entity_strings(v, k)
        elif isinstance(value, list):
            for item in value:
                yield from self.entity_strings(item, key)
        elif isinstance(value, str) and key not in self.PREFIX_KEYS and ENTITY_ID.match(value):
            yield value

    def test_every_entity_of_the_config_is_listed(self):
        listed = set(entity_ids(expanded_config()))
        for config in (real_config(), expanded_config()):
            config.pop("ignore")
            self.assertLessEqual(set(self.entity_strings(config)), listed)

    def test_the_ignored_entities_are_left_out(self):
        config = expanded_config()
        listed = set(entity_ids(config))
        for entity in config["ignore"]["entities"]:
            self.assertNotIn(entity, listed)

    def test_a_new_entity_key_is_walked(self):
        spec = Obj({"a": ENTITY, "n": Int(0, 9)}, {"b": List(Obj({"c": ENTITY, "d": Str()}))})
        value = {"a": "light.a", "n": 1, "b": [{"c": "switch.c", "d": "light.not"}]}
        self.assertEqual(walk(spec, value), ["light.a", "switch.c"])

    def test_an_unknown_spec_type_is_refused(self):
        with self.assertRaises(TypeError):
            walk(object(), "light.a")

    def test_a_map_key_that_is_no_entity_id_is_rejected(self):
        config = real_config()
        config["registry"]["motion"]["Bad.Key"] = config["rooms"][0]["name"]
        self.assertTrue(
            any(
                re.match(r"config\.registry\.motion key 'Bad\.Key': expected an entity ID", p)
                for p in problems_of(config)
            )
        )


class TestSchema(unittest.TestCase):
    def test_accepts_the_real_config(self):
        validate(real_config())

    def test_rejects_unknown_key(self):
        config = real_config()
        config["thresholds"]["batery_low_percent"] = 10
        problems = problems_of(config)
        self.assertTrue(any(p.startswith("config.thresholds.batery_low_percent: unknown key") for p in problems))

    def test_rejects_missing_field(self):
        config = real_config()
        del config["rooms"][0]["name"]
        self.assertIn("config.rooms[0].name: missing required key", problems_of(config))

    def test_rejects_wrong_type(self):
        config = real_config()
        config["thresholds"]["list_cap"] = "twenty"
        self.assertIn(
            "config.thresholds.list_cap: expected an integer, got 'twenty'",
            problems_of(config),
        )

    def test_rejects_bad_entity_id(self):
        config = real_config()
        room = room_with(config, "lights")
        room["lights"][0]["entity"] = "Light.Kitchen"
        at = index_of(config, room)
        self.assertEqual(
            problems_of(config),
            [f"config.rooms[{at}].lights[0].entity: expected an entity ID like light.name, got 'Light.Kitchen'"],
        )

    def test_rejects_out_of_range_value(self):
        config = real_config()
        config["thresholds"]["comfort"]["cold_c"] = 99
        self.assertIn(
            "config.thresholds.comfort.cold_c: expected 0 to 40, got 99",
            problems_of(config),
        )

    def test_rejects_duplicate_room_id(self):
        config = real_config()
        config["rooms"].append(copy.deepcopy(config["rooms"][0]))
        self.assertTrue(any("duplicate room id" in p for p in problems_of(config)))

    def test_reports_every_problem(self):
        config = real_config()
        config["weather"] = 5
        config["extra"] = 1
        self.assertEqual(len(problems_of(config)), 2)

    def test_entity_ids_are_sorted_and_unique(self):
        ids = entity_ids(expanded_config())
        self.assertEqual(ids, sorted(set(ids)))
        self.assertIn(real_config()["weather"], ids)


class TestDerived(unittest.TestCase):
    """The values the generator derives equal what the config stated by hand before."""

    def setUp(self):
        self.config = expanded_config()

    def plug(self, entity: str) -> dict:
        return next(p for room in self.config["rooms"] for p in room.get("plugs", []) if p["entity"] == entity)

    def test_a_plug_gets_its_power_sensor_and_fault_prefix(self):
        self.assertEqual(
            self.plug("switch.living_room_plug_media"),
            {
                "name": "Media",
                "entity": "switch.living_room_plug_media",
                "toggle": False,
                "icon": "mdi:speaker",
                "color": "purple",
                "power": "sensor.living_room_plug_media_power",
                "fault_prefix": "binary_sensor.living_room_plug_media",
            },
        )
        self.assertEqual(self.plug("switch.office_plug_desk_daniel")["power"], "sensor.office_plug_desk_daniel_power")
        for room in self.config["rooms"]:
            for plug in room.get("plugs", []):
                base = plug["entity"].split(".", 1)[1]
                self.assertEqual(
                    (plug["power"], plug["fault_prefix"]), (f"sensor.{base}_power", f"binary_sensor.{base}")
                )

    def test_a_room_gets_its_safety_sensor_and_the_summary_row_last(self):
        living = room_named(self.config, "Living Room")
        self.assertEqual(living["safety"], "binary_sensor.living_room_safety_status")
        self.assertEqual(
            living["status"][-1],
            {"kind": "summary", "name": "Safety", "entity": "binary_sensor.living_room_safety_status"},
        )
        self.assertEqual(
            room_named(self.config, "Bathrooms")["status"],
            [{"kind": "summary", "name": "Safety", "entity": "binary_sensor.bathrooms_safety_status"}],
        )
        for room in self.config["rooms"]:
            self.assertEqual(room["safety"], f"binary_sensor.{room['id']}_safety_status")
            self.assertEqual([r for r in room["status"] if r["kind"] == "summary"], [room["status"][-1]])
            self.assertEqual(room["status"][-1]["entity"], room["safety"])

    def test_the_zwave_nodes_come_from_the_registry_in_its_order(self):
        nodes = self.config["tech"]["zwave"]
        self.assertEqual(
            nodes[0],
            {
                "name": "Office smoke",
                "status": "sensor.ass1_node_status",
                "last": "sensor.ass1_last_seen",
                "entity": "binary_sensor.ass1_smoke_detected",
            },
        )
        self.assertEqual(nodes[1]["status"], "sensor.node_42_node_status")
        self.assertEqual(nodes[-1]["name"], "Utility flood")
        written = [item for item in real_config()["registry"]["safety"] if "zwave" in item]
        self.assertEqual([(n["entity"], n["last"]) for n in nodes], [(i["entity"], i["last"]) for i in written])
        self.assertFalse(any("zwave" in item for item in self.config["registry"]["safety"]))

    def test_the_registry_washer_comes_from_the_washer_device(self):
        self.assertEqual(
            self.config["registry"]["washer"],
            {
                "room": "Utility",
                "err": "binary_sensor.lg_washer_error",
                "msg": "sensor.lg_washer_error_message",
                "active": "binary_sensor.washing_machine_active",
                "status": "sensor.washing_machine_status",
            },
        )

    def test_the_maintenance_rows_come_from_the_printer_and_the_vacuum(self):
        rows = {row["entity"]: row for row in self.config["registry"]["maint"]}
        self.assertEqual(
            rows["sensor.tea_room_roborock_strainer_time_left"],
            {
                "kind": "left",
                "name": "Clean strainer",
                "room": "Living Room",
                "icon": "mdi:robot-vacuum-alert",
                "entity": "sensor.tea_room_roborock_strainer_time_left",
                "device": "Roborock",
                "text": "Roborock strainer needs cleaning",
            },
        )
        self.assertEqual(
            rows["binary_sensor.tea_room_roborock_water_shortage"],
            {
                "kind": "flag",
                "name": "Fill the water tank",
                "room": "Living Room",
                "icon": "mdi:water-alert-outline",
                "entity": "binary_sensor.tea_room_roborock_water_shortage",
                "device": "Roborock",
                "text": "Roborock water tank is empty",
                "value": "Empty",
                "headline": False,
            },
        )
        self.assertEqual(
            rows["binary_sensor.office_dcp_l2620dw_paper_jam"],
            {
                "kind": "flag",
                "name": "Paper jam",
                "room": "Office",
                "icon": "mdi:printer-alert",
                "entity": "binary_sensor.office_dcp_l2620dw_paper_jam",
                "device": "Printer",
                "text": "Printer has a paper jam",
                "value": "Jam",
                "headline": True,
            },
        )
        self.assertNotIn("headline", rows["sensor.dcp_l2620dw_black_toner_remaining"])
        for room in self.config["rooms"]:
            for device in room.get("devices", []):
                self.assertFalse({"maint", "headline"} & set(device))
                self.assertFalse(any("alert" in item for item in device.get("consumables", [])))
                if device["kind"] == "vacuum":
                    left = [
                        r
                        for r in self.config["registry"]["maint"]
                        if r["kind"] == "left" and r["device"] == device["name"]
                    ]
                    self.assertEqual([r["entity"] for r in left], [c["entity"] for c in device["consumables"]])

    def test_the_energy_devices_are_the_marked_plugs_then_the_listed_devices(self):
        devices = self.config["energy"]["devices"]
        self.assertEqual(
            devices[0],
            {
                "name": "Living Room media",
                "entity": "sensor.living_room_plug_media_power",
                "icon": "mdi:speaker",
                "color": "purple",
            },
        )
        self.assertEqual(devices[3]["name"], "Office desk Daniel")
        self.assertEqual(devices[-1], real_config()["energy"]["devices"][-1])
        marked = [p for room in real_config()["rooms"] for p in room.get("plugs", []) if p.get("energy")]
        self.assertEqual(
            [d["entity"] for d in devices[: len(marked)]], [self.plug(p["entity"])["power"] for p in marked]
        )
        self.assertFalse(any("energy" in p for room in self.config["rooms"] for p in room.get("plugs", [])))


class TestRecipes(unittest.TestCase):
    """A room, a plug, a smoke detector and a moved washer, written as the recipes say, validate."""

    def test_the_recipe_additions_validate_and_derive(self):
        config = real_config()
        room = add_room(config, "zz_test_room", "ZZ Test Room")
        add_plug(room, "Lamp", "switch.zz_test_plug_lamp")
        add_smoke_detector(config, room, "zz_test")
        move_washer(config, room)
        validate(config)
        expanded = expand(config)
        derived = room_named(expanded, "ZZ Test Room")
        self.assertEqual(derived["safety"], "binary_sensor.zz_test_room_safety_status")
        self.assertEqual(derived["plugs"][0]["power"], "sensor.zz_test_plug_lamp_power")
        self.assertIn("ZZ Test Room lamp", [d["name"] for d in expanded["energy"]["devices"]])
        self.assertEqual(expanded["tech"]["zwave"][-1]["status"], "sensor.zz_test_node_status")
        self.assertEqual(expanded["registry"]["washer"]["room"], "ZZ Test Room")
