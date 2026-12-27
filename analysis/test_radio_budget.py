import unittest

import link_budget as k
import radio_budget as r


class Radio(unittest.TestCase):
    def test_current_settings_match_the_kept_link_budget(self):
        self.assertEqual(r.TX_DBM, 17.0)
        self.assertEqual(r.SF, 12)
        self.assertEqual(r.BW_KHZ, 500)
        self.assertEqual(r.SENS_DBM, -130)
        self.assertEqual(r.TX_DBM, k.TX_DBM)

    def test_200_km_is_supported_on_paper(self):
        self.assertGreater(r.current_margin(200), 0)
        self.assertGreater(k.heard(r.current_margin(200)), 0.9)

    def test_400_km_is_not_proven(self):
        self.assertLess(r.current_margin(400, mast_m=3.0), 0)
        self.assertLess(k.heard(r.current_margin(400)), 0.9)
        self.assertGreater(k.lost_below(400, 3.0), 9)
        self.assertLess(k.lost_below(400, 3.0), 10)
