"""Builders for the cards every view shares."""

import hashlib
import json

from dashboard.boot import BOOT_TEMPLATE, view_field
from dashboard.themes import section_theme_name

FONT = "var(--origami-font, var(--primary-font-family))"
CARD_BG = [
    {"background": "var(--card-item-background)"},
    {"border-radius": "24px"},
    {"box-shadow": "none"},
    {"border": "none"},
    {"font-family": FONT},
]
# button-card sets user-select: none on every card and pointer-events: none on one without an action; tables and lists hold text to copy
SELECTABLE = [{"width": "100%"}, {"pointer-events": "auto"}, {"user-select": "text"}]
NO_ACTION = {"action": "none"}
GREETING = "return ui.greeting(this);"
HEADLINE = "return bandHead(this, issHeadline(issStatus(), null, C.empty));"
WIDE = "(min-width: 700px)"
NARROW = "(max-width: 699px)"
TRANSPARENT = [
    {"background": "transparent"},
    {"box-shadow": "none"},
    {"border": "none"},
    {"padding": "0px"},
    {"overflow": "visible"},
    {"font-family": FONT},
]


def tile_grid(gap: str = "16px") -> list[dict]:
    """Return the grid of a tile: an icon well beside a title and a value line.

    gap: the column gap between the well and the text
    """
    return [
        {"grid-template-areas": '"well name" "well val"'},
        {"grid-template-columns": "auto 1fr"},
        {"grid-template-rows": "auto auto"},
        {"align-content": "center"},
        {"column-gap": gap},
    ]


TILE_GRID = tile_grid()


def width_styles(properties: dict[str, tuple[str, str]]) -> str:
    """Return the extra_styles CSS of a card that serves both widths: custom properties that change below 700 px.

    properties: the custom property name without the leading dashes to its (wide, phone) values
    """
    wide = "".join(f"--{name}:{value};" for name, (value, _) in properties.items())
    phone = "".join(f"--{name}:{value};" for name, (_, value) in properties.items())
    return f":host{{{wide}}}@media {NARROW}{{:host{{{phone}}}}}"


def button_card(
    fields: dict[str, str | dict],
    grid: list[dict],
    card_styles: list[dict] | None = None,
    field_styles: dict[str, list[dict]] | None = None,
    tap: dict | None = None,
    entity: str | None = None,
    variables: dict | None = None,
) -> dict:
    """Return a button-card that draws only custom fields and starts from the boot template.

    fields: field name to JavaScript body, wrapped so it boots first, or to a nested card mapping kept as is
    grid: the CSS grid rules of the card
    card_styles: the card rules, the shared card background if omitted
    field_styles: field name to CSS rules
    tap: the tap action, none if omitted
    entity: the entity the card is bound to
    variables: extra card variables
    """
    card: dict = {"type": "custom:button-card", "template": BOOT_TEMPLATE}
    if entity:
        card["entity"] = entity
    if variables:
        card["variables"] = variables
    card.update(
        {
            "show_icon": False,
            "show_name": False,
            "show_state": False,
            "tap_action": tap or NO_ACTION,
            "hold_action": NO_ACTION,
            "custom_fields": {
                name: body if isinstance(body, dict) else view_field(body) for name, body in fields.items()
            },
            "styles": {
                "card": CARD_BG if card_styles is None else card_styles,
                "grid": grid,
                "custom_fields": field_styles or {},
            },
        }
    )
    return card


def heading(
    title: str,
    right: str | None = None,
    tap: dict | None = None,
    chevron: bool = False,
    entity: str | None = None,
) -> dict:
    """Return a section heading card: a title, optionally a chevron and a right-hand JavaScript text.

    title: the heading text
    right: the JavaScript body of the right-hand field, none for an empty one
    tap: the tap action
    chevron: whether a chevron follows the title
    entity: the entity the card is bound to
    """
    arrow = (
        '<ha-icon icon="mdi:chevron-right" style="--mdc-icon-size:20px;opacity:.5;display:inline-flex;'
        'vertical-align:-5px;margin-left:2px"></ha-icon>'
        if chevron
        else ""
    )
    card = button_card(
        {"t": f"return `{title}{arrow}`;", "r": right or "return '';"},
        [
            {"grid-template-areas": '"t r"'},
            {"grid-template-columns": "1fr auto"},
            {"align-items": "end"},
        ],
        card_styles=[
            {"background": "transparent"},
            {"box-shadow": "none"},
            {"border": "none"},
            {"padding": "6px 4px 12px 4px"},
            {"font-family": FONT},
        ],
        field_styles={
            "t": [
                {"justify-self": "start"},
                {"font-size": "var(--ha-heading-card-title-font-size, 18px)"},
                {"font-weight": "var(--ha-heading-card-title-font-weight, 700)"},
                {"color": "var(--primary-text-color)"},
            ],
            "r": [{"justify-self": "end"}],
        },
        tap=tap,
        entity=entity,
    )
    card["grid_options"] = {"columns": "full"}
    return card


