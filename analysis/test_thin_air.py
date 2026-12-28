"""Test the thin-air figures.   python -m unittest test_thin_air   (from this folder)"""
import contextlib
import io
import pathlib
import unittest

import thin_air as m

DOCS = pathlib.Path(__file__).resolve().parents[1] / "docs"
BIG = (100.0, 100.0)


class ThinAir(unittest.TestCase):
    def test_radiation_by_hand(self):
        # two surfaces at 300 and 300 K: 4 x 0.9 x 5.67e-8 x 300^3 = 5.51 W/m2.K
        self.assertAlmostEqual(m.radiation(300, 300), 5.51, places=2)

    def test_still_air_by_hand(self):
        # no pressure, so no rising air. 100 x 100 mm: length sqrt(0.02) = 0.1414 m, air at 300 K 0.0262 W/m.K
        # 0.02 x 3.19 x 0.0262 / 0.1414 = 0.01183, radiation 0.02 x 5.51 = 0.1103, together 0.1221 W/K
        self.assertAlmostEqual(m.conductance(BIG, 300.0, 300.0, 1e-6), 0.1221, delta=0.0005)

    def test_rising_air_against_the_textbook_plate(self):
        # upright plate 0.1 m high, 330 K in air at 300 K: McAdams' simple rule 1.42 x (30 / 0.1)^0.25 = 5.9 W/m2.K
        air = m.conductance(BIG, 330.0, 300.0, m.SEA) / 0.02 - m.radiation(330.0, 300.0)
        self.assertAlmostEqual(air, 5.9, delta=0.9)

    def test_foam_by_hand(self):
        # 0.035 x 3.19 x 0.1414 = 0.01579 W/K, so 1 W makes it 63 K warmer, at any pressure
        self.assertAlmostEqual(m.rise(1.0, BIG, 20, m.SEA, in_foam=True), 63.3, delta=0.1)
        self.assertAlmostEqual(m.rise(1.0, BIG, 20, m.HIGH, in_foam=True), 63.3, delta=0.1)

    def test_directions(self):
        def at(p=m.SEA, mm=m.CONVERTER_MM, **how):
            return m.rise(0.44, mm, 20, p, **how)
        self.assertGreater(at(m.HIGH), at())
        self.assertLess(at(mm=(40, 40)), at())
        self.assertLess(at(wires=4), at())
        self.assertGreater(at(in_foam=True), at(m.HIGH))

    def test_most_watts_is_the_other_way_round(self):
        for mm in m.SIZES:
            for _, ambient, pressure in m.PLACES:
                watts = m.most_watts(mm, ambient, pressure)
                self.assertAlmostEqual(ambient + m.rise(watts, mm, ambient, pressure), m.FOAM_LIMIT_C, places=3)
        self.assertEqual(m.most_watts(BIG, 80, m.SEA), 0)

    def test_the_proposals_hold(self):
        plate = m.lost(5.0)
        for _, ambient, pressure in m.PLACES:
            self.assertLess(ambient + m.rise(plate, (40, 40), ambient, pressure), m.FOAM_LIMIT_C - 10)
        self.assertLess(55 + m.rise(m.lost(0.52), m.CONVERTER_MM, 55, m.SEA), m.FOAM_LIMIT_C)
        self.assertLess(55, m.CELL_LIMIT_C)

    def test_document_has_these_figures(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            m.report()
        text = (DOCS / "THIN_AIR.md").read_text(encoding="utf-8")
        for line in out.getvalue().splitlines():
            if line.startswith("|"):
                self.assertIn(line, text)


if __name__ == "__main__":
    unittest.main()
