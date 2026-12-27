"""Colours the four-zone keyboard of an Acer laptop."""

from __future__ import annotations

import logging

from . import protocol
from .fans import Firmware
from .protocol import Color, FanControlError

log = logging.getLogger(__name__)


class AcerKeyboard:
    def __init__(self, firmware: Firmware) -> None:
        self._firmware = firmware

    def light_up(self) -> None:
        """One still colour per zone, in place of an effect."""
        try:
            self._write(protocol.SET_LED, protocol.ZONES_ON)
        except FanControlError as error:
            log.info("No switches for the keyboard zones: %s", error)  # some models have none
        self._write(protocol.SET_KEYBOARD, protocol.STILL_LIGHT)

    def paint(self, half: int, color: Color) -> None:
        """Half 0 is the left one, half 1 the right one."""
        for zone in protocol.HALVES[half]:
            self._write(protocol.SET_ZONE, protocol.zone_input(zone, color))

    def _write(self, method: str, value: bytes) -> None:
        answer = self._firmware.call(method, value)
        if not protocol.succeeded(answer):
            raise FanControlError(f"The firmware refused {method} (status {answer & 0xFF}).")
