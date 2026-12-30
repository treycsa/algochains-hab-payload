"""python -m unittest test_predict_check   (from this folder)

The flights here are made up and nothing is read from the internet. What the real ones gave is in predict_check.csv.
"""
import collections
import contextlib
import io
import math
import pathlib
import tempfile
import unittest
import urllib.error
from unittest import mock

import predict_check as c
from predict_check import predict


def record(*pieces, step=10):
    """[(time, 0, longitude, height)] through the given (seconds, height), drifting east by 10 m/s."""
    out = []
    for (a, low), (b, high) in zip(pieces, pieces[1:]):
        out += [(t, 0.0, t * 10 / 111195, low + (high - low) * (t - a) / (b - a)) for t in range(a, b, step)]
    return out + [(pieces[-1][0], 0.0, pieces[-1][0] * 10 / 111195, pieces[-1][1])]


FLIGHT = (0, 1500), (5000, 27500), (5600, 17500), (7600, 1700), (7660, 1700)
WAIT = [(t, 0.0, 0.0, 1500) for t in range(-900, 0, 10)]
GOOD = [(0, 1500), (5000, 27500)]                                      # it lands at 5 m/s, and faster in thin air
for z in range(27000, 1000, -1000):
    GOOD.append((GOOD[-1][0] + round((GOOD[-1][1] - z + 500) / 5 / math.exp((z - 1500) / 14500)), z - 500))
GOOD = [(t, max(z, 1500)) for t, z in GOOD] + [(GOOD[-1][0] + 60, 1500)]


class Table(unittest.TestCase):
    def setUp(self):
        self.rows = c.load(c.TABLE)

    def test_the_program_shows_the_figures_of_the_table(self):
        self.assertEqual(predict.MISS, c.table())
        for column in predict.MISS.values():
            self.assertEqual(set(column), {*c.MOMENTS, "up 20 high", "up 25 high", "burst high"})
            for name, (half, nine, flights, days) in column.items():
                self.assertLess(half, nine)
                self.assertLessEqual(days, flights)
                self.assertGreaterEqual(flights, 10 if name.endswith("high") else 20)

    def test_the_table_was_made_with_these_programs(self):
        """The real flights are not kept here. Whoever changes a rule or a constant sees it in the invented ones, and has to rebuild."""
        fresh = [r for name, fixes in c.invented().items() for r in c.lines(name, "", "invented", fixes, *c.plan())]
        kept = [[r[k] for k in r] for r in self.rows if r["half"] == "invented"]
        self.assertEqual([r[:5] for r in kept], [r[:5] for r in fresh])
        self.assertGreater(len(kept), 40)
        for a, b in zip(kept, fresh):
            for v, w in zip(a[5:], b[5:]):
                self.assertAlmostEqual(float(v), float(w), delta=0.011, msg=(a, b))        # another computer may round the other way

    def test_it_holds_each_estimate_once_and_no_position(self):
        self.assertEqual(list(self.rows[0]), "flight,date,half,heard,moment,miss_km,miss_km_true_ground,newest_km,minutes_late".split(","))
        times = collections.Counter((r["flight"], r["heard"], r["moment"]) for r in self.rows)
        self.assertEqual(set(times.values()), {1})
        self.assertLessEqual({r["moment"] for r in self.rows}, set(c.MOMENTS))

    def test_no_day_is_in_both_halves(self):
        flights = {r["flight"]: r for r in c.flights()}
        self.assertEqual(len(flights), 107)
        halves = collections.defaultdict(set)
        for r in flights.values():
            halves[r["date"]].add(r["half"])
        self.assertEqual({len(h) for h in halves.values()}, {1})
        self.assertLessEqual(abs(sum(h == {"made"} for h in halves.values()) - len(halves) / 2), 0.5)
        for r in self.rows:
            if r["half"] != "invented":
                self.assertEqual((r["date"], r["half"]), (flights[r["flight"]]["date"], flights[r["flight"]]["half"]))

    def test_the_study_shows_these_figures(self):
        study = (c.HERE.parent / "docs" / "DRIFT_STUDY.md").read_text(encoding="utf-8")
        km = lambda part, how, moment, half, key="miss_km": c.up(c.within(part, [float(r[key]) for r in c.rows(how, moment, half)]))
        names = {"up 20": "Climbing, at 20 km", "up 25": "Climbing, at 25 km", "burst": "After the burst",
                 "down 20": "Falling, 20 km above the ground"}
        for moment in c.MOMENTS:
            unseen = [km(p, "radio", moment, "kept") for p in (0.5, 0.9, 1)] + [km(0.5, "radio", moment, "kept", "newest_km")]
            line = [names.get(moment, moment.removeprefix("down ") + " km"), str(len(c.rows("radio", moment, "kept"))),
                    *(f"{v:.1f} km" for v in unseen), "{:.1f} and {:.1f} km".format(*(km(p, "radio", moment, "made") for p in (0.5, 0.9)))]
            self.assertIn("\n| " + " | ".join(line) + " |\n", study)
        shown = lambda how, moment: "{:.1f} and {:.1f} km".format(*predict.MISS[how][moment][:2])
        self.assertIn(f"\n| Climbing, at 20 km | {shown('radio', 'up 20 high')} | {shown('radio', 'up 20')} |\n", study)
        self.assertIn(f"\n| Climbing, at 25 km | {shown('radio', 'up 25 high')} | {shown('radio', 'up 25')} |\n", study)
        self.assertIn(f"\n| After the burst | {shown('radio', 'burst high')} | {shown('radio', 'burst')} |\n", study)
        self.assertIn(f"{shown('satellite', 'burst')} after the burst, {shown('satellite', 'down 5')} from 5 km up", study)


