"""The only place that calls Acer's firmware."""

from __future__ import annotations

from typing import Any, NamedTuple

from . import wbem
from .protocol import SET_KEYBOARD, SET_LED, SET_ZONE, FanControlError, is_allowed

NAMESPACE = r"root\WMI"
CLASS = "AcerGamingFunction"


class _Target(NamedTuple):
    services: wbem.WbemServices
    definition: wbem.WbemObject
    path: str


def number(outputs: dict[str, Any]) -> int:
    found = {name: value for name, value in outputs.items() if name != "ReturnValue" and value is not None}
    value = found.get("gmOutput", next(iter(found.values()), None) if len(found) == 1 else None)
    try:
        answer = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise FanControlError("Acer's firmware gave no usable answer.") from None
    return answer if answer >= 0 else answer + (1 << 32)


class AcerWmi:
    """The firmware, reached on first use. Used from one thread only."""

    def __init__(self) -> None:
        self._target: _Target | None = None

    def call(self, method: str, value: int | bytes) -> int:
        if not is_allowed(method, value):
            raise ValueError(f"{method}({value!r}) is not allowed")
        try:
            target = self._target = self._target or self._find()
            outputs = target.services.run(target.path, target.definition, method, [value])
            if method in (SET_LED, SET_KEYBOARD, SET_ZONE) and set(outputs) <= {"ReturnValue"}:
                return 0  # no status on this model: the call itself succeeded
            return number(outputs)
        except wbem.WbemError as error:
            self.close()
            if error.code in wbem.ACCESS_DENIED:
                raise FanControlError("Windows refused access to Acer's firmware. It needs SYSTEM rights.") from None
            raise FanControlError(f"Acer's firmware did not answer {method}: {error}") from None

    def close(self) -> None:
        self._target = None

    @staticmethod
    def _find() -> _Target:
        services = wbem.connect(NAMESPACE)
        try:
            definition = services.class_named(CLASS)
            instance = services.first_instance(CLASS)
        except wbem.WbemError as error:
            if error.code in wbem.ACCESS_DENIED:
                raise
            instance = None
        if instance is None:
            raise FanControlError("This PC has no Acer gaming firmware, so its fans can't be controlled.")
        return _Target(services, definition, str(instance.get("__PATH")))
