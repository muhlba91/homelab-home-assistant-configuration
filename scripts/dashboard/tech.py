"""The Tech Hub dashboard for admins: system cards, the power graph and the lists of what is broken."""

import json

from dashboard.boot import boot_template, view_field
from dashboard.cards import (
    CARD_BG,
    button_card,
    footer,
    greeting_section,
    lists_card,
    tile_styles,
)
from dashboard.plotly import hero_card, hub_graph
from dashboard.themes import PAGE_NAME, section_theme_name

CARD_HEIGHT = 208
LICENSE_NAME = "AGPL-3.0"
# key of the card in tech().cards, title, color of the well
CARDS = [
    ("ups", "UPS", "indigo"),
    ("adguard", "AdGuard", "green"),
    ("zwave", "Z-Wave", "teal"),
    ("backup", "Backup", "blue"),
]


def power_hero(config: dict) -> dict:
    """Return the power hero with the UPS state and the 24-hour graph.

    config: a validated config
    """
    power = config["tech"]["power"]
    quoted = json.dumps(power)
    return hero_card(
        "return tech(this).label;",
        f"const t = tech(this); return ok({quoted}) ? t.bigW(N({quoted})) : '–';",
        "const t = tech(this); return t.upsState + (t.upsRun !== null && t.upsKnown ? ' · ' + t.upsRun + ' min runtime' : '');",
        hub_graph(power),
        [power],
        power,
    )


def system_card(config: dict, key: str, title: str, color: str) -> dict:
    """Return one system card: icon well, title, a status line and up to six facts.

    The card turns amber while its system warns and red while the UPS battery is low.

    config: a validated config
    key: the key of the card in tech().cards
    title: the card title
    color: the color name of the well
    """
    tech = config["tech"]
    entity = {
        "ups": config["registry"]["ups"]["status"],
        "adguard": tech["adguard"]["protection"],
        "zwave": tech["zwave"][0]["status"],
        "backup": tech["backup"]["last"],
    }[key]
    read = f"const k = tech(this).cards[{json.dumps(key)}]; "
    styles = tile_styles()
    styles["val"] += [
        {"white-space": "nowrap"},
        {"overflow": "hidden"},
        {"text-overflow": "ellipsis"},
        {"max-width": "100%"},
    ]
    styles["name"] += [{"white-space": "nowrap"}]
    styles["facts"] = [{"width": "100%"}, {"align-self": "end"}]
    facts = (
        "const lab = k.warn ? 'var(--warn-card-label)' : 'var(--secondary-text-color)'; "
        'return `<div style="display:grid;grid-template-columns:repeat(3, minmax(0, 1fr));gap:12px 12px;border-top:1px solid var(--divider-color);padding-top:14px">`'
        ' + k.facts.map((f) => `<div style="min-width:0;text-align:left"><div style="font-size:12px;color:${lab};line-height:16px">${f[0]}</div>'
        "<div style=\"font-size:16px;font-weight:600;line-height:22px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis\">${f[1]}</div></div>`).join('') + `</div>`;"
    )
    background = view_field(
        read
        + "return k.crit ? 'var(--crit-card-bg)' : (k.warn ? 'color-mix(in srgb, var(--warn-tint-hue) var(--warn-tint-pct), var(--card-item-background))' : 'var(--card-item-background)');"
    )
    card = button_card(
        {
            "well": read
            + f"const x = well(k.icon, k.crit ? '--red-color' : (k.warn ? '--orange-color' : '--{color}-color'), 56, 30); return k.warn ? x.replace(' 20%,', ' 40%,') : x;",
            "name": f"return {json.dumps(title)};",
            "val": read
            + 'return k.crit ? `<span style="color:var(--band-text);font-weight:600">${k.status}</span>` : (k.warn ? `<span style="color:var(--amber-text);font-weight:600">${k.status}</span>` : k.status);',
            "facts": read + facts,
        },
        [
            {"grid-template-areas": '"well name" "well val" "facts facts"'},
            {"grid-template-columns": "auto minmax(0, 1fr)"},
            {"grid-template-rows": "auto auto 1fr"},
            {"align-content": "start"},
            {"column-gap": "16px"},
        ],
        card_styles=[rule for rule in CARD_BG if "background" not in rule]
        + [
            {"padding": "16px 18px"},
            {"height": f"{CARD_HEIGHT}px"},
            {"background": background},
        ],
        field_styles=styles,
        # AdGuard is read-only: no toggle and no dialog that has the switch
        tap={"action": "none"} if key == "adguard" else {"action": "more-info"},
        entity=entity,
    )
    card["grid_options"] = {"columns": 12}
    return card


def tech_hub(config: dict, version: str) -> dict:
    """Return the Tech Hub dashboard.

    config: a validated config
    version: the build ID the dashboard carries
    """
    name = json.dumps(config["registry"]["tabs"]["tech"])
    theme = section_theme_name("rooms")
    sections = [
        greeting_section(
            config,
            f"return bandSmall(this, eyebrow({name}));",
            "return bandHead(this, tech(this).headline());",
            name,
        ),
        {
            "type": "grid",
            "column_span": 3,
            "theme": theme,
            "cards": [power_hero(config)],
        },
        {
            "type": "grid",
            "column_span": 3,
            "theme": theme,
            "cards": [system_card(config, *entry) for entry in CARDS],
        },
        {
            "type": "grid",
            "column_span": 3,
            "theme": theme,
            "cards": [lists_card("return tech(this).lists();")],
        },
        {
            "type": "grid",
            "column_span": 3,
            "cards": [footer(config["dashboard"]["source_url"], LICENSE_NAME)],
        },
    ]
    return {
        "origami_version": version,
        "title": config["registry"]["tabs"]["tech"],
        "button_card_templates": boot_template(version, config),
        "views": [
            {
                "title": config["registry"]["tabs"]["tech"],
                "path": "tech-hub",
                "icon": "mdi:heart-pulse",
                "theme": PAGE_NAME,
                "type": "sections",
                "max_columns": 3,
                "sections": sections,
            }
        ],
    }