class Touchdown(unittest.TestCase):
    def test_the_first_fix_on_the_ground(self):
        flight = record(*FLIGHT)
        self.assertEqual(c.touchdown(flight)[0], 7620)                  # 20 s without a fall
        self.assertEqual(c.touchdown(flight[:-4])[0], 7620)
        self.assertEqual(c.touchdown(record(*FLIGHT[:3], (7600, 1700), (7660, 1590)))[0], 7640)     # at 7620 it still had 73 m to go

    def test_a_record_that_ends_in_the_air(self):
        self.assertIsNone(c.touchdown(record(*FLIGHT[:4])))
        self.assertIsNone(c.touchdown(record(*FLIGHT[:2])))
        self.assertIsNone(c.touchdown(record(*FLIGHT[:3], (6000, 17400))))                       # it only floats
        self.assertIsNone(c.touchdown(record(*FLIGHT[:3], (7400, 3100), (7500, 3100))))          # 1,600 m above the start
        self.assertIsNotNone(c.touchdown(record(*FLIGHT[:3], (7400, 2900), (7500, 2900))))

    def test_a_rest_on_the_way_is_not_the_landing(self):
        flight = record(*FLIGHT[:3], (7400, 2500), (7440, 2500), (7600, 1700), (7700, 1700))
        self.assertEqual(c.touchdown(flight)[0], 7620)
        self.assertEqual(c.touchdown(record(*FLIGHT, (7700, 1655)))[0], 7620)                    # 45 m lower is noise


