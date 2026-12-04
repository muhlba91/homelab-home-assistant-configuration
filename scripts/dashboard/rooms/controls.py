"""The cards of lights, shutters and devices: light, shutter, switch, media system and washing machine."""

import json

from dashboard.boot import field, view_field
from dashboard.cards import (
    CARD_BG,
    TILE_GRID,
    button_card,
    tile_grid,
    tile_styles,
    width_styles,
)
from dashboard.rooms.common import (
    ACTIVE_TINT,
    background,
    mini,
    page_prefix,
    power_button,
    well,
    without_background,
)


def light_card(room: dict, index: int, half: bool = False) -> dict:
    """Return the card of one light, washed amber while it is on.

    room: a room of the config
    index: the light's position in the room
    half: the phone copy, two lights per row
    """
    lights = room["lights"]
    item = lights[index]
    entity = item["entity"]
    on = f"S({json.dumps(entity)}) === 'on'"
    well_size, glyph = (48, 26) if half else (56, 30)
    single = len(lights) == 1
    hint = f" + ' · {item['hint']}'" if item.get("hint") else ""
    value = f"return {on} ? 'On' : 'Off';" if single else f"return 'Light · ' + ({on} ? 'On' : 'Off'){hint};"
    icon = f"{on} ? 'mdi:lightbulb-on' : 'mdi:lightbulb-outline'"
    styles = tile_styles()
    grid = tile_grid()
    card = [{"padding": "12px 16px"}, {"height": "96px"}]
    if half:
        styles["name"] += [
            {"font-size": "14px"},
            {"white-space": "normal"},
            {"line-height": "1.15"},
            {"min-width": "0"},
            {"overflow": "hidden"},
            {"display": "-webkit-box"},
            {"-webkit-line-clamp": "2"},
            {"-webkit-box-orient": "vertical"},
        ]
        styles["val"] += [
            {"font-size": "12px"},
            {"min-width": "0"},
            {"overflow": "hidden"},
            {"text-overflow": "ellipsis"},
            {"white-space": "nowrap"},
        ]
        grid = tile_grid("12px")
        card = [{"padding": "12px 12px"}, {"height": "96px"}]
    result = button_card(
        {
            "well": well(icon, "amber", well_size, glyph, on, f"{on} ? null : '--off'"),
            "name": f"return {json.dumps('Light' if single else item['name'])};",
            "val": value,
        },
        grid,
        card_styles=without_background(CARD_BG) + card + [background(on, "amber")],
        field_styles=styles,
        tap={"action": "toggle"},
        entity=entity,
    )
    result["hold_action"] = {"action": "more-info"}
    return result


def shutter_card(room: dict, index: int, group: list[int]) -> dict:
    """Return the card of one shutter with up, stop and down buttons.

    room: a room of the config
    index: the shutter's position in the room
    group: positions of the shutter cards in the same row, which share one text form
    """
    shutters = room["shutters"]
    item = shutters[index]
    entity = item["entity"]
    single = len(shutters) == 1 and not item.get("named")
    names = ", ".join(f"P.shutters[{k}].entity" for k in group)
    prefer = "false" if single else "true"
    value = f"return P.shutterLine({json.dumps(entity)}, [{names}], {prefer});"
    closed = f"S({json.dumps(entity)}) === 'closed'"
    styles = tile_styles()
    styles["well"] = [{"justify-self": "start"}, {"margin-right": "6px"}]
    styles["name"] += [
        {"white-space": "normal"},
        {"line-height": "1.15"},
        {"min-width": "0"},
        {"overflow-wrap": "anywhere"},
    ]
    styles["val"] += [
        {"min-width": "0"},
        {"overflow": "hidden"},
        {"text-overflow": "ellipsis"},
        {"white-space": "nowrap"},
    ]
    for key in ("c1", "c2", "c3"):
        styles[key] = [{"justify-self": "end"}, {"align-self": "center"}]
    return button_card(
        {
            "well": f"return well({closed} ? 'mdi:window-shutter' : 'mdi:window-shutter-open', '--blue-color', 56, 30);",
            "name": f"return {json.dumps('Shutter' if single else item['name'])};",
            "val": page_prefix(room) + value,
            "c1": mini("mdi:arrow-up", "cover.open_cover", [entity], 40, 14, 20),
            "c2": mini("mdi:stop", "cover.stop_cover", [entity], 40, 14, 20),
            "c3": mini("mdi:arrow-down", "cover.close_cover", [entity], 40, 14, 20),
        },
        [
            {"grid-template-areas": '"well name c1 c2 c3" "well val c1 c2 c3"'},
            {"grid-template-columns": "auto 1fr 40px 40px 40px"},
            {"grid-template-rows": "auto auto"},
            {"align-content": "center"},
            {"column-gap": "6px"},
        ],
        card_styles=CARD_BG + [{"padding": "12px 16px"}, {"height": "96px"}],
        field_styles=styles,
        tap={"action": "more-info"},
        entity=entity,
    )


def toggle_card(room: dict, device: dict) -> dict:
    """Return the card of a switch device, washed while it is on (the presence simulation).

    room: a room of the config
    device: the toggle device
    """
    entity = device["entity"]
    on = f"S({json.dumps(entity)}) === 'on'"
    tap: dict = {"action": "toggle"}
    if device.get("confirm_on"):
        tap["confirmation"] = field(
            f"return entity && entity.state === 'on' ? false : {{text: {json.dumps(device['confirm_on'])}}};"
        )
    result = button_card(
        {
            "well": well(f"{json.dumps(device['icon'])}", device["color"], 56, 30, on),
            "name": f"return {json.dumps(device['name'])};",
            "val": f"return {on} ? 'On' : 'Off';",
        },
        TILE_GRID,
        card_styles=without_background(CARD_BG)
        + [
            {"padding": "12px 16px"},
            {"height": "96px"},
            background(on, device["color"]),
        ],
        field_styles=tile_styles(),
        tap=tap,
        entity=entity,
    )
    result["hold_action"] = {"action": "more-info"}
    return result


