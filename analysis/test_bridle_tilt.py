import pathlib
import unittest

import box_layout as b
import bridle_tilt as m
import train_loads as t


BLUEPRINT = pathlib.Path(__file__).resolve().parents[1] / "docs" / "DESIGN_BLUEPRINTS.md"
BENCH = pathlib.Path(__file__).resolve().parents[1] / "docs" / "BENCH_TESTS.md"


class BridleTilt(unittest.TestCase):
    def test_equal_legs_are_636_4_mm(self):
        # hypot(600, hypot(150, 150)) = hypot(600, 212.132) = 636.396 mm
        self.assertEqual(b.HANG_MM, 600)
        self.assertAlmostEqual(t.CORNER_MM, 212.13, delta=0.01)
        self.assertAlmostEqual(m.equal_mm(), 636.4, delta=0.05)

    def test_five_mm_shifts_the_meeting_point_7_50_mm(self):
        # Lid level: hypot(600, 212.13+s) − hypot(600, 212.13−s) = 5 mm → s = 7.50 mm
        self.assertEqual(m.EXTRA_MM, 5)
        self.assertAlmostEqual(m.apex_shift_mm(), 7.50, delta=0.02)
        self.assertEqual(m.apex_shift_mm(0), 0.0)

    def test_five_mm_adds_about_0_7_deg(self):
        # atan(7.50/600) = 0.716°, written 0.72 and about 0.7 in section 1.2
        self.assertAlmostEqual(m.extra_deg(), 0.72, delta=0.01)
        self.assertAlmostEqual(m.extra_deg(), 0.7, delta=0.05)
        self.assertLess(m.extra_deg(), b.TILT_LIMIT)
        # Second method: rigid bar, centre of mass under the meeting point
        self.assertAlmostEqual(m.rigid_deg(), m.extra_deg(), delta=0.01)

    def test_worst_load_plus_the_error_stays_under_the_limit(self):
        # DESIGN_BLUEPRINTS.md section 1.2, "250 g in bay B and both outside panels": 2.5°
        worst = max(b.balance(load)[3] for load in b.LOADS.values())
        self.assertAlmostEqual(worst, 2.5, delta=0.05)
        self.assertLess(worst + m.extra_deg(), b.TILT_LIMIT)

    def test_documents_quote_the_figures(self):
        blueprint = BLUEPRINT.read_text(encoding="utf-8")
        bench = BENCH.read_text(encoding="utf-8")
        self.assertIn("5 mm too long can add about 0.7°", blueprint)
        self.assertIn("The limit is 5°", blueprint)
        self.assertIn("0.72°", bench)
        self.assertIn("python analysis/bridle_tilt.py", bench)


if __name__ == "__main__":
    unittest.main()
