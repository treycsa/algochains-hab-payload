import contextlib
import io
import re
import unittest

import failure_modes as m


class FailureModes(unittest.TestCase):
    def test_rows_are_complete(self):
        rows = m.rows()
        self.assertEqual(len({r["id"] for r in rows}), len(rows))
        for r in rows:
            self.assertIn(r["severity"], "1234")
            self.assertIn(r["state"], m.STATES)
            self.assertTrue(r["seen_by"] and r["guard"], r["id"])
            if int(r["severity"]) >= 3:
                self.assertTrue(r["next"], r["id"])

    def test_every_test_named_exists(self):
        root = m.HERE.parent
        found = set()
        for path in [*root.glob("firmware/**/test_*.py"), *root.glob("ground/test_*.py")]:
            found |= set(re.findall(r"def (test_\w+)", path.read_text(encoding="utf-8")))
        for r in m.rows():
            names = set(filter(None, r["tests"].split(";")))
            self.assertLessEqual(names, found, r["id"])
            if r["state"].startswith("software"):
                self.assertTrue(names, r["id"])

    def test_document_matches_the_table(self):
        self.assertIn(m.table(), m.DOC.read_text(encoding="utf-8"))

    def test_figures_quoted(self):
        # sqrt(2 x 2.714 x 9.807 / (1.225 x 1.05 x 0.09)) = 21.4
        self.assertAlmostEqual(m.no_parachute(2.714), 21.5, delta=0.1)
        self.assertAlmostEqual(m.f.landing(6, m.load() + 1.5, 1500), 6.0, delta=0.05)
        speed, _, minutes = m.fill(1.0)
        self.assertAlmostEqual(speed, 3.0, delta=0.05)
        self.assertAlmostEqual(minutes, 184, delta=2)
        self.assertAlmostEqual(m.fill(0)[2], 105, delta=1)
        start, below = m.cold_minutes("cold")
        self.assertAlmostEqual(start, 67, delta=1)
        self.assertAlmostEqual(below, 101, delta=1)
        # 4 x 3.5 Ah x 1.5 V x 0.55 = 11.55 Wh, written 11.5 in section 11. 11.5 / 8 W = 1.44 h
        self.assertAlmostEqual(4 * 3.5 * 1.5 * 0.55, 11.55)
        self.assertAlmostEqual(m.heater_stuck_hours(), 1.44, delta=0.01)
        self.assertAlmostEqual(m.HEATER_USABLE_WH / m.STUCK_W, 1.4, delta=0.05)
        self.assertGreater(m.warmers(12)[0], 60)

    def test_heater_stuck_empties_its_own_string(self):
        """POWER_HEATING_BUDGET.md section 11: empty in about 1.4 h, about 46 to 49 C on the ground, then
        -40 C for 79 min cold / 37 min middle, 1.5 to 2 h after launch. [estimated]"""
        starts, hots = [], []
        for case, minutes, floor in (("cold", 79, -58), ("middle", 37, -45)):
            start, below, r = m.heater_stuck_minutes(case)
            self.assertAlmostEqual(below, minutes, delta=1)
            self.assertAlmostEqual(r["cells"], floor, delta=1)
            self.assertAlmostEqual(r["wh"], m.HEATER_USABLE_WH, delta=0.05)
            starts.append(start)
            hots.append(max(t[3] for t in r["trace"] if t[0] < m.h.GROUND_MIN))
        self.assertGreaterEqual(min(starts), 85)
        self.assertLessEqual(max(starts), 120)
        self.assertTrue(45 <= min(hots) <= max(hots) <= 49)

    def test_open_canopy_pulls_about_the_box_weight(self):
        # 10 mph is 4.4704 m/s. 1.225 x 4.4704^2 / 2 x 2.199 m2 = 26.9 N. The 2.714 kg box is 26.6 N.
        self.assertAlmostEqual(m.drag_on_ground(), 27, delta=0.2)
        self.assertAlmostEqual(m.load() * m.f.G, 27, delta=0.5)

    def test_hold_minus_20_uses_the_ten_watt_heater(self):
        """POWER_HEATING_BUDGET.md section 11: -20 C is 10.8 / 6.9 Wh on the model's 10 W heater.
        A 6 W heater prints 10.4 Wh and the cold-case cells fall to about -24 C."""
        paper = (m.HERE.parent / "docs" / "POWER_HEATING_BUDGET.md").read_text(encoding="utf-8")
        self.assertIn("| −20 °C | 10.8 / 6.9 Wh |", paper)
        self.assertIn("The model's heater is 10 W", paper)
        self.assertEqual(m.HEATER_W, 10.0)
        cold = m.h.run("cold", nested="core", hold=-20.0, heater_max=m.HEATER_W)
        middle = m.h.run("middle", nested="core", hold=-20.0, heater_max=m.HEATER_W)
        self.assertGreater(cold["cells"], -21.0)
        self.assertAlmostEqual(cold["wh"], 10.833333, delta=0.001)
        self.assertAlmostEqual(middle["wh"], 6.916667, delta=0.001)
        self.assertEqual(f"{cold['wh']:.1f} / {middle['wh']:.1f}", "10.8 / 6.9")
        short = m.h.run("cold", nested="core", hold=-20.0, heater_max=6.0)
        self.assertLess(short["cells"], -24.0)
        self.assertEqual(f"{short['wh']:.1f}", "10.4")
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            m.report()
        text = said.getvalue()
        self.assertIn("Hold -20 C: heater 10.8 / 6.9 Wh", text)
        self.assertIn("Hold -30 C: heater 7.5 / 3.9 Wh", text)
        self.assertIn("Hold -40 C: heater 4.5 / 1.4 Wh", text)


if __name__ == "__main__":
    unittest.main()
