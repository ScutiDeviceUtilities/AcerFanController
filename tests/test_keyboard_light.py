import json

import pytest

from acerfancontrol.config import AppConfig, load_config, save_config
from acerfancontrol.engine.keyboard_light import blended, dimmed, range_at
from acerfancontrol.hardware import protocol
from acerfancontrol.hardware.keyboard import AcerKeyboard
from acerfancontrol.hardware.protocol import FanControlError
from acerfancontrol.lighting import DEFAULT_GAUGE, DEFAULT_RANGES, Lighting, saved_lighting
from test_engine import Rig

BLUE, GREEN, RED = (0, 0, 255), (0, 255, 0), (255, 0, 0)
RANGES = [[0, "#0000ff"], [50, "#00ff00"], [65, "#ffff00"], [75, "#ff8000"], [85, "#ff0000"]]
LIGHT = {"enabled": True, "source": "cpu", "transition": False, "brightness": 100, "own": True, "ranges": RANGES,
         "gauge": [[50, "#00ff00"], [70, "#ff0000"]]}


@pytest.fixture
def lit(tmp_path):
    def start(temp=40, gpu=None, **values):
        rig = Rig(tmp_path)
        rig.poll(temp=temp)
        rig.fans.gpu = gpu
        rig.poll()
        rig.do("set_lighting", **{**LIGHT, **values})
        return rig

    return start


def test_off_at_first(tmp_path):
    rig = Rig(tmp_path)
    rig.poll(3, temp=90)
    assert rig.keyboard.calls == [] and rig.state["lighting"]["enabled"] is False


def test_the_colour_follows_the_cpu(lit):
    rig = lit()
    assert rig.keyboard.calls == ["on", BLUE]
    rig.poll(2, temp=55)
    rig.poll(temp=85)
    assert rig.keyboard.calls[2:] == [GREEN, RED]


def test_the_number_of_colours_can_change(lit):
    rig = lit(temp=90)
    rig.do("set_lighting", **{**LIGHT, "ranges": [[0, "#0000ff"], [70, "#00ff00"]]})
    rig.poll()
    rig.do("set_lighting", **{**LIGHT, "ranges": [[n * 10, "#ff0000"] for n in range(8)]})
    rig.poll()
    assert rig.keyboard.calls == ["on", RED, GREEN, RED]


def test_the_gpu_can_lead_and_is_cold_while_off(lit):
    rig = lit(temp=90, gpu=55, source="gpu")
    rig.fans.gpu = None
    rig.poll()
    assert rig.keyboard.calls == ["on", GREEN, BLUE]


def test_each_half_follows_its_chip_while_the_gpu_is_on(lit):
    rig = lit(temp=40, gpu=55, source="auto")
    assert (rig.keyboard.calls, rig.keyboard.right) == (["on", BLUE], [GREEN])
    rig.poll(temp=55)  # the right half already has its colour
    assert (rig.keyboard.calls, rig.keyboard.right) == (["on", BLUE, GREEN], [GREEN])
    rig.poll(temp=90)
    rig.fans.gpu = None
    rig.poll()
    assert (rig.keyboard.calls[-1], rig.keyboard.right) == (RED, [GREEN, RED])


@pytest.mark.parametrize(("source", "color"), [("cpu", RED), ("gpu", GREEN)])
def test_one_chip_colours_both_halves(lit, source, color):
    rig = lit(temp=90, gpu=55, source=source)
    assert rig.keyboard.calls == ["on", color] and rig.keyboard.right == [color]


def test_no_flicker_at_the_edge_of_a_range():
    assert [range_at(DEFAULT_RANGES, temp, 1) for temp in (50, 49, 48)] == [1, 1, 0]
    assert range_at(DEFAULT_RANGES, 90, 0) == 4


def test_a_smooth_change_takes_one_second(lit):
    rig = lit(transition=True)
    rig.fans.temp = 55
    rig.now += 2
    assert rig.engine.step() == pytest.approx(0.1)
    rig.now += 0.5
    rig.engine.step()
    assert rig.keyboard.calls[-1] == (0, 128, 128)
    rig.now += 0.5
    assert rig.engine.step() == pytest.approx(1.0)  # only the next poll is left
    assert rig.keyboard.calls[-1] == GREEN


