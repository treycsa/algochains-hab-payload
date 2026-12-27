import unittest

import power_budget as p


class Power(unittest.TestCase):
    def test_core_energy_is_the_sum_of_the_loads(self):
        self.assertAlmostEqual(p.CORE_W, 0.52, places=2)
        self.assertAlmostEqual(p.CORE_W * p.HOURS, 3.12, places=2)

    def test_nameplate_uses_typical_cell_capacity(self):
        self.assertAlmostEqual(p.NAMEPLATE_WH, 42.0, places=1)
        self.assertGreater(p.USABLE_WH, 2 * (p.CORE_W * p.HOURS + p.BAY_WH))

    def test_heating_loss_exceeds_electronics_and_warmer_output_is_unknown(self):
        loss = p.heat_loss_w(p.BATTERY_MIN_C - p.OUTSIDE_C)
        self.assertAlmostEqual(p.box_area(), 0.48, places=2)
        self.assertGreater(loss, 30)
        self.assertGreater(loss, p.ELECTRONICS_W)
        self.assertIsNone(p.WARMER_W)
