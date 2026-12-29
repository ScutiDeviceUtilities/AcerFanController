"""Controls the fans without Qt. One thread owns every firmware call.

When in doubt the fans go back to Acer's firmware: at start, at stop, on a crash,
and when the temperature can't be read.
"""

from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import Future
from dataclasses import asdict
from functools import partial
from pathlib import Path
from typing import Any, Callable, Protocol

from ..config import Mode
from ..hardware.fans import Reading
from ..hardware.protocol import FanControlError, extra_step
from ..lighting import Lighting
from .jobs import JobQueue
from .keyboard_light import Keyboard, KeyboardLight
from .range_test import Phase, RangeTest
from .settings import EngineSettings

log = logging.getLogger(__name__)

MAX_FAILED_POLLS = 3
CONNECT_RETRY_S = 5.0
# Acer's own software may write over our speeds.
REPEAT_S = 30.0
# A poll this late means the PC slept, and the firmware may have forgotten our speeds.
SLEEP_GAP_S = 10.0
HAND_BACK_TRIES = 3
TEST_POLL_MS = 1000
TEST_FAILED = "The fan speeds could not be detected, so the range was not changed."


class Fans(Protocol):
    def find_fans(self) -> list[str]: ...

    def read(self) -> Reading: ...

    def set_speed(self, index: int, pct: int) -> None: ...

    def set_auto(self) -> None: ...

    def report(self) -> dict[str, Any]: ...


