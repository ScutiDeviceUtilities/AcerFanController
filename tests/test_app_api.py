import inspect
import json
from pathlib import Path

import pytest

from acerfancontrol.agents.api import mcp_methods
from acerfancontrol.app_api import build_methods
from acerfancontrol.history import History
from acerfancontrol.nitro_choice import NitroChoice
from acerfancontrol.web.bridge import ApiError
from acerfancontrol.web.updates import update_methods

METHODS = Path(__file__).parents[1] / "frontend" / "src" / "api" / "methods.json"


class Fans:
    def view(self):
        return {"engine": None}


def nitro(model="AN515-58"):
    return NitroChoice({}, lambda *_: None, model)


class Autostart:
    def __init__(self, fails=False):
        self.on, self.fails, self.writes = False, fails, 0

    def is_enabled(self):
        return self.on

    def set_enabled(self, enabled):
        if self.fails:
            raise PermissionError
        self.on, self.writes = enabled, self.writes + 1


def test_pages_and_app_know_the_same_methods():
    methods = build_methods(None, Fans(), History(), Autostart(), nitro())
    methods |= update_methods(None, "", "") | mcp_methods(None, None, None)
    known = {name: list(inspect.signature(method).parameters) for name, method in methods.items()}
    assert known == json.loads(METHODS.read_text())


def test_autostart_is_written_only_when_it_changes():
    autostart = Autostart()
    methods = build_methods(None, Fans(), History(), autostart, nitro())
    methods["save_settings"](True, None)
    methods["save_settings"](True, None)
    assert methods["settings"]() == {"autostart": True, "nitroKey": True} and autostart.writes == 1


def test_refused_autostart_is_told():
    with pytest.raises(ApiError, match="would not save"):
        build_methods(None, Fans(), History(), Autostart(fails=True), nitro())["save_settings"](True, None)


def test_the_nitro_key_is_saved_and_left_out_when_unknown():
    methods = build_methods(None, Fans(), History(), Autostart(), nitro())
    methods["save_settings"](False, False)
    assert methods["settings"]()["nitroKey"] is False
    assert build_methods(None, Fans(), History(), Autostart(), nitro("Other"))["settings"]()["nitroKey"] is None
