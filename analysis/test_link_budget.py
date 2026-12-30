import csv
import json
import math
import pathlib
import tempfile
import unittest

import link_budget as k

DOC = pathlib.Path(__file__).resolve().parents[1] / "docs" / "LINK_BUDGET.md"

# LINK_BUDGET.md section 2, 50-byte sealed beacon. Semtech LoRa formula in airtime().
SEALED_TIMES = (
    (9, 125, 0.33, "3.3%"),
    (10, 125, 0.62, "6.2%"),
    (12, 125, 2.30, "23%"),
    (11, 500, 0.29, "2.9%"),
    (12, 500, 0.53, "5.3%"),
)


class Radio(unittest.TestCase):
    def test_airtime_by_hand(self):
        # Unsealed 45-byte fallback. SF12, 500 kHz: symbol 4096 / 500000 = 8.192 ms.
        # Payload 8 + ceil((360 - 48 + 44) / 48) * 5 = 48 symbols. 60.25 * 8.192 = 493.6 ms.
        self.assertAlmostEqual(k.airtime(45, 12, 500), 0.4936, places=4)
        # SF12, 125 kHz: symbol 32.768 ms, so low data rate mode. 8 + ceil(356 / 40) * 5 = 53. 65.25 * 32.768 = 2138.1 ms.
        self.assertAlmostEqual(k.airtime(45, 12, 125), 2.1381, places=4)

    def test_sealed_beacon_times_are_the_settings_table(self):
        """LINK_BUDGET.md section 2: 50-byte sealed beacon, not the 45-byte fallback."""
        self.assertEqual(k.BEACON_BYTES, 50)
        for sf, bw, written, duty in SEALED_TIMES:
            t = k.airtime(k.BEACON_BYTES, sf, bw)
            self.assertEqual(float(f"{t:.2f}"), written, (sf, bw))
            share = t / k.BEACON_PERIOD
            if written == 2.30:
                self.assertEqual(f"{share:.0%}", duty)
            else:
                self.assertEqual(f"{share:.1%}", duty)
        # SF12, 500 kHz by hand: DE off (8.192 ms < 16 ms). 8 + ceil((400 - 48 + 44) / 48) * 5 = 53.
        # Preamble 12.25. 65.25 * 8.192 ms = 534.5 ms, written 0.53 s / 5.3%.
        self.assertAlmostEqual(k.airtime(50, 12, 500), 0.5345, places=4)
        self.assertAlmostEqual(k.airtime(50, 12, 500) / k.airtime(45, 12, 500), 1.083, delta=0.001)

    def test_documents_quote_the_sealed_airtimes(self):
        text = DOC.read_text(encoding="utf-8")
        self.assertIn("A beacon is 50 bytes", text)
        self.assertIn("**0.53 s**", text)
        self.assertIn("**5.3%**", text)
        for _, _, written, duty in SEALED_TIMES:
            self.assertIn(f"{written:.2f} s", text)
            self.assertIn(duty, text)

    def test_rule_limits(self):
        self.assertEqual(k.allowed(12, 500), "one channel")
        self.assertEqual(k.allowed(9, 125), "hop 50 channels")  # 329 ms at 50 bytes
        self.assertEqual(k.allowed(10, 125), "hop inside the packet")  # 616 ms, over 400 ms

    def test_full_power_would_break_the_chip_limit(self):
        # The SX1276 allows 1% duty at +20 dBm. 0.535 s in 10 s is 5.3%. The 45-byte fallback is 4.9%.
        self.assertGreater(k.airtime(k.BEACON_BYTES, 12, 500) / k.BEACON_PERIOD, 0.01)
        self.assertGreater(k.airtime(45, 12, 500) / k.BEACON_PERIOD, 0.01)
        self.assertLessEqual(k.TX_DBM, 17)


