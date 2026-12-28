"""The live screen. The expected numbers are worked out by hand from the round flight in simulate_flight.py."""
import csv
import json
import math
import pathlib
import random
import re
import socket
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from dataclasses import replace
from types import SimpleNamespace
from unittest import mock
from xml.dom import minidom

import beacon
import countdown
import dashboard
import live
import score
import simulate_flight
from simulate_flight import BURST, LANDING, LAST, T0, WINDOW, Flight

HERE = pathlib.Path(__file__).parent
EARTH = 6378137                                       # metres, at the equator
LATE = "The cut-down timer was due at {}, and it does not fall yet. Either the timer is late, or both cut-downs have failed. Tell air " \
    "traffic control."
SILENT = "Nothing by radio or satellite for {} minutes. Either its logger or its power has stopped, or something here has: check the " \
    "receiver, the antenna and the internet connection."
MOMENTS = -300, 100, 400, 3000, 5000, 5985, 6100, 6500, 7300, 7760, 8000, LAST + 50


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.flight = folder.name, Flight()

    def files(self, t):
        a = self.flight.save(self.folder, t)
        return {"radio": a["radio"][0], "inbox": a["inbox"], "record": a["record"], "station": a["stations"][0]}

    def look(self, t, *without, **other):
        """What the pages know at second t, without the logs that are named."""
        return live.look(T0 + t, **{**{k: v for k, v in self.files(t).items() if k not in without}, **other})

    def marks(self, x):
        return {name: (state, value) for rows in x["marks"].values() for name, state, value, _ in rows}

    def heard(self, *spans, sent=None):
        """The radio is on all the time and hears only the beacons of these seconds, and only these messages come."""
        s = self.flight.stations[0]
        s.rows, s.heard = [(-700, "start", b"")], {t for t in simulate_flight.TIMES if any(a <= t <= b for a, b in spans)}
        if sent is not None:
            self.flight.sent = dict.fromkeys(sent, 40)

    def set_clock(self, files, at, by):
        """From second `at` on, the clock of our computer shows `by` seconds more. It dates the receive log and what comes over the web."""
        at += T0 + self.flight.stations[0].clock
        for name in ("radio", "inbox") if self.flight.route == "web" else ("radio",):
            head, *rows = files[name].read_text().splitlines()
            rows = [(float(t), rest) for t, rest in (r.split(",", 1) for r in rows)]
            files[name].write_text("\n".join([head, *(f"{t + by * (t > at):.3f},{rest}" for t, rest in rows)]) + "\n")

    def fly(self, height):
        """Its height in metres at each second after the release."""
        for t in range(10, LAST + 1, 10):
            self.flight.change([t], alt_cm=round(100 * height(t)))

    def parachute(self, land=7, late=0, plan=None):
        """It bursts so many seconds late and falls as a real one does, slower the thicker the air gets: at 1,500 m with `land` m/s.
        Returns the second of its landing."""
        path, self.flight.entries[0][2]["land_m_s"] = countdown.fall(5, 30250 + 5 * late, land, 300), plan or land
        self.fly(lambda t: min(300 + 5 * t, next((z for s, z in reversed(path) if s <= t), 1e9)))
        return round(path[-1][0])


