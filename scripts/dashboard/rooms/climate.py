"""The climate cards of a room: the air conditioner, the Plotly hero and the outdoor station heroes."""

import json

from dashboard.boot import field, view_field
from dashboard.cards import (
    CARD_BG,
    NO_ACTION,
    button_card,
    width_styles,
)
from dashboard.plotly import (
    GEOMETRY,
    STATION_GEOMETRY,
    by_width,
    room_graph,
    station_graph,
)
from dashboard.rooms.common import (
    page_prefix,
    without_background,
)

AC_MODES = [
    ("off", "mdi:power"),
    ("heat_cool", "mdi:autorenew"),
    ("cool", "mdi:snowflake"),
    ("dry", "mdi:water-percent"),
    ("fan_only", "mdi:fan"),
    ("heat", "mdi:fire"),
]


# the card washes in the hue of the selected mode; off has no wash. Tokens only, so dark mode follows the theme.
AC_HUES = {
    "cool": ("blue", 14),
    "heat": ("deep-orange", 14),
    "dry": ("green", 14),
    "fan_only": ("blue-grey", 10),
    "heat_cool": ("deep-purple", 14),
}


AC_HUE_MAP = json.dumps({mode: hue for mode, (hue, _) in AC_HUES.items()})


AC_WASH_MAP = json.dumps({mode: wash for mode, (_, wash) in AC_HUES.items()})


# buttons on the tinted card are opaque, the translucent card color would show the wash
AC_BUTTON_BASE = "(S({entity}) === 'off' ? 'var(--card-item-background)' : 'var(--ac-btn-bg)')"


AC_FANS = [
    ("Auto", "A"),
    ("Low", "1"),
    ("LowMid", "2"),
    ("Mid", "3"),
    ("HighMid", "4"),
    ("High", "5"),
]


LEGEND_DOT = (
    '<span style="display:inline-flex;align-items:center"><span style="width:8px;height:8px;'
    'border-radius:50%;background:{color};margin-right:6px"></span>{text}</span>'
)


TEMPERATURE_LINE = "color-mix(in srgb, var(--orange-color) var(--chart-pct-t), transparent)"


HUMIDITY_LINE = "color-mix(in srgb, var(--blue-color) var(--chart-pct-h), transparent)"


CAPTION = [
    {"justify-self": "start"},
    {"font-size": "var(--origami-fs-body, 13px)"},
    {"color": "var(--secondary-text-color)"},
    {"padding-top": "4px"},
]


def _ac_chip(room: dict, kind: str, value: str, icon: str | None = None, label: str | None = None) -> dict:
    """Return one mode or fan chip of the A/C card, selected in the hue of the current mode.

    room: a room of the config
    kind: "mode" or "fan"
    value: the hvac or fan mode
    icon: the mdi icon of a mode chip
    label: the text of a fan chip
    """
    entity = room["ac"]["entity"]
    ent = json.dumps(entity)
    active = f"S({ent}) === '{value}'" if kind == "mode" else f"A({ent}, 'fan_mode') === '{value}'"
    if kind == "mode":
        hue = AC_HUES.get(value, ("blue", 0))[0]
        token = f"'--{hue}-color'"
    else:
        token = f"(({AC_HUE_MAP})[S({ent})] ? '--' + ({AC_HUE_MAP})[S({ent})] + '-color' : '--blue-color')"
    base = AC_BUTTON_BASE.format(entity=ent)
    background = view_field(
        f"const base = {base}; return ({active}) ? 'color-mix(in srgb, var(' + ({token}) + ') ' + (S({ent}) === 'off' ? 'var(--ac-sel-pct)' : 'var(--ac-sel-pct-white)') + ', ' + base + ')' : 'color-mix(in srgb, var(--primary-text-color) var(--ctrl-fill-pct), ' + base + ')';"
    )
    shadow = view_field(f"return ({active}) ? 'none' : 'var(--chip-shadow), inset 0 0 0 1px var(--ctrl-ring)';")
    color = view_field(
        f"return ({active}) ? 'color-mix(in srgb, var(' + ({token}) + ') 85%, var(--primary-text-color))' : 'var(--primary-text-color)';"
    )
    service = "climate.set_hvac_mode" if kind == "mode" else "climate.set_fan_mode"
    key = "hvac_mode" if kind == "mode" else "fan_mode"
    chip: dict = {
        "type": "custom:button-card",
        "show_state": False,
        "tap_action": {
            "action": "perform-action",
            "perform_action": service,
            "target": {"entity_id": entity},
            "data": {key: value},
        },
        "hold_action": NO_ACTION,
        "styles": {
            "card": [
                {"background": background},
                {"box-shadow": shadow},
                {"border-radius": "15px"},
                {"height": "44px"},
                {"padding": "0"},
                {"opacity": "1"},
            ],
            "icon": [{"width": "22px"}, {"color": color}],
            "name": [{"font-size": "15px"}, {"font-weight": "600"}, {"color": color}],
        },
    }
    if icon:
        chip.update({"icon": icon, "show_name": False})
    else:
        chip.update({"show_icon": False, "show_name": True, "name": label})
    return {"card": chip}