class FanEngine:
    def __init__(
        self,
        fans: Fans,
        keyboard: Keyboard,
        config_path: Path,
        on_event: Callable[[str, dict], None],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._fans = fans
        self._settings = EngineSettings(config_path)
        self._on_event = on_event
        self._clock = clock

        self._ready = False
        self._mode = Mode.AUTOMATIC
        self._preset: str | None = None
        self._reading: Reading | None = None
        self._names: list[str] = []
        self._rpms: list[int] = []
        self._targets: dict[int, int] = {}  # wanted % per fan
        self._pending: dict[int, int] = {}  # newest % per fan, not sent yet
        self._auto_due = True  # set_auto still has to succeed
        self._test: RangeTest | None = None
        self._curve = self._settings.new_curve()
        self._light = KeyboardLight(keyboard, clock)
        self._failed_polls = 0
        self._error = ""  # cleared by the next good poll
        self._notice = ""  # stays until the next mode change
        self._next_poll = clock()
        self._next_repeat = clock() + REPEAT_S

        self._jobs = JobQueue()
        self._wake = threading.Event()
        self._stopping = threading.Event()
        self.beats = 0  # changes while the engine thread is alive
        self._state = self._build_state()

        self._methods: dict[str, Callable[..., Any]] = {
            "report": fans.report,
            "set_mode": self._set_mode,
            "set_speed": self._set_speed,
            "apply_preset": self._apply_preset,
            "save_preset": self._save_preset,
            "delete_preset": self._delete_preset,
            "set_curve": self._set_curve,
            "set_poll": self._set_poll,
            "set_rpm_range": self._set_rpm_range,
            "detect_rpm": self._detect_rpm,
            "set_lighting": self._set_lighting,
        }

    # -- any thread --

    def stop(self) -> None:
        """Ask run() to end. The fans are handed back when run() returns."""
        self._stopping.set()
        self._wake.set()

    def state(self) -> dict[str, Any]:
        return self._state

    def submit(self, method: str, args: dict[str, Any]) -> Future:
        """Run a change on the engine thread. Cancelled when the engine has ended."""
        future = self._jobs.add(partial(self._methods[method], **args))
        self._wake.set()
        return future

    # -- engine thread --

    def run(self) -> None:
        """Block until stop(). Raises if the fans could not be handed back."""
        try:
            if not self._connect():
                self._next_poll = self._clock() + CONNECT_RETRY_S
            self._load()
            self._publish()
            while not self._stopping.is_set():
                delay = self.step()
                if not self._stopping.is_set():
                    self._wake.wait(delay)
        finally:
            self._finish()

    def step(self) -> float:
        """One pass: commands, then a poll if due. Returns seconds until the next one is due."""
        self.beats += 1
        self._wake.clear()
        changed = self._jobs.run_all(before_reply=self._publish)  # so state() after a reply is current
        if self._clock() >= self._next_poll:
            changed = True
            if self._ready or self._connect():
                self._poll()
                interval_ms = self._settings.config.poll_interval_ms
                wait_s = (min(interval_ms, TEST_POLL_MS) if self._test else interval_ms) / 1000
            else:
                wait_s = CONNECT_RETRY_S
            self._next_poll = self._clock() + wait_s
        elif self._ready:
            self._send()
        light_s = self._light.step()  # after the fans, which matter more
        if changed:
            self._publish()
        return max(0.0, min(light_s, self._next_poll - self._clock()))

    def _finish(self) -> None:
        self._pending.clear()
        returned = False
        for attempt in range(HAND_BACK_TRIES if self._ready else 1):
            if attempt:
                time.sleep(0.5)
            returned = self._try("setting automatic mode", self._fans.set_auto)
            if returned:
                log.info("Engine ended: fans returned to Acer's firmware")
                break
        self._jobs.close()
        if self._ready and not returned:
            raise FanControlError("Could not return the fans to Acer's firmware")

    def _load(self) -> None:
        self._settings.load()
        self._curve = self._settings.new_curve()
        # Manual speeds are not saved, so Manual starts as Automatic.
        self._mode = Mode.CUSTOM if self._settings.config.last_mode == Mode.CUSTOM else Mode.AUTOMATIC
        log.info("Mode at start: %s", self._mode.value)

    # -- firmware --

    def _try(self, action: str, call: Callable[[], None]) -> bool:
        self.beats += 1
        try:
            call()
            return True
        except FanControlError as exc:
            message = str(exc)
        except Exception as exc:  # noqa: BLE001 - one bad call must not end the engine
            message = f"Unexpected error while {action}: {exc}"
        if message != self._error:
            log.error("%s", message)
        self._error = message
        return False

    def _connect(self) -> bool:
        self._ready = self._try("looking for the fans", self._find_fans) and self._send()
        if self._ready:
            self._error = ""
            log.info("Ready: %s", ", ".join(self._names))
        return self._ready

    def _find_fans(self) -> None:
        self._names = self._fans.find_fans()
        self._rpms = [0] * len(self._names)

    def _poll(self) -> None:
        if self._clock() - self._next_poll > SLEEP_GAP_S:
            log.info("Late poll (sleep?): sending the speeds again")
            if self._test:
                self._end_test(TEST_FAILED)
            self._resend()
            self._light.renew()
        read = self._try("polling", self._read)
        if read and self._reading is not None:
            if self._test:
                self._measure(self._test, self._reading.rpms)
            else:
                self._control(self._reading.hottest)
            if self._clock() >= self._next_repeat:
                self._repeat()
            self._follow_heat()
        elif not read:
            self._reading = None
        if self._send() and read:
            self._failed_polls = 0
            self._error = ""
            return
        self._failed_polls += 1
        if self._test and self._failed_polls >= MAX_FAILED_POLLS:
            self._failed_polls = 0
            self._end_test(TEST_FAILED)
            self._send()
        if self._mode != Mode.AUTOMATIC and self._failed_polls >= MAX_FAILED_POLLS:
            self._failed_polls = 0
            log.warning("The firmware keeps failing; falling back to Automatic")
            self._set_mode(Mode.AUTOMATIC)
            self._notice = (
                "Temperature readings keep failing; switched to Automatic (Default), "
                "so Acer's firmware controls the fans."
            )
            self._send()

    def _read(self) -> None:
        self._reading = self._fans.read()
        self._rpms = self._reading.rpms

    def _control(self, temp: int) -> None:
        if self._mode == Mode.CUSTOM:
            speed = self._curve.next_speed(temp, self._clock())
            if speed is not None:
                for fan in range(len(self._rpms)):
                    self._want(fan, speed)

    def _measure(self, test: RangeTest, rpms: list[int]) -> None:
        now = self._clock()
        if not test.add(rpms, now):
            return
        if test.phase == Phase.LOWEST:
            test.speed_up(now)
            for fan in range(len(rpms)):
                self._want(fan, 100)
            return
        found = test.result()
        self._end_test("" if found else TEST_FAILED)
        if found:
            log.info("Detected fan speeds: %d to %d RPM", *found)
            self._set_rpm_range(*found)

    def _end_test(self, notice: str = "") -> None:
        """Give the fans what they had before the test."""
        if self._test is None:
            return
        self._targets = dict(self._test.targets)
        self._pending = dict(self._targets)
        self._auto_due = True  # a fan without a speed of its own goes back to the firmware
        self._curve = self._settings.new_curve()
        self._test = None
        self._next_poll = min(self._next_poll, self._clock())
        self._notice = notice

    def _follow_heat(self, changed: bool = False) -> None:
        light, now = self._settings.config.lighting, self._reading
        if not light.enabled:
            self._light.off()
        elif now is not None:
            self._light.follow(light, now.cpu_temp, now.gpu_temp, changed)

    def _resend(self) -> None:
        if self._mode == Mode.CUSTOM:
            self._curve = self._settings.new_curve()
        elif self._mode == Mode.MANUAL:
            self._pending = dict(self._targets)

    def _repeat(self) -> None:
        self._next_repeat = self._clock() + REPEAT_S
        if self._mode != Mode.AUTOMATIC:
            self._pending = self._targets | self._pending

    def _send(self) -> bool:
        if self._auto_due:
            if not self._try("setting automatic mode", self._fans.set_auto):
                return False
            self._auto_due = False
            log.info("Fans handed to Acer's firmware")
        sent_all = True
        for fan, pct in list(self._pending.items()):
            if self._stopping.is_set():
                break
            if self._try("setting fan speed", partial(self._fans.set_speed, fan, pct)):
                del self._pending[fan]
                log.info("%s: +%d%%", self._names[fan], pct)
            else:
                sent_all = False  # stays pending for the next pass
        return sent_all

    # -- changes --

    def _want(self, fan: int, pct: int) -> None:
        if not 0 <= fan < len(self._rpms):
            raise ValueError("unknown fan")
        pct = extra_step(pct)
        self._targets[fan] = pct
        self._pending[fan] = pct

    def _switch(self, mode: Mode, preset: str | None = None) -> None:
        log.info("Mode: %s%s", mode.value, " (preset)" if preset else "")
        self._mode = mode
        self._preset = preset
        self._notice = ""
        if self._ready:
            self._next_poll = self._clock()  # judge the new mode by the temperature at once
        self._save()

    def _set_mode(self, mode: str) -> None:
        self._end_test()
        if mode == Mode.CUSTOM:
            self._curve = self._settings.new_curve()
            self._switch(Mode.CUSTOM)
        elif mode == Mode.AUTOMATIC:
            self._targets.clear()
            self._pending.clear()
            self._auto_due = True
            self._switch(Mode.AUTOMATIC)
        else:
            raise ValueError("unknown mode")

    def _set_speed(self, fan: int, pct: int) -> None:
        self._end_test()
        self._want(fan, pct)
        # A slider drag comes here on every tick; only the first one changes the mode.
        if self._mode != Mode.MANUAL or self._preset is not None:
            self._switch(Mode.MANUAL)

    def _apply_preset(self, name: str) -> None:
        preset = next(p for p in self._settings.presets(len(self._rpms)) if p.name == name)
        speeds = {fan: pct for fan, pct in preset.speeds.items() if 0 <= fan < len(self._rpms)}
        if not speeds:
            raise ValueError("the preset has no speed for these fans")
        self._end_test()
        for fan, pct in speeds.items():
            self._want(fan, pct)
        self._switch(Mode.MANUAL, name)

    def _save_preset(self, name: str, speeds: list[int]) -> None:
        self._settings.put_preset(name, speeds)
        self._forget_active(name)

    def _delete_preset(self, name: str) -> None:
        self._settings.drop_preset(name)
        self._forget_active(name)

    def _forget_active(self, name: str) -> None:
        if self._preset == name:
            self._preset = None  # the fans may no longer match it
        self._save()

    def _set_curve(self, points: list[tuple[float, int]]) -> None:
        self._settings.config.curve_points = points
        self._curve = self._settings.new_curve()
        self._save()

    def _set_poll(self, ms: int) -> None:
        self._settings.config.poll_interval_ms = ms
        self._next_poll = min(self._next_poll, self._clock() + ms / 1000)
        self._save()

    def _set_rpm_range(self, lowest: int, highest: int) -> None:
        self._settings.config.min_fan_rpm = lowest
        self._settings.config.max_fan_rpm = highest
        self._save()

    def _detect_rpm(self, on: bool) -> None:
        if not on:
            return self._end_test()
        if self._test:
            return
        self._test = RangeTest(dict(self._targets), self._clock())
        self._targets.clear()
        self._pending.clear()
        self._auto_due = True
        self._notice = ""
        self._next_poll = self._clock()

    def _set_lighting(self, **values: Any) -> None:
        self._settings.config.lighting = Lighting(**values)
        self._follow_heat(changed=True)
        self._save()

    def _save(self) -> None:
        if not self._settings.save(self._mode):
            self._notice = "The settings could not be saved."

    # -- state --

    def _publish(self) -> None:
        self._state = self._build_state()
        try:
            self._on_event("state", self._state)
        except Exception:  # noqa: BLE001 - a listener must not stop the engine
            log.exception("State listener failed")

    def _build_state(self) -> dict[str, Any]:
        count, now = len(self._rpms), self._reading
        return {
            "ready": self._ready,
            "error": self._notice or self._error,
            "mode": self._mode.value,
            "preset": self._preset,
            "temp": now.hottest if now else None,
            "cpuTemp": now.cpu_temp if now else None,
            "gpuTemp": now.gpu_temp if now else None,
            "fans": [self._fan_state(fan, rpm) for fan, rpm in enumerate(self._rpms)],
            "curve": [[temp, speed] for temp, speed in self._settings.config.curve_points],
            "presets": [
                {"name": p.name, "speeds": [p.speeds.get(fan, 0) for fan in range(count)], "builtin": p.builtin}
                for p in self._settings.presets(len(self._rpms))
            ],
            "pollMs": self._settings.config.poll_interval_ms,
            "minRpm": self._settings.config.min_fan_rpm,
            "maxRpm": self._settings.config.max_fan_rpm,
            "detecting": self._test.phase.value if self._test else None,
            "lighting": {**asdict(self._settings.config.lighting), "error": self._light.error},
        }

    def _fan_state(self, fan: int, rpm: int) -> dict[str, Any]:
        """`pct` is the extra speed; None while the firmware alone controls the fan."""
        return {"name": self._names[fan], "rpm": rpm, "pct": self._targets.get(fan)}