class FlightSoFar(Case):
    def test_before_the_release(self):
        self.flight.entries.insert(2, (-7000, "t0", {"at": T0 + 20}))
        x = self.look(-300)
        self.assertEqual((x["phase"], x["clock"], x["height_m"], x["rate_m_s"]), ("ground", {"s": -320, "release": False}, 300, 0))
        self.assertEqual((x["height"], x["events"], x["warnings"]), ([], [], []))
        self.assertEqual({state for state, _ in self.marks(x).values()}, {None})
        self.assertNotIn("aim", x)                    # it lies beside the station: no direction
        self.assertEqual((x["plan"][0], x["plan"][-1][1]), ((0, 300), 300))

    def test_in_the_climb(self):
        x = self.look(3000)                           # the newest beacon is from 2990 s and took 1.25 s
        self.assertEqual((x["phase"], x["clock"]["s"], x["height_m"], x["height_s"], x["radio_s"]), ("rising", 3000, 15250, 8.75, 8.75))
        # the newest satellite message is the one of 2730 s. It was sent at 2750 s, and it came at 2770 s
        self.assertEqual((x["rate_m_s"], round(x["climb_m_s"], 2), x["outside_c"], x["satellite_s"]), (5, 5, -56.5, 248.75))
        angle = math.radians(2990 * 1400e-7)
        east, up = (EARTH + 15250) * math.sin(angle), (EARTH + 15250) * math.cos(angle) - EARTH - 300
        self.assertAlmostEqual(x["away_km"], math.hypot(east, up) / 1000, 2)
        self.assertAlmostEqual(x["aim"]["bearing"], 90, 6)
        self.assertAlmostEqual(x["aim"]["up"], math.degrees(math.atan2(up, east)), 3)
        self.assertEqual((x["aim"]["point"], round(x["height"][-1][0], -1), x["height"][-1][1], x["events"]), ("E", 2990, 15250, []))
        self.assertEqual((x["height"][0], x["snr_db"]), ([-299, 300], -5.25))    # five minutes before the release are enough

    def test_the_direction_is_from_the_station(self):
        for place, point, bearing in (((0.4186, 0, 300), "SE", 135), ((0, 0.8372, 300), "W", 270), ((-0.4186, 0.4186, 300), "N", 0)):
            x = self.look(3000, station=place)
            self.assertEqual((x["aim"]["point"], 0 <= x["aim"]["bearing"] < 360), (point, True))
            self.assertLess(abs((x["aim"]["bearing"] - bearing + 180) % 360 - 180), 0.5)
            self.assertAlmostEqual(x["drift_km"], 46.6, delta=0.2)               # it drifts from the launch site, wherever the station is
        self.assertGreater(self.look(3000, station=(-0.4186, 0.42, 300))["aim"]["bearing"], 359)

    def test_one_wild_position_changes_nothing(self):
        def seen():
            x = self.look(3000)
            return x["away_km"], x["aim"], re.findall(r'class="ring".*?/>', x["map"]), x["drift_km"]
        before = seen()
        self.flight.change([1500], lat_e7=450_000_000)                           # 45 degrees to the north
        self.assertEqual(seen(), before)
        self.flight.change([2990], lat_e7=450_000_000)                           # and the newest one: then the one before it counts
        self.assertAlmostEqual(seen()[0], before[0], delta=0.3)

    def test_missed_is_never_taken_back(self):
        """Nothing is heard after 5500 s. At 5820 s that is longer than 5 minutes, but it can have fallen below 25 km meanwhile. Only a
        newer height tells. If that comes from below 25 km, nobody knows how long the silence above it was."""
        name = "Longest silence above 25 km"
        self.parachute()
        for again, last in (5900, "missed"), (6200, None):
            self.heard((-600, 5500), (again, LAST), sent=range(30, 5500, 300))
            self.assertEqual([self.marks(self.look(t))[name][0] for t in (5700, 5820, 5895, again + 20, 8300)],
                             ["met", "open", "open", last, last])
            missed = set()
            for t in range(0, LAST, 190):
                now = {k for k, (state, _) in self.marks(self.look(t)).items() if state == "missed"}
                self.assertLessEqual(missed, now, t)
                missed = now

    def test_wrong_dates_change_nothing(self):
        """The newest six beacons have a date 20 days off, and right positions. Only that of the first one can be an old one repeated."""
        for t in 3000, 6100, 7760:
            self.flight = Flight()
            before = self.look(t)
            for made in range(t - 60, t, 10):
                self.flight.change([made], time=T0 + made + 20 * 86_400)
            x = self.look(t)
            self.assertEqual(set(x), set(before))
            self.assertLessEqual({k for k in x if x[k] != before[k]}, {"beacons", "height", "map", "crew_map", "ahead"})
            self.assertEqual((x["beacons"]["last"], x["height"][-1], len(x["height"])),
                             (before["beacons"]["last"], before["height"][-1], len(before["height"]) - 1))

    def test_from_burst_to_landing(self):
        x = self.look(6100)                           # nothing newer than 6090 s is there
        self.assertEqual((x["phase"], x["height_m"], x["rate_m_s"]), ("falling", 25250, -50))
        self.assertEqual([(n, round(t, -1), h) for n, t, h in x["events"]], [("25 km", 4940, 25000), ("burst", BURST, 30250)])
        x = self.look(8000)
        self.assertEqual((x["phase"], x["height_m"], x["rate_m_s"], x["events"][-1][0]), ("landed", 250, 0, "landing"))
        self.assertEqual(round(x["events"][-1][1], -1), LANDING)
        self.parachute()
        x = self.look(6500)                           # the radio has been off since 6300 s: the message from 6330 s is the newest
        self.assertEqual((x["height_m"], round(x["radio_s"]), x["satellite_s"], x["quiet"]), (18860, 209, 148.75, WINDOW[1]))
        self.assertAlmostEqual(x["rate_m_s"], (18860 - self.flight.beacon(6270).alt_cm / 100) / 60)          # over a minute at least

    def test_what_is_old_is_not_shown_as_new(self):
        self.flight.stations[0].heard = {t for t in self.flight.stations[0].heard if t < 1000}
        self.flight.sent = {t: s for t, s in self.flight.sent.items() if t < 1000 or t == 2730}
        self.assertEqual([self.look(t)["outside_c"] is None for t in (1880, 1900)], [False, True])          # 15 minutes after 990 s
        x = self.look(2800)                           # one message, half an hour after the last beacon
        self.assertEqual((x["height_m"], x["rate_m_s"], x["outside_c"]), (13950, None, -56.5))

    def test_the_page_gets_400_points_at_most(self):
        x = self.look(8000)
        self.assertTrue(200 < len(x["height"]) <= 401)
        self.assertEqual(round(x["height"][-1][0], -1), 7990)

    def test_the_marks_so_far(self):
        at = {t: self.marks(self.look(t)) for t in (3000, 5985, 6500, 7300, 8000)}
        self.assertEqual(at[3000]["Received in the climb"], ("met", "100.0%"))
        self.assertEqual(at[3000]["Greatest distance"], ("met", "49.0 km, signal for 100 km or more"))
        self.assertEqual(at[3000]["Messages in the flight"], ("open", "10, 0 of them made above 25 km"))
        self.assertEqual(at[3000]["Messages while the radio station was off"], ("open", "planned from T+1:45:00"))
        self.assertEqual(at[3000]["Longest silence above 25 km"], (None, ""))
        self.assertEqual(at[5985]["Longest silence above 25 km"], ("met", "10 s"))
        self.assertEqual(at[5985]["Messages in the flight"], ("met", "20, 3 of them made above 25 km"))
        self.assertEqual(at[6500]["Messages while the radio station was off"], ("open", "1 in 3.3 min"))
        self.assertEqual(at[7300]["Messages while the radio station was off"], ("met", "3 in 16.0 min"))
        self.assertEqual(at[7300]["Greatest distance"], ("met", "113.8 km"))
        self.assertEqual(at[8000]["Received over the whole flight"], ("met", f"{100 * 684 / 780:.1f}%"))

    def test_a_weak_signal(self):
        self.flight.stations[0].snr = {t: -18 for t in simulate_flight.TIMES if t > 2000}
        x = self.look(3000)                           # of those from 44.1 km on the middle one is at 46.5 km, and 2 dB are a quarter more
        self.assertEqual((x["snr_db"], self.marks(x)["Greatest distance"]), (-18, ("open", "49.0 km, signal for 58.6 km")))
        self.flight.stations[0].heard -= set(range(6000, LAST, 10))              # near 100 km
        self.assertEqual(self.marks(self.look(8200))["Greatest distance"][0], "missed")

    def test_what_can_no_longer_be_met_is_missed(self):
        self.flight.stations[0].heard -= set(range(5000, 5400, 10))              # a silence of 410 s above 25 km
        self.flight.stations[0].rows.append((4000, "good", bytes(45)))           # an accepted packet that is no beacon
        x = self.marks(self.look(5500))
        self.assertEqual((x["Longest silence above 25 km"], x["Accepted packets that are wrong"][0]), (("missed", "410 s"), "missed"))
        self.flight.stations[0].heard -= set(range(0, 5000, 10))
        self.assertEqual([self.marks(self.look(t))["Received in the climb"][0] for t in (5500, 6260, 6320)],
                         ["open", "open", "missed"])                             # it bursts at 5990 s, and is sure to fall 5 minutes later
        self.assertEqual(self.marks(self.look(6100))["Received over the whole flight"][0], "open")
        self.flight.entries = [e for e in self.flight.entries if e[1] != "window"]
        self.assertEqual(self.marks(self.look(7300))["Messages while the radio station was off"], ("missed", "not declared"))

    def test_the_screen_ends_with_the_figures_of_the_scorer(self):
        worse = Flight()
        worse.stations[0].heard -= set(range(4950, 5400, 10)) | set(range(500, 2000, 10))
        for self.flight in (Flight(), simulate_flight.demo(), worse):
            files, shown = self.files(math.inf), self.marks(self.look(self.flight.last + 60))
            final = score.Flight(radio=[files["radio"]], stations=[files["station"]], inbox=files["inbox"], record=files["record"])
            for name, _, rule in (r for link in ("Radio link", "Satellite link") for r in score.RULES[link]):
                state, value, _ = rule(final)
                self.assertEqual(shown[name], ("missed" if state == score.FAIL else "met", value))

    def test_satellite_messages_alone_are_enough(self):
        x = self.look(3000, "radio", "station")       # the newest message is from 2730 s
        self.assertEqual((x["phase"], x["height_m"], x["satellite_s"], x["radio_s"], x["station"]), ("rising", 13950, 250, None, False))
        self.assertEqual((x["warnings"], "aim" in x, "first position" in x["map"]), ([], False, True))
        # 7830 s and 8130 s are the first two messages from the ground
        self.assertEqual([self.look(t, "radio", "station")["phase"] for t in (6700, 7900, 8200)], ["falling", "falling", "landed"])
        self.assertEqual(self.marks(x)["Greatest distance"], (None, ""))

    def test_started_in_mid_flight_without_a_record(self):
        x = self.look(6100, "record")                 # the release is then found from the first beacons that rise
        self.assertEqual((x["phase"], x["receiver"][0], x["plan"], x["clock"]["release"]), ("falling", "Not declared", [], True))
        self.assertEqual(x["warnings"], [])           # nobody can type the release into a record that this page is not told of
        self.assertLess(abs(x["clock"]["s"] - 6100), 15)
        self.flight.stations[0].heard = {t for t in self.flight.stations[0].heard if t > 4000}
        self.flight.sent = {t: s for t, s in self.flight.sent.items() if t > 4000}
        x = self.look(6100, "record")
        self.assertEqual((x["phase"], x["height_m"], x["events"][-1][0]), ("falling", 25250, "burst"))

    def test_the_clock_of_our_computer_is_wrong(self):
        """What came over the web was dated by it, what came by mail was not."""
        for self.flight.stations[0].clock in (3600, -3600):
            for self.flight.route in ("web", "mail"):
                x = live.look(T0 + 3000 + self.flight.stations[0].clock, **self.files(3000))
                self.assertEqual((x["phase"], round(x["radio_s"]), round(x["satellite_s"], -1), x["clock"]["s"]), ("rising", 9, 250, 3000))

    def test_the_clock_of_our_computer_is_set_in_flight(self):
        """By an hour, at 3000 s. The beacons tell which time it showed before and after that."""
        for by in 3600, -3600:
            files = self.files(3300)
            self.set_clock(files, 3000, by)
            x = live.look(T0 + 3300 + by, **files)
            self.assertAlmostEqual(x["clock"]["s"], 3300, delta=10)
            self.assertEqual((x["phase"], x["height_m"], x["height_s"] < 10, x["warnings"]), ("rising", 16750, True, []))
            self.assertEqual(x["receiver"][0], "In 50 min")

    def test_a_second_release_typed_by_mistake(self):
        self.flight.entries.insert(3, (3000, "release", {}))
        x = self.look(5000)
        self.assertEqual((x["clock"]["s"], x["cautions"]), (
            5000, ["The flight record has one more release, at T+0:50:00. T+ goes by the one at the launch."]))
        self.assertEqual(self.marks(x)["Messages while the radio station was off"][1], "planned from T+1:45:00")

    def test_nobody_typed_the_release_or_heard_the_launch(self):
        """So there is no T+ and no window. The rest goes on."""
        self.flight = simulate_flight.demo()
        self.flight.entries = [e for e in self.flight.entries if e[1] != "release"]
        self.flight.sent = dict.fromkeys(range(930, 9000, 300), 40)
        self.flight.stations[0].heard -= set(range(-290, 900))
        x = self.look(7000)
        self.assertEqual((x["clock"], x["phase"], x["plan"], x["receiver"]), (
            {"flies": True}, "falling", [], ["Not declared", "Leave the receiver on.", False]))
        self.assertEqual(x["warnings"], ["It flies, but the flight record has no release. Type it in the countdown now, or the radio-off "
                                         "window does not count."])
        self.assertAlmostEqual(x["landing"]["in_s"], 9619 - 7000, delta=300)
        self.assertEqual(live.public(x)["clock"], {"flies": True})
        for t in range(6000, 7000, 10):                                          # and the logger starts again
            self.flight.change([t], counter=(t - 6000) // 10)
        self.assertEqual(self.look(7000)["cautions"], ["The payload's logger started again 17 min ago."])

    def test_a_balloon_that_floats_does_not_fall(self):
        """It hangs at 15 km, or it sinks slowly. What would come down at more than 2 m/s near the ground has no balloon any more."""
        self.flight.entries[2:2] = [(-130, "check", {"item": "timer", "value": 119}), (-120, "check", {"item": "pin", "value": "yes"})]
        for sink in 0, 0.3:
            self.fly(lambda t: min(300 + 5 * t, 15000 - sink * max(0, t - 2940)))
            for t in 3700, 7300:
                self.assertEqual((self.look(t)["phase"], self.look(t)["events"]), ("rising", []))
            self.assertIn(LATE.format("T+1:57:00"),
                          self.look(7300)["warnings"])
        for land, phase in (1.7, "rising"), (2.3, "falling"):
            self.parachute(land)
            self.assertEqual(self.look(6400)["phase"], phase, land)
        self.parachute()                              # it falls at 50 m/s after the burst at 5990 s
        self.assertEqual([self.look(t)["phase"] for t in (6005, 6015)], ["rising", "falling"])

    def test_a_burst_after_it_sank_for_half_an_hour(self):
        """One minute of the fall is enough to notice it."""
        self.fly(lambda t: min(300 + 5 * t, 15000 - 0.5 * max(0, t - 2940)) - 12 * max(0, t - 5000))
        self.assertEqual([self.look(t)["phase"] for t in (4995, 5060)], ["rising", "falling"])
        (name, at, height), = self.look(5060)["events"]                          # that is not when it was at its highest
        self.assertEqual((name, round(height)), ("burst", round(15000 - 0.5 * (at - 2940))))
        self.assertTrue(4940 <= at <= 5000, at)                                  # at most a minute early

    def test_a_balloon_that_hangs_still_has_not_landed(self):
        """From 2000 to 2200 s it hangs in calm air at 3,940 m. It sinks on at 1 m/s and lies on the ground from 5840 s on."""
        def way(t):
            return min(t, 2000) + max(0, min(t, 5840) - 2200)
        self.fly(lambda t: min(300 + 5 * t, 5940 - way(t)))
        for t in range(10, LAST + 1, 10):
            self.flight.change([t], lon_e7=1400 * way(t))
        for t, phase in (2070, "rising"), (2190, "rising"), (5000, "rising"), (5950, "rising"), (6150, "landed"), (8000, "landed"):
            self.assertEqual(self.look(t)["phase"], phase, t)
        self.assertEqual(self.marks(self.look(2070))["Messages while the radio station was off"], ("open", "planned from T+1:45:00"))
        self.assertEqual([(name, height) for name, _, height in self.look(6150)["events"]], [("landing", 300)])

    def test_a_balloon_that_sinks_fast_and_then_hangs_still(self):
        """It sinks with 4 m/s, and from 2000 to 2150 s it hangs in calm air at 1,700 m. Then it sinks on."""
        def way(t):
            return t - min(max(t - 2000, 0), 150)
        self.fly(lambda t: min(300 + 5 * t, 3700) if t <= 1500 else max(300, 1700 + 4 * (2000 - way(t))))
        for t in range(10, LAST + 1, 10):
            self.flight.change([t], lon_e7=1400 * way(t))
        self.assertNotIn("landed", [self.look(t)["phase"] for t in range(1900, 2300, 20)])

    def test_a_landing_on_a_hill(self):
        """At a height far above the launch site it can still hang on a balloon. So it has to lie there for five minutes. Ten minutes after
        the landing somebody drives away with it."""
        for ground, first in (580, 70), (2000, 290):
            self.flight = Flight()
            path = countdown.fall(5, 30250, 7, ground)
            self.fly(lambda t: min(300 + 5 * t, next((z for s, z in reversed(path) if s <= t), 1e9)))
            self.flight.entries[0][2]["land_m_s"], down = 7, math.ceil(path[-1][0] / 10) * 10
            for t in range(down, LAST + 1, 10):
                self.flight.change([t], lon_e7=1400 * (down + 2 * max(0, t - down - 600)))
            for t in (*range(down - 100, down + 420, 10), down + 700, down + 1200):
                x = self.look(t)
                self.assertEqual(x["phase"], "falling" if t < down + first else "landed", (ground, t - down))
                self.assertEqual(x["warnings"], [], (ground, t - down))

    def test_a_burst_that_nobody_heard(self):
        """Nothing comes between 5890 and 6040 s. It bursts at 5990 s: that is worked out from the speeds before and after that."""
        self.parachute()
        self.heard((-600, 5890), (6040, LAST), sent=())
        (name, at, height), = [e for e in self.look(6500)["events"] if e[0] == "burst"]
        self.assertAlmostEqual(at, 5990, delta=5)
        self.assertAlmostEqual(height, 30250, delta=100)

    def test_one_wrong_height_in_the_fall(self):
        """By satellite alone. At 6930 s it is at about 10 km, and the message says 23 km. It does not rise again for that."""
        self.parachute()
        self.heard(sent=range(30, LAST, 300))
        self.assertLess(self.flight.beacon(6930).alt_cm, 1_100_000)
        self.flight.change([6930], alt_cm=2_300_000)
        self.assertEqual({self.look(t, "radio")["phase"] for t in (6700, 7000, 7100, 7300)}, {"falling"})

    def test_a_balloon_that_rises_again_did_not_fall(self):
        """It floats at 4,500 m. From 2000 to 2100 s it sinks by 250 m, and until 2300 s it rises by 200 m."""
        def height(t):
            sunk = 0.5 * min(max(t - 940, 0), 1000) + 2.5 * min(max(t - 2000, 0), 100) - min(max(t - 2100, 0), 200)
            return min(300 + 5 * t, 5000) - sunk
        for wrong in {}, {2080: 400, 2100: -400}:                                # one wrong height decides nothing
            self.fly(lambda t: height(t) + wrong.get(t, 0))
            self.assertEqual("".join(self.look(t)["phase"][0].upper() for t in (2045, 2065, 2085, 2245, 2600)), "RFFRR", wrong)

    def test_one_quick_minute_of_a_balloon_that_floats(self):
        """It floats at 4,000 m and sinks by 420 m from 3000 to 3140 s. Or it loses gas at 15 km and sinks with 0.5 m/s, but from 5000 to
        5080 s with 5 m/s. For a while that looks like a fall."""
        for height, quick, end in (lambda t: min(300 + 5 * t, 4000) - 3 * min(max(t - 3000, 0), 140), 3000, 135), \
                (lambda t: min(300 + 5 * t, 15000) - 0.5 * max(t - 2940, 0) - 4.5 * min(max(t - 5000, 0), 80), 5000, 75):
            self.fly(height)
            self.assertEqual([self.look(quick + s)["phase"] for s in (0, end, 250, 1000, 2400)],
                             ["rising", "falling", "rising", "rising", "rising"])
            x = self.look(quick + 1000)
            self.assertEqual((x["events"], x["receiver"][0].startswith("In "), x["warnings"][0][:11]), ([], True, "Slow climb:"))

    def test_it_is_carried_up_a_hill_after_the_landing(self):
        """It landed at 7487 s and goes on sending in the car."""
        self.fly(lambda t: 300 + 5 * t if t <= 5990 else max(30250 - 20 * (t - 5990), 300 + max(0, t - 7800)))
        for t in range(7490, LAST + 1, 10):
            self.flight.change([t], lon_e7=1400 * (7490 + max(0, t - 7800)))
        for t in 7470, 7570, 7800, 8000, 8300:
            self.assertEqual(self.look(t)["phase"], "falling" if t == 7470 else "landed", t)

    def test_after_the_landing_the_place_stays(self):
        """The newest beacons come without a position, or with a wild one."""
        blind = {"valid": simulate_flight.ALL & ~live.beacon.FIX, "time": 0, "lat_e7": 0, "lon_e7": 0, "alt_cm": 0}
        for times, strange, old in ([8380, 8390], blind, 24), ([8390], {"lat_e7": 450_000_000}, 14):
            self.flight = Flight()
            self.flight.change(times, **strange)
            x = self.look(8395)
            self.assertEqual((x["phase"], round(x["place_s"]), x["cautions"]), ("landed", old, []))
            self.assertEqual([round(v, 7) for v in x["place"]], [0, LANDING * 1400 / 1e7])

    def test_two_wild_places_that_agree(self):
        """They are the last ones that ever come, 300 km to the north, after the landing or shortly before it."""
        for end in 8390, 7700:
            self.flight = Flight()
            self.heard((-600, end), sent=range(30, end - 100, 300))
            self.flight.change([end - 10, end], lat_e7=27_000_000)
            x, east = self.look(end + 100), min(end - 20, LANDING) * 1400 / 1e7
            self.assertEqual([round(v, 7) for v in x["place"]], [0, east])
            self.assertEqual((x["aim"]["point"], round(x["place_s"])), ("E", 119))

    def test_a_place_that_moves_after_the_landing(self):
        """From 8000 s on somebody drives away with it, 0.0002 degrees or 22 m in a second."""
        for t in range(8000, LAST + 1, 10):
            self.flight.change([t], lon_e7=1400 * LANDING + 2000 * (t - 8000))
        self.assertEqual(self.look(8040)["cautions"], [])                        # 0.7 km
        x = self.look(8395)                                                      # 390 seconds with 0.0002 degrees or 22.264 m
        self.assertEqual((x["phase"], round(x["place"][1], 4)), ("landed", 1.1686))
        self.assertEqual(x["cautions"], ["It lay at 0.00000, 1.09060. Its newest position is 8.7 km from there. Somebody moves it, or that "
                                         "position is wrong."])

    def test_a_landing_that_nobody_heard(self):
        """The newest position in the air is from 3.7 km, and the next ones are from the ground. So it lies there, and nobody knows since
        when."""
        f = self.flight = simulate_flight.demo()
        end, newest, made = f.last - 900, f.beacon(f.last // 10 * 10), f.beacons[0]
        for n, t in enumerate(range(max(made) + 10, end + 7200, 10), newest.counter + 1):
            made[t] = replace(newest, counter=n, time=T0 + t)
        f.last, high = end + 7190, {t for t, b in made.items() if t < 6000 or b.alt_cm > 370_000}
        f.stations[0].rows, f.stations[0].heard = f.stations[0].rows[:1], high
        f.sent = {t: 40 for t in range(30, f.last, 300) if t < max(high) or t > end + 60}
        for t in end + 700, end + 7100:
            x = self.look(t)
            self.assertEqual((x["phase"], x["receiver"][0], [e[0] for e in x["events"]]), ("landed", "Not flown", ["25 km", "burst"]))
            self.assertEqual((x["place"][1], x["warnings"], "landing" in x), (newest.lon_e7 / 1e7, [], False))

    def test_the_landing_cuts_the_window_short(self):
        """The station is off for 16 minutes, and it lands after 9 of them. Two messages came until then, so the mark is not met."""
        self.flight = simulate_flight.demo()
        end, s = self.flight.last - 900, self.flight.stations[0]
        s.rows = [s.rows[0], (end - 545, "stop", b""), (end + 415, "start", b"")]
        s.heard = {t for t in simulate_flight.TIMES if t < end - 545} | {t for t in s.heard if t < end - 545}
        self.flight.sent = {t // 10 * 10: 40 for t in (*range(30, end - 700, 300), end - 600, end - 350, end - 100)}
        for t in end + 355, end + 3415:
            self.assertEqual(self.marks(self.look(t))["Messages while the radio station was off"], ("open", "2 in 9.1 min"))

    def test_a_silence_that_may_have_been_below_25_km(self):
        """Then it does not count. So a silence is too long for sure only if a newer position shows that it was still higher."""
        def marks(*times):
            return [self.marks(self.look(t))["Longest silence above 25 km"][0] for t in times]
        messages = range(30, 5900, 300)
        self.heard((-600, 5980), sent=messages)                                  # it can have burst just after that
        self.assertEqual(marks(6260, 6300, 7000), ["met", "open", "open"])
        self.heard((-600, 5300), (5650, LAST), sent=range(30, 5300, 300))        # here it only rose on
        self.assertEqual(marks(5595, 5640, 5700), ["met", "open", "missed"])
        self.heard((-600, 5300), sent=messages)                                  # and here the message of 5730 s says so
        self.assertEqual(marks(5760, 5775), ["open", "missed"])
        self.parachute()                                                         # it falls below 25 km at 6110 s
        self.heard((-600, 6050), (6500, LAST), sent=messages)
        self.assertEqual(marks(6400, 6450, 6495, 6515, 8000), ["met", "open", "open", "met", "met"])
        self.parachute(3, late=1100)                                             # it bursts at 7090 s and is above 25 km until 7570 s
        self.heard((-600, 7100), sent=[*range(30, 7100, 300), 7550])
        self.assertEqual(marks(7450, 7580, 7595), ["met", "open", "missed"])

    def test_nothing_yet(self):
        x = live.look(T0)
        self.assertEqual([x[k] for k in ("phase", "clock", "map", "warnings")], ["ground", {}, None, []])
        self.assertEqual((x["radio_s"], x["satellite_s"]), (None, None))

    def test_a_hold_stops_the_clock_until_there_is_a_new_time(self):
        self.flight.entries[2:2] = [(-7000, "t0", {"at": T0}), (-900, "hold", {"reason": "gusts"}), (-600, "t0", {"at": T0 + 600})]
        self.assertEqual(self.look(-1000)["clock"], {"s": -1000, "release": False})
        self.assertEqual(self.look(-700)["clock"], {"hold": "gusts"})
        self.assertEqual(self.look(-500)["clock"], {"s": -1100, "release": False})
        self.flight.entries += [(100, "t0", {"at": T0 + 9000}), (200, "hold", {"reason": "too late"})]
        self.assertEqual(self.look(3000)["clock"], {"s": 3000, "release": True})                            # it flies

    def test_an_entry_that_makes_no_sense_is_passed_over(self):
        """The one before it counts."""
        self.flight.entries[2:2] = [(-7000, "t0", {"at": T0}), (-6900, "plan", {**self.flight.entries[0][2], "burst_m": 1e300}),
                                    (-6800, "t0", {"at": 1e300}), (-6700, "t0", {"at": math.nan}), (-6600, "t0", {"at": "soon"})]
        x = self.look(-500)
        self.assertEqual((x["clock"], x["plan"][0], len(x["plan"]) > 20), ({"s": -500, "release": False}, (0, 300), True))

    def test_every_map_is_whole(self):
        self.flight = simulate_flight.demo()
        for t in (*MOMENTS, 9500, 9700, 9950, self.flight.last):
            for without in ((), ("station",), ("radio",), ("inbox", "record")):
                x = self.look(t, *without)
                for name in ("map", "crew_map"):
                    if x.get(name):
                        minidom.parseString(x[name])
                        self.assertNotRegex(x[name], "nan|inf")
                json.dumps(x, allow_nan=False)

    def test_the_map_is_to_scale(self):
        self.flight = simulate_flight.demo()
        x, f = self.look(7000), self.flight.beacon(max(t for t in self.flight.stations[0].heard if t < 6999))
        for name, spot in ("map", None), ("crew_map", x["landing"]):
            text = x[name]
            ring = re.findall(r'class="ring" cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"', text)
            step = math.gcd(*(int(k) for k in re.findall(r">(\d+) km<", text)))
            (x0, y0), scale = map(float, ring[0][:2]), float(ring[0][2]) / step                              # pixels, pixels per kilometre
            station = re.search(r'class="station" d="M([\d.]+) ([\d.]+)', text)
            self.assertEqual((float(station[1]), float(station[2]) + 8), (x0, y0))
            east, north = ((EARTH + f.alt_cm / 100) / 1000 * math.sin(math.radians(v / 1e7)) for v in (f.lon_e7, f.lat_e7))
            there = re.search(r'class="falling" cx="([\d.]+)" cy="([\d.]+)"', text)
            for got, want in (float(there[1]) - x0, scale * east), (y0 - float(there[2]), scale * north):
                self.assertAlmostEqual(got, want, delta=0.5)
            self.assertGreater(abs(scale * north), 5)                                                      # so that up and down differ
            if spot:
                cx, cy, r = map(float, re.search(r'class="aim about" cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"', text).groups())
                self.assertAlmostEqual(cx - x0, scale * spot["east"], delta=1)
                self.assertAlmostEqual(y0 - cy, scale * spot["north"], delta=1)
                self.assertTrue(cx - r > 0 and cx + r < 600 and cy - r > 0 and cy + r < 440, "the circle is on the map")

    def test_no_name_on_the_map_lies_on_another(self):
        """Nor on the payload, nor a number of kilometres on the track. On a phone, where the letters are largest: 25 pixels high and
        about 13 wide."""
        self.flight = simulate_flight.demo()
        for t in range(0, self.flight.last, 200):
            x = self.look(t)
            for name in "map", "crew_map":
                text, boxes = x.get(name) or "", []
                for left, y, side, words in re.findall(r'<text class="\w*" x="([\d.]+)" y="([\d.]+)" text-anchor="(\w+)">([^<]+)<', text):
                    left = float(left) - 13 * len(words) * {"start": 0, "middle": 0.5, "end": 1}[side]
                    boxes.append((left, float(y) - 20, left + 13 * len(words), float(y) + 5, words))
                for a, b in re.findall(rf'class="{x["phase"]}" cx="([\d.]+)" cy="([\d.]+)"', text):
                    boxes.append((float(a) - 8, float(b) - 8, float(a) + 8, float(b) + 8, "payload"))
                track = [(float(x), float(y)) for x, y in re.findall(r"[ML]([\d.]+) ([\d.]+)", "".join(
                    re.findall(r'class="(?:track|gap)" d="([^"]*)"', text)))]
                for n, (a, b, c, d, one) in enumerate(boxes):
                    for e, f, g, h, other in boxes[:n]:
                        self.assertFalse(a < g and e < c and b < h and f < d, (t, name, one, other))
                    self.assertFalse("km" in one and any(a < x < c and b < y < d for x, y in track), (t, name, one))
                self.assertEqual(" km<" in text, bool(text), (t, name))
                station = re.search(r'class="station" d="M[\d.]+ ([\d.]+)', text)                      # the track is to the north of it
                self.assertTrue(not text or float(station[1]) + 8 < next(b for _, b, *_, x in boxes if x == "ground station"), t)

    def test_names_on_a_crowded_map(self):
        spot, near = {"east": -100, "north": 50, "km": None}, (-100, 50, 900)
        for payload, events, below in (((-50, 50, 900), [], True), ((-100, 45, 900), [], False), ((-100, 53, 900), [], True),
                                       (near, [("burst", (1, *near)), ("landing", (1, *near))], True)):
            text = live.draw([(0, 0, 0, 300), (1, *payload)], events, True, "falling", spot)
            names = {name: float(y) for y, name in re.findall(r'y="([\d.]+)" text-anchor="\w+">([^<]+)<', text)}
            cross = float(re.search(r'class="aim" d="M[\d.]+ ([\d.]+)', text)[1])
            self.assertEqual(names["should land here"] > cross, below, (payload, names))
            self.assertLessEqual({"ground station", *(name for name, _ in events)}, set(names))              # none is left out

    def test_a_name_beside_the_arrow_or_the_station(self):
        """Above its point, but not on the arrow to the north. If something lies on both sides, rather on the track than on the station."""
        def below(flat, *point):
            text = live.draw(flat, [("burst", (1, *point, 900))], True, "falling")
            name, dot = (float(re.search(x, text)[1]) for x in (r'y="([\d.]+)"[^>]*>burst<', r'class="event" cx="[\d.]+" cy="([\d.]+)"'))
            return name > dot
        east = [(0, 0, 0, 300), (1, 60, 68, 900), (2, 100, 60, 900), (3, 90, 50, 900)]
        self.assertEqual([below(east, 100, 60), below(east, 70, 60)], [True, False])
        south = [(10 * i, 0, -i / 2, 900) for i in range(101)]
        self.assertEqual([below(south, 0, -5), below(south, 0, -20)], [True, False])

    def test_a_gap_is_dotted(self):
        for t, gap in (3000, False), (7400, True):    # from 6290 to 7260 s there are only four satellite messages
            self.assertEqual(re.search(r'class="gap" d="([^"]*)"', self.look(t)["map"])[1] > "", gap)


class Warnings(Case):
    def climb(self, speed, top=1e9):
        for t in range(0, LAST, 10):
            self.flight.change([t], alt_cm=round(100 * min(300 + speed * t, top)))

    def pin(self, minutes, at=-60, value="yes", place=2):
        self.flight.entries[place:place] = [
            (at - 100, "check", {"item": "timer", "state": "go", "value": minutes, "limit": "", "note": ""}),
            (at, "check", {"item": "pin", "state": "go", "value": value, "limit": "", "note": ""})]

    def test_a_good_flight_has_none(self):
        self.flight = simulate_flight.demo()
        self.pin(135)
        for t in (*MOMENTS, 9500, 9700, 9950, self.flight.last):
            x = self.look(t)
            self.assertEqual((x["warnings"], x["cautions"]), ([], []), t)

    def test_slow_climb(self):
        self.climb(2.9)                               # row S5 of the failure table: 1 kg short on lift
        self.pin(130)                                 # pulled 60 s before the release
        self.assertEqual(self.look(270)["warnings"], [])                         # by 230 s of climb nobody can tell yet
        for t in 290, 400, 3000:
            self.assertEqual(self.look(t)["warnings"], [
                "Slow climb: 2.9 m/s, planned 5. At this rate it bursts at about T+2:52, not at T+1:40. It will drift further. "
                "The timer cuts at T+2:09:00."])
        for climb, warned in (3.85, False), (3.7, True):                         # real flights scatter by up to 1.22 m/s
            self.climb(climb)
            self.assertEqual(bool(self.look(400)["warnings"]), warned, climb)
        for t, text in (8080, "At this rate it bursts at about T+2:15, not at T+1:40"), (                    # 30,250 m at 8094.6 s
                8110, "It is higher than its planned burst at 30.25 km already"):
            self.assertEqual(self.look(t)["warnings"][-1].split(". ")[1], text)

    def test_no_slow_climb_just_after_the_burst(self):
        """It rises with 4 m/s to 28 km. In the first seconds of the fall the mean of ten minutes is below the limit of 3.78 m/s. One of the
        messages was made 5 seconds after the burst, and the one before it at 6630 s."""
        self.heard((-600, LAST))
        self.fly(lambda t: 300 + 4 * t if t <= 6925 else 28_000 - 40 * (t - 6925))
        for without in (), ("radio",):
            for t in range(6925, 7285, 5):
                self.assertNotIn("Slow climb", " ".join(self.look(t, *without)["warnings"]), (t, without))
            self.assertEqual(self.look(7285, *without)["phase"], "falling")

    def test_a_burst_between_two_messages(self):
        """It floats at 14 km until the timer cuts it loose at 5940 s. Only the satellite works. One message is from 5660 s and the next one
        from 6190 s, 2 km lower. That is no slow climb, and nobody can say that the timer has failed."""
        path = countdown.fall(5, 14000, 4, 300)
        top = max(s for s, z in path if z >= 13990)
        self.fly(lambda t: min(300 + 5 * t, 14000) if t <= 5940 else next((z for s, z in reversed(path) if s <= top + t - 5940), 14000))
        self.pin(100)
        self.heard((-600, 0), sent=[*range(50, 5700, 510), 6190, 6490])
        slow = "Slow climb: 0.0 m/s, planned 5. It hardly rises any more at 14.0 km. It will drift further. The timer cuts at T+1:39:00."
        for t, phase, warnings in (5900, "rising", [slow]), (6235, "rising", []), (6500, "rising", []), (6535, "falling", []):
            x = self.look(t, "radio")
            self.assertEqual((x["phase"], x["warnings"]), (phase, warnings), t)

    def test_a_climb_that_ends_or_never_begins(self):
        level = "Slow climb: 0.0 m/s, planned 5. It hardly rises any more at 0.7 km. It will drift further."
        for height, t, text in ((lambda t: min(700, 300 + 5 * t), 1000, level),
                                (lambda t: 300 + 0.4 * t, 1000, level.replace("0.0", "0.4")),
                                (lambda t: min(5 * t, 1500) - 0.5 * max(t - 300, 0), 1900, level.replace("0.0", "\u22120.5")),
                                (lambda t: 300, 400, "Slow climb: 0.0 m/s, planned 5. It has not left the ground."),
                                (lambda t: 390, 400, "Slow climb: 0.2 m/s, planned 5. It has not left the ground.")):
            self.fly(height)
            x = self.look(t)
            self.assertEqual((x["phase"], x["warnings"]), ("rising", [text]))
        self.fly(lambda t: min(1500, 300 + 5 * t))                               # without a plan it is told only when it does not rise
        self.flight.entries = [e for e in self.flight.entries if e[1] != "plan"]
        for without in [], ["record"]:
            self.assertEqual([self.look(t, *without)["warnings"] for t in (230, 1000)], [
                [], ["Slow climb: 0.0 m/s. It hardly rises any more at 1.5 km. It will drift further."]])

    def test_nobody_heard_it_until_it_lay_on_the_ground(self):
        """Nothing comes between 50 and 7800 s. By then it lies on a hill, or lower than the launch site, but 50 km away."""
        text = "It has not moved for at least 5 minutes, at {} km above the sea. Either it lies on the ground there, or its GPS hangs."
        self.pin(100)
        for ground, words in (900, "0.9"), (250, "0.2"):
            self.fly(lambda t: 300 if t < 60 else ground)
            self.flight.change(range(60, LAST + 1, 10), lon_e7=4_500_000)
            self.heard((-600, 0), (8000, LAST), sent=[-250, 50, *range(7800, LAST, 300)])
            for without in (), ("radio",):
                x = self.look(7900, *without)                                    # one message: that is not enough to say anything
                self.assertEqual((x["phase"], x["warnings"]), ("rising", []), (ground, without))
                x = self.look(8350, *without)
                self.assertEqual((x["phase"], x["warnings"]), ("rising", [text.format(words)]), (ground, without))
        self.fly(lambda t: 300)                                                  # it has not left the ground
        self.flight.change(range(0, LAST + 1, 10), lon_e7=0)
        self.assertEqual(self.look(8350)["warnings"], ["Slow climb: 0.0 m/s, planned 5. It has not left the ground."])

    def test_it_came_down_a_hill_before_the_launch(self):
        """By car, within ten minutes. What was before the release is no climb."""
        self.flight.change(range(-600, -300, 10), alt_cm=80_000)
        for t in range(50, 600, 50):
            self.assertEqual(self.look(t)["warnings"], [], t)

    def test_the_first_height_is_not_always_the_ground(self):
        self.fly(lambda t: min(300 + 5 * t, 15000))
        self.heard((3000, LAST), sent=range(3030, LAST, 300))
        self.assertEqual(self.look(4000)["warnings"], [
            "Slow climb: 0.0 m/s, planned 5. It hardly rises any more at 15.0 km. It will drift further."])

    def test_no_slow_climb_if_the_first_part_was_not_heard(self):
        self.heard((-600, 0), (310, LAST), sent=[-250, 350])
        for t in range(320, 1000, 40):
            self.assertEqual(self.look(t)["warnings"], [], t)
        self.flight.sent = dict.fromkeys((t for t in range(-550, LAST, 300) if t != 50), 40)                 # and by satellite alone
        for t in 400, 700, 1000:
            self.assertEqual(self.look(t, "radio")["warnings"], [], t)

    def test_a_silence_does_not_end_a_warning(self):
        """It hangs at 20 km, and for 15 minutes nothing comes. When it is heard again, both warnings are still there."""
        self.climb(5, 20000)
        self.pin(100)
        both = [LATE.format("T+1:39:00"),
                "Slow climb: 0.0 m/s, planned 5. It hardly rises any more at 20.0 km. It will drift further."]
        self.heard((-600, 6500), (7400, LAST), sent=[])
        for t in 6490, 7390, 7410, 7500, 7640, 7700:
            self.assertEqual(self.look(t)["warnings"][:2], both, t)
        self.heard((-600, 0), sent=[*range(50, 5800, 300), 7600])                # it sends every 30 minutes after a hundred messages
        self.assertEqual(self.look(7700, "radio")["warnings"], both)

    def test_a_long_silence_says_nothing_of_the_climb(self):
        """It burst at 10 km, and nobody heard it. The first height after 45 minutes is a little higher than the last one before."""
        self.fly(lambda t: min(300 + 5 * t, max(10000 - 8 * (t - 1940), 2500 - 4.5 * (t - 2877.5)), 10000))
        self.heard((-600, 200), (2900, LAST), sent=[])
        for t in range(2905, 3000, 10):
            self.assertEqual(self.look(t)["warnings"], [], t)
        self.assertEqual(self.look(3000)["phase"], "falling")

    def test_the_timer_was_due_and_it_does_not_fall(self):
        self.climb(5, 20000)
        self.pin(100)
        slow = "Slow climb: 0.0 m/s, planned 5. It hardly rises any more at 20.0 km. It will drift further."
        self.assertEqual(self.look(5000)["warnings"], [slow + " The timer cuts at T+1:39:00."])
        self.assertEqual(self.look(6050)["warnings"], [slow])
        self.assertEqual(self.look(6200)["warnings"],
                         [LATE.format("T+1:39:00"), slow])
        whole = self.flight.stations[0].heard, self.flight.sent
        self.flight.stations[0].heard = {t for t in whole[0] if t < 6000}
        self.flight.sent = {t: s for t, s in whole[1].items() if t < 6000}
        self.assertEqual(self.look(6200)["warnings"], [slow])                    # nobody knows what it did since then
        self.flight.stations[0].heard, self.flight.sent = whole

    def test_a_timer_that_nobody_started(self):
        self.climb(5, 20000)
        checks = self.flight.entries[2:2]
        for given in ({"value": "no"}, {"at": 200, "place": 3}):                 # the pin is in, or it was pulled after the release
            with self.subTest(given):
                self.pin(100, **given)
                self.assertEqual([w[:10] for w in self.look(6200)["warnings"]], ["Slow climb"])
                self.assertNotIn("timer", self.look(5000)["warnings"][0])
            self.flight.entries = [e for e in self.flight.entries if e[1] != "check"] + checks

    def test_drift_past_the_limit(self):
        for t in range(0, LAST, 10):
            self.flight.change([t], lon_e7=t * 7000)                             # five times as fast: 0.0007 degrees or 78 m/s
        self.assertEqual(self.look(5000)["warnings"], [])
        # (6378.1 + 27.8) km * sin(5490 * 0.0007 degrees). T-0 is in January
        self.assertEqual(self.look(5500)["warnings"], ["It has drifted 429 km, past our limit of 400 km."])
        with mock.patch.object(live.countdown, "OTHER_KM", 500):
            self.assertEqual(self.look(5500)["warnings"], [])

    def test_the_drift_counts_from_the_launch(self):
        """The wind blows at 60 m/s. The first position can come from the air, but the station stands at the launch site."""
        for t in simulate_flight.TIMES:
            self.flight.change([t], lon_e7=round(max(t, 0) * 60 / 111320 * 1e7))
        for first in -600, 1500, 3000:
            self.heard((first, LAST), sent=range(max(30, first), LAST, 300))
            x = self.look(7700)
            self.assertAlmostEqual(x["drift_km"], 462, delta=1.5)
            self.assertEqual(x["warnings"][-1], "It has drifted 461 km, past our limit of 400 km.")

    def test_the_limit_is_nearer_in_the_season_of_the_storms(self):
        """200 km from May to September, else 400 km. At 7700 s it is 120 km away, so the wind is made three times as strong."""
        for t in simulate_flight.TIMES:
            self.flight.change([t], lon_e7=3 * 1400 * min(max(t, 0), LANDING))
        real = live.time.localtime
        for month, limit in (4, 400), (5, 200), (9, 200), (10, 400):
            day = time.struct_time((2027, month, 15, 12, 0, 0, 0, 0, 0))         # that of the launch counts
            with mock.patch.object(live, "time", mock.Mock(wraps=live.time, localtime=lambda s: day if s < T0 + 60 else real(s))):
                for t, far in (5500, 258), (7700, 359):
                    said = [w for w in self.look(t)["warnings"] if "drifted" in w]
                    self.assertEqual(said, [f"It has drifted {far} km, past our limit of 200 km."] * (limit == 200), (month, t))

    def test_the_clock_of_this_computer_is_behind(self):
        """Without a receive log only the newest message shows it. Its beacon is from 3030 s, and it was sent at 3050 s. If that did not
        count, a silence would show as no time at all, and T+ would be wrong."""
        for self.flight.route in "mail", "web":
            for behind, words, age in (0, None, 21), (70, None, 0), (90, "49 s", 0), (3600, "59 min", 0):
                self.flight.stations[0].clock = -behind
                files = self.files(3071)
                x = live.look(T0 + 3071 - behind, **{k: v for k, v in files.items() if k != "radio"})
                text = f"The clock of this computer is at least {words} behind. This page allows for that. Set it."
                self.assertEqual((x["warnings"], x["satellite_s"]), ([text] if words else [], age), behind)
                self.assertAlmostEqual(x["clock"]["s"], 3071, delta=30 if behind == 70 else 0.1)
                self.assertEqual(live.look(T0 + 3071 - behind, **files)["warnings"], [], behind)            # the receive log corrects it

    def test_silence_with_a_clock_that_is_behind(self):
        """By an hour, and the last message is that of 3030 s. While the program runs it does not forget that, so it notices the silence."""
        self.heard((-600, 0), sent=range(30, 3100, 300))
        self.flight.stations[0].clock, now = -3600, [0]
        files = self.files(3071)
        flight = dashboard.Flight({k: files[k] for k in ("inbox", "record")}, files["station"], lambda: T0 + now[0] - 3600, lambda: now[0])
        for now[0], text in (3071, None), (3900, None), (4400, "Nothing by radio or satellite for 22 minutes. "):
            x = flight.look()
            self.assertEqual((x["clock"]["s"], [w[:46] for w in x["warnings"][:-1]]), (now[0], [text] if text else []))
            self.assertIn("59 min behind", x["warnings"][-1])

    def test_the_clock_of_this_computer_is_ahead(self):
        """It dates what comes over the web, so each message seems to need that long. The newest one was sent at 3050 s and came 20 s later.
        All ages would be too great by that, and the crew would be sent to the landing place too early."""
        def say(at, files):
            x = live.look(T0 + at, **files)
            return x["warnings"], x["clock"]["s"], x["satellite_s"]
        self.flight.route = "web"
        for ahead, words in (270, None), (290, "5 min"), (3600, "60 min"):
            self.flight.stations[0].clock = ahead                                # the release is dated by it too, so T+ is right
            files = self.files(3071)
            two = {k: v for k, v in files.items() if k != "radio"}
            text = f"Each of the last satellite messages came {words} or more after it was sent. So the clock of this computer seems to " \
                   "be ahead by that much. This page allows for that. Set it."
            self.assertEqual(say(3071 + ahead, two), ([text], 3071, 1) if words else ([], 3071, 291), ahead)
            self.assertEqual(say(3071 + ahead, files), ([], 3071, 19.75), ahead)                             # the receive log corrects it
            self.assertEqual(say(3072, two)[::2], ([], 22), ahead)               # somebody has set it
        self.flight.route = "mail"                                               # the mail server's clock is right, so nothing shows it
        warned, _, old = say(3071 + 3600, {k: v for k, v in self.files(3071).items() if k != "radio"})
        self.assertEqual((warned[0][:47], old), ("Nothing by radio or satellite for 51 minutes. E", 3621))

    def test_a_satellite_service_that_is_late(self):
        """Its first three messages come over the web 420, 380 and 520 s after they were sent, and the fourth after 240 s. One or two of
        them can be late. Three seem to show that our clock is ahead, by 380 s at most. The fourth shows that it is not."""
        self.flight.route, self.flight.sent = "web", {30: 840, 330: 760, 630: 1040, 1230: 480}     # it is sent after half of that
        self.assertEqual(self.look(1180, "radio")["warnings"], [])
        x = self.look(1690, "radio")
        self.assertEqual([w[:62] for w in x["warnings"]], ["Each of the last satellite messages came 6 min or more after i"])
        self.assertEqual(self.look(1720, "radio", behind=x["behind"])["warnings"], [])

    def test_the_most_urgent_comes_first(self):
        """The card has failed, nobody typed the release, the battery is almost empty, and it falls like a stone: people come first, then
        the payload, then the record."""
        self.parachute(21)
        self.flight.change(range(5000, LAST, 10), valid=simulate_flight.ALL & ~live.beacon.CARD)
        for t in range(5000, LAST, 10):
            self.flight.change([t], battery_mv=max(0, 12_000 - 5 * (t - 5000)))
        self.flight.entries = [e for e in self.flight.entries if e[1] != "release"]
        self.assertEqual([w[:17] for w in self.look(6100)["warnings"]],
                         ["IT FALLS TOO FAST", "The battery is ru", "It flies, but the", "The memory card t"])
        self.setUp()
        self.pin(99)
        self.flight.stations[0].clock = -3600                                    # and here: the timer, the drift, the climb, the clock
        self.climb(0.3)
        for t in range(0, LAST, 10):
            self.flight.change([t], lon_e7=t * 7000)
        x = live.look(T0 + 6200 - 3600, None, self.files(6200)["inbox"], self.files(6200)["record"], self.files(6200)["station"])
        self.assertEqual([w[:17] for w in x["warnings"]],
                         ["The cut-down time", "It has drifted 46", "Slow climb: 0.3 m", "The clock of this"])

    def test_the_clock_is_set_right_in_the_flight(self):
        """At 3200 s, after it was wrong by an hour or by 10 minutes. T+, the ages and the time of the timer stay right, whether beacons by
        radio showed that, or come only later, or never. The timer is due at 3540 s, and it does not cut."""
        self.pin(60)
        right = (3201, 151, None), (3400, 50, None), (4000, 50, "The cut-down timer was due at T+0:59:00")
        station, slow, fast, now = self.flight.stations[0], "The clock of this", "Each of the last", [0]
        whole = station.rows, station.heard
        for wrong, self.flight.route, before in ((3600, "web", fast), (600, "web", fast), (3600, "mail", "Nothing by radio"),
                                                 (600, "mail", None), (-3600, "web", slow), (-600, "mail", slow)):
            for radio in "always", "later", "never":
                station.clock = wrong
                station.rows, station.heard = whole if radio == "always" else ([(3300, "start", b"")], {t for t in whole[1] if t > 3300})
                flight = dashboard.Flight({}, station.place, lambda: T0 + now[0] + wrong * (now[0] < 3200), lambda: now[0])
                for now[0], age, told in ((3199, None, before if radio != "always" else None), *right):
                    files = self.files(now[0])
                    self.set_clock(files, 3200, -wrong)
                    flight.files = {k: files[k] for k in ("radio", "inbox", "record") if k != "radio" or radio != "never"}
                    x, case = flight.look(), (wrong, self.flight.route, radio, now[0])
                    self.assertAlmostEqual(x["clock"]["s"], now[0], delta=0.1, msg=case)
                    self.assertAlmostEqual(x["satellite_s"], age or x["satellite_s"], delta=1.5, msg=case)
                    self.assertEqual([w[:len(told or "")] for w in x["warnings"]], [told] if told else [], case)

    def test_the_clock_of_a_payload_without_gps(self):
        """From 2970 s on it repeats its last position with its date, and after 30 seconds it sends none. That does not move T+."""
        old = self.flight.beacon(2960)
        self.flight.change((2970, 2980, 2990), time=old.time, lat_e7=old.lat_e7, lon_e7=old.lon_e7, alt_cm=old.alt_cm)
        self.flight.change(range(3000, LAST, 10), valid=simulate_flight.ALL & ~live.beacon.FIX, time=0, lat_e7=0, lon_e7=0, alt_cm=0)
        for t in 2985, 2995, 3200, 3900:
            for clock in 0, 3600:
                self.flight.stations[0].clock = clock
                self.assertAlmostEqual(live.look(T0 + t + clock, **self.files(t))["clock"]["s"], t, delta=1.5, msg=(t, clock))

    def test_the_clock_is_set_back_and_only_one_beacon_comes_after_that(self):
        """One strange time does not correct the clock yet, but the crew is told. Nothing comes after the beacon of 3000 s."""
        self.heard((-600, 3000))
        files = self.files(3300)
        self.set_clock(files, 3000, -3600)
        x = live.look(T0 + 3300 - 3600, files["radio"], None, files["record"], files["station"])
        self.assertEqual(x["warnings"], [
            "The clock of this computer is at least 55 min behind. Set it, or this page does not notice a silence."])
        self.assertAlmostEqual(x["clock"]["s"], 3000, delta=2)

    def test_silence_of_both_links(self):
        self.flight.stations[0].heard = {t for t in self.flight.stations[0].heard if t < 1000}
        self.assertEqual(self.look(2200)["warnings"], [])                        # the messages go on
        self.flight.sent = {t: s for t, s in self.flight.sent.items() if t < 1000}
        self.assertEqual(self.look(1800)["warnings"], [])
        self.assertEqual(self.look(2200)["cautions"], [])                        # the warning says it all
        self.assertEqual(self.look(2200)["warnings"],                            # the last message came at 970 s
                         [SILENT.format(20)])

    def test_nothing_ever_comes(self):
        """The release is typed, and neither link has brought a single beacon."""
        self.flight.stations[0].heard, self.flight.sent = set(), {}
        for without in [], ["inbox"], ["radio", "inbox"]:
            self.assertEqual((self.look(170, *without)["cautions"], self.look(170, *without)["warnings"]), ([], []))
            self.assertEqual([self.look(t, *without)["warnings"] for t in (890, 950)], [[], [SILENT.format(16)]])
        self.assertEqual(self.look(300)["cautions"], [
            "Nothing by radio for 5 min. Does the receiver run, and does the antenna point at the payload?"])

    def test_silence_of_one_link(self):
        self.flight.stations[0].heard = {t for t in self.flight.stations[0].heard if t < 3000}
        radio = "Nothing by radio for {} min. Does the receiver run, and does the antenna point at the payload?"
        for t, text in (3160, []), (3180, [radio.format(3)]), (4000, [radio.format(17)]):                # the last one is from 2990 s
            self.assertEqual((self.look(t)["cautions"], self.look(t)["warnings"]), (text, []))
        whole = self.flight.stations[0].heard
        self.flight.stations[0].heard = set(range(0, 400, 10))
        self.assertEqual(self.look(600)["cautions"], [radio.format(3)])          # low, but it rises
        self.flight.stations[0].heard = whole
        self.assertEqual(self.look(4000, "radio")["cautions"], [])                                       # there is no receive log
        self.flight.stations[0].rows += [(3100, "stop", b"")]
        self.assertEqual(self.look(4000)["cautions"], [])                        # it is off, and the page says "Start the receiver"
        self.flight = Flight()
        self.flight.sent = {t: s for t, s in self.flight.sent.items() if t < 1000}
        for t, text in (1840, []), (1880, ["No satellite message for 15 min."]):                         # the last one is from 950 s
            self.assertEqual((self.look(t)["cautions"], self.look(t)["warnings"]), (text, []))
        self.assertEqual(self.look(1900, "inbox")["cautions"], [])
        self.flight.stations[0].heard = {t for t in self.flight.stations[0].heard if t < 7600}           # low, so behind the horizon
        self.assertEqual(self.look(7770)["cautions"], ["No satellite message for 114 min."])
        self.flight = Flight()
        self.flight.stations[0].rows = self.flight.stations[0].rows[:1]          # at 8 km it should still be heard
        self.flight.stations[0].heard = {t for t in simulate_flight.TIMES if t < 6830}
        self.assertEqual(self.look(7020)["cautions"], [radio.format(3)])

    def test_an_outside_probe_inside_the_box(self):
        """Its wire broke, and it reads what is around the board. Above 20 km the sun can warm a good one."""
        for height, outside, text in ((8001, -990, ["The outside probe reads -10 °C at 8 km"]), (7999, -990, []), (12_000, -1000, []),
                                      (19_999, 600, ["The outside probe reads 6 °C at 20 km"]), (20_001, 600, [])):
            self.flight.change([1990], alt_cm=100 * height, outside_cc=outside)
            self.assertEqual([c.partition(",")[0] for c in self.look(1996)["cautions"]], text)
        like, warm = ["like the board"], ["too warm for the air there"]
        for outside, text in (-2499, like), (-2500, []), (-1501, like), (-1500, []), (-990, warm):
            self.flight.change([1990], alt_cm=1_200_000, board_cc=-2000, outside_cc=outside)
            self.assertEqual([re.split("[,.] ", c)[1] for c in self.look(1996)["cautions"]], text)
        for bit, n in (live.beacon.FIX, 0), (live.beacon.OUTSIDE, 0), (live.beacon.BOARD, 0), (live.beacon.CARD, 1):
            self.flight.change([1990], outside_cc=-2100, valid=simulate_flight.ALL & ~bit)
            self.assertEqual(len(self.look(1996)["cautions"]), n)

    def test_a_failed_parachute(self):
        """The red line needs heights and nothing else: no climb below 20 km, so no wind and no landing estimate, no plan, no release. And
        it stays until the box lies on the ground, at 6681 s."""
        self.assertEqual(self.parachute(21, plan=4.5), 6681)
        whole = self.flight.entries
        for first, entries, *without in (-600, whole), (4000, whole), (4000, []), (6000, []), (-600, whole, "radio"), (4000, [], "record"):
            self.flight.entries = entries
            self.heard((first, LAST), sent=range(max(first, 0) + 10, LAST, 60))
            for t in range(6200 if "radio" in without else 6100, 6680, 40):      # the first message from the fall comes at 6110 s
                red = [w for w in self.look(t, *without)["warnings"] if "FAST" in w]
                self.assertEqual(len(red), 1, (first, without, t))
            self.assertEqual(red, ["IT FALLS TOO FAST. The parachute does not hold it. Keep people away."])

    def test_a_fall_that_is_faster_than_planned(self):
        """Faster than 9 m/s is red. From 1.3 times the plan on it is told quietly: here 5.85 m/s."""
        for land, words in (5.6, None), (6.1, "6.1"), (8.5, "8.5"), (9.5, None):
            end = self.parachute(land, plan=4.5)
            x = self.look(end - 300)
            said = f"It falls faster than planned: it will hit the ground with about {words} m/s, not 4.5. Keep away from there."
            self.assertEqual((x["cautions"], len(x["warnings"])), ([said] if words else [], land > 9), land)
            self.assertNotRegex(x["landing"]["text"], "FAST|faster")             # once is enough

    def test_messages_that_come_rarely(self):
        """After 100 messages the payload sends only one every 30 minutes, to help the search."""
        self.flight.stations[0].heard = set()
        for many, alarm in (89, True), (90, False):
            self.flight.sent = dict.fromkeys([*range(100, 100 + 10 * (many - 1), 10), 1500], 40)
            self.assertEqual([w[:45] for w in self.look(3300)["warnings"]], ["Nothing by radio or satellite for 30 minutes."] * alarm)
        self.assertEqual(self.look(1500 + 2700)["warnings"], [])                 # it was sent at 1520 s
        self.assertEqual(len(self.look(1500 + 2800)["warnings"]), 1)

    def test_no_alarm_after_the_landing(self):
        """Somebody has found it and switched it off. The receiver is still on."""
        self.flight.stations[0].rows.pop()
        self.assertEqual((self.look(LAST + 2000)["phase"], self.look(LAST + 2000)["warnings"]), ("landed", []))

    def test_no_alarm_while_the_radio_is_off_on_purpose(self):
        self.flight = simulate_flight.demo()                                     # it is off from 7744 to 8676 s
        for t in 8660, 8670:
            self.assertEqual((self.look(t, "inbox")["warnings"], self.look(t, "inbox")["cautions"]), ([], []))
        self.flight.stations[0].rows = self.flight.stations[0].rows[:2]          # nobody starts it again
        self.flight.stations[0].heard = {t for t in self.flight.stations[0].heard if t < 7744}
        self.assertEqual(self.look(9000, "inbox")["warnings"], [])               # the page says "Start the receiver"
        self.flight.stations[0].rows = self.flight.stations[0].rows[:1]          # it ran all the time, and heard nothing
        self.assertEqual([w[:46] for w in self.look(9000, "inbox")["warnings"]], ["Nothing by radio or satellite for 21 minutes. "])

    def test_the_battery_runs_down(self):
        """From 12 V at 1000 s on it loses 0.12 V a minute. It stops below 6 V, which is 50 minutes later, at 4000 s."""
        def falls(from_, a_minute):
            self.flight.change(range(from_, LAST, 10), battery_mv=0)             # `change` gives all of them the same value
            for t in range(from_, LAST, 10):
                self.flight.change([t], battery_mv=round(max(0, 12_000 - a_minute * (t - from_) / 60)))
        falls(1000, 120)
        self.assertEqual(self.look(2190)["warnings"], [])
        text = "The battery is running down. At this rate everything but the backup tracker stops in about {} minutes. " \
               "Write the landing estimate down now."
        for t, minutes in (2220, 30), (3000, 17), (3900, 2), (4500, 1):
            self.assertEqual(self.look(t)["warnings"], [text.format(minutes)], t)
        self.assertEqual(self.look(3000, "radio")["warnings"], [text.format(17)])                # by satellite alone, one in 5 minutes
        self.assertEqual(self.look(350, "radio")["warnings"], [])
        self.assertEqual(self.look(8000)["warnings"], [])                        # it has landed
        self.flight.change(range(1000, LAST, 10), battery_mv=11_000)
        self.assertEqual(self.look(3000)["warnings"], [])
        self.flight.change(range(2910, 3000, 10), battery_mv=6500)               # the modem sends
        self.assertEqual(self.look(3000)["warnings"], [])
        self.flight.change(range(2500, LAST, 10), valid=simulate_flight.ALL & ~live.beacon.BATTERY, battery_mv=0)
        self.assertEqual(self.look(3000)["warnings"], [])

    def test_no_position(self):
        self.flight.change(range(3000, 4000, 10), valid=simulate_flight.ALL & ~live.beacon.FIX, time=0, lat_e7=0, lon_e7=0, alt_cm=0)
        self.assertEqual(self.look(3295)["warnings"], [])                        # the last position is from 2990 s
        text = "No position for {} min, although it is heard. The map and the landing estimate are that old."
        for t, minutes in (3310, 5), (3990, 16):
            self.assertEqual(self.look(t)["warnings"], [text.format(minutes)])
        self.assertEqual(self.look(4100)["warnings"], [])
        self.assertEqual(self.look(3500, "radio")["warnings"], [text.format(10)])     # the messages of 2730 and 3330 s

    def test_never_a_position(self):
        """Its GPS receiver found nothing from the start."""
        self.flight.change(simulate_flight.TIMES, valid=simulate_flight.ALL & ~live.beacon.FIX, time=0, lat_e7=0, lon_e7=0, alt_cm=0)
        self.assertEqual(self.look(295)["warnings"], [])
        for t, minutes in (1000, 17), (6310, 105):
            x = self.look(t)
            self.assertEqual((x["phase"], x["warnings"], "landing" in x), ("rising", [
                f"No position for {minutes} min, although it is heard. So there is no map and no landing estimate."], False))

    def test_what_nobody_can_change_is_said_quietly(self):
        for t in range(2000, LAST + 1, 10):                                      # the logger starts again at 2000, 3000 and 4000 s
            self.flight.change([t], counter=(t % 1000 if t < 5000 else t - 4000) // 10)
        self.assertEqual(self.look(1950)["cautions"], [])
        self.assertEqual(self.look(2100)["cautions"], ["The payload's logger started again at T+0:33."])
        self.assertEqual(self.look(4100)["cautions"], ["The payload's logger started again 3 times, the last time at T+1:07."])
        self.flight = Flight()
        self.flight.change([2000, 2010], counter=0)                              # twice within 20 s, so the first number comes twice
        self.flight.change(range(2020, LAST + 1, 10), counter=1)
        self.assertEqual(self.look(2015)["cautions"], ["The payload's logger started again 2 times, the last time at T+0:34."])
        parts = {"the outside temperature": live.beacon.OUTSIDE, "the board temperature": live.beacon.BOARD,
                 "the battery voltage": live.beacon.BATTERY, "the clock experiment": live.beacon.FPGA}
        for name, bit in parts.items():
            self.flight = Flight()
            self.flight.change(range(3000, 4000, 10), valid=simulate_flight.ALL & ~bit)
            self.assertEqual([self.look(t)["cautions"] for t in (3290, 4100)], [[], []])
            for without in [], ["radio"]:
                self.assertEqual(self.look(3700, *without)["cautions"], [f"Its beacons come without {name}."])
        self.flight = Flight()
        self.flight.change(sorted(simulate_flight.TIMES), valid=live.beacon.FIX | live.beacon.CARD)
        self.assertEqual(self.look(1000)["cautions"], [f"Its beacons come without {' and '.join(parts)}."])
        self.assertEqual([self.look(t)["cautions"] for t in (-300, 8, 8000)], [[], [], []])        # at 8 s there is only one beacon
        self.flight = Flight()
        for t in range(-300, LAST + 1, 10):                                      # it was switched on again before the release
            self.flight.change([t], counter=t // 10 + 30)
        self.assertEqual(self.look(3000)["cautions"], [])

    def test_the_card_takes_no_data(self):
        text = "The memory card takes no data. What we hear is the only record."
        self.flight.change([*range(-600, -200, 10), *range(1000, LAST, 10)], valid=simulate_flight.ALL & ~live.score.beacon.CARD)
        for t, warnings in (-300, [text]), (900, []), (1100, [text]), (8000, []):        # after the landing it is late for that
            self.assertEqual(self.look(t)["warnings"], warnings, t)


class LandingEstimate(Case):
    def setUp(self):
        super().setUp()
        self.flight = simulate_flight.demo()
        end = self.flight.beacon(self.flight.last // 10 * 10)
        self.end, self.at = (end.lat_e7 / 1e7, end.lon_e7 / 1e7), self.flight.last - 900

    def far(self, x):
        """Kilometres from the estimate to the place where it really lands."""
        return math.hypot(*(a - b for a, b in zip(x["landing"]["place"], self.end))) * EARTH * math.pi / 180e3

    def test_it_comes_closer(self):
        for t, km, seconds in ((4200, 10, 300), (6530, 8, 300), (7700, 4, 60), (9000, 1, 20), (9500, 0.3, 5)):
            x = self.look(t)
            self.assertLess(self.far(x), km, t)
            self.assertLess(abs(x["landing"]["in_s"] - (self.at - t)), seconds, t)
            self.assertAlmostEqual(x["landing"]["away_km"], 120, delta=8)
            self.assertEqual((x["landing"]["point"], x["warnings"]), ("E", []))
            late = " That is the circle. All of them were on the ground 10 minutes after the estimated time."
            self.assertTrue(x["landing"]["text"].endswith(late if t > 6530 else " That is the circle."), t)
        self.assertTrue(self.look(6600)["landing"]["text"].endswith(late.replace("10", "20")))       # its speed is not measured yet
        self.assertEqual(x["landing"]["km"], 1.9)                                # nine in ten, from 2 km up
        self.assertEqual(x["landing"]["text"], "At least half of 61 real flights on 46 days landed within 0.8 km of such an estimate, nine "
                                               "in ten within 1.9 km." + late)
        self.assertLess(self.far(self.look(9000, "radio")), 2)                   # from the messages alone

    def test_no_circle_for_a_flight_unlike_the_real_ones(self):
        """Its parachute does not hold it. The place is still an estimate, but nobody knows how good it is."""
        self.flight = simulate_flight.Flight()
        self.parachute(land=14)
        x = self.look(6300)
        self.assertEqual((x["phase"], x["landing"]["km"]), ("falling", None))
        self.assertTrue(x["landing"]["text"].endswith("so nobody knows how far off it can be."), x["landing"]["text"])
        self.assertNotIn("aim about", x["crew_map"])

    def test_the_circle_on_the_map_of_the_crew(self):
        x = self.look(9000)
        cross = re.search(r'class="aim" d="M([\d.]+) ', x["crew_map"])
        circle = re.search(r'class="aim about" cx="([\d.]+)" cy="[\d.]+" r="([\d.]+)"', x["crew_map"])
        ring = min(float(r) for r in re.findall(r'class="ring".*? r="([\d.]+)"', x["crew_map"]))
        step = math.gcd(*(int(k) for k in re.findall(r">(\d+) km<", x["crew_map"])))
        self.assertAlmostEqual(float(cross[1]) + 9, float(circle[1]), 1)
        self.assertAlmostEqual(float(circle[2]) / 3.9, ring / step, delta=0.05)  # pixels per kilometre
        self.assertNotIn("aim", x["map"])
        for t in 7000, 7750, 9000, 9500:                                         # its name lies outside a small circle
            svg = self.look(t)["crew_map"]
            y, r = map(float, re.search(r'class="aim about" cx="[\d.]+" cy="([\d.]+)" r="([\d.]+)"', svg).groups())
            name = float(re.search(r'y="([\d.]+)"[^>]*>should land here', svg)[1])
            self.assertTrue(r < 50 and (name - 20 > y + r or name + 6 < y - r), t)

    def test_why_there_is_none(self):
        self.assertNotIn("landing", self.look(-300))
        for t in 8, 100:                              # at 8 s it is as low as the launch site, but it has not landed
            self.assertEqual(self.look(t)["landing"], {"why": "It has not risen by 500 m yet, or nobody heard it rise."})
        self.assertEqual(self.look(3000)["landing"], {"why": "It is still rising at 14.7 km, and the wind above it is not measured yet."})
        self.assertEqual(self.look(6000, "record")["landing"], {"why": "It is still rising, and its plan is not known."})
        x = self.look(9900)                           # it lies there for five minutes, and that is its newest position
        self.assertEqual((x["phase"], x["landing"]["place"], x["landing"]["km"]), ("falling", list(self.end), None))
        self.assertEqual(x["landing"]["text"], "That is its newest position. It is as low there as the launch site, so it has landed, or "
                                               "it will soon.")
        self.assertEqual((self.look(self.flight.last)["phase"], "landing" in self.look(self.flight.last)), ("landed", False))

    def test_the_ground_there_is_lower(self):
        """The launch site lies at 300 m, and it lands at 100 m. Below 300 m the newest position is the best estimate."""
        for t, b in list(self.flight.beacons[0].items()):
            if t > self.at - 1000 and b.alt_cm < 130_000:
                self.flight.change([t], alt_cm=round(10_000 + (b.alt_cm - 30_000) * 1.2))
        low = next(t for t in range(self.at // 10 * 10 - 300, self.at, 10) if self.flight.beacon(t).alt_cm < 30_000)
        self.flight.stations[0].heard = {t for t in self.flight.stations[0].heard if t < self.at - 400}
        self.flight.sent = {t: s for t, s in self.flight.sent.items() if t < self.at - 300} | {low + 10: 40}
        for t in low + 60, self.at + 1000:
            x = self.look(t)
            self.assertEqual((x["landing"]["place"][1], x["landing"]["km"]), (self.flight.beacon(low + 10).lon_e7 / 1e7, None))
            self.assertLess(self.far(x), 0.5)

    def test_without_a_record_the_fall_is_enough(self):
        self.assertLess(self.far(self.look(9000, "record")), 1)

    def test_the_launch_site_counts_and_not_the_plan(self):
        self.flight.entries[0][2]["ground_m"] = 2000
        self.assertLess(self.far(self.look(9500)), 0.3)

    def test_heard_only_from_the_air(self):
        """The height of the ground then comes from the plan."""
        self.flight.stations[0].heard = {t for t in self.flight.stations[0].heard if t > 1000}
        self.flight.sent = {t: s for t, s in self.flight.sent.items() if t > 1000}
        x = self.look(7700)
        self.assertLess(self.far(x), 15)
        self.assertIsNone(x["landing"]["km"])                                    # no real flight was heard so little
        self.assertIn("The wind between 0.3 and 5.1 km is a guess", x["landing"]["text"])
        self.assertNotIn("about", x["crew_map"])
        self.assertNotIn("lands_s", x)                                           # and no time for the camera either
        self.assertEqual(self.look(9000)["landing"], {"why": "The wind is not known in most of the heights below it, because that part "
                                                             "of the climb was not heard, or came before a long stop."})
        self.heard((1000, 9000), sent=range(1030, 9000, 300))                    # and then it is silent: when it lands is known, not where
        for t, text in (400, " That can be 10 minutes too early, so wait."), (
                700, " This page cannot tell where. Go to its newest position, or to that of the backup tracker."):
            said, = self.look(self.at + t)["warnings"]
            at = re.search(r" By the speed of its fall it landed at (\d\d:\d\d)\.", said)
            self.assertIn(at[1], [live.hour(T0 + self.at + s) for s in (-60, 0, 60)])
            self.assertTrue(said.endswith(at[0] + text), said)

    def test_nobody_knows_how_high_the_ground_is(self):
        """The launch was not heard, and there is no record. It is silent since it was at 4 km. Then the time comes from the height above
        the sea, so it can be a little too late. It is not the time of the newest beacon."""
        self.heard((1000, self.at - 900), sent=range(1030, self.at - 900, 300))
        said, = self.look(self.at + 700, "record")["warnings"]
        at = re.search(r" By the speed of its fall it landed at (\d\d:\d\d)\.", said)[1]
        self.assertIn(at, [live.hour(T0 + self.at + s) for s in (0, 60, 120)])

    def test_a_gps_that_repeats_its_last_position(self):
        """For half a minute in the fall, with the date of that position. The page takes it for one position, not for three."""
        old = self.flight.beacon(8990)
        before = self.look(8995)["landing"]
        self.flight.change((9000, 9010, 9020), time=old.time, lat_e7=old.lat_e7, lon_e7=old.lon_e7, alt_cm=old.alt_cm)
        x = self.look(9025)
        self.assertEqual((x["place_s"], x["height_s"], x["landing"]["place"]), (33.75, 33.75, before["place"]))
        self.assertAlmostEqual(x["landing"]["in_s"], before["in_s"] - 30, delta=1)

    def test_it_falls_too_fast(self):
        self.flight = Flight()                                                   # at 10 m/s to the ground
        self.assertEqual(self.look(7300)["warnings"], [])
        self.assertEqual(self.look(7700)["warnings"], ["IT FALLS TOO FAST. The parachute does not hold it. Keep people away."])

    def test_the_camera_gets_only_the_time(self):
        for t in (6000, 7000, 9000, 9600):
            x = self.look(t)
            seen = live.public(x)
            self.assertFalse({"landing", "crew_map"} & set(seen))
            self.assertNotIn("should land here", json.dumps(seen))
            self.assertEqual("lands_s" in seen, t in (7000, 9000), t)            # not in the climb, and not in the last minute
        self.assertAlmostEqual(live.public(self.look(9000))["lands_s"], self.at - 9000, delta=20)

    def test_silence_after_the_landing(self):
        """It lies behind the horizon. That is no failure, and the crew has to go there."""
        self.flight.stations[0].heard = {t for t in self.flight.stations[0].heard if t < self.at - 1200}      # it lands at self.at
        self.flight.sent = {t: s for t, s in self.flight.sent.items() if t + s < self.at - 1200}
        self.assertEqual(self.look(self.at - 200)["warnings"], [SILENT.format(19)])
        for t, text in (400, "29 minutes. By the estimate it landed at {}. That can be 10 minutes too early, so wait."), (
                700, "34 minutes. By the estimate it landed at {}. Go to the estimated place."):
            x = self.look(self.at + t)
            self.assertEqual(x["warnings"], ["Nothing by radio or satellite for " + text.format(x["landing"]["at"])])

    def test_so_long_after_the_estimate_every_real_flight_had_landed(self):
        with open(HERE.parent / "analysis" / "predict_check.csv", encoding="utf-8") as table:
            rows = [r for r in csv.DictReader(table) if r["half"] != "invented"]
        for sure, moments, flights in zip(live.SURE, ("down", "burst"), (61, 63)):
            some = [r for r in rows if r["moment"].startswith(moments)]
            late = max(float(r["minutes_late"]) for r in some)
            self.assertEqual(len({r["flight"] for r in some}), flights)
            self.assertTrue(late < sure / 60 < 1.5 * late, (moments, late))

    def test_silence_since_the_burst(self):
        """Nobody knows how fast it falls. So the time can be wrong by more, and the crew has to wait longer."""
        s = self.flight.stations[0]
        s.rows, s.heard = s.rows[:1], {t for t in s.heard if t < 6600}
        self.flight.sent = {t: s for t, s in self.flight.sent.items() if t + s < 6600}
        left = self.look(8000)["landing"]["in_s"]
        for t, text in (1100, ". That can be 20 minutes too early, so wait."), (1300, ". Go to the estimated place."):
            x = self.look(8000 + left + t)
            self.assertEqual([w.split(". ", 1)[1] for w in x["warnings"]], [f"By the estimate it landed at {x['landing']['at']}" + text])

    def test_silence_since_the_climb(self):
        """It can have burst early, or it can float for hours. So nobody is sent to the place that the plan leads to."""
        s = self.flight.stations[0]
        s.rows, s.heard = s.rows[:1], {t for t in s.heard if t < 5000}
        self.flight.sent = {t: s for t, s in self.flight.sent.items() if t < 5000}
        silent = "Nothing by radio or satellite for {} minutes. "
        self.assertEqual(self.look(6000)["warnings"], [SILENT.format(17)])
        for t in 200, 5000:
            x = self.look(self.at + t)
            self.assertEqual(x["warnings"][-1], silent.format(round((self.at + t - 4990) / 60)) + f"By the plan it landed at "
                             f"{x['landing']['at']}, but nobody heard it fall. Only the backup tracker can tell where it is.")


class RadioOffWindow(Case):
    """It is planned from 6300 to 7260 s. The payload bursts at 5990 s, falls below 25 km at 6110 s and lands at 8062 s."""
    LOW = " if it has fallen below 25 km."
    STOP = "Stop its program for 16 min, so that its log shows it."
    TOO_LATE = "Too late", "It can land before the window would be over. Leave the receiver on."
    BEGUN = "Not yet", "It has just begun to fall. Leave the receiver on until its speed is measured."
    TOO_FAST = "Not now", "It falls too fast. Leave the receiver on."
    ELSE = " The countdown goes only by the declared time, so follow this page."

    def setUp(self):
        super().setUp()
        self.assertEqual(self.parachute(), 8062)

    def says(self, t, value, note, urgent=False, *without):
        got = self.look(t, *without)["receiver"]
        self.assertEqual([got[0], got[1].removesuffix(self.ELSE), got[2]], [value, note, urgent], t)

    def rows(self, *rows):
        """What the receiver's log says of its starts and stops. It hears nothing while it is off."""
        s, on = self.flight.stations[0], True
        s.rows, s.heard = [(-700, "start", b""), *((t, kind, b"") for t, kind in rows)], set()
        for a, b in zip(s.rows, s.rows[1:] + [(1e9, "", b"")]):
            s.heard |= {t for t in simulate_flight.TIMES if a[1] != "stop" and a[0] <= t < b[0]}

    def test_as_planned(self):
        self.says(-300, "T+1:45:00", "Stop the receiver then for 16 min," + self.LOW)
        for t, wait, urgent in (3000, "55 min", False), (6170, "2 min", False), (6190, "110 s", True), (6250, "50 s", True):
            self.says(t, f"In {wait}", "Stop the receiver at T+1:45:00 for 16 min," + self.LOW, urgent)
        self.says(6330, "16 min left", "The receiver stays off until T+2:01:00.")
        self.says(7200, "60 s left", "The receiver stays off until T+2:01:00.")
        for t in 7270, 8000:
            self.says(t, "Over", "The receiver stays on to the end.")

    def test_the_countdown_says_something_else(self):
        """It wants the receiver off from 6300 to 7260 s, whatever happens. So the crew is told where this page does not agree."""
        for rows, times in ([], {3000: False, 6290: False, 6310: False, 6930: False, 7000: True, 7250: True, 7270: False}), (
                [(6250, "stop")], {6260: True, 6310: False}), ([(6170, "stop")], {6175: False}), (
                [(6290, "stop"), (7215, "start")], {7230: True}), ([(6320, "stop")], {7250: False, 7270: False, 7290: False}):
            self.rows(*rows)
            for t, differs in times.items():
                self.assertEqual(self.look(t)["receiver"][1].endswith(self.ELSE), differs, (rows, t))
        for name in "radio", "record":
            self.assertFalse(self.look(6310, name)["receiver"][1].endswith(self.ELSE), name)

    def test_the_crew_forgets_it(self):
        self.rows()
        for t in 6310, 6950:
            self.says(t, "Stop the receiver", self.STOP, True)
        for t in 7000, 8050:                          # it needs 16 minutes, and two more before the landing
            self.says(t, *self.TOO_LATE)
        self.flight.sent[8330] = 40                   # its second message from the ground tells
        self.says(8380, "Not flown", "It has landed. The receiver stays on.")
        self.rows((6320, "stop"))
        self.says(7270, "10 s left", "The receiver stays off until T+2:01:20.")          # as long as planned, from the real stop
        self.says(7290, "Start the receiver", "The window is over.", True)
        self.says(8380, "Start the receiver", "It has landed.", True)

    def test_a_late_burst_moves_it(self):
        self.parachute(late=600)
        self.rows()
        self.says(6290, "In 10 s", "Stop the receiver at T+1:45:00 for 16 min," + self.LOW)         # not urgent: it still rises
        low = next(t for t in range(6600, LAST, 10) if self.flight.beacon(t).alt_cm <= 2_500_000)
        for t in 6400, 6650, low - 2:
            self.says(t, "Not yet", "It has to fall below 25 km first. Leave the receiver on.")
        self.assertEqual(low, 6760)
        self.says(6768, *self.BEGUN)                  # three minutes after the burst at 6590 s
        self.says(6772, "Stop the receiver", self.STOP, True)
        self.flight.sent = {t: s for t, s in self.flight.sent.items() if t < 5400}                  # it is no time to speak of that yet
        self.says(6650, "Not yet", "It has to fall below 25 km first. Leave the receiver on.")

    def test_its_speed_is_not_measured_yet(self):
        """Nothing comes by radio after the burst, and one message from below 25 km. The next one tells how fast it falls."""
        self.heard((-600, 6005), sent=[*range(30, 6000, 300), 6330, 6630])
        self.says(6390, *self.BEGUN)
        self.says(6680, "Stop the receiver", self.STOP, True)

    def test_it_sinks_before_it_is_cut_loose(self):
        """For 20 minutes, from 24.5 to 23.9 km. The three minutes count from the cut at 6600 s, not from its highest point."""
        path = countdown.fall(5, 23900, 7, 300)
        cut = next(s for s, z in path if z >= 23890)
        self.fly(lambda t: min(300 + 5 * t, 24500) if t < 5400 else 24500 - (t - 5400) / 2 if t < 6600 else
                 next((z for s, z in reversed(path) if s <= t - 6600 + cut), 300))
        self.rows()
        for t in 6630, 6690, 6740:
            self.says(t, *self.BEGUN)
        self.says(6800, "Stop the receiver", self.STOP, True)

    def test_nobody_typed_the_release_or_heard_the_launch(self):
        self.flight.entries = [e for e in self.flight.entries if e[1] != "release"]
        self.rows((6250, "stop"))
        self.flight.stations[0].heard = {t for t in self.flight.stations[0].heard if t > 1000}
        self.flight.sent = {t: s for t, s in self.flight.sent.items() if t > 1000}
        self.says(3000, "Not declared", "Leave the receiver on.")
        self.says(6310, "Start the receiver", "No window was declared in time.", True)

    def test_both_cut_downs_fail(self):
        self.fly(lambda t: min(300 + 5 * t, 20000))
        self.rows()
        self.says(6400, "Not yet", "It has to fall below 25 km first. Leave the receiver on.")
        self.rows((6300, "stop"))                     # by the clock alone
        self.says(6400, "Start the receiver", "It has not fallen below 25 km yet.", True)

    def test_an_early_burst_moves_it(self):
        """At 5090 s. It lands at 7063 s, before the planned end. So the crew is told three minutes after the burst, and not at the last
        moment, because the ground can be higher where it lands."""
        early = " It lands early, so do not wait until T+1:45:00."
        self.assertEqual(self.parachute(late=-900), 7063)
        self.rows()
        self.says(5050, "In 21 min", "Stop the receiver at T+1:45:00 for 16 min," + self.LOW)       # nobody can know yet
        for t in 5200, 5268:
            self.says(t, *self.BEGUN)
        for t in 5272, 5970:                          # it needs 16 minutes, and two more before the landing: 5983 s
            self.says(t, "Stop the receiver", self.STOP + early, True)
        self.says(6000, *self.TOO_LATE)
        self.rows((5300, "stop"))                     # in half a minute
        self.says(5400, "14 min left", "The receiver stays off until T+1:44:20.")
        self.says(6240, "20 s left", "The receiver stays off until T+1:44:20.")
        self.says(6265, "Start the receiver", "The window is over.", True)
        self.rows((5970, "stop"))                     # at the last moment
        self.says(6900, "30 s left", "The receiver stays off until T+1:55:30.")
        self.says(6935, "Start the receiver", "The window is over.", True)
        self.rows()                                   # at the declared time it would be on again 262 s before the landing, or only 229 s
        self.assertEqual([self.parachute(late=late) for late in (-490, -520)], [7522, 7489])
        self.says(6200, "Stop the receiver", self.STOP + early, True)
        self.parachute(late=-490)
        self.says(6200, "In 100 s", "Stop the receiver at T+1:45:00 for 16 min," + self.LOW, True)

    def test_it_falls_faster_than_planned(self):
        """Then the planned speed does not tell when it lands. It lands at 7697 s, not at 9214 s."""
        self.assertEqual([self.parachute(4.5), self.parachute(8.5, plan=4.5)], [9214, 7697])
        self.rows()
        for t in 6310, 6600:
            self.says(t, "Stop the receiver", self.STOP, True)
        self.says(6640, *self.TOO_LATE)
        for off, end in (6700, 7637), (6740, 7650):   # a minute before the landing, or later if 15 minutes need it
            self.rows((off, "stop"))
            value, note, _ = self.look(7560)["receiver"]
            self.assertEqual(value.split()[1:], ["s", "left"])
            self.assertAlmostEqual(int(value.split()[0]), end - 7560, delta=5)
        self.rows()                                   # at first sight already, so it does not speak of the declared time any more
        self.parachute(8, late=-600, plan=4.5)
        self.says(5405, "In 15 min", "Stop the receiver at T+1:45:00 for 16 min," + self.LOW)
        self.says(5425, "Not yet", "It has to fall below 25 km first. Leave the receiver on.")

    def test_a_plan_that_cannot_be_used(self):
        """Its landing speed is missing. Then it lands as slowly as one with a large parachute can, or as fast as is measured."""
        self.assertEqual(self.parachute(4.5), 9214)
        del self.flight.entries[0][2]["land_m_s"]
        self.rows()
        self.says(7600, "Stop the receiver", self.STOP, True)

    def test_the_parachute_fails(self):
        """It bursts at 6330 s, after the declared time, and falls like a stone. Then the receiver is the best way to find it, and no moment
        is right to switch it off, not even before the speed is known."""
        self.assertEqual(self.parachute(21, late=340, plan=4.5), 7031)
        self.rows()
        for t in range(6330, 7040, 20):
            x = self.look(t)
            self.assertEqual(bool([w for w in x["warnings"] if "TOO FAST" in w]), t >= 6360, t)
            self.assertIn(x["receiver"][0], ("Not yet", "Not now"), t)
        self.says(6700, *self.TOO_FAST)
        self.rows((6320, "stop"))
        for t, why in (6340, "It has not fallen below 25 km yet."), (6900, "It falls too fast."):
            self.says(t, "Start the receiver", why, True)

    def test_a_parachute_that_opens_late(self):
        """For 40 s the box falls without it, by 6.4 km. That speed does not tell when it lands."""
        whole = {t: self.flight.beacon(t).alt_cm / 100 for t in range(0, LAST + 1, 10)}
        there = next(t for t in whole if t > 5990 and whole[t] < 23_850)
        self.fly(lambda t: whole[t] if t <= 5990 else 30_250 - 4 * (t - 5990) ** 2 if t < 6030 else whole[min(t - 6030 + there, 8390)])
        self.rows()
        for t in 6015, 6025:                          # nobody can know that it will open
            self.says(t, *self.TOO_FAST)
            self.assertEqual(self.look(t)["warnings"], [
                "IT FALLS TOO FAST so far. If that goes on for another minute, the parachute does not hold it."])
        for t in 6055, 6075, 6095:
            self.says(t, f"In {(6300 - t) / 60:.0f} min", "Stop the receiver at T+1:45:00 for 16 min," + self.LOW)
            self.assertEqual(self.look(t)["warnings"], [])

    def test_the_launch_site_counts_and_not_the_plan(self):
        self.flight.entries[0][2]["ground_m"] = 2000
        self.rows()
        self.says(6950, "Stop the receiver", self.STOP, True)

    def test_a_window_is_met_when_that_is_sure(self):
        """The station is off since 6310 s. At 7230 s the newest height is from 7150 s, and nobody knows whether it has landed since."""
        self.rows((6310, "stop"))
        name = "Messages while the radio station was off"
        self.flight.sent = dict.fromkeys([*range(30, 7000, 300), 7150, 7330], 40)
        self.assertEqual([self.marks(self.look(t))[name][0] for t in (7230, 7380)], ["open", "met"])

    def test_a_window_that_nobody_can_be_sure_of(self):
        """Both links are lost before the burst. Then one message comes from 18.9 km and nothing else. So nobody knows when it fell below
        25 km, or whether it still flew when the 15 minutes were over."""
        self.rows((6310, "stop"))
        self.flight.stations[0].heard = {t for t in self.flight.stations[0].heard if t < 5700}
        self.flight.sent = dict.fromkeys([*range(30, 5700, 300), 6330], 40)
        for t in 7300, 7800, 8300:
            self.assertEqual(self.marks(self.look(t))["Messages while the radio station was off"], ("open", "not sure yet"), t)

    def test_a_record_that_is_damaged_before_the_release(self):
        """One digit of the plan has changed, so the seal in the next line is broken. The scorer does not count the window then."""
        def look(t):
            files = self.files(t)
            whole = files["record"].read_bytes()
            files["record"].write_bytes(whole.replace(b'"climb_m_s": 5', b'"climb_m_s": 4', 1))
            self.assertNotEqual(files["record"].read_bytes(), whole)
            return live.look(T0 + t, **files)
        broken = "The flight record is damaged before the release, so the window does not count."
        self.assertEqual(look(6200)["receiver"], ["Does not count", broken + " Leave the receiver on.", False])
        self.assertEqual(look(6310)["receiver"], ["Start the receiver", broken + self.ELSE, True])          # it is off since 6300 s
        self.assertEqual(self.marks(look(6310))["Messages while the radio station was off"], (None, ""))

    def test_a_height_that_is_old(self):
        """Nothing is heard after 6480 s, when it was at 16 km. The time since then counts, too."""
        self.heard((-600, 6480), sent=range(30, 6400, 120))
        self.says(6900, "Stop the receiver", self.STOP, True)
        self.says(7010, *self.TOO_LATE)

    def test_it_lands_before_the_window_is_over(self):
        self.rows((7100, "stop"))
        self.says(7110, "15 min left", "The receiver stays off until T+2:13:30.")                   # 8010 s: 15 minutes, 10 s and it lands
        self.rows((7200, "stop"))
        for t in 7210, 7600:
            self.says(t, "Start the receiver", "It can land before the window is over.", True)

    def test_the_only_link_stays_on(self):
        only = " The radio is the only link that is known to work, so leave the receiver on."
        self.rows()
        self.flight.sent = {t: s for t, s in self.flight.sent.items() if t < 5400}                  # the last one was sent at 5150 s
        self.says(6250, "In 50 s", "Stop the receiver at T+1:45:00 for 16 min," + self.LOW)         # there is no haste any more
        self.says(6310, "Not now", "No satellite message for 19 min." + only)
        self.assertEqual(self.look(6310)["cautions"], [])                        # once is enough
        self.flight.sent[2030] = 6295 - 2030                                     # one that was sent long ago comes late
        self.says(6310, "Not now", "No satellite message for 19 min." + only)
        self.flight.sent = {2030: 6295 - 2030}                                   # and alone it shows no link either
        self.assertEqual((self.look(6310)["receiver"][0], round(self.look(6310)["satellite_s"])), ("Not now", 2147))
        self.rows((6300, "stop"))
        self.says(6310, "Start the receiver", "No satellite message for 36 min.", True)
        self.flight.sent = {}
        self.says(6310, "Start the receiver", "No satellite message yet.", True)
        self.flight.sent = {t: 40 for t in range(30, 6300, 300)}                 # or it falls silent in the window
        self.says(6900, "6 min left", "The receiver stays off until T+2:01:00.")
        self.says(6980, "Start the receiver", "No satellite message for 15 min.", True)              # the last one was sent at 6050 s
        self.says(7150, "Start the receiver", "No satellite message for 18 min.", True)              # it does not take that back
        self.flight.sent[6200] = 40                                              # it falls silent when less than 2 minutes are missing
        self.says(7150, "110 s left", "The receiver stays off until T+2:01:00.")
        self.says(7215, "Start the receiver", "No satellite message for 17 min.", True)              # that was 15 minutes

    def test_a_page_that_is_not_told_of_a_satellite_log(self):
        """It cannot know whether that link works. So it never says "Stop the receiver"."""
        untold = "This page is not told of a satellite log."
        self.rows()
        self.says(-300, "T+1:45:00", f"Stop the receiver then for 16 min,{self.LOW} {untold}", False, "inbox")
        for t in 3000, 6290, 6310, 6900:
            self.says(t, "Not now", untold + " The radio is the only link that is known to work, so leave the receiver on.", False, "inbox")
        self.rows((6300, "stop"))
        self.says(6310, "Start the receiver", untold, True, "inbox")

    def test_a_stop_at_another_time(self):
        self.rows((1000, "stop"))
        self.says(1100, "Start the receiver", "The window begins at T+1:45:00.", True)
        self.rows((5000, "stop"), (6110, "start"))    # long enough, but too high
        self.says(6310, "Stop the receiver", self.STOP, True)
        self.rows((6250, "stop"))                     # a little early
        self.says(6260, "16 min left", "The receiver stays off until T+2:00:10.")
        self.says(6400, "14 min left", "The receiver stays off until T+2:00:10.")
        self.rows((6170, "stop"))
        self.says(6175, "Start the receiver", "The window begins at T+1:45:00.", True)              # 130 s too early
        self.rows((6000, "stop"))                     # and too high, but it stayed off
        self.says(6300, "Start the receiver", "It has not fallen below 25 km yet.", True)
        self.rows((6320, "stop"), (6330, "start"))    # to change a setting
        self.says(6340, "Stop the receiver", self.STOP, True)

    def test_off_since_before_it_was_low_enough(self):
        """Then the window counts from 25 km on. The messages of 6030 s (28,250 m) and 6330 s (18,860 m) put that at 6133.8 s, and our
        clock is 1.25 s ahead of theirs."""
        self.assertEqual([self.flight.beacon(t).alt_cm // 100 for t in (6030, 6330)], [28250, 18860])
        self.rows((6000, "stop"))
        self.says(6400, "12 min left", "The receiver stays off until T+1:58:15.")

    def test_what_the_page_is_not_told(self):
        self.says(6310, "No receive log", "This page cannot tell if the receiver is on.", False, "radio")
        self.says(5000, "Not declared", "Leave the receiver on.", False, "record")

    def test_a_window_that_does_not_count(self):
        """At 6310 s the receiver is off."""
        whole = self.flight.entries
        late = [whole[0], (30, "window", whole[1][2]), (60, "release", {})]                         # both were typed after the launch
        wrong = [[whole[0], (-7100, "window", {"start_s": a, "end_s": b}), *whole[2:]]
                 for a, b in ((1e300, 1e301), (7260, 6300), (-6300, 7260), (6300, 7199))]
        for self.flight.entries in (late, *wrong, [e for e in whole if e[1] != "window"], [e for e in whole if e[1] != "release"]):
            self.says(5000, "Not declared", "Leave the receiver on.")
            self.says(6310, "Start the receiver", "No window was declared in time.", True)
        self.assertEqual(self.look(5000)["warnings"], ["It flies, but the flight record has no release. Type it in the countdown now, "
                                                       "or the radio-off window does not count."])
        name = "Messages while the radio station was off"
        self.assertEqual([self.marks(self.look(t))[name] for t in (5000, 8300)], [("open", "not declared yet"), ("missed", "not declared")])
        self.flight.entries = [e for e in whole if e[1] != "window"]
        self.says(-300, "Not declared", "The countdown asks for it.")
        self.flight.entries.append((30, "window", whole[1][2]))                  # typed after the release
        self.says(5000, "Not declared", "Leave the receiver on.", False, "inbox")
        self.flight.entries = [*whole, (30, "window", {"start_s": 6600, "end_s": 7560})]            # a second one. The first counts
        self.says(3000, "In 55 min", "Stop the receiver at T+1:45:00 for 16 min," + self.LOW)

    def test_a_window_of_15_minutes_gets_half_a_minute_more(self):
        self.flight.entries[1] = -7100, "window", {"start_s": 6300, "end_s": 7200}
        self.says(3000, "In 55 min", "Stop the receiver at T+1:45:00 for 16 min," + self.LOW)
        self.says(7210, "20 s left", "The receiver stays off until T+2:00:30.")
        self.says(7235, "Start the receiver", "The window is over.", True)
        self.rows((6300, "stop"), (7199, "start"))    # a second too early
        self.says(7205, *self.TOO_LATE)
        self.parachute(4)                             # it falls slowly, so there is time for another try
        self.says(7205, "Stop the receiver", self.STOP, True)


class DamagedLogs(Case):
    BLIND = "The logs cannot be read, so nobody sees if the satellite link works."

    def test_no_damage_stops_the_page(self):
        """Cut, flipped and mixed-up files, and lines that are well-formed nonsense."""
        rng, self.flight = random.Random(5), simulate_flight.demo()
        self.flight.entries.insert(3, (-900, "hold", {"reason": "gusts"}))
        strange = [b"[]", b"null", b'{"kind":["window"]}', b'{"time":null,"kind":"release"}', b'{"time":"x","kind":"t0","at":"y"}',
                   b'{"time":NaN,"kind":"t0","at":NaN}', b'{"time":1,"kind":"check","item":{},"value":[]}', b'{"kind":"hold","reason":7}',
                   b'{"time":1e308,"kind":"plan","climb_m_s":0,"burst_m":1e308,"land_m_s":-1,"ground_m":-1e308}',
                   b'{"time":1,"kind":"window","start_s":1e308,"end_s":-1e308}',
                   b'{"time":1,"kind":"window","start_s":1e300,"end_s":1e301}',
                   b'{"time":1800000000,"kind":"window","start_s":true,"end_s":null}',
                   b'{"time":1800000000,"kind":"plan","climb_m_s":5,"burst_m":1e300,"land_m_s":5,"ground_m":300}',
                   b'{"time":1800000000,"kind":"plan","climb_m_s":5,"burst_m":2500,"land_m_s":5,"ground_m":5000}',
                   b'{"time":1799999000,"kind":"check","item":"timer","value":1e300}',
                   b'{"time":1799999000,"kind":"check","item":"pin","value":"yes"}',
                   b'{"time":1e300,"kind":"release"}', b'{"time":-1e300,"kind":"release"}', b'{"time":5,"kind":"release"}',
                   b'{"time":1800000000,"kind":"t0","at":1e300}']
        rows = [b"nan,good,45,x,y,z,00", b"inf,good,45,,,," + b"ff" * 45, b"-1e999,start,,,,,", b"1800000100", b",,,,,,",
                b"1800000100,good,45,nan,inf,0," + b"00" * 45, b"1800000200,mail,nan,nan,good,0",
                b"1800000200,mail,1,1e999,good," + b"5a" * 45,
                b"\xff\xfe,\x00", b'"', b"1e308,mail,1,1e308,good,"]
        files = self.files(6400)
        whole = {k: files[k].read_bytes() for k in ("radio", "inbox", "record")}
        for n in range(150):
            for k, data in whole.items():
                data = bytearray(data)
                for _ in range(rng.randrange(4)):
                    what, i = rng.randrange(4), rng.randrange(len(data) + 1)
                    if what == 0:
                        del data[i:]                                             # the computer went down
                    elif what == 1:
                        data[i:i + rng.randrange(300)] = rng.randbytes(rng.randrange(20))
                    else:
                        line = data.find(b"\n", i) + 1
                        data[line:line] = rng.choice(strange if k == "record" else rows) + b"\n"
                files[k].write_bytes(data)
            x = live.look(T0 + rng.choice(MOMENTS), **files)
            json.dumps(x, allow_nan=False)                                       # what is not a number would break both pages
            json.dumps(live.public(x), allow_nan=False)

    def test_a_value_with_lists_inside_lists(self):
        """In a line of the flight record that json reads: 100,000 lists inside each other where a time, a kind or a reason
        belongs. A security review made them. Before, the scorer and this page stopped with an error of Python when they met the
        first, the page also at the second, and before the release at the third. Now each is a line that cannot be read."""
        deep = b"[" * 100_000 + b"]" * 100_000
        lines = (b'{"time": ' + deep + b', "kind": "release"}', b'{"time": 1800000900.0, "kind": ' + deep + b'}',
                 b'{"time": 1800000900.0, "kind": "hold", "reason": ' + deep + b'}')
        for t in (-300, 3000):
            files = self.files(t)
            clean, whole = live.look(T0 + t + 2, **files), files["record"].read_bytes()
            for line in lines:
                files["record"].write_bytes(whole + line + b"\n")
                x = live.look(T0 + t + 2, **files)
                self.assertEqual((x["phase"], x["lines"], x.get("place")), (clean["phase"], clean["lines"] + 1, clean.get("place")))
                s = score.Flight(radio=[files["radio"]], inbox=files["inbox"], record=files["record"])
                self.assertEqual(s.record[-1][::2], (None, "cannot be read"))

    def test_an_error_keeps_the_figures_and_is_shown_to_the_crew_only(self):
        files, now = self.files(3000), [T0 + 3000]
        flight = dashboard.Flight({k: files[k] for k in ("radio", "inbox", "record")}, files["station"], lambda: now[0])
        self.assertEqual(flight.look()["height_m"], 15250)
        now[0] += 5
        with mock.patch.object(live, "look", side_effect=PermissionError("in use")):
            x = flight.look()
        self.assertEqual((x["height_m"], x["error"]), (15250, "PermissionError: in use"))
        self.assertNotIn("in use", json.dumps(live.public(x)))
        now[0] += 5
        self.assertNotIn("error", flight.look())

    def test_a_log_that_is_not_there_yet(self):
        files = self.files(3000)
        flight = dashboard.Flight({"radio": pathlib.Path(self.folder, "later.csv"), "inbox": files["inbox"], "record": None},
                                  files["station"], lambda: T0 + 3000)
        x = flight.look()
        self.assertEqual((x.get("error"), x["height_m"], x["radio_s"]), (None, 13950, None))
        self.assertEqual([c[:23] for c in x["cautions"] if "There is no" in c], ["There is no receive log"])     # nobody named a record

    def test_a_file_name_that_is_wrong(self):
        """The crew is told, and the page never takes a link for a working one because its log is missing."""
        self.flight.stations[0].rows, there = self.flight.stations[0].rows[:1], pathlib.Path(self.folder, "typo")
        files, tile = self.files(6120), {}
        station = files.pop("station")
        for name, words in ("radio", "receive log"), ("inbox", "satellite log"), ("record", "flight record"):
            x = dashboard.Flight({**files, name: there}, station, lambda: T0 + 6120).look()
            self.assertIn(f"There is no {words} at {there}. Is its name right?", x["cautions"])
            self.assertNotIn(str(there), json.dumps(live.public(x)))
            tile[name] = x["receiver"][0]
        self.assertEqual(tile, {"radio": "No receive log", "inbox": "Not now", "record": "Not declared"})

    def test_a_log_that_is_gone(self):
        """It was there once, on a stick or in a shared folder. If the page went on without it, T+, the map and the window would be gone."""
        files, now = self.files(3000), [T0 + 3000]
        station = files.pop("station")
        for name, words in ("radio", "receive log"), ("inbox", "satellite log"), ("record", "flight record"):
            flight, whole = dashboard.Flight(files, station, lambda: now[0]), files[name].read_bytes()
            before = flight.look()
            files[name].unlink()
            now[0] += 20
            x = flight.look()
            self.assertEqual(x["error"], f"FileNotFoundError: the {words} is gone: {files[name]}. Bring it back, or start this program "
                                         "again without it")
            self.assertEqual((x["old_s"], x["clock"]["s"]), (20, before["clock"]["s"] + 20))
            self.assertEqual([x[k] for k in ("height_m", "map", "marks", "cautions")],
                             [before[k] for k in ("height_m", "map", "marks", "cautions")])
            self.assertNotIn("gone", json.dumps(live.public(x)))
            files[name].write_bytes(whole)
            now[0] += 5
            self.assertFalse({"error", "old_s"} & set(flight.look()))

    def test_logs_that_cannot_be_read_any_more(self):
        """The time and all ages go on for both pages, and both are told how old the rest is."""
        self.flight = simulate_flight.demo()
        files, now = self.files(8000), [T0 + 8000]                               # the station is off until 8674 s. It lands at 9619 s
        flight = dashboard.Flight({k: files[k] for k in ("radio", "inbox", "record")}, files["station"], lambda: now[0])
        before = flight.look()
        self.assertIsNotNone(before["quiet"])
        with mock.patch.object(live, "look", side_effect=PermissionError("C:/crew/inbox.csv")):
            for later in 5, 110, 130, 600, 700, 1550, 1800:
                now[0] = T0 + 8000 + later
                x, seen = flight.look(), live.public(flight.look())
                self.assertEqual((x["old_s"], x["clock"]["s"], seen["clock"]["s"]), (later, 8000 + later, 8000 + later))
                for name in "radio_s", "satellite_s", "height_s", "place_s":
                    self.assertEqual(x[name], before[name] + later)
                self.assertEqual((x["landing"]["in_s"], x["height_m"]), (before["landing"]["in_s"] - later, before["height_m"]))
                self.assertEqual("lands_s" in seen, before["lands_s"] - later > 60)
                # Nobody sees any more if the satellite link works, so after two minutes the receiver is wanted.
                start = ["Start the receiver", "The window is over." if later > 676 else self.BLIND, True]
                self.assertEqual((x["quiet"], x["receiver"]), (None, start) if later > 120 else (
                    before["quiet"], [f"{(8674 - 8000 - later) / 60:.0f} min left", *before["receiver"][1:]]))
                self.assertEqual(x["error"], "PermissionError: C:/crew/inbox.csv")
                self.assertNotRegex(json.dumps(seen), "error|crew")
        now[0] += 5
        self.assertFalse({"error", "old_s"} & set(flight.look()))
        x = self.look(8600)                           # the window ends 74 s later, before the two minutes are over
        self.assertEqual([live.later(x, s)["receiver"][0] for s in (0, 9, 73, 74)],
                         ["74 s left", "65 s left", "1 s left", "Start the receiver"])
        self.assertEqual(live.later(x, 74)["receiver"][1:], ["The window is over.", True])

    def test_logs_that_cannot_be_read_when_the_window_begins(self):
        """The page asks the crew to stop the receiver, or will soon. After ten seconds without logs it does not."""
        self.flight = simulate_flight.demo()
        self.flight.stations[0].rows = self.flight.stations[0].rows[:1]
        for t, what in (7600, "In 2 min"), (7760, "Stop the receiver"):
            files, now = self.files(t), [T0 + t]
            flight = dashboard.Flight({k: files[k] for k in ("radio", "inbox", "record")}, files["station"], lambda: now[0])
            self.assertEqual(flight.look()["receiver"][0], what)
            with mock.patch.object(live, "look", side_effect=PermissionError("in use")):
                now[0] += 8
                self.assertEqual(flight.look()["receiver"][0], what)
                now[0] += 4
                self.assertEqual(flight.look()["receiver"], [
                    "Not now", self.BLIND + " Leave the receiver on, whatever the countdown says.", False])

    def test_logs_that_could_never_be_read(self):
        flight = dashboard.Flight({"radio": pathlib.Path(self.folder)}, None, lambda: T0)
        self.assertEqual(set(flight.look()), {"error"})
        self.assertEqual(live.public(flight.look()), {})

    def test_one_answer_a_second_is_enough_for_both_pages(self):
        """Also after the clock was set back by an hour."""
        files, clock, ticks = self.files(3000), [T0 + 3000], [50]
        flight = dashboard.Flight({k: files[k] for k in ("radio", "inbox", "record")}, files["station"], lambda: clock[0], lambda: ticks[0])
        with mock.patch.object(live, "look", wraps=live.look) as look:
            for step, by, times in (0, 0, 1), (0.5, 0, 1), (0.6, 0, 2), (0.5, -3600, 2), (0.6, 0, 3), (1, 0, 4):
                ticks[0] += step
                clock[0] += step + by
                flight.look()
                self.assertEqual(look.call_count, times, (step, by))

    def test_the_clock_is_set_while_nothing_is_heard(self):
        """At 6500 s, in the radio-off window. The receive log shows it only with its second beacon after that, at 7271 s. If the new time
        counted before that, the window would be over at once, or last for another hour."""
        self.parachute()
        now = [0]
        for by in 3600, -3600, 600, -600:
            flight = dashboard.Flight({}, self.flight.stations[0].place, lambda: T0 + now[0] + by * (now[0] > 6500), lambda: now[0])
            for now[0], tile in ((6490, "13 min left"), (6510, "12 min left"), (7000, "4 min left"), (7265, "Over"), (7275, "Over"),
                                 (7400, "Over")):
                files = self.files(now[0])
                self.set_clock(files, 6500, by)
                flight.files = {k: files[k] for k in ("radio", "inbox", "record")}
                x = flight.look()
                self.assertAlmostEqual(x["clock"]["s"], now[0], delta=2, msg=(by, now[0]))
                self.assertEqual((x["receiver"][0], x["warnings"]), (tile, []), (by, now[0]))

    def test_what_is_typed_after_the_clock_was_set(self):
        """It was ahead by an hour until 3200 s, and nothing comes by radio. The release is typed at 3300 s, by the right time already."""
        self.flight.entries = [e for e in self.flight.entries if e[1] != "release"]
        self.flight.stations[0].clock, now = 3600, [0]
        flight = dashboard.Flight({}, None, lambda: T0 + now[0] + 3600 * (now[0] < 3200), lambda: now[0])
        for now[0] in 3199, 3210, 3290, 3400:
            if now[0] == 3400:
                self.flight.entries.append((3300 - 3600, "release", {}))         # the file is written with a clock that is ahead
            files = self.files(now[0])
            flight.files = {k: files[k] for k in ("inbox", "record")}
            x = flight.look()
        self.assertAlmostEqual(x["clock"]["s"], 100, delta=0.1)

    def test_nobody_looked_at_the_page_before_the_clock_was_set(self):
        """The answer before is from 3000 s. Many beacons came since then, but only the one of 3200 s after the clock was set."""
        now, by = [0], 0
        flight = dashboard.Flight({}, self.flight.stations[0].place, lambda: T0 + now[0] + by * (now[0] > 3195), lambda: now[0])
        for by in 3600, -3600, 300, -20:
            for now[0] in 3000, 3204, 3230, 3600:
                files = self.files(now[0])
                self.set_clock(files, 3195, by)
                flight.files = {k: files[k] for k in ("radio", "inbox", "record")}
                self.assertAlmostEqual(flight.look()["clock"]["s"], now[0], delta=0.1, msg=(by, now[0]))
            flight.__init__({}, flight.station, flight.clock, flight.ticks)

    def test_the_clock_that_nobody_can_set(self):
        """On Linux and on a Mac the usual one stands still while the computer sleeps, so another one is asked."""
        t = dashboard.steady()
        time.sleep(0.05)
        self.assertTrue(0 < dashboard.steady() - t < 5)
        for names, asked in (("CLOCK_BOOTTIME", "CLOCK_MONOTONIC"), "boot"), (("CLOCK_MONOTONIC",), "mono"), ((), "python"):
            known = {"CLOCK_BOOTTIME": "boot", "CLOCK_MONOTONIC": "mono"}
            fake = SimpleNamespace(clock_gettime=lambda which: which, monotonic=lambda: "python", **{k: known[k] for k in names})
            with mock.patch.object(dashboard, "time", fake):
                self.assertEqual(dashboard.steady(), asked)


class Strangers(Case):
    """Rows in the logs that the payload did not send. A security review made them, and each test here is one of its findings."""

    def test_mails_that_date_themselves_an_hour_ahead(self):
        """Four of them, with beacons of the same hour, 55 km from the payload and at 10 km. Before, the page took their hour for
        true: it went from falling to rising, showed their place, and said that nothing had come for 60 minutes and that the clock
        of this computer was behind. Now it shows the flight as without them, and a note says how many positions are left out.
        After the first repair the marks of the satellite link were empty then: a message that arrives before it was sent cannot
        be timed, so four mails that anybody can write took them from the page. Now they are as with mails that do not lie about
        the time at which they were sent."""
        files, real = self.files(7000), self.flight.beacon(6990)
        clean, text, pages = live.look(T0 + 7002, **files), files["inbox"].read_text(), []
        for lie in (True, False):
            rows = ""
            for k in range(4):
                came = T0 + 6962 + 10 * k
                b = replace(real, counter=real.counter + 360 + k, time=real.time + 3600 + 10 * k, lat_e7=real.lat_e7 + 5_000_000,
                            alt_cm=1_000_000 - 5000 * k)
                rows += f"{came:.3f},mail,{900 + k},{b.time + 15 if lie else came},good,{beacon.encode(b).hex()}\n"
            files["inbox"].write_text(text + rows)
            pages.append(live.look(T0 + 7002, **files))
        lied, plain = pages
        self.assertEqual(lied, {**plain, "notes": plain["notes"] + [
            "Satellite messages by mail whose position is left out: 4. The time in their beacon is 30 s or more after the time at "
            "which the mail server got the message, and only that time is one that no sender can set. If the clock of the server was "
            "slow by so much, good positions are lost here."]})
        self.assertEqual([name for name, state, _, _ in lied["marks"]["Satellite link"] if state is None], [])
        self.assertEqual((clean["phase"], clean["warnings"], "place" in clean["landing"]), ("falling", [], True))
        for name in ("phase", "clock", "warnings", "cautions", "place", "height_m", "rate_m_s", "aim", "landing", "map", "radio_s"):
            self.assertEqual(lied[name], clean[name], name)

    def test_a_mail_server_whose_clock_is_slow(self):
        """By 100 s, twelve minutes after the receiver was stopped: the page has the payload's place from the satellite alone. Each
        mail says that it was sent 80 s after the server got it. After the first repair the server's time counted alone then, and
        the position of each of those messages was left out: the page stayed at the place where the receiver had heard it last.
        Now the time is believed that every mail agrees on, and the page is as with a right clock."""
        files = self.files(7000)
        clean = live.look(T0 + 7002, **files)
        head, *rows = files["inbox"].read_text().splitlines()
        files["inbox"].write_text("\n".join([head, *(",".join([f"{float(r.split(',')[0]) - 100:.3f}", *r.split(",")[1:]]) for r in rows)])
                                  + "\n")
        x = live.look(T0 + 7002, **files)
        self.assertEqual(x["notes"], clean["notes"] + ["The clock of the mail server was at least 80 s behind: every mail says that it "
                                                       "was sent that long after the server got it, or later. So much is added to the "
                                                       "times of that server."])
        self.assertEqual((clean["place"], clean["place_s"] < 100, clean["warnings"]), ((0.0, 0.9702), True, []))
        for name in ("phase", "clock", "warnings", "cautions", "place", "place_s", "height_m", "rate_m_s", "aim", "landing", "map",
                     "radio_s", "satellite_s", "receiver", "quiet"):
            self.assertEqual(x[name], clean[name], name)

    def test_beacons_by_radio_that_date_themselves_an_hour_ahead(self):
        """Each has the counter that the payload would have then, and a place half a degree to the north. One or four of them, after
        the newest beacon of the payload: before, the page took their hour for true. It showed T+ 1 h 50 min in place of 50 min and
        their place, and said nothing. Now it shows the flight as without them. Two after each beacon of the payload, for the last
        15 minutes: before, the page followed them and said nothing, because it looked for a second track among the positions
        of the last 15 minutes by their dates. Now it stays with the payload and says that there are two tracks.
        What stays, because nothing in a beacon tells whose it is: the link figures count each like one of the payload's. Its
        count looks like 360 lost beacons, the next one with a count that is not higher like a logger that started again, and
        the readings of the newest beacon are its own."""
        files = self.files(3000)
        clean, text, real = live.look(T0 + 3002, **files), files["radio"].read_text(), self.flight.beacon(2990)
        self.assertEqual((clean["clock"], clean["place"], clean["warnings"]), ({"s": 3002, "release": True}, (0.0, 0.4186), []))
        for n in 1, 4:
            files["radio"].write_text(text)
            self.also(files, [(2996 + k, replace(real, counter=real.counter + 361, time=real.time + 3606 + k,
                                                 lat_e7=real.lat_e7 + 5_000_000)) for k in range(n)])
            x = live.look(T0 + 3002, **files)
            again = [f"The payload's logger started again {n - 1} times, the last time at T+0:50."] * (n > 1)
            self.assertEqual({k for k in x if x[k] != clean[k]},
                             {"beacons", "radio_s", "snr_db", "rows", "marks", *["cautions"] * (n > 1)}, n)
            self.assertEqual((x["cautions"], x["beacons"]["lost"], x["beacons"]["last"]["position"]), (again, 360, [0.5, 0.4186]), n)
            self.assertEqual([b for group, rows in x["marks"].items() for a, b in zip(clean["marks"][group], rows) if a != b],
                             [("Accepted packets that are wrong", "met", f"0 wrong of {360 + n}", "none")], n)
        files["radio"].write_text(text)
        self.also(files, [(at, replace(b, counter=b.counter + 360, time=b.time + 3600)) for at, b in self.track(2100, 3000, 2)])
        x = live.look(T0 + 3002, **files)
        self.assertEqual((x["clock"], x["place"], x["aim"], x["landing"], x["phase"]),
                         (clean["clock"], clean["place"], clean["aim"], clean["landing"], clean["phase"]))
        self.assertEqual(x["warnings"], [
            "89 of the 269 positions of the last 15 minutes do not fit the other 180: nothing flies from one to the next that fast. This "
            "page follows the 89. The newest of the 180, 4 s ago: 0.50000, 0.41860 at 12.2 km, bearing 40\u00b0, 55.5 km away. Either "
            "somebody else sends beacons like ours, or its GPS is broken. Believe no place, height or speed on this page until the "
            "backup tracker has told which is true."])

    def test_a_beacon_that_is_sent_before_the_crew_sets_the_clock(self):
        """As DamagedLogs.test_the_clock_is_set_while_nothing_is_heard: back by 600 s at 6500 s, in the radio-off window. An hour
        before that somebody sent one beacon that is dated 600 s ahead. This program tells the reader of the receive log what it
        saw: the clock was set by 600 s, and the log had so many rows then. A date before those rows does not show that. So the
        beacon uses nothing up, and the page is right with the first beacon after the window."""
        self.parachute()
        now, odd = [0], replace(self.flight.beacon(2990), counter=359, time=T0 + 3596, lat_e7=5_000_000)
        flight = dashboard.Flight({}, self.flight.stations[0].place, lambda: T0 + now[0] - 600 * (now[0] > 6500), lambda: now[0])
        for now[0], tile in ((6490, "13 min left"), (6510, "12 min left"), (7000, "4 min left"), (7265, "Over"), (7275, "Over"),
                             (7400, "Over")):
            files = self.files(now[0])
            self.also(files, [(2996, odd)])
            self.set_clock(files, 6500, -600)
            flight.files = {k: files[k] for k in ("radio", "inbox", "record")}
            x = flight.look()
            self.assertAlmostEqual(x["clock"]["s"], now[0], delta=2, msg=now[0])
            self.assertEqual((x["receiver"][0], x["warnings"]), (tile, []), now[0])

    def also(self, files, heard):
        """Puts more rows into the receive log: [(second at which it is heard, beacon)]."""
        head, *rows = files["radio"].read_text().splitlines()
        rows = [(float(row.split(",")[0]), row) for row in rows]
        rows += [(T0 + t, f"{T0 + t:.3f},good,45,-60,9.5,2100,{beacon.encode(b).hex()}") for t, b in heard]
        files["radio"].write_text("\n".join([head, *(row for _, row in sorted(rows))]) + "\n")

    def track(self, since, until, each=1, north=5_000_000, up=-300_000):
        """A second track as the review made it: after each beacon of ours that is heard in these seconds, so many with its count,
        from half a degree further north and 3 km lower."""
        out = []
        for t in sorted(s for s in self.flight.stations[0].heard if since <= s <= until):
            real = self.flight.beacon(t)
            for k in range(each):
                at = t + 1.25 + 10 * (k + 1) / (each + 1)
                out.append((at, replace(real, time=round(T0 + at - 1.25), lat_e7=real.lat_e7 + north, alt_cm=real.alt_cm + up)))
        return [(at, b) for at, b in out if at <= until + 1.25]

    def test_a_second_track_between_our_beacons(self):
        """For the last 15 minutes of the climb. With two of its beacons after each of ours it has more, and the map and the
        antenna's direction follow it, 55 km from the payload. With one, the page shows the payload's place. Before, it said
        nothing in either case. Nothing in a beacon tells which track is ours, so the page still cannot choose. Now it says that
        they do not fit, which it follows, and where the newest one of the others is."""
        files = self.files(3000)
        clean = live.look(T0 + 3002, **files)
        self.assertEqual((clean["warnings"], clean["place"], clean["aim"]["bearing"]), ([], (0.0, 0.4186), 90))
        text, end = files["radio"].read_text(), ("Either somebody else sends beacons like ours, or its GPS is broken. Believe no place, "
                                                 "height or speed on this page until the backup tracker has told which is true.")
        for each, place, bearing, said in (
                (2, (0.5, 0.4186), 40, "89 of the 269 positions of the last 15 minutes do not fit the other 180: nothing flies from one "
                 "to the next that fast. This page follows the 180. The newest of the 89, 11 s ago: 0.00000, 0.41860 at 15.2 km, "
                 "bearing 90\u00b0, 55.5 km away. "),
                (1, (0.0, 0.4172), 90, "89 of the 179 positions of the last 15 minutes do not fit the other 90: nothing flies from one "
                 "to the next that fast. This page follows the 89. The newest of the 90, 6 s ago: 0.50000, 0.41860 at 12.2 km, "
                 "bearing 40\u00b0, 55.5 km away. ")):
            files["radio"].write_text(text)
            self.also(files, self.track(2100, 3000, each))
            x = live.look(T0 + 3002, **files)
            self.assertEqual((x["warnings"], x["place"], round(x["aim"]["bearing"])), ([said + end], place, bearing), each)
        # A warning of the page's own stays, after this one. In the fall, just before the receiver is stopped:
        files = self.files(6290)
        own = live.look(T0 + 6292, **files)["warnings"]
        self.assertEqual([w.split(".")[0] for w in own], ["IT FALLS TOO FAST"])
        self.also(files, self.track(5390, 6290, 2))
        x = live.look(T0 + 6292, **files)
        self.assertEqual(([w.split(":")[0] for w in x["warnings"][:1]], x["warnings"][1:]),
                         (["89 of the 269 positions of the last 15 minutes do not fit the other 180"], own))
        # In the fall, twelve minutes after the receiver was stopped. The second track ended with it, and the satellite's positions
        # go on. The 41 are its 40 and the newest one by satellite, which the payload can have reached from them in ten minutes.
        # So the page shows the right place again, and warns as long as the 15 minutes hold both.
        files = self.files(7000)
        self.assertEqual(live.look(T0 + 7002, **files)["warnings"], [])
        self.also(files, self.track(6100, 6300, 2))
        x = live.look(T0 + 7002, **files)
        self.assertEqual((x["warnings"], x["place"]), ([
            "21 of the 62 positions of the last 15 minutes do not fit the other 41: nothing flies from one to the next that fast. This "
            "page follows the 41. The newest of the 21, 6 min ago: 0.00000, 0.92820 at 11.8 km, bearing 90\u00b0, 55.6 km away. " + end],
            (0.0, 0.9702)))

    def test_a_second_track_that_dates_itself_half_a_minute_off(self):
        """As in the third review: two beacons after each of ours for the last 15 minutes of the climb, dated up to 39 s ahead of
        ours or behind. They are more, so the clock of this page goes by their dates, and by that clock ours carry positions
        that are not new. Before, only new positions were compared: the page followed the strange track, 55 km from the payload,
        and said nothing. Now every position that came by radio in those 15 minutes is compared, whatever the date in its beacon.
        The page still follows the strange track, and its clock is off by what that track says: nothing in a beacon tells which
        is ours. But it says that there are two. A sender that stands still and dates itself an hour off is seen as before, and
        so is one whose date stands still as well: that date is found wrong, so his beacons are not left out as those of a
        silent GPS are. Twelve beacons without a fix say nothing, wherever they say they are: such a beacon has no position."""
        files = self.files(3000)
        text, end = files["radio"].read_text(), ("Either somebody else sends beacons like ours, or its GPS is broken. Believe no place, "
                                                 "height or speed on this page until the backup tracker has told which is true.")
        for off, ours, theirs in (30, 88, 176), (-30, 92, 180), (6, 89, 179), (-39, 93, 180):
            files["radio"].write_text(text)
            self.also(files, [(at, replace(b, time=b.time + off)) for at, b in self.track(2100, 3000, 2)])
            x = live.look(T0 + 3002, **files)
            self.assertEqual((x["place"], round(x["aim"]["bearing"])), ((0.5, 0.4186), 40), off)
            self.assertEqual(x["warnings"], [
                f"{ours} of the {ours + theirs} positions of the last 15 minutes do not fit the other {theirs}: nothing flies from one "
                f"to the next that fast. This page follows the {theirs}. The newest of the {ours}, 11 s ago: 0.00000, 0.41860 at "
                "15.2 km, bearing 90\u00b0, 55.5 km away. " + end], off)
            self.assertAlmostEqual(x["clock"]["s"], 3002 + off, delta=1, msg=off)
        still = replace(self.flight.beacon(2990), lat_e7=5_000_000)
        for step in 0, 10:                                                       # his date stands still, or it goes on
            files["radio"].write_text(text)
            twelve = [(2880.5 + 10 * k, replace(still, counter=still.counter + 361 + k, time=T0 + 6480 + step * k)) for k in range(12)]
            self.also(files, twelve)
            x = live.look(T0 + 3002, **files)
            self.assertEqual(([w.split(":")[0] for w in x["warnings"]], x["place"]),
                             (["12 of the 101 positions of the last 15 minutes do not fit the other 89"], (0.0, 0.4186)), step)
        for fix, said in (beacon.FIX, ["12 of the 101 positions of the last 15 minutes do not fit the other 89"]), (0, []):
            files["radio"].write_text(text)
            self.also(files, [(at, replace(b, valid=b.valid & ~beacon.FIX | fix, lat_e7=b.lat_e7 + 100_000 * k))
                              for k, (at, b) in enumerate(twelve)])
            self.assertEqual([w.split(":")[0] for w in live.look(T0 + 3002, **files)["warnings"]], said, fix)

    def test_a_second_track_while_the_payload_lies_still(self):
        """As in the fourth review. The payload has lain where it landed for 27 minutes, so every beacon of it carries the position of
        the one before. For the last 17 minutes a sender half a degree north has sent two or three beacons after each of ours,
        dated up to 39 s ahead of ours or behind: they are more, the clock of this page goes by them, and by that clock ours are
        not new. A position that an earlier beacon had already was left out here, because a silent GPS repeats its last one. So
        every beacon of the payload was left out, the sender's alone formed one track, and the page showed his place, 55 km from
        the payload, and said nothing. Now a beacon is such a repeat only if it carries the date of the earlier one too, as with
        a silent GPS: the date of a payload that lies still goes on. The page still follows the sender, but it says that there
        are two. One who gives his beacons the dates of ours and a place of his own is compared as well, also when the dates are
        those that ours had 20 s before, so that his positions are not new: a date alone makes no repeat. And only a beacon that
        is compared itself makes a later one a repeat. Before, every earlier beacon did, also one without a fix or one from before
        the 15 minutes: the sender had only to send, ahead of each beacon of ours, one with its date and its position, which
        anybody can know while the payload lies still and repeats its position exactly. Then ours were left out once more, and
        the page followed him and said nothing (the second look of the fourth review). Such beacons with a fix, heard in the 15
        minutes, are compared themselves, at our place."""
        for n, t in enumerate(range(LAST + 10, 9501, 10)):
            self.flight.beacons[0][t] = simulate_flight.made(t, 900 + n)
        station = self.flight.stations[0]
        station.heard |= set(range(LAST + 10, 9501, 10))
        station.rows[-1] = (9600, "stop", b"")
        files = self.files(9400)
        text = files["radio"].read_text()
        self.assertEqual([live.look(T0 + 9402, **files)[k] for k in ("place", "warnings")], [(0.0, 1.0906), []])
        for each, off in (2, 30), (2, -30), (2, 6), (3, 39):
            files["radio"].write_text(text)
            self.also(files, [(at, replace(b, time=b.time + off)) for at, b in self.track(8350, 9400, each, up=0)])
            x = live.look(T0 + 9402, **files)
            said = f"89 of the {89 + 90 * each} positions of the last 15 minutes do not fit the other {90 * each}"
            self.assertEqual((x["place"], [w.split(":")[0] for w in x["warnings"]]), ((0.5, 1.0906), [said]), (each, off))
        second = [(at, replace(b, time=b.time + 30)) for at, b in self.track(8350, 9400, 2, up=0)]
        ours = [(t, self.flight.beacon(t)) for t in sorted(s for s in station.heard if 8350 <= s <= 9400)]
        for fix, burst, most in (False, False, 89), (False, True, 89), (True, True, 89), (True, False, 90):
            mask = ~0 if fix else ~beacon.FIX                                    # half a second before each of ours, or all at second 8300
            ahead = [(8300 + 0.2 * k if burst else t + 0.75, replace(b, counter=b.counter + 2000, valid=b.valid & mask))
                     for k, (t, b) in enumerate(ours)]
            files["radio"].write_text(text)
            self.also(files, second + ahead)
            x = live.look(T0 + 9402, **files)
            said = f"{most} of the {most + 180} positions of the last 15 minutes do not fit the other 180"
            self.assertEqual((x["place"], [w.split(":")[0] for w in x["warnings"]]), ((0.5, 1.0906), [said]), (fix, burst))
        # With our date (back 5) his positions are new by a hair: the log's clock goes by ours, and 5.0 s after its date is still new.
        theirs = self.track(8350, 9400, 1, up=0)                                 # 5 s after each of ours
        for back, some, said in ((5, theirs, "89 of the 179 positions of the last 15 minutes do not fit the other 90"),
                                 (25, theirs[::2], "45 of the 134 positions of the last 15 minutes do not fit the other 89")):
            files["radio"].write_text(text)                                      # with its date, or after every second one with an older
            self.also(files, [(at, replace(b, time=b.time - back)) for at, b in some])
            x = live.look(T0 + 9402, **files)
            self.assertEqual((x["place"], [w.split(":")[0] for w in x["warnings"]]), ((0.0, 1.0906), [said]), back)

    def test_beacons_sent_ahead_at_one_moment_stand_for_ours(self):
        """What stays open, as in the third and the fourth look of the fourth review. The payload lies still and repeats its position
        exactly. Since second 8350 a sender has sent two beacons after each of ours, dated 30 s ahead: until second 8530 they say
        30 m north of our place, then that place flies north at 100 m/s. Alone he is warned of. Here he also sends beacons with a
        fix that carry the dates and the position of our beacons from second 8510 on, all of them from that second on, five in a
        second: more than fit on the air. They are compared, at the time at which they were heard, and each of ours is a repeat of
        one of them and is left out. So the page has no position at our place after second 8530, his track leaves that place as
        one track, and until the first of those beacons are 15 minutes old the page follows him without a warning: at second 9402
        it shows his place, 87 km from the payload, and only its caution says where the payload lay. At second 9442 the warning
        is there. Without a fix such beacons are not compared and ours are: that was the repair."""
        for n, t in enumerate(range(LAST + 10, 9501, 10)):
            self.flight.beacons[0][t] = simulate_flight.made(t, 900 + n)
        station = self.flight.stations[0]
        station.heard |= set(range(LAST + 10, 9501, 10))
        station.rows[-1] = (9600, "stop", b"")
        his = [(at, replace(b, time=b.time + 30, lat_e7=b.lat_e7 + 2700 + max(0, round((at - 8530) * 100 * 89.93))))
               for at, b in self.track(8350, 9500, 2, north=0, up=0)]
        ours = [self.flight.beacon(t) for t in sorted(s for s in station.heard if 8510 <= s <= 9500)]
        alone = "86 of the 269 positions of the last 15 minutes do not fit the other 183"
        late = "89 of the 269 positions of the last 15 minutes do not fit the other 180"
        cases = ((None, 9402, 0.7807875, [alone]), (True, 9402, 0.7807875, []), (True, 9442, 0.8167595, [late]),
                 (False, 9402, 0.7807875, [alone]))
        for fix, at, north, said in cases:                                       # None: he sends nothing ahead
            ahead = [(8510 + 0.2 * k, replace(b, counter=b.counter + 2000, valid=b.valid if fix else b.valid & ~beacon.FIX))
                     for k, b in enumerate(ours)] * (fix is not None)
            files = self.files(at - 2)
            self.also(files, [(t, b) for t, b in his + ahead if t <= at - 0.75])
            x = live.look(T0 + at, **files)
            self.assertEqual((x["place"], [w.split(":")[0] for w in x["warnings"]]), ((north, 1.0906), said), (fix, at))
            self.assertEqual([c for c in x["cautions"] if c.startswith("It lay")], [
                f"It lay at 0.00000, 1.09060. Its newest position is {86.3 if at == 9402 else 90.3} km from there. Somebody moves it, "
                "or that position is wrong."], (fix, at))

    def test_two_strange_beacons_show_a_false_fall(self):
        """What stays open, as in the fourth review. Fewer than six positions that fit each other bring no warning of a second track,
        and the page shows the newest position that fits the track, whoever sent it. Here two beacons come by radio, each half a
        second behind one of ours (the last of ours is not in this log, which ends before it is heard), dated right, with the
        place where the payload was 90 s before: 450 m lower. The page shows that place and a fall, and warns of nothing. One such
        beacon changes nothing."""
        files = self.files(1000)
        text, old, rising = files["radio"].read_text(), self.flight.beacon(900), ("rising", (0.0, 0.1386), 5250.0)
        for n, seen in (0, rising), (1, rising), (2, ("falling", (0.0, 0.126), 4800.0)):
            files["radio"].write_text(text)
            self.also(files, [(t + 1.75, replace(old, counter=self.flight.beacon(t).counter, time=T0 + t + 1)) for t in (1000, 990)[:n]])
            x = live.look(T0 + 1002, **files)
            self.assertEqual((x["phase"], x["place"], x["height_m"], x["warnings"]), (*seen, []), n)

    def test_a_gps_that_falls_silent_is_no_second_track(self):
        """With a silent GPS the payload repeats its last date and position, for up to 30 s. Here it does so in every minute of the
        last 15, in a wind of 62 m/s: its next fix lies 2.5 km from the place that it repeated 10 s before, and nothing flies that
        fast. Such a beacon is not new, and it is not compared here either: an earlier one had its date and its position. If it were
        compared, so many of them would not fit the others that the page would warn of a second track."""
        for t in range(2100, 3001, 10):
            self.flight.change([t], lon_e7=2100 * 1400 + (t - 2100) * 5600)
        for t in range(2100, 3000, 60):
            b = self.flight.beacon(t)
            self.flight.change([t + 10, t + 20, t + 30], time=b.time, lat_e7=b.lat_e7, lon_e7=b.lon_e7, alt_cm=b.alt_cm)
        x = live.look(T0 + 3002, **self.files(3000))
        self.assertEqual((x["warnings"], x["place"]), ([], (0.0, 0.7924)))

    def test_a_mail_that_comes_before_its_own_beacon(self):
        """As in the third review. A mail comes 291 s before the beacon in it is heard by radio, at the date that it carries: a
        sender mailed a beacon of his own before he sent it. Before, that one beacon showed a mail server whose clock is 291 s
        slow, and what a mail said about its sending was believed for so much longer. Three mails with beacons dated 5 minutes
        after they came, 3 km below the payload and falling, then took the page: T+ was 5 minutes ahead, the place and the height
        were theirs, it said that the payload falls, and that this computer's clock is behind. All the time the payload was
        heard by radio. Now the middle one of all such beacons counts. Eleven of the payload were heard 39 s before the server
        got their messages, so its clock is not slow, the three positions are left out, and a note counts them.
        What stays: one such mail is a message that arrived before it was sent, so the three marks of the satellite link are
        blank. The age of the newest message is that of the sender's, and his beacon counts in the link figures. And he needs more
        such beacons than the payload has: after its first message one of his shows no slow clock, and two do."""
        files = self.files(3200)
        clean, real, odd = live.look(T0 + 3202, **files), self.flight.beacon(3190), replace(self.flight.beacon(2990), counter=9000,
                                                                                         time=T0 + 2996)
        with files["inbox"].open("a") as f:
            f.write(f"{T0 + 2706:.3f},mail,900,{T0 + 2706},good,{beacon.encode(odd).hex()}\n")
            for k in range(3):
                b = replace(real, counter=9001 + k, time=T0 + 3480 + 5 * k, alt_cm=real.alt_cm - 300_000 - 20_000 * k)
                f.write(f"{T0 + 3180 + 5 * k:.3f},mail,{901 + k},{b.time + 5},good,{beacon.encode(b).hex()}\n")
        self.also(files, [(2997.25, odd)])
        x = live.look(T0 + 3202, **files)
        self.assertEqual((clean["phase"], clean["clock"], clean["warnings"], clean["notes"]),
                         ("rising", {"s": 3202, "release": True}, [], []))
        for name in ("phase", "clock", "place", "height_m", "rate_m_s", "aim", "landing", "warnings", "radio_s"):
            self.assertEqual(x[name], clean[name], name)
        self.assertEqual(x["notes"], [
            "Satellite messages by mail whose position is left out: 3. The time in their beacon is 30 s or more after the time at "
            "which the mail server got the message, and only that time is one that no sender can set. If the clock of the server was "
            "slow by so much, good positions are lost here."])
        self.assertEqual(([state for _, state, _, _ in x["marks"]["Satellite link"]], round(x["satellite_s"]), round(clean["satellite_s"])),
                         ([None, None, None], 11, 151))
        self.assertEqual({name for name in x if x[name] != clean[name]},
                         {"beacons", "cautions", "height", "map", "marks", "notes", "rows", "satellite_s"})
        slow = ["The clock of the mail server was at least 290 s behind: the receiver heard a beacon that long after the server says "
                "it got the message with it. So much is added to the times of that server."]
        for his, notes in (1, []), (2, slow):
            files = self.files(100)                                    # one message of the payload has come, 39 s after its beacon
            for k in range(his):
                odd = replace(self.flight.beacon(90), counter=9000 + k, time=T0 + 96 - 10 * k)
                with files["inbox"].open("a") as f:
                    f.write(f"{T0 - 194 - 10 * k:.3f},mail,{900 + k},{T0 - 194 - 10 * k},good,{beacon.encode(odd).hex()}\n")
                self.also(files, [(97.25 - 10 * k, odd)])
            self.assertEqual(live.look(T0 + 102, **files)["notes"], notes, his)

    def test_two_strange_tracks_after_ours_has_ended(self):
        """Twenty minutes after the payload's last beacon. It lies on the ground. Two senders stand still, 50 degrees to the north and
        to the south: nothing gets there from where it lies. So the page stays at its place, and the warning does not say that the
        page follows one of them."""
        now = LAST + 1202
        files, real = self.files(now - 2), self.flight.beacon(LAST)
        clean = live.look(T0 + now, **files)
        self.assertEqual((clean["warnings"], clean["place"]), ([], (0.0, 1.0906)))
        heard = []
        for k in range(45):
            for side, late in ((500_000_000, 0), (-500_000_000, 10)):
                at = LAST + 302 + 20 * k + late
                heard.append((at, replace(real, counter=real.counter + 30 + 2 * k, time=round(T0 + at - 1.25), lat_e7=real.lat_e7 + side)))
        self.also(files, heard)
        x = live.look(T0 + now, **files)
        self.assertEqual((len(x["warnings"]), x["place"]), (1, clean["place"]))
        said = x["warnings"][0]
        self.assertTrue(said.startswith(
            "44 of the 89 positions of the last 15 minutes do not fit the other 45: nothing flies from one to the next that fast. "
            "The newest of the 44, 20 s ago: 50.00000, 1.09060 at 0.2 km, bearing 1\u00b0, "), said)
        self.assertNotIn("This page follows", said)

    def test_a_few_positions_that_fit_each_other(self):
        """Five in the last minute are no reason for a warning, and six are. Of those that fit nothing, eleven are none, and
        twelve are. By satellite one is none, and two are: it sends one in five minutes."""
        files, wild = self.files(3000), lambda k: (2885 + 10 * k, replace(self.flight.beacon(2880 + 10 * k), time=T0 + 2884 + 10 * k,
                                                                           lat_e7=50_000_000 * (k + 1)))
        text, mails = files["radio"].read_text(), files["inbox"].read_text()

        def look(heard=(), sent=()):
            files["radio"].write_text(text)
            self.also(files, heard)
            forged = [(t, beacon.encode(replace(self.flight.beacon(t), lat_e7=900_000)).hex()) for t in sent]
            files["inbox"].write_text(mails + "".join(f"{T0 + t + 15:.3f},mail,{900 + t},{T0 + t + 10},good,{raw}\n" for t, raw in forged))
            return [w.split(":")[0] for w in live.look(T0 + 3002, **files)["warnings"]]
        self.assertEqual(look(self.track(2950, 3000)), [])
        self.assertEqual(look(self.track(2940, 3000)), ["6 of the 95 positions of the last 15 minutes do not fit the other 89"])
        self.assertEqual(look([wild(k) for k in range(11)]), [])
        self.assertEqual(look([wild(k) for k in range(12)]), ["12 of the 101 positions of the last 15 minutes do not fit the other 89"])
        self.assertEqual(look(sent=[2950]), [])
        self.assertEqual(look(sent=[2950, 2980]), ["2 of the 91 positions of the last 15 minutes do not fit the other 89"])

    def test_a_beacon_every_second_that_fits_nothing(self):
        """For the last 4,000 seconds, anywhere on earth and with any count. A sender nearby can do that. Before, one look at the
        page then took 5 s on the computer that timed it, because each position was tried against all before it: 7,872,331 pairs."""
        files, real, rng = self.files(7000), self.flight.beacon(6990), random.Random(1)
        clean = live.look(T0 + 7002, **files)
        self.also(files, [(3002.5 + k, replace(real, counter=rng.randrange(1 << 32), time=round(T0 + 3001.5 + k),
                                               lat_e7=rng.randrange(-600_000_000, 600_000_000),
                                               lon_e7=rng.randrange(-1_700_000_000, 1_700_000_000), alt_cm=rng.randrange(0, 3_000_000)))
                          for k in range(4000)])
        pairs = []
        with mock.patch.object(live.predict, "step", lambda a, b, step=live.predict.step: pairs.append(0) or step(a, b)):
            x = live.look(T0 + 7002, **files)
        self.assertLess(len(pairs), 350_000)                        # 282,022. Each check that looks back at all costs 130,000 more
        self.assertEqual((x["phase"], x["landing"]["place"]), (clean["phase"], clean["landing"]["place"]))
        self.assertEqual([w.split(":")[0] for w in x["warnings"]],
                         ["900 of the 922 positions of the last 15 minutes do not fit the other 22"])


class Camera(Case):
    def test_it_gets_no_position_and_no_words_of_the_crew(self):
        self.flight.entries[2:2] = [(-7000, "t0", {"at": T0}), (-6000, "note", {"text": "secret note"}),
                                    (-900, "hold", {"reason": "secret reason"})]
        self.flight.change(range(-600, LAST + 1, 10), lat_e7=123456789)
        for t in (-500, 3000, 6500, 8000):
            x = self.look(t, station=(12.7654321, 0.1876543, 300))
            seen, hidden = json.dumps(live.public(x)), json.dumps(x)
            self.assertIn("12.34567", hidden)
            for private in ("12.34567", "123456", "0.4186", "12.765", "0.1876", "secret", "bearing", "position"):
                self.assertNotIn(private, seen)
            self.assertLessEqual(set(live.public({**x, "new": 1})), set(live.PUBLIC))
            self.assertNotRegex(json.dumps({k: v for k, v in live.public(x).items() if k != "map"}), r"\d\.\d\d", t)
        self.assertEqual(set(live.PUBLIC), {
            "phase", "clock", "quiet", "plan", "marks", "map", "events", "height", "height_m", "height_s", "rate_m_s", "outside_c",
            "radio_s", "satellite_s", "away_km", "lands_s", "made_up", "old_s"})                    # think twice before this list grows
        self.assertEqual(live.public(self.look(-500))["clock"], {"hold": True})

    def test_the_page_uses_only_what_it_gets(self):
        script = (HERE / "video.html").read_text(encoding="utf-8").split("<script>")[1]
        self.assertLessEqual(set(re.findall(r"\bd\.([a-z_]+)", script)), {*live.PUBLIC, "demo", "speed"})


class Pages(Case):
    def setUp(self):
        super().setUp()
        files = self.files(3000)
        self.crew = dashboard.Flight({k: files[k] for k in ("radio", "inbox", "record")}, files["station"], lambda: T0 + 3000)
        self.server = dashboard.make_server(dashboard.Source(), dashboard.Source(), False, 0, flight=self.crew)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.server.server_port}{path}", timeout=10) as r:
            self.assertEqual(r.headers["Cache-Control"], "no-store")
            return r.read().decode()

    def test_what_is_served(self):
        self.assertIn("Ground station", self.get("/"))
        self.assertIn("<svg", self.get("/video"))
        crew, camera = json.loads(self.get("/data")), json.loads(self.get("/video.json"))
        self.assertEqual((crew["flight"]["height_m"], crew["demo"], crew["flight"]["aim"]["point"]), (15250, True, "E"))
        self.assertEqual((camera["height_m"], camera["demo"], camera["speed"]), (15250, True, 1))
        self.assertFalse({"aim", "beacons"} & set(camera))
        for path in ("/live.py", "/../live.py", "/video.json?x", "/record.jsonl"):
            with self.assertRaises(urllib.error.HTTPError) as e:
                self.get(path)
            e.exception.close()
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_only_this_computer_gets_an_answer(self):
        """A strange website can let its own name lead to this address. Then the browser of the crew would show it our positions."""
        port = self.server.server_port
        for name, answer in (f"127.0.0.1:{port}", 200), (f"localhost:{port}", 200), ("localhost", 200), (f"example.org:{port}", 403), \
                ("example.org", 403), (f"localhost.example.org:{port}", 403), ("", 403):
            with socket.create_connection(("127.0.0.1", port), timeout=10) as s:
                s.sendall(f"GET /data HTTP/1.0\r\n{f'Host: {name}' + chr(13) + chr(10) if name else ''}\r\n".encode())
                self.assertEqual(int(s.makefile("rb").readline().split()[1]), answer, name)

    def test_a_raw_file_that_cannot_be_read(self):
        """Neither page stops, and the crew is told which one it is."""
        here, gone, bad = pathlib.Path(self.folder), pathlib.Path(self.folder, "gone.bin"), pathlib.Path(self.folder, "sky.bin")
        bad.write_bytes(b"".join(dashboard.simulate.demo()[0:1]))
        sky = dashboard.Source(bad)
        whole = sky.summary()
        bad.unlink()
        bad.mkdir()                                   # now it is something that nobody can read as a file
        self.server.shutdown()
        server = dashboard.make_server(sky, dashboard.Source(gone), False, 0, dashboard.Source(here, parse=dashboard.summarise_beacons),
                                       self.crew)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.server = server
        crew, camera = json.loads(self.get("/data")), json.loads(self.get("/video.json"))
        self.assertEqual((crew["flight"]["height_m"], camera["height_m"]), (15250, 15250))
        self.assertEqual(crew["twin"]["error"], f"There is no file {gone}. Is its name right?")
        self.assertRegex(crew["radio"]["error"], "PermissionError|IsADirectoryError")
        self.assertRegex(crew["sky"]["error"], "PermissionError|IsADirectoryError")
        self.assertGreater(whole["received"], 0)
        self.assertEqual(crew["sky"]["received"], whole["received"])             # the figures stay as they were
        self.assertNotIn(self.folder[-8:], json.dumps(camera))

    def test_the_demo_is_marked_on_both_pages(self):
        flight = dashboard.Demo(clock=lambda: T0 + 3000)
        self.addCleanup(flight.folder.cleanup)
        server = dashboard.make_server(*(dashboard.Source(data=d) for d in dashboard.simulate.demo()), True, 0, flight=flight)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.server = server
        crew, camera = json.loads(self.get("/data")), json.loads(self.get("/video.json"))
        self.assertEqual((crew["demo"], camera["demo"], camera["speed"]), (True, True, 60))
        self.assertTrue(self.get("/sky.csv").startswith("# SIMULATED DATA\n"))
        flight.look = dict                            # and even when nothing is known of the flight
        self.assertEqual([json.loads(self.get(path))["demo"] for path in ("/data", "/video.json")], [True, True])

    def test_a_made_up_flight_is_marked_by_itself(self):
        """Near 0 N 0 E, where every made-up flight starts: by the place of the station, or by the first position."""
        for station, demo in (((0.5, -0.5, 0), True), ((10, 0, 0), False), ((0, -10, 0), False)):
            self.assertEqual(self.look(3000, station=station)["made_up"], demo)
        self.assertEqual([self.look(3000, *gone, station=None)["made_up"] for gone in (("inbox",), ("radio", "inbox"))], [True, False])

    def test_the_pages_need_no_internet(self):
        for name in ("dashboard.html", "video.html"):
            text = (HERE / name).read_text(encoding="utf-8")
            self.assertNotRegex(text.replace("http://www.w3.org/2000/svg", ""), r"https?:|//[a-z]+\.|@import|<link|src=")


class DemoFlight(unittest.TestCase):
    def test_it_runs_from_the_countdown_to_the_landing(self):
        now, phases = [T0 - 600], []
        flight = dashboard.Demo(clock=lambda: now[0])
        self.addCleanup(flight.folder.cleanup)
        while now[0] < T0 + flight.flight.last + 60:
            x = flight.look()
            self.assertNotIn("error", x)
            phases += [x["phase"]] if x["phase"] not in phases[-1:] else []
            now[0] += 330
        self.assertEqual(phases, ["ground", "rising", "falling", "landed"])

    def test_it_is_60_times_as_fast_and_ends_a_minute_after_the_last_beacon(self):
        with mock.patch.object(dashboard.time, "time", side_effect=[1000, 1015, 1000 + 86400]):
            flight = dashboard.Demo()
            self.addCleanup(flight.folder.cleanup)
            self.assertEqual([flight.clock() - T0 for _ in range(2)], [300, flight.flight.last + 60])


if __name__ == "__main__":
    unittest.main()
