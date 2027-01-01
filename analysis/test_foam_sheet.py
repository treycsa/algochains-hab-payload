import pathlib
import tempfile
import unittest

import foam_sheet as s


def table(*rows):
    lines = ["| Panel | Size (mm) | Qty | Notes |", "|---|---|---:|---|"]
    lines.extend(rows)
    return "\n".join(lines) + "\n"


class Sheet(unittest.TestCase):
    def setUp(self):
        self.text = s.load()

    def test_one_sheet_is_87_percent_full(self):
        # 2*300*210 + 2*260*210 + 2*300*300 + 2*220*170 + 2*220*70 + 2*130*70
        # + 400*150 + 2*130*100 = 625000. 625000/720000 = 86.8056%, which prints 87.
        # The same sum with the old 220 mm strips was 643000/720000 = 89.3056%, the old 89%.
        self.assertEqual(s.fill_mm2(self.text), 625_000)
        self.assertEqual(s.SHEET, (1200, 600))
        self.assertEqual(s.fill_percent(self.text), 87)
        self.assertIn("fill 87% of one sheet", self.text)
        self.assertNotIn("fill 89% of one sheet", self.text)

    def test_the_posts_fit_on_that_sheet(self):
        placed = s.pack(s.counted(self.text) + s.posts(self.text))
        self.assertIsNotNone(placed)
        self.assertFalse(s.overlaps(placed))
        self.assertEqual(len(placed), 18)
        self.assertIn("the two posts fit on that sheet", self.text)
        self.assertNotIn("no longer fit", self.text)

    def test_a_truncated_row_keeps_later_good_panels(self):
        text = table(
            "| South wall | 300 × 210 | 1 | |",
            "| Lid | 300 × 300",
            "| East wall | 260 × 210 | 1 | |",
        )
        self.assertEqual(s.counted(text), [("South wall", 300, 210), ("East wall", 260, 210)])
        self.assertEqual(s.fill_mm2(text), 300 * 210 + 260 * 210)

    def test_a_blank_qty_keeps_later_good_panels(self):
        text = table(
            "| South wall | 300 × 210 | 1 | |",
            "| Lid | 300 × 300 |  | |",
            "| East wall | 260 × 210 | 1 | |",
        )
        self.assertEqual(s.counted(text), [("South wall", 300, 210), ("East wall", 260, 210)])

    def test_a_nonnumeric_qty_keeps_later_good_panels(self):
        text = table(
            "| South wall | 300 × 210 | 1 | |",
            "| Lid | 300 × 300 | x | |",
            "| East wall | 260 × 210 | 1 | |",
        )
        self.assertEqual(s.counted(text), [("South wall", 300, 210), ("East wall", 260, 210)])

    def test_a_post_with_no_size_keeps_later_good_posts(self):
        text = table(
            "| Post under the camera | offcuts | 1 | |",
            "| Post under the backup tracker | 188 × 69 | 1 | |",
        )
        self.assertEqual(s.posts(text), [("Post under the backup tracker", 188, 69)])

    def test_an_empty_cut_list_is_no_panels(self):
        self.assertEqual(s.counted(""), [])
        self.assertEqual(s.posts(""), [])
        self.assertEqual(s.fill_mm2(""), 0)
        self.assertEqual(s.fill_percent(""), 0)
        self.assertEqual(s.pack([]), [])

    def test_truncated_utf8_reports_input_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "DESIGN_BLUEPRINTS.md"
            path.write_bytes(b"| Panel | Size (mm) | Qty | Notes |\n\xff")
            with self.assertRaisesRegex(ValueError, "not UTF-8"):
                s.load(path)


if __name__ == "__main__":
    unittest.main()
