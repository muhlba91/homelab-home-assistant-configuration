"""Assemble the CI Home Assistant config folder and the plan the smoke test reads."""

import argparse
import json
import re
import shutil
import sys
from collections.abc import Collection
from datetime import UTC, datetime
from pathlib import Path
from string import Template

import yaml

from dashboard.backend import ALERT_TEXTS, CLEAR_TEXT, MOTION_TEXT, safety_entities, safety_groups
from dashboard.build import DASHBOARD_FILE, PACKAGE_FILE, TECH_HUB_FILE, load_config
from dashboard.schema import GROUP_NAMES, SchemaException, entity_ids, registry_entities
from dashboard.themes import BASE_NAME, PAGE_NAME

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]

THEME_VARIABLES = 15
ENTITY_ID = re.compile(r"[a-z_]+\.\w+")


class AssembleException(Exception):
    """Raised when the CI inputs cannot be assembled."""


def load_yaml(path: Path) -> dict:
    """Return the parsed mapping of a YAML file, empty if the file is empty.

    path: the YAML file
    """
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def build_states(config: dict, fixture: dict, generated: Collection[str] = ()) -> tuple[list[dict], list[dict]]:
    """Return the first and the second state pass for every entity the config lists.

    The entities of the generated package are real in the gate and get no posted state.

    config: a validated generator config
    fixture: the parsed attributes fixture
    generated: entity IDs the generated package defines
    """
    first = []
    second = []
    skipped = set(fixture.get("skip_domains", []))
    quiet = set(registry_entities(config["registry"])) | set(generated)
    twice = set(fixture.get("post_twice", []))
    domains = fixture["domains"]
    for entity_id in entity_ids(config):
        domain = entity_id.split(".")[0]
        if domain in skipped or entity_id in quiet:
            continue
        if domain not in domains:
            raise AssembleException(f"{entity_id}: no entry for domain {domain!r} in fixtures/attributes.yaml")
        entry = domains[domain]
        state = str(entry["state"])
        attributes = entry.get("attributes", {})
        first.append({"entity_id": entity_id, "state": state, "attributes": attributes})
        if domain in twice:
            try:
                other = str(float(state) + 1)
            except ValueError as ex:
                raise AssembleException(
                    f"{entity_id}: domain {domain!r} is posted twice, its state must be numeric"
                ) from ex
            second.append({"entity_id": entity_id, "state": other, "attributes": attributes})
    return first, second


def _quiet_state(entry: dict, stamp: str) -> tuple[str, dict]:
    """Return the state and the attributes of a quiet fixture entry with $now replaced.

    entry: a fixture entry with a state and optional attributes
    stamp: the time the scenario is built, as an ISO string
    """
    attributes = {key: stamp if value == "$now" else value for key, value in entry.get("attributes", {}).items()}
    return str(entry["state"]).replace("$now", stamp), attributes