def test_the_keyboard_can_have_the_colours_of_the_gauges(lit):
    rig = lit(own=False, transition=True)
    assert rig.keyboard.calls == ["on", GREEN]
    rig.poll(temp=52)  # a small step needs no fade
    assert rig.keyboard.calls[2:] == [(26, 230, 0)]
    rig.fans.temp = 90
    rig.now += 2
    assert rig.engine.step() == pytest.approx(0.1)
    assert blended([(50, "#00ff00"), (70, "#ff0000")], 60, 50) == (64, 64, 0)
    assert [blended(DEFAULT_GAUGE, temp, 100) for temp in (0, 100)] == [(0, 208, 96), RED]


def test_changed_ranges_of_an_older_version_stay_in_use():
    assert saved_lighting({"ranges": RANGES}).own is True
    assert saved_lighting({"ranges": [list(one) for one in DEFAULT_RANGES]}).own is False
    assert saved_lighting({"ranges": RANGES, "own": False}).own is False


def test_brightness_shows_at_once(lit):
    rig = lit(transition=True)
    rig.do("set_lighting", **{**LIGHT, "transition": True, "brightness": 50})
    assert rig.keyboard.calls == ["on", BLUE, (0, 0, 128)]
    assert dimmed("#ff8000", 0) == (0, 0, 0)


def test_sent_again_after_sleep_and_left_alone_when_off(lit):
    rig = lit()
    rig.poll(gap=60)
    assert rig.keyboard.calls == ["on", BLUE] * 2
    rig.do("set_lighting", **{**LIGHT, "enabled": False})
    rig.poll(3, temp=90)
    assert rig.keyboard.calls == ["on", BLUE] * 2


def test_a_broken_keyboard_never_touches_the_fans(lit):
    rig = lit(enabled=False)
    rig.keyboard.fails = True
    rig.do("set_lighting", **LIGHT)
    rig.poll(5)
    assert rig.keyboard.tries == 1
    assert (rig.state["lighting"]["error"], rig.state["error"], rig.state["ready"]) == ("no light", "", True)
    rig.keyboard.fails = False
    rig.poll(12)
    assert rig.keyboard.calls == ["on", BLUE] and rig.state["lighting"]["error"] == ""


def test_settings_are_kept_and_broken_ones_replaced(tmp_path):
    path = tmp_path / "config.json"
    config = AppConfig(lighting=Lighting(True, "gpu", False, 30, True, [tuple(one) for one in RANGES]))
    save_config(path, config)
    loaded = load_config(path).lighting
    assert (loaded.source, loaded.brightness, [list(one) for one in loaded.ranges]) == ("gpu", 30, RANGES)
    broken = saved_lighting({"enabled": True, "source": [], "brightness": 101, "ranges": [[0, "red"]], "more": 1})
    assert broken == Lighting(enabled=True)
    path.write_text(json.dumps({"lighting": 5}))
    assert load_config(path).lighting == Lighting()


class Firmware:
    def __init__(self, refuse=()):
        self.sent, self.refuse = [], refuse

    def call(self, method, value):
        assert protocol.is_allowed(method, value)
        self.sent.append((method, value.hex()))
        return 1 if method in self.refuse else 0


def test_bytes_for_the_firmware():
    firmware = Firmware(refuse=["SetGamingLED"])  # not every model has the switches
    AcerKeyboard(firmware).light_up()
    AcerKeyboard(firmware).paint(0, (255, 45, 85))
    AcerKeyboard(firmware).paint(1, (0, 0, 255))
    assert firmware.sent == [
        ("SetGamingLED", "08000000000f000000000000"),
        ("SetGamingKBBacklight", "00006400000000000001000000000000"),
        *[("SetGamingRgbKb", value) for value in ("01ff2d55", "02ff2d55", "040000ff", "080000ff")],
    ]
    with pytest.raises(FanControlError, match="refused SetGamingRgbKb"):
        AcerKeyboard(Firmware(refuse=["SetGamingRgbKb"])).paint(0, RED)
