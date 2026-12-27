"""Built-in presets: extra speed over the firmware's own.

Not named Performance or Turbo: Acer uses those names for its overclocking modes.
"""

from __future__ import annotations

from .config import Preset

_BUILTIN_LEVELS = [
    ("Light", 30),
    ("Medium", 50),
    ("Strong", 70),
    ("Maximum", 100),
]


def builtin_presets(fan_count: int) -> list[Preset]:
    fan_ids = range(fan_count)
    return [
        Preset(name=name, speeds={fan_id: pct for fan_id in fan_ids}, builtin=True)
        for name, pct in _BUILTIN_LEVELS
    ]
