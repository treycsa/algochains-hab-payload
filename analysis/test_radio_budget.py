import math
import unittest

import radio_budget as r


class Radio(unittest.TestCase):
    def test_free_space_loss_matches_the_handbook_formula(self):
        # 20 log10(400) + 20 log10(915) + 32.44 = 143.71 dB
        self.assertAlmostEqual(r.fspl_db(400), 143.71, delta=0.02)

    def test_slant_range_at_400_km_and_30_km(self):
        self.assertAlmostEqual(r.slant_km(400), math.sqrt(400 ** 2 + 30 ** 2), places=6)

    def test_paper_margin_is_positive_at_400_km_while_high(self):
        self.assertGreater(r.radio_horizon_km(30000), 400)
        self.assertGreater(r.received_dbm(400) - r.SENS_DBM, 10)

    def test_400_km_is_beyond_the_horizon_after_landing(self):
        self.assertLess(r.radio_horizon_km(1500), 200)
