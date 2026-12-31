import unittest

import foam_sheet as s


class Sheet(unittest.TestCase):
    def setUp(self):
        self.text = s.BLUEPRINT.read_text(encoding="utf-8")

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


if __name__ == "__main__":
    unittest.main()
