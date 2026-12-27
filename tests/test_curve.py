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


def speeds(points, temps, **options):
    controller = CurveController(FanCurve(points), **options)
    return [controller.next_speed(temp) for temp in temps]


LINE = [(0, 0), (100, 100)]


class TestCurveController:
    def test_rises_at_once_in_steps_of_ten(self):
        assert speeds(LINE, [40, 44, 45, 75]) == [40, None, 50, 80]

    def test_values_that_could_nearly_stop_a_fan_are_never_given(self):
        assert speeds(LINE, [4]) == [0]
        assert all(speeds(LINE, [temp]) == [30] for temp in range(5, 35))

    def test_falls_after_two_lower_readings_then_one_step_each(self):
        assert speeds([(40, 0), (80, 70)], [80, 30, 30, 30, 30, 30, 30, 30]) == [70, None, 60, 50, 40, 30, 0, None]

    def test_a_warm_reading_starts_the_wait_again(self):
        assert speeds(LINE, [80, 50, 80, 50, 50]) == [80, None, None, None, 70]

    def test_a_rise_ends_the_fall_at_once(self):
        assert speeds(LINE, [80, 40, 40, 85]) == [80, None, 70, 90]

    def test_steady_temperature_between_two_steps_does_not_hunt(self):
        assert speeds(LINE, [55, 54, 55, 54, 54, 54]) == [60, None, None, None, None, None]
        assert speeds(LINE, [5, 4, 5, 4, 4, 4]) == [30, None, None, None, None, None]

    def test_from_90_degrees_full_speed_whatever_the_curve(self):
        assert speeds([(0, 0), (100, 0)], [89, 90, 95]) == [0, 100, None]
