"""Backend tests of the gate: sync automations, package and list sensors, modules, blueprints and safety."""

import re
import time
from datetime import UTC, datetime, timedelta

import pytest
import yaml

from gate.common import PLAN, REPO, api, post_state, request, state_of, wait_for_state


class TagLoader(yaml.SafeLoader):
    """Safe YAML loader that reads Home Assistant tags such as !secret as plain values."""


TagLoader.add_multi_constructor("!", lambda loader, suffix, node: None)


def slug(alias: str) -> str:
    """Return the entity ID of the automation with the alias.

    alias: the alias of the automation
    """
    return "automation." + re.sub(r"[^a-z0-9]+", "_", alias.lower()).strip("_")


def blueprint_automations() -> list[tuple[str, str]]:
    """Return the entity ID and the blueprint path of every automation that uses a blueprint."""
    found = []
    pattern = (
        "sites/vie/configuration/automation/**/*.yaml",
        "common/configuration/automation/**/*.yaml",
    )
    for files in pattern:
        for path in sorted(REPO.glob(files)):
            items = yaml.load(path.read_text(encoding="utf-8"), TagLoader) or []
            for item in items:
                if "use_blueprint" in item:
                    found.append((slug(item["alias"]), item["use_blueprint"]["path"]))
    return found


BLUEPRINTS = blueprint_automations()
SYNC_FILE = REPO / "common" / "configuration" / "automation" / "system" / "sync_configuration.yaml"
SYNC_RESULT = "input_datetime.sync_last_result"
SAFETY = PLAN["generated_safety"]


def sync_automation(word: str) -> dict | None:
    """Return the automation of the sync file whose alias ends in the word, None without one.

    word: the last word of the alias, such as Start or Watchdog
    """
    items = yaml.load(SYNC_FILE.read_text(encoding="utf-8"), TagLoader) or []
    return next((i for i in items if i.get("alias", "").endswith(f"Configuration {word}")), None)


def loaded(token: str, entity: str) -> str:
    """Return the state of an automation, missing when it does not exist.

    token: the access token
    entity: the entity ID
    """
    return (state_of(token, entity) or {}).get("state", "missing")


def test_sync_shell_commands(token: str) -> None:
    """The shell commands that the sync automations call exist as services.

    token: the access token
    """
    commands = set(re.findall(r"\bshell_command\.[a-z0-9_]+", SYNC_FILE.read_text(encoding="utf-8")))
    assert commands, "the sync automations call shell commands"
    services = {f"{entry['domain']}.{name}" for entry in api(token, "/api/services") for name in entry["services"]}
    assert commands <= services, f"missing services: {sorted(commands - services)}"


@pytest.mark.parametrize("word", ["Start", "Watchdog"])
def test_sync_automation_loaded(token: str, word: str) -> None:
    """The sync start and watchdog automations exist in the repository and are loaded.

    token: the access token
    word: the last word of the alias
    """
    item = sync_automation(word)
    assert item is not None, f"the sync {word.lower()} automation exists in the repository"
    assert loaded(token, slug(item["alias"])) not in ("missing", "unavailable")


@pytest.mark.parametrize("entity", PLAN["package_sensors"])
def test_package_sensor(token: str, entity: str) -> None:
    """A template sensor of the generated package exists with a numeric state.

    token: the access token
    entity: the entity ID
    """

    def settle() -> dict | None:
        # the first value arrives after the start trigger fires, which can take a while on a slow runner
        sensor = None
        for _ in range(40):
            sensor = state_of(token, entity)
            if sensor is not None and re.fullmatch(r"\d+", sensor["state"]):
                break
            time.sleep(0.5)
        return sensor

    sensor = settle()
    if sensor is None or not re.fullmatch(r"\d+", sensor["state"]):
        # the generated package is part of the config: its sensors exist after the start trigger, or after a template reload
        api(token, "/api/services/template/reload", "POST", {})
        sensor = settle()
    assert sensor is not None, "missing"
    assert re.fullmatch(r"\d+", sensor["state"]), sensor["state"]


def test_list_sensors(token: str) -> None:
    """The list sensors list a seeded update and outage and skip what the ignore rules match.

    token: the access token
    """
    seeded = PLAN["list_sensors"]
    ignored = PLAN["ignored_entities"][0]
    items = [*seeded.values(), {"entity_id": ignored, "state": "unavailable", "attributes": {}}]
    try:
        for item in items:
            post_state(token, item)
        api(token, "/api/services/template/reload", "POST", {})
        updates = wait_for_state(token, "sensor.dashboard_updates", lambda found: found["state"] == "1", 20)
        updates = updates or {"state": "missing", "attributes": {}}
        pending = (updates["attributes"].get("updates") or [{}])[0].get("latest")
        assert updates["state"] == "1", "sensor.dashboard_updates lists the pending update"
        assert pending == seeded["update"]["attributes"]["latest_version"]
        unavailable = state_of(token, "sensor.dashboard_unavailable_devices") or {"state": "missing"}
        assert unavailable["state"] == "0", "sensor.dashboard_unavailable_devices keeps a fresh outage inside the grace"

        def named(entity: str) -> str:
            return entity.split(".")[1].replace("_", " ")

        # the same template with a zero grace time lists the outage and skips the ignored entity
        probe = request("/api/template", token, "POST", {"template": PLAN["unavailable_probe"]})
        assert named(seeded["outage"]["entity_id"]) in probe, "zero grace lists the outage"
        assert named(ignored) not in probe, "zero grace skips the ignored entity"
        # the ignore patterns skip a multisensor entity and a restored leftover, a live one stays listed
        assert named(seeded["by_pattern"]["entity_id"]) not in probe
        assert named(seeded["by_restored"]["entity_id"]) not in probe
        assert named(seeded["restored_live"]["entity_id"]) in probe
    finally:
        # remove the seeded states, so the browser sees the quiet house again
        for item in items:
            try:
                request(f"/api/states/{item['entity_id']}", token, "DELETE")
            except RuntimeError:
                pass


