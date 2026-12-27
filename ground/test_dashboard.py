"""The live screen. The expected numbers are worked out by hand from the round flight in simulate_flight.py."""
import json
import math
import pathlib
import random
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock
from xml.dom import minidom

import dashboard
import live
import score
import simulate_flight
from simulate_flight import BURST, LANDING, LAST, T0, WINDOW, Flight

HERE = pathlib.Path(__file__).parent
EARTH = 6378137                                       # metres, at the equator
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
        # the newest satellite message is the one of 2730 s, and it came at 2770 s
        self.assertEqual((x["rate_m_s"], round(x["climb_m_s"], 2), x["outside_c"], x["satellite_s"]), (5, 5, -56.5, 228.75))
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

    def test_wrong_dates_change_nothing(self):
        """The newest six beacons have a date 20 days off, and right positions. Only that of the first one can be an old one repeated."""
        for t in 3000, 6100, 7760:
            self.flight = Flight()
            before = self.look(t)
            for made in range(t - 60, t, 10):
                self.flight.change([made], time=T0 + made + 20 * 86_400)
            x = self.look(t)
            self.assertEqual(set(x), set(before))
            self.assertLessEqual({k for k in x if x[k] != before[k]}, {"beacons", "height", "map", "crew_map"})
            self.assertEqual((x["beacons"]["last"], x["height"][-1], len(x["height"])),
                             (before["beacons"]["last"], before["height"][-1], len(before["height"]) - 1))

    def test_from_burst_to_landing(self):
        x = self.look(6100)                           # nothing newer than 6090 s is there
        self.assertEqual((x["phase"], x["height_m"], x["rate_m_s"]), ("falling", 25250, -50))
        self.assertEqual([(n, round(t, -1), h) for n, t, h in x["events"]], [("25 km", 4940, 25000), ("burst", BURST, 30250)])
        x = self.look(6500)                           # the radio has been off since 6300 s: the message from 6330 s is the newest
        self.assertEqual((x["height_m"], round(x["radio_s"]), x["satellite_s"], x["quiet"]), (14850, 209, 128.75, WINDOW[1]))
        self.assertAlmostEqual(x["rate_m_s"], (14850 - 16250) / 60)              # over a minute at least, so back to 6270 s
        x = self.look(8000)
        self.assertEqual((x["phase"], x["height_m"], x["rate_m_s"], x["events"][-1][0]), ("landed", 250, 0, "landing"))
        self.assertEqual(round(x["events"][-1][1], -1), LANDING)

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
        self.assertEqual(self.marks(self.look(5500))["Received in the climb"][0], "open")       # more can still come
        self.assertEqual(self.marks(self.look(6100))["Received in the climb"][0], "missed")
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
        self.assertEqual((x["phase"], x["height_m"], x["satellite_s"], x["radio_s"], x["station"]), ("rising", 13950, 230, None, False))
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
        for ahead in (3600, -3600):
            for route in ("web", "mail"):
                self.flight.stations[0].clock = ahead
                files = self.files(3000)
                rows = [r.split(",") for r in files["inbox"].read_text().splitlines()]
                files["inbox"].write_text("\n".join(",".join(r) for r in [rows[0]] + [
                    [str(float(r[0]) + ahead * (route == "web")), route, *r[2:]] for r in rows[1:]]) + "\n")
                x = live.look(T0 + 3000 + ahead, **files)
                self.assertEqual((x["phase"], round(x["radio_s"]), round(x["satellite_s"], -1), x["clock"]["s"]), ("rising", 9, 230, 3000))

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
        """Nor on the payload. On a phone, where the letters are largest: 25 pixels high and about 13 wide."""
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
                for n, (a, b, c, d, one) in enumerate(boxes):
                    for e, f, g, h, other in boxes[:n]:
                        self.assertFalse(a < g and e < c and b < h and f < d, (t, name, one, other))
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
        self.assertEqual(self.look(290)["warnings"], [])
        self.assertEqual(self.look(400)["warnings"], [
            "Slow climb: 2.9 m/s, planned 5. At this rate it bursts at about T+2:53, not at T+1:40. It will drift further. "
            "The timer cuts at T+2:09:00."])
        self.climb(4)                                 # inside the scatter of real flights
        self.assertEqual(self.look(400)["warnings"], [])

    def test_the_timer_was_due_and_it_does_not_fall(self):
        self.climb(5, 20000)
        self.pin(100)
        slow = "Slow climb: 0.0 m/s, planned 5. It hardly rises any more at 20.0 km. It will drift further."
        self.assertEqual(self.look(5000)["warnings"], [slow + " The timer cuts at T+1:39:00."])
        self.assertEqual(self.look(6050)["warnings"], [slow])
        self.assertEqual(self.look(6200)["warnings"],
                         [slow, "The cut-down timer was due at T+1:39:00, and it does not fall yet. Both cut-downs may have failed."])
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

    def test_silence_of_both_links(self):
        self.flight.stations[0].heard = {t for t in self.flight.stations[0].heard if t < 1000}
        self.assertEqual(self.look(2200)["warnings"], [])                        # the messages go on
        self.flight.sent = {t: s for t, s in self.flight.sent.items() if t < 1000}
        self.assertEqual(self.look(1800)["warnings"], [])
        self.assertEqual(self.look(2200)["cautions"], [])                        # the warning says it all
        self.assertEqual(self.look(2200)["warnings"],                            # the last message came at 970 s
                         ["Nothing by radio or satellite for 20 minutes. The payload's logger or its power may have stopped."])

    def test_nothing_ever_comes(self):
        """The release is typed, and neither link has brought a single beacon."""
        self.flight.stations[0].heard, self.flight.sent = set(), {}
        for without in [], ["inbox"], ["radio", "inbox"]:
            self.assertEqual((self.look(170, *without)["cautions"], self.look(170, *without)["warnings"]), ([], []))
            self.assertEqual([self.look(t, *without)["warnings"] for t in (890, 950)], [[], [
                "Nothing by radio or satellite for 16 minutes. The payload's logger or its power may have stopped."]])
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
        for t, text in (1850, []), (1900, ["No satellite message for 15 min."]):                         # the last one came at 970 s
            self.assertEqual((self.look(t)["cautions"], self.look(t)["warnings"]), (text, []))
        self.assertEqual(self.look(1900, "inbox")["cautions"], [])
        self.flight.stations[0].heard = {t for t in self.flight.stations[0].heard if t < 7600}           # low, so behind the horizon
        self.assertEqual(self.look(7785)["cautions"], ["No satellite message for 114 min."])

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

    def test_messages_that_come_rarely(self):
        """After 100 messages the payload sends only one every 30 minutes, to help the search."""
        self.flight.stations[0].heard = set()
        for many, alarm in (89, True), (90, False):
            self.flight.sent = dict.fromkeys([*range(100, 100 + 10 * (many - 1), 10), 1500], 40)
            self.assertEqual([w[:45] for w in self.look(3300)["warnings"]], ["Nothing by radio or satellite for 29 minutes."] * alarm)
        self.assertEqual(len(self.look(1500 + 2800)["warnings"]), 1)

    def test_no_alarm_after_the_landing(self):
        """Somebody has found it and switched it off."""
        self.assertEqual((self.look(LAST + 2000)["phase"], self.look(LAST + 2000)["warnings"]), ("landed", []))

    def test_no_alarm_while_the_radio_is_off_on_purpose(self):
        self.flight = simulate_flight.demo()                                     # it is off from 7744 to 8676 s
        self.assertEqual(self.look(8660, "inbox")["warnings"], [])
        self.flight.stations[0].heard = {t for t in self.flight.stations[0].heard if t < 7744}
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

    def test_what_nobody_can_change_is_said_quietly(self):
        for t in range(2000, LAST + 1, 10):                                      # the logger starts again at 2000, 3000 and 4000 s
            self.flight.change([t], counter=(t % 1000 if t < 5000 else t - 4000) // 10)
        self.assertEqual(self.look(1950)["cautions"], [])
        self.assertEqual(self.look(2100)["cautions"], ["The payload's logger started again at T+0:33."])
        self.assertEqual(self.look(4100)["cautions"], ["The payload's logger started again 3 times, the last time at T+1:07."])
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
        self.flight.change(range(1000, LAST, 10), valid=simulate_flight.ALL & ~live.score.beacon.CARD)
        self.assertEqual(self.look(900)["warnings"], [])
        self.assertEqual(self.look(1100)["warnings"], ["The memory card takes no data. What we hear is the only record."])
        self.assertEqual(self.look(8000)["warnings"], [])                        # it is late for that on the ground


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
            self.assertEqual((x["landing"]["point"], x["landing"]["danger"]), ("E", []))
        self.assertEqual(x["landing"]["km"], 1.9)                                # nine in ten, from 2 km up
        self.assertTrue(x["landing"]["text"].startswith("At least half of 61 real flights on 46 days landed within 0.8 km of such"))
        self.assertLess(self.far(self.look(9000, "radio")), 2)                   # from the messages alone

    def test_the_circle_on_the_map_of_the_crew(self):
        x = self.look(9000)
        cross = re.search(r'class="aim" d="M([\d.]+) ', x["crew_map"])
        circle = re.search(r'class="aim about" cx="([\d.]+)" cy="[\d.]+" r="([\d.]+)"', x["crew_map"])
        ring = min(float(r) for r in re.findall(r'class="ring".*? r="([\d.]+)"', x["crew_map"]))
        step = math.gcd(*(int(k) for k in re.findall(r">(\d+) km<", x["crew_map"])))
        self.assertAlmostEqual(float(cross[1]) + 9, float(circle[1]), 1)
        self.assertAlmostEqual(float(circle[2]) / 3.9, ring / step, delta=0.05)  # pixels per kilometre
        self.assertNotIn("aim", x["map"])

    def test_why_there_is_none(self):
        self.assertNotIn("landing", self.look(-300))
        self.assertEqual(self.look(100)["landing"], {"why": "It has not risen by 500 m yet, or nobody heard it rise."})
        self.assertEqual(self.look(3000)["landing"], {"why": "It is still rising at 14.7 km, and the wind above it is not measured yet."})
        self.assertEqual(self.look(6000, "record")["landing"], {"why": "It is still rising, and its plan is not known."})
        self.assertEqual(self.look(9900)["landing"], {"why": "It is at 300 m, and the ground is at 300 m."})
        self.assertEqual((self.look(self.flight.last)["phase"], "landing" in self.look(self.flight.last)), ("landed", False))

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
        for t, text in (-200, "19 minutes. The payload's logger or its power may have stopped."), (
                600, "32 minutes. By the estimate it landed at {}. Go to the estimated place."):
            x = self.look(self.at + t)
            self.assertEqual(x["warnings"], ["Nothing by radio or satellite for " + text.format(x["landing"]["at"])])


class RadioOffWindow(Case):
    """It is planned from 6300 to 7260 s. The payload falls below 25 km at 6095 s."""
    LOW = " if it has fallen below 25 km."

    def says(self, t, value, note, urgent=False, *without):
        self.assertEqual(self.look(t, *without)["receiver"], [value, note, urgent], t)

    def rows(self, *rows):
        """What the receiver's log says of its starts and stops. It hears nothing while it is off."""
        s, on = self.flight.stations[0], True
        s.rows, s.heard = [(-700, "start", b""), *((t, kind, b"") for t, kind in rows)], set()
        for a, b in zip(s.rows, s.rows[1:] + [(1e9, "", b"")]):
            s.heard |= {t for t in simulate_flight.TIMES if a[1] != "stop" and a[0] <= t < b[0]}

    def late(self, by=None):
        """The balloon bursts so many seconds later, or it stays at 20 km."""
        for t in range(0, LAST, 10):
            top = 20000 if by is None else simulate_flight.height(t - by) if t > BURST + by else 300 + 5 * min(t, BURST)
            self.flight.change([t], alt_cm=round(100 * min(300 + 5 * t, top)))

    def test_as_planned(self):
        self.says(-300, "T+1:45:00", "Stop the receiver then for 16 min," + self.LOW)
        self.says(3000, "In 55 min", "Stop the receiver at T+1:45:00 for 16 min," + self.LOW)
        self.says(6170, "In 2 min", "Stop the receiver at T+1:45:00 for 16 min," + self.LOW)
        self.says(6250, "In 50 s", "Stop the receiver at T+1:45:00 for 16 min," + self.LOW, True)
        self.says(6330, "16 min left", "The receiver stays off until T+2:01:00.")
        self.says(7200, "60 s left", "The receiver stays off until T+2:01:00.")
        for t in 7270, 8000:
            self.says(t, "Over", "The receiver stays on to the end.")

    def test_the_crew_forgets_it(self):
        self.rows()
        self.says(6310, "Stop the receiver", "Stop its program for 16 min, so that its log shows it.", True)
        self.says(6700, "Too late", "It lands in less than 16 min. Leave the receiver on.")
        self.says(8000, "Not flown", "It has landed. The receiver stays on.")
        self.rows((6320, "stop"))
        self.says(7270, "10 s left", "The receiver stays off until T+2:01:20.")          # as long as planned, from the real stop
        self.says(7290, "Start the receiver", "The window is over.", True)
        self.says(8200, "Start the receiver", "It has landed.", True)                    # its second message from the ground tells

    def test_a_late_burst_moves_it(self):
        self.rows()
        self.late(600)
        self.says(6290, "In 10 s", "Stop the receiver at T+1:45:00 for 16 min," + self.LOW)         # not urgent: it still rises
        for t in 6400, 6650:
            self.says(t, "Not yet", "It has to fall below 25 km first. Leave the receiver on.")
        self.says(6720, "Stop the receiver", "Stop its program for 16 min, so that its log shows it.", True)
        self.late()                                   # both cut-downs fail
        self.says(6400, "Not yet", "It has to fall below 25 km first. Leave the receiver on.")
        self.rows((6300, "stop"))                     # by the clock alone
        self.says(6400, "Start the receiver", "It has not fallen below 25 km yet.", True)

    def test_the_only_link_stays_on(self):
        self.rows()
        self.flight.sent = {t: s for t, s in self.flight.sent.items() if t < 5400}                  # the last one came at 5170 s
        self.says(6310, "Not now", "No satellite message for 19 min. The radio is the only link, so leave the receiver on.")
        self.assertEqual(self.look(6310)["cautions"], [])                        # once is enough
        self.rows((6300, "stop"))
        self.says(6310, "Start the receiver", "No satellite message for 19 min.", True)
        self.flight.sent = {}
        self.says(6310, "Start the receiver", "No satellite message yet.", True)
        self.says(6310, "16 min left", "The receiver stays off until T+2:01:00.", False, "inbox")   # this page is not told of any
        self.flight.sent = {t: 40 for t in range(30, 6300, 300)}                                     # then it falls silent in the window
        self.says(6900, "6 min left", "The receiver stays off until T+2:01:00.")
        self.says(6980, "Start the receiver", "No satellite message for 15 min.", True)

    def test_a_stop_at_another_time(self):
        self.rows((1000, "stop"))
        self.says(1100, "Start the receiver", "The window begins at T+1:45:00.", True)
        self.rows((5000, "stop"), (6100, "start"))    # long enough, but too high
        self.says(6310, "Stop the receiver", "Stop its program for 16 min, so that its log shows it.", True)
        self.rows((6250, "stop"))                     # a little early
        self.says(6260, "16 min left", "The receiver stays off until T+2:00:10.")
        self.says(6400, "14 min left", "The receiver stays off until T+2:00:10.")
        self.rows((6000, "stop"))                     # and too high, but it stayed off
        self.says(6300, "Start the receiver", "It has not fallen below 25 km yet.", True)
        # The messages from 6030 s (28,250 m) and 6330 s (14,850 m) put it at 25 km at 6102.8 s. Our clock is 1.25 s ahead of that.
        self.says(6400, "11 min left", "The receiver stays off until T+1:57:44.")
        self.rows((6320, "stop"), (6330, "start"))    # to change a setting
        self.says(6340, "Stop the receiver", "Stop its program for 16 min, so that its log shows it.", True)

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
        self.rows((6300, "stop"), (7199, "start"))    # a second too early: there is still time for another try if it falls slowly
        self.late(0)
        self.says(7205, "Too late", "It lands in less than 16 min. Leave the receiver on.")


class DamagedLogs(Case):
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
        self.assertEqual(live.public(self.look(-500))["clock"], {"hold": True})

    def test_the_page_uses_only_what_it_gets(self):
        script = (HERE / "video.html").read_text(encoding="utf-8").split("<script>")[1]
        self.assertLessEqual(set(re.findall(r"\bd\.([a-z_]+)", script)), {*live.PUBLIC, "demo", "speed"})


class Pages(Case):
    def setUp(self):
        super().setUp()
        files = self.files(3000)
        flight = dashboard.Flight({k: files[k] for k in ("radio", "inbox", "record")}, files["station"], lambda: T0 + 3000)
        self.server = dashboard.make_server(dashboard.Source(), dashboard.Source(), False, 0, flight=flight)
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
