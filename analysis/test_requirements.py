import re
import unittest

import requirements as m

ROOT = m.HERE.parent
PLAN = (ROOT / "docs" / "MISSION_PLAN.md").read_text(encoding="utf-8")


class Requirements(unittest.TestCase):
    def test_rows_are_complete(self):
        rows = m.rows()
        self.assertEqual([r["id"] for r in rows], [f"RQ{n}" for n in range(1, len(rows) + 1)])
        for r in rows:
            self.assertIn(r["cover"], m.COVER)
            self.assertIn(r["evidence"], m.EVIDENCE)
            self.assertEqual(r["cover"] == "no test", not r["proof"], r["id"])
            if r["cover"] != "covered":
                self.assertTrue(r["gap"] and r["fix"], r["id"])

    def test_sources_and_planned_tests_are_in_the_mission_plan(self):
        sections = set(re.findall(r"^#+ (\d+(?:\.\d+)?)\.? ", PLAN, re.M))
        planned = set(re.findall(r"^\| (T\d+) \|", PLAN, re.M))
        used = set()
        for r in m.rows():
            self.assertIn(r["source"], sections, r["id"])
            proof = set(filter(None, r["proof"].split(";")))
            self.assertLessEqual(proof, planned | {"Flight", "Check"}, r["id"])
            used |= proof
        self.assertEqual(planned - used, set())  # a planned test that shows nothing

    def test_every_software_test_named_exists(self):
        found = set()
        for folder in ("firmware", "ground", "analysis"):
            for path in (ROOT / folder).rglob("test_*.py"):
                found |= set(re.findall(r"def (test_\w+)", path.read_text(encoding="utf-8")))
        for r in m.rows():
            names = set(filter(None, r["tests"].split(";")))
            self.assertEqual({n for n in names - found if not (ROOT / n).is_file()}, set(), r["id"])
            if r["evidence"].startswith("software"):
                self.assertTrue(names, r["id"])

    def test_document_matches_the_table(self):
        text = m.DOC.read_text(encoding="utf-8")
        self.assertIn(m.table(), text)
        count = lambda cover: sum(r["cover"] == cover for r in m.rows())
        for cover, title in m.COVER.items():
            self.assertIn(f"| {title} | {count(cover)} |", text)
        self.assertIn(f"| **All** | **{len(m.rows())}** |", text)

    def test_figures_quoted(self):
        # climb (32000 - 1000) / 5 = 6200 s, and 1 - 900 / 6200 = 0.855
        self.assertEqual(m.climb_seconds(m.BURST), 6200)
        self.assertAlmostEqual(1 - m.WINDOW / m.climb_seconds(m.BURST), 0.855, places=3)
        self.assertAlmostEqual(m.flight_seconds() / 3600, 2.6, delta=0.05)  # DRIFT_STUDY.md has 2.6 h
        self.assertAlmostEqual(m.satellite_tries(), 36, delta=0.5)
        # 1976 atmosphere: 1.225 kg/m3 at sea level, 1.058 at 1,500 m. 5 x sqrt(1.225 / 1.058) = 5.38
        self.assertAlmostEqual(m.same_parachute(5, 0, 1500), 5.38, delta=0.01)
        self.assertAlmostEqual(m.same_parachute(5, 1500, 0), 4.65, delta=0.01)
        self.assertAlmostEqual(m.fall_seconds(m.HIGH, m.SITE) / 60, 48, delta=0.5)
        # at the same pressure, sqrt(308.15 / 278.4) = 1.052. With the heater's cells 4.99 x sqrt(2.728 / 2.668) = 5.05
        self.assertAlmostEqual(m.thinner(35), 1.052, places=3)
        self.assertAlmostEqual(m.expected(1500) * m.thinner(35), 5.05, delta=0.005)
        # 2.728 - 0.45 = 2.278 kg, and 5.05 x sqrt(2.278 / 2.728) = 4.61
        self.assertAlmostEqual(m.expected(1500, 0.45) * m.thinner(35), 4.61, delta=0.005)
        # 4.417 x 0.9 x sqrt(2.278 / 2.728) = 3.63
        self.assertAlmostEqual(m.full_bays_again(0), 3.63, delta=0.01)
        # 5^2 / (2 x 9.807) = 1.27 m
        self.assertAlmostEqual(m.drop_height(5), 1.27, delta=0.01)
        self.assertAlmostEqual(m.spare_db(10, 100), 20)
        self.assertAlmostEqual(m.spare_db(60, 100), 4.4, delta=0.05)

    def test_parachute_table(self):
        sheet = (ROOT / "docs" / "BENCH_TESTS.md").read_text(encoding="utf-8")
        for height, name in ((0, "Sea level"), (500, "500 m"), (1000, "1,000 m"), (1500, "1,500 m")):
            limit = m.same_parachute(m.LIMIT, m.LAND_AT, height)
            self.assertIn(f"| {name} | {limit / m.thinner(35):.2f} m/s | {m.expected(height, 0.45):.2f} m/s | {m.full_bays_again(height):.2f} m/s |", sheet)

    def test_every_planned_test_has_a_sheet(self):
        sheet = (ROOT / "docs" / "BENCH_TESTS.md").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"^\| (T\d+) \|", PLAN, re.M)), set(re.findall(r"^## (T\d+)\.", sheet, re.M)))


if __name__ == "__main__":
    unittest.main()