def registry_states(registry: dict, now: datetime, quiet: dict, generated: Collection[str] = ()) -> list[dict]:
    """Return the quiet scenario for every entity the alert registry reads.

    Nothing is wrong: the alarm is disarmed, the door locked, every sensor off, batteries full,
    nothing due, every safety sensor reported just now. The smoke test changes single states from here.
    The safety groups get a state only if the generated package does not define them.

    registry: the registry section of a validated config
    now: the time the last-seen sensors report
    quiet: the parsed quiet fixture, keyed by registry section and key
    generated: entity IDs the generated package defines
    """
    stamp = now.isoformat()
    # a binary sensor is off and any other entity reads 80 unless the fixture says otherwise
    states: dict[str, tuple[str, dict]] = {
        entity: (
            "off" if entity.startswith(("binary_sensor.", "switch.")) else "80",
            {},
        )
        for entity in registry_entities(registry)
    }
    pill = registry["pill"]
    smoke = [i["entity"] for i in registry["safety"] if i["kind"] == registry["kinds"]["smoke"]]
    leak = [i["entity"] for i in registry["safety"] if i["kind"] == registry["kinds"]["leak"]]
    states[pill["smoke"]] = ("off", {"entity_id": smoke})
    states[pill["leak"]] = ("off", {"entity_id": leak})
    states[pill["doors"]] = ("off", {"entity_id": list(registry["doors"])})
    roles = {
        "pill": ("alarm", "lock", "sun"),
        **{
            section: [key for key, value in registry[section].items() if ENTITY_ID.fullmatch(str(value))]
            for section in ("ups", "washer", "inverter")
        },
    }
    for section, keys in roles.items():
        for key in keys:
            entry = quiet.get(section, {}).get(key)
            if entry is None:
                raise AssembleException(f"registry {section}.{key}: no entry in fixtures/quiet.yaml")
            states[registry[section][key]] = _quiet_state(entry, stamp)
    for item in registry["safety"]:
        states[item["last"]] = _quiet_state(quiet["safety_last"], stamp)
    for entity in [e for entities in registry["bat_rooms"].values() for e in entities]:
        states[entity] = (states[entity][0], {"device_class": "battery"})
    for item in registry["maint"]:
        if item["kind"] == "bad":
            states[item["entity"]] = (item["ok"][0], {})
        elif item["kind"] in quiet.get("maint", {}):
            states[item["entity"]] = _quiet_state(quiet["maint"][item["kind"]], stamp)
    return [
        {"entity_id": entity, "state": state, "attributes": attributes}
        for entity, (state, attributes) in sorted(states.items())
        if entity not in generated
    ]


def _matches(patterns: list[str], entity_id: str) -> bool:
    """Return whether any pattern matches from the start of the entity ID, as the generated templates do.

    patterns: regular expressions of the config
    entity_id: the entity ID
    """
    return any(re.match(f"(?:{pattern})", entity_id) for pattern in patterns)


def list_sensor_fixtures(config: dict, fixture: dict) -> dict[str, dict]:
    """Return the entities the smoke test seeds for the list sensors, checked against the ignore rules.

    config: a validated generator config
    fixture: the parsed attributes fixture
    """
    ignore = config["ignore"]
    patterns = ignore.get("patterns", [])
    restored = ignore.get("restored_patterns", [])
    seeded = fixture["list_sensors"]
    # role: (matches ignore.patterns, matches ignore.restored_patterns)
    wanted = {
        "update": None,
        "outage": (False, False),
        "by_pattern": (True, None),
        "by_restored": (False, True),
        "restored_live": (False, True),
    }
    for role, rules in wanted.items():
        if role not in seeded:
            raise AssembleException(f"fixtures/attributes.yaml: list_sensors has no entry {role}")
        entity_id = seeded[role]["entity_id"]
        if entity_id in ignore["entities"]:
            raise AssembleException(f"list_sensors.{role}: {entity_id} is in ignore.entities of the config")
        if rules is None:
            continue
        for name, found, want in (
            ("patterns", _matches(patterns, entity_id), rules[0]),
            ("restored_patterns", _matches(restored, entity_id), rules[1]),
        ):
            if want is not None and found != want:
                raise AssembleException(
                    f"list_sensors.{role}: {entity_id} {'no longer matches' if want else 'now matches'} "
                    f"ignore.{name} in the config, change the entity in fixtures/attributes.yaml or the rule"
                )
    return {role: seeded[role] for role in wanted}


def theme_variables(themes: dict) -> dict[str, list[str]]:
    """Return per theme the names of variables set in both modes with different values.

    themes: the parsed themes mapping
    """
    result = {}
    for name, theme in themes.items():
        modes = theme.get("modes", {})
        light = modes.get("light", {})
        dark = modes.get("dark", {})
        names = [key for key in light if key in dark and light[key] != dark[key]]
        if not names:
            raise AssembleException(f"theme {name}: no variable differs between light and dark")
        result[name] = names[:THEME_VARIABLES]
    return result


SYNC_AUTOMATION = "automation/system/sync_configuration.yaml"


