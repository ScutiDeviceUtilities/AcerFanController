"""Which raw key events count as a press of the NitroSense key."""
import pytest
from PySide6.QtGui import QGuiApplication

from acerfancontrol.nitro_key import NitroKey, is_nitro_press


@pytest.mark.parametrize(
    ("scan", "flags", "vk", "expected"),
    [
        (0x75, 2, 0xFF, True),  # down, as captured on an AN515-58
        (0x75, 3, 0xFF, False),  # up
        (0x75, 0, 0xFF, False),  # not extended
        (0x1E, 0, 0x41, False),  # the letter A
    ],
)
def test_press(scan, flags, vk, expected):
    assert is_nitro_press(scan, flags, vk) is expected


def test_windows_accepts_the_listener(qtbot):
    if QGuiApplication.platformName() != "windows":
        pytest.skip("the offscreen platform has no real window")
    key = NitroKey()
    qtbot.addWidget(key)
    assert key.listen()
