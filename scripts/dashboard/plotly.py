"""The Plotly graph hero: smooth filled lines for the room heroes, with an empty state."""

import json
from collections.abc import Callable

from dashboard.boot import view_field
from dashboard.cards import button_card

# color token, line opacity, fill opacity, then the same two for dark mode (the light values are the accepted look)
# The theme tokens chart-pct-t and chart-pct-h (legend dots) must equal the line opacities of the room graph.
PALETTE = {
    "temperature": ("orange", 0.50, 0.060, 0.82, 0.12),
    "humidity": ("blue", 0.32, 0.055, 0.78, 0.10),
    "tech": ("indigo", 0.45, 0.055, 0.85, 0.12),
}
# the Energy graph: solar own use, grid import on top of it, export mirrored below zero
# (same layout of fills as the room graphs)
ENERGY_PALETTE = {
    "solar": ("orange", 0.50, 0.10, 0.85, 0.20),
    "grid": ("blue", 0.32, 0.09, 0.80, 0.18),
    "export": ("green", 0.40, 0.10, 0.82, 0.18),
}
SMOOTHING = 1.3
# share of the plot box between the lowest and highest value and the box edges: (span, gap below, gap above)
FACTORS = {
    "temperature": (0.88, 0.11, 0.01),
    "humidity": (0.77, 0.17, 0.06),
    "single": (0.88, 0.11, 0.01),
}
# key True: the phone layout
# pixels: card height, plot height, strip for the legend, x axis strip, height of the empty-state box
# wide: x axis labels every 3 hours instead of five ticks
GEOMETRY = {
    False: {"card": 316, "height": 163, "lift": 26, "bottom": 16, "empty": 147, "wide": True},
    True: {"card": 258, "height": 94, "lift": 26, "bottom": 16, "empty": 78, "wide": False},
}
# the Garden's outdoor station heroes, one temperature line each
STATION_GEOMETRY = {
    False: {"card": 262, "height": 116, "lift": 8, "bottom": 16, "empty": 100, "wide": True},
    True: {"card": 254, "height": 108, "lift": 8, "bottom": 16, "empty": 92, "wide": False},
}
PLOT_STYLE = [
    {"width": "100%"},
    {"align-self": "end"},
    # button-card turns the pointer off on a card without an action, which would block the hover
    {"pointer-events": "auto"},
    {"box-sizing": "border-box"},
    {"--ha-card-background": "transparent"},
    {"--card-background-color": "transparent"},
    {"--ha-card-box-shadow": "none"},
    {"--ha-card-border-radius": "0px"},
    {"--ha-card-border-width": "0px"},
]
DARK = "((p >> 16 & 255) * 0.299 + (p >> 8 & 255) * 0.587 + (p & 255) * 0.114) > 140"
UNUSABLE = "(v) => v === undefined || v === 'unavailable' || v === 'unknown'"


def by_width(
    graph: Callable[[dict], dict], plotted: list[str], geometry: dict
) -> tuple[dict, dict, dict[str, tuple[str, str]], str]:
    """Return the fields, field styles, custom properties and card height of the plot of a hero for both widths.

    Each width gets its own Plotly card (fields spark and sparkp) and CSS hides the other: a button-card template
    in a nested Plotly config hands Plotly a new config whenever its value changes, and Plotly then kept drawing
    at a fallback width of 264 px. The hero's grid needs a "sparkp sparkp" row below the spark row.

    graph: builds the Plotly card from one geometry
    plotted: the plotted entity IDs, which decide the empty state
    geometry: GEOMETRY or STATION_GEOMETRY
    """
    wide, phone = geometry[False], geometry[True]
    empty_body, empty_style = empty_field(plotted, {**wide, "empty": "var(--o-empty)"})
    fields = {"spark": {"card": graph(wide)}, "sparkp": {"card": graph(phone)}, "empty": empty_body}
    styles = {
        name: PLOT_STYLE + [{"padding": f"0 0 {wide['lift']}px 0"}, hide_when_empty(plotted, f"var(--o-{name})")]
        for name in ("spark", "sparkp")
    }
    styles["empty"] = empty_style
    properties = {
        "o-spark": ("block", "none"),
        "o-sparkp": ("none", "block"),
        "o-empty": (f"{wide['empty']}px", f"{phone['empty']}px"),
    }
    height = view_field(f"return narrow() ? '{phone['card']}px' : '{wide['card']}px';")
    return fields, styles, properties, height


