"""Temperature to extra fan speed, without hunting."""

from __future__ import annotations

from dataclasses import dataclass

from .hardware.protocol import LEAST_EXTRA, STEP, extra_step


@dataclass
class FanCurve:
    """A set of (temp_celsius, extra_pct) breakpoints, linearly interpolated."""

    points: list[tuple[float, int]]

    def __post_init__(self) -> None:
        self.points = sorted(self.points, key=lambda p: p[0])

    def interpolate(self, temp: float) -> float:
        points = self.points
        if temp <= points[0][0]:
            return points[0][1]
        for (t1, s1), (t2, s2) in zip(points, points[1:], strict=False):
            if temp <= t2:
                return s2 if t1 == t2 else s1 + (temp - t1) / (t2 - t1) * (s2 - s1)
        return points[-1][1]


class CurveController:
    """Rises at once. Falls only after `sustain` lower readings in a row, then one step per reading. From
    `critical_temp` the fans run at 100 %, whatever the curve says."""

    def __init__(self, curve: FanCurve, sustain: int = 2, critical_temp: float = 90) -> None:
        self.curve = curve
        self.critical_temp = critical_temp
        self._sustain = sustain
        self._last: int | None = None
        self._lower_readings = 0

    def next_speed(self, temp: float) -> int | None:
        """The new speed, or None when it stays."""
        target = 100 if temp >= self.critical_temp else self._target(self.curve.interpolate(temp))
        if self._last is None or target >= self._last:
            self._lower_readings = 0
            return None if target == self._last else self._apply(target)
        self._lower_readings += 1
        if self._lower_readings < self._sustain:
            return None
        lower = max(target, self._last - STEP)
        return self._apply(lower if lower >= LEAST_EXTRA else target)

    def _target(self, wanted: float) -> int:
        """Rounding alone would switch up and down around the middle of a step, so a fall needs a whole step."""
        target = extra_step(wanted)
        if self._last is None or target >= self._last:
            return target
        if self._last - wanted < STEP:
            return self._last
        return max(target, LEAST_EXTRA) if wanted > 0 else target

    def _apply(self, speed: int) -> int:
        self._last = speed
        return speed
