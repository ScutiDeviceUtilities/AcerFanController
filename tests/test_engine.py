import json
import threading

import pytest

from acerfancontrol.engine.engine import FanEngine
from acerfancontrol.engine.heat_guard import HeatGuard
from acerfancontrol.hardware.fans import Reading
from acerfancontrol.hardware.protocol import FanControlError


class FakeFans:
    def __init__(self, temp=50, gpu=None):
        self.temp, self.gpu = temp, gpu
        self.calls = []
        self.fail = set()  # names of firmware calls that fail

    def _check(self, name):
        if name in self.fail:
            raise FanControlError(f"{name} failed")

    def find_fans(self):
        self._check("find")
        return ["CPU fan", "GPU fan"]

    def read(self):
        self._check("read")
        return Reading(self.temp, self.gpu, [3150, 3150])

    def set_speed(self, fan, pct):
        self._check("write")
        self.calls.append((fan, pct))

    def set_auto(self):
        self._check("auto")
        self.calls.append("auto")

    def report(self):
        return {"model": "Nitro"}


class FakeKeyboard:
    def __init__(self):
        self.calls, self.fails, self.tries = [], False, 0

    def light_up(self):
        self.tries += 1
        if self.fails:
            raise FanControlError("no light")
        self.calls.append("on")

    def paint(self, color):
        self.calls.append(color)


class Rig:
    """An engine driven by hand with a fake clock."""

    def __init__(self, path, fans=None, **config):
        self.now = 0.0
        self.fans = fans or FakeFans()
        self.keyboard = FakeKeyboard()
        self.path = path / "config.json"
        if config:
            self.path.write_text(json.dumps(config))
        self.engine = FanEngine(self.fans, self.keyboard, self.path, lambda *_: None, clock=lambda: self.now)
        self.engine._connect()
        self.engine._load()
        self.engine.step()

    @property
    def state(self):
        return self.engine.state()

    def do(self, method, **args):
        future = self.engine.submit(method, args)
        self.engine.step()
        return future.result(0)

    def poll(self, times=1, temp=None, gap=2.0):
        if temp is not None:
            self.fans.temp = temp
        for _ in range(times):
            self.now += gap
            self.engine.step()

    def new_calls(self):
        calls, self.fans.calls = self.fans.calls, []
        return calls


@pytest.fixture
def rig(tmp_path):
    rig = Rig(tmp_path)
    rig.new_calls()
    return rig


class TestStartAndStop:
    def test_hands_fans_back_before_anything_else(self, tmp_path):
        rig = Rig(tmp_path, last_mode="custom", curve_points=[[40, 30], [80, 70]])
        assert rig.fans.calls[0] == "auto"
        assert rig.state["mode"] == "custom"
        assert rig.fans.calls[1:] == [(0, 40), (1, 40)]

    def test_saved_manual_mode_starts_as_automatic(self, tmp_path):
        rig = Rig(tmp_path, last_mode="manual")
        assert rig.state["mode"] == "automatic"
        assert rig.fans.calls == ["auto"]

    @pytest.mark.parametrize("text", ["{", "[]", '{"curve_points": [["a", 1]]}', '{"presets": 5}', "\x00"])
    def test_broken_config_still_starts(self, tmp_path, text):
        (tmp_path / "config.json").write_text(text)
        assert Rig(tmp_path).state["ready"]

    def _run(self, tmp_path, fans):
        engine = FanEngine(fans, FakeKeyboard(), tmp_path / "c.json", lambda *_: None)
        errors = []

        def run():
            try:
                engine.run()
            except Exception as exc:
                errors.append(exc)

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        return engine, thread, errors

    def test_stop_hands_fans_back_last_and_cancels_later_calls(self, tmp_path):
        fans = FakeFans()
        engine, thread, errors = self._run(tmp_path, fans)
        engine.submit("set_speed", {"fan": 0, "pct": 30}).result(5)
        engine.stop()
        thread.join(5)
        assert not thread.is_alive() and not errors
        assert (0, 30) in fans.calls and fans.calls[-1] == "auto"
        assert engine.submit("set_mode", {"mode": "custom"}).cancelled()

    def test_stop_during_a_slow_firmware_call(self, tmp_path):
        inside, release = threading.Event(), threading.Event()

        class SlowFans(FakeFans):
            def set_speed(self, fan, pct):
                inside.set()
                release.wait(5)
                super().set_speed(fan, pct)

        fans = SlowFans()
        engine, thread, _ = self._run(tmp_path, fans)
        engine.submit("set_speed", {"fan": 0, "pct": 30})
        assert inside.wait(5)
        engine.stop()
        release.set()
        thread.join(5)
        assert fans.calls[-1] == "auto"

    def test_crash_hands_fans_back(self, tmp_path, monkeypatch):
        fans = FakeFans()
        monkeypatch.setattr(FanEngine, "step", lambda _self: 1 / 0)
        _, thread, errors = self._run(tmp_path, fans)
        thread.join(5)
        assert isinstance(errors[0], ZeroDivisionError)
        assert fans.calls[-1] == "auto"

    def test_failed_hand_back_is_reported(self, tmp_path, monkeypatch):
        monkeypatch.setattr("acerfancontrol.engine.engine.time.sleep", lambda _s: None)
        fans = FakeFans()
        engine, thread, errors = self._run(tmp_path, fans)
        engine.submit("set_speed", {"fan": 0, "pct": 30}).result(5)
        fans.fail = {"auto"}
        engine.stop()
        thread.join(5)
        assert isinstance(errors[0], FanControlError)


