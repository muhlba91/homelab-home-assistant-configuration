"""The Overview view: greeting and pill, weather, details, House table, energy link and the rooms."""

import json

from dashboard.boot import boot_template
from dashboard.cards import (
    CARD_BG,
    NARROW,
    WIDE,
    button_card,
    footer,
    greeting_section,
    heading,
    table,
    tile,
)
from dashboard.diorama import diorama_card
from dashboard.themes import PAGE_NAME, section_theme_name

ROOM_WIDE_COLUMNS = 9
ROOM_NARROW_COLUMNS = 6
TEMPERATURE_COLOR = "color-mix(in srgb, var(--primary-text-color) 55%, var(--secondary-text-color))"
# the URL of the Home dashboard, the registration key "lovelace" in sites/vie/configuration/lovelace/dashboards.yaml
HOME_PATH = "/lovelace"
ENERGY_PATH = f"{HOME_PATH}/energy"
HOUSE_TABLE = "return ui.houseTable();"


def _visible(cards: list[dict], media_query: str) -> list[dict]:
    """Set a screen visibility condition on each card and return them.

    cards: the cards to restrict
    media_query: the CSS media query that shows them
    """
    for card in cards:
        card["visibility"] = [{"condition": "screen", "media_query": media_query}]
    return cards


def _round(entity: str, attribute: str) -> str:
    """Return the JavaScript that rounds a weather attribute.

    entity: the weather entity
    attribute: the attribute name
    """
    return f"Math.round(parseFloat(A('{entity}', '{attribute}')))"


def _number(entity: str, places: int = 0) -> str:
    """Return the JavaScript that formats a sensor, or a dash when it has no value.

    entity: the sensor entity
    places: decimals
    """
    return f"(ok('{entity}') ? fmt(N('{entity}'), {places}) : '–')"


def detail_tiles(config: dict, columns: int) -> list[dict]:
    """Return the weather detail tiles in one width variant.

    config: a validated config
    columns: 8 for the wide variant, 6 for the narrow one
    """
    weather = config["weather"]
    details = config["weather_details"]
    low, high = details["today_low"], details["today_high"]
    tiles = [
        tile(
            "Today",
            f"return {_number(low)} + '° / ' + {_number(high)} + '°';",
            "mdi:thermometer-lines",
            "deep-orange",
            columns,
            weather,
        ),
        tile(
            "Humidity",
            f"return {_round(weather, 'humidity')} + ' %';",
            "mdi:water-percent",
            "blue",
            columns,
            weather,
        ),
        tile(
            "Pressure",
            f"return {_round(weather, 'pressure')} + ' hPa';",
            "mdi:gauge",
            "purple",
            columns,
            weather,
        ),
        tile(
            "Wind",
            f"return {_round(weather, 'wind_speed')} + ' km/h';",
            "mdi:weather-windy",
            "teal",
            columns,
            weather,
        ),
    ]
    for station in config["outdoor"]:
        temperature, humidity = station["temperature"], station["humidity"]
        tiles.append(
            tile(
                station["name"],
                f"return {_number(temperature, 1)} + '° | ' + {_number(humidity)} + ' %';",
                "mdi:thermometer",
                station["color"],
                columns,
                temperature,
            )
        )
    return tiles


def room_card(room: dict, columns: int) -> dict:
    """Return one room navigation card.

    room: a room of the config
    columns: grid columns of the card
    """
    climate = room.get("climate", {})
    cfg = {
        "lights": [i["entity"] for i in room.get("lights", [])],
        "st": room["safety"],
        "t": climate.get("temperature"),
        "h": climate.get("humidity"),
    }
    if room.get("outdoor"):
        cfg["outdoor"] = True
    if room.get("attn"):
        cfg["attn"] = [{"entity": a["entity"], "rules": a["rules"]} for a in room["attn"]]
    prefix = "const r = room(variables.cfg); "
    card = button_card(
        {
            "well": prefix + f"return well('{room['icon']}', '--{room['color']}-color', 50, 28);",
            "val": prefix
            + "return r.t === null ? '' : `<span style=\"font-size:22px;font-weight:700\">${fmt(r.t, 1)}°</span>`;",
            "name": f"return {json.dumps(room['name'])};",
            "sub": prefix + "return ui.roomSub(r);",
            "chev": 'return `<ha-icon icon="mdi:chevron-right" style="--mdc-icon-size:22px;opacity:.4;display:flex"></ha-icon>`;',
        },
        [
            {"grid-template-areas": '"well val" "name chev" "sub sub"'},
            {"grid-template-columns": "1fr 22px"},
            {"grid-template-rows": "auto 1fr auto"},
            {"align-items": "start"},
        ],
        card_styles=CARD_BG + [{"padding": "16px"}, {"height": "152px"}],
        field_styles={
            "well": [{"justify-self": "start"}],
            "val": [
                {"justify-self": "end"},
                {"align-self": "start"},
                {"white-space": "nowrap"},
                {"padding-top": "6px"},
                {"color": TEMPERATURE_COLOR},
            ],
            "name": [
                {"justify-self": "start"},
                {"align-self": "end"},
                {"font-size": "var(--origami-fs-title, 16px)"},
                {"font-weight": "var(--origami-w-title, 600)"},
                {"color": "var(--primary-text-color)"},
                {"text-align": "left"},
                {"padding-top": "8px"},
            ],
            "sub": [
                {"justify-self": "start"},
                {"font-size": "var(--origami-fs-body, 13px)"},
                {"font-weight": "var(--origami-w-body, 400)"},
                {"color": "var(--secondary-text-color)"},
                {"text-align": "left"},
                {"padding-top": "2px"},
                {"white-space": "nowrap"},
                {"overflow": "hidden"},
                {"text-overflow": "ellipsis"},
                {"max-width": "100%"},
                {"height": "20px"},
                {"line-height": "20px"},
            ],
            "chev": [
                {"justify-self": "end"},
                {"align-self": "center"},
                {"margin-right": "-6px"},
                {"color": "var(--primary-text-color)"},
            ],
        },
        tap={"action": "navigate", "navigation_path": f"{HOME_PATH}/{room['id']}"},
        entity=room["safety"],
        variables={"cfg": cfg},
    )
    card["grid_options"] = {"columns": columns, "rows": 2}
    return card


