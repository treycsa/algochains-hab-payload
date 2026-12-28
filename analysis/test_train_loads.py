import unittest

import failure_modes as m
import train_loads as t


class TrainLoads(unittest.TestCase):
    def test_filling_agrees_with_the_manual(self):
        """Its example in section 7.3.7.5: 4,800 lb under two parachutes of 3,661 ft2 each, 155.6 ft/s, 2.87 s to fill. A = 0.0471."""
        kg, density, speed, area = 4800 * 0.45359, 0.0019569 * 515.38, 155.6 * 0.3048, 2 * 3661 * 0.092903
        share = t.filling(kg, density, speed, 2.87, area, weight=0) / (density * speed ** 2 / 2 * area)
        self.assertAlmostEqual(share, (1.5 * 0.0471) ** (2 / 3) / 2.25, delta=0.001)        # the exact solution, 0.076
        self.assertTrue(0.067 <= share < 0.067 * 1.15)                                      # what the manual reads from its chart

    def test_the_hardest_opening(self):
        """A second program, written separately with the same filling law, gave these figures. The last box has 0.8 as drag coefficient."""
        for box, normal, airtight in (t.FLAT, 251, 264), (t.SIDE, 302, 319), (t.FLAT * 0.8 / 1.05, 331, 351):
            for cloth, pull in (t.NORMAL, normal), (t.AIRTIGHT, airtight):
                pulls = t.openings(cloth, box)
                self.assertAlmostEqual(max(pulls.values()) / t.POUND, pull, delta=1.5)
                self.assertIn(max(pulls, key=pulls.get), range(26000, 27001))
        late = t.openings(t.AIRTIGHT, t.SIDE, t.HIGH)
        self.assertTrue(345 < max(late.values()) / t.POUND < t.DESIGN_LB)
        self.assertIn(max(late, key=late.get), range(28000, 29001))

    def test_speed_of_the_fall(self):
        """A canopy that fills at once pulls 1.8 times the weight times the ratio of the drag areas, if the box falls at its steady speed:
        1.8 x 2.714 kg x 9.807 x 2.199 m2 / (1.05 x 0.09 m2) = 1115 N. Low down it does. High up it is still faster."""
        at_once = t.openings(1e-6)
        self.assertAlmostEqual(at_once[1500], 1115, delta=5)
        self.assertGreater(at_once[27000], 1115 * 1.1)

    def test_time_to_fill(self):
        """23.1 m/s are 75.8 ft/s: 4 x 6 / 75.8^0.85 = 0.61 s. With 0.61 s given by hand the pull is the same."""
        speed = m.no_parachute(m.load(), 1500)
        by_hand = t.filling(m.load(), m.f.air(1500), speed, 4 * 6 / (speed / 0.3048) ** 0.85, m.f.drag_area(6), 1.05 * 0.09)
        self.assertAlmostEqual(t.openings()[1500], 1.8 * by_hand, delta=1)
        self.assertAlmostEqual(4 * 6 / (speed / 0.3048) ** 0.85, 0.61, delta=0.005)

    def test_a_normal_flight_pulls_little(self):
        weight = m.load() * 9.807
        self.assertTrue(weight < t.after_burst() <= 1.8 * weight * 1.001)
        # 4.16 kg of neck lift are 40.8 N up. A ball of 2.17 m in 4.47 m/s: 0.47 x 1.225 x 4.47^2 / 2 x 3.70 = 21.3 N sideways. 46.0 N
        self.assertAlmostEqual(t.tied_down(), 46.0, delta=0.1)
        self.assertAlmostEqual(t.tied_down(0), 40.8, delta=0.05)

    def test_bridle(self):
        # corners 212 mm from the middle, two legs: sqrt(150^2 + 212^2) / 150 / 2 = 0.866
        self.assertAlmostEqual(t.leg(150), 0.866, places=3)
        self.assertAlmostEqual(t.leg(600), 0.530, places=3)

    def test_documents(self):
        blueprint, plan, bench, faults = (" ".join((t.DOC.parent / name).read_text(encoding="utf-8").split()) for name in (
            "DESIGN_BLUEPRINTS.md", "MISSION_PLAN.md", "BENCH_TESTS.md", "FAILURE_MODES.md"))
        self.assertIn(t.table(), t.DOC.read_text(encoding="utf-8"))
        self.assertTrue(25 > 2 * max(t.after_burst(), t.tied_down()) / t.POUND)
        self.assertIn("hold at least 25 lb", blueprint)
        for text in blueprint, plan, bench, faults:
            self.assertIn(f"{t.DESIGN_LB} lb", text)
            self.assertNotIn("250 lb", text)
        self.assertAlmostEqual(t.DESIGN_LB * t.POUND / (m.load() * 9.807), 60, delta=2)     # in the box: 60 times the weight of each part
        low = [f"{pulls[1500] / t.POUND:.0f}" for pulls in (t.openings(), t.openings(t.AIRTIGHT, t.SIDE))]
        self.assertIn(f"with {' to '.join(low)} lb at 1,500 m", faults)
        self.assertAlmostEqual(m.fill(0)[2] - 60, 45, delta=2)                              # the report one hour before the burst
        self.assertIn("about 45 minutes after the release", plan)
        for above, words, texts in (150, "303 lb", [blueprint]), (600, "186 lb", [blueprint, bench]):
            self.assertEqual(f"{t.leg(above) * t.DESIGN_LB:.0f} lb", words)
            for text in texts:
                self.assertIn(words, text)
        self.assertEqual(round(186 * 0.45359), 84)
        self.assertIn("186 lb (84 kg)", bench)


if __name__ == "__main__":
    unittest.main()
