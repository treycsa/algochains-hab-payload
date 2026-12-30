"""python -m unittest test_forecast_check (needs numpy)"""
import unittest

import numpy as np

import drift_study as d
import forecast_check as w


class Forecast(unittest.TestCase):
    def test_byte_ranges_from_an_index(self):
        index = "1:0:d=2023071000:HGT:10 mb:18 hour fcst:\n2:100:d=2023071000:UGRD:10 mb:18 hour fcst:\n3:250:d=2023071000:VGRD:10 mb:18 hour fcst:\n"
        self.assertEqual(w.parts(index), {(10, 0): (100, 249), (10, 1): (250, None)})

    def test_parts_skips_truncated_and_nonnumeric_index_lines(self):
        # A reset in the middle of an .idx download used to IndexError and lose every good line.
        index = (
            "1:0:d=2023071000:HGT:10 mb:18 hour fcst:\n"
            "2:100:d=2023071000:UGRD:10 mb:18 hour fcst:\n"
            "3:250:d=2023071000:VGRD\n"
            "4\n"
            "5:abc:d=2023071000:UGRD:20 mb:18 hour fcst:\n"
            "6:400:d=2023071000:VGRD:10 mb:18 hour fcst:\n"
        )
        self.assertEqual(w.parts(index), {(10, 0): (100, 399), (10, 1): (400, None)})

    def test_parts_empty_index_is_no_ranges(self):
        self.assertEqual(w.parts(""), {})
        self.assertEqual(w.parts("\n\n"), {})

    def test_forecast_wind_lands_on_the_study_grid(self):
        # A wind that rises evenly with height, latitude and longitude must come through unchanged.
        z = np.array([d.height(p) for p in w.LEVELS])
        row, column = np.arange(w.ROWS) / 2, np.arange(w.COLUMNS) / 2  # degrees from the corner
        one = z[:, None, None] / 1000 + row[None, :, None] + 2 * column[None, None, :]
        out = w.on_study_grid(np.broadcast_to(one, (1, 2) + one.shape))
        self.assertEqual(out.shape, (1, 2, len(d.PRESSURE), d.ROWS, d.COLUMNS))
        for k, r, c in [(3, 0, 0), (10, 5, 7), (18, 83, 139)]:
            self.assertAlmostEqual(float(out[0, 1, k, r, c]), d.HEIGHTS[k] / 1000 + r / 4 + c / 2, places=3)


if __name__ == "__main__":
    unittest.main()
