"""Whether this laptop has a NitroSense key, and whether the user wants it to open this app."""

from __future__ import annotations

from collections.abc import Callable

from .hardware.laptop import model_name

# Windows cannot tell which keys a keyboard has. The key was captured on these models; on others one press proves it.
KNOWN_MODELS = ("AN515-58",)


class NitroChoice:
    def __init__(self, saved: dict[str, bool], save: Callable[[str, bool], None], model: str | None = None) -> None:
        self._save = save
        self._wanted = saved.get("nitro_key", True)
        name = model_name() if model is None else model
        self._found = saved.get("nitro_key_seen", False) or any(known in name for known in KNOWN_MODELS)

    @property
    def wanted(self) -> bool:
        return self._wanted

    def view(self) -> bool | None:
        """None: no such key is known on this laptop."""
        return self._wanted if self._found else None

    def choose(self, wanted: bool) -> None:
        if wanted != self._wanted:
            self._wanted = wanted
            self._save("nitro_key", wanted)

    def found(self) -> bool:
        """A press was heard. True when that is news."""
        if self._found:
            return False
        self._found = True
        self._save("nitro_key_seen", True)
        return True
