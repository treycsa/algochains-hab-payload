import unittest

import heat_model as h


class Heat(unittest.TestCase):
    def test_wall_with_a_perfect_outside_film_is_the_simple_conduction_sum(self):
        # 0.84 W/K across 40 K is the 33.6 W of power_budget.
        flow = h.wall_flow(233.15, 193.15, 1e6, 0.84, 0.48, 0.0)
        self.assertAlmostEqual(flow, h.p.heat_loss_w(40), delta=0.05)

    def test_wall_balances_heat_at_its_outer_face(self):
        flow = h.wall_flow(250.0, 200.0, 2.0, 0.5, 0.4, 80.0)
        face = 250.0 - flow / 0.5
        out = 0.4 * (h.EMISSIVITY * h.SIGMA * face ** 4 + 2.0 * (face - 200.0) - 80.0)
        self.assertAlmostEqual(flow, out, places=3)

    def test_film_by_hand(self):
        # Sea level, 288.15 K, 5 m/s, 0.3 m: Re is 1.0271e5. Nu = 0.3 + 0.62 * 320.5 * 0.8921 / 1.1389
        # * 1.4068 = 219.3, and air conducts 0.02529 W/m.K, so h = 219.3 * 0.02529 / 0.3 = 18.48 W/m2.K.
        self.assertAlmostEqual(h.film(1.225, 288.15, 5), 18.48, delta=0.02)

    def test_design_profile_bottoms_out_at_minus_80(self):
        self.assertAlmostEqual(min(h.outside(z) for z in range(0, 32001, 10)), -80, delta=0.1)

    def test_flight_time_by_hand(self):
        # 60 min waiting, 32,000 m at 5 m/s is 107 min, and 120 min after landing.
        minutes = [m for m, _, _ in h.flight()]
        self.assertGreater(minutes[-1], 60 + 107 + 120 + 20)
        self.assertLess(minutes[-1], 60 + 107 + 120 + 90)

    def test_more_heat_or_foam_is_never_colder(self):
        base = h.run("cold", nested="core")["cells"]
        self.assertGreater(h.run("cold", nested="core", warmer_w=4)["cells"], base)
        self.assertGreater(h.run("cold", nested="core", wall=0.04)["cells"], base)
        self.assertGreater(h.run("middle", nested="core")["cells"], base)

    def test_thermostat_holds(self):
        self.assertGreater(h.run("cold", nested="core", hold=-30.0)["cells"], -31)

    def test_heater_energy_follows_the_weight_inside(self):
        # Half and double of every mass the model carries, then the inner-box table:
        # 546 g with the heater cells and four warmers, 427.2 g once the warmers are left out.
        saved = (h.UPPER_KG, h.LOWER_KG, h.CELLS_KG, h.CORE_KG)
        try:
            for scale, expect in ((0.5, 8.597), (2.0, 4.528)):
                h.UPPER_KG, h.LOWER_KG, h.CELLS_KG, h.CORE_KG = (value * scale for value in saved)
                wh = h.run("cold", nested="core", hold=-30.0)["wh"]
                self.assertAlmostEqual(wh, expect, delta=0.001)
                self.assertEqual(f"{wh:.1f}", f"{expect:.1f}")
            h.UPPER_KG, h.LOWER_KG, h.CORE_KG = saved[0], saved[1], saved[3]
            for kg, expect in ((0.546, 6.333), (0.4272, 7.042)):
                h.CELLS_KG = kg - saved[3]
                wh = h.run("cold", nested="core", hold=-30.0)["wh"]
                self.assertAlmostEqual(wh, expect, delta=0.001)
                self.assertEqual(f"{wh:.1f}", f"{expect:.1f}")
        finally:
            h.UPPER_KG, h.LOWER_KG, h.CELLS_KG, h.CORE_KG = saved

    def test_warmers_that_fade_do_not_save_the_cells(self):
        for case in h.CASES:
            self.assertLess(h.run(case, warmer_w=4.0)["cells"], h.p.BATTERY_MIN_C)

    def test_voltage_by_hand(self):
        self.assertAlmostEqual(h.needed_cell_voltage(4), 1.475)
        self.assertAlmostEqual(h.needed_cell_voltage(8), 0.7375)

    def test_energy_margin_with_heater(self):
        need = (h.p.CORE_W * h.p.HOURS + h.p.BAY_WH) / h.EFFICIENCY + h.run("cold", nested="core", hold=-30.0)["wh"]
        self.assertGreater(h.p.USABLE_WH / need, 1.5)

    def test_stuck_heater_stops_at_the_string(self):
        r = h.run("cold", nested="core", force_heater=True, heater_max=8.0, heater_wh=11.5)
        self.assertAlmostEqual(r["wh"], 11.5, delta=0.05)
        self.assertGreater(h.run("cold", nested="core", force_heater=True, heater_max=8.0)["wh"], 20)


if __name__ == "__main__":
    unittest.main()
