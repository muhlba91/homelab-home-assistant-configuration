"""The boot template: registry, version check and the config every JavaScript field reads."""

import json
import re
from pathlib import Path

from dashboard.backend import (
    CLEAR_TEXT,
    MISSING_SENSOR_ID,
    UNAVAILABLE_SENSOR_ID,
    UPDATES_SENSOR_ID,
)

JS_DIR = Path(__file__).resolve().parent / "js"
WORDS_FILE = JS_DIR / "words.json"
# the embedded sources in embedding order (the registry first, the boot function last) and the factory each one defines
FACTORIES = {
    JS_DIR / "registry.js": "createRegistry",
    JS_DIR / "ui.js": "createUi",
    JS_DIR / "room.js": "createRoomPage",
    JS_DIR / "energy.js": "createEnergy",
    JS_DIR / "attention.js": "createAttention",
    JS_DIR / "tech.js": "createTech",
}
BOOT_FILE = JS_DIR / "boot.js"
SOURCES = (*FACTORIES, BOOT_FILE)
BOOT_TEMPLATE = "origami_boot"
TEMPLATE_END = "]]]"
# the helpers window.Origami.view returns (js/boot.js build); a field takes the ones it names
VIEW_NAMES = (
    "S A N ok fmt well row room pill TONE DOT narrow eyebrow bandSmall bandHead issStatus issHeadline issActive "
    "issBatteries issues ui page energy attention tech"
).split()


class BootException(Exception):
    """Raised when a JavaScript source cannot be embedded in a template."""


def registry_config(config: dict) -> dict:
    """Return the config object registry.js reads, built from the dashboard config and the wording.

    The words carry all_clear, the summary the backend sensors report when nothing is wrong.

    config: an expanded config, whose registry carries the derived entries
    """
    thresholds = config["thresholds"]
    return {
        "low": thresholds["battery_low_percent"],
        "due_s": thresholds["maintenance_due_hours"] * 3600,
        "silent_h": thresholds["safety_silent_hours"],
        "attn": config["dashboard"]["attention_path"],
        "comfort": thresholds["comfort"],
        "device_low": thresholds["device_low_percent"],
        "weather": config["weather"],
        "house": config["house"],
        "outdoor": config["outdoor"],
        "rooms": config["rooms"],
        "energy": config["energy"],
        "tech": config["tech"],
        "backend": {
            "unavailable": f"sensor.{UNAVAILABLE_SENSOR_ID}",
            "updates": f"sensor.{UPDATES_SENSOR_ID}",
            "missing": f"sensor.{MISSING_SENSOR_ID}",
        },
        "empty": config["dashboard"]["empty"],
        **config["registry"],
        "words": {**json.loads(WORDS_FILE.read_text(encoding="utf-8")), "all_clear": CLEAR_TEXT},
    }


def _source(path: Path) -> str:
    """Return a JavaScript source without trailing whitespace, so the YAML dump keeps a literal block.

    path: the source file
    """
    return "\n".join(line.rstrip() for line in path.read_text(encoding="utf-8").splitlines())


def boot_js(version: str, config: dict) -> str:
    """Return the JavaScript template of the boot variable.

    The registry, the UI helpers and the boot function are embedded verbatim, then the boot runs with the
    config JSON. The template ends at the first closing triple bracket, so a source or a
    config that makes a second one is refused.

    version: the build ID of the dashboard
    config: an expanded config
    """
    sources = [_source(path) for path in SOURCES]
    for path, text in zip(SOURCES, sources, strict=True):
        if TEMPLATE_END in text:
            raise BootException(f"{path.name} contains {TEMPLATE_END}, which would end the template")
    factories = ", ".join(FACTORIES.values())
    call = (
        f"return origamiBoot({json.dumps(version)}, {json.dumps(registry_config(config), ensure_ascii=False)}, "
        f"{{{factories}, hass, win: window}});"
    )
    text = "[[[\n" + "\n".join(sources) + "\n" + call + "\n]]]\n"
    if text.count(TEMPLATE_END) != 1:
        raise BootException(
            f"the boot template contains {TEMPLATE_END} before its end, the config may hold a nested list"
        )
    return text


def boot_template(version: str, config: dict) -> dict:
    """Return the button_card_templates of a dashboard: origami_boot, whose boot variable runs before every render.

    force_eval makes button-card evaluate the variable on each render of a card that uses the template, before
    its fields, so window.Origami exists when a field or a nested card of it reads it.

    version: the build ID of the dashboard
    config: an expanded config
    """
    return {BOOT_TEMPLATE: {"variables": {"boot": {"force_eval": True, "value": boot_js(version, config)}}}}


def field(body: str) -> str:
    """Return a JavaScript field template without trailing whitespace.

    A line that ends in a space would make the YAML dump quote the whole field.

    body: the JavaScript of the field, ending in a return
    """
    lines = [line.rstrip() for line in body.strip().splitlines()]
    if len(lines) == 1:
        return f"[[[ {lines[0]} ]]]"
    return "[[[ " + "\n".join(lines) + "\n]]]"


def view_field(body: str) -> str:
    """Return a JavaScript field that first takes the page config C and the view helpers it names from window.Origami.

    A name that the body has only in a string or as a key is taken too, which costs nothing.

    body: the JavaScript of the field, ending in a return
    """
    used = [name for name in VIEW_NAMES if re.search(rf"\b{name}\b", body)]
    prelude = "const C = window.Origami.config; " if re.search(r"\bC\b", body) else ""
    if used:
        prelude += f"const {{{', '.join(used)}}} = window.Origami.view(states, hass); "
    return field(prelude + body)
