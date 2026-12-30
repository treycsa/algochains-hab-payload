import unittest

try:
    import drift_study as d
    import numpy as np
except ImportError:
    d = None


@unittest.skipIf(d is None, "needs numpy")
class Drift(unittest.TestCase):
    def test_heights_match_published_1976_table(self):
        # 1976 table: 500 hPa is 5,574 m, 100 hPa is 16,180 m, 10 hPa is 31,055 m (geopotential), 31,207 m geometric.
        for hpa, metres in [(500, 5579), (100, 16221), (10, 31207)]:
            self.assertAlmostEqual(d.height(hpa), metres, delta=20)

    def test_steady_wind_carries_it_speed_times_time(self):
        winds = np.zeros((2, 2, len(d.PRESSURE), d.ROWS, d.COLUMNS))
        winds[0, 0] = 10  # first flight: 10 m/s from the west
        winds[1, 1] = -10  # second flight: 10 m/s from the north
        steps = d.profile(32000, 5, 4.5)
        lats, lons = d.fly(winds, 40, -110, steps)
        km = 10 * sum(s for _, s in steps) / 1000
        np.testing.assert_allclose(d.distance(40, -110, lats, lons), km, rtol=0.001)
        self.assertGreater(lons[0], -110)
        self.assertLess(lats[1], 40)

    def test_climb_time_by_hand(self):
        # 31,000 m at 5 m/s is 6,200 s, in 124 steps of 250 m.
        self.assertAlmostEqual(sum(s for _, s in d.profile(32000, 5, 4.5)[:124]), 6200)

    def test_normal_case_uses_the_reviewed_landing_speed(self):
        self.assertEqual(d.CASES["normal"][2], 4.5)

    def test_wind_between_levels_is_blended(self):
        winds = np.zeros((1, 2, len(d.PRESSURE), d.ROWS, d.COLUMNS))
        winds[0, 0, 10] = 20
        middle = (d.HEIGHTS[10] + d.HEIGHTS[11]) / 2
        _, lons = d.fly(winds, 0.0 + 30, -110, [(middle, 1000)])
        self.assertAlmostEqual(float(d.distance(30, -110, 30, lons[0])), 10.0, delta=0.05)

    def test_height_rejects_nan_and_non_positive_hpa(self):
        for hpa in (float("nan"), 0, -1, float("inf")):
            with self.assertRaisesRegex(ValueError, "pressure must be a finite number of hPa greater than 0"):
                d.height(hpa)

    def test_fly_at_the_pole_does_not_report_zero_km(self):
        winds = np.zeros((1, 2, len(d.PRESSURE), d.ROWS, d.COLUMNS))
        winds[0, 0] = 10
        steps = d.profile(32000, 5, 4.5)
        with self.assertRaisesRegex(ValueError, "latitude cannot be a pole"):
            d.fly(winds, 90, 0, steps)
        with self.assertRaisesRegex(ValueError, "latitude cannot be a pole"):
            d.fly(winds, -90, 0, steps)


if __name__ == "__main__":
    unittest.main()
