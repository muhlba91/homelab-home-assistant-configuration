"""The Origami weather card of the Overview: the template, the temperature and the forecast strip."""

from pathlib import Path

import yaml

TEMPLATE_FILE = Path(__file__).resolve().parent / "diorama.yaml"
HOURLY_OFFSETS = (2, 5, 8, 11)
WEATHER_TOKEN_FIELDS = {
    "__DIORAMA__": "diorama",
    "__WEATHER__": "weather",
    "__SUN__": "sun",
    "__UPDATED__": "updated",
    "__STALE__": "stale",
}
STRIP_TEXT = "var(--primary-text-color)"
STRIP_QUIET = "var(--secondary-text-color)"


def _zero(entity: str, attribute: str) -> dict:
    """Return the condition that matches a temperature that rounds to a negative zero.

    entity: the weather entity
    attribute: temperature or templow
    """
    return {
        "condition": "numeric_state",
        "entity": entity,
        "attribute": attribute,
        "above": -0.5,
        "below": 0,
    }


def _slot(entity: str, offset: int) -> list[dict]:
    """Return the buttons of one hourly strip slot, one per negative-zero combination.

    A temperature whose rounding would print "-0" is shown as "0": the slot exists twice and
    a visibility condition picks the one that fits.

    entity: the weather entity
    offset: the forecast offset in hours
    """
    buttons = []
    for zero in (False, True):
        condition = {
            "condition": "numeric_state",
            "entity": entity,
            "forecast": "hourly",
            "forecast_offset": offset,
            "attribute": "temperature",
            "above": -0.5,
            "below": 0,
        }
        temperature = {
            "type": "text",
            "attribute": "temperature",
            "format": "°",
            "precision": 0,
            "size": "14px",
            "weight": "700",
            "color": STRIP_TEXT,
        }
        if zero:
            temperature = {
                "type": "text",
                "format": "°",
                "text": "0",
                "size": "14px",
                "weight": "700",
                "color": STRIP_TEXT,
            }
        buttons.append(
            {
                "entity": entity,
                "forecast": "hourly",
                "forecast_offset": offset,
                "elements": [
                    {
                        "type": "text",
                        "attribute": "datetime",
                        "format": "%H:%M",
                        "weight": "500",
                        "color": STRIP_QUIET,
                    },
                    {"type": "icon", "icon": "weather", "color": STRIP_TEXT},
                    temperature,
                ],
                "visibility": [condition if zero else {"condition": "not", "conditions": [condition]}],
            }
        )
    return buttons


def _strip(entity: str) -> dict:
    """Return the container with the next hours.

    entity: the weather entity
    """
    return {
        "name": "Next hours",
        "position": "custom",
        "position_anchor": "bottom-right",
        "padding": "16px 16px 16px 16px",
        "grouped": True,
        "background": True,
        "blurred_background": True,
        "background_blur": 16,
        "background_color": "color-mix(in srgb, var(--ha-card-background) 55%, transparent)",
        "border": "none",
        "shadow": False,
        "button_style": "vertical",
        "button_gap": "4px",
        "button_text_size": "12px",
        "button_icon_size": "22px",
        "buttons": [b for offset in HOURLY_OFFSETS for b in _slot(entity, offset)],
    }


def _temperature(entity: str) -> dict:
    """Return the container with the current temperature, with the negative-zero fix.

    entity: the weather entity
    """
    buttons = []
    for zero in (False, True):
        text = {
            "type": "text",
            "size": "40px",
            "weight": "700",
            "color": STRIP_TEXT,
        }
        if zero:
            text.update({"text": "0", "format": "°"})
        else:
            text.update({"attribute": "temperature", "precision": 0, "format": "°"})
        condition = _zero(entity, "temperature")
        buttons.append(
            {
                "entity": entity,
                "style": "vertical",
                "inner_gap": "6px",
                "padding": "0px 0px 0px 0px",
                "elements": [text, {"type": "text", "size": "12px", "weight": "500"}],
                "visibility": [condition if zero else {"condition": "not", "conditions": [condition]}],
            }
        )
    return {
        "position": "custom",
        "position_anchor": "top-right",
        "align": "end",
        "padding": "16px 20px 16px 20px",
        "buttons": buttons,
    }


def diorama_card(weather: str, sun: str, details: dict, diorama_url: str) -> dict:
    """Return the weather card.

    weather: the weather entity
    sun: the sun entity
    details: the weather_details section of the config
    diorama_url: the URL folder of the diorama images, without a trailing slash
    """
    values = {
        "diorama": diorama_url,
        "weather": weather,
        "sun": sun,
        "updated": details["updated"],
        "stale": details["stale"],
    }
    text = TEMPLATE_FILE.read_text(encoding="utf-8")
    for token, key in WEATHER_TOKEN_FIELDS.items():
        text = text.replace(token, values[key])
    card = yaml.safe_load(text)
    card["button_containers"] += [_temperature(weather), _strip(weather)]
    return card
