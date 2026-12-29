import unittest

import foam_crush as m


class FoamCrush(unittest.TestCase):
    def test_25_psi_is_172_kpa(self):
        # FOAMULAR 250 product data sheet page 1: ASTM D1621 25 psi (172 kPa)
        self.assertAlmostEqual(m.foam_pa() / 1000, 172, delta=0.5)
        self.assertAlmostEqual(25 * 6.894757, 172.4, delta=0.05)

    def test_bare_foam_hits_about_920_times(self):
        # 0.30 x 0.30 m x 172.4 kPa = 15,513 N. Flight 1 gondola 1.714 kg: 15,513 / (1.714 x 9.807) = 923
        self.assertAlmostEqual(m.gondola_kg(), 1.714, delta=0.002)
        self.assertAlmostEqual(m.yield_n(m.base_area()), 15513, delta=5)
        self.assertAlmostEqual(m.times_weight(m.base_area(), m.gondola_kg()), 920, delta=5)

    def test_feet_bring_that_to_about_100(self):
        # 3 x 50 x 50 + 64 x 38 = 9,932 mm2. 9,932e-6 x 172.4 kPa = 1,712 N: 1,712 / (1.714 x 9.807) = 102
        self.assertAlmostEqual(m.feet_area() * 1e6, 9932, delta=1)
        self.assertAlmostEqual(m.times_weight(m.feet_area(), m.gondola_kg()), 100, delta=3)

    def test_inner_strips(self):
        # two 130 x 20 mm: 0.0052 m2 x 172.4 kPa = 896 N. Inner box 605 g: 896 / (0.605 x 9.807) = 151
        self.assertAlmostEqual(m.inner_kg() * 1000, 605, delta=1)
        self.assertAlmostEqual(m.times_weight(m.strip_area(), m.inner_kg()), 151, delta=1)
        # two 220 x 20 mm: 0.0088 m2 x 172.4 kPa = 1,517 N: 1,517 / (0.605 x 9.807) = 256
        self.assertAlmostEqual(m.times_weight(m.strip_area(m.LONG_STRIP_M), m.inner_kg()), 255, delta=2)

    def test_feet_crush_about_13_mm_at_5_m_s(self):
        # 0.5 x 1.714 x 5^2 = 21.4 J. 21.4 / 1,712 N = 12.5 mm of 40 mm
        self.assertAlmostEqual(m.crush_m(5.0, m.feet_area(), m.gondola_kg()) * 1000, 13, delta=1)
        self.assertLess(m.crush_m(5.0, m.feet_area(), m.gondola_kg()), m.FOOT_H)

    def test_dummy_from_three_metres_may_go_flat(self):
        # 7.67 m/s. 0.5 x 1.714 x 7.67^2 = 50.4 J. 50.4 / 1,712 N = 29 mm of 40 mm (upper bound)
        speed = m.drop.speed_from(m.drop.DUMMY_M)
        crush = m.crush_m(speed, m.feet_area(), m.gondola_kg())
        self.assertAlmostEqual(speed, 7.7, delta=0.05)
        self.assertAlmostEqual(crush * 1000, 29, delta=1)
        self.assertGreater(crush, 0.7 * m.FOOT_H)
        self.assertLess(crush, m.FOOT_H)

    def test_sling_corner_is_1170_n(self):
        # 186 lbf along the cord, turned 90 deg: 186 x 0.4536 x 9.807 x sqrt(2) = 1,170 N
        self.assertAlmostEqual(m.t.leg(600) * m.t.DESIGN_LB, 186, delta=0.5)
        self.assertAlmostEqual(m.corner_n(), 1170, delta=2)
        # 1,170 N / 172.4 kPa = 67.9 cm2. 1,170 N / 100 kPa = 117 cm2, written about 120
        self.assertAlmostEqual(m.area_for(m.corner_n()) * 1e4, 68, delta=1)
        self.assertAlmostEqual(m.area_for(m.corner_n(), m.LIGHT_PA) * 1e4, 117, delta=1)
        self.assertAlmostEqual(m.ply_g(m.area_for(m.corner_n())), 27, delta=1)
        self.assertAlmostEqual(m.ply_g(m.area_for(m.corner_n(), m.LIGHT_PA)), 46, delta=1)

    def test_15_psi_is_113_cm2_and_44_g(self):
        # 15 psi = 15 x 6894.757 = 103.4 kPa. 1,170 N / 103.4 kPa = 113 cm2.
        # four 1.5 mm sheets at 650 kg/m3 [typical] are 44 g.
        fifteen = m.foam_pa(15)
        self.assertAlmostEqual(fifteen / 1000, 103.4, delta=0.05)
        self.assertAlmostEqual(m.area_for(m.corner_n(), fifteen) * 1e4, 113, delta=1)
        self.assertAlmostEqual(m.ply_g(m.area_for(m.corner_n(), fifteen)), 44, delta=1)


if __name__ == "__main__":
    unittest.main()