class Path(unittest.TestCase):
    def test_free_space_by_hand(self):
        # 20 log10(100 * 915) = 99.23, plus 32.45.
        self.assertAlmostEqual(k.free_space(100), 131.68, delta=0.01)

    def test_overhead(self):
        slant, elevation = k.path(0.001, 30)
        self.assertAlmostEqual(slant, 30, places=3)
        self.assertAlmostEqual(elevation, 90, delta=0.1)

    def test_elevation_by_hand(self):
        # Small angles: height/distance - distance/(2 * 8494.7) = 0.0750 - 0.0235 = 0.0515 rad = 2.95 deg.
        self.assertAlmostEqual(k.path(400, 30)[1], 2.95, delta=0.05)

    def test_horizon_by_hand(self):
        # d = 4.12 * (sqrt(payload m) + sqrt(mast m)), so 400 km with 3 m needs (97.09 - 1.73)^2 = 9,093 m.
        self.assertAlmostEqual(k.lost_below(400, 3), 9.09, delta=0.03)
        self.assertEqual(k.lost_below(5, 3), 0)
        self.assertEqual(k.margin(400, 8, mast_m=3), -math.inf)

    def test_ground_null_and_peak_by_hand(self):
        # At 2.95 deg, sin = 0.05146. Reflection (4 * 0.05146 - 1.7328) / (4 * 0.05146 + 1.7328) = -0.7877.
        # Null at mast = wavelength / (2 sin) = 3.18 m: 20 log10(0.2123) = -13.5 dB. Peak at half that: +5.0 dB.
        self.assertAlmostEqual(k.ground(2.95, 3.183), -13.5, delta=0.1)
        self.assertAlmostEqual(k.ground(2.95, 1.592), 5.05, delta=0.1)

    def test_whip(self):
        self.assertAlmostEqual(k.whip(0), 0)
        self.assertAlmostEqual(k.whip(45), 20 * math.log10(math.cos(math.pi / 2 * math.sqrt(0.5)) / math.sqrt(0.5)))
        self.assertEqual(k.whip(90), -20)


class Budget(unittest.TestCase):
    def test_400_km_by_hand(self):
        # 17 - 0.5 + 0 - 143.75 - 0.5 + 9 - 1 - 2.7 = -122.45 dBm. Site noise 3 dB, needs -130: 4.55 dB left.
        # The whip loses 0.02 dB at 2.9 deg.
        self.assertAlmostEqual(k.margin(400, 30), 4.5, delta=0.05)

    def test_heard(self):
        self.assertAlmostEqual(k.heard(0), 0.5)
        self.assertAlmostEqual(k.heard(k.FADE_SD), 0.8413, places=4)

    def test_mast_amplifier_by_hand(self):
        # Receiver noise figure 174 - 57 - 130 + 20 = 7 dB, 9.7 dB with the cable = 9.33.
        # With 1 dB and 20 dB gain in front: 1.259 + 8.33 / 100 = 1.342. 10 log10(9.33 / 1.342) = 8.4 dB.
        self.assertAlmostEqual(k.mast_gain(0, True), 8.4, delta=0.05)
        # 3 dB of site noise is another 9.29: 10 log10(18.62 / 10.63) = 2.4 dB.
        # Receiver moved up instead: 7.5 dB is 5.62, and 10 log10(18.62 / 14.91) = 1.0 dB.
        self.assertAlmostEqual(k.mast_gain(3, True), 2.4, delta=0.05)
        self.assertAlmostEqual(k.mast_gain(3), 1.0, delta=0.05)


class RealFlight(unittest.TestCase):
    def test_signal_from_rssi_and_snr(self):
        self.assertAlmostEqual(k.signal(-120, 0), -123.01, places=2)
        self.assertAlmostEqual(k.signal(-120, -10), -130.41, places=2)

    def test_summary_is_the_one_in_the_document(self):
        band = k.bands()[400]
        self.assertEqual((band["links"], band["heard"], band["busy"]), (168, 5756, 69))
        self.assertAlmostEqual(band["excess"], 1.3, delta=0.05)


class OffsetStamp(unittest.TestCase):
    """JSON logs write UTC as +00:00. Python 3.9 then cannot subtract the naive flight start, and loses later good Z rows."""

    GOOD = ["2019-06-11T13:28:02Z", json.dumps(["g1"]), json.dumps([-90]),
            json.dumps([1]), json.dumps([43.0]), json.dumps([7.0]), json.dumps([10]), "x"]

    def test_a_utc_offset_is_the_same_as_z(self):
        self.assertEqual(k.seconds("2019-06-11T13:28:00Z"), 0.0)
        self.assertEqual(k.seconds("2019-06-11T13:28:00+00:00"), 0.0)
        self.assertEqual(k.seconds("2019-06-11T13:28:01+00:00"), 1.0)
        self.assertEqual(k.seconds("2019-06-11T13:28:00.000+00:00"), 0.0)
        self.assertEqual(k.seconds("2019-06-11T08:28:00-05:00"), 0.0)

    def test_an_offset_row_does_not_hide_later_z_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "GW_dip.txt"
            with path.open("w", newline="", encoding="utf-8") as out:
                writer = csv.writer(out)
                writer.writerow(["2019-06-11T13:28:01+00:00", json.dumps(["g1"]), json.dumps([-90]),
                                 json.dumps([1]), json.dumps([43.0]), json.dumps([7.0]), json.dumps([10]), "x"])
                writer.writerow(self.GOOD)
            self.assertEqual(list(k.packets(pathlib.Path(folder), "dip")),
                             [(1.0, {"g1": [-90, 1, 43.0, 7.0, 10]}),
                              (2.0, {"g1": [-90, 1, 43.0, 7.0, 10]})])


if __name__ == "__main__":
    unittest.main()