class Play(unittest.TestCase):
    def test_what_is_heard(self):
        flight = record(*FLIGHT, step=2)
        both = c.heard(flight, "x")
        self.assertEqual(both["radio"][:90], WAIT)                      # 15 minutes at its first position
        radio = both["radio"][90:]
        self.assertTrue(0.91 < len(radio) / 767 < 0.98)
        self.assertEqual({f[0] % 10 for f in radio}, {0})               # the first one of every 10 s
        self.assertLessEqual(set(radio), set(flight))
        self.assertEqual(both, c.heard(flight, "x"))
        self.assertNotEqual(both, c.heard(flight, "y"))
        self.assertEqual(both["satellite"][0], both["radio"][0])
        for a, b in zip(both["satellite"], both["satellite"][1:]):
            self.assertIn(b, both["radio"])
            self.assertTrue((120 if b[3] >= 25000 else 300) <= b[0] - a[0] <= (160 if a[3] >= 25000 <= b[3] else 340))

    def test_nothing_after_the_moment_is_used(self):
        flight, seen = WAIT + record(*GOOD), []
        real = c.touchdown(flight)
        before = c.play(flight, real, 28000, 5)
        self.assertEqual(set(before), set(c.MOMENTS))
        for cut in (4000, 5100, 6300):
            other = [f if f[0] <= cut else (f[0], f[1] + 1, f[2] - 2, f[3]) for f in flight]     # another flight from there on
            both = {m: v for m, v in c.play(other, real, 28000, 5).items() if v == before.get(m)}
            self.assertTrue(both)
            self.assertLess(len(both), len(before))
        estimate = predict.landing
        with mock.patch.object(predict, "landing", lambda fixes, *rest: seen.append(fixes[-1][0]) or estimate(fixes, *rest)):
            c.play(flight, real, 28000, 5)
        self.assertLess(max(seen), real[0])

    def test_the_first_estimate_of_a_moment_counts_and_the_distances_are_right(self):
        """The program gets the plan, but it has to find the height of the ground by itself, also if the first position is wrong."""
        flight = [(-900, 0.0, 0.0, 1800)] + WAIT[1:] + record(*GOOD[:-2], (GOOD[-2][0] + 40, 1300), (GOOD[-2][0] + 100, 1300))
        real = c.touchdown(flight)
        got = c.play(flight, real, 28000, 5)
        km = lambda a: abs(a - real[2]) * 111.195
        for moment, find in (("down 10", lambda f: f[0] > 5000 and f[3] <= 1500 + 10000), ("burst", lambda f: f[0] > 5000 and f[3] < 27000),
                             ("up 25", lambda f: f[3] >= 25000)):
            first = next(f for f in flight if find(f))
            some = [f for f in flight if f[0] <= first[0]]
            x = predict.landing(some, None, 28000, 5)
            self.assertEqual(x["ground"], 1500)
            self.assertEqual([round(v, 2) for v in got[moment]], [round(v, 2) for v in (
                km(x["lon"]), km(predict.landing(some, real[3], 28000, 5)["lon"]), km(first[2]), (real[0] - x["time"]) / 60)], moment)
        self.assertNotEqual(*got["down 10"][:2])

    def test_high_flights_have_the_same_moments(self):
        flight = WAIT + [(t, a, o, z + 5000 * min(max(z - 1500, 0), 24000) / 24000) for t, a, o, z in record(*GOOD)]
        self.assertEqual(set(c.play(flight, c.touchdown(flight), 32000, 5)), set(c.MOMENTS))

    def test_estimates_without_figures_are_left_out(self):
        fast = WAIT + record((0, 1500), (5000, 27500), (5100, 17500), (5500, 1700), (5560, 1700))
        self.assertEqual(set(c.play(fast, c.touchdown(fast), 28000, 5)), {"up 20", "up 25", "burst"})        # one position in the fall
        slow = WAIT + record((0, 1500), (9000, 27500), *((t + 4000, z) for t, z in GOOD[2:]))
        self.assertNotIn("up 25", c.play(slow, c.touchdown(slow), 28000, 5))

    def test_the_invented_flights_have_their_troubles(self):
        flights = c.invented()
        for fixes, top in zip(flights.values(), (29500, 32500, 27000)):
            self.assertAlmostEqual(max(f[3] for f in fixes), top, delta=50)
        for fixes in flights.values():
            self.assertIsNotNone(c.touchdown(fixes))
        up = {name: fixes[: max(range(len(fixes)), key=lambda i: fixes[i][3])] for name, fixes in flights.items()}
        self.assertEqual({name: max(b[3] - a[3] for a, b in zip(some, some[1:])) > 3500 for name, some in up.items()},
                         {"one": False, "two": True, "three": True})    # a part of the climb was not heard


