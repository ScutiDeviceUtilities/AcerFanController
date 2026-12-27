import pytest

from acerfancontrol.hardware import protocol
from acerfancontrol.hardware.protocol import FANS, FanMode, Sensor

CPU, GPU = FANS


def test_behavior():
    assert protocol.behavior_input([CPU, GPU], FanMode.AUTO) == 0x410009
    assert protocol.behavior_input([CPU, GPU], FanMode.MAX) == 0x820009
    assert protocol.behavior_input([CPU], FanMode.CUSTOM) == 0x030001
    assert protocol.behavior_input([GPU], FanMode.CUSTOM) == 0xC00008
    assert (protocol.behavior_query(CPU), protocol.behavior_query(GPU)) == (1, 8)
    assert [protocol.behavior_value(0x4300, fan) for fan in FANS] == [FanMode.CUSTOM, FanMode.AUTO]


def test_speed_and_sensors():
    assert (protocol.speed_input(CPU, 50), protocol.speed_input(GPU, 100)) == (0x3201, 0x6404)
    assert (protocol.sensor_input(Sensor.CPU_TEMP), protocol.sensor_input(Sensor.GPU_TEMP)) == (0x0101, 0x0A01)
    assert protocol.sensor_value(3890 << 8) == 3890
    # The answer of the AN515-57.
    assert protocol.supported_sensors(0x227000000) == set(Sensor)
    assert protocol.supported_sensors(0x003000000) == {Sensor.CPU_TEMP, Sensor.CPU_FAN}


def test_status():
    assert protocol.succeeded(0x3200) and not protocol.succeeded(0x3201)


@pytest.mark.parametrize("pct, step", [(0, 0), (4, 0), (5, 30), (10, 30), (34, 30), (35, 40), (94, 90), (100, 100)])
def test_steps(pct, step):
    assert protocol.extra_step(pct) == step


def test_nothing_can_change_a_performance_mode():
    assert not protocol.is_allowed("SetGamingMiscSetting", 0x040B)
    assert not protocol.is_allowed("SetGamingFanTable", 1)
    assert not protocol.is_allowed(protocol.GET_MISC, 0x05)
    assert protocol.is_allowed(protocol.GET_MISC, 0x0B)
    assert protocol.is_allowed(protocol.SET_LED, protocol.ZONES_ON)
    assert not protocol.is_allowed(protocol.SET_LED, 1)
    assert not protocol.is_allowed(protocol.SET_KEYBOARD, bytes(16))
