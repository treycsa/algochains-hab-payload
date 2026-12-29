import pathlib
import unittest

import corner_angle as m


BLUEPRINT = pathlib.Path(__file__).resolve().parents[1] / "docs" / "DESIGN_BLUEPRINTS.md"
BENCH = pathlib.Path(__file__).resolve().parents[1] / "docs" / "BENCH_TESTS.md"


class CornerAngle(unittest.TestCase):
    def test_45_mm_triangle_at_100_kpa_is_16_lb(self):
        # 0.5 x 45 x 45 mm = 10.125 cm². 10.125e-4 x 100 kPa = 101.25 N into the foam.
        # The sling turns 90°: 101.25 / √2 = 71.6 N = 16.1 lb.
        self.assertAlmostEqual(m.triangle_m2() * 1e4, 10.125, delta=0.001)
        self.assertAlmostEqual(m.foam_n(m.triangle_m2()), 101.25, delta=0.05)
        self.assertAlmostEqual(m.leg_lb(m.triangle_m2()), 16, delta=0.2)

    def test_that_is_far_below_the_186_lb_share(self):
        self.assertAlmostEqual(m.share_lb(), 186, delta=0.5)
        self.assertAlmostEqual(m.share_lb() / m.leg_lb(m.triangle_m2()), 11.5, delta=0.2)
        # 1,170 N / 100 kPa = 117 cm², written about 120
        self.assertAlmostEqual(m.corner_n(), 1170, delta=2)
        self.assertAlmostEqual(m.area_for(m.corner_n()) * 1e4, 117, delta=1)

    def test_a_square_face_would_still_be_too_small(self):
        # If "45 mm sides" were a 45 × 45 mm square instead, the hold is twice 16 lb.
        square = m.SIDE_M ** 2
        self.assertAlmostEqual(m.leg_lb(square), 32, delta=0.5)
        self.assertLess(m.leg_lb(square), m.share_lb() / 5)

    def test_documents_quote_the_figures(self):
        blueprint = BLUEPRINT.read_text(encoding="utf-8")
        bench = BENCH.read_text(encoding="utf-8")
        self.assertIn(m.table(), bench)
        self.assertIn("would hold only about 16 lb in each leg", blueprint)
        self.assertIn("about 120 cm²", blueprint)
        self.assertIn("186 lb", blueprint)
        self.assertIn("16 lb", bench)
        self.assertIn("117 cm²", bench)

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