def tile(
    title: str,
    value: str,
    icon: str,
    color: str,
    columns: int,
    entity: str,
) -> dict:
    """Return a detail tile: a colored icon well, a title and a value line.

    title: the tile title
    value: the JavaScript body that returns the value text
    icon: the mdi icon
    color: the color name of the well
    columns: 6 for the narrow variant, otherwise the wide one
    entity: the entity a tap opens
    """
    narrow = columns == 6
    size, glyph = (44, 24) if narrow else (48, 26)
    card = button_card(
        {
            "well": f"return well('{icon}', '--{color}-color', {size}, {glyph});",
            "name": f"return '{title}';",
            "val": value,
        },
        tile_grid("10px" if narrow else "14px"),
        card_styles=CARD_BG + [{"padding": "10px 10px" if narrow else "10px 14px"}],
        field_styles=tile_styles(),
        tap={"action": "more-info"},
        entity=entity,
    )
    card["grid_options"] = {"columns": columns}
    return card


def lists_card(body: str) -> dict:
    """Return a full-width transparent card that draws the lists of a view from a JavaScript body.

    body: the JavaScript body that returns the lists
    """
    card = button_card(
        {"t": body},
        [{"grid-template-areas": '"t"'}, {"grid-template-columns": "1fr"}],
        card_styles=TRANSPARENT,
        field_styles={"t": SELECTABLE},
    )
    card["grid_options"] = {"columns": "full"}
    return card


def table(body: str) -> dict:
    """Return a full-width card that draws one HTML table from a JavaScript body.

    body: the JavaScript body that returns the table rows
    """
    card = button_card(
        {"t": body},
        [{"grid-template-areas": '"t"'}, {"grid-template-columns": "1fr"}],
        card_styles=CARD_BG + [{"padding": "4px 20px"}],
        field_styles={"t": SELECTABLE},
    )
    card["grid_options"] = {"columns": "full"}
    return card


def footer(source_url: str, license_name: str) -> dict:
    """Return the source link card the AGPL section 13 asks for, with no visibility condition.

    source_url: the https URL of the public source
    license_name: the SPDX name of the license
    """
    return {
        "type": "markdown",
        "text_only": True,
        "content": f"[Source code]({source_url}) · {license_name}",
    }


def tile_styles() -> dict:
    """Return the field styles of a tile: well, name and value."""
    return {
        "well": [{"justify-self": "start"}],
        "name": [
            {"justify-self": "start"},
            {"align-self": "end"},
            {"font-size": "var(--origami-fs-title, 16px)"},
            {"font-weight": "var(--origami-w-title, 600)"},
            {"color": "var(--primary-text-color)"},
            {"text-align": "left"},
        ],
        "val": [
            {"justify-self": "start"},
            {"align-self": "start"},
            {"font-size": "var(--origami-fs-body, 13px)"},
            {"font-weight": "var(--origami-w-body, 400)"},
            {"color": "var(--secondary-text-color)"},
            {"text-align": "left"},
            {"padding-top": "2px"},
        ],
    }


def _split_styles(styles: dict) -> tuple[dict, dict]:
    """Return the leading constant rules of each style list and the rules after them.

    A list's constant part ends at its first JavaScript rule; empty lists and parts are left out of both.

    styles: the styles of a button-card
    """
    shared: dict = {}
    rest: dict = {}
    for part, rules in styles.items():
        if isinstance(rules, dict):
            head, tail = _split_styles(rules)
        else:
            end = next((i for i, rule in enumerate(rules) if "[[[" in json.dumps(rule)), len(rules))
            head, tail = rules[:end], rules[end:]
        if head:
            shared[part] = head
        if tail:
            rest[part] = tail
    return shared, rest


