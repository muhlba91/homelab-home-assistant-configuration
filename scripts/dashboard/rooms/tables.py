"""The tables of a room page: the Power table of the plugs and the Status table."""

import json

from dashboard.cards import (
    CARD_BG,
    button_card,
)
from dashboard.rooms.common import ROW_HEIGHT, page_prefix, power_button
from dashboard.rooms.devices import DEVICE_KINDS


def plug_row(room: dict, plug: dict, first: bool) -> dict:
    """Return one row of the Power table: name, watts, state and a power button.

    room: a room of the config
    plug: a plug of the room
    first: whether it is the first row (no top border)
    """
    entity = plug["entity"]
    main = f"return P.plugRow({json.dumps(entity)});"
    if plug["toggle"]:
        toggle = power_button(entity)
    else:
        toggle = '<ha-icon icon="mdi:lock-outline" style="--mdc-icon-size:18px;color:var(--secondary-text-color);opacity:.7;display:flex"></ha-icon>'
    fields = {
        "main": page_prefix(room) + main,
        "tg": toggle if isinstance(toggle, dict) else f"return `{toggle}`;",
    }
    return {"card": row_card(fields, entity, "1fr 40px", '"main tg"', first)}


def row_card(
    fields: dict,
    entity: str,
    columns: str,
    areas: str,
    first: bool,
) -> dict:
    """Return a table row card with transparent background and an optional top border.

    fields: the row fields
    entity: the entity a tap opens
    columns: the grid columns
    areas: the grid areas
    first: whether it is the first row
    """
    styles = {key: [{"justify-self": "center"}] for key in fields if key != "main"}
    styles["main"] = [{"width": "100%"}]
    return button_card(
        fields,
        [
            {"grid-template-areas": areas},
            {"grid-template-columns": columns},
            {"column-gap": "8px"},
            {"align-items": "center"},
        ],
        card_styles=[
            {"background": "transparent"},
            {"box-shadow": "none"},
            {"border": "none"},
            {"border-radius": "0"},
            {"padding": "0"},
            {"height": f"{ROW_HEIGHT}px"},
            {"overflow": "visible"},
        ]
        + ([] if first else [{"border-top": "1px solid var(--divider-color)"}]),
        field_styles=styles,
        tap={"action": "more-info"},
        entity=entity,
    )


def power_table(room: dict) -> dict:
    """Return the Power table of the metered plugs.

    room: a room with plugs
    """
    plugs = room["plugs"]
    fields = {f"r{i}": plug_row(room, p, i == 0) for i, p in enumerate(plugs)}
    card = button_card(
        fields,
        [
            {"grid-template-areas": " ".join(f'"r{i}"' for i in range(len(plugs)))},
            {"grid-template-columns": "1fr"},
            {"grid-template-rows": f"repeat({len(plugs)}, {ROW_HEIGHT + 1}px)"},
        ],
        card_styles=CARD_BG + [{"padding": "4px 20px"}],
        field_styles={key: [{"width": "100%"}] for key in fields},
        entity=plugs[0]["entity"],
    )
    card["grid_options"] = {"columns": "full"}
    return card


def _extra_row(room: dict, body: str, entity: str) -> dict:
    """Return a tappable value row of the Status table for a device.

    room: a room of the config
    body: the JavaScript body of the row
    entity: the entity a tap opens
    """
    return {"card": row_card({"main": page_prefix(room) + body}, entity, "1fr", '"main"', False)}


def status_table(room: dict) -> dict:
    """Return the Status table: the sensors of the room, its batteries, then tappable device rows.

    room: a room of the config
    """
    extra = []
    for device in room.get("devices", []):
        build = DEVICE_KINDS[device["kind"]].row
        if build:
            extra.append(build(device))
    fields: dict = {"t": page_prefix(room) + "return P.statusRows();"}
    areas = ['"t"']
    rows = ["auto"]
    styles = {"t": [{"width": "100%"}]}
    for index, (body, entity) in enumerate(extra):
        fields[f"x{index}"] = _extra_row(room, body, entity)
        areas.append(f'"x{index}"')
        rows.append(f"{ROW_HEIGHT + 1}px")
        styles[f"x{index}"] = [{"width": "100%"}]
    card = button_card(
        fields,
        [
            {"grid-template-areas": " ".join(areas)},
            {"grid-template-columns": "1fr"},
            {"grid-template-rows": " ".join(rows)},
        ],
        card_styles=CARD_BG + [{"padding": "4px 20px"}],
        field_styles=styles,
        entity=room["status"][0]["entity"],
    )
    card["grid_options"] = {"columns": "full"}
    return card
