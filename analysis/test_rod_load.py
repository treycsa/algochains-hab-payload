import pathlib
import unittest

import rod_load as m


BLUEPRINT = pathlib.Path(__file__).resolve().parents[1] / "docs" / "DESIGN_BLUEPRINTS.md"
BENCH = pathlib.Path(__file__).resolve().parents[1] / "docs" / "BENCH_TESTS.md"


class RodLoad(unittest.TestCase):
    def test_hanging_still_is_0_066_n_m(self):
        # 55 g on two 250 mm arms: 0.055 × 9.80665 × 0.250 / 2 = 0.067 N m,
        # written about 0.066 in DESIGN_BLUEPRINTS.md section 1.2.
        self.assertEqual(m.b.BOOM_G, 55)
        self.assertAlmostEqual(m.hanging_n_m(), 0.067, delta=0.001)
        self.assertAlmostEqual(m.hanging_n_m(), 0.066, delta=0.002)

    def test_foam_alone_holds_0_060_n_m(self):
        # Plastic couple at 100 kPa [assumed]: 100e3 × 0.006 × 0.020² / 4 = 0.060 N m.
        self.assertAlmostEqual(m.pin_n_m(), 0.060, delta=0.0005)
        self.assertGreater(m.hanging_n_m(), m.pin_n_m())
        # 25 psi elastic is 172.4 kPa × 0.006 × 0.0004 / 6 = 0.069 N m, still about the hanging load.
        self.assertAlmostEqual(m.foam_pa() / 1000, 172, delta=0.5)
        self.assertAlmostEqual(m.pin_n_m(m.foam_pa(), plastic=False), 0.069, delta=0.001)

    def test_plywood_holds_2_4_n_m(self):
        # Half of 40 × 60 mm at 100 kPa is 120 N, times the 20 mm wall: 2.4 N m.
        self.assertAlmostEqual(m.ply_n_m(), 2.4, delta=0.05)
        self.assertGreater(m.ply_n_m() / m.hanging_n_m(), 30)
        self.assertAlmostEqual(m.ply_g(), 9, delta=1)

    def test_k1_has_4_mm_spare(self):
        # Rods 200 mm apart, 40 mm patches, K1 6 in (152.4 mm) wide: 3.8 mm each side, written 4.
        self.assertAlmostEqual(m.K1_M[0], 0.1524, delta=0.0001)
        self.assertAlmostEqual(m.k1_spare_m() * 1000, 4, delta=0.3)
        self.assertGreater(m.k1_spare_m(), 0)
        # 60 mm across the face would overlap K1.
        self.assertLess(m.k1_spare_m(0.060), 0)

    def test_documents_quote_the_figures(self):
        blueprint = BLUEPRINT.read_text(encoding="utf-8")
        bench = BENCH.read_text(encoding="utf-8")
        self.assertIn(m.table(), bench)
        self.assertIn("0.066 N m against 0.060", blueprint)
        self.assertIn("about 2.4 N m", blueprint)
        self.assertIn("4 mm to spare", blueprint)
        self.assertIn("0.067 N m", bench)
        self.assertIn("0.060 N m", bench)
        self.assertIn("2.4 N m", bench)
        self.assertIn("4 mm", bench)

    def test_write_keeps_the_rest_of_the_sheet(self):
        text = BENCH.read_text(encoding="utf-8")
        try:
            m.write()
            after = BENCH.read_text(encoding="utf-8")
            self.assertEqual(after, text)
            self.assertIn("## T5. Parachute", after)
            self.assertIn("python analysis/drop_height.py --write", after)
        finally:
            BENCH.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
