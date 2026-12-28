import unittest

import box_layout as b
import flight_budget as f


class Layout(unittest.TestCase):
    def test_everything_fits(self):
        self.assertEqual(b.clashes(), [])
        self.assertEqual(b.inner_outside(), (220, 170, 110))

    def test_a_clash_is_found(self):
        old = b.INSIDE["GPS"]
        try:
            b.INSIDE["GPS"] = ((30, 79, 44), (40, 40, 10), 12)
            self.assertIn(("Satellite modem", "GPS"), b.clashes())
            b.INSIDE["GPS"] = ((150, 79, 44), (40, 40, 10), 12)
            self.assertIn(("GPS", "wall"), b.clashes())
        finally:
            b.INSIDE["GPS"] = old

    def test_antennas_are_apart(self):
        self.assertGreaterEqual(b.apart("GPS", "Satellite modem"), 100)

    def test_inner_foam_by_hand(self):
        # 2 x (0.22 x 0.17 + 0.22 x 0.07 + 0.13 x 0.07) = 0.1238 m2, times 220 g / 0.46 m2
        self.assertAlmostEqual(b.inner_foam_g(), 59.2, delta=0.1)

    def test_south_panel_clears_the_camera_window(self):
        # a 4 x 6 inch panel lying flat is 102 mm high. The window is 60 mm high, centred 159 mm above the floor
        self.assertLessEqual(b.KEEPSAKES["K1, south face"][2] + 102 / 2, 159 - 60 / 2)

    def test_a_heavier_plate_still_hangs_within_the_limit(self):
        old = b.BOOM_G
        try:
            b.BOOM_G = 113    # printed solid, from the volume in the 3D model
            self.assertLess(max(b.balance(load)[3] for load in b.LOADS.values()), b.TILT_LIMIT)
        finally:
            b.BOOM_G = old

    def test_hangs_straight(self):
        for name, load in b.LOADS.items():
            self.assertLess(b.balance(load)[3], b.TILT_LIMIT, name)

    def test_bay_that_is_off_the_middle(self):
        # 250 g at x = 75 is 55 mm from the middle: it moves the centre by 250 x 55 / total
        empty, one = b.balance(b.LOADS["All empty"]), b.balance(b.LOADS["Flight 1, 250 g in one bay"])
        self.assertAlmostEqual(one[1][0], (empty[0] * empty[1][0] + 250 * 75) / one[0])

    def test_blueprint(self):
        text = (f.pathlib.Path(b.__file__).resolve().parent.parent / "docs" / "DESIGN_BLUEPRINTS.md").read_text(encoding="utf-8")
        for name, load in b.LOADS.items():
            total, _, off, tilt = b.balance(load)
            self.assertIn(f"| {name} | {total:,.0f} g | {off:.0f} mm | {tilt:.1f}° |", text)
        self.assertIn(f"converging {b.HANG_MM} mm above the lid", text)

    def test_same_weight_as_the_flight_budget(self):
        extra = sum(f.CORRECTIONS.values())
        for name, load in (("empty bays", "All empty"), ("full bays", "All full, 900 g")):
            self.assertAlmostEqual(b.balance(b.LOADS[load])[0] / 1000, f.BLUEPRINT[name] + extra, delta=0.02)


if __name__ == "__main__":
    unittest.main()
