"""python -m unittest test_drift_check (needs numpy)"""
import csv
import pathlib
import tempfile
import unittest

import numpy as np

import drift_check as c
import drift_study as d


def file(rows):
    path = pathlib.Path(tempfile.mkdtemp()) / "eoss-999.csv"
    with open(path, "w", newline="") as out:
        table = csv.DictWriter(out, ["packettime", "altitude_m", "latitude", "longitude", "info"])
        table.writeheader()
        table.writerows(dict(zip(table.fieldnames, row)) for row in rows)
    return path


class Check(unittest.TestCase):
    def test_flight_numbers_come_back(self):
        # Build a flight from known numbers, then read them off its heights and times.
        steps = d.profile(30000, 6, 5, 1600, 1500)
        seconds = np.concatenate([[0], np.cumsum([s for _, s in steps])])
        up = len(d.slices(1600, 30000))
        z = np.concatenate([np.linspace(1600, 30000, up + 1), np.linspace(30000, 1500, len(steps) - up + 1)[1:]])
        np.testing.assert_allclose(c.numbers(seconds, z), (30000, 6, 5), rtol=1e-6)

    def test_utc_comes_from_the_radio_packet(self):
        # Local time 07:00:00 in the file, 13:00:00 UTC in the packet: six hours are added.
        start, seconds, z, lat, lon = c.track(file([
            ("2026-05-02T07:00:30.000", 1700, 39.1, -104, "/130030h3906.00N/10400.00WO"),
            ("2026-05-02T07:00:00.000", 1600, 39.0, -104, "/130000h3900.00N/10400.00WO"),
            ("2026-05-02T07:00:15.000", 1650, 0.0, 0.0, "/130015h0000.00N/00000.00WO")]))
        self.assertEqual(start.isoformat(), "2026-05-02T13:00:00")
        self.assertEqual(list(seconds), [0, 30])  # in order, and the empty position is gone
        self.assertEqual(list(z), [1600, 1700])

    def test_saved_table_is_sound(self):
        rows = list(csv.DictReader(open(c.TABLE)))
        self.assertEqual(len(rows), len({r["flight"] for r in rows}))
        for r in rows:
            for way in c.WAYS:
                # A miss can never be smaller than the difference between the two drifts (0.1 km rounding each).
                self.assertGreaterEqual(float(r[f"{way}_miss_km"]) + 0.2, abs(float(r[f"{way}_km"]) - float(r["real_km"])))


if __name__ == "__main__":
    unittest.main()
