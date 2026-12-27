import math
import unittest

import reflector as r


class Reflector(unittest.TestCase):
    def test_peak_matches_textbook_square_corner(self):
        # 12 pi a^4 / wavelength^2, with a = 9 in = 0.2286 m and 0.11103 m at 2.7 GHz: 8.35 m2
        self.assertAlmostEqual(r.echo((1, 1, 1), 18, 2.7e9), 8.35, delta=0.02)

    def test_area_by_ray_count(self):
        # Independent check: follow real bounces instead of unfolding them.
        d = [0.3, 0.5, math.sqrt(1 - 0.34)]
        u = [d[1] / math.hypot(d[0], d[1]), -d[0] / math.hypot(d[0], d[1]), 0]
        v = [d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]]
        n, hits = 300, 0
        for i in range(n):
            for j in range(n):
                a, b = 3 * (i + .5) / n - 1.5, 3 * (j + .5) / n - 1.5
                p = [a * u[k] + b * v[k] + 10 * d[k] for k in range(3)]
                way, seen = [-c for c in d], 0
                while True:
                    ahead = [(p[k] / -way[k], k) for k in range(3) if way[k] < 0]
                    if not ahead:
                        break
                    t, k = min(ahead)
                    p = [p[m] + t * way[m] for m in range(3)]
                    p[k] = 0.0
                    if any(not 0 <= p[m] <= 1 for m in range(3)):
                        break
                    way[k] = -way[k]
                    seen += 1
                hits += seen == 3
        self.assertAlmostEqual(r.corner_area(d, 1.0), hits * (3 / n) ** 2, delta=0.02)

    def test_mass_by_hand(self):
        # 3 x 0.4572^2 = 0.6271 m2; foam 146 g/m2 = 91.6 g; foil 42.5 x 2 = 53.3 g; extras 25 g
        self.assertAlmostEqual(r.mass(18), 169.9, delta=0.3)

    def test_landing_stays_under_limit(self):
        self.assertLess(r.landing(r.mass(18)), 5.0)
        self.assertGreater(r.landing(450), r.landing(r.mass(18)))


if __name__ == "__main__":
    unittest.main()