def _ac_step(entity: str, sign: int) -> dict:
    """Return the plus or minus button of the A/C target temperature.

    entity: the climate entity
    sign: 1 for plus, -1 for minus
    """
    operator = "+" if sign > 0 else "-"
    ent = json.dumps(entity)
    expression = field(
        f"const a = (states['{entity}'] || {{}}).attributes || {{}}; const cur = parseFloat(a.temperature); "
        "const base = isNaN(cur) ? Math.round(parseFloat(a.current_temperature) || 22) : cur; "
        f"return Math.min(a.max_temp || 30, Math.max(a.min_temp || 16, base {operator} 0.5));"
    )
    background = view_field(
        f"return 'color-mix(in srgb, var(--primary-text-color) var(--ctrl-fill-pct), ' + {AC_BUTTON_BASE.format(entity=ent)} + ')';"
    )
    return {
        "card": {
            "type": "custom:button-card",
            "icon": "mdi:plus" if sign > 0 else "mdi:minus",
            "show_name": False,
            "show_state": False,
            "tap_action": {
                "action": "perform-action",
                "perform_action": "climate.set_temperature",
                "target": {"entity_id": entity},
                "data": {"temperature": expression},
            },
            "hold_action": NO_ACTION,
            "styles": {
                "card": [
                    {"background": background},
                    {"box-shadow": "var(--chip-shadow), inset 0 0 0 1px var(--ctrl-ring)"},
                    {"border-radius": "18px"},
                    {"height": "52px"},
                    {"width": "52px"},
                    {"padding": "0"},
                ],
                "icon": [{"width": "24px"}, {"color": "var(--primary-text-color)"}],
            },
        }
    }


