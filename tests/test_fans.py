import json

import pytest

from acerfancontrol.hardware import protocol
from acerfancontrol.hardware.fans import AcerFans
from acerfancontrol.hardware.protocol import GET_BEHAVIOR, GET_INFO, GET_MISC, SET_BEHAVIOR, SET_SPEED, FanControlError

SPEED_IDS = {1: 0, 4: 3}  # speed id: behaviour bit


class FakeFirmware:
    """Keeps fan modes and speeds as an AN515-57 does."""

    def __init__(self, sensors=0x227, **values):
        self.sensors = sensors
        self.values = {1: 55, 2: 2500, 6: 2600, 10: 60, **values.get("values", {})}
        self.modes = {0: 1, 3: 1}
        self.speeds = {0: 0, 3: 0}
        self.writes, self.refuse, self.closed = [], [], 0

    def call(self, method, value):
        assert protocol.is_allowed(method, value)
        if method in (SET_SPEED, SET_BEHAVIOR):
            self.writes.append((method, value))
            if method in self.refuse:
                self.refuse.remove(method)
                return 0xE1
        if method == GET_INFO:
            return self.sensors << 24 if value == 0 else self.values.get(value >> 8, 0) << 8
        if method == SET_SPEED:
            self.speeds[SPEED_IDS[value & 0xFF]] = value >> 8
        elif method == SET_BEHAVIOR:
            for bit in self.modes:
                if value & 1 << bit:
                    self.modes[bit] = value >> (16 + 2 * bit) & 3
        elif method == GET_BEHAVIOR:
            return sum(mode << (8 + 2 * bit) for bit, mode in self.modes.items() if value & 1 << bit)
        elif method == GET_MISC:
            return 4 << 8
        return 0

    def close(self):
        self.closed += 1


@pytest.fixture
def firmware():
    return FakeFirmware()


@pytest.fixture
def fans(firmware):
    fans = AcerFans(firmware)
    fans.find_fans()
    return fans


def test_finds_the_fans(firmware):
    assert AcerFans(firmware).find_fans() == ["CPU fan", "GPU fan"]
    assert AcerFans(FakeFirmware(sensors=0x003)).find_fans() == ["CPU fan"]
    assert AcerFans(FakeFirmware(sensors=0, values={6: 0})).find_fans() == ["CPU fan"]
    with pytest.raises(FanControlError, match="no fans"):
        AcerFans(FakeFirmware(sensors=0x001)).find_fans()


def test_connects_again_after_a_failure():
    class Late(FakeFirmware):
        def call(self, method, value):
            if not self.closed:
                raise FanControlError("not yet")
            return super().call(method, value)

    fans = AcerFans(Late())
    with pytest.raises(FanControlError):
        fans.find_fans()
    assert len(fans.find_fans()) == 2


def test_reading(firmware, fans):
    now = fans.read()
    assert (now.cpu_temp, now.gpu_temp, now.rpms, now.hottest) == (55, 60, [2500, 2600], 60)
    firmware.values[10] = 0
    assert (fans.read().gpu_temp, fans.read().hottest) == (None, 55)
    firmware.values[10] = 5000
    assert fans.read().gpu_temp is None


@pytest.mark.parametrize("temp", [0, 151, 65535])
def test_a_useless_cpu_temperature_is_an_error(firmware, fans, temp):
    firmware.values[1] = temp
    with pytest.raises(FanControlError):
        fans.read()


def test_custom_speed_is_sent_before_and_after_the_mode(firmware, fans):
    fans.set_speed(0, 50)
    assert firmware.writes == [(SET_SPEED, 0x3201), (SET_BEHAVIOR, 0x030001), (SET_SPEED, 0x3201)]
    assert firmware.modes == {0: 3, 3: 1} and firmware.speeds == {0: 50, 3: 0}


def test_zero_is_auto_and_hundred_is_max(firmware, fans):
    fans.set_speed(1, 100)
    assert firmware.modes == {0: 1, 3: 2}
    fans.set_speed(1, 0)
    assert firmware.modes == {0: 1, 3: 1}


def test_a_refused_speed_never_leaves_the_fan_in_custom(firmware, fans):
    firmware.refuse = [SET_SPEED]
    with pytest.raises(FanControlError):
        fans.set_speed(0, 50)
    assert firmware.modes[0] == 1

    normal = firmware.call

    def refuse_in_custom(method, value):
        return 0xE1 if method == SET_SPEED and firmware.modes[0] == 3 else normal(method, value)

    firmware.call = refuse_in_custom
    with pytest.raises(FanControlError):
        fans.set_speed(0, 50)
    assert firmware.modes[0] == 1


def test_hand_back_is_checked(firmware, fans):
    fans.set_speed(0, 50)
    fans.set_auto()
    assert firmware.modes == {0: 1, 3: 1} and firmware.writes[-1] == (SET_BEHAVIOR, 0x410009)

    normal = firmware.call
    firmware.call = lambda method, value: 0 if method == SET_BEHAVIOR else normal(method, value)
    firmware.modes[0] = 3
    with pytest.raises(FanControlError, match="did not return"):
        fans.set_auto()


def test_report_only_reads(firmware, fans):
    report = fans.report()
    assert firmware.writes == [] and report["error"] == ""
    assert report["performanceMode"] == "Performance"
    assert {"name": "Supported sensors", "raw": "0x227000000"} in report["answers"]
    json.dumps(report)


def test_report_without_acer_firmware():
    class Missing(FakeFirmware):
        def call(self, method, value):
            raise FanControlError("no Acer")

    report = AcerFans(Missing()).report()
    assert (report["error"], report["answers"], report["performanceMode"]) == ("no Acer", [], "")