# JavaScript helpers for the expressions below: the theme tokens come as #rgb or #rrggbb
RGB = (
    "const hx = (h) => parseInt((h.length === 4 ? h.replace(/[0-9a-f]/gi, '$&$&') : h).slice(1), 16); "
    "const rgb = (h) => { const n = hx(h); return [n >> 16 & 255, n >> 8 & 255, n & 255]; }; "
    "const rgba = (token, a) => 'rgba(' + rgb(css_vars[token]).join(',') + ',' + a + ')'; "
)


def _ink(alpha: float) -> str:
    """Return the Plotly expression for the text color with an alpha.

    alpha: the opacity
    """
    return f"$ex (() => {{ {RGB}return rgba('primary-text-color', {alpha}); }})()"


def _paper(alpha: float) -> str:
    """Return the Plotly expression for the page background lifted 8 % towards the text color, with an alpha.

    alpha: the opacity
    """
    return (
        f"$ex (() => {{ {RGB}"
        "const bg = rgb(css_vars['primary-background-color']); const fg = rgb(css_vars['primary-text-color']); "
        f"return 'rgba(' + bg.map((c, i) => Math.round(c * 0.92 + fg[i] * 0.08)).join(',') + ',{alpha})'; }})()"
    )


def _rgba(token: str, light: float, dark: float) -> str:
    """Return the Plotly expression for a theme color with an alpha that depends on the mode.

    token: the color name, read as css_vars['<token>-color']
    light: the alpha in light mode
    dark: the alpha in dark mode
    """
    return (
        f"$ex (() => {{ {RGB}const p = hx(css_vars['primary-text-color']); const dark = {DARK}; "
        f"return rgba('{token}-color', dark ? {dark} : {light}); }})()"
    )


def _line_width() -> str:
    """Return the Plotly expression for the line width: 1.5 px in light mode, 2 px in dark mode."""
    return f"$ex (() => {{ {RGB}const p = hx(css_vars['primary-text-color']); return {DARK} ? 2 : 1.5; }})()"


WINDOW = 10
PERIOD_MS = 5 * 60 * 1000
# PAD and TRIM keep the curl out of the line ends (DASHBOARD.md, Graph smoothing). They share `vars`, which the card
# passes to every filter of a trace. k = WINDOW + 2: each centered average eats about half a window per side, so the two eat WINDOW, +2 is slack.
PAD = (
    "({xs, ys, vars}) => { delete vars.lo; if (xs.length < 2) return { xs, ys }; "
    f"const k = {WINDOW + 2}, dt = {PERIOD_MS}; xs = xs.slice(0, -1); ys = ys.slice(0, -1); "
    "vars.lo = +xs[0]; vars.hi = +xs[xs.length - 1]; "
    "const pre = Array.from({length: k}, (_, i) => new Date(vars.lo - (k - i) * dt)); "
    "const post = Array.from({length: k}, (_, i) => new Date(vars.hi + (i + 1) * dt)); "
    "return {xs: [...pre, ...xs, ...post], ys: [...Array(k).fill(ys[0]), ...ys, ...Array(k).fill(ys[ys.length - 1])]}; }"
)
TRIM = (
    "({xs, ys, vars}) => { if (vars.lo === undefined) return { xs, ys }; "
    "const keep = xs.map((x) => +x >= vars.lo && +x <= vars.hi); "
    "return {xs: xs.filter((_, i) => keep[i]), ys: ys.filter((_, i) => keep[i])}; }"
)


# the card sets a default hovertemplate that would override hoverinfo
# a hovertemplate makes Plotly ignore hoverinfo, so the time label at the x axis cannot be switched off. It uses
# the layout hoverlabel, so that one is made invisible and each hovered trace carries its own tooltip style
CLEAR = "rgba(0,0,0,0)"
NO_HOVER = {"hoverinfo": "skip", "hovertemplate": None}


def _stats(entity: str, **extra) -> dict:
    """Return a trace of the 5-minute mean statistics of an entity, smoothed twice.

    entity: the entity ID
    extra: more trace keys
    """
    trace = {
        "entity": entity,
        "mode": "lines",
        "statistic": "mean",
        "period": "5minute",
        "filters": [
            {"fn": PAD},
            *[{"sliding_window_moving_average": {"window_size": WINDOW, "centered": True}} for _ in range(2)],
            {"fn": TRIM},
        ],
        "showlegend": False,
    }
    trace.update(extra)
    return trace


