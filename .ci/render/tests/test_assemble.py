"""Tests for assemble."""

import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

import assemble

REPO = Path(__file__).resolve().parents[3]
REAL_CONFIG = assemble.load_config(REPO / "sites" / "vie" / "dashboard" / "config.yaml")
REGISTRY = REAL_CONFIG["registry"]
QUIET = assemble.load_yaml(REPO / ".ci" / "render" / "fixtures" / "quiet.yaml")
NO_REGISTRY = {
    "presence": "switch.reg_presence",
    "pill": {key: f"sensor.reg_{key}" for key in ("alarm", "lock", "smoke", "leak", "doors", "battery", "sun")},
    "ups": {key: f"sensor.reg_ups_{key}" for key in ("data", "charge", "setpoint", "runtime", "status")},
    "doors": {},
    "motion": {},
    "safety": [],
    "bat_rooms": {},
    "bat_names": {},
    "faults": [],
    "maint": [],
    "washer": {key: f"sensor.reg_washer_{key}" for key in ("err", "msg", "active", "status")},
    "inverter": {"status": "sensor.reg_inv_status", "err": "sensor.reg_inv_err"},
}
CONFIG = {
    "registry": NO_REGISTRY,
    "weather": "weather.home",
    "weather_details": {key: f"sensor.w_{key}" for key in ("today_low", "today_high", "updated", "stale")},
    "house": {key: f"sensor.h_{key}" for key in ("ac_status", "grid_import_power", "grid_export_power")},
    "energy": {
        "solar_power": "sensor.e_pv",
        "own_use_power": "sensor.e_own",
        "produced_today": "sensor.e_prod",
        "own_use_today": "sensor.e_own_today",
        "exported_today": "sensor.e_exp",
        "imported_today": "sensor.e_imp",
        "devices": [{"name": "D", "entity": "sensor.e_dev", "icon": "mdi:x", "color": "blue"}],
    },
    "tech": {
        "power": "sensor.t_power",
        "ups_load": "sensor.t_load",
        "adguard": {k: f"sensor.t_ag_{k}" for k in ("protection", "filtering", "queries", "blocked", "ratio", "speed")},
        "backup": {k: f"sensor.t_bk_{k}" for k in ("state", "last", "next", "attempted", "size", "automation")},
        "zwave": [
            {
                "name": "N",
                "status": "sensor.t_node",
                "last": "sensor.t_last",
                "entity": "sensor.t_ent",
            }
        ],
    },
    "outdoor": [
        {
            "name": "S",
            "temperature": "sensor.o_t",
            "humidity": "sensor.o_h",
            "color": "blue",
        }
    ],
    "rooms": [
        {
            "id": "room",
            "safety": "switch.safe",
            "status": [],
            "lights": [{"name": "A", "entity": "light.a"}],
            "plugs": [
                {
                    "name": "P",
                    "entity": "switch.p",
                    "power": "sensor.p_power",
                    "fault_prefix": "binary_sensor.p",
                }
            ],
        }
    ],
}
FIXTURE = {
    "domains": {
        "light": {"state": "off", "attributes": {"x": 1}},
        "switch": {"state": "off"},
        "binary_sensor": {"state": "off"},
        "sensor": {"state": "0"},
    },
    "skip_domains": ["weather"],
    "post_twice": ["sensor"],
}


class TestBuildStates(unittest.TestCase):
    def test_states_skip_and_twice(self):
        first, second = assemble.build_states(CONFIG, FIXTURE)
        ids = [s["entity_id"] for s in first]
        self.assertEqual(ids, sorted(ids))
        self.assertIn("light.a", ids)
        self.assertIn("sensor.p_power", ids)
        self.assertNotIn("weather.home", ids)
        self.assertEqual(first[ids.index("light.a")]["attributes"], {"x": 1})
        self.assertEqual(
            {s["entity_id"] for s in second},
            {i for i in ids if i.startswith("sensor.")},
        )
        self.assertEqual(
            next(s for s in second if s["entity_id"] == "sensor.p_power"),
            {"entity_id": "sensor.p_power", "state": "1.0", "attributes": {}},
        )

    def test_unknown_domain_fails(self):
        fixture = {**FIXTURE, "domains": {"light": {"state": "off"}}}
        with self.assertRaisesRegex(assemble.AssembleException, "no entry for domain"):
            assemble.build_states(CONFIG, fixture)

    def test_generated_entities_get_no_state(self):
        first, second = assemble.build_states(CONFIG, FIXTURE, ["light.a", "sensor.p_power"])
        posted = {s["entity_id"] for s in first + second}
        self.assertNotIn("light.a", posted)
        self.assertNotIn("sensor.p_power", posted)
        self.assertIn("switch.p", posted)

    def test_non_numeric_twice_fails(self):
        fixture = {**FIXTURE, "post_twice": ["light"]}
        with self.assertRaisesRegex(assemble.AssembleException, "numeric"):
            assemble.build_states(CONFIG, fixture)


