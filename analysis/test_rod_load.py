import unittest

import rod_load as m


class RodLoad(unittest.TestCase):
    def test_hanging_still_is_0_066_n_m(self):
        # 55 g on two 250 mm arms: 0.055 × 9.80665 × 0.250 / 2 = 0.067 N m,
        # written about 0.066 in DESIGN_BLUEPRINTS.md section 1.2.
        self.assertEqual(m.b.BOOM_G, 55)
        self.assertAlmostEqual(m.hanging_n_m(), 0.067, delta=0.001)
        self.assertAlmostEqual(m.hanging_n_m(), 0.066, delta=0.002)

    def test_foam_alone_holds_0_060_n_m(self):
        # Plastic couple at 100 kPa [assumed]: 100e3 × 0.006 × 0.020² / 4 = 0.060 N m.
        self.assertAlmostEqual(m.pin_n_m(), 0.060, delta=0.0005)
        self.assertGreater(m.hanging_n_m(), m.pin_n_m())
        # 25 psi elastic is 172.4 kPa × 0.006 × 0.0004 / 6 = 0.069 N m, still about the hanging load.
        self.assertAlmostEqual(m.foam_pa() / 1000, 172, delta=0.5)
        self.assertAlmostEqual(m.pin_n_m(m.foam_pa(), plastic=False), 0.069, delta=0.001)

    def test_plywood_holds_2_4_n_m(self):
        # Half of 40 × 60 mm at 100 kPa is 120 N, times the 20 mm wall: 2.4 N m.
        self.assertAlmostEqual(m.ply_n_m(), 2.4, delta=0.05)
        self.assertGreater(m.ply_n_m() / m.hanging_n_m(), 30)
        self.assertAlmostEqual(m.ply_g(), 9, delta=1)

    def test_k1_has_4_mm_spare(self):
        # Rods 200 mm apart, 40 mm patches, K1 6 in (152.4 mm) wide: 3.8 mm each side, written 4.
        self.assertAlmostEqual(m.K1_M[0], 0.1524, delta=0.0001)
        self.assertAlmostEqual(m.k1_spare_m() * 1000, 4, delta=0.3)
        self.assertGreater(m.k1_spare_m(), 0)
        # 60 mm across the face would overlap K1.
        self.assertLess(m.k1_spare_m(0.060), 0)

    def test_inner_arm_is_0_073_n_m(self):
        # box_layout BOOM_AT is 20 mm foam plus 250 mm arms = 270 mm from the inside wall.
        # 0.055 × 9.80665 × 0.270 / 2 = 0.073 N m.
        self.assertAlmostEqual(m.arm_inner_m(), 0.270, delta=0.0005)
        self.assertAlmostEqual(m.hanging_n_m(arm=m.arm_inner_m()), 0.073, delta=0.001)

    def test_25_psi_plastic_holds_hanging(self):
        # 172.4 kPa × 0.006 × 0.020² / 4 = 0.103 N m, above both hanging figures.
        plastic = m.pin_n_m(m.foam_pa())
        self.assertAlmostEqual(plastic, 0.103, delta=0.001)
        self.assertGreater(plastic, m.hanging_n_m())
        self.assertGreater(plastic, m.hanging_n_m(arm=m.arm_inner_m()))

    def test_plywood_2_4_is_hanging_still_only(self):
        # 350 lb / 2.714 kg = 58.5×. 58.5 × 0.067 = 3.94 N m. 2.4 N m is short of that.
        # 25 psi plywood is 4.14 N m.
        self.assertAlmostEqual(m.opening_times(), 58.5, delta=0.1)
        self.assertAlmostEqual(m.opening_times() * m.hanging_n_m(), 3.94, delta=0.02)
        self.assertLess(m.ply_n_m(), m.opening_times() * m.hanging_n_m())
        self.assertAlmostEqual(m.ply_n_m(m.foam_pa()), 4.14, delta=0.05)


if __name__ == "__main__":
    unittest.main()