def ac_card(room: dict) -> dict:
    """Return the tall air conditioner card: state, mode and fan chips, target temperature.

    room: a room of the config
    """
    entity = room["ac"]["entity"]
    ent = json.dumps(entity)
    prefix = page_prefix(room)
    fields: dict = {
        "well": f"const tok = ({AC_HUE_MAP})[S({ent})]; return well('mdi:air-conditioner', '--' + (tok || 'blue') + '-color', 52, 28, !!tok);",
        "name": prefix + "return P.acName();",
        "val": prefix + "return P.acInside();",
        "cap1": "return 'Mode';",
        "cap2": "return 'Fan speed';",
        "cap3": "return 'Target temperature';",
        "tgt": f"return ui.targetTemp({ent});",
        "tm": _ac_step(entity, -1),
        "tp": _ac_step(entity, 1),
    }
    for index, (mode, icon) in enumerate(AC_MODES):
        fields[f"m{index}"] = _ac_chip(room, "mode", mode, icon=icon)
    for index, (mode, label) in enumerate(AC_FANS):
        fields[f"f{index}"] = _ac_chip(room, "fan", mode, label=label)
    areas = [
        '"well name name name name name"',
        '"well val val val val val"',
        '"cap1 cap1 cap1 cap1 cap1 cap1"',
        '"m0 m1 m2 m3 m4 m5"',
        '"cap2 cap2 cap2 cap2 cap2 cap2"',
        '"f0 f1 f2 f3 f4 f5"',
        '"cap3 cap3 cap3 cap3 cap3 cap3"',
        '"tm tgt tgt tgt tgt tp"',
    ]
    styles = {
        "well": [{"justify-self": "start"}, {"align-self": "center"}],
        "name": [
            {"justify-self": "start"},
            {"align-self": "end"},
            {"font-size": "var(--origami-fs-title, 16px)"},
            {"font-weight": "var(--origami-w-title, 600)"},
            {"color": "var(--primary-text-color)"},
            {"text-align": "left"},
            {"margin-left": "8px"},
        ],
        "val": [
            {"justify-self": "start"},
            {"align-self": "start"},
            {"font-size": "var(--origami-fs-body, 13px)"},
            {"color": "var(--secondary-text-color)"},
            {"text-align": "left"},
            {"margin-left": "8px"},
            {"padding-top": "2px"},
        ],
        "cap1": CAPTION,
        "cap2": CAPTION,
        "cap3": CAPTION,
        "tgt": [
            {"justify-self": "center"},
            {"align-self": "center"},
            {"font-size": "34px"},
            {"font-weight": "700"},
            {"color": "var(--primary-text-color)"},
        ],
        "tm": [{"justify-self": "start"}, {"align-self": "center"}],
        "tp": [{"justify-self": "end"}, {"align-self": "center"}],
    }
    for index in range(6):
        styles[f"m{index}"] = [{"width": "100%"}]
        styles[f"f{index}"] = [{"width": "100%"}]
    card = button_card(
        fields,
        [
            {"grid-template-areas": " ".join(areas)},
            {"grid-template-columns": "repeat(6, 1fr)"},
            {"grid-template-rows": "auto auto auto auto auto auto auto auto"},
            {"column-gap": "8px"},
            {"row-gap": "4px"},
            {"align-content": "space-between"},
        ],
        card_styles=without_background(CARD_BG)
        + [
            {"padding": "16px 18px 14px 18px"},
            {"height": "296px"},
            {
                "background": view_field(
                    f"const m = S({ent}); const hue = {AC_HUE_MAP}; const wash = {AC_WASH_MAP}; return hue[m] ? `color-mix(in srgb, var(--${{hue[m]}}-color) ${{wash[m]}}%, var(--card-item-background))` : 'var(--card-item-background)';"
                )
            },
        ],
        field_styles=styles,
        tap={"action": "more-info"},
        entity=entity,
    )
    card["grid_options"] = {"columns": "full"}
    return card