class TestFirmwareTrouble:
    @pytest.mark.parametrize("start", [("set_mode", {"mode": "custom"}), ("set_speed", {"fan": 0, "pct": 30})])
    def test_three_failed_polls_fall_back_to_automatic(self, rig, start):
        rig.do(start[0], **start[1])
        rig.fans.fail = {"read"}
        rig.new_calls()
        rig.poll(2)
        assert rig.state["mode"] != "automatic" and "auto" not in rig.fans.calls
        rig.poll()
        assert rig.state["mode"] == "automatic" and rig.new_calls() == ["auto"]
        assert "switched to Automatic" in rig.state["error"]

    def test_fallback_retries_until_the_hand_back_works(self, rig):
        rig.do("set_speed", fan=0, pct=30)
        rig.fans.fail = {"read", "auto"}
        rig.poll(5)
        rig.new_calls()
        rig.fans.fail = set()
        rig.poll()
        assert rig.new_calls() == ["auto"]

    def test_one_good_poll_resets_the_count(self, rig):
        rig.do("set_mode", mode="custom")
        for _ in range(3):
            rig.fans.fail = {"read"}
            rig.poll(2)
            rig.fans.fail = set()
            rig.poll()
        assert rig.state["mode"] == "custom" and rig.state["error"] == ""

    def test_failed_speed_write_is_sent_again(self, rig):
        rig.fans.fail = {"write"}
        rig.do("set_speed", fan=1, pct=40)
        rig.fans.fail = set()
        rig.new_calls()
        rig.engine.step()
        assert rig.new_calls() == [(1, 40)]

    def test_firmware_ready_later(self, tmp_path):
        fans = FakeFans()
        fans.fail = {"find"}
        rig = Rig(tmp_path, fans, last_mode="custom")
        assert not rig.state["ready"] and rig.state["error"]
        fans.fail = set()
        rig.poll(gap=5)
        assert rig.state["ready"] and rig.state["error"] == ""
        assert fans.calls[0] == "auto" and len(fans.calls) == 3