class Numbers(unittest.TestCase):
    def test_within(self):
        self.assertEqual([c.within(p, [3, 1, 2]) for p in (0.1, 0.5, 0.9)], [1, 2, 3])
        self.assertEqual([c.within(p, list(range(10, 0, -1))) for p in (0.5, 0.9, 1)], [5, 9, 10])
        self.assertEqual(c.within(0.9, list(range(1, 12))), 10)

    def test_the_plan_comes_from_the_days_that_were_used(self):
        rows = [{"half": h, "burst_m": b, "landing_m_s": v} for h, b, v in
                (("made", "28000", "5"), ("made", "30000", "4"), ("made", "20000", "6"), ("kept", "1", "99"))]
        with mock.patch.object(c, "flights", lambda: rows):
            self.assertEqual(c.plan(), [28000, 5])

    def test_the_table_is_that_of_the_worse_half_and_rounded_up(self):
        def table(kept, made, high=()):
            lines = [f"{half}{i},2020-01-{i % 4 + (1 if half == 'kept' else 11):02},{half},radio,down 5,{v},0,0,0"
                     for half, values in (("kept", kept), ("made", made)) for i, v in enumerate(values)]
            lines.append("one,,invented,radio,down 5,900,0,0,0")
            lines += [line.replace("down 5", "burst") for line in lines]
            path.write_text("flight,date,half,heard,moment,miss_km,miss_km_true_ground,newest_km,minutes_late\n" + "\n".join(lines))
            some = [{"flight": f"{half}{i}", "burst_m": 31000.5 if (half, i) in high else 31000, "half": half, "landing_m_s": 5}
                    for half in ("kept", "made") for i in range(10)]
            with mock.patch.object(c, "flights", lambda: some):
                said = io.StringIO()
                with contextlib.redirect_stdout(said):
                    c.summary()
                return c.table(), said.getvalue()
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(c, "TABLE", pathlib.Path(folder, "t.csv")) as path:
            kept, made = [0.51 + i for i in range(10)], [0.11] * 5 + [20.01] * 5
            both, said = table(kept, made)
            self.assertEqual(both, {"radio": {m: (4.6, 20.1, 20, 8) for m in ("burst", "down 5")}, "satellite": {}})      # each the worse
            self.assertIn("20 of 20 flights.", said)
            self.assertIn("\nkept,radio,down 5,10,4,4.5,8.5,9.5,0.0,0.0,0.0,0.0,0.0,0.0\n", said)
            self.assertIn("\nmade,radio,down 5,10,4,0.1,20.0,20.0,", said)
            self.assertNotIn("\nhigh", said)
            self.assertEqual(table(kept[:9], made)[0], {"radio": {}, "satellite": {}})               # nine flights are too few
            high = {("kept", i) for i in range(4)} | {("made", i) for i in range(6)}
            both, said = table(kept, made, high)
            self.assertEqual(set(both["radio"]), {"burst", "down 5", "burst high"})                  # not once the fall is measured
            self.assertEqual(both["radio"]["burst high"], (0.2, 3.6, 10, 8))
            self.assertIn("\nhigh,radio,burst,10,8,0.1,3.5,20.0,", said)
            self.assertNotIn("burst high", table(kept, made, high - {("made", 5)})[0]["radio"])      # nine again


