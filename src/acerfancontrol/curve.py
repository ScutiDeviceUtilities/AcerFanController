"""Temperature to extra fan speed, without hunting."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from .hardware.protocol import LEAST_EXTRA, STEP, extra_step

# A processor jumps by 30 C for a second or two. The average of this time decides, not one reading.
AVERAGE_S = 6.0
# The fans keep the highest speed that was wanted in this time.
HOLD_S = 30.0
# Then they slow down by one step at a time.
FALL_EVERY_S = 3.0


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
    """Follows the average temperature. Rises at once, and falls slowly after a hold. Counts seconds, not readings,
    so the read interval does not change how the fans behave."""

    def __init__(self, curve: FanCurve) -> None:
        self.curve = curve
        self._last: int | None = None
        self._changed_at = 0.0
        self._temps: deque[tuple[float, float]] = deque()
        self._wanted: deque[tuple[float, float]] = deque()

    def next_speed(self, temp: float, now: float) -> int | None:
        """The new speed, or None when it stays."""
        _add(self._temps, now, temp, AVERAGE_S)
        average = sum(value for _, value in self._temps) / len(self._temps)
        _add(self._wanted, now, self.curve.interpolate(average), HOLD_S)
        target = self._target(max(value for _, value in self._wanted))
        if target == self._last:
            return None
        if self._last is not None and target < self._last:
            if now - self._changed_at < FALL_EVERY_S:
                return None
            lower = max(target, self._last - STEP)
            target = lower if lower >= LEAST_EXTRA else target
        self._last, self._changed_at = target, now
        return target

    def _target(self, wanted: float) -> int:
        """Rounding alone would switch up and down around the middle of a step, so a fall needs a whole step."""
        target = extra_step(wanted)
        if self._last is None or target >= self._last:
            return target
        if self._last - wanted < STEP:
            return self._last
        return max(target, LEAST_EXTRA) if wanted > 0 else target


def _add(values: deque[tuple[float, float]], now: float, value: float, keep_s: float) -> None:
    values.append((now, value))
    while values[0][0] <= now - keep_s:
        values.popleft()
