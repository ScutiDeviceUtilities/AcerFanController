"""Finds, reads and sets the fans of an Acer laptop."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from . import protocol
from .laptop import bios_version, model_name
from .protocol import FANS, Fan, FanControlError, FanMode, Sensor

MAX_PLAUSIBLE_TEMP_C = 150


class Firmware(Protocol):
    def call(self, method: str, value: int | bytes) -> int: ...

    def close(self) -> None: ...


@dataclass(frozen=True)
class Reading:
    cpu_temp: int
    gpu_temp: int | None  # None: the GPU is off, or gives no reading
    rpms: list[int]

    @property
    def hottest(self) -> int:
        return max(self.cpu_temp, self.gpu_temp or 0)


class AcerFans:
    def __init__(self, firmware: Firmware) -> None:
        self._firmware = firmware
        self._fans: list[Fan] = []

    def find_fans(self) -> list[str]:
        """Names of the fans. Connects again after a failure: at boot Windows may be ready later than we are."""
        try:
            self._fans = self._listed_fans()
        except FanControlError:
            self._firmware.close()
            raise
        if not self._fans:
            raise FanControlError("Acer's firmware reports no fans.")
        return [fan.name for fan in self._fans]

    def read(self) -> Reading:
        cpu = self._sensor(Sensor.CPU_TEMP)
        if cpu is None or not 0 < cpu <= MAX_PLAUSIBLE_TEMP_C:
            raise FanControlError(f"No usable CPU temperature: {cpu}")
        gpu = self._sensor(Sensor.GPU_TEMP)
        rpms = [self._sensor(fan.sensor) for fan in self._fans]
        if None in rpms:
            raise FanControlError("The firmware gave no fan speed.")
        return Reading(cpu, gpu if gpu and gpu <= MAX_PLAUSIBLE_TEMP_C else None, [rpm or 0 for rpm in rpms])

    def set_speed(self, index: int, pct: int) -> None:
        """Extra speed over the firmware's own: 0 is automatic, 100 is the fan's maximum."""
        if not 0 <= pct <= 100:
            raise ValueError(f"pct must be 0-100, got {pct}")
        fan = self._fans[index]
        if pct in (0, 100):
            return self._set_mode([fan], FanMode.MAX if pct else FanMode.AUTO)
        # Before and after: some firmware forgets the speed when the mode changes, some runs the old one at once.
        self._write(protocol.SET_SPEED, protocol.speed_input(fan, pct))
        self._set_mode([fan], FanMode.CUSTOM)
        try:
            self._write(protocol.SET_SPEED, protocol.speed_input(fan, pct))
        except FanControlError:
            self._set_mode([fan], FanMode.AUTO)
            raise

    def set_auto(self) -> None:
        """Give every fan back to the firmware, and check that it took them."""
        if not self._fans:
            self.find_fans()
        self._set_mode(self._fans, FanMode.AUTO)
        for fan in self._fans:
            answer = self._firmware.call(protocol.GET_BEHAVIOR, protocol.behavior_query(fan))
            if protocol.succeeded(answer) and protocol.behavior_value(answer, fan) != FanMode.AUTO:
                raise FanControlError(f"The {fan.name} did not return to automatic control.")

    def report(self) -> dict[str, Any]:
        """What the firmware answers, for the Hardware page. Only reads; holds nothing that names the user or the PC."""
        queries = [("Supported sensors", protocol.GET_INFO, protocol.SUPPORTED_SENSORS)]
        queries += [(sensor.name, protocol.GET_INFO, protocol.sensor_input(sensor)) for sensor in Sensor]
        queries += [(f"{fan.name} mode", protocol.GET_BEHAVIOR, protocol.behavior_query(fan)) for fan in FANS]
        queries += [("Performance mode", protocol.GET_MISC, protocol.PERFORMANCE_MODE)]
        answers: dict[str, int] = {}
        error = ""
        for title, method, value in queries:
            try:
                answers[title] = self._firmware.call(method, value)
            except FanControlError as failure:
                error = error or str(failure)
        return {
            "model": model_name(),
            "bios": bios_version(),
            "error": error,
            "fans": [fan.name for fan in self._fans],
            "performanceMode": _performance_mode(answers.get("Performance mode")),
            "answers": [{"name": title, "raw": f"0x{answer:X}"} for title, answer in answers.items()],
        }

    def close(self) -> None:
        self._firmware.close()

    def _listed_fans(self) -> list[Fan]:
        answer = self._firmware.call(protocol.GET_INFO, protocol.SUPPORTED_SENSORS)
        listed = protocol.supported_sensors(answer) if protocol.succeeded(answer) else set()
        if listed:
            return [fan for fan in FANS if fan.sensor in listed]
        # Older firmware has no list; a fan that never turns there can't be told from a missing one.
        return [fan for fan in FANS if self._sensor(fan.sensor)]

    def _sensor(self, sensor: Sensor) -> int | None:
        answer = self._firmware.call(protocol.GET_INFO, protocol.sensor_input(sensor))
        return protocol.sensor_value(answer) if protocol.succeeded(answer) else None

    def _set_mode(self, fans: list[Fan], mode: FanMode) -> None:
        self._write(protocol.SET_BEHAVIOR, protocol.behavior_input(fans, mode))

    def _write(self, method: str, value: int) -> None:
        answer = self._firmware.call(method, value)
        if not protocol.succeeded(answer):
            raise FanControlError(f"The firmware refused {method} (status {answer & 0xFF}).")


def _performance_mode(answer: int | None) -> str:
    if answer is None or not protocol.succeeded(answer):
        return ""
    value = protocol.misc_value(answer)
    return protocol.MODE_NAMES.get(value, f"Unknown ({value})")