def house_section(config: dict) -> dict:
    """Return the section with the presence and washer tiles, the House table and the energy link.

    config: a validated config
    """
    presence = config["registry"]["presence"]
    house = config["house"]
    imported, exported = house["grid_import_power"], house["grid_export_power"]
    conditional = {
        "type": "conditional",
        "conditions": [{"condition": "state", "entity": presence, "state": "on"}],
        "card": {
            "type": "tile",
            "entity": presence,
            "name": "Presence simulation is on",
            "icon": "mdi:account-clock",
            "color": "purple",
            "features_position": "inline",
            "features": [{"type": "toggle"}],
            "grid_options": {"columns": "full"},
        },
    }
    washer = config["registry"]["washer"]
    device = next(d for r in config["rooms"] for d in r.get("devices", []) if d["kind"] == "washer")
    washing = {
        "type": "conditional",
        "conditions": [{"condition": "state", "entity": washer["active"], "state": "on"}],
        "card": {
            "type": "tile",
            "entity": washer["status"],
            "name": "Washing machine",
            "color": device["color"],
            "state_content": ["overview"],
            "grid_options": {"columns": "full"},
        },
    }
    power = tile(
        "Power now",
        f"return ui.gridBalance({json.dumps(imported)}, {json.dumps(exported)});",
        "mdi:transmission-tower",
        "amber",
        8,
        imported,
    )
    power["tap_action"] = {"action": "navigate", "navigation_path": ENERGY_PATH}
    power["grid_options"] = {"columns": "full"}
    return {
        "type": "grid",
        "column_span": 1,
        "theme": section_theme_name("group"),
        "cards": [
            conditional,
            washing,
            heading("Home"),
            table(HOUSE_TABLE),
            power,
        ],
    }


def rooms_section(config: dict) -> dict:
    """Return the section with the rooms heading and a card per room, for wide and narrow screens.

    config: a validated config
    """
    ac = config["house"]["ac_status"]
    # a light shown on two room pages is counted in both rooms but once in the heading
    lights = list(dict.fromkeys(i["entity"] for room in config["rooms"] for i in room.get("lights", [])))
    right = f"return ui.roomsRight({json.dumps(lights)}, {json.dumps(ac)});"
    head = heading(
        "Rooms",
        right=right,
        tap={"action": "more-info"},
        entity=ac,
    )
    wide = _visible([room_card(r, ROOM_WIDE_COLUMNS) for r in config["rooms"]], WIDE)
    narrow = _visible([room_card(r, ROOM_NARROW_COLUMNS) for r in config["rooms"]], NARROW)
    return {
        "type": "grid",
        "column_span": 3,
        "theme": section_theme_name("tiles"),
        "cards": [head, *wide, *narrow],
    }


def overview(config: dict, version: str, diorama_url: str) -> dict:
    """Return the Overview dashboard.

    config: a validated config
    version: the build ID the dashboard carries
    diorama_url: the URL folder of the diorama images
    """
    dashboard = config["dashboard"]
    weather = diorama_card(
        config["weather"],
        config["registry"]["pill"]["sun"],
        config["weather_details"],
        diorama_url,
    )
    details = [
        *_visible(detail_tiles(config, 8), WIDE),
        *_visible(detail_tiles(config, 6), NARROW),
    ]
    return {
        "origami_version": version,
        "title": dashboard["title"],
        "button_card_templates": boot_template(version, config),
        "views": [
            {
                "title": "Overview",
                "path": "overview",
                "icon": "mdi:home-variant-outline",
                "theme": PAGE_NAME,
                "type": "sections",
                "max_columns": 3,
                "sections": [
                    greeting_section(config),
                    {
                        "type": "grid",
                        "column_span": 2,
                        "theme": section_theme_name("tiles"),
                        "cards": [weather, *details],
                    },
                    house_section(config),
                    rooms_section(config),
                    {
                        "type": "grid",
                        "column_span": 3,
                        "cards": [footer(dashboard["source_url"], "AGPL-3.0")],
                    },
                ],
            }
        ],
    }
