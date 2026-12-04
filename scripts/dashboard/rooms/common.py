"""Helpers the room cards share: the JavaScript prefix, washes, wells and the small buttons."""

import json

from dashboard.boot import field, view_field
from dashboard.cards import (
    NO_ACTION,
)

ACTIVE_TINT = 14
ROW_HEIGHT = 56


def page_prefix(room: dict) -> str:
    """Return the JavaScript that opens the helpers of a room page.

    room: a room of the config
    """
    return f"const P = page({json.dumps(room['id'])}); const rc = P.rc; "


def tint(color: str) -> str:
    """Return the JavaScript color of a card washed with a color token, or the warning wash for orange.

    color: the color name
    """
    if color == "orange":
        return "'color-mix(in srgb, var(--warn-tint-hue) var(--warn-tint-pct), var(--card-item-background))'"
    return f"'color-mix(in srgb, var(--{color}-color) {ACTIVE_TINT}%, var(--card-item-background))'"


def background(condition: str, color: str, alert: tuple[str, str] | None = None) -> dict:
    """Return the card background style: neutral, or washed while the condition holds.

    condition: a JavaScript expression
    color: the color name of the wash
    alert: an optional (condition, color) checked first, such as an error
    """
    first = f"{alert[0]} ? {tint(alert[1])} : " if alert else ""
    return {"background": view_field(f"return {first}({condition}) ? {tint(color)} : 'var(--card-item-background)';")}


def well(
    icon: str,
    color: str,
    size: int,
    glyph: int,
    condition: str,
    alt_color: str | None = None,
) -> str:
    """Return the JavaScript of an icon well that gets the stronger wash while the condition holds (ui.js well).

    icon: a JavaScript expression for the icon
    color: the color name
    size: well size in pixels
    glyph: icon size in pixels
    condition: a JavaScript expression
    alt_color: an optional JavaScript expression for another color token while inactive
    """
    token = f"(({alt_color}) || '--{color}-color')" if alt_color else f"'--{color}-color'"
    return f"return well({icon}, {token}, {size}, {glyph}, {condition});"


def without_background(styles: list[dict]) -> list[dict]:
    """Return the card styles without a background rule.

    styles: a list of single-rule mappings
    """
    return [rule for rule in styles if "background" not in rule]


def mini(
    icon: str,
    service: str,
    entities: list[str],
    size: int = 44,
    radius: int = 15,
    glyph: int = 22,
) -> dict:
    """Return a nested small button that calls a service on entities.

    icon: the mdi icon
    service: the service name
    entities: the target entity IDs
    size: button size in pixels
    radius: corner radius in pixels
    glyph: icon size in pixels
    """
    return {
        "card": {
            "type": "custom:button-card",
            "icon": icon,
            "show_name": False,
            "show_state": False,
            "tap_action": {
                "action": "perform-action",
                "perform_action": service,
                "target": {"entity_id": entities},
            },
            "hold_action": NO_ACTION,
            "styles": {
                "card": [
                    {
                        "background": "color-mix(in srgb, var(--primary-text-color) var(--ctrl-fill-pct), var(--card-item-background))"
                    },
                    {"box-shadow": "var(--chip-shadow), inset 0 0 0 1px var(--ctrl-ring)"},
                    {"border-radius": f"{radius}px"},
                    {"width": f"{size}px"},
                    {"height": f"{size}px"},
                    {"padding": "0"},
                ],
                "icon": [
                    {"width": f"{glyph}px"},
                    {"color": "var(--primary-text-color)"},
                ],
            },
        }
    }


def power_button(entity: str, size: int = 40) -> dict:
    """Return a nested power button that toggles an entity and turns amber while it is on.

    entity: the entity ID
    size: button size in pixels
    """
    on = "entity && entity.state === 'on'"
    return {
        "card": {
            "type": "custom:button-card",
            "entity": entity,
            "icon": "mdi:power",
            "show_name": False,
            "show_state": False,
            "tap_action": {"action": "toggle"},
            "hold_action": NO_ACTION,
            "styles": {
                "card": [
                    {
                        "background": field(
                            f"return {on} ? 'color-mix(in srgb, var(--amber-color) 40%, var(--card-item-background))' : 'color-mix(in srgb, var(--primary-text-color) calc(8% + var(--ctrl-fill-pct)), var(--card-item-background))';"
                        )
                    },
                    {"box-shadow": field(f"return {on} ? 'none' : 'inset 0 0 0 1px var(--ctrl-ring)';")},
                    {"border-radius": "14px"},
                    {"width": f"{size}px"},
                    {"height": f"{size}px"},
                    {"padding": "0"},
                ],
                "icon": [
                    {"width": "20px"},
                    {"color": field(f"return {on} ? 'var(--amber-text)' : 'var(--secondary-text-color)';")},
                ],
            },
        }
    }
