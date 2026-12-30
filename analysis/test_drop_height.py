import math
import pathlib
import tempfile
import unittest

import drop_height as m
import flight_budget as f
import requirements as r

SHEET = pathlib.Path(__file__).resolve().parents[1] / "docs" / "BENCH_TESTS.md"


class DropHeight(unittest.TestCase):
    def test_formula_by_hand(self):
        # 4.5² / (2 × 9.80665) = 20.25 / 19.6133 = 1.0325 m
        self.assertAlmostEqual(m.height(4.5), 1.03, delta=0.005)
        # 4.60² / (2 × 9.80665) = 21.16 / 19.6133 = 1.0789 m
        self.assertAlmostEqual(m.height(4.60), 1.08, delta=0.005)
        # 4.66² / (2 × 9.80665) = 21.7156 / 19.6133 = 1.1072 m
        self.assertAlmostEqual(m.height(4.66), 1.11, delta=0.005)
        # 5² / (2 × 9.80665) = 1.2746 m. The old 1.3 m proposal was this, rounded.
        self.assertAlmostEqual(m.height(5.0), 1.27, delta=0.005)
        # 4.2² / (2 × 9.80665) = 0.8994 m
        self.assertAlmostEqual(m.height(4.2), 0.90, delta=0.005)

    def test_height_and_speed_invert(self):
        for speed in (4.2, 4.5, 4.60, 4.66, 5.0):
            self.assertAlmostEqual(m.speed_from(m.height(speed)), speed, places=12)

    def test_dummy_from_three_metres(self):
        # √(2 × 9.80665 × 3) = 7.6707 m/s, written 7.7 m/s in the bench sheet
        self.assertAlmostEqual(m.speed_from(m.DUMMY_M), 7.7, delta=0.05)
        self.assertAlmostEqual(m.speed_from(3), 7.7, delta=0.05)

    def test_quoted_speeds_are_the_budget(self):
        full = list(f.design_cases())[-1]
        self.assertAlmostEqual(full["sea"], 4.2, delta=0.05)
        self.assertAlmostEqual(full["high"], 4.5, delta=0.05)
        # Without the untabled +60 g the printed table is still 4.60. With it, Flight 1 is 4.66.
        self.assertAlmostEqual(r.expected(r.LAND_AT, r.BAY_LIMIT_KG) * r.thinner(35), 4.60, delta=0.005)
        names = [name for name, _, _ in m.cases()]
        self.assertEqual(names[0], "Design, full bays, sea level")
        self.assertEqual(names[2], "Flight 1, 35 °C at 1,500 m")
        self.assertEqual(m.cases()[0][1], 4.2)
        self.assertEqual(m.cases()[1][1], 4.5)
        self.assertEqual(m.cases()[2][1], 4.66)
        self.assertEqual(m.cases()[3][1], 5.0)

    def test_flight_1_includes_the_untabled_sixty_grams(self):
        """FLIGHT_BUDGET.md section 2: after the +60 g, Flight 1 lands at 4.66 m/s.
        That drop from rest is 1.11 m. T4 stays 1.3 m (the 5 m/s limit)."""
        paper = (m.HERE.parent / "docs" / "FLIGHT_BUDGET.md").read_text(encoding="utf-8")
        self.assertIn("Flight 1 then lands at about 4.66 m/s", paper)
        self.assertEqual(m.UNTABLED_KG, 0.060)
        kg = r.load(r.BAY_LIMIT_KG)
        warm = r.expected(r.LAND_AT, r.BAY_LIMIT_KG) * r.thinner(35)
        heavier = warm * math.sqrt((kg + m.UNTABLED_KG) / kg)
        self.assertAlmostEqual(heavier, 4.66, delta=0.005)
        self.assertEqual(f"{heavier:.2f}", "4.66")
        self.assertAlmostEqual(m.flight1_speed(), heavier)
        self.assertEqual(m.cases()[2][1], 4.66)
        self.assertEqual(f"{m.height(4.66):.2f}", "1.11")
        self.assertEqual(m.proposed(), 1.3)
        sheet = SHEET.read_text(encoding="utf-8")
        self.assertIn("| Flight 1, 35 °C at 1,500 m | 4.66 m/s | 1.11 m |", sheet)

    def test_proposed_height_covers_every_landing(self):
        self.assertEqual(m.proposed(), 1.3)
        self.assertGreaterEqual(m.speed_from(m.proposed()), max(speed for _, speed, _ in m.cases()))

    def test_document_has_the_table_and_the_limit(self):
        text = SHEET.read_text(encoding="utf-8")
        self.assertIn(m.table(), text)
        self.assertIn("| Height for the real electronics (proposed) | At least 1.3 m, which hits at 5 m/s |", text)
        self.assertIn("7.7 m/s", text)

    def test_write_empty_sheet_reports_input_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "BENCH_TESTS.md"
            path.write_text("", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "need one start marker and one end marker"):
                m.write(path)

    def test_write_missing_end_marker_reports_input_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "BENCH_TESTS.md"
            path.write_text(f"head\n{m.START}\nrest\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "need one start marker and one end marker"):
                m.write(path)

    def test_write_duplicate_start_marker_reports_input_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "BENCH_TESTS.md"
            path.write_text(f"{m.START}\n{m.START}\n{m.END}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "need one start marker and one end marker"):
                m.write(path)

    def test_write_end_before_start_reports_input_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "BENCH_TESTS.md"
            path.write_text(f"{m.END}\n{m.START}\nmore\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "end marker is before the start marker"):
                m.write(path)

    def test_write_truncated_utf8_reports_input_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "BENCH_TESTS.md"
            path.write_bytes(b"ok \xff\xfe " + m.START.encode() + b" " + m.END.encode())
            with self.assertRaisesRegex(ValueError, "not UTF-8"):
                m.write(path)

    def test_write_keeps_the_rest_of_the_sheet(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "BENCH_TESTS.md"
            path.write_text(f"head\n{m.START}\nold\n{m.END}\ntail\n", encoding="utf-8")
            m.write(path)
            text = path.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("head\n"))
            self.assertTrue(text.endswith("tail\n"))
            self.assertIn(m.table(), text)
            self.assertNotIn("old", text)


if __name__ == "__main__":
    unittest.main()