class TestControl:
    def test_custom_curve_moves_all_fans(self, rig):
        rig.do("set_curve", points=[[40, 30], [80, 70]])
        rig.do("set_mode", mode="custom")
        assert rig.new_calls() == [(0, 40), (1, 40)]
        rig.poll(temp=70)
        assert rig.new_calls() == [(0, 60), (1, 60)]

    def test_critical_temperature_overrides_a_quiet_curve(self, rig):
        rig.do("set_curve", points=[[0, 20], [100, 20]])
        rig.do("set_mode", mode="custom")
        rig.new_calls()
        rig.poll(temp=90)
        assert rig.new_calls() == [(0, 100), (1, 100)]

    def test_only_the_newest_speed_is_sent(self, rig):
        for pct in (30, 40, 50):
            rig.engine.submit("set_speed", {"fan": 0, "pct": pct})
        rig.engine.step()
        assert rig.new_calls() == [(0, 50)]
        assert rig.state["mode"] == "manual"

    def test_automatic_drops_unsent_speeds(self, rig):
        rig.engine.submit("set_speed", {"fan": 0, "pct": 30})
        rig.engine.submit("set_mode", {"mode": "automatic"})
        rig.engine.step()
        assert rig.new_calls() == ["auto"]

    def test_heat_guard_holds_until_cool_then_restores(self, rig):
        rig.do("apply_preset", name="Light")
        rig.new_calls()
        rig.poll(temp=90)
        assert rig.new_calls() == [(0, 100), (1, 100)] and rig.state["heatGuard"]
        rig.do("set_speed", fan=0, pct=60)
        rig.poll(temp=85)
        assert rig.new_calls() == [] and rig.state["heatGuard"]
        rig.poll(temp=79)
        assert rig.new_calls() == [(0, 60), (1, 30)] and not rig.state["heatGuard"]

    def test_heat_guard_gives_an_untouched_fan_back(self, rig):
        rig.do("set_speed", fan=0, pct=30)
        rig.poll(temp=95)
        rig.new_calls()
        rig.poll(temp=60)
        assert rig.new_calls() == ["auto", (0, 30)]

    def test_manual_mode_chosen_while_hot_never_sends_the_low_speed(self, rig):
        rig.poll(temp=95)
        rig.new_calls()
        rig.do("apply_preset", name="Light")
        assert rig.new_calls() == [(0, 100), (1, 100)]

    def test_speeds_are_sent_again_after_sleep(self, rig):
        rig.do("apply_preset", name="Medium")
        rig.new_calls()
        rig.poll()
        assert rig.new_calls() == []
        rig.poll(gap=3600)
        assert rig.new_calls() == [(0, 50), (1, 50)]

    @pytest.mark.parametrize("cpu, gpu", [(50, 85), (85, 50), (85, None)])
    def test_the_hotter_chip_decides(self, rig, cpu, gpu):
        rig.do("set_mode", mode="custom")
        rig.new_calls()
        rig.fans.temp, rig.fans.gpu = cpu, gpu
        rig.poll()
        assert rig.new_calls() == [(0, 100), (1, 100)]
        assert (rig.state["temp"], rig.state["cpuTemp"], rig.state["gpuTemp"]) == (85, cpu, gpu)

    def test_a_hot_gpu_alone_starts_the_heat_guard(self, rig):
        rig.do("apply_preset", name="Light")
        rig.fans.gpu = 90
        rig.poll()
        assert rig.state["heatGuard"] and rig.new_calls()[-2:] == [(0, 100), (1, 100)]

    @pytest.mark.parametrize("start", [("set_mode", {"mode": "custom"}), ("apply_preset", {"name": "Medium"})])
    def test_speeds_are_repeated_every_30_seconds(self, rig, start):
        rig.fans.temp = 75
        rig.poll()
        rig.do(start[0], **start[1])
        rig.new_calls()
        rig.poll(13)
        assert rig.new_calls() == []
        rig.poll(3)
        assert rig.new_calls() == [(0, 50), (1, 50)]

    def test_automatic_never_writes_a_speed(self, rig):
        rig.poll(100, temp=99)
        assert rig.new_calls() == []

    def test_state_shows_the_value_the_firmware_got(self, rig):
        assert rig.state["fans"][0] == {"name": "CPU fan", "rpm": 3150, "pct": None}
        rig.do("set_speed", fan=0, pct=12)
        assert rig.state["fans"][0]["pct"] == 30 and rig.new_calls() == [(0, 30)]

    def test_report_is_answered(self, rig):
        assert rig.do("report") == {"model": "Nitro"}

    def test_changes_survive_a_restart(self, rig, tmp_path):
        rig.do("save_preset", name="Mine", speeds=[35, 45])
        rig.do("set_curve", points=[[30, 25], [70, 90]])
        rig.do("set_mode", mode="custom")
        again = Rig(tmp_path).state
        assert again["mode"] == "custom" and again["curve"] == [[30, 25], [70, 90]]
        assert {"name": "Mine", "speeds": [35, 45], "builtin": False} in again["presets"]


def test_heat_guard_limits():
    guard = HeatGuard()
    assert [guard.update(t) for t in (89, 90, 80, 79, 85)] == [False, True, True, False, False]
