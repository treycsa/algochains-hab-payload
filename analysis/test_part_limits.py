import pathlib
import unittest

import part_limits as m


class PartLimits(unittest.TestCase):
    def test_table_is_complete(self):
        ids = [r["id"] for r in m.rows()]
        self.assertEqual(len(ids), len(set(ids)))
        for r in m.rows():
            self.assertIn(r["place"], m.PLACES)
            self.assertIn(r["rating_of"], ("part", "chip", "similar part", "none"))
            self.assertEqual(r["rating_of"] == "none", r["low_c"] == "", r["id"])
            self.assertTrue(r["source"], r["id"])

    def test_verdicts(self):
        row = lambda low, place: {"low_c": low, "place": place}
        self.assertEqual(m.verdict(row("", "inner")), "unknown")
        self.assertEqual(m.verdict(row("-40", "inner")), "covered, 10 °C to spare")
        self.assertEqual(m.verdict(row("-30", "inner")), "covered, nothing to spare")
        self.assertEqual(m.verdict(row("-25", "inner")), "short by 5 °C")
        self.assertEqual(m.verdict(row("-40", "outside")), "short by 40 °C")
        self.assertEqual(m.verdict(row("-40", "not stated")), "only in the inner box")
        self.assertEqual(m.verdict(row("-25", "not stated")), "short")

    def test_only_the_gps_is_rated_for_the_height(self):
        stated = {r["part"]: float(r["top_m"]) for r in m.rows() if r["top_m"]}
        self.assertEqual({p for p, top in stated.items() if top >= m.BURST_M}, {"GPS (MAX-M10S)"})
        self.assertEqual(len(stated), 2)

    def test_figures_quoted(self):
        # 0.470 + 0.060 + 0.025 + 0.007 + 0.120 = 0.682 A, 0.5 A more for each bay; 0.562 + 1.1 = 1.662 A
        self.assertAlmostEqual(m.shared_amps(), 0.682)
        self.assertAlmostEqual(m.shared_amps(1), 1.182)
        self.assertAlmostEqual(m.shared_amps(2), 1.682)
        self.assertAlmostEqual(m.shared_amps(radio=m.RADIO_FULL_A), 1.662)
        self.assertLess(m.shared_amps(1), m.CONVERTER_A)
        self.assertGreater(m.shared_amps(2), m.CONVERTER_A)
        for case in ("cold", "middle"):
            self.assertAlmostEqual(m.minutes_below(-25, case), 120, delta=12)
        self.assertAlmostEqual(m.h.run("cold", nested="core", hold=-25.0)["wh"], 9.1, delta=0.05)
        # the deck figure comes from the heat model
        self.assertAlmostEqual(m.h.run("cold", nested="core", hold=-30.0)["avionics"], m.COLDEST_C["deck"], delta=0.5)

    def test_document_matches_the_table(self):
        self.assertIn(m.table(), m.DOC.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
