import statistics
import unittest

import flight_budget as f


class Budget(unittest.TestCase):
    def test_atmosphere_matches_published_1976_table(self):
        for height, density in [(0, 1.2250), (5000, 0.73643), (11000, 0.36480), (20000, 0.088910), (30000, 0.018410), (40000, 0.0039957)]:
            self.assertAlmostEqual(f.air(height) / density, 1, delta=0.001)
            self.assertAlmostEqual(f.height_at(f.air(height)), height, delta=1)

    def test_lift_by_hand(self):
        # 219 cu ft = 6.2014 m3. At 101325 Pa and 294.26 K that is 256.8 mol, times 24.9618 g/mol.
        self.assertAlmostEqual(f.lift_of_cylinder(219), 6.411, delta=0.002)

    def test_heavier_than_lift_stays_down(self):
        self.assertEqual(f.climb("Totex 1200", 1.2, 1.98, 2.87), (0.0, 0.0))

    def test_climb_by_hand(self):
        # 5 kg gross is 5.8017 kg of displaced air, 4.7361 m3, radius 1.0417 m, area 3.4091 m2.
        # Free lift 1 kg: sqrt(2 * 9.80665 / (1.22498 * 0.25 * 3.4091)) = 4.334 m/s.
        speed, burst = f.climb("Totex 1500", 1.5, 2.5, 5.0)
        self.assertAlmostEqual(speed, 4.334, delta=0.002)
        # Burst at 9.44 m is 440.47 m3, so the air there is 5.8017 / 440.47 = 0.013172 kg/m3.
        self.assertAlmostEqual(f.air(burst), 0.013172, delta=0.00001)

    def test_lift_for_hits_the_target(self):
        self.assertAlmostEqual(f.climb("Totex 1500", 1.5, 2.3, f.lift_for("Totex 1500", 1.5, 2.3, 5.0))[0], 5.0, places=4)

    def test_landing_agrees_with_every_maker_rating(self):
        for size, (ratings, _) in f.CHUTES.items():
            for feet, pounds in ratings.items():
                self.assertAlmostEqual(f.landing(size, pounds * f.LB) / (feet * f.FT), 1, delta=0.07)

    def test_model_agrees_with_past_flights(self):
        rows = f.residuals()
        self.assertEqual(len(rows), 23)
        self.assertLess(abs(statistics.mean(r[3] for r in rows)), 0.3)
        self.assertLess(statistics.stdev(r[3] for r in rows), 0.8)
        self.assertGreater(statistics.mean(r[4] for r in rows), -1000)


if __name__ == "__main__":
    unittest.main()
