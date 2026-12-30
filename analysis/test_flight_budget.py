import math
import statistics
import unittest

import flight_budget as f
import requirements as r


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

    def test_design_lifts_and_lands_only_if_latex_is_cut_away(self):
        cases = list(f.design_cases())
        self.assertEqual([c["name"] for c in cases],
                         ["Design, empty bays", "Design, 450 g in bays", "Design, full bays"])
        full = cases[-1]
        self.assertEqual(full["balloon"], "Totex 1500")
        self.assertEqual(full["chute"], 6)
        self.assertAlmostEqual(full["train"], 0.095)
        self.assertGreater(full["speed"], 0)
        self.assertAlmostEqual(full["speed"], 5.0, places=4)
        self.assertAlmostEqual(full["neck"], full["gross"] - 1.5, places=6)
        free = full["gross"] - 1.5 - full["load"]
        self.assertAlmostEqual(full["neck"], full["load"] + free, places=6)
        self.assertGreater(free, 0)
        self.assertLess(full["gas"], f.TANK_CU_FT)
        self.assertLessEqual(full["sea"], f.LAND_LIMIT)
        self.assertLessEqual(full["high"], f.LAND_LIMIT)
        # Full 1.5 kg of latex left on the train still fails the 5 m/s landing limit.
        self.assertGreater(full["remnant_high"], f.LAND_LIMIT)
        self.assertLess(full["allowance"], f.REMNANT_KG)
        self.assertGreater(full["allowance"], 0.5)

    def test_five_foot_chute_still_lands_too_fast_on_a_high_site(self):
        extra = sum(f.CORRECTIONS.values())
        load = f.BLUEPRINT["full bays"] + extra + f.CHUTES[5][1] + f.DESIGN_TRAIN_KG
        self.assertGreater(f.landing(5, load, f.GROUND), f.LAND_LIMIT)
        self.assertAlmostEqual(f.BLUEPRINT["full bays"] + extra, 2.164, places=3)
        self.assertAlmostEqual(f.AS_WRITTEN["full bays"] + 0.074 + extra, 2.164, places=3)

    def test_untabled_sixty_grams_leave_fourteen_on_flight_1(self):
        """FLIGHT_BUDGET.md section 2: after the +60 g, Flight 1 lands at 4.66 m/s,
        4.98 with a parachute 7% worse, and about 14 g are left under 5 m/s. [estimated]
        15 psi corners are 17 g heavier than the 27 g already in that 60 g, and then it is 5.00."""
        extra = 0.060
        kg = r.load(0.45)
        warm = r.expected(1500, 0.45) * r.thinner(35)
        self.assertAlmostEqual(kg, 2.26, delta=0.005)
        self.assertAlmostEqual(warm, 4.60, delta=0.005)
        heavier = warm * math.sqrt((kg + extra) / kg)
        self.assertAlmostEqual(heavier, 4.66, delta=0.005)
        self.assertEqual(f"{heavier:.2f}", "4.66")
        # The paper's 4.92 is the 4.60 row times 7% faster, written 4.92.
        self.assertAlmostEqual(warm * 1.07, 4.92, delta=0.005)
        worse = 4.92 * math.sqrt((kg + extra) / kg)
        self.assertAlmostEqual(worse, 4.98, delta=0.005)
        self.assertEqual(f"{worse:.2f}", "4.98")
        # 14 g is the leftover from the written 2.26 kg and 4.92 m/s.
        written_kg, written_worse = 2.26, 4.92
        left = (written_kg * (5.0 / written_worse) ** 2 - written_kg - extra) * 1000
        self.assertAlmostEqual(left, 14, delta=0.5)
        self.assertEqual(round(left), 14)
        psi15 = extra + 0.017
        self.assertAlmostEqual(written_worse * math.sqrt((written_kg + psi15) / written_kg), 5.00, delta=0.005)


if __name__ == "__main__":
    unittest.main()