def _line(entity: str, key: str, axis: str, fmt: str, *, factors: str | None = None) -> list[dict]:
    """Return the base, line and cap traces of one filled smooth line on its own autoscaled axis.

    An invisible base trace below (the fill goes down to it) and an invisible cap trace above
    place the line in the box. The line carries the hover, so the tooltip shows the drawn value and
    no extra trace stretches the axis.

    entity: the entity ID
    key: temperature or humidity
    axis: the Plotly axis name
    fmt: the d3 number format of the hover value
    factors: the key of FACTORS, the line's own key if omitted
    """
    token, light, fill, dark, dark_fill = PALETTE[key]
    span, below, above = FACTORS[factors or key]
    rng = "(Math.max(...ys) - Math.min(...ys) || 1)"
    base = _stats(
        entity,
        yaxis=axis,
        line={"width": 0},
        **NO_HOVER,
        y=f"$fn ({{ys}}) => ys.map(() => Math.min(...ys) - {rng} * {below / span:.3f})",
    )
    cap = _stats(
        entity,
        yaxis=axis,
        line={"width": 0},
        **NO_HOVER,
        y=f"$fn ({{ys}}) => ys.map(() => Math.max(...ys) + {rng} * {above / span:.3f})",
    )
    line = _stats(
        entity,
        yaxis=axis,
        fill="tonexty",
        hovertemplate=_hover(entity, token, fmt),
        hoverlabel=_hover_label(),
        line={
            "color": _rgba(token, light, dark),
            "width": _line_width(),
            "shape": "spline",
            "smoothing": SMOOTHING,
        },
        fillcolor=_rgba(token, fill, dark_fill),
    )
    return [base, line, cap]


def _unit(entity: str) -> str:
    """Return the JavaScript expression for the unit of an entity, empty while it is unknown.

    entity: the entity ID
    """
    return f"(hass.states['{entity}']?.attributes.unit_of_measurement ?? '')"


def _hover_label() -> dict:
    """Return the box style of a tooltip: the card color lifted towards the text, in the theme font."""
    paper = _paper(0.88)
    return {
        "bgcolor": paper,
        "bordercolor": paper,
        "font": {
            "family": "$ex css_vars['font-family']",
            "size": 12,
            "color": "$ex css_vars['primary-text-color']",
        },
    }


def _hover(entity: str, token: str, fmt: str, label: str = "") -> str:
    """Return the hover text of a trace: a dot in the line color, an optional label, the value and the unit.

    entity: the entity ID, for the unit
    token: the color name of the dot
    fmt: the d3 number format of the value
    label: a text before the value
    """
    lead = f"{label} " if label else ""
    return (
        f"$ex (() => {{ {RGB}const dot = rgba('{token}-color', 0.9); "
        f'return `<span style="color:${{dot}}">\u25cf</span> {lead}%{{y:{fmt}}} ${{{_unit(entity)}}}<extra></extra>`; }})()'
    )


def _y_axis(layout: dict, axis: str, entity: str, side: str = "left", fmt: str = "~f") -> None:
    """Show the ticks of a y axis in the unit of its entity, with room for the labels beside the plot.

    The grid follows the left axis only. The title is emptied because the card adds one with the unit, and the
    line and the tick marks are switched off because the card draws them. The right axis shares the ticks of the
    left one (card default), so its values are not round and need a fixed format.

    layout: the Plotly layout, changed in place
    axis: yaxis or yaxis2
    entity: the entity whose unit is the tick suffix
    side: left or right
    fmt: the d3 number format of the ticks
    """
    layout[axis] = {
        **layout[axis],
        "visible": True,
        "side": side,
        "showticklabels": True,
        "nticks": 3,
        "tickformat": fmt,
        "ticksuffix": f"$ex {_unit(entity)}",
        "ticklabelstandoff": 4,
        "ticks": "",
        "showline": False,
        "tickfont": {"size": 10, "color": _ink(0.8)},
        "showgrid": side == "left",
        "gridcolor": _ink(0.07),
        "title": {"text": ""},
    }
    layout["margin"]["l" if side == "left" else "r"] = 38


