import contextlib
import io
import pathlib
import sys
import tempfile
import unittest

try:
    import drift_study as d
    import numpy as np
except ImportError:
    d = None


def site_file(text=None, data=None, name="sites.csv"):
    path = pathlib.Path(tempfile.mkdtemp()) / name
    if data is not None:
        path.write_bytes(data)
    else:
        path.write_text(text)
    return path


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

    def test_site_csv_reads_a_finite_row(self):
        path = site_file("name,lat,lon\nField,40.0,-110.0\n")
        self.assertEqual(d.load_sites(path), [("Field", 40.0, -110.0)])

    def test_empty_site_csv_is_no_sites(self):
        self.assertEqual(d.load_sites(site_file("")), [])
        self.assertEqual(d.load_sites(site_file("name,lat,lon\n")), [])

    def test_site_csv_requires_longitude_column(self):
        path = site_file("name,lat\nField,40.0\n")
        with self.assertRaisesRegex(ValueError, "missing required column.*lon"):
            d.load_sites(path)

    def test_site_csv_rejects_short_rows(self):
        path = site_file("name,lat,lon\nField,40.0\n")
        with self.assertRaisesRegex(ValueError, r":2: row has missing or extra values"):
            d.load_sites(path)

    def test_site_csv_rejects_non_numeric_coordinates(self):
        path = site_file("name,lat,lon\nField,north,-110.0\n")
        with self.assertRaisesRegex(ValueError, r":2: lat and lon must be numbers"):
            d.load_sites(path)

    def test_site_csv_rejects_nan_coordinates(self):
        path = site_file("name,lat,lon\nField,nan,-110.0\n")
        with self.assertRaisesRegex(ValueError, r":2: lat and lon must be finite"):
            d.load_sites(path)

    def test_truncated_utf8_is_not_a_site_list(self):
        path = site_file(data=b"name,lat,lon\nField,40.0,-1\xff")
        with self.assertRaisesRegex(ValueError, "not UTF-8"):
            d.load_sites(path)

    def test_zero_climb_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "climb and landing speeds"):
            d.profile(32000, 0, 4.5)
        with self.assertRaisesRegex(ValueError, "climb and landing speeds"):
            d.profile(32000, 5, 0)

    def test_nan_profile_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "finite"):
            d.profile(32000, float("nan"), 4.5)
        with self.assertRaisesRegex(ValueError, "finite"):
            d.fly(np.zeros((1, 2, len(d.PRESSURE), d.ROWS, d.COLUMNS)), float("nan"), -110, [(2000, 10)])

    def test_damaged_site_csv_exits_without_traceback(self):
        path = site_file("name,lat\nField,40.0\n")
        old, sys.argv = sys.argv, ["drift_study.py", str(path)]
        buf, err = io.StringIO(), io.StringIO()
        try:
            with self.assertRaises(SystemExit) as caught:
                with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
                    d.main()
        finally:
            sys.argv = old
        message = str(caught.exception)
        self.assertIn("missing required column", message)
        self.assertNotIn("Traceback", buf.getvalue() + err.getvalue() + message)

    def test_truncated_wind_cache_is_a_short_error(self):
        folder = pathlib.Path(tempfile.mkdtemp())
        (folder / "w2021.npy").write_bytes(b"not a wind cache")
        with self.assertRaisesRegex(ValueError, "not a wind cache"):
            d.load(folder)


if __name__ == "__main__":
    unittest.main()
