"""Lay out a room page: the rows of cards and the sections around them."""

import json
from dataclasses import dataclass, field

from dashboard.cards import (
    NARROW,
    WIDE,
    cell,
    greeting_section,
)
from dashboard.rooms.climate import ac_card, hero_card, station_hero
from dashboard.rooms.common import page_prefix
from dashboard.rooms.controls import light_card, shutter_card
from dashboard.rooms.devices import DEVICE_KINDS
from dashboard.rooms.tables import power_table, status_table
from dashboard.themes import PAGE_NAME, section_theme_name

# the order of the card kinds on a room page; a kind is a device kind with cards, "light" or "shutter"
CARD_ORDER = ("washer", "media", "light", "shutter", "toggle")
# the washer card spans two of the three slots of a row
SLOTS = {"washer": 2}


def _slots(items: list[tuple]) -> int:
    """Return how many of the three slots of a row the (kind, value) items fill.

    items: the (kind, value) items
    """
    return sum(SLOTS.get(kind, 1) for kind, _ in items)


def rows_of(kinds: list[list[tuple]]) -> list[list[tuple]]:
    """Fill rows of three cards; the next kind sits beside only if it fits completely into the free slots.

    kinds: lists of (kind, value) items, one list per card kind in display order
    """
    rows: list[list[tuple]] = []
    current: list[tuple] = []
    for cards in kinds:
        if not cards:
            continue
        position = _slots(current) % 3
        if position != 0 and (3 - position) < _slots(cards):
            rows.append(current)
            current = []
        current += cards
        while _slots(current) >= 3:
            size = 1
            while _slots(current[:size]) < 3:
                size += 1
            rows.append(current[:size])
            current = current[size:]
    if current:
        rows.append(current)
    return rows


@dataclass
class CardRow:
    """One row of cards of a room page.

    cards: the cards of the row in display order
    phones: the phone copies of the row's lights, shown in the first phone row
    first_shutter: the position of the first shutter card, none without one
    """

    cards: list[dict]
    phones: list[dict] = field(default_factory=list)
    first_shutter: int | None = None


def _card_row(room: dict, row: list[tuple]) -> CardRow:
    """Return the cards of one row and the phone copies of its lights.

    room: a room of the config
    row: the (kind, value) items of the row
    """
    group = [v for k, v in row if k == "shutter"]
    result = CardRow([])
    for kind, value in row:
        if kind == "light":
            card = light_card(room, value)
        elif kind == "shutter":
            if result.first_shutter is None:
                result.first_shutter = len(result.cards)
            card = shutter_card(room, value, group)
        else:
            card = DEVICE_KINDS[kind].card(room, value)
        # a third of the 36 columns of a tablet per slot; HA clamps the washer to the full 12 columns of a phone
        card["grid_options"] = {"columns": 12 * SLOTS.get(kind, 1)}
        result.cards.append(card)
    lights = [k for k, e in enumerate(row) if e[0] == "light"]
    for k in lights:
        result.cards[k]["visibility"] = [{"condition": "screen", "media_query": WIDE}]
    for k in lights:
        copy = light_card(room, row[k][1], half=True)
        copy["visibility"] = [{"condition": "screen", "media_query": NARROW}]
        copy["grid_options"] = {"columns": 6}
        result.phones.append(copy)
    return result


def card_sections(room: dict) -> list[dict]:
    """Return one section per row of cards, with the phone copies of the lights.

    The phone copies of all lights sit in the first row that has lights, before its first shutter.

    room: a room of the config
    """
    devices = room.get("devices", [])
    washers = [d for d in devices if d["kind"] == "washer"]
    items = {
        "washer": [("washer", d) for d in washers],
        "media": [("media", d) for d in devices if d["kind"] == "media"],
        "light": [("light", i) for i in range(len(room.get("lights", [])))],
        "shutter": [("shutter", i) for i in range(len(room.get("shutters", [])))],
        "toggle": [("toggle", d) for d in devices if d["kind"] == "toggle"],
    }
    rows = [_card_row(room, row) for row in rows_of([items[kind] for kind in CARD_ORDER])]
    phones = [copy for row in rows for copy in row.phones]
    first = next((row for row in rows if row.phones), None)
    if first:
        at = len(first.cards) if first.first_shutter is None else first.first_shutter
        first.cards[at:at] = phones
    if len(phones) % 2 == 1:
        phones[-1]["grid_options"] = {"columns": 12}
    theme = section_theme_name("rooms")
    return [{"type": "grid", "column_span": 3, "theme": theme, "cards": row.cards} for row in rows]


def room_view(config: dict, room: dict) -> dict:
    """Return the view of one room page.

    config: a validated config
    room: a room of the config
    """
    theme = section_theme_name("rooms")
    sections = [
        greeting_section(
            config,
            page_prefix(room) + "return bandSmall(this, eyebrow(P.rc.name));",
            page_prefix(room) + "return bandHead(this, P.headline(C.empty));",
            json.dumps(room["name"]),
        )
    ]
    if room.get("climate") and not room.get("outdoor"):
        sections.append(
            {
                "type": "grid",
                "column_span": 3,
                "theme": theme,
                "cards": [hero_card(room)],
            }
        )
    if room.get("outdoor"):
        heroes = [station_hero(config, i) for i in range(len(config["outdoor"]))]
        sections.append({"type": "grid", "column_span": 3, "theme": theme, "cards": heroes})
    sections += card_sections(room)
    if room.get("ac"):
        sections.append(cell("Air conditioner", ac_card(room), theme))
    if room.get("plugs"):
        sections.append(cell("Power", power_table(room), theme))
    sections.append(cell("Status", status_table(room), theme))
    return {
        "title": room["name"],
        "path": room["id"],
        "icon": room["icon"],
        "theme": PAGE_NAME,
        "type": "sections",
        "max_columns": 3,
        "sections": sections,
    }