def share_styles(dashboard: dict) -> dict:
    """Move the leading constant style rules that several button-cards repeat into dashboard style templates.

    button-card v7 merges each template before the card and joins style lists template first, so a card that
    keeps only the rules after the shared ones merges to the same styles. Cards whose leading rules match
    nobody else keep their styles.

    dashboard: a built dashboard, changed in place and returned
    """
    groups: dict[str, tuple[dict, list[tuple[dict, dict]]]] = {}

    def visit(value: object) -> None:
        if isinstance(value, dict):
            if value.get("type") == "custom:button-card" and "styles" in value:
                shared, rest = _split_styles(value["styles"])
                if shared:
                    groups.setdefault(json.dumps(shared, sort_keys=True), (shared, []))[1].append((value, rest))
            for entry in value.values():
                visit(entry)
        elif isinstance(value, list):
            for entry in value:
                visit(entry)

    visit(dashboard["views"])
    templates = dashboard["button_card_templates"]
    for key, (shared, cards) in groups.items():
        if len(cards) < 2:
            continue
        name = f"origami_style_{hashlib.sha256(key.encode()).hexdigest()[:8]}"
        templates[name] = {"styles": shared}
        for card, rest in cards:
            card["template"] = [card["template"], name] if "template" in card else name
            if rest:
                card["styles"] = rest
            else:
                del card["styles"]
    return dashboard


def cell(title: str, card: dict, theme: str) -> dict:
    """Return a one-third section with a heading and a card.

    title: the heading text
    card: the card below it
    theme: the section theme name
    """
    head = heading(title)
    head["styles"]["card"] = [
        {"background": "transparent"},
        {"box-shadow": "none"},
        {"border": "none"},
        {"padding": "6px 4px 0px 4px"},
        {"font-family": FONT},
    ]
    return {"type": "grid", "column_span": 1, "theme": theme, "cards": [head, card]}


def greeting_section(
    config: dict,
    small: str = GREETING,
    head: str = HEADLINE,
    tab: str = "null",
) -> dict:
    """Return the section with the greeting, the headline and the pill.

    config: a validated config
    small: the JavaScript body of the line above the headline
    head: the JavaScript body of the headline
    tab: the JavaScript expression of the tab the pill belongs to, null for the Overview
    """
    sun = config["registry"]["pill"]["sun"]
    greeting = button_card(
        {"small": small, "head": head},
        [
            {"grid-template-areas": '"small" "head"'},
            {"grid-template-columns": "1fr"},
            {"grid-template-rows": "auto auto"},
            {"align-content": "start"},
        ],
        card_styles=TRANSPARENT + [{"padding": "0px 0px 1px 0px"}],
        field_styles={
            "small": [
                {"justify-self": "start"},
                {"font-size": "13px"},
                {"line-height": "1.5"},
                {"color": "var(--primary-text-color)"},
                {"text-align": "left"},
                {"padding-left": "4px"},
                {"padding-top": "2px"},
                {"overflow": "visible"},
            ],
            "head": [
                {"justify-self": "start"},
                {"font-size": "20px"},
                {"font-weight": "700"},
                {"line-height": "1.3"},
                {"color": "var(--primary-text-color)"},
                {"text-align": "left"},
                {"margin-top": "14px"},
                {"padding-left": "4px"},
                {"white-space": "normal"},
                {"padding-right": "4px"},
                {"overflow": "visible"},
            ],
        },
        entity=sun,
    )
    greeting["grid_options"] = {"columns": 20, "rows": "auto"}
    pill = button_card(
        {"t": f"return pill({tab});"},
        [{"grid-template-areas": '"t"'}, {"grid-template-columns": "1fr"}],
        # above the cards below it, below the fixed header of the Home Assistant frontend (z-index 4)
        card_styles=TRANSPARENT + [{"position": "relative"}, {"z-index": "3"}],
        field_styles={
            "t": [
                {"width": "100%"},
                {"overflow": "visible"},
                {"pointer-events": "auto"},
            ]
        },
        entity=sun,
    )
    pill["grid_options"] = {"columns": 16, "rows": "auto"}
    return {
        "type": "grid",
        "column_span": 3,
        "theme": section_theme_name("greet"),
        "cards": [greeting, pill],
    }