def dashboard_urls(lovelace: Path, overview: Path, tech_hub: Path) -> tuple[str, str]:
    """Return the URL of the first Overview view and of the Tech Hub as the real registration serves them.

    lovelace: the lovelace folder of the configuration tree, with the dashboards registration
    overview: the generated Overview file
    tech_hub: the generated Tech Hub file
    """
    registered = {}
    for file in sorted(lovelace.glob("*.yaml")):
        for key, dashboard in load_yaml(file).items():
            registered[dashboard["filename"]] = key
    urls = []
    for generated, name in ((overview, DASHBOARD_FILE), (tech_hub, TECH_HUB_FILE)):
        key = registered.get(f"dashboard_generated/{name}")
        if key is None:
            raise AssembleException(f"no dashboard registered for {name}")
        urls.append(f"/{key}/{load_yaml(generated)['views'][0]['path']}")
    return urls[0], urls[1]


def package_sensors(packages: Path) -> list[str]:
    """Return the entity IDs of the template sensors of the generated package.

    packages: the packages folder of the configuration tree
    """
    path = packages / PACKAGE_FILE
    if not path.is_file():
        raise AssembleException(f"missing generated package: {path}")
    sensors = [
        sensor["default_entity_id"]
        for block in load_yaml(path).get("template", [])
        for sensor in block.get("sensor", [])
        if "default_entity_id" in sensor
    ]
    if not sensors:
        raise AssembleException(f"no template sensor with a default_entity_id in {path}")
    return sensors


def generated_safety(config: dict) -> dict:
    """Return the plan of the generated safety sensors: what to drive and what each sensor must say.

    The house sensor reads the three groups. Per room, the alarm rows (smoke, leak) and the contact rows
    carry the summary text the generator writes for them, and the armed motion sensors raise the
    alarm while the alarm panel is armed away.

    config: a validated config
    """
    registry = config["registry"]
    pill = registry["pill"]
    groups = safety_groups(config)
    members = {key: groups[pill[key].split(".", 1)[1]]["entities"] for key in GROUP_NAMES}
    rooms = []
    for room in config["rooms"]:
        alarms = [
            {"entity": row["entity"], "text": row.get("alert", ALERT_TEXTS[row["kind"]])}
            for kind in ALERT_TEXTS
            for row in room["status"]
            if row["kind"] == kind
        ]
        contacts = [
            {"entity": row["entity"], "text": row.get("alert", f"{registry['doors'][row['entity']]['name']} open")}
            for row in room["status"]
            if row["kind"] == "contact"
        ]
        rooms.append(
            {
                "id": room["id"],
                "entity": room["safety"],
                "alarms": alarms,
                "contacts": contacts,
                "motion": room.get("armed_motion", []),
            }
        )
    return {
        **safety_entities(config),
        "alarm": pill["alarm"],
        "motion_text": MOTION_TEXT,
        "clear_text": CLEAR_TEXT,
        "house": {"entity": config["house"]["safety"], "groups": {key: pill[key] for key in GROUP_NAMES}},
        "members": members,
        "rooms": rooms,
    }


def unavailable_probe(packages: Path, ignored: list[str]) -> str:
    """Return the generated unavailable devices template with a zero grace time.

    packages: the packages folder of the configuration tree
    ignored: the ignored entity IDs of the config
    """
    variables = {}
    for block in load_yaml(packages / PACKAGE_FILE)["template"]:
        variables.update(block.get("variables", {}))
    if "unavailable" not in variables:
        raise AssembleException("the generated package has no unavailable devices template")
    if not ignored:
        raise AssembleException("the CI probe needs at least one ignore.entities in the config")
    template, replaced = re.subn(
        r"set grace_minutes = \d+",
        "set grace_minutes = 0",
        variables["unavailable"],
        count=1,
    )
    if not replaced:
        raise AssembleException("the unavailable devices template has no grace_minutes setting")
    return f"{{% set ignored = {json.dumps(ignored)} %}}{template}"


