"""The NitroSense key: which raw key events belong to it and what a press does."""
import pytest
from PySide6.QtGui import QGuiApplication

from acerfancontrol import nitro_key
from acerfancontrol.nitro_choice import NitroChoice
from acerfancontrol.nitro_key import NitroKey, is_nitro_key


@pytest.mark.parametrize(
    ("scan", "flags", "vk", "expected"),
    [
        (0x75, 2, 0xFF, True),  # down, as captured on an AN515-58
        (0x75, 3, 0xFF, True),  # up
        (0x75, 0, 0xFF, False),  # not extended
        (0x1E, 0, 0x41, False),  # the letter A
    ],
)
def test_is_nitro_key(scan, flags, vk, expected):
    assert is_nitro_key(scan, flags, vk) is expected


def test_nitrosense_is_passed_once_per_window(qtbot, monkeypatch):
    monkeypatch.setattr(nitro_key, "allow_foreground", lambda: None)
    front = [(1, "explorer.exe")]
    key = NitroKey(front=lambda: front[0])
    qtbot.addWidget(key)
    shown = []
    key.pressed.connect(lambda: shown.append(front[0]))
    key._press()
    splash, main = (2, "nitrosense.exe"), (3, "nitrosense.exe")
    for front[0] in (splash, (9, "acerfancontroller.exe"), main, main, splash):
        key._stay_in_front()
    assert shown == [(1, "explorer.exe"), splash, main]
    key._until = 0
    key._stay_in_front()
    assert not key._watch.isActive()


def test_a_switched_off_key_is_heard_but_opens_nothing(qtbot, monkeypatch):
    monkeypatch.setattr(nitro_key, "allow_foreground", lambda: None)
    key = NitroKey(lambda: False)
    qtbot.addWidget(key)
    heard, shown = [], []
    key.heard.connect(lambda: heard.append(1))
    key.pressed.connect(lambda: shown.append(1))
    key._press()
    assert (heard, shown, key._watch.isActive()) == ([1], [], False)


def test_a_press_in_the_open_window_hides_it(qtbot, monkeypatch):
    monkeypatch.setattr(nitro_key, "allow_foreground", lambda: None)
    in_use = [False]
    key = NitroKey(in_use=lambda: in_use[0], front=lambda: (1, "explorer.exe"))
    qtbot.addWidget(key)
    done = []
    key.pressed.connect(lambda: done.append("shown"))
    key.dismissed.connect(lambda: done.append("hidden"))
    key._key(up=False)
    in_use[0] = True
    key._key(up=False)  # the held key repeats
    assert done == ["shown"]
    key._key(up=True)
    key._key(up=False)
    assert done == ["shown", "hidden"]
    assert not key._watch.isActive()  # NitroSense must not bring the window back
    key._down_at -= nitro_key.REPEAT_S  # its release was never reported
    in_use[0] = False
    key._key(up=False)
    assert done[2:] == ["shown"]


def test_windows_accepts_the_listener(qtbot):
    if QGuiApplication.platformName() != "windows":
        pytest.skip("the offscreen platform has no real window")
    key = NitroKey()
    qtbot.addWidget(key)
    assert key.listen()


def test_the_choice_shows_only_with_a_key():
    saved = {}
    choice = NitroChoice(saved, saved.__setitem__, "Acer Nitro AN515-51")
    assert choice.view() is None and choice.wanted
    assert choice.found() and not choice.found()
    choice.choose(False)
    assert NitroChoice(saved, saved.__setitem__, "Acer Nitro AN515-51").view() is False
    assert NitroChoice({}, saved.__setitem__, "Acer Nitro AN515-58").view() is True
