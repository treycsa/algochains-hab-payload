import contextlib
import io
import pathlib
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

    def test_setpoint_rows(self):
        # The 10 W heater holds -20 C at 10.833 / 6.917 Wh, which prints 10.8 / 6.9.
        # A 6 W heater prints 10.4 Wh and lets the cold case reach about -24 C.
        # The -40 C row with the same 10 W heater prints 4.5 / 1.4.
        cold = h.run("cold", nested="core", hold=-20.0)
        middle = h.run("middle", nested="core", hold=-20.0)
        self.assertGreater(cold["cells"], -21.0)
        self.assertGreater(middle["cells"], -21.0)
        self.assertAlmostEqual(cold["wh"], 10.833333, delta=0.001)
        self.assertAlmostEqual(middle["wh"], 6.916667, delta=0.001)
        self.assertEqual(f"{cold['wh']:.1f} / {middle['wh']:.1f}", "10.8 / 6.9")
        short = h.run("cold", nested="core", hold=-20.0, heater_max=6.0)
        self.assertLess(short["cells"], -24.0)
        self.assertAlmostEqual(short["wh"], 10.375, delta=0.001)
        self.assertEqual(f"{short['wh']:.1f}", "10.4")
        cold40 = h.run("cold", nested="core", hold=-40.0)
        middle40 = h.run("middle", nested="core", hold=-40.0)
        self.assertGreater(cold40["cells"], -41.0)
        self.assertGreater(middle40["cells"], -41.0)
        self.assertAlmostEqual(cold40["wh"], 4.541667, delta=0.001)
        self.assertAlmostEqual(middle40["wh"], 1.388889, delta=0.001)
        self.assertEqual(f"{cold40['wh']:.1f} / {middle40['wh']:.1f}", "4.5 / 1.4")

    def test_report_prints_hold_minus_20(self):
        """POWER_HEATING_BUDGET.md section 11: -20 C is 10.8 / 6.9. report() OPTIONS used to omit it."""
        paper = pathlib.Path(h.__file__).resolve().parent.parent.joinpath("docs", "POWER_HEATING_BUDGET.md")
        paper = paper.read_text(encoding="utf-8")
        self.assertIn("| −20 °C | 10.8 / 6.9 Wh |", paper)
        self.assertIn("| Inner box, electric heat, -20 C | -20 / -20 | -69 / -56 | 10.8 / 6.9 |", paper)
        self.assertIn({"nested": "core", "hold": -20.0}, [opt for _, opt in h.OPTIONS])
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            h.report()
        text = said.getvalue()
        self.assertIn("| Inner box, electric heat, -20 C | -20 / -20 | -69 / -56 | 10.8 / 6.9 |", text)
        self.assertIn("| Inner box, electric heat, -30 C | -30 / -30 | -70 / -57 | 7.5 / 3.9 |", text)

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