class Read(unittest.TestCase):
    PAGE = (b"callsign,packettime,altitude_m,latitude,longitude\nA,2020-07-11T14:18:15.000,1500.5,1.5,-2.5\n"
            b"B,2020-07-11T14:18:05.000,1400,1.4,-2.4\n"
            b"A,2020-07-11T14:18:25.000,1500.5,0.0,0.0\nA,2020-07-11T14:18:35.000,1500.5,,\n")

    def read(self, *answers):
        with mock.patch.object(c.urllib.request, "urlopen", mock.Mock(side_effect=answers)), mock.patch.object(c.time, "sleep"):
            return c.read("eoss-1")

    def test_it_reads_a_flight(self):
        fixes = [(1594477085, 1.4, -2.4, 1400), (1594477095, 1.5, -2.5, 1500.5)]
        self.assertEqual(self.read(io.BytesIO(self.PAGE)), fixes)
        busy = urllib.error.HTTPError("", 503, "", None, None)
        self.assertEqual(self.read(busy, busy, io.BytesIO(self.PAGE)), fixes)

    def test_it_gives_up_with_a_reason(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.read(urllib.error.HTTPError("", 404, "", None, None))
        with self.assertRaisesRegex(SystemExit, "does not answer"):
            self.read(*[urllib.error.HTTPError("", 503, "", None, None)] * 10)

    def test_a_rebuild_that_breaks_off_leaves_the_table_alone(self):
        rows = [{"flight": f, "date": "2020-07-11", "half": "made", "burst_m": "28000", "landing_m_s": "5"} for f in ("one", "two")]
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(c, "TABLE", pathlib.Path(folder, "t.csv")), \
                mock.patch.object(c, "flights", lambda: rows), \
                mock.patch.object(c, "read", mock.Mock(side_effect=[record(*FLIGHT), SystemExit()])), \
                contextlib.redirect_stdout(io.StringIO()):
            c.TABLE.write_text("the old one")
            self.assertRaises(SystemExit, c.rebuild)
            self.assertEqual(c.TABLE.read_text(), "the old one")

    def test_what_a_day_on_foot_can_find(self):
        """The table in AFTER_FLIGHT.md: four people, four hours at 1.75 km/h, 15% lost, a strip 100 m wide. Half of the flights landed
        outside the circle, so a day that sees every metre of it finds the payload half of the time."""
        sheet = (c.HERE.parent / "docs" / "AFTER_FLIGHT.md").read_text(encoding="utf-8")
        swept = 4 * 4 * 1.75 * 0.85 * 0.1
        for heard, moment in (("Right after a burst above 31 km", "burst high"), ("5 km above the ground", "down 5"),
                              ("1 km above the ground", "down 1")):
            half = c.predict.MISS["radio"][moment][0]
            found = 50 * (1 - math.exp(-swept / (math.pi * half ** 2)))
            self.assertIn(f"| {heard} | {half} km | {'under 1' if found < 1 else round(found)}% |", sheet)

    def test_a_rebuild_writes_the_table(self):
        page = "packettime,altitude_m,latitude,longitude\n" + "".join(
            f"2020-07-11T{t // 3600:02}:{t // 60 % 60:02}:{t % 60:02}.000,{z},0.00001,{x}\n" for t, _, x, z in record(*GOOD))
        rows = [{"flight": f, "date": "2020-07-11", "half": "made", "burst_m": "28000", "landing_m_s": "5"} for f in ("one", "two")]
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(c, "TABLE", pathlib.Path(folder, "t.csv")), \
                mock.patch.object(c, "flights", lambda: rows), mock.patch.object(c.time, "sleep"), \
                mock.patch.object(c, "invented", lambda: {"mine": record(*GOOD)}), \
                mock.patch.object(c.urllib.request, "urlopen", mock.Mock(side_effect=[io.BytesIO(page.encode()),
                                                                                       io.BytesIO(page[:9000].encode())])), \
                contextlib.redirect_stdout(io.StringIO()) as said:
            c.rebuild()
            got = c.load(c.TABLE)
        self.assertEqual(said.getvalue(), "one \ntwo left out: the record ends in the air\n")
        self.assertEqual({(r["flight"], r["date"], r["half"]) for r in got}, {("one", "2020-07-11", "made"), ("mine", "", "invented")})
        self.assertEqual({r["moment"] for r in got if r["heard"] == "radio"}, set(c.MOMENTS))
        self.assertTrue(all(float(r["newest_km"]) > 0 for r in got))
        start = 1594425600                                              # the same flight, straight through, with the plan of that half
        fixes = [(t + start, 0.00001, x, z) for t, _, x, z in record(*GOOD)]
        for name, day, half in (("one", "2020-07-11", "made"), ("mine", "", "invented")):
            self.assertEqual([[r[k] for k in r] for r in got if r["flight"] == name],
                             c.lines(name, day, half, fixes if name == "one" else record(*GOOD), 28000, 5))


class SavedTables(unittest.TestCase):
    """A truncated or reset card used to raise and lose every later good row."""

    def test_a_missing_date_column_is_a_short_error(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(c, "FLIGHTS", pathlib.Path(folder, "f.csv")) as path:
            path.write_text("flight,burst_m,landing_m_s\nx,28000,5\n")
            with self.assertRaisesRegex(SystemExit, "missing date"):
                c.flights()

    def test_a_non_numeric_or_nan_burst_does_not_hide_later_valid_rows(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(c, "FLIGHTS", pathlib.Path(folder, "f.csv")) as path:
            path.write_text("flight,date,burst_m,landing_m_s\n"
                            "a,2020-01-01,abc,5\n"
                            "b,2020-01-01,nan,5\n"
                            "c,2020-01-01,28000,5\n"
                            "d,2020-01-01,30000,4\n")
            rows = c.flights()
            self.assertEqual([r["flight"] for r in rows], ["c", "d"])
            self.assertEqual(c.plan(), [29000, 4.5])

    def test_truncated_utf8_after_a_good_row_keeps_that_row(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(c, "FLIGHTS", pathlib.Path(folder, "f.csv")) as path:
            path.write_bytes(b"flight,date,burst_m,landing_m_s\n"
                             b"a,2020-01-01,28000,5\n"
                             b"b,2020-01-02,30000,4\xff")
            rows = c.flights()
            self.assertEqual([r["flight"] for r in rows], ["a"])
            self.assertEqual(c.plan(), [28000, 5])

    def test_empty_flights_is_a_short_error(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(c, "FLIGHTS", pathlib.Path(folder, "f.csv")) as path:
            path.write_text("flight,date,burst_m,landing_m_s\n")
            self.assertEqual(c.flights(), [])
            with self.assertRaisesRegex(SystemExit, "No planned flights remain"):
                c.plan()

    def test_a_missing_miss_km_column_is_a_short_error(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(c, "TABLE", pathlib.Path(folder, "t.csv")) as path:
            path.write_text("flight,date,half,heard,moment,newest_km,minutes_late\n"
                            "a,2020-01-01,made,radio,down 5,1,0\n")
            with self.assertRaisesRegex(SystemExit, "missing miss_km"):
                c.summary()

    def test_a_nan_miss_does_not_hide_later_valid_rows(self):
        def line(flight, half, day, miss):
            return f"{flight},{day},{half},radio,down 5,{miss},0,0,0"
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(c, "TABLE", pathlib.Path(folder, "t.csv")) as path:
            kept = [line(f"k{i}", "kept", f"2020-01-{i + 1:02}", "nan" if i == 0 else i + 0.5) for i in range(11)]
            made = [line(f"m{i}", "made", f"2020-01-{i + 12:02}", i + 0.1) for i in range(10)]
            path.write_text("flight,date,half,heard,moment,miss_km,miss_km_true_ground,newest_km,minutes_late\n"
                            + "\n".join(kept + made) + "\n")
            some = [{"flight": f"{half}{i}", "burst_m": 28000, "half": half, "landing_m_s": 5, "date": "2020-01-01"}
                    for half, n in (("kept", 11), ("made", 10)) for i in range(n)]
            with mock.patch.object(c, "flights", lambda: some), mock.patch.object(c, "plan", lambda: [28000, 5]):
                said = io.StringIO()
                with contextlib.redirect_stdout(said):
                    both = c.table()
                    c.summary()
            self.assertEqual(both["radio"]["down 5"][2], 20)            # the NaN row is gone, the rest remain
            self.assertIn("21 of 21 flights.", said.getvalue())
            self.assertIn("\nkept,radio,down 5,10,", said.getvalue())


if __name__ == "__main__":
    unittest.main()
