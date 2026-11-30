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
# pixels: card height, plot height, strip for the legend, x axis strip, height of the empty-state box
GEOMETRY = {
    False: {"card": 316, "height": 163, "lift": 26, "bottom": 16, "empty": 147},
    True: {"card": 258, "height": 94, "lift": 26, "bottom": 16, "empty": 78},
}
# the Garden's outdoor station heroes, one temperature line each
STATION_GEOMETRY = {
    False: {"card": 262, "height": 116, "lift": 8, "bottom": 16, "empty": 100},
    True: {"card": 254, "height": 108, "lift": 8, "bottom": 16, "empty": 92},
}
PLOT_STYLE = [
    {"width": "100%"},
    {"align-self": "end"},
    {"pointer-events": "none"},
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


def _tick_color() -> str:
    """Return the Plotly expression for the legend gray of the axis labels."""
    return (
        "$ex (() => { const n = parseInt(css_vars['primary-text-color'].slice(1), 16); "
        "return 'rgba(' + [n >> 16 & 255, n >> 8 & 255, n & 255].join(',') + ',0.8)'; })()"
    )


def _rgba(token: str, light: float, dark: float) -> str:
    """Return the Plotly expression for a theme color with an alpha that depends on the mode.

    token: the color name, read as css_vars['<token>-color']
    light: the alpha in light mode
    dark: the alpha in dark mode
    """
    return (
        "$ex (() => { const hx = (v) => parseInt(v.slice(1), 16); "
        f"const p = hx(css_vars['primary-text-color']); const dark = {DARK}; "
        f"const n = hx(css_vars['{token}-color']); "
        f"return 'rgba(' + [n >> 16 & 255, n >> 8 & 255, n & 255].join(',') + ',' + (dark ? {dark} : {light}) + ')'; }})()"
    )


def _line_width() -> str:
    """Return the Plotly expression for the line width: 1.5 px in light mode, 2 px in dark mode."""
    return (
        f"$ex (() => {{ const p = parseInt(css_vars['primary-text-color'].slice(1), 16); return {DARK} ? 2 : 1.5; }})()"
    )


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
            {
                "sliding_window_moving_average": {
                    "window_size": 10,
                    "extended": True,
                    "centered": True,
                }
            }
            for _ in range(2)
        ],
        "hoverinfo": "skip",
        "showlegend": False,
    }
    trace.update(extra)
    return trace


def _line(entity: str, key: str, axis: str, factors: str | None = None) -> list[dict]:
    """Return the base, line and cap traces of one filled smooth line on its own autoscaled axis.

    An invisible base trace below (the fill goes down to it) and an invisible cap trace above
    place the line in the box.

    entity: the entity ID
    key: temperature or humidity
    axis: the Plotly axis name
    factors: the key of FACTORS, the line's own key if omitted
    """
    token, light, fill, dark, dark_fill = PALETTE[key]
    span, below, above = FACTORS[factors or key]
    rng = "(Math.max(...ys) - Math.min(...ys) || 1)"
    base = _stats(
        entity,
        yaxis=axis,
        line={"width": 0},
        y=f"$fn ({{ys}}) => ys.map(() => Math.min(...ys) - {rng} * {below / span:.3f})",
    )
    cap = _stats(
        entity,
        yaxis=axis,
        line={"width": 0},
        y=f"$fn ({{ys}}) => ys.map(() => Math.max(...ys) + {rng} * {above / span:.3f})",
    )
    line = _stats(
        entity,
        yaxis=axis,
        fill="tonexty",
        line={
            "color": _rgba(token, light, dark),
            "width": _line_width(),
            "shape": "spline",
            "smoothing": SMOOTHING,
        },
        fillcolor=_rgba(token, fill, dark_fill),
    )
    return [base, line, cap]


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
            "nticks": 5,
            "tickfont": {"size": 11, "color": _tick_color()},
            "ticks": "",
            "showline": False,
        },
        "yaxis": {**hidden, "autorange": True},
    }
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
        "config": {"displayModeBar": False, "staticPlot": True, "responsive": True},
        "layout": layout,
    }


def station_graph(entity: str, geometry: dict) -> dict:
    """Return the Plotly card with one outdoor temperature line, 24 hours.

    entity: the temperature entity
    geometry: one entry of STATION_GEOMETRY
    """
    return _card(_line(entity, "temperature", "y", "single"), _layout(geometry, False))


def energy_graph(own: str, imported: str, exported: str, height: int = 152) -> dict:
    """Return the Plotly card of the house consumption, 24 hours.

    Solar own use sits at the bottom, grid import on top of it, together the house power; the
    export is mirrored below the zero line in its own stack group (one group would stack the
    negative values onto the positive ones).

    own: the solar own use power entity
    imported: the grid import power entity
    exported: the grid export power entity
    height: the plot height in pixels
    """
    traces = []
    for entity, key, group, fill in (
        (own, "solar", "pos", "tozeroy"),
        (imported, "grid", "pos", "tonexty"),
        (exported, "export", "neg", "tozeroy"),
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
            "hoverinfo": "skip",
            "showlegend": False,
            "statistic": "mean",
            "period": "5minute",
        }
        if key == "export":
            trace["filters"] = [{"multiply": -1}]
        traces.append(trace)
    layout = _layout({"height": height, "bottom": 22}, False, autorange_x=False)
    layout["margin"] = {"t": 6, "l": 0, "r": 0, "b": 22}
    layout["yaxis"].update(
        {
            "zeroline": True,
            "zerolinewidth": 1,
            "zerolinecolor": "$ex css_vars['divider-color']",
        }
    )
    return _card(traces, layout)


def hub_graph(entity: str, height: int = 152) -> dict:
    """Return the Plotly card with one power line, 24 hours, in the geometry of the Energy hero.

    entity: the power entity
    height: the plot height in pixels
    """
    layout = _layout({"height": height, "bottom": 22}, False)
    layout["margin"] = {"t": 6, "l": 0, "r": 0, "b": 22}
    return _card(_line(entity, "tech", "y", "single"), layout)


def room_graph(temperature: str, humidity: str, geometry: dict) -> dict:
    """Return the Plotly card with the temperature and the humidity of a room, 24 hours.

    temperature: the temperature entity
    humidity: the humidity entity (on a hidden second axis)
    geometry: one entry of GEOMETRY
    """
    return _card(
        _line(temperature, "temperature", "y") + _line(humidity, "humidity", "y2"),
        _layout(geometry, True),
    )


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
    entity: the entity a tap opens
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
        tap={"action": "more-info"},
        entity=entity,
    )
    card["grid_options"] = {"columns": "full"}
    return card