def _layout(geometry: dict, humidity_axis: bool, autorange_x: bool = True) -> dict:
    """Return the Plotly layout of a hero graph.

    geometry: one entry of GEOMETRY or STATION_GEOMETRY
    humidity_axis: whether a hidden second y axis is needed
    autorange_x: whether the x axis fits the first and last statistic (lines run edge to edge)
    """
    hidden = {
        "visible": False,
        "fixedrange": True,
        "showgrid": False,
        "zeroline": False,
    }
    layout = {
        "height": geometry["height"],
        "margin": {"t": 0, "l": 0, "r": 0, "b": geometry["bottom"]},
        "paper_bgcolor": "rgba(0,0,0,0)",
        "plot_bgcolor": "rgba(0,0,0,0)",
        "showlegend": False,
        "xaxis": {
            "showgrid": False,
            "zeroline": False,
            "fixedrange": True,
            "tickformat": "%H:%M",
            "tickfont": {"size": 11, "color": _ink(0.8)},
            "ticks": "",
            "showline": False,
        },
        "yaxis": {**hidden, "autorange": True},
        "hovermode": "x",
        "dragmode": False,
        "hoverlabel": {"bgcolor": CLEAR, "bordercolor": CLEAR, "font": {"color": CLEAR}},
    }
    if geometry["wide"]:
        layout["xaxis"]["dtick"] = 3 * 3600 * 1000
    else:
        layout["xaxis"]["nticks"] = 5
    if autorange_x:
        layout["xaxis"]["autorange"] = True
    if humidity_axis:
        layout["yaxis2"] = {
            **hidden,
            "overlaying": "y",
            "side": "right",
            "autorange": True,
        }
    return layout


def _card(entities: list[dict], layout: dict) -> dict:
    """Return the Plotly card for traces and a layout.

    entities: the traces
    layout: the Plotly layout
    """
    return {
        "type": "custom:plotly-graph",
        "hours_to_show": 24,
        "refresh_interval": 300,
        "entities": entities,
        "config": {"displayModeBar": False, "responsive": True},
        "layout": layout,
    }


def station_graph(entity: str, geometry: dict) -> dict:
    """Return the Plotly card with one outdoor temperature line, 24 hours.

    entity: the temperature entity
    geometry: one entry of STATION_GEOMETRY
    """
    layout = _layout(geometry, False)
    _y_axis(layout, "yaxis", entity)
    return _card(_line(entity, "temperature", "y", ".1f", factors="single"), layout)


def energy_graph(own: str, imported: str, exported: str, height: int = 152) -> dict:
    """Return the Plotly card of the house consumption, 24 hours.

    Solar own use sits at the bottom, grid import on top of it, together the house power; the
    export is mirrored below the zero line in its own stack group (one group would stack the
    negative values onto the positive ones). The hover shows the stacked values: the grid line is the
    house power, the export is negative.

    own: the solar own use power entity
    imported: the grid import power entity
    exported: the grid export power entity
    height: the plot height in pixels
    """
    traces = []
    for entity, key, group, fill, label in (
        (own, "solar", "pos", "tozeroy", "solar"),
        (imported, "grid", "pos", "tonexty", "house"),
        (exported, "export", "neg", "tozeroy", "export"),
    ):
        token, light, fill_light, dark, fill_dark = ENERGY_PALETTE[key]
        trace = {
            "entity": entity,
            "name": key,
            "mode": "lines",
            "stackgroup": group,
            "fill": fill,
            "line": {
                "color": _rgba(token, light, dark),
                "width": _line_width(),
                "shape": "linear",
            },
            "fillcolor": _rgba(token, fill_light, fill_dark),
            "hovertemplate": _hover(entity, token, ".0f", label),
            "hoverlabel": _hover_label(),
            "showlegend": False,
            "statistic": "mean",
            "period": "5minute",
        }
        if key == "export":
            trace["filters"] = [{"multiply": -1}]
        traces.append(trace)
    layout = _layout({"height": height, "bottom": 22, "wide": True}, False, autorange_x=False)
    layout["margin"] = {"t": 6, "l": 0, "r": 0, "b": 22}
    layout["yaxis"].update(
        {
            "zeroline": True,
            "zerolinewidth": 1,
            "zerolinecolor": _ink(0.1),
        }
    )
    return _card(traces, layout)


def hub_graph(entity: str, height: int = 152) -> dict:
    """Return the Plotly card with one power line, 24 hours, in the geometry of the Energy hero.

    entity: the power entity
    height: the plot height in pixels
    """
    layout = _layout({"height": height, "bottom": 22, "wide": True}, False)
    layout["margin"] = {"t": 6, "l": 0, "r": 0, "b": 22}
    _y_axis(layout, "yaxis", entity)
    return _card(_line(entity, "tech", "y", ".0f", factors="single"), layout)


