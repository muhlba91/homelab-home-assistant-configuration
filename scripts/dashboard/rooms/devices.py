"""The builders of every device kind: the cards of a room page and the rows of its Status table."""

from collections.abc import Callable
from dataclasses import dataclass

from dashboard.rooms.controls import media_card, toggle_card, washer_card

VACUUM_ROW = "return P.vacuumRow();"
PRINTER_ROW = "return P.printerRow();"


@dataclass(frozen=True)
class DeviceKind:
    """What a device kind adds to a room page: cards in the card rows, a Status table row, or both.

    card: builds the card of a device from the room and the device
    row: builds the (JavaScript body, tap entity) of a Status table row from the device
    """

    card: Callable[[dict, dict], dict] | None = None
    row: Callable[[dict], tuple[str, str]] | None = None


def vacuum_row(device: dict) -> tuple[str, str]:
    """Return the Status table row of a vacuum.

    device: the vacuum device
    """
    return VACUUM_ROW, device["entity"]


def printer_row(device: dict) -> tuple[str, str]:
    """Return the Status table row of a printer.

    device: the printer device
    """
    return PRINTER_ROW, device["status"]


DEVICE_KINDS: dict[str, DeviceKind] = {
    "washer": DeviceKind(card=washer_card),
    "media": DeviceKind(card=media_card),
    "toggle": DeviceKind(card=toggle_card),
    "vacuum": DeviceKind(row=vacuum_row),
    "printer": DeviceKind(row=printer_row),
}