def media_card(room: dict, device: dict) -> dict:
    """Return the media system card: state, volume, power button and a volume slider while the receiver is on.

    room: a room of the config
    device: the media device
    """
    entity, receiver, script = (
        device["entity"],
        device["receiver"],
        device["off_script"],
    )
    on = f"S({json.dumps(entity)}) === 'on'"
    awake = f"!['off','unavailable','unknown'].includes(S({json.dumps(receiver)}))"
    value = page_prefix(room) + (
        f"return P.mediaLine({json.dumps(entity)}, {json.dumps(receiver)}, {json.dumps(script)});"
    )
    styles = tile_styles()
    styles["well"] = [{"justify-self": "start"}, {"margin-right": "8px"}]
    styles["c1"] = [{"justify-self": "end"}, {"align-self": "center"}]
    styles["vol"] = [
        {"width": "100%"},
        {"padding-top": "6px"},
        {"--ha-card-background": "transparent"},
        {"--card-background-color": "transparent"},
        {"--ha-card-box-shadow": "none"},
        {"display": view_field(f"return {awake} ? 'block' : 'none';")},
    ]
    volume = {
        "card": {
            "type": "tile",
            "entity": receiver,
            "name": "Volume",
            "icon": "mdi:volume-high",
            "hide_state": True,
            "vertical": False,
            "features": [{"type": "media-player-volume-slider"}],
            "features_position": "inline",
        }
    }
    return button_card(
        {
            "well": well(json.dumps(device["icon"]), device["color"], 56, 30, on),
            "name": f"return {json.dumps(device['name'])};",
            "val": value,
            "c1": power_button(entity),
            "vol": volume,
        },
        [
            {"grid-template-areas": '"well name c1" "well val c1" "vol vol vol"'},
            {"grid-template-columns": "auto 1fr 40px"},
            {"grid-template-rows": "auto auto 1fr"},
            {"align-content": "start"},
            {"column-gap": "8px"},
        ],
        card_styles=without_background(CARD_BG)
        + [
            {"padding": "12px 16px"},
            {"height": view_field(f"return {awake} ? '168px' : '96px';")},
            background(on, device["color"]),
        ],
        field_styles=styles,
        tap={"action": "more-info"},
        entity=entity,
    )


def washer_card(room: dict, device: dict) -> dict:
    """Return the washing machine card with the cycle chips: beside the name, or below it under 700 px.

    The cycle data stays visible while it runs, more detail on tap.

    room: a room of the config
    device: the washer device
    """
    color = device["color"]
    prefix = page_prefix(room) + "const w = P.washer(); "
    styles = tile_styles()
    styles["name"] += [{"white-space": "nowrap"}]
    styles["val"] += [{"white-space": "nowrap"}]
    styles["chips"] = [
        {"justify-self": "var(--o-chips-x)"},
        {"align-self": "var(--o-chips-y)"},
        {"max-width": "100%"},
        {"padding": "var(--o-chips-pad)"},
    ]
    fields = {
        "well": prefix
        + (
            f"return well({json.dumps(device['icon'])}, w.werr ? '--orange-color' : '--{color}-color', 56, 30, w.werr || w.wrun);"
        ),
        "name": f"return {json.dumps(device['name'])};",
        "val": prefix + "return w.werr ? w.line : w.st;",
        "chips": prefix + "return P.washerChips(w, 'var(--o-chips-justify);margin-top:var(--o-chips-top)');",
    }
    grid = [
        {"grid-template-areas": "var(--o-areas)"},
        {"grid-template-columns": "var(--o-columns)"},
        {"grid-template-rows": "var(--o-rows)"},
        {"align-content": "center"},
        {"column-gap": "16px"},
    ]
    wash = view_field(
        prefix
        + f"return w.werr ? 'color-mix(in srgb, var(--orange-color) {ACTIVE_TINT}%, var(--card-item-background))' : (w.wrun ? 'color-mix(in srgb, var(--{color}-color) {ACTIVE_TINT}%, var(--card-item-background))' : 'var(--card-item-background)');"
    )
    result = button_card(
        fields,
        grid,
        card_styles=without_background(CARD_BG)
        + [{"padding": "12px 16px"}, {"min-height": "96px"}, {"height": "var(--o-height)"}, {"background": wash}],
        field_styles=styles,
        tap={"action": "more-info"},
        entity=device["entity"],
    )
    result["extra_styles"] = width_styles(
        {
            "o-areas": ('"well name chips" "well val chips"', '"well name" "well val" "chips chips"'),
            "o-columns": ("auto auto minmax(0, 1fr)", "auto minmax(0, 1fr)"),
            "o-rows": ("auto auto", "auto auto auto"),
            "o-chips-x": ("end", "stretch"),
            "o-chips-y": ("center", "start"),
            "o-chips-pad": ("0 0 0 16px", "0"),
            "o-chips-top": ("0", "10px"),
            "o-chips-justify": ("flex-end", "flex-start"),
            "o-height": ("96px", "auto"),
        }
    )
    return result