def room_graph(temperature: str, humidity: str, geometry: dict) -> dict:
    """Return the Plotly card with the temperature and the humidity of a room, 24 hours.

    temperature: the temperature entity
    humidity: the humidity entity (on a hidden second axis)
    geometry: one entry of GEOMETRY
    """
    traces = _line(temperature, "temperature", "y", ".1f") + _line(humidity, "humidity", "y2", ".0f")
    layout = _layout(geometry, True)
    _y_axis(layout, "yaxis", temperature)
    _y_axis(layout, "yaxis2", humidity, "right", ".0f")
    return _card(traces, layout)


def empty_field(entities: list[str], geometry: dict) -> tuple[str, list[dict]]:
    """Return the field template and style of the quiet text shown when no entity has a usable state.

    Plotly cannot say "no data" itself. The field sits absolutely in the plot area, because a grid
    item without its own area would add implicit rows.

    entities: the plotted entities
    geometry: the CSS height of the box (empty), the legend strip (lift) and the x axis strip (bottom)
    """
    ids = json.dumps(entities)
    body = (
        f"const st = {ids}.map((e) => S(e)); const none = st.every((v) => v === undefined); "
        f"const bad = st.every({UNUSABLE}); "
        f'const msg = (t) => `<div style="height:{geometry["empty"]};display:flex;align-items:center;'
        'justify-content:center;font-size:11px;color:var(--secondary-text-color)">${t}</div>`; '
        "return none ? msg('No history yet') : (bad ? msg('History unavailable') : '');"
    )
    style = [
        {"position": "absolute"},
        {"left": "0"},
        {"bottom": f"{geometry['lift'] + geometry['bottom']}px"},
        {"width": "100%"},
        {"pointer-events": "none"},
    ]
    return body, style


def hide_when_empty(entities: list[str], shown: str = "block") -> dict:
    """Return the display style that hides the Plotly field with no data, it would print 00:00 ticks.

    entities: the plotted entities
    shown: the display value with data
    """
    body = f"return {json.dumps(entities)}.map((e) => S(e)).every({UNUSABLE}) ? 'none' : '{shown}';"
    return {"display": view_field(body)}


def hero_card(
    label: str,
    big: str,
    sub: str,
    graph: dict,
    plotted: list[str],
    entity: str,
) -> dict:
    """Return a hero card: a label, a big value, a sub line and a Plotly graph with an empty state.

    label: the JavaScript body of the label
    big: the JavaScript body of the big value
    sub: the JavaScript body of the line below it
    graph: the Plotly card of the graph
    plotted: the plotted entity IDs, which decide the empty state
    entity: the entity the card is bound to
    """
    empty_body, empty_style = empty_field(plotted, {"empty": "128px", "lift": 0, "bottom": 28})
    secondary = [
        {"justify-self": "start"},
        {"font-size": "13px"},
        {"color": "var(--secondary-text-color)"},
    ]
    styles = {
        "label": secondary + [{"padding": "16px 0 0 24px"}],
        "big": [
            {"justify-self": "start"},
            {"font-size": view_field("return narrow() ? '44px' : '56px';")},
            {"font-weight": "700"},
            {"line-height": "1.05"},
            {"padding": "4px 0 0 24px"},
            {"color": "var(--primary-text-color)"},
            {"white-space": "nowrap"},
        ],
        "sub": secondary + [{"padding": "4px 0 0 24px"}],
        "plot": PLOT_STYLE + [{"padding": "0 0 4px 0"}, hide_when_empty(plotted)],
        "empty": empty_style,
    }
    card = button_card(
        {"label": label, "big": big, "sub": sub, "plot": {"card": graph}, "empty": empty_body},
        [
            {"grid-template-areas": '"label" "big" "sub" "plot"'},
            {"grid-template-columns": "1fr"},
            {"grid-template-rows": "auto auto auto 1fr"},
            {"align-items": "start"},
        ],
        card_styles=[
            {"padding": "0"},
            {"overflow": "hidden"},
            {"height": view_field("return narrow() ? '270px' : '286px';")},
        ],
        field_styles=styles,
        entity=entity,
    )
    card["grid_options"] = {"columns": "full"}
    return card