class TestRegistryStates(unittest.TestCase):
    NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)

    def setUp(self):
        self.states = {s["entity_id"]: s for s in assemble.registry_states(REGISTRY, self.NOW, QUIET)}

    def test_every_registry_entity_has_a_state_and_nothing_else_does(self):
        self.assertEqual(set(self.states), set(assemble.registry_entities(REGISTRY)))

    def test_the_generic_states_leave_registry_entities_to_the_quiet_scenario(self):
        config = {**CONFIG, "registry": REGISTRY}
        fixture = {
            **FIXTURE,
            "domains": {**FIXTURE["domains"], "binary_sensor": {"state": "off"}},
        }
        first, _ = assemble.build_states(config, fixture)
        self.assertFalse({s["entity_id"] for s in first} & set(self.states))

    def test_a_registry_key_without_a_fixture_entry_fails(self):
        quiet = {**QUIET, "washer": {key: value for key, value in QUIET["washer"].items() if key != "status"}}
        with self.assertRaisesRegex(assemble.AssembleException, r"washer\.status"):
            assemble.registry_states(REGISTRY, self.NOW, quiet)

    def test_groups_list_their_members(self):
        pill = REGISTRY["pill"]
        smoke = self.states[pill["smoke"]]["attributes"]["entity_id"]
        kind = REGISTRY["kinds"]["smoke"]
        self.assertEqual(smoke, [i["entity"] for i in REGISTRY["safety"] if i["kind"] == kind])
        self.assertEqual(
            self.states[pill["doors"]]["attributes"]["entity_id"],
            list(REGISTRY["doors"]),
        )

    def test_the_generated_groups_are_left_to_the_package(self):
        pill = REGISTRY["pill"]
        groups = [pill[key] for key in ("smoke", "leak", "doors")]
        states = assemble.registry_states(REGISTRY, self.NOW, QUIET, groups)
        posted = {s["entity_id"] for s in states}
        self.assertFalse(posted & set(groups))
        self.assertEqual(posted, set(self.states) - set(groups))


class TestListSensorFixtures(unittest.TestCase):
    FIXTURE = assemble.load_yaml(REPO / ".ci" / "render" / "fixtures" / "attributes.yaml")

    def config(self, **ignore) -> dict:
        return {"ignore": {**REAL_CONFIG["ignore"], **ignore}}

    def test_a_removed_pattern_fails(self):
        with self.assertRaisesRegex(assemble.AssembleException, r"by_pattern.*no longer matches ignore\.patterns"):
            assemble.list_sensor_fixtures(self.config(patterns=[]), self.FIXTURE)

    def test_a_removed_restored_pattern_fails(self):
        with self.assertRaisesRegex(assemble.AssembleException, r"by_restored.*ignore\.restored_patterns"):
            assemble.list_sensor_fixtures(self.config(restored_patterns=[]), self.FIXTURE)

    def test_a_pattern_that_now_matches_a_listed_entity_fails(self):
        with self.assertRaisesRegex(assemble.AssembleException, r"outage.*now matches ignore\.patterns"):
            assemble.list_sensor_fixtures(self.config(patterns=[".*"]), self.FIXTURE)

    def test_an_ignored_entity_fails(self):
        entity = self.FIXTURE["list_sensors"]["outage"]["entity_id"]
        with self.assertRaisesRegex(assemble.AssembleException, "outage.*ignore.entities"):
            assemble.list_sensor_fixtures(self.config(entities=[entity]), self.FIXTURE)

    def test_a_missing_role_fails(self):
        with self.assertRaisesRegex(assemble.AssembleException, "no entry update"):
            assemble.list_sensor_fixtures(REAL_CONFIG, {"list_sensors": {}})


