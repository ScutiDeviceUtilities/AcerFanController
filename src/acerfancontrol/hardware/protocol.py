"""The number format of Acer's gaming firmware calls. Pure functions; facts and sources are in the spec, section 2."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

GET_INFO = "GetGamingSysInfo"
SET_BEHAVIOR = "SetGamingFanBehavior"
GET_BEHAVIOR = "GetGamingFanBehavior"
SET_SPEED = "SetGamingFanSpeed"
GET_MISC = "GetGamingMiscSetting"
SET_LED = "SetGamingLED"
SET_KEYBOARD = "SetGamingKBBacklight"
SET_ZONE = "SetGamingRgbKb"

SUPPORTED_SENSORS = 0x00
PERFORMANCE_MODE = 0x0B
# With SetGamingMiscSetting absent, no performance mode or overclock can be written.
ALLOWED = frozenset({GET_INFO, SET_BEHAVIOR, GET_BEHAVIOR, SET_SPEED, GET_MISC, SET_LED, SET_KEYBOARD, SET_ZONE})

Color = tuple[int, int, int]  # red, green, blue, 0-255
# From left to right, in two halves.
HALVES = ((1, 2), (4, 8))
# Bit 3: the keyboard. Bits 40-43: its zones.
ZONES_ON = (0x08 | 0x0F << 40).to_bytes(12, "little")
# Effect 0 (still), speed 0, brightness 100. Each colour is dimmed instead, which is proven on the AN515-58.
STILL_LIGHT = bytes([0, 0, 100, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0])
# The only input each of these may get.
FIXED_INPUTS: dict[str, int | bytes] = {GET_MISC: PERFORMANCE_MODE, SET_LED: ZONES_ON, SET_KEYBOARD: STILL_LIGHT}

MODE_NAMES = {0: "Quiet", 1: "Balanced", 4: "Performance", 5: "Turbo", 6: "Eco"}

STEP = 10
LEAST_EXTRA = 30


class FanControlError(Exception):
    """The firmware can't be reached or refused a call."""


class Sensor(IntEnum):
    CPU_TEMP = 1
    CPU_FAN = 2
    GPU_FAN = 6
    GPU_TEMP = 10


class FanMode(IntEnum):
    AUTO = 1
    MAX = 2
    CUSTOM = 3


@dataclass(frozen=True)
class Fan:
    name: str
    sensor: Sensor
    bit: int
    speed_id: int


FANS = (Fan("CPU fan", Sensor.CPU_FAN, 0, 1), Fan("GPU fan", Sensor.GPU_FAN, 3, 4))


def is_allowed(method: str, value: int | bytes) -> bool:
    return method in ALLOWED and value == FIXED_INPUTS.get(method, value)


def succeeded(answer: int) -> bool:
    return answer & 0xFF == 0


def sensor_input(sensor: Sensor) -> int:
    return 0x01 | sensor << 8


def sensor_value(answer: int) -> int:
    return answer >> 8 & 0xFFFF


def supported_sensors(answer: int) -> set[Sensor]:
    return {sensor for sensor in Sensor if answer >> 24 & 1 << (sensor - 1)}


def behavior_input(fans: list[Fan], mode: FanMode) -> int:
    return sum(1 << fan.bit | mode << (16 + 2 * fan.bit) for fan in fans)


def behavior_query(fan: Fan) -> int:
    return 1 << fan.bit


def behavior_value(answer: int, fan: Fan) -> int:
    return answer >> (8 + 2 * fan.bit) & 0x3


def speed_input(fan: Fan, pct: int) -> int:
    return fan.speed_id | pct << 8


def zone_input(zone: int, color: Color) -> bytes:
    return bytes([zone, *color])


def misc_value(answer: int) -> int:
    return answer >> 8 & 0xFF


def extra_step(pct: float) -> int:
    """The nearest value the firmware knows. 1-29 % is never sent: on a model where the number is the fan's real
    speed, the fan would almost stop."""
    nearest = int(pct + STEP / 2) // STEP * STEP
    return max(nearest, LEAST_EXTRA) if nearest else 0
