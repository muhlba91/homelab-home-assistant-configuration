"""The Energy view: the house power graph, the three source cards and the Today and Devices tables."""

import json

from dashboard.boot import view_field
from dashboard.cards import (
    CARD_BG,
    button_card,
    cell,
    greeting_section,
    table,
    tile_styles,
    width_styles,
)
from dashboard.plotly import energy_graph, hero_card
from dashboard.schema import ENERGY_TAB
from dashboard.themes import PAGE_NAME, section_theme_name


def house_hero(config: dict) -> dict:
    """Return the House hero: the power now, where it comes from and the stacked Plotly graph.

    config: a validated config
    """
    energy = config["energy"]
    house = config["house"]
    own, imported, exported = (
        energy["own_use_power"],
        house["grid_import_power"],
        house["grid_export_power"],
    )
    return hero_card(
        "return 'House';",
        "const e = energy(); return e.metered ? e.bigW(e.kw(e.house)) : '–';",
        "return energy().sub;",
        energy_graph(own, imported, exported),
        [own, imported, exported],
        imported,
    )


def legend_cards(config: dict) -> dict:
    """Return the three source cards in a grid of three: tiles on tablets, chips with the icon above the text on phones.

    A grid card keeps three in a row on both widths; the cards of a section would need 12 of 36 columns on a
    tablet and 4 of 12 on a phone.

    config: a validated config
    """
    house = config["house"]
    energy = config["energy"]
    spec = [
        ("mdi:solar-power-variant", "orange", "From solar", "energy().legend.solar()", energy["own_use_power"]),
        ("mdi:transmission-tower-import", "blue", "From grid", "energy().legend.grid()", house["grid_import_power"]),
        (
            "mdi:transmission-tower-export",
            "green",
            "To grid",
            "energy().legend.export(narrow())",
            house["grid_export_power"],
        ),
    ]
    return {
        "type": "grid",
        "columns": 3,
        "square": False,
        "cards": [_legend(*item) for item in spec],
        "grid_options": {"columns": "full"},
    }


def _legend(icon: str, color: str, title: str, value: str, entity: str) -> dict:
    """Return one source card.

    icon: the mdi icon
    color: the color name of the well
    title: the card title
    value: the JavaScript expression of the value text
    entity: the entity a tap opens
    """
    styles = tile_styles()
    for key in ("name", "val"):
        styles[key] = [rule for rule in styles[key] if "font-size" not in rule] + [
            {"font-size": f"var(--o-{key})"},
            {"min-width": "0"},
            {"overflow": "hidden"},
            {"text-overflow": "ellipsis"},
            {"white-space": "nowrap"},
            {"max-width": "100%"},
        ]
    card = button_card(
        {
            "well": f"return narrow() ? well({json.dumps(icon)}, '--{color}-color', 36, 20) "
            f": well({json.dumps(icon)}, '--{color}-color', 56, 30);",
            "name": f"return {json.dumps(title)};",
            "val": f"return {value};",
        },
        [
            {"grid-template-areas": "var(--o-areas)"},
            {"grid-template-columns": "var(--o-columns)"},
            {"grid-template-rows": "var(--o-rows)"},
            {"column-gap": "var(--o-column-gap)"},
            {"row-gap": "var(--o-row-gap)"},
            {"align-content": "center"},
        ],
        card_styles=CARD_BG
        + [
            {"padding": "var(--o-padding)"},
            {"height": view_field("return narrow() ? '112px' : '96px';")},
        ],
        field_styles=styles,
        tap={"action": "more-info"},
        entity=entity,
    )
    card["extra_styles"] = width_styles(
        {
            "o-areas": ('"well name" "well val"', '"well" "name" "val"'),
            "o-columns": ("auto 1fr", "minmax(0, 1fr)"),
            "o-rows": ("auto auto", "auto auto auto"),
            "o-column-gap": ("16px", "0px"),
            "o-row-gap": ("0px", "2px"),
            "o-padding": ("12px 16px", "12px"),
            "o-name": ("var(--origami-fs-title, 16px)", "13px"),
            "o-val": ("var(--origami-fs-body, 13px)", "12px"),
        }
    )
    return card


def energy_view(config: dict) -> dict:
    """Return the Energy view.

    config: a validated config
    """
    name = json.dumps(ENERGY_TAB)
    theme = section_theme_name("rooms")
    sections = [
        greeting_section(
            config,
            f"return bandSmall(this, eyebrow({name}));",
            f"return bandHead(this, energy().headline({name}));",
            name,
        ),
        {
            "type": "grid",
            "column_span": 3,
            "theme": theme,
            "cards": [house_hero(config)],
        },
        {
            "type": "grid",
            "column_span": 3,
            "theme": theme,
            "cards": [legend_cards(config)],
        },
        cell("Today", table("return energy().todayRows();"), theme),
        cell("Devices", table("return energy().deviceRows();"), theme),
    ]
    return {
        "title": ENERGY_TAB,
        "path": "energy",
        "icon": "mdi:lightning-bolt",
        "theme": PAGE_NAME,
        "type": "sections",
        "max_columns": 3,
        "sections": sections,
    }