class TestThemeVariables(unittest.TestCase):
    def test_only_differing_variables_capped(self):
        light = {f"v{i}": "a" for i in range(30)} | {"same": "x"}
        dark = {f"v{i}": "b" for i in range(30)} | {"same": "x"}
        result = assemble.theme_variables({"T": {"modes": {"light": light, "dark": dark}}})
        self.assertEqual(len(result["T"]), assemble.THEME_VARIABLES)
        self.assertNotIn("same", result["T"])

    def test_identical_modes_fail(self):
        theme = {"modes": {"light": {"a": "1"}, "dark": {"a": "1"}}}
        with self.assertRaises(assemble.AssembleException):
            assemble.theme_variables({"T": theme})


class TestUnavailableProbe(unittest.TestCase):
    def write(self, text):
        folder = Path(tempfile.mkdtemp())
        (folder / assemble.PACKAGE_FILE).write_text(text, encoding="utf-8")
        return folder

    def test_grace_becomes_zero_and_ignored_are_set(self):
        folder = self.write("template:\n  - variables:\n      unavailable: '{% set grace_minutes = 15 %}x'\n")
        probe = assemble.unavailable_probe(folder, ["sensor.a", "sensor.b"])
        self.assertIn("set grace_minutes = 0", probe)
        self.assertIn('["sensor.a", "sensor.b"]', probe)

    def test_missing_grace_setting_fails(self):
        folder = self.write("template:\n  - variables:\n      unavailable: x\n")
        with self.assertRaisesRegex(assemble.AssembleException, "grace_minutes"):
            assemble.unavailable_probe(folder, ["sensor.a", "sensor.b"])

    def test_no_ignored_entity_fails(self):
        folder = self.write("template:\n  - variables:\n      unavailable: '{% set grace_minutes = 1 %}'\n")
        with self.assertRaisesRegex(assemble.AssembleException, "at least one"):
            assemble.unavailable_probe(folder, [])


class TestDashboardUrls(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name, view in (("home.yaml", "home"), ("hub.yaml", "hub")):
            (self.root / name).write_text(f"views:\n  - path: {view}\n", encoding="utf-8")
        self.lovelace = self.root / "lovelace"
        self.lovelace.mkdir()

    def register(self, **keys: str) -> None:
        (self.lovelace / "dashboards.yaml").write_text(
            "".join(f"{key}:\n  filename: dashboard_generated/{name}\n" for key, name in keys.items()),
            encoding="utf-8",
        )

    def urls(self) -> tuple[str, str]:
        return assemble.dashboard_urls(self.lovelace, self.root / "home.yaml", self.root / "hub.yaml")

    def test_urls_come_from_the_registration(self):
        self.register(lovelace=assemble.DASHBOARD_FILE, **{"tech-hub": assemble.TECH_HUB_FILE})
        self.assertEqual(self.urls(), ("/lovelace/home", "/tech-hub/hub"))

    def test_an_unregistered_dashboard_fails(self):
        self.register(lovelace=assemble.DASHBOARD_FILE)
        with self.assertRaisesRegex(assemble.AssembleException, "no dashboard"):
            self.urls()


class TestPackageSensors(unittest.TestCase):
    def test_sensor_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / assemble.PACKAGE_FILE).write_text(
                "template:\n  - sensor:\n      - name: A\n        default_entity_id: sensor.a\n",
                encoding="utf-8",
            )
            self.assertEqual(assemble.package_sensors(Path(tmp)), ["sensor.a"])

    def test_missing_file_fails(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            self.assertRaisesRegex(assemble.AssembleException, "missing generated package"),
        ):
            assemble.package_sensors(Path(tmp))

    def test_no_sensor_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / assemble.PACKAGE_FILE).write_text("template: []\n", encoding="utf-8")
            with self.assertRaisesRegex(assemble.AssembleException, "no template sensor"):
                assemble.package_sensors(Path(tmp))


if __name__ == "__main__":
    unittest.main()