@pytest.mark.parametrize("module", PLAN["modules"])
def test_module_served(module: str) -> None:
    """A module of the generated list is served; request raises with the HTTP status otherwise.

    module: the module URL
    """
    request(module)


@pytest.mark.parametrize(("entity", "blueprint"), BLUEPRINTS, ids=[entity for entity, _ in BLUEPRINTS])
def test_blueprint_automation_loaded(token: str, entity: str, blueprint: str) -> None:
    """An automation that uses a blueprint is loaded and available.

    token: the access token
    entity: the entity ID
    blueprint: the blueprint path
    """
    assert loaded(token, entity) not in ("missing", "unavailable"), f"{entity} with blueprint {blueprint}"


def test_watchdog(token: str) -> None:
    """The watchdog condition is true for a result from yesterday and false for one after tonight's start.

    token: the access token
    """
    watchdog = sync_automation("Watchdog")
    assert watchdog is not None, "the sync watchdog automation exists in the repository"
    template = watchdog["conditions"][0]["value_template"]
    start = re.search(r"today_at\('(\d\d):(\d\d):(\d\d)'\)", template)
    assert start is not None, "the watchdog condition compares with today_at('HH:MM:SS')"
    now = datetime.now(UTC)
    yesterday = (now - timedelta(days=1)).replace(hour=12, minute=0, second=0, microsecond=0)
    # right after midnight now is before tonight's start, so the result moves past it; CI runs in UTC
    hour, minute, second = (int(part) for part in start.groups())
    after = now.replace(hour=hour, minute=minute, second=second, microsecond=0) + timedelta(minutes=1)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    # the helper starts at midnight of today, which counts as no result yet
    for moment, expected in ((midnight, "True"), (yesterday, "True"), (max(now, after), "False")):
        stamp = moment.strftime("%Y-%m-%d %H:%M:%S")
        api(token, "/api/services/input_datetime/set_datetime", "POST", {"entity_id": SYNC_RESULT, "datetime": stamp})
        answer = request("/api/template", token, "POST", {"template": template}).strip()
        assert answer == expected, f"the watchdog condition at sync result {stamp}"


def wait_for_summary(token: str, entity: str, state: str, summary: str | None = None) -> dict | None:
    """Wait until an entity has a state and, if given, a summary attribute; return its state object.

    token: the access token
    entity: the entity ID
    state: the wanted state
    summary: the wanted summary attribute, or None to accept any
    """
    return wait_for_state(
        token,
        entity,
        lambda found: found["state"] == state and (summary is None or found["attributes"].get("summary") == summary),
    )


@pytest.mark.parametrize("kind", ["smoke", "leak"])
def test_house_safety(token: str, drive, kind: str) -> None:
    """The group holds the registry sensors; an event of its first member reaches the house sensor, which clears again.

    token: the access token
    drive: sets a state and puts the plan state back after the test
    kind: smoke or leak
    """
    house = SAFETY["house"]["entity"]
    group = SAFETY["house"]["groups"][kind]
    members = (state_of(token, group) or {"attributes": {}})["attributes"].get("entity_id", [])
    assert members == SAFETY["members"][kind], f"group {group} holds the registry {kind} sensors"
    if not members:
        pytest.skip(f"no {kind} sensors")
    drive(members[0], "on")
    sensor = wait_for_summary(token, house, "on")
    assert sensor is not None, f"{house} turns on when {members[0]} is on"
    summary = sensor["attributes"].get("summary", "")
    assert summary not in ("", SAFETY["clear_text"]), f"{house} summary names the {kind} alarm"
    drive(members[0], "off")
    assert wait_for_summary(token, house, "off", SAFETY["clear_text"]) is not None, f"{house} reads All clear again"


@pytest.mark.parametrize("room", SAFETY["rooms"], ids=[room["entity"] for room in SAFETY["rooms"]])
def test_room_safety(token: str, drive, room: dict) -> None:
    """A room sensor follows its alarm, contact and motion rows.

    A smoke or leak row turns the sensor on with its text; an open contact names itself and keeps the
    sensor off; a motion sensor alarms only while the alarm panel is armed away.

    token: the access token
    drive: sets a state and puts the plan state back after the test
    room: a room of the plan
    """
    entity = room["entity"]
    clear = SAFETY["clear_text"]
    for row in room["alarms"]:
        drive(row["entity"], "on")
        assert wait_for_summary(token, entity, "on", row["text"]) is not None, f"on with {row['text']!r}"
        drive(row["entity"], "off")
        assert wait_for_summary(token, entity, "off", clear) is not None, f"{clear} after {row['entity']}"
    for row in room["contacts"]:
        drive(row["entity"], "on")
        assert wait_for_summary(token, entity, "off", row["text"]) is not None, f"off naming {row['text']!r}"
        drive(row["entity"], "off")
        assert wait_for_summary(token, entity, "off", clear) is not None, f"{clear} after {row['entity']}"
    for motion in room["motion"]:
        drive(motion, "on")
        panel = (state_of(token, SAFETY["alarm"]) or {"state": "disarmed"})["state"]
        drive(SAFETY["alarm"], "armed_away")
        sensor = wait_for_summary(token, entity, "on", SAFETY["motion_text"])
        assert sensor is not None, f"on with {SAFETY['motion_text']!r} for {motion} while armed away"
        drive(SAFETY["alarm"], panel)
        drive(motion, "off")
        assert wait_for_summary(token, entity, "off", clear) is not None, f"{clear} after {motion}"
