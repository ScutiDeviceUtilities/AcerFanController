"""What the user can choose for the keyboard light."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, fields
from typing import Any

SOURCES = ("cpu", "gpu")
# First temperature and colour of each range; the last one has no end.
DEFAULT_RANGES = [(0, "#0050ff"), (50, "#00ff40"), (65, "#ffd000"), (75, "#ff5000"), (85, "#ff0000")]
MAX_START_C = 100

_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


@dataclass
class Lighting:
    enabled: bool = False
    source: str = "cpu"
    transition: bool = True
    brightness: int = 100
    ranges: list[tuple[int, str]] = field(default_factory=lambda: list(DEFAULT_RANGES))


def _whole(value: Any, low: int, high: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def _good_ranges(value: Any) -> bool:
    if not isinstance(value, list) or len(value) != len(DEFAULT_RANGES):
        return False
    if not all(isinstance(one, (list, tuple)) and len(one) == 2 for one in value):
        return False
    if not all(_whole(start, 0, MAX_START_C) and isinstance(color, str) and _COLOR.fullmatch(color)
               for start, color in value):
        return False
    starts = [start for start, _ in value]
    return starts[0] == 0 and all(low < high for low, high in zip(starts, starts[1:], strict=False))


CHECKS = {
    "enabled": (lambda value: isinstance(value, bool), "The light must be on or off."),
    "source": (lambda value: isinstance(value, str) and value in SOURCES, "The light follows cpu or gpu."),
    "transition": (lambda value: isinstance(value, bool), "Smooth colour changes must be on or off."),
    "brightness": (lambda value: _whole(value, 0, 100), "The brightness must be a whole number from 0 to 100."),
    "ranges": (_good_ranges, f"The light needs {len(DEFAULT_RANGES)} ranges of a temperature and a colour. The first "
               f"starts at 0 and the others rise to at most {MAX_START_C}."),
}


def saved_lighting(data: Any) -> Lighting:
    """A wrong or missing value gives its default."""
    if not isinstance(data, dict):
        return Lighting()
    names = [one.name for one in fields(Lighting)]
    return Lighting(**{name: data[name] for name in names if name in data and CHECKS[name][0](data[name])})
