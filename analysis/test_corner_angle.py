import unittest

import corner_angle as m


class CornerAngle(unittest.TestCase):
    def test_45_mm_triangle_at_100_kpa_is_16_lb(self):
        # 0.5 x 45 x 45 mm = 10.125 cm². 10.125e-4 x 100 kPa = 101.25 N into the foam.
        # The sling turns 90°: 101.25 / √2 = 71.6 N = 16.1 lb.
        self.assertAlmostEqual(m.triangle_m2() * 1e4, 10.125, delta=0.001)
        self.assertAlmostEqual(m.foam_n(m.triangle_m2()), 101.25, delta=0.05)
        self.assertAlmostEqual(m.leg_lb(m.triangle_m2()), 16, delta=0.2)

    def test_that_is_far_below_the_186_lb_share(self):
        self.assertAlmostEqual(m.share_lb(), 186, delta=0.5)
        self.assertAlmostEqual(m.share_lb() / m.leg_lb(m.triangle_m2()), 11.5, delta=0.2)
        # 1,170 N / 100 kPa = 117 cm², written about 120
        self.assertAlmostEqual(m.corner_n(), 1170, delta=2)
        self.assertAlmostEqual(m.area_for(m.corner_n()) * 1e4, 117, delta=1)

    def test_a_square_face_would_still_be_too_small(self):
        # If "45 mm sides" were a 45 × 45 mm square instead, the hold is twice 16 lb.
        square = m.SIDE_M ** 2
        self.assertAlmostEqual(m.leg_lb(square), 32, delta=0.5)
        self.assertLess(m.leg_lb(square), m.share_lb() / 5)

    def test_25_psi_triangle_is_27_7_lb_and_68_cm2(self):
        # 10.125e-4 x 172.4 kPa = 174.5 N. 174.5 / √2 = 123.4 N = 27.7 lb.
        # 1,170 N / 172.4 kPa = 68 cm².
        psi = m.foam_pa()
        self.assertAlmostEqual(m.leg_lb(m.triangle_m2(), psi), 27.7, delta=0.2)
        self.assertAlmostEqual(m.area_for(m.corner_n(), psi) * 1e4, 68, delta=1)

    def test_two_face_l_is_64_lb_at_100_kpa(self):
        # two 45 × 45 mm squares = 40.5 cm². 40.5e-4 x 100 kPa / √2 = 286 N = 64 lb.
        # at 25 psi: 40.5e-4 x 172.4 kPa / √2 = 494 N = 111 lb.
        ell, psi = m.l_m2(), m.foam_pa()
        self.assertAlmostEqual(ell * 1e4, 40.5, delta=0.05)
        self.assertAlmostEqual(m.leg_lb(ell), 64, delta=0.5)
        self.assertAlmostEqual(m.leg_lb(ell, psi), 111, delta=0.5)


if __name__ == "__main__":
    unittest.main()