def _climate_hero(
    texts: dict[str, str],
    plot: tuple[dict, dict, dict[str, tuple[str, str]], str],
    phone: tuple[str, str],
    entity: str,
    columns: int | str,
    legend: str | None = None,
) -> dict:
    """Return a climate hero: text rows beside the humidity block above a Plotly graph, smaller below 700 px.

    texts: the JavaScript bodies of label, temp, an optional out row and hum
    plot: the fields, field styles, custom properties and card height of by_width
    phone: the font sizes of the big temperature and the humidity below 700 px
    entity: the temperature entity a tap opens
    columns: the grid columns of the card
    legend: the HTML of the graph legend, none without one
    """
    plots, plot_styles, sizes, height = plot
    pad = "var(--o-pad)"
    secondary = [
        {"justify-self": "start"},
        {"font-size": "13px"},
        {"color": "var(--secondary-text-color)"},
    ]
    rows = [name for name in ("label", "temp", "out") if name in texts]
    styles = {
        "label": secondary + [{"padding": f"16px 0 0 {pad}"}],
        "temp": [
            {"justify-self": "start"},
            {"font-size": "var(--o-big)"},
            {"font-weight": "700"},
            {"line-height": "1.05"},
            {"padding": f"4px 0 0 {pad}"},
            {"color": "var(--primary-text-color)"},
            {"white-space": "nowrap"},
        ],
        "out": secondary + [{"padding": f"4px 0 0 {pad}"}],
        "hum": [
            {"justify-self": "end"},
            {"text-align": "right"},
            {"padding": f"18px {pad} 0 0"},
            {"color": "var(--primary-text-color)"},
            {"white-space": "nowrap"},
        ],
    }
    fields = {name: texts[name] for name in (*rows, "hum")} | plots
    styles = {name: styles[name] for name in (*rows, "hum")} | plot_styles
    if legend:
        fields["leg"] = f"return `{legend}`;"
        styles["leg"] = [
            {"position": "absolute"},
            {"left": "0"},
            {"bottom": "0"},
            {"font-size": "11px"},
            {"color": "var(--secondary-text-color)"},
            {"padding": f"0 0 7px {pad}"},
            {"z-index": "2"},
        ]
    card = button_card(
        fields,
        [
            {"grid-template-areas": " ".join([f'"{name} hum"' for name in rows] + ['"spark spark" "sparkp sparkp"'])},
            {"grid-template-columns": "1fr auto"},
            {"grid-template-rows": " ".join(["auto"] * len(rows) + ["1fr"])},
            {"align-items": "start"},
        ],
        card_styles=[
            {"padding": "0"},
            {"overflow": "hidden"},
            {"height": height},
        ],
        field_styles=styles,
        tap={"action": "more-info"},
        entity=entity,
    )
    card["grid_options"] = {"columns": columns}
    card["extra_styles"] = width_styles(
        {
            **sizes,
            "o-big": ("56px", phone[0]),
            "o-pad": ("24px", "20px"),
            "o-hum": ("40px", phone[1]),
            "o-hum-w": ("700", "600"),
        }
    )
    return card


def hero_card(room: dict) -> dict:
    """Return the climate hero: comfort, temperature, humidity and the Plotly graph.

    room: a room with a climate
    """
    climate = room["climate"]
    temperature, humidity = climate["temperature"], climate["humidity"]
    prefix = page_prefix(room)
    legend = (
        '<span style="display:inline-flex;align-items:center;gap:14px">'
        + LEGEND_DOT.format(color=TEMPERATURE_LINE, text="Temperature")
        + LEGEND_DOT.format(color=HUMIDITY_LINE, text="Humidity")
        + "</span>"
    )
    texts = {
        "label": prefix + "return P.comfortLabel();",
        "temp": prefix + "return P.tv === null ? '–' : fmt(P.tv, 1) + '°';",
        "out": prefix + "const o = P.outside(); return o === null ? '' : 'Outside ' + o + ' °C';",
        "hum": prefix + "return ui.humidityBlock(P.hv, 'var(--o-hum)', 'var(--o-hum-w)');",
    }
    plot = by_width(lambda geometry: room_graph(temperature, humidity, geometry), [temperature, humidity], GEOMETRY)
    return _climate_hero(texts, plot, ("48px", "26px"), temperature, "full", legend)


def station_hero(config: dict, index: int) -> dict:
    """Return the hero of one outdoor station: temperature, humidity and a temperature graph.

    config: a validated config
    index: the station's position in the outdoor list
    """
    station = config["outdoor"][index]
    temperature, humidity = station["temperature"], station["humidity"]
    t, h = json.dumps(temperature), json.dumps(humidity)
    texts = {
        "label": f"return {json.dumps(station['name'])};",
        "temp": f"return ok({t}) ? fmt(N({t}), 1) + '°' : '–';",
        "hum": f"return ui.humidityBlock(ok({h}) ? N({h}) : null, 'var(--o-hum)', 'var(--o-hum-w)');",
    }
    plot = by_width(lambda geometry: station_graph(temperature, geometry), [temperature], STATION_GEOMETRY)
    # 18 of the 36 columns of a tablet; HA clamps it to the full 12 columns of a phone
    return _climate_hero(texts, plot, ("44px", "32px"), temperature, 18)
