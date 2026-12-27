import pytest

from acerfancontrol.curve import CurveController, FanCurve


class TestFanCurveInterpolate:
    def test_exact_breakpoint_returns_its_value(self):
        curve = FanCurve([(30, 20), (50, 50), (70, 100)])
        assert curve.interpolate(50) == 50

    def test_interpolates_linearly_between_breakpoints(self):
        curve = FanCurve([(30, 20), (50, 60)])
        assert curve.interpolate(40) == 40

    def test_below_lowest_breakpoint_clamps_to_first_value(self):
        curve = FanCurve([(30, 20), (70, 100)])
        assert curve.interpolate(10) == 20

    def test_above_highest_breakpoint_clamps_to_last_value(self):
        curve = FanCurve([(30, 20), (70, 100)])
        assert curve.interpolate(90) == 100

    def test_unsorted_input_points_are_sorted_by_temp(self):
        curve = FanCurve([(70, 100), (30, 20)])
        assert curve.interpolate(30) == 20
        assert curve.interpolate(70) == 100

    def test_single_point_curve_returns_constant(self):
        curve = FanCurve([(50, 40)])
        assert curve.interpolate(0) == 40
        assert curve.interpolate(100) == 40


def run(points, temps, every=1.0):
    """The speed after each reading."""
    controller, speed, seen = CurveController(FanCurve(points)), None, []
    for number, temp in enumerate(temps):
        new = controller.next_speed(temp, number * every)
        speed = speed if new is None else new
        seen.append(speed)
    return seen


def changes(seen):
    return sum(a != b for a, b in zip(seen, seen[1:], strict=False))


LINE = [(0, 0), (100, 100)]


class TestCurveController:
    def test_lasting_heat_raises_the_speed_within_seconds(self):
        seen = run(LINE, [40] * 10 + [80] * 10)
        assert seen[9] == 40 and seen[11] > 40 and seen[15] == 80

    def test_values_that_could_nearly_stop_a_fan_are_never_given(self):
        assert run(LINE, [4]) == [0]
        assert all(run(LINE, [temp]) == [30] for temp in range(5, 35))

    @pytest.mark.parametrize("every", [0.5, 2, 5])
    def test_a_higher_speed_stays_30_seconds_whatever_the_read_interval(self, every):
        hot = int(20 / every)
        seen = run([(40, 30), (80, 80)], [80] * hot + [40] * int(120 / every), every)
        first_fall = next(at for at, speed in enumerate(seen) if speed < 80)
        assert 30 <= (first_fall - (hot - 1)) * every <= 40
        assert all(a - b in (0, 10) for a, b in zip(seen, seen[1:], strict=False)) and seen[-1] == 30

    def test_short_jumps_do_not_move_the_fans_up_and_down(self):
        # Like the log of 2026-12-27: about 60 C with a jump to 92 C every 20 seconds, on the curve of that day.
        temps = ([58, 62, 60, 92, 91, 64, 59, 61, 57, 63] + [60, 58, 61, 59, 62, 60, 57, 60, 61, 59]) * 30
        seen = run([(61, 30), (75, 50), (90, 60)], temps)
        assert changes(seen) <= 3 and max(seen) <= 50

    def test_steady_temperature_between_two_steps_does_not_hunt(self):
        assert changes(run(LINE, [55, 54] * 100)) == 0
        assert changes(run(LINE, [5, 4] * 100)) == 0

    def test_never_faster_than_the_curve(self):
        assert max(run([(61, 30), (75, 50), (90, 60)], [70, 90, 95, 99, 100, 105] * 20)) == 60