def assemble(repo: Path, data: Path, ci: Path, info: Path, site: str) -> dict:
    """Write the CI config folder under ci and plan.json under info; return the plan.

    repo: the repository root
    data: the folder the lifecycle steps filled
    ci: the new Home Assistant config folder
    info: the folder for plan.json
    site: the site name
    """
    config = load_config(repo / "sites" / site / "dashboard" / "config.yaml")
    fixture = load_yaml(HERE / "fixtures" / "attributes.yaml")
    quiet = load_yaml(HERE / "fixtures" / "quiet.yaml")
    generated = data / "dashboard_generated"
    modules_file = generated / "modules" / "extra_module_url" / "modules.yaml"
    overview = generated / DASHBOARD_FILE
    for path in (
        modules_file,
        overview,
        data / "packages" / PACKAGE_FILE,
        data / SYNC_AUTOMATION,
    ):
        if not path.is_file():
            raise AssembleException(f"missing generated file: {path}")

    shutil.rmtree(ci, ignore_errors=True)
    ci.mkdir(parents=True)
    template = Template((HERE / "configuration.yaml").read_text(encoding="utf-8"))
    (ci / "configuration.yaml").write_text(template.substitute(weather_entity=config["weather"]), encoding="utf-8")

    # the same includes as production: the generated folder as a whole, the real lovelace and packages folders
    shutil.copytree(generated, ci / "dashboard_generated")
    shutil.copytree(data / "packages", ci / "packages")
    # the real automations and blueprints, with the folders the sync actions use; the secrets come from .ci/secrets.yaml
    shutil.copytree(data / "automation", ci / "automation")
    shutil.copytree(data / "blueprints", ci / "blueprints")
    for name in ("shell_command", "rest_command"):
        shutil.copytree(data / name, ci / name)
    # helpers the real automations read, such as the sync result of the watchdog
    if (data / "input_datetime").is_dir():
        shutil.copytree(data / "input_datetime", ci / "input_datetime")
    shutil.copy(data / "secrets.yaml", ci / "secrets.yaml")
    if (data / "custom_components").is_dir():
        (ci / "custom_components").symlink_to(data / "custom_components")
    shutil.copytree(data / "lovelace", ci / "lovelace")
    url, tech_url = dashboard_urls(ci / "lovelace", overview, generated / TECH_HUB_FILE)
    if (data / "www").is_dir():
        (ci / "www").symlink_to(data / "www")

    generated_themes = {}
    for file in sorted((generated / "themes").glob("*.yaml")):
        generated_themes.update(load_yaml(file))
    # a section theme only needs to exist; the base and the page theme are the ones a profile selects
    generated_themes = {name: generated_themes[name] for name in (BASE_NAME, PAGE_NAME)}
    safety = generated_safety(config)
    real = safety["sensors"] + safety["groups"]
    first, second = build_states(config, fixture, real)
    first += registry_states(config["registry"], datetime.now(UTC), quiet, real)
    plan = {
        "weather": config["weather"],
        "states": first,
        "second_pass": second,
        "themes": theme_variables(generated_themes),
        "modules": yaml.safe_load(modules_file.read_text(encoding="utf-8")),
        "elements": fixture["elements"],
        "package_sensors": package_sensors(ci / "packages"),
        "generated_safety": safety,
        "list_sensors": list_sensor_fixtures(config, fixture),
        "ignored_entities": config["ignore"]["entities"],
        "unavailable_probe": unavailable_probe(ci / "packages", config["ignore"]["entities"]),
        "page_theme": PAGE_NAME,
        "tech_url": tech_url,
        "source_url": config["dashboard"]["source_url"],
        "rooms": [{"id": r["id"], "name": r["name"]} for r in config["rooms"]],
        "views": [{"id": v["path"], "name": v["title"]} for v in load_yaml(overview)["views"][1:]],
        "url": url,
    }
    info.mkdir(parents=True, exist_ok=True)
    (info / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    return plan


def main(argv: list[str] | None = None) -> int:
    """Run the assembly and return the exit code (0 ok, 1 error).

    argv: arguments, defaults to sys.argv
    """
    parser = argparse.ArgumentParser(prog="assemble")
    parser.add_argument("--repo", type=Path, default=REPO_ROOT)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--ci", type=Path, required=True)
    parser.add_argument("--info", type=Path, required=True)
    parser.add_argument("--site", default="vie")
    args = parser.parse_args(argv)
    try:
        plan = assemble(args.repo, args.data, args.ci, args.info, args.site)
    except (AssembleException, SchemaException) as ex:
        print(f"[assemble] ERROR: {ex}", file=sys.stderr)
        return 1
    print(f"[assemble] {len(plan['states'])} states, {len(plan['themes'])} themes, url {plan['url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
