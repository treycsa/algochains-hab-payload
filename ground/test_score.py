"""Scores a made-up flight whose figures can be worked out by hand (see simulate_flight.py) and then breaks it in many ways."""
import math
import pathlib
import random
import re
import subprocess
import sys
import tempfile
import types
import unittest
import xml.etree.ElementTree as ET
from dataclasses import replace

import beacon
import flight_record
import logs
import packets
import score
import simulate_flight as sim
from places import distance, seen
from score import FAIL, NOT, PASS
from simulate_flight import LAST, T0, Flight, Station, made, record

CLIMB, WHOLE, FAR, WRONG, SILENCE = [r[0] for r in score.RULES["Radio link"]]
MESSAGES, DELAY, ALONE = [r[0] for r in score.RULES["Satellite link"]]
CLOCK, WARMTH, CHART = [r[0] for r in score.RULES["Clock experiment"]]
FOREIGN = beacon.encode(replace(made(3000, 900), alt_cm=1))       # a right checksum, but no beacon of ours
BLIND = {"valid": sim.ALL ^ beacon.FIX, "time": 0, "lat_e7": 0, "lon_e7": 0, "alt_cm": 0}


def judge(f=None, recovered=None, leave=(), edit=None, **given):
    """The score of the flight. leave: inputs that are missing. edit: changes the written files."""
    with tempfile.TemporaryDirectory() as folder:
        files = (f or Flight()).save(folder)
        if edit:
            edit(files)
        files = {name: v for name, v in files.items() if name not in leave}
        return score.Score(score.Flight(**{**files, **given}), recovered)


def line(s, name):
    return next(x for lines in s.lines.values() for x in lines if x.name == name)


def states(s):
    return {x.name: x.state for lines in s.lines.values() for x in lines if x.state != PASS}


def flight(*changes):
    f = Flight()
    for change in changes:
        change(f)
    return f


# ---- ways to change the flight

def deaf(*times):
    return lambda f: f.stations[0].heard.difference_update(*times)


def off(start, end):
    """The station is off from start to end, and at no other time."""
    def change(f):
        s = f.stations[0]
        s.rows[1:3] = [(start, "stop", b""), (end, "start", b"")]
        s.heard = {t for t in sim.TIMES if not start <= t < end}
    return change


def blind(at, to):
    """No GPS fix from second `at` until just before `to`."""
    return lambda f: f.change(range(at, to, 10), **BLIND)


def hang(at, seconds, drift=0):
    """From second `at` on the payload stays at its height for so long, drifting `drift` m/s, and lands that much later."""
    def change(f):
        for t in range(at, LAST + 1, 10):
            way = min(t, 7790 + seconds) - at
            f.change([t], alt_cm=sim.height(max(at, t - seconds)) * 100, lon_e7=made(at, 0).lon_e7 + round(way * drift * 90))
    return change


def below(depth, db):
    """No drift, a station so many metres below sea level and every signal at `db`. The distance is depth + height."""
    def change(f):
        f.change(sim.TIMES, lon_e7=0)
        f.stations[0].place, f.stations[0].snr = (0, 0, -depth), dict.fromkeys(sim.TIMES, db)
    return change


def later(seconds):
    """The balloon leaves so much later, and everything after that comes later too. The beacons keep their times."""
    def change(f):
        for t in sim.TIMES:
            f.change([t], alt_cm=round(100 * sim.height(t - seconds)), lon_e7=min(max(t - seconds, 0), sim.LANDING) * 1400)
    return change


def parachute(f, late=0):
    """A real parachute falls more slowly the thicker the air gets. From 30,250 m at 5990 s it takes until 7812 s to 250 m.
    late: the balloon leaves so many seconds later, and everything after that comes later too."""
    for t in sim.TIMES:
        thin = math.exp(-30_250 / 15_000) + 7 * max(t - late - 5990, 0) / 15_000
        f.change([t], alt_cm=round(100 * max(250, min(sim.height(min(t - late, 5990)), -15_000 * math.log(thin)))))


def sent(times, late=40):
    return lambda f: setattr(f, "sent", {t: late for t in times})


def pulses(lost):
    """The FPGA's packets of these seconds are missing."""
    return lambda f: [p.pop(t, None) for p in f.packets for t in lost]


def restart(at, gap=0):
    """The logger starts again at second `at` with counter 0, and misses what was made in the `gap` seconds after it."""
    def change(f):
        old, packets = f.beacons.pop(), f.packets.pop()
        late = [t for t in old if t >= at + gap]
        f.beacons += [{t: b for t, b in old.items() if t < at}, {t: replace(old[t], counter=n) for n, t in enumerate(late)}]
        f.packets += [{t: r for t, r in packets.items() if t < at}, {t: r for t, r in packets.items() if t >= at + gap}]
        for s in f.stations:
            s.heard -= {t for t in old if at <= t < at + gap}
        f.sent = {t: late for t, late in f.sent.items() if not at <= t < at + gap}
    return change


def first(*times):
    """The first beacon of a start, made before anything was measured."""
    return lambda f: f.change(times, **{**{name: 0 for name in vars(f.beacon(times[0]))}, "valid": beacon.CARD})


def dead(at):
    """The payload has no power from second `at` on."""
    def change(f):
        for part in f.beacons + f.packets:
            for t in [t for t in part if t >= at]:
                del part[t]
        f.stations[0].heard = {t for t in f.stations[0].heard if t < at}
        f.sent = {t: late for t, late in f.sent.items() if t < at}
    return change


def indoors(f):
    """After the flight the payload is switched on in a room for ten minutes. It has no fix there, and no station hears it."""
    f.beacons.append({9000 + 10 * n: replace(made(9000, n), **BLIND) for n in range(60)})
    f.packets.append({})
    first(9000)(f)


def typed(*times):
    """The release entries in the flight record."""
    return lambda f: f.entries.__setitem__(slice(2, 3), [(t, "release", {}) for t in times])


def clock(ahead):
    """Edits the receive log: the station's computer was ahead(second) seconds ahead."""
    def edit(files):
        head, *rows = files["radio"][0].read_text().splitlines()
        rows = [row.split(",", 1) for row in rows]
        files["radio"][0].write_text("\n".join([head, *(f"{float(t) + ahead(float(t) - T0):.3f},{rest}" for t, rest in rows)]) + "\n")
    return edit


class Marks(unittest.TestCase):
    def test_by_hand(self):
        s = judge()
        self.assertEqual((s.flight.launch, s.flight.burst, s.flight.landing, s.flight.top), (T0, T0 + 5990, T0 + 7790, 30250))
        self.assertEqual({x.name: x.value for lines in s.lines.values() for x in lines}, {
            CLIMB: "100.0%", WHOLE: "87.7%", FAR: "121.4 km", WRONG: "0 wrong of 804", SILENCE: "10 s",
            MESSAGES: "26, 4 of them made above 25 km", DELAY: "40 s", ALONE: "3 in 16.0 min",
            CLOCK: "100.0%", WARMTH: "-20.00 to 20.00 °C", CHART: "7,790 samples"})
        self.assertEqual(line(s, CLIMB).how, "600 of 600 beacons. The card holds 600 of them.")
        self.assertEqual(line(s, WHOLE).how, "684 of 780 beacons. The card holds 780 of them.")
        self.assertEqual((states(s), s.intact, s.verdict, s.flight.notes, len(s.remarks())), ({}, True, "FULL SUCCESS", [], 1))

    def test_the_first_lines_of_the_report(self):
        text = judge().report(True)
        self.assertEqual(text[: text.index("## Radio link: met")], "# Flight score: FULL SUCCESS\n\n"
                         "**SIMULATED DATA. Nothing on this page was measured.**\n\n"
                         "Every mark was met, and the payload rose to 30 km and came back with its log intact.\n\n"
                         "- Launch: 2027-01-15 08:00:00 UTC\n- Burst: 1:39:50 later\n"
                         "- Landing: 2:09:50 later. The height known for that time is 50 m below the launch site\n"
                         "- These times are good to a few seconds, so each share below can be a beacon or two off\n"
                         "- Greatest height: 30,250 m, target 30,000 m. Positions at or above that: 6\n"
                         "- Payload: came back. Its log is intact: the card holds every beacon of the flight\n\n")

    def check(self, name, on, beyond, value, worse):
        """Exactly on the mark passes, one step further fails, and the figure never looks better than it is."""
        s = judge(flight(*on))
        self.assertEqual((line(s, name).state, line(s, name).value), (PASS, value))
        s = judge(flight(*beyond))
        self.assertEqual((line(s, name).state, line(s, name).value), (FAIL, worse))
        return s

    def test_climb(self):
        """600 beacons in the climb, 540 are enough. That also leaves 624 of 780, which is 80%."""
        for name, worse in (CLIMB, "89.8%"), (WHOLE, "79.9%"):
            s = self.check(name, [deaf(range(10, 610, 10))], [deaf(range(10, 620, 10))],
                           "90.0%" if name == CLIMB else "80.0%", worse)
        self.assertEqual(states(s), {CLIMB: FAIL, WHOLE: FAIL})
        self.assertEqual((s.verdict, s.met("Radio link"), s.met("Satellite link")), ("PARTIAL SUCCESS", False, True))

    def test_fall_counts_only_for_the_whole_flight(self):
        s = judge(flight(deaf(range(6110, 6300, 10), range(7260, 7800, 10))))
        self.assertEqual((line(s, CLIMB).value, line(s, WHOLE).value, line(s, WHOLE).state), ("100.0%", "78.3%", FAIL))      # 611 of 780

    def test_distance_mark(self):
        """Straight up from 69,750 m below sea level to 30,250 m above it are 100 km. A beacon from there is enough, however weak."""
        for db in -20, -23.5:
            s = self.check(FAR, [below(69750, db)], [below(69749, db)], "100.0 km", "99.999 km, signal for 99.999 km")
        self.assertIn(" 100 km takes 0.0 dB.", line(s, FAR).how)
        self.assertNotIn(" 100 km takes", line(judge(), FAR).how)

    def test_signal_to_spare(self):
        """60 km at the top. Of the 133 beacons from 54 km on the middle one is from 57 km, and 4.88 dB more take that to 100 km."""
        there = "Straight line from the station of receive log 1 to the payload when it made a beacon that was received there. " \
                "Of the 133 beacons made at nine tenths of that or more, "
        near, far = "60.0 km, signal for 100 km or more", "60.0 km, signal for 98.5 km"
        s = self.check(FAR, [below(29750, -15)], [below(29750, -15.25)], near, far)
        self.assertEqual(line(s, FAR).how, there + "the middle one had 4.3 dB to spare by the radio "
                         "chip's own, uncalibrated estimate. 100 km takes 4.4 dB. That station stood 30 km from the launch site.")
        # A lost one has nothing to spare. The strength of the rest does not make up for that.
        s = self.check(FAR, [below(29750, 9), deaf(range(4790, 5450, 10))], [below(29750, 9), deaf(range(4790, 5460, 10))], near,
                       "60.0 km, signal for 60.0 km")
        self.assertIn(there + "half or more were lost. 100 km takes 4.4 dB.", line(s, FAR).how)
        # Of an even number the weaker one of the two in the middle counts. These are 130 beacons, from 4810 s on.
        self.check(FAR, [below(29200, 9), deaf(range(4810, 5450, 10))], [below(29200, 9), deaf(range(4810, 5460, 10))],
                   "59.5 km, signal for 100 km or more", "59.5 km, signal for 59.5 km")

    def test_signal_while_the_position_was_not_known(self):
        """No fix from 3000 to 4890 s, which is from 45.0 to 54.5 km. Nine tenths of the greatest distance are 54 km."""
        def strong(f):
            f.stations[0].snr.update(dict.fromkeys(range(3000, 4900, 10), 9))
        x = line(judge(flight(below(29750, -15.5), strong, blind(3000, 4900))), FAR)
        self.assertEqual(x.state, FAIL)                                  # what was received then can have come from nearer by
        self.assertIn(" Of the 122 beacons made at nine tenths of that or more, the middle one had 4", x.how)
        x = line(judge(flight(below(29750, 9), deaf(range(3000, 4900, 10)), blind(3000, 4900))), FAR)
        self.assertEqual(x.state, FAIL)                                  # and what was lost then can have been there
        self.assertIn(" Of the 312 beacons made at nine tenths of that or more, half or more were lost.", x.how)

        def mixed(f):                                                    # -19 dB for 71 beacons before that, and 9 dB for 51 others
            f.stations[0].snr.update({t: -19 if t < 5000 else -15 for t in (*range(3500, 5000, 10), *range(5400, 6100, 10))})
        x = line(judge(flight(below(29750, 9), mixed, blind(5400, 6100))), FAR)
        self.assertEqual((x.state, x.value), (FAIL, "57.0 km, signal for 96.9 km"))    # the closer one of the two places, 54.5 km

    def test_payload_beside_the_station(self):
        s = judge(flight(deaf(range(10, LAST + 1, 10))))                 # only what it sent on the ground was received
        self.assertEqual((line(s, FAR).state, line(s, FAR).value), (FAIL, "0.0 km, signal for 0.0 km"))

    def test_signal_while_the_station_was_off(self):
        """What it cannot have heard says nothing about the signal: 120 beacons are left of 251 from 48.6 km on."""
        for change, state, words in ((off(4800, 6110), PASS, "Of the 120 beacons made at nine tenths of that or more, the middle one"),
                                     (deaf(range(4800, 6110, 10)), FAIL, "Of the 251 beacons made at nine tenths of that or more, half")):
            s = judge(flight(below(29750, 9), change))
            self.assertEqual((line(s, FAR).state, line(s, FAR).value[:21]), (state, "54.0 km, signal for 5" if state == FAIL else
                                                                              "54.0 km, signal for 1"))
            self.assertIn(words, line(s, FAR).how)

        # It hears nothing after its stop. Then only its own clock says how long it was off, so no more than 20 minutes count.
        for stop, start, heard, state, n in ((4000, 6500, (), FAIL, 211), (4000, 6500, (8000,), PASS, 101), (4000, 5200, (), FAIL, 211),
                                             (4500, 5700, (), PASS, 161)):
            s = judge(flight(below(29750, 9), off(stop, start), deaf(set(range(start, LAST + 1, 10)) - set(heard))))
            self.assertEqual((line(s, FAR).state, f" Of the {n} beacons" in line(s, FAR).how), (state, True), line(s, FAR).how)
        # Nor does a beacon without a date tell more about that clock.
        s = judge(flight(below(29750, 9), off(4000, 6500), deaf(set(range(6500, LAST + 1, 10)) - {8000}), blind(8000, 8010)))
        self.assertEqual((line(s, FAR).state, " Of the 211 beacons" in line(s, FAR).how), (FAIL, True), line(s, FAR).how)

    def test_signal_before_the_first_position(self):
        """The payload has its first fix in the air. What was received before that can have come from beside the station."""
        def strong(f):
            f.stations[0].snr.update(dict.fromkeys((*range(-600, 4900, 10), *range(6110, 7800, 10)), 9))
        for changes, n in ([blind(-600, 4900)], 122), ([blind(-600, 4900), blind(6110, 8400)], 121):     # and after its last fix
            x = line(judge(flight(below(29750, -15.5), strong, *changes)), FAR)
            self.assertEqual(x.state, FAIL)
            self.assertIn(f" Of the {n} beacons made at nine tenths of that or more, the middle one had ", x.how)
        x = line(judge(flight(below(29750, 9), blind(6110, 8400), deaf(range(6110, 8400, 10)))), FAR)
        self.assertEqual(x.state, FAIL)                                  # what was lost after its last fix can have been there
        self.assertIn(" made at nine tenths of that or more, half or more were lost.", x.how)

    def test_signal_at_two_receivers(self):
        """Two at one place are one station: the better reception counts. One at another place says nothing about the first."""
        def second(place, db, stopped=()):
            def change(f):
                s = Station()
                s.place, s.snr, s.heard = place, dict.fromkeys(sim.TIMES, db), set(sim.TIMES)
                s.rows = s.rows[:1] + [(t, kind, b"") for t, kind in stopped] + s.rows[-1:]
                s.heard -= {t for t in sim.TIMES if stopped and stopped[0][0] <= t < stopped[1][0]}
                f.stations.append(s)
            return change
        here, gone = (0, 0, -29750), deaf(range(4790, 5460, 10))
        for more, state in (([below(29750, 9), gone, second(here, 9)], PASS), ([below(29750, 9), gone, second((0, 0, 0), 9)], FAIL),
                            ([below(29750, -16), second(here, -15)], PASS), ([below(29750, -16), second((0, 0, 0), 9)], FAIL),
                            ([below(29750, -15), second(here, -16)], PASS),
                            # one of the two was on all the time, so what is missing was lost
                            ([below(29750, 9), off(4800, 6110), second(here, 9), lambda f: f.stations[1].heard.difference_update(
                                range(4800, 6110, 10))], FAIL),
                            ([below(29750, 9), off(4800, 6110), second(here, 9, ((4700, "stop"), (6200, "start")))], PASS),
                            ([below(29750, 9), off(4800, 6110), second((0, 0, 0), 9)], PASS)):       # the other one was not off
            self.assertEqual(line(judge(flight(*more)), FAR).state, state, len(more))

    def test_signal_that_the_log_does_not_say(self):
        def blank(files):
            log = files["radio"][0]
            log.write_text(log.read_text().replace(",-5.25,", ",,"))
        s = judge(flight(below(29750, -5.25)), edit=blank)
        self.assertEqual((line(s, FAR).state, line(s, FAR).how), (NOT, "The receive log does not say how strong the signal was."))
        s = judge(edit=blank)
        self.assertEqual((line(s, FAR).state, line(s, FAR).value), (PASS, "121.4 km"))
        self.assertTrue(line(s, FAR).how.endswith("that was received there. That station stood less than 1 km from the launch site."))
        for db, state in (-15, PASS), (-16, FAIL):                       # the rows that say it decide
            s = judge(flight(below(29750, db), lambda f: f.stations[0].snr.update(dict.fromkeys(range(4790, 5800, 10), -5.25))), edit=blank)
            self.assertEqual(line(s, FAR).state, state)
            self.assertIn("Of the 32 beacons", line(s, FAR).how)

    def test_payload_that_flew_on(self):
        """Nothing came from beyond 98 km, although it flew to 121 km."""
        s = judge(flight(deaf(range(6110, 7800, 10))))                                    # 0.854 degrees and 24,450 m up
        self.assertEqual((line(s, FAR).state, line(s, FAR).value), (FAIL, "98.3 km, signal for 98.3 km"))
        self.assertIn("Of the 144 beacons made at nine tenths of that or more, half or more were lost.", line(s, FAR).how)
        s = judge(flight(deaf(range(6110, 7800, 10)), sent([7780], 4)), leave=["card"], recovered=True)     # only a message says where to
        self.assertEqual(line(s, FAR).value, "98.3 km, signal for 98.3 km")

    def test_packet_without_a_new_position(self):
        """It counts for the distance with the closer one of the two positions around it, if they are at most 2 minutes apart."""
        def old(f):                                                      # it repeats the last position
            f.change([6150], **{k: getattr(made(6090, 0), k) for k in ("valid", "time", "lat_e7", "lon_e7", "alt_cm")})

        def closer(f):                                                   # the payload flies towards this station
            f.stations[0].place = 0, 3, 0
        late = range(6160, 9000, 10)
        for start, more, km in ((3000, [blind(6100, 6210)], "98.3 km"), (3000, [blind(6100, 6210), old], "98.3 km"),
                                (3000, [blind(6100, 6220)], "49.0 km"), (3000, [blind(6100, 7800)], "49.0 km"),
                                (-600, [blind(6100, 6210), closer], "238.3 km")):
            s = judge(flight(*more, deaf(range(start, 6150, 10), late)))
            self.assertEqual(line(s, FAR).value.split(",")[0], km, (start, len(more)))
        s = judge(flight(blind(6100, 6220), deaf(range(-600, 6150, 10), late)))
        self.assertEqual((line(s, FAR).state, line(s, FAR).how), (NOT, "No beacon was received from a known position."))

    def test_only_new_positions_count_for_the_distance(self):
        for leave in [], ["card"]:
            s = judge(flight(lambda f: f.change([3000], time=T0 + 2975, lon_e7=30_000_000)), leave=leave, recovered=True)
            self.assertEqual(line(s, FAR).value, "121.4 km")

    def test_one_wrong_position_decides_nothing(self):
        """2,000 km too far, or in space: one or two fixes that do not fit the ones around them are not used. Nor is a wrong height."""
        for leave in [], ["card"]:
            for wrong in {"lon_e7": 180_000_000}, {"lat_e7": -30_000_000}, {"alt_cm": 90_000_000}:
                for times, none in ([3000], []), ([3000, 3010], []), ([3000, 3020], [3010]):
                    s = judge(flight(lambda f: f.change(times, **wrong), lambda f: f.change(none, **BLIND)), leave=leave, recovered=True)
                    self.assertEqual((line(s, FAR).value, s.flight.top), ("121.4 km", 30250), (wrong, times))
        low = list(range(100, 1000, 100))
        s = judge(flight(sent(low + [4800]), lambda f: f.change([4800], alt_cm=2_510_000)))              # 800 m too high
        self.assertEqual((line(s, MESSAGES).state, line(s, MESSAGES).value), (FAIL, "10, 0 of them made above 25 km"))
        s = judge(flight(lambda f: f.change([7500], lon_e7=f.beacon(7500).lon_e7 + 450_000)))            # only 5 km too far
        self.assertEqual(line(s, FAR).value, "121.4 km")

    def test_wrong_height_after_an_outage(self):
        """The flight ends at 24 km. Nothing shows that the first fix after five minutes is 2 km too high, but it does not make a mark."""
        def low(f):
            for t in sim.TIMES:
                f.change([t], alt_cm=min(f.beacon(t).alt_cm, 2_400_000))
        s = judge(flight(low, blind(5010, 5310), lambda f: f.change([5310], alt_cm=2_600_000), sent(range(30, LAST, 240))))
        self.assertEqual((line(s, MESSAGES).state, line(s, MESSAGES).value), (FAIL, "32, 0 of them made above 25 km"))
        self.assertEqual(line(s, SILENCE).how, "The payload was never seen above 25 km.")

    def test_place_of_the_station_typed_wrong(self):
        """What is far below the horizon cannot be right. Any other mistake shows only in the distance from the launch site."""
        for lon, value in (-6, "788.9 km"), (-7, ""), (100, ""):         # the horizon is at 788 km, and 50 km more are allowed
            s = judge(stations=[(0, lon, 300)])
            self.assertEqual((line(s, FAR).state, line(s, FAR).value), (PASS if value else NOT, value), lon)
        self.assertEqual(line(s, FAR).how, "The place of the station of receive log 1 cannot be right: the payload would have been heard "
                         "from 9,772 km, far below the horizon.")
        s = judge(stations=[(1, 0, 300)])
        self.assertTrue(line(s, FAR).how.endswith(" That station stood 111 km from the launch site."), line(s, FAR).how)
        s = judge(flight(blind(-600, 310)), leave=["record"])            # nobody knows where that was
        self.assertNotIn("from the launch site", line(s, FAR).how)

    def test_distance(self):
        a, b = 6378137, 6356752.314245
        self.assertAlmostEqual(distance((0, 0, 0), (0, 1, 0)), 2 * a * math.sin(math.radians(0.5)), 5)
        self.assertAlmostEqual(distance((0, 0, 0), (90, 0, 0)), math.hypot(a, b), 3)
        self.assertAlmostEqual(distance((90, 0, 1000), (-90, 0, 500)), 2 * b + 1500, 3)

    def test_apart(self):
        """Metres to the north, to the east and up, also at 60 degrees north and across the 180th meridian."""
        def m(lat, lon, up=0):
            return score.Made(0, beacon.Beacon(lat_e7=round(lat * 1e7), lon_e7=round(lon * 1e7), alt_cm=100 * up))
        for a, b, want in (((0, 0, 9), (0.001, 0.001, 2), (111.2, 111.2, -7)), ((60, 10), (59.999, 10.001), (-111.2, 55.6, 0)),
                           ((0, 179.9995), (0, -179.9995), (0, 111.2, 0)), ((0, -179.9995), (0, 179.9995), (0, -111.2, 0))):
            for got, value in zip(score.apart(m(*a), [m(*b)]), want):
                self.assertAlmostEqual(got, value, delta=0.1)

    def test_directions(self):
        # published lengths of a degree
        for place, to, want in [((0, 0, 0), (0, 0.001, 0), (111.32, 0, 0)), ((0, 0, 0), (-0.001, 0, 0), (0, -110.57, 0)),
                                ((45, 45, 0), (45, 45, 500), (0, 0, 500)), ((-45, 179.9995, 10), (-45, -179.9995, 10), (78.85, 0, 0)),
                                ((60, -170, 0), (60.001, -170, 0), (0, 111.41, 0)), ((60, 100, 0), (60, 99.999, 0), (-55.80, 0, 0))]:
            for got, value in zip(seen(place, to), want):
                self.assertAlmostEqual(got, value, 2)

    def test_wrong_packet(self):
        def foreign(f):
            f.stations[0].rows.append((3003, "good", FOREIGN))
        s = judge(flight(foreign))
        self.assertEqual((line(s, WRONG).state, line(s, WRONG).value, line(s, CLIMB).value), (FAIL, "1 wrong of 805", "100.0%"))
        ours = beacon.encode(made(3000, 360))
        for bad in b"\0", ours[:-1], ours[:-1] + bytes([ours[-1] ^ 1]), ours + b"\0", ours + ours:
            s = judge(flight(lambda f: f.stations[0].rows.append((3003, "good", bad))))
            self.assertEqual((line(s, WRONG).state, line(s, WRONG).value), (FAIL, "1 wrong of 805"))

    def test_rejected_packets_do_not_count(self):
        def noise(f):
            f.stations[0].rows += [(3003, "bad_crc", FOREIGN), (3004, "no_crc", FOREIGN), (3005, "not_ours", b"hello")] * 2
        s = judge(flight(noise))
        self.assertEqual((states(s), line(s, WRONG).value), ({}, "0 wrong of 804"))
        self.assertIn("Rejected and not counted: 2 with a wrong checksum, 2 without a checksum, 2 not from us.", line(s, WRONG).how)
        self.assertIn("804 packets are the same on the card, byte for byte.", line(s, WRONG).how)

    def test_silence(self):
        """Above 25 km from 4940 to 6095 s. Two minutes from the burst at 5990 s do not count."""
        self.check(SILENCE, [deaf(range(4960, 5250, 10))], [deaf(range(4960, 5260, 10))], "300 s", "310 s")
        self.check(SILENCE, [deaf(range(5700, 6200, 10))], [deaf(range(5690, 6200, 10))], "300 s", "310 s")
        self.check(SILENCE, [deaf(range(0, 5240, 10))], [deaf(range(0, 5250, 10))], "300 s", "310 s")     # it enters at 4940
        self.assertEqual(line(judge(flight(deaf(range(4300, 4940, 10)))), SILENCE).value, "10 s")         # below 25 km

        def higher(by):
            return lambda f: f.beacons[0].update([(t, replace(b, alt_cm=b.alt_cm + 100 * by)) for t, b in f.beacons[0].items()])
        s = judge(flight(higher(-25), deaf(range(0, 5250, 10))))         # it enters at 4945
        self.assertEqual(line(s, SILENCE).value, "305 s")
        s = judge(flight(higher(5000), deaf(range(5990, 6200, 10))))     # it leaves at 6195, 85 s after the two minutes
        self.assertEqual(line(s, SILENCE).value, "95 s")

    def test_messages(self):
        low = list(range(100, 1000, 100))
        enough = [sent(low + [4950])], "10, 1 of them made above 25 km"
        for beyond, worse in ((sent(low[1:] + [4950]), "9, 1"), (sent(low + [4940]), "10, 0"), (sent(low + [4950], 4000), "9, 0")):
            self.check(MESSAGES, enough[0], [beyond], enough[1], worse + " of them made above 25 km")
        late = judge(flight(sent([-300, -10, *low, 4950, 7790, 8000])))
        self.assertEqual(line(late, MESSAGES).value, "10, 1 of them made above 25 km")                    # not from the ground
        blind = judge(flight(sent(low + [4950]), lambda f: f.change([500], **BLIND)))
        self.assertEqual(line(blind, MESSAGES).value, "9, 1 of them made above 25 km")                    # one without a position

    def test_percentages_are_not_rounded_across_the_mark(self):
        def slots(got, of):
            return types.SimpleNamespace(logs=[1], launch=0, on_card=True, slots=[(t, types.SimpleNamespace(heard=t < got, card=True))
                                                                                  for t in range(of)])
        for got, result in (9000, (PASS, "90.0%")), (8999, (FAIL, "89.99%")), (8995, (FAIL, "89.95%")):
            self.assertEqual(score.delivery(slots(got, 10_000), 20_000, 90)[:2], result)

    def test_delay(self):
        times = range(100, 1300, 100)
        self.check(DELAY, [sent(times, 300)], [sent(times, 301)], "300 s", "301 s")

        def two(f):                                                      # one came after the landing, and two were made after it
            f.sent = {100: 10, 200: 300, 300: 301, 400: 9000, 7790: 9000, 8000: 9000}
        s = judge(flight(two))
        self.assertEqual((line(s, DELAY).state, line(s, DELAY).value), (FAIL, "300.5 s"))

    def test_time_alone(self):
        """The log says when a beacon was received: 1.25 s after its GPS time. That is taken off its other times too."""
        self.check(ALONE, [off(6300, 7200)], [off(6300, 7199)], "3 in 15.0 min", "3 in 14.98 min")
        self.check(ALONE, [off(6300, 7200), sent([6310])], [off(6300, 7200), sent([6290])], "1 in 15.0 min", "0 in 15.0 min")
        self.check(ALONE, [off(6300, 7200), sent([7100], 98)], [off(6300, 7200), sent([7100], 99)], "1 in 15.0 min", "0 in 15.0 min")
        s = judge(flight(off(7000, 8200)))                                                                # 790 s before the landing
        self.assertEqual((line(s, ALONE).state, line(s, ALONE).value), (FAIL, "2 in 13.2 min"))
        self.assertIn("It ended 409 s after the landing.", line(s, ALONE).how)

    def test_clock(self):
        """7,790 s of flight: 7,011 are 90%."""
        self.check(CLOCK, [pulses(range(1, 780))], [pulses(range(1, 781))], "90.0%", "89.99%")
        for flags in 1, 2, 8:
            def bad(f):
                f.packets[0].update({t: replace(record(t), flags=flags) for t in range(1, 1000)})
                for t in range(10, 1000, 10):
                    f.change([t], fpga_flags=flags)
            self.assertIn("6,791 of 7,790 s", line(judge(flight(bad)), CLOCK).how)

    def test_temperatures(self):
        """The coldest beacon is the one at the burst. Its samples are the ones nearer to it than to its neighbours."""
        self.assertEqual(line(judge(flight(pulses(range(5970, 5990)))), WARMTH).state, PASS)
        s = judge(flight(pulses(range(5980, 6000))))
        self.assertEqual((line(s, WARMTH).state, line(s, WARMTH).value), (FAIL, "-19.93 to 20.00 °C"))
        s = judge(flight(pulses(range(0, 10)), pulses(range(7780, 7791))))
        self.assertEqual((line(s, WARMTH).state, line(s, WARMTH).value), (FAIL, "-20.00 to 19.93 °C"))
        s = judge(flight(lambda f: f.change([*range(-600, 0, 10), *range(7800, 8400, 10)], board_cc=3500)))
        self.assertEqual(line(s, WARMTH).state, PASS)                    # the ground does not belong to the flight

    def test_missing_temperatures(self):
        """Below -40 °C the payload sends no reading. Then the range of those that are left says nothing."""
        def numb(start, end):
            return lambda f: f.change(range(start, end, 10), valid=sim.ALL ^ beacon.BOARD, board_cc=0)
        s = judge(flight(numb(5700, 5990)))
        self.assertEqual((line(s, WARMTH).state, line(s, WARMTH).value), (NOT, "-20.00 to 20.00 °C"))
        self.assertIn("The readings of the flight go from -20.00 to 20.00 °C.", line(s, WARMTH).how)
        self.assertIn("But there is none for 300 s, and the payload sends none under -40 °C.", line(s, WARMTH).how)
        self.assertEqual(states(judge(flight(numb(5700, 5750)))), {})                                     # 60 s without one
        for start, end in (5700, 5760), (0, 70), (7730, LAST + 1):
            self.assertEqual(states(judge(flight(numb(start, end)))), {WARMTH: NOT}, start)
        s = judge(flight(numb(100, 3000), pulses(range(5980, 6000))))    # what is known is enough for a FAIL
        self.assertEqual(line(s, WARMTH).state, FAIL)
        self.assertEqual(line(judge(flight(numb(-600, LAST + 1))), WARMTH).how, "There are no temperatures.")

    def test_height(self):
        for top, verdict, text in (3_000_000, "FULL SUCCESS", "30,000 m"), (2_999_990, "PARTIAL SUCCESS", "29,999.9 m"):
            def lower(f):
                for t, b in f.beacons[0].items():
                    f.beacons[0][t] = replace(b, alt_cm=min(b.alt_cm, top))
            f_ = flight(lower)
            s, f_ = judge(f_), f_.beacons[0]
            self.assertEqual((s.verdict, states(s), s.flight.burst), (verdict, {}, T0 + 5990))
            self.assertIn(f"Greatest height: {text}, target 30,000 m. Positions at or above that: "
                          f"{sum(b.alt_cm >= 3_000_000 for b in f_.values())}\n", s.report())
        self.assertIn("Missing for full success: a height of 30 km.", s.why)

        def wrong(f):                                                    # one wrong height at 29,970 m does not make 30 km
            for t, b in f.beacons[0].items():
                f.beacons[0][t] = replace(b, alt_cm=min(b.alt_cm, 2_997_000) + 40_000 * (t == 5960))
        self.assertEqual(judge(flight(wrong)).verdict, "PARTIAL SUCCESS")

    def test_figure(self):
        for value, digits, text in (89.99999, 1, "89.99999"), (90, 1, "90.0"), (89.94, 1, "89.9"), (1234.5, 0, "1,234"):
            self.assertEqual(score.figure(value, lambda v: v >= 90, digits), text)


class Verdicts(unittest.TestCase):
    def test_partial_by_radio(self):
        s = judge(flight(sent([5130] + list(range(100, 900, 100)))))
        self.assertEqual((s.verdict, states(s)), ("PARTIAL SUCCESS", {MESSAGES: FAIL, ALONE: FAIL}))
        self.assertIn("the radio link met every mark", s.why)
        self.assertIn("messages in the flight, messages while the radio station was off", s.why)

    def test_partial_by_satellite(self):
        s = judge(flight(deaf(range(0, 5000, 10))))
        self.assertEqual((s.verdict, states(s)), ("PARTIAL SUCCESS", {CLIMB: FAIL, WHOLE: FAIL}))
        self.assertIn("the satellite link met every mark", s.why)

    def test_no_link(self):
        s = judge(flight(deaf(range(0, 5000, 10)), sent([])))
        self.assertEqual((s.verdict, s.recovered), ("FAILURE", True))
        self.assertIn("no link met all its marks", s.why)

    def test_lost(self):
        s = judge(leave=["card"], recovered=False)
        self.assertEqual((s.verdict, s.why, s.met("Satellite link")), ("FAILURE", "The payload was lost.", True))
        self.assertEqual(judge(recovered=False).verdict, "FAILURE")

    def test_say_whether_it_came_back(self):
        with self.assertRaisesRegex(SystemExit, "--recovered"):
            judge(leave=["card"])

    def test_missing_inputs(self):
        """What was not measured never counts as met."""
        radio, satellite, clock = [CLIMB, WHOLE, FAR, WRONG, SILENCE], [MESSAGES, DELAY, ALONE], [CLOCK, WARMTH, CHART]
        for leave, missing in ((["card"], clock), (["radio"], [*radio, ALONE]), (["inbox"], satellite),
                               (["record"], [ALONE]), (["stations"], [FAR]), (["card", "radio"], [*radio, ALONE, *clock]),
                               (["card", "radio", "record"], [*radio, *satellite, *clock]),
                               (["card", "radio", "inbox", "record"], [*radio, *satellite, *clock])):
            with self.subTest(leave=leave):
                s = judge(leave=leave, recovered=True)
                self.assertEqual(states(s), dict.fromkeys(missing, NOT))
                self.assertNotIn("FULL", s.verdict)
                self.assertEqual(s.intact, "card" not in leave)
        for more in {}, {"launch": T0, "landing": T0 + 7790}:            # the messages alone do not show the launch
            s = judge(leave=["card", "radio"], recovered=True, **more)
            self.assertEqual((line(s, MESSAGES).value, line(s, ALONE).state), ("26, 4 of them made above 25 km", NOT))

    def test_without_card(self):
        """The counters and the time say how many beacons were made, also before the first one and after the last one that was heard."""
        s = judge(flight(deaf(range(10, 620, 10))), leave=["card"], recovered=True)
        self.assertEqual((line(s, CLIMB).state, line(s, CLIMB).value), (FAIL, "89.8%"))
        s = judge(leave=["card"], recovered=True)
        self.assertEqual((s.flight.launch, s.flight.landing, line(s, WHOLE).value, s.verdict), (T0, T0 + 7790, "87.7%", "PARTIAL SUCCESS"))
        self.assertIn("There is no card to compare with.", line(s, WRONG).how)
        rest = " beacons. Without a card, their counters and one every 10 s say how many were made."
        s = judge(flight(deaf(range(-600, 300, 10))), leave=["card", "inbox"], recovered=True)
        self.assertEqual((line(s, WHOLE).state, line(s, WHOLE).how), (PASS, "654 of 780" + rest))
        s = judge(flight(deaf(range(7500, 7800, 10))), leave=["card", "inbox"], recovered=True)
        self.assertEqual(line(s, WHOLE).how, "655 of 781" + rest)        # its landing is worked out to 10 s
        for lost, result in (6250, (PASS, "625 of 780" + rest)), (6230, (FAIL, "623 of 780" + rest)):
            s = judge(flight(deaf(range(lost, 9000, 10))), leave=["card", "inbox"], recovered=True, landing=T0 + 7790)
            self.assertEqual((line(s, WHOLE).state, line(s, WHOLE).how), result)


    def test_card_that_stayed_on_the_ground(self):
        """The logger stopped before the launch. Then the card says nothing about the flight, and not that the payload came back."""
        def early(f):
            f.unsaved = set(range(0, LAST + 1, 10))
        with self.assertRaisesRegex(SystemExit, "There is no card of this flight. Say with --recovered yes or --recovered no"):
            judge(flight(early))
        s = judge(flight(early), recovered=True)
        self.assertEqual((s.verdict, line(s, WHOLE).how, s.intact),
                         ("PARTIAL SUCCESS", "684 of 780 beacons. The card holds 0 of them.", False))

    def test_card_of_another_flight(self):
        def other(f):
            f.beacons[0] = {t: replace(b, time=b.time - 86_400) for t, b in f.beacons[0].items()}
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
            files = Flight().save(one) | {"card": flight(other).save(two)["card"]}
            s = score.Score(score.Flight(**files), True)
        self.assertIn("None of the received beacons is on this card. Is it the card of this flight?", s.report())
        self.assertNotEqual(s.verdict, "FULL SUCCESS")


class Moments(unittest.TestCase):
    """When the payload left the ground, burst and landed. Everything else counts from launch to landing."""

    def test_hang(self):
        """An updraft holds the payload at 3 km for a while. That is no landing, whether the wind carries it on or not."""
        for seconds, drift in (70, 0), (120, 0), (250, 0), (500, 15.6):
            s = judge(flight(hang(7520, seconds, drift)))
            self.assertEqual((s.flight.landing, s.flight.notes), (T0 + 7790 + seconds, []), seconds)
        s = judge(flight(hang(6590, 400)))                               # at 12 km even if nothing moves it
        self.assertEqual(s.flight.landing, T0 + 8190)

    def test_lies(self):
        def p(*rows):
            return [score.Made(t, beacon.Beacon(beacon.FIX, time=t, lon_e7=round(east * 90), alt_cm=100 * up)) for t, east, up in rows]
        still = [(t, 0, 500) for t in range(0, 70, 10)]
        self.assertTrue(score.lies(p(*still), 0, 1))
        self.assertTrue(score.lies(p(*still), 6, -1))
        self.assertFalse(score.lies(p(*still[:6]), 0, 1))                # only 50 s
        self.assertFalse(score.lies(p((0, 0, 500), (300, 0, 500), (600, 0, 500)), 0, 1))                  # three are too few
        self.assertTrue(score.lies(p((0, 0, 500), (300, 0, 500), (600, 0, 500), (900, 0, 500)), 0, 1))
        self.assertFalse(score.lies(p((0, 0, 500), (300, 0, 500), (600, 0, 460), (900, 0, 100)), 0, 1))
        for side, up, state in (99, 0, True), (101, 0, False), (0, 30, True), (0, 31, False), (-101, 0, False), (0, -31, False):
            self.assertEqual(score.lies(p((0, 0, 500), *[(t, side, 500 + up) for t in range(10, 70, 10)]), 0, 1), state, (side, up))
        for wrong, state in (3, True), (4, False):                       # so many positions of 31 that are far too low
            rows = [(t, 0, 500 - 200 * (100 <= t < 100 + 10 * wrong)) for t in range(0, 310, 10)]
            self.assertEqual(score.lies(p(*rows), 0, 1), state)

    def test_no_fix_at_the_landing(self):
        """The moment is worked out from the fall before it."""
        for start, end, told in (7750, 7900, True), (7700, 7850, True), (7600, 8000, True), (7820, 8000, False), (7800, 7840, False):
            s = judge(flight(parachute, blind(start, end)))
            self.assertAlmostEqual(s.flight.landing - T0, 7812, delta=5, msg=f"{start} to {end}")
            self.assertEqual(states(s), {})
            self.assertEqual("around the landing. Its moment is worked out from the fall before that." in s.report(), told)
        s = judge(flight(parachute, blind(6600, 8000)))                  # from 12 km on
        self.assertIsNone(s.flight.landing)
        self.assertEqual(line(s, WHOLE).how, "The landing was not seen. Give it with --landing.")
        self.assertIn("around the landing, and those before and after that do not tell when it was.", s.report())

    def test_it_leaves_and_lands_between_two_beacons(self):
        """The one before that was made on the ground and does not count. With it, 540 of 600 would be a PASS."""
        s = judge(flight(later(4), deaf(range(1000, 1600, 10))))
        self.assertEqual(s.flight.launch, T0 + 4)
        self.assertAlmostEqual(s.flight.landing, T0 + 7794, delta=0.2)
        self.assertEqual((line(s, CLIMB).state, line(s, CLIMB).value), (FAIL, "89.98%"))
        self.assertIn("539 of 599 beacons.", line(s, CLIMB).how)

    def test_no_fix_at_the_launch(self):
        for start, end in (-50, 100), (-200, 300), (0, 60), (-20, 20), (0, 10):
            s = judge(flight(blind(start, end)))
            self.assertAlmostEqual(s.flight.launch - T0, 0, delta=10 if end - start < 20 else 1, msg=f"{start} to {end}")
            self.assertEqual(states(s), {})
        s = judge(flight(blind(-50, 100), lambda f: f.change([110], alt_cm=88_000)))                      # 30 m too high
        self.assertAlmostEqual(s.flight.launch - T0, 0, delta=1)
        s = judge(flight(blind(-50, 700)))                               # up to 3,800 m
        self.assertIn("There was no position for 760 s around the launch, and those before and after that do not tell when it was.",
                      s.report())
        self.assertIn("Its time is taken from the flight record.", s.report())
        s = judge(flight(blind(-50, 700)), leave=["record"])
        self.assertEqual((s.flight.launch, line(s, CLIMB).how), (None, "The launch was not seen. Give it with --launch."))

    def test_one_wrong_height_on_the_ground(self):
        for up in 400, -400, -5000, 5000:
            s = judge(flight(*[lambda f, t=t: f.change([t], alt_cm=100 * (250 + up)) for t in (-200, -30, 7800, 7900, 8390)]))
            self.assertEqual((s.flight.launch, s.flight.landing, states(s)), (T0, T0 + 7790, {}), up)

    def test_carried_away_after_the_landing(self):
        s = judge(flight(lambda f: f.change(range(7900, LAST + 1, 10), alt_cm=35_000)))
        self.assertEqual((s.flight.landing, states(s)), (T0 + 7790, {}))

    def test_it_sinks_after_the_release(self):
        """A minute later it is no higher than after 10 s, so its speed does not tell when it left. The last beacon on the ground does."""
        s = judge(flight(lambda f: f.change([10], alt_cm=35_000), lambda f: f.change(range(20, 110, 10), alt_cm=34_000)))
        self.assertEqual((s.flight.launch, states(s)), (T0, {}))

    def test_what_is_no_launch_and_no_landing(self):
        def lost(*times):                                                # nobody has these
            def change(f):
                gone = {t for some in times for t in some}
                f.unsaved |= gone
                f.stations[0].heard -= gone
                f.sent = {t: late for t, late in f.sent.items() if t not in gone}
            return change
        still = {"alt_cm": 3_000_000, "lon_e7": made(5400, 0).lon_e7}    # it floats in calm air until it bursts, and nothing is older
        s = judge(flight(lost(range(-600, 5400, 10)), lambda f: f.change(range(5400, 6000, 10), **still)))
        self.assertEqual((round(s.flight.launch), s.flight.burst, s.flight.landing), (T0 - 1, T0 + 5990, T0 + 7790))
        self.assertIn("The launch is not in the altitude record. Its time is taken from the flight record.", s.report())
        # The last ones lie still, but 12 km up. No ground is there.
        s = judge(flight(hang(6590, 400), lost(range(6720, LAST + 1, 10))))
        self.assertEqual((s.flight.landing, line(s, WHOLE).state), (None, NOT))
        s = judge(flight(hang(6590, 400), sent([*range(0, 6590, 100), 6600, 6900])), leave=["card", "radio", "stations"], recovered=True)
        self.assertEqual((s.flight.h[-1][1], s.flight.landing, line(s, MESSAGES).state), (12250, None, NOT))

        def shallow(f):                                                  # both again in a flight that never came above 4 km
            for t in sim.TIMES:
                f.change([t], alt_cm=round(30_000 + (f.beacon(t).alt_cm - 30_000) * 0.12))
        def step(f):                                                     # it floats, rises by 800 m and floats again
            for t in range(5400, 6000, 10):
                f.change([t], alt_cm=3_000_000 + 1000 * min(max(t - 5650, 0), 80))
        s = judge(flight(lost(range(-600, 5400, 10)), lambda f: f.change(range(5400, 6000, 10), **still), step, shallow))
        self.assertEqual((round(s.flight.launch), round(s.flight.top)), (T0 - 1, 3960))
        s = judge(flight(hang(6590, 400), shallow))
        self.assertAlmostEqual(s.flight.landing - T0, 8190, delta=10)

    def test_landing_by_hand_up_in_the_air(self):
        """The battery is empty in the fall. A landing right after the last position would hide how much is missing."""
        for at, given, why in ((7310, 7301, "5,150 m 1 s before"), (7500, 7491, "3,250 m 1 s before"), (7310, 7295, "5,150 m 5 s after"),
                               (7310, 7356, "5,150 m 56 s before")):                   # 57 s at 50 m/s, and the ground 2 km up
            with self.assertRaisesRegex(SystemExit, f"--landing cannot be right: the payload was at {why} that."):
                judge(flight(dead(at)), landing=T0 + given)
        s = judge(flight(dead(7310)), landing=T0 + 7357)
        self.assertEqual(s.flight.landing, T0 + 7357)
        s = judge(flight(dead(7310), sent(range(30, 7200, 200))), landing=T0 + 7790)
        self.assertEqual((line(s, WHOLE).how, s.intact, s.verdict), ("635 of 780 beacons. The card holds 731 of them.", False,
                                                                     "PARTIAL SUCCESS"))
        s = judge(flight(dead(7750)), landing=T0 + 7741)                 # 500 m above the ground. The ground can be that high there
        self.assertEqual((states(s), s.intact, s.verdict), ({}, False, "PARTIAL SUCCESS"))
        self.assertIn("The card holds nothing from after the landing, so it does not show that its log is whole.", s.report())

    def test_launch_by_hand_up_in_the_air(self):
        """Its first 100 beacons are lost: that is 83.3% of the climb, and not all of what is known of it."""
        def late(f):
            f.unsaved = set(range(-600, 1000, 10))
            f.stations[0].heard -= f.unsaved
            f.sent = {t: late for t, late in f.sent.items() if t >= 1000}
        for given, why in (999, "5,300 m 1 s after"), (696, "5,300 m 304 s after"):    # 305 s at 10 m/s, and the ground 2 km up
            with self.assertRaisesRegex(SystemExit, f"--launch cannot be right: the payload was at {why} that."):
                judge(flight(late), leave=["record"], launch=T0 + given)
        self.assertEqual(judge(flight(late), leave=["record"], launch=T0 + 695).flight.launch, T0 + 695)
        s = judge(flight(late), leave=["record"], launch=T0)
        self.assertEqual((line(s, CLIMB).state, line(s, CLIMB).value), (FAIL, "83.3%"))

    def test_right_times_by_hand_beside_a_long_gap(self):
        """A straight line across the gap would say that the payload was in the air then."""
        for gap, given in (blind(7450, 7890), {"landing": T0 + 7790}), (blind(-500, 1000), {"launch": T0}):
            for leave in (), ["record"]:
                s = judge(flight(gap), leave=leave, **given)
                self.assertAlmostEqual(s.flight.launch, T0, delta=1.5)
                self.assertEqual((s.flight.landing, set(states(s))), (T0 + 7790, {ALONE} if leave else set()))
        s = judge(flight(blind(-500, 1000)))                             # or the release entry
        self.assertEqual((round(s.flight.launch), states(s)), (T0 - 1, {}))
        with self.assertRaisesRegex(SystemExit, "the payload was at 3,750 m 69 s before that"):
            judge(flight(blind(7450, 7890)), landing=T0 + 7509)
        with self.assertRaisesRegex(SystemExit, "the payload was at 3,450 m 53 s before that"):          # one alone on the ground
            judge(flight(blind(7480, 7890), dead(7900)), landing=T0 + 7523)
        self.assertEqual(judge(flight(blind(7480, 7890), dead(7900)), landing=T0 + 7524).flight.landing, T0 + 7524)

        def slope(f):                                                    # it rolls so many metres downhill, and is carried off later
            for t in range(7790, LAST + 1, 10):
                f.change([t], alt_cm=150_000 - metres * (t - 7790) // 3 if t <= 8090 else 100_000)
        metres = 90                                                      # the ground is 1,200 m higher there than at the launch site
        self.assertEqual(judge(flight(slope, blind(7300, 7790)), landing=T0 + 7780).flight.landing, T0 + 7780)
        metres = 110
        with self.assertRaisesRegex(SystemExit, "the payload was at 1,500 m 10 s after that"):
            judge(flight(slope, blind(7300, 7790)), landing=T0 + 7780)

    def test_one_position_near_the_ground(self):
        """After 16 minutes without a fix. Then the record ends, and the landing has to be given by hand."""
        f = blind(6800, 7780), dead(7790)
        s = judge(flight(*f))
        self.assertEqual((s.flight.landing, line(s, WHOLE).how), (None, "The landing was not seen. Give it with --landing."))
        s = judge(flight(*f), landing=T0 + 7790)
        self.assertEqual((line(s, WHOLE).how, s.intact), ("683 of 780 beacons. The card holds 779 of them.", False))

    def test_a_short_gap_that_tells_nothing(self):
        """It hangs 700 m up for five minutes and lands in a gap of 70 s. Its speed before that does not tell when."""
        s = judge(flight(hang(7720, 300, 5), blind(8030, 8090)))
        self.assertIsNone(s.flight.landing)
        self.assertIn("There was no position for 70 s around the landing, and those before and after that do not tell when it was.",
                      s.report())

    def test_released_typed_again(self):
        """Without a fix before 2000 s only the flight record tells when it left. The second entry cannot be right, so the first counts."""
        s = judge(flight(blind(-600, 2000), typed(0, 1990)))
        self.assertEqual((round(s.flight.launch), line(s, ALONE).state), (T0 - 1, PASS))
        self.assertIn("The release in the flight record cannot be the launch: the payload was at 10,300 m 11 s after that.", s.flight.notes)
        for times in (0, 10_800), (-7000, 0), (0,):                      # hours later or before: the one next to the launch counts
            s = judge(flight(typed(*times)))
            self.assertEqual((states(s), s.flight.notes), ({}, []), times)
            self.assertNotIn(" than declared", line(s, ALONE).how)

    def test_how_good_the_times_are(self):
        """The report says so only if positions show each of them."""
        good = "These times are good to a few seconds"
        for f, given, exact in ((flight(), {}, True), (flight(blind(-20, 20)), {}, True), (flight(blind(7770, 7810)), {}, True),
                                (flight(blind(-50, 700)), {}, False), (flight(blind(-50, 100)), {}, False),
                                (flight(blind(5980, 6080)), {}, False), (flight(blind(7750, 7900)), {}, False),
                                (flight(dead(7760)), {}, False), (flight(dead(7500)), {"landing": T0 + 7790}, False)):
            s = judge(f, **given)
            self.assertEqual((s.flight.exact, good in s.report(), "The notes further down say how these times were found" in s.report()),
                             (exact, exact, not exact), s.flight.notes)

    def test_height_of_the_landing(self):
        """Without a card, the last positions are from an updraft 3 km up. That looks like a landing, so the report says how high it was."""
        s = judge(flight(hang(7520, 100), deaf(range(7600, LAST + 1, 10)), sent(range(30, 7500, 300))), leave=["card"], recovered=True)
        self.assertEqual(s.flight.landing, T0 + 7520)
        self.assertIn("- Landing: 2:05:20 later. The height known for that time is 2,650 m above the launch site\n", s.report())

    def test_heights_that_wander_on_the_ground(self):
        def wander(f):
            for t in sim.TIMES:
                f.change([t], alt_cm=round(30_000 + 20_000 * math.sin(t / 300)), lon_e7=0)
        s = judge(flight(wander))
        self.assertIn("There is no flight in the altitude record.", s.report())
        self.assertEqual((s.flight.top, s.verdict), (None, "FAILURE"))

    def test_release_that_cannot_be_right(self):
        """The first minutes are missing, and the release was typed much too late."""
        def late(f):
            f.unsaved = set(range(-600, 300, 10))
            f.stations[0].heard -= f.unsaved
            f.entries[2] = at, "release", {}
        for at, why in ((1000, "the payload was at 5,300 m 1 s after that"), (7000, "the payload was at its greatest height before that"),
                        (90000, "it is not near the times in the logs")):
            s = judge(flight(late))
            self.assertIn(f"The release in the flight record cannot be the launch: {why}.", s.report())
            self.assertEqual((s.flight.launch, line(s, WHOLE).state), (None, NOT))

    def test_times_given_by_hand(self):
        """They count only where no record shows the moment, and never without a word about it."""
        s = judge(launch=T0 + 60, landing=T0 + 6000)
        self.assertEqual((s.flight.launch, s.flight.landing), (T0, T0 + 7790))
        self.assertIn("--launch is not used, because the records of the flight show the launch. It is 60 s after that.", s.report())
        self.assertIn("--landing is not used, because the records of the flight show the landing. It is 1,790 s before that.", s.report())

        def middle(f):                                                   # neither end is in the records
            f.unsaved = {*range(-600, 300, 10), *range(7600, LAST + 1, 10)}
            f.stations[0].heard -= f.unsaved
            f.sent = {t: late for t, late in f.sent.items() if t not in f.unsaved}
        s = judge(flight(middle), leave=["record"], launch=T0, landing=T0 + 7790)
        self.assertEqual(line(s, WHOLE).how, "634 of 780 beacons. The card holds 730 of them.")
        self.assertEqual([s.flight.at(T0 + t) for t in (0, 300, 7590, 7790)], [1800, 1800, 2250, 2250])   # no guess beyond the ends
        for given, why in (({"launch": T0 + 1000}, "--launch cannot be right: the payload was at 5,300 m then."),
                           ({"launch": T0 + 6500}, "--launch cannot be right: the payload was at its greatest height before that."),
                           ({"landing": T0 + 5000}, "--landing cannot be right: the payload was at its greatest height after that."),
                           ({"landing": T0 + 7000}, "--landing cannot be right: the payload was at 8,150 m then."),
                           ({"launch": T0 * 1000}, "--launch cannot be right: it is not near the times in the logs."),
                           ({"landing": T0 - 86_400}, "--landing cannot be right: it is not near the times in the logs."),
                           ({"launch": T0 + 7790, "landing": T0}, "--landing has to be after --launch."),
                           ({"launch": T0, "landing": T0}, "--landing has to be after --launch.")):
            with self.assertRaises(SystemExit) as e:
                judge(flight(middle), leave=["record"], **given)
            self.assertEqual(str(e.exception), why)

    def test_only_the_satellite(self):
        """One position every few minutes still shows launch, burst and landing."""
        for leave in ["card", "radio"], ["card", "radio", "record"]:
            s = judge(flight(parachute, sent(range(-600, LAST, 150))), leave=leave, recovered=True)
            for name, t in ("launch", 0), ("burst", 5990), ("landing", 7812):
                self.assertAlmostEqual(getattr(s.flight, name) - T0, t, delta=25, msg=name)
            self.assertEqual((line(s, MESSAGES).state, line(s, DELAY).state, s.verdict), (PASS, PASS, "FAILURE"))

    def test_burst_between_any_two_messages(self):
        for start in range(-600, -450, 10):
            f = judge(flight(parachute, sent(range(start, LAST, 150))), leave=["card", "radio"], recovered=True).flight
            self.assertAlmostEqual(f.burst - T0, 5990, delta=12, msg=start)

    def test_message_with_a_wrong_time(self):
        """The payload always sends its newest beacon. So a GPS time hours before the time of sending is wrong, and so is a later one."""
        for t, made_at, new in ((900_000, 3050, False), (3081, 3050, False), (3079, 3079, True), (-549, -549, True), (-551, 3050, False)):
            s = judge(flight(lambda f: f.change([3030], time=T0 + t)), leave=["card", "radio"], recovered=True)
            self.assertEqual([(m.t - T0, m.new) for m in s.flight.track if m.b.time == T0 + t], [(made_at, new)])
            self.assertEqual(line(s, MESSAGES).state, PASS)

    def test_flight_that_goes_on(self):
        """With `now`, an end that nobody has seen yet is now. The clock of the station is an hour ahead."""
        def live(until, *changes):
            f = flight(lambda f: setattr(f.stations[0], "clock", 3600.0), *changes)
            with tempfile.TemporaryDirectory() as folder:
                files = f.save(folder, until)
                return score.Flight(**{**files, "card": None}, now=T0 + until + 3600)
        f = live(-50)
        self.assertEqual((f.launch, f.top, f.landing, f.notes[1:]), (None, None, f.now, []))
        f = live(3003)
        self.assertEqual((f.launch, f.burst, f.landing, round(f.now - T0, 2)), (T0, f.now, f.now, 3001.75))
        self.assertEqual((score.share(f, f.launch, f.landing), f.off), ((301, 301), []))
        for until, slots in (3009, 301), (3013, 301), (3017, 302), (3300, 330):    # one more is missing every 10 s, but not at once
            f = live(until, deaf(range(3010, LAST + 1, 10)), sent([]))
            self.assertEqual(score.share(f, f.launch, f.landing), (301, slots), until)
        f = live(5500)
        self.assertEqual((f.above(), score.silence(f)[:2]), ((T0 + 4940, f.now), (PASS, "10 s")))
        f = live(7760)                                                   # 250 m above the launch site, but not on the ground
        self.assertEqual((f.landing, f.cut), (f.now, False))
        f = live(6010)
        self.assertEqual((f.burst, f.h[-1]), (T0 + 5990, (T0 + 6000, 29_750)))                            # the newest one shows the fall
        f = live(6700)
        self.assertEqual([(round(a - T0), b) for a, b in f.off], [(6299, f.now)])                         # off since the last stop
        self.assertEqual((score.alone(f)[:2]), (FAIL, "2 in 6.7 min"))
        f = live(8390)
        self.assertEqual((f.landing, f.off[-1][1] < f.landing), (T0 + 7790, True))
        f = live(8390, deaf(range(6500, 7990, 10)), sent([]))            # it lies there, but nobody knows since when
        self.assertEqual((f.landing, f.down), (None, T0 + 7990))

        def dates(f):                                                    # the last six have a wrong date, but their positions are right
            for t in range(2950, 3010, 10):
                f.change([t], time=T0 + t + 20 * 86_400)
        a, b = live(3003), live(3003, dates)
        self.assertEqual((b.h, b.now, b.launch, len(b.slots)), ([q for q in a.h if q[0] != T0 + 2950], a.now, a.launch, len(a.slots)))
        f = live(3003)
        with tempfile.TemporaryDirectory() as folder:
            f = score.Flight(**{**Flight().save(folder, 3003), "card": None}, now=T0 + 100)               # its clock was set back
        self.assertEqual(f.now, T0 + 3000)
        with tempfile.TemporaryDirectory() as folder:
            files = Flight().save(folder, 3003)
            f = score.Flight(inbox=files["inbox"], record=files["record"], now=T0 + 3303, fast=300)       # only the messages showed that
        self.assertEqual((f.now, f.told, f.landing), (T0 + 3003, T0 + 3003, T0 + 3003))
        with tempfile.TemporaryDirectory() as folder:
            f = score.Flight(**{**Flight().save(folder, 3003), "card": None}, now=T0 + 20 * 86_400)       # looked at weeks later
        self.assertEqual(score.share(f, f.launch, f.landing), (301, 301 + 8640))                          # what is missing ends after a day

    def test_landing_after_two_messages(self):
        """In flight, two satellite messages from one place tell that it landed. One does not."""
        for until, landed in (7900, False), (8200, True):
            with tempfile.TemporaryDirectory() as folder:
                files = flight(parachute).save(folder, until)
                f = score.Flight(inbox=files["inbox"], record=files["record"], now=T0 + until)
            self.assertEqual(f.landing != f.now, landed)
            if landed:
                self.assertAlmostEqual(f.landing - T0, 7812, delta=25)


class Disorder(unittest.TestCase):
    """What a real flight can bring. The score stays the same unless something was really missing."""

    def same(self, f, **given):
        s = judge(f, **given)
        self.assertEqual((states(s), s.verdict), ({}, "FULL SUCCESS"))
        return s

    def test_logger_restarts(self):
        """The counters start at 0 again, so two beacons have each number."""
        s = self.same(flight(restart(3000), restart(5500), restart(5520), restart(5530), restart(5540)))
        self.assertEqual((line(s, WHOLE).value, line(s, CLOCK).value), ("87.7%", "100.0%"))
        s = self.same(flight(restart(3000, 20)))                         # 30 s between two beacons: the start took that long
        self.assertIn("682 of 778", line(s, WHOLE).how)
        s = judge(flight(restart(3000, 60)))                             # 70 s: 6 beacons were not made, so they were not received
        self.assertIn("678 of 780", line(s, WHOLE).how)
        self.assertEqual((s.intact, s.verdict), (False, "PARTIAL SUCCESS"))
        s = judge(flight(restart(100), lambda f: f.unsaved.update(range(100, 1300, 10)), deaf(range(100, 1300, 10))))
        self.assertIn("564 of 780", line(s, WHOLE).how)                  # the numbers go on from 69 to 120, the time says 120 beacons
        s = judge(flight(restart(3000, 60)))
        self.assertIn("Beacons of the flight that the card misses: 6, the first of them 0:50:00 after the launch.", s.report())

    def test_another_test_in_the_same_files(self):
        """A bench test 20 days before the flight, longer than that. It is in the receive log and on the card, and nothing of it counts."""
        old = range(-20 * 86_400, -20 * 86_400 + 10_000, 10)

        def bench(f):
            f.beacons.insert(0, {t: made(t, n, old[0]) for n, t in enumerate(old)})
            f.packets.insert(0, {t: record(t, old[0]) for t in range(old[0], old[-1] + 1)})
            f.stations[0].rows += [(old[0] - 5, "start", b""), (old[-1] + 5, "stop", b"")]
            f.stations[0].heard |= set(old)
        for leave in [], ["record"], ["card", "record"]:
            a, b = (judge(f, leave=leave, recovered=True) for f in (flight(), flight(bench)))
            self.assertEqual([line(b, n).value for n in (CLIMB, WHOLE, FAR, SILENCE, MESSAGES, DELAY, ALONE, CLOCK, WARMTH, CHART)],
                             [line(a, n).value for n in (CLIMB, WHOLE, FAR, SILENCE, MESSAGES, DELAY, ALONE, CLOCK, WARMTH, CHART)])
            self.assertEqual((b.verdict, b.intact, b.flight.notes), (a.verdict, a.intact, a.flight.notes + [
                "Beacons from more than a day before or after the others: 1,000. They are left out, because they are from another test or "
                "have a wrong date."]))
        s = judge(flight(bench), edit=lambda files: (files["card"] / "F00000.BIN").unlink())
        self.assertNotIn("F00000.BIN", s.report())                       # what the old test lacks does not matter

    def test_two_flights_in_the_same_files(self):
        """An older and longer one, up to 20 km. The release in the flight record tells which one counts, and in flight the time now."""
        old = range(-20 * 86_400, -20 * 86_400 + 10_000, 10)

        def longer(f):
            f.beacons.insert(0, {t: replace(made(t, n, old[0]), alt_cm=4000 * min(n, 999 - n)) for n, t in enumerate(old)})
            f.packets.insert(0, {})
            f.stations[0].rows += [(old[0] - 5, "start", b""), (old[-1] + 5, "stop", b"")]
            f.stations[0].heard |= set(old)
        with tempfile.TemporaryDirectory() as folder:
            files = {**flight(longer).save(folder, 3003), "card": None}
            for record_too, now, top in (True, None, 15_300), (False, T0 + 3003, 15_300), (False, None, 19_960):
                f = score.Flight(**{**files, "record": files["record"] if record_too else None}, now=now)
                self.assertAlmostEqual(f.top, top, delta=60)

    def test_start_with_a_wrong_date(self):
        """After a restart the date is wrong to the end. The station's clock tells the right time. So does the satellite, 20 s late.
        Without both nothing does, and then this is no success."""
        def changed(at, by):
            return flight(restart(at), lambda f: [f.change([t], time=T0 + t + by) for t in range(at, LAST + 1, 10)])

        for at, by in (5000, 20 * 86_400), (5000, -3600), (7820, 3600), (7820, -3600):
            for leave, late in ([], 0), (["inbox"], 0), (["radio"], 20):
                right, ours = (judge(f, leave=leave, recovered=True) for f in (flight(restart(at)), changed(at, by)))
                self.assertEqual((states(ours), ours.verdict, ours.intact), (states(right), right.verdict, right.intact))
                self.assertEqual(ours.flight.landing - T0, 7790 + late * (at < 7790), (at, by, leave))
                if not late:
                    self.assertEqual([x.value for lines in ours.lines.values() for x in lines],
                                     [x.value for lines in right.lines.values() for x in lines])
        s = judge(changed(5000, 20 * 86_400), leave=["radio", "inbox"])
        self.assertEqual((s.verdict, line(s, CLOCK).state, s.intact), ("FAILURE", NOT, False))
        self.assertIn("Beacons from more than a day before or after the others: 340.", s.report())

    def test_times_that_correct_a_date(self):
        """How many seconds after its own date a beacon was heard and sent on by satellite, and what that adds to the whole start."""
        beacons = [made(10 * n, n) for n in range(5, 15)]
        a, b, c = beacons[0], beacons[4], beacons[9]
        for heard, sent, wrong in (({}, {}, 0), ({b: 1000}, {}, 0), ({b: 1001}, {}, 1001), ({b: -1000}, {}, 0), ({b: -1001}, {}, -1001),
                                   ({a: 9000, b: 3600, c: 3590}, {}, 3600),
                                   ({}, {b: 3600}, 0), ({}, {b: 3601}, 3601), ({}, {b: -30}, 0), ({}, {b: -31}, -31),
                                   ({}, {a: 4000, b: 3700, c: 5000}, 3700),                              # that one was sent the soonest
                                   ({b: 3700}, {b: 7300}, 3700), ({b: 3700}, {b: 3670}, 3700),          # they agree, and radio is exact
                                   ({b: 3700}, {b: 20}, 0), ({b: 3700}, {b: -20}, 0), ({b: 3700}, {b: 9000}, 9000),
                                   ({b: 3700}, {b: 3669}, 3669)):
            heard, sent = ({x: x.time + late for x, late in some.items()} for some in (heard, sent))
            out = score.dated(beacons, heard, sent)
            self.assertEqual([m.t - m.b.time for m in out], [wrong] * 10, (len(heard), len(sent), wrong))
            self.assertEqual([m.new for m in out], [True] * 10)
        odd = [replace(b, time=b.time + 5000 * (b is c)) for b in beacons]                                # one date is wrong, not the start
        self.assertEqual([m.t for m in score.dated(odd, {o: b.time + 1.25 for o, b in zip(odd, beacons)})], [b.time for b in beacons])

    def test_a_station_that_goes_by_wrong_dates(self):
        """It heard only the last five of 20 beacons, and these have a wrong date. So it takes its own clock for wrong."""
        beacons = [replace(b, time=b.time - 3600 * (n >= 15)) for n, b in enumerate(made(10 * n, n) for n in range(20))]
        for sent in {}, {beacons[17]: T0 + 200}:
            out = score.dated(beacons, {b: b.time for b in beacons[15:]}, sent)
            self.assertEqual([m.t - T0 for m in out], list(range(0, 200, 10)))
        late = score.dated(beacons[10:], {}, {beacons[11]: T0 + 150})          # half of the dates are wrong, and one was sent after 40 s
        self.assertEqual([m.t - T0 for m in late], list(range(140, 240, 10)))

    def test_which_flight(self):
        """The one at the given time, or without a time the one with the most beacons in the air."""
        def part(day, *heights):
            return [score.Made(T0 + 86_400 * day + 10 * n, replace(made(0, n), alt_cm=100 * z)) for n, z in enumerate(heights)]
        ground, short, long = part(0, *[300] * 30), part(2, *[300] * 9, *[801] * 12), part(4, *[300] * 5, *[801] * 13)
        for when, chosen in ((None, long), (T0 + 86_400 * 2.9, short), (T0 + 86_400 * 3.1, long), (T0 - 86_400 * 9, ground)):
            self.assertEqual(score.one_flight(ground + short + long, when), chosen)
        self.assertEqual(score.one_flight(part(0, *[300] * 30) + part(2, *[800] * 40, 300) + short[-1:], None)[0].t, T0 + 86_400 * 2)
        two = part(0, 300) + part(1, 300)
        self.assertEqual(score.one_flight(two, None), two)               # exactly a day apart
        two[1].t += 1
        self.assertEqual((score.one_flight(two, T0), score.one_flight([], None)), (two[:1], []))

    def test_card_misses_beacons(self):
        """A beacon that the station heard was made, even if the card does not have it."""
        def hole(f):
            f.unsaved = {3000, 3010, 3020}
            f.stations[0].heard -= {3010}
        s = judge(flight(hole))
        self.assertEqual((line(s, WHOLE).how, states(s)), ("683 of 780 beacons. The card holds 777 of them.", {}))
        self.assertIn("801 packets are the same on the card, byte for byte. The card has a hole where 2 of them belong, so nobody can "
                      "compare those.", line(s, WRONG).how)
        self.assertIn("Payload: came back. Its log is not intact\n", s.report())
        self.assertEqual((s.intact, s.verdict), (False, "PARTIAL SUCCESS"))
        self.assertIn("Missing for full success: an intact log on the card.", s.why)

    def test_card_holds_another_beacon(self):
        """In a hole of the card, but with other bytes than the neighbour with the same number."""
        def twin(f):
            f.unsaved = {3010}
            f.stations[0].rows.append((3001, "good", beacon.encode(replace(f.beacon(3000), alt_cm=5))))
        for more in [], [restart(3010)]:                                 # also as the last one before the logger starts again
            s = judge(flight(twin, *more))
            self.assertEqual((line(s, WRONG).state, line(s, WRONG).value), (FAIL, "1 wrong of 805"))
            self.assertIn("The card contradicts 1.", line(s, WRONG).how)

    def test_card_ends_early(self):
        """Power lost in the fall: the last beacon is cut off, the rest is known only from the ground."""
        def cut(files):
            path = files["card"] / "B00000.BIN"
            path.write_bytes(path.read_bytes()[: 45 * 700 - 7])          # beacons up to 6380 s
        s = judge(edit=cut)
        self.assertEqual((line(s, WHOLE).value, s.intact, line(s, CLOCK).state), ("87.7%", False, PASS))
        self.assertEqual(s.flight.landing, T0 + 7790)

    def test_card_ends_at_the_landing(self):
        """The impact can stop the card. What the station heard after that does not show that the card is whole. A beacon on it does."""
        for last, intact in (7790, False), (7800, True):
            s = judge(flight(lambda f: f.unsaved.update(range(last + 10, LAST + 1, 10))))
            self.assertEqual((s.intact, "nothing from after the landing" in s.report()), (intact, not intact))
        s = judge(flight(dead(7830)))                                    # it lay still for 30 s, which is too short to be sure
        self.assertEqual((s.flight.landing, s.flight.cut, s.intact), (T0 + 7790, True, False))

    def test_damaged_files(self):
        def damage(files):
            for name, size, at in ("B00000.BIN", 45, 300), ("F00000.BIN", 20, 4000):
                data = bytearray((files["card"] / name).read_bytes())
                data[size * at + 7] ^= 4
                (files["card"] / name).write_bytes(bytes(data))
        s = judge(edit=damage)
        self.assertEqual((line(s, WHOLE).value, states(s), s.intact), ("87.7%", {}, False))
        self.assertIn("7,789 of 7,790 s", line(s, CLOCK).how)
        s = judge(edit=lambda files: (files["card"] / "F00000.BIN").unlink())
        self.assertIn("F00000.BIN is not on the card.", s.report())
        self.assertEqual((states(s), line(s, CLOCK).how[:15]), ({CLOCK: FAIL, WARMTH: NOT, CHART: NOT}, "0 of 7,790 s of"))

    def test_a_damaged_byte_spoils_one_row(self):
        """Also if it becomes a quote, which opens a field in other readers of such files."""
        for byte in b'"', b"\0", b"\xff", b",", b"x":
            def damage(files):
                for name, at in ("radio", 400), ("inbox", 12):
                    path = files[name][0] if name == "radio" else files[name]
                    rows = path.read_bytes().split(b"\n")
                    rows[at] = rows[at][:-60] + byte + rows[at][-59:]
                    path.write_bytes(b"\n".join(rows))
            s = judge(edit=damage)
            self.assertEqual((line(s, WRONG).value, line(s, MESSAGES).value, states(s)),
                             ("0 wrong of 803", "25, 4 of them made above 25 km", {}), byte)
            self.assertIn("Rows of receive log 1 that cannot be read, and are left out: 1.", s.report())
            self.assertIn("Rows of the satellite log that cannot be used, and are left out: 1.", s.report())

    def test_zero_bytes_before_a_row(self):
        """A power cut can leave them. The row after them is whole."""
        def cut(files):
            for path in files["radio"][0], files["inbox"]:
                rows = path.read_text().splitlines()
                path.write_text("\n".join(rows[:5] + ["\0" * 300 + rows[5]] + rows[6:]) + "\n")
        s = judge(edit=cut)
        self.assertEqual((states(s), s.flight.notes), ({}, []))

    def test_times_that_no_clock_shows(self):
        for wrong in "nan", "inf", "-1e300", "18000030000000.0":
            def damage(files):
                for path, n in (files["radio"][0], 400), (files["inbox"], 12):
                    rows = path.read_text().splitlines()
                    rows[n] = wrong + rows[n][rows[n].index(","):]
                    path.write_text("\n".join(rows) + "\n")
            s = judge(edit=damage)
            self.assertEqual((line(s, WRONG).value, line(s, MESSAGES).value, states(s), len(s.flight.notes)),
                             ("0 wrong of 803", "25, 4 of them made above 25 km", {}, 2), wrong)

    def test_other_rows_of_the_satellite_log(self):
        def more(files):
            data = beacon.encode(Flight().beacon(3000)).hex()
            with open(files["inbox"], "a") as f:
                f.write(f"{T0 + 3040},mail,99,{T0 + 3020},not_ours,{data}\n{T0 + 3040},mail,99,{T0 + 3020},odd,{data}\n")
        s = judge(edit=more)
        self.assertEqual(line(s, MESSAGES).value, "26, 4 of them made above 25 km")
        self.assertIn("Rows of the satellite log that cannot be used, and are left out: 1.", s.report())

    def test_a_mail_that_says_it_was_sent_after_it_came(self):
        """The mail server writes down when a mail came, and no sender can change that. What the mail says itself about the time of
        sending is believed up to then. Before, four mails that dated themselves and their beacons an hour ahead moved the clock of
        the whole flight. Now they are what they are without that: messages with a wrong GPS time, which give no new position, and
        a note counts them. After the first repair such mails still took the three marks of the satellite link from the flight:
        a message that arrives before it was sent cannot be timed. Now every mark is as with mails that tell the truth about the
        time of sending, and none is lost against the flight without them. A beacon dated less than 30 s after its mail came can
        be right, so its position counts. What comes over the web gets no such note: there our own clock tells when it came, and
        that clock can be slow."""
        note = ("Satellite messages by mail whose position is left out: 4. The time in their beacon is 30 s or more after the time at "
                "which the mail server got the message, and only that time is one that no sender can set. If the clock of the server "
                "was slow by so much, good positions are lost here.")

        def more(route, later, lie):
            def edit(files):
                with open(files["inbox"], "a") as f:
                    for k in range(4):
                        came = T0 + 3000 + 10 * k
                        b = replace(Flight().beacon(3000), counter=9000 + k, time=came + later, lat_e7=5_000_000 + 1000 * k)
                        f.write(f"{came},{route},{900 + k},{b.time + 15 if lie else came},good,{beacon.encode(b).hex()}\n")
            return edit
        clean = judge(recovered=True, leave=("card",))
        for route, later in ("mail", 3600), ("file", 3600), ("mail", 46), ("mail", 30):
            lie, plain = (judge(recovered=True, leave=("card",), edit=more(route, later, lie)) for lie in (True, False))
            self.assertEqual([(m.t - T0, m.new) for m in lie.flight.track if m.b.counter >= 9000],
                             [(3000 + 10 * k, False) for k in range(4)], (route, later))
            self.assertEqual(lie.flight.notes, plain.flight.notes + [note], (route, later))
            said = [[(x.name, x.state, x.value) for lines in s.lines.values() for x in lines] for s in (lie, plain, clean)]
            self.assertEqual(said[0], said[1], (route, later))
            self.assertEqual(([x[:2] for x in said[0]], lie.verdict), ([x[:2] for x in said[2]], clean.verdict), (route, later))
        near = judge(recovered=True, leave=("card",), edit=more("mail", 29, True)).flight
        self.assertEqual(([(m.t - T0, m.new) for m in near.track if m.b.counter >= 9000], note in near.notes),
                         ([(3029 + 10 * k, True) for k in range(4)], False))
        self.assertNotIn(note, judge(recovered=True, leave=("card",), edit=more("web", 3600, True)).flight.notes)

    def test_a_mail_server_whose_clock_is_slow(self):
        """By 100 s, and nobody else writes a mail. Each mail says that it was sent 80 s after the server got it, and the receive
        log has each beacon 60 s after the server's time for its message. After the first repair the server's time counted
        alone, so every position that came only by satellite was left out: here all 28, because there is no card and no receive
        log. Now the time is believed that every mail agrees on, and the flight is as with a right clock. What stays open: one
        more mail, which says that it was sent when it came, takes that proof away. Then the 28 are left out again, and a note
        says so. With the receive log its beacons show the slow clock, whatever a mail says. And a clock is taken to be 5 minutes
        behind at most: with one that is 400 s behind the positions are left out, too. A message that came over the web takes
        nothing away: our own computer wrote down when it came, so it says nothing about the clock of the mail server."""
        def slow(liar=False, by=100, web=False):
            def edit(files):
                head, *rows = files["inbox"].read_text().splitlines()
                rows = [",".join([f"{float(r.split(',')[0]) - by:.3f}", *r.split(",")[1:]]) for r in rows]
                if liar:
                    rows.append(f"{T0 + 4000},mail,900,{T0 + 4000},good,{beacon.encode(made(3990, 399)).hex()}")
                if web:                                                  # sent 20 s before our computer got it
                    rows.append(f"{T0 + 4020},web,901,{T0 + 4000},good,{beacon.encode(made(3990, 399)).hex()}")
                files["inbox"].write_text("\n".join([head, *rows]) + "\n")
            return edit
        right, ours, lied = (judge(recovered=True, leave=("card", "radio"), edit=edit).flight for edit in (None, slow(), slow(True)))
        self.assertEqual(([(m.t, m.new) for m in ours.track], ours.top, ours.landing), ([(m.t, m.new) for m in right.track], right.top,
                                                                                          right.landing))
        self.assertEqual(ours.notes, ["The clock of the mail server was at least 80 s behind: every mail says that it was sent that "
                                      "long after the server got it, or later. So much is added to the times of that server.",
                                      *right.notes])
        self.assertEqual((sum(m.new for m in right.track), sum(m.new for m in lied.track)), (28, 1))
        self.assertIn("Satellite messages by mail whose position is left out: 28.", " ".join(lied.notes))
        heard = judge(recovered=True, leave=("card",), edit=slow(True)).flight
        self.assertIn("The clock of the mail server was at least 60 s behind: the receiver heard a beacon that long after the server "
                      "says it got the message with it.", " ".join(heard.notes))
        self.assertNotIn("left out", " ".join(heard.notes))
        far = judge(recovered=True, leave=("card", "radio"), edit=slow(by=400)).flight
        self.assertEqual((far.slow, sum(m.new for m in far.track)), (300, 0))
        web = judge(recovered=True, leave=("card", "radio"), edit=slow(web=True)).flight
        self.assertEqual((web.slow, sum(m.new for m in web.track)), (80, 29))
        self.assertIn("Satellite messages by mail whose position is left out: 28.", " ".join(far.notes))

    def test_a_beacon_that_is_sent_again_shows_no_slow_clock(self):
        """The beacon of 6630 s came by satellite 40 s after it was made, while the receiver was off. Somebody sends it again by radio
        at 7300 s, which is 10 minutes after the mail server got it. That shows nothing about the clock of the server: only a beacon
        that was heard in the second in which it was made does. It shows nothing either when the receiver heard no other beacon that
        a mail carries, so that this one is the only one to ask: here it heard the payload from 7270 to 7490 s only."""
        def again(f):
            f.stations[0].rows.append((7300, "good", sim.data(f.beacon(6630))))

        def little(f):
            f.stations[0].heard = set(range(7270, 7500, 10))
        for f in flight(), flight(again), flight(little, again):
            self.assertEqual(judge(f).flight.slow, 0)

    def test_a_mail_that_says_it_was_sent_the_day_before(self):
        """One mail with a beacon of the payload that anybody could hear by radio. It says that it was sent a day before the server
        got it. Before, the times of the card went by the earliest of what the mails say, so the whole card was dated a day back.
        Now the card goes by what more than half of the mails say, and the flight is as without that mail."""
        def edit(files):
            with files["inbox"].open("a") as f:
                f.write(f"{T0 + 3050},mail,900,{T0 + 3050 - 86_400},good,{sim.data(Flight().beacon(3000)).hex()}\n")
        lie, clean = judge(edit=edit), judge()
        self.assertEqual(([m.t for m in lie.flight.track], lie.verdict), ([m.t for m in clean.flight.track], clean.verdict))
        self.assertEqual([(x.name, x.state) for lines in lie.lines.values() for x in lines],
                         [(x.name, x.state) for lines in clean.lines.values() for x in lines])
        self.assertEqual(lie.flight.notes, clean.flight.notes)

    def test_mails_that_all_say_they_were_sent_a_day_after_they_came(self):
        """No message of the payload came by satellite. Four mails carry beacons of its that anybody could hear by radio, and each
        says that it was sent a day after the server got it. What a mail says is believed up to the server's time and the 5 minutes
        that its clock can be slow, and with that the card keeps its times. Taken at their word, the four would date the whole
        card a day ahead, because nothing else by satellite speaks against them."""
        def edit(files):
            with files["inbox"].open("a") as f:
                for k, t in enumerate(range(3000, 3040, 10)):
                    f.write(f"{T0 + t + 40},mail,{900 + k},{T0 + t + 40 + 86_400},good,{sim.data(Flight().beacon(t)).hex()}\n")
        lie, none = judge(flight(sent(())), edit=edit).flight, judge(flight(sent(()))).flight
        self.assertEqual(([m.t for m in lie.track], lie.slow), ([m.t for m in none.track], 300))

    def test_as_many_mails_as_the_payloads_move_the_card(self):
        """What stays open, as in the third review. Mails with beacons of the payload that anybody could hear by radio, each of which
        says that it was sent a day before the server got it. The card goes by what more than half of the mails say. So one such
        mail against two of the payload moves nothing, and two against two date the whole card 86,350 s back."""
        def lies(n):
            def edit(files):
                with files["inbox"].open("a") as f:
                    for k, t in enumerate(range(3000, 3000 + 10 * n, 10)):
                        f.write(f"{T0 + t + 50},mail,{900 + k},{T0 + t + 50 - 86_400},good,{sim.data(Flight().beacon(t)).hex()}\n")
            return edit
        two = flight(sent([100, 400]))
        clean, one, both = (judge(two, edit=edit).flight for edit in (None, lies(1), lies(2)))
        self.assertEqual([m.t for m in one.track], [m.t for m in clean.track])
        self.assertEqual([min(m.t for m in f.track if m.card) - T0 for f in (clean, both)], [sim.FIRST, sim.FIRST - 86_350])

    def test_a_mail_of_anybodys_counts_as_a_message(self):
        """What stays open, as in the third review: a mail is not checked for its sender. Nine messages came in the flight, one too
        few for the mark. One mail with a beacon of the payload, which anybody could hear by radio, makes ten of them."""
        def edit(files):
            with files["inbox"].open("a") as f:
                f.write(f"{T0 + 3050},mail,900,{T0 + 3030},good,{sim.data(Flight().beacon(3000)).hex()}\n")
        nine = flight(sent([5130] + list(range(100, 900, 100))))
        self.assertEqual([(line(s, MESSAGES).state, line(s, MESSAGES).value) for s in (judge(nine), judge(nine, edit=edit))],
                         [(FAIL, "9, 1 of them made above 25 km"), (PASS, "10, 1 of them made above 25 km")])

    def test_beacon_twice_on_the_card(self):
        def twice(files):
            path = files["card"] / "B00000.BIN"
            data = path.read_bytes()
            path.write_bytes(data[: 45 * 300] + data[45 * 299 : 45 * 300] + data[45 * 300 :] + data[-45:])
        s = judge(edit=twice)
        self.assertEqual((states(s), line(s, WHOLE).how, s.intact), ({}, "684 of 780 beacons. The card holds 780 of them.", True))

    def test_equal_beacons_of_two_starts(self):
        """Without a fix the first beacons of two starts can be the same, byte for byte. Each counts by its own time."""
        for lost, n in ((), 684), ([3000], 683), ([3050], 683), ([3000, 3050], 682):
            s = judge(flight(restart(3000), restart(3050), first(3000, 3050), deaf(lost)))
            self.assertEqual(line(s, WHOLE).how, f"{n} of 780 beacons. The card holds 780 of them.")
        gone = [restart(6500), restart(7300), first(6500, 7300), lambda f: f.unsaved.update(range(7300, LAST + 1, 10))]
        self.assertEqual(line(judge(flight(*gone)), WHOLE).how, "683 of 779 beacons. The card holds 730 of them.")

    def test_a_start_that_is_dated_some_minutes_late(self):
        """The station heard its beacons at other times than they say, but it heard them."""
        s = judge(flight(restart(3000), lambda f: [f.change([t], time=T0 + t + 500) for t in range(3000, LAST + 1, 10)]))
        self.assertEqual(line(s, WHOLE).how, "684 of 780 beacons. The card holds 780 of them.")

    def test_an_empty_beacon_does_not_date_a_start(self):
        """The first one of each start is the same. One that was heard in flight told that a start on the ground was made in flight too."""
        ground = deaf(range(8310, LAST + 1, 10))
        for more, text in (([], "684 of 780 beacons"), ([blind(8320, LAST + 1)], "684 of 780 beacons"),
                           ([deaf([7300])], "683 of 780 beacons"),                                             # it came by satellite
                           ([lambda f: f.unsaved.update(range(7300, 8310, 10))], "683 of 779 beacons")):       # which one is it?
            f = flight(restart(7300), restart(8310), first(7300, 8310), ground, sent(range(100, 7301, 300)), *more)
            self.assertEqual(line(judge(f), WHOLE).how.split(".")[0], text)

        def full(f):                                                     # equal, but not empty
            f.beacons[2][8310] = f.beacons[1][7300] = replace(f.beacons[1][7300], **BLIND)
        for more in [], [blind(8320, LAST + 1)]:
            f = flight(restart(7300), restart(8310), full, ground, sent(range(30, 7300, 300)), *more)
            self.assertEqual(line(judge(f), WHOLE).how.split(".")[0], "684 of 780 beacons")

    def test_wrong_gps_time_for_a_while(self):
        """Its height and place are right. The counter tells when the beacons were made, so the messages still count."""
        def weeks(f):
            for t in range(3000, 3600, 10):
                f.change([t], time=T0 + t - 1024 * 7 * 86_400)
        s = judge(flight(weeks))
        self.assertEqual((states(s), line(s, MESSAGES).value, line(s, DELAY).value), ({}, "26, 4 of them made above 25 km", "40 s"))

    def test_garbage(self):
        """Files full of nonsense give a report and never a success."""
        rng = random.Random(1)

        def spoil(files):
            for path in files["card"].iterdir():
                path.write_bytes(rng.randbytes(5000))
            for path in (*files["radio"], files["inbox"]):
                rows = path.read_text().splitlines()
                rows[1:] = ["".join(rng.choices("0123456789abcdef,.\0\"x-", k=60)) for _ in range(200)]
                path.write_text("\n".join(rows))
            files["record"].write_bytes(rng.randbytes(3000))
        s = judge(edit=spoil, recovered=True)
        self.assertEqual((s.verdict, set(states(s).values()) - {NOT, FAIL}), ("FAILURE", set()))
        self.assertIn("Rows of receive log 1 that cannot be read", s.report())
        for name in "card", "radio", "inbox", "record":
            def empty(files):
                for path in files["card"].iterdir() if name == "card" else files[name] if name == "radio" else [files[name]]:
                    path.write_bytes(b"")
            self.assertNotIn("FULL", judge(edit=empty, recovered=True).verdict)

    def test_fpga_restarts(self):
        """Its sequence and ticks start again. The second in which it starts has no interval."""
        def again(f):
            for at in 2000, 6500:
                f.packets[0].update({t: record(t, at) for t in range(at, LAST + 1)})
                for t in range(at, LAST + 1, 10):
                    f.beacons[0][t] = made(t, f.beacons[0][t].counter, at)
        s = self.same(flight(again))
        self.assertIn("7,788 of 7,790 s", line(s, CLOCK).how)

        def even(f):                                                     # a clock that never drifts, so many records look the same
            again(f)
            count = None
            for t, r in f.packets[0].items():                            # the count goes on by each interval, from each start anew
                r = replace(r, interval=min(r.interval, sim.HZ))
                count = r.ticks if count is None or not r.seq else count + r.interval
                f.packets[0][t] = replace(r, ticks=count)
            f.change(sim.TIMES, fpga_interval=sim.HZ)
            f.change([2000, 6500], fpga_interval=0)
        self.assertIn("7,788 of 7,790 s", line(judge(flight(even)), CLOCK).how)

        def overlap(f):                                                  # the same seconds twice do not count twice
            again(f)
            f.packets[0] = {k: r for k, r in enumerate([*f.packets[0].values()] + [record(t, 6500) for t in range(6500, LAST + 1)])}
            pulses([k for k in f.packets[0] if k < 2600])(f)
        self.assertIn("5,789 of 7,790 s", line(judge(flight(overlap)), CLOCK).how)

    def test_fpga_restarts_in_a_hole_of_the_card(self):
        """25 minutes of beacons are missing, and the FPGA started again in that time."""
        def hole(f):
            f.packets[0].update({t: record(t, 4000) for t in range(4000, LAST + 1)})
            for t in range(4000, LAST + 1, 10):
                f.beacons[0][t] = made(t, f.beacons[0][t].counter, 4000)
            f.unsaved = set(range(3000, 4500, 10))
        self.assertIn("7,789 of 7,790 s", line(judge(flight(hole)), CLOCK).how)

    def test_fpga_start_without_beacon(self):
        """Nothing says when it was, so it does not count."""
        def silent(f):
            f.packets[0].update({t: record(t, 2000) for t in range(2000, 2009)})
            f.packets[0].update({t: record(t, 2009) for t in range(2009, LAST + 1)})
            for t in range(2010, LAST + 1, 10):
                f.beacons[0][t] = made(t, f.beacons[0][t].counter, 2009)
            f.beacons[0][2000] = replace(made(2000, 260), valid=sim.ALL ^ beacon.FPGA)
        self.assertIn("7,780 of 7,790 s", line(judge(flight(silent)), CLOCK).how)

    def test_packets_of_another_flight(self):
        for other in lambda t: record(t, -40000), lambda t: replace(record(t), interval=record(t).interval + 1):
            def swap(f):
                f.packets[0] = {t: other(t) for t in f.packets[0]}
            s = judge(flight(swap))
            self.assertEqual((line(s, CLOCK).state, line(s, CHART).state), (FAIL, NOT))
            self.assertIn("F00000.BIN does not fit the beacons that were made with it. It is left out.", s.report())

    def test_missed_pulses(self):
        """The interval after them spans several seconds. Only the second with the pulse counts."""
        def gap(f):
            for t in range(3000, 3005):
                f.packets[0][t] = replace(record(t), flags=1, interval=0)
                f.change([t], fpga_flags=1, fpga_interval=0)
            f.packets[0][3005] = replace(record(3005), interval=6 * record(3005).interval)
        self.assertIn("7,785 of 7,790 s", line(judge(flight(gap)), CLOCK).how)

    def test_one_flipped_bit_in_the_fpga(self):
        """High up, radiation can flip one bit in the FPGA, and the packet still has a right checksum (docs/RADIATION.md). If the
        count and the interval of a record then do not fit each other, it gives no clock error, and neither does the one beside
        it: nobody can tell which of the two is wrong. Before, a wrong interval was published as a clock error, and a reading
        with a wrong count was put at another second. All else is as without the bit."""
        clean = judge()

        def marks(s):
            return [(x.name, x.state) for lines in s.lines.values() for x in lines], s.verdict

        def readings(s):
            return {t: error for t, _, error in s.flight.drift}

        def wrong(**fields):
            """The record of second 3000 with these fields, and the beacon of that second says the same."""
            def change(f):
                r = f.packets[0][3000] = replace(f.packets[0][3000], **fields)
                f.change([3000], fpga_interval=r.interval)
            return change
        r = record(3000)
        for name, fields, gone in (("the interval, by one tick", {"interval": r.interval + 1}, 2),
                                   ("the interval, by 341 ppm", {"interval": r.interval + 2**12}, 2),
                                   ("the interval, by 179 s", {"interval": r.interval + 2**31}, 2),
                                   ("the count in the packet, by one tick", {"ticks": r.ticks ^ 1}, 3),
                                   ("the count in the packet, 0.7 s up", {"ticks": r.ticks + 2**23}, 3),
                                   ("the count in the packet, a day up", {"ticks": r.ticks + 2**40}, 3),
                                   ("the count in the packet, 89 s down", {"ticks": r.ticks - 2**30}, 3)):
            s = judge(flight(wrong(**fields)))
            with self.subTest(name):
                self.assertEqual(marks(s), marks(clean))
                self.assertIn(f"{7790 - gone:,} of 7,790 s", line(s, CLOCK).how)
                self.assertEqual(readings(s), {t: e for t, e in readings(clean).items() if not 2999 <= t - T0 < 2999 + gone})
                self.assertIn(f"Seconds of the flight without a clock reading: {gone}, the first of them 0:49:59 after the launch.",
                              s.report())
        for bit, sign in (3, -1), (20, 1):                               # in the number of its records, and it stays so
            def number(f):
                for t in range(3000, LAST + 1):
                    f.packets[0][t] = replace(f.packets[0][t], seq=f.packets[0][t].seq + sign * (1 << bit))
                for t in range(3000, LAST + 1, 10):
                    f.change([t], fpga_seq=f.packets[0][t].seq)
            self.assertEqual(record(3000).seq >> bit & 1, sign < 0)       # the bit can go that way
            s = judge(flight(number))
            with self.subTest(bit=bit):
                self.assertEqual((marks(s), readings(s), line(s, CLOCK).how), (marks(clean), readings(clean), line(clean, CLOCK).how))

    def test_positions(self):
        """No fix, old fixes, wrong times and heights."""
        def odd(f):
            f.change(range(-600, 100, 10), **BLIND)
            f.change([3000, 3010, 3020], time=T0 + 2990, alt_cm=5)
            f.change([4000], time=T0 + 900000)
            f.change([4100], time=0)
            f.change([2000], alt_cm=9_999_900)
            f.change([2500, 7000], alt_cm=-9_999_900)
        s = judge(flight(odd))
        self.assertEqual((s.flight.top, s.flight.landing, line(s, WHOLE).how),
                         (30250, T0 + 7790, "684 of 780 beacons. The card holds 780 of them."))

        def rest(f):
            f.change([-30, 7820], alt_cm=70_000)                         # wrong by less than a climb would allow
            f.change([2500], alt_cm=-9_999_900)
            f.change([3000, 3010, 3020], time=T0 + 2990, alt_cm=-9_999_900)
            f.change(range(4000, 4130, 10), alt_cm=2_030_000)            # it hangs at one height for two minutes
        s = judge(flight(rest))
        self.assertEqual((s.flight.launch, s.flight.landing), (T0, T0 + 7790))

        def floats(f):                                                   # from 5000 s on it sinks 10 cm a second, then it bursts
            for t in range(5000, 6000, 10):
                f.change([t], alt_cm=3_025_000 - 10 * (t - 5000))
        self.assertEqual(judge(flight(floats)).flight.burst, T0 + 5990)
        s = judge(flight(floats, lambda f: (f.change([5980], alt_cm=3_008_000), f.change([5990], alt_cm=2_950_000))))
        self.assertEqual(s.flight.burst, T0 + 5970)                      # at 5980 s it has lost only 70 m, but it is falling

    def test_no_position_at_all(self):
        for leave in [], ["radio"]:                                      # without a receive log nothing dates the card
            s = judge(flight(lambda f: f.change(sim.TIMES, **BLIND)), leave=leave, recovered=True)
            self.assertEqual((s.verdict, line(s, WHOLE).state), ("FAILURE", NOT))
            self.assertIn("There is no flight in the altitude record.", s.report())

    def test_old_positions_without_a_card(self):
        """The payload repeats its last fix for up to 30 s. That is no new position, also if only the station has it."""
        def old(f):
            f.change([6100, 6110, 6120], **{k: getattr(made(6090, 0), k) for k in ("time", "lat_e7", "lon_e7", "alt_cm")})
        s = judge(flight(old), leave=["card"], recovered=True)
        self.assertEqual([t - T0 for t, _ in s.flight.h if 6080 <= t - T0 <= 6140], [6080, 6090, 6130, 6140])

    def test_dates(self):
        """The logger's clock is 2% slow, so it makes a beacon every 10.2 s. Some have an old fix, a wrong one or none."""
        beacons = [replace(made(0, n), time=T0 + int(10.2 * n)) for n in range(5, 2005)]
        for n, change in {0: {"valid": 0, "time": 0}, 20: {"time": T0 + 10}, 21: {"time": beacons[19].time}, 40: {"time": 0},
                          41: {"valid": 0, "time": 0}, 1999: {"valid": 0, "time": 0}}.items():
            beacons[n] = replace(beacons[n], **change)
        out = score.dated(beacons)
        for m in out:
            self.assertAlmostEqual(m.t, T0 + 10.2 * m.b.counter, delta=1.2)
        self.assertEqual([m.b.counter - 5 for m in out if not m.new], [0, 20, 21, 40, 41, 1999])
        short = score.dated([beacons[1], beacons[2], replace(beacons[3], time=T0 + 900000)])
        self.assertEqual([m.t for m in short], [beacons[1].time, beacons[2].time, beacons[2].time + 10])
        self.assertEqual([m.t for m in score.dated([replace(b, valid=0) for b in beacons[:3]])], [None] * 3)
        two = score.dated([beacons[1], replace(beacons[2], time=T0 + 900000)])                            # they contradict each other
        self.assertEqual([m.t for m in two], [beacons[1].time, beacons[1].time + 10])
        near = [replace(b, time=b.time + 150 * (n == 9)) for n, b in enumerate(beacons[:30])]             # 150 s off is wrong, too
        self.assertEqual([n for n, m in enumerate(score.dated(near)) if not m.new], [0, 9, 20, 21])
        # 40% of the dates are wrong from number 1200 on. The positions still go on every 10 s, but not over a gap.
        far = [replace(b, time=b.time + 1_728_000 * (n >= 1200)) for n, b in enumerate(beacons) if n != 1500]
        out = score.dated(far)
        for m in out:
            self.assertAlmostEqual(m.t, T0 + 10.2 * m.b.counter, delta=1.5)
        self.assertEqual([m.b.counter - 5 for m in out if not m.new], [0, 20, 21, 40, 41, 1200, 1501, 1999])

    def test_follows(self):
        """Do two beacons come from one start of the logger? Its clock may be 5% off."""
        def m(t, n):
            return score.Made(t, made(0, n))
        for t, n, state in ((10, 1, True), (52, 1, True), (53, 1, False), (3200, 300, True), (3201, 300, False), (2820, 300, True),
                            (2819, 300, False), (10, 0, False), (10, -1, False)):
            self.assertEqual(score.follows(m(0, 100), m(t, 100 + n)), state, (t, n))

    def test_room(self):
        """A beacon that contradicts the card is no beacon that the card has missed."""
        def m(t, n, up=0):
            return score.Made(t, replace(made(0, n), alt_cm=up))
        card = [m(0, 0), m(10, 1), m(20, 2), m(60, 6), m(70, 7), m(90, 0), m(100, 1)]                     # a hole, and a restart at 90 s
        for t, n, state in ((30, 3, True), (50, 5, True), (30, 9, False), (30, 2, False), (30, 6, False), (10, 1, False), (80, 8, True),
                            (80, 0, True), (75, 40, True), (-10, 0, True), (110, 2, True), (90, 0, False), (65, 6, False)):
            self.assertEqual(score.room(card, m(t, n, 5)), state, (t, n))
        # a restart 20 s before it or after it is no excuse for a number that does not fit
        self.assertFalse(score.room([m(0, 0), m(10, 1), m(50, 5), m(80, 0), m(90, 1)], m(28, 40)))
        self.assertFalse(score.room([m(0, 5), m(30, 0), m(100, 7), m(110, 8)], m(60, 40)))

    def test_start_without_fix(self):
        """A start of the logger that is too short for a fix lies between its neighbours, if it fills the time between them. The first and
        the last have only one, so nothing tells when they were."""
        def lost(at, to):
            return lambda f: (blind(at, to)(f), deaf(range(at, to, 10))(f))
        changes = lost(-600, -550), lost(3000, 3050), lost(8340, 8400), *map(restart, (-550, 3000, 3050, 8340))
        s = judge(flight(*changes))
        self.assertEqual(line(s, WHOLE).how, "679 of 780 beacons. The card holds 780 of them.")
        self.assertEqual([round(m.t - T0) for m in s.flight.track], [*range(-550, 8340, 10)])
        self.assertIn("Beacons on the card that are left out, because nothing tells when they were made: 11.", s.flight.notes)
        s = judge(flight(*changes, lambda f: f.unsaved.add(3020)))       # the counter tells that one is missing in it
        self.assertEqual([round(m.t - T0) for m in s.flight.track], [t for t in range(-550, 8340, 10) if t != 3020])
        # The station heard two beacons of a start that came a minute after the one before it.
        s = judge(flight(blind(3060, 3100), restart(3000, 60), restart(3100), deaf([3060, 3080])))
        self.assertEqual([round(m.t - T0) for m in s.flight.track], [t for t in sim.TIMES if not 3000 <= t < 3060])

    def test_no_position_at_the_top(self):
        """After 5 minutes the burst can have been at any time in it. Before that the speeds on both sides tell it."""
        s = judge(flight(blind(5800, 6120)))
        self.assertEqual((states(s), s.flight.burst, s.flight.above()[1]), ({CLIMB: NOT}, None, T0 + 6120))
        self.assertIn("There was no position for 330 s around the top, so the moment of the burst and the greatest height are not known.",
                      s.report())
        s = judge(flight(blind(5800, 6120), deaf(range(5800, 6120, 10))))                                 # 330 s of silence and a burst
        self.assertEqual(states(s), {CLIMB: NOT, SILENCE: NOT})
        self.assertIn("Nobody saw when it burst", line(s, SILENCE).how)
        s = judge(flight(blind(5800, 6120), deaf(range(5400, 5800, 10))))                                 # 410 s before that
        self.assertEqual((line(s, SILENCE).state, line(s, SILENCE).value), (FAIL, "410 s"))
        s = judge(flight(blind(5800, 6120), off(6130, 7029)))                                             # 899 s, all of them seen
        self.assertEqual((line(s, ALONE).state, line(s, ALONE).value), (FAIL, "3 in 14.98 min"))
        s = judge(flight(blind(5800, 6120), off(6100, 7010)))                                             # 890 s after the first position
        self.assertEqual(line(s, ALONE).state, NOT)
        self.assertIn("Nobody saw when the payload came below 25 km", line(s, ALONE).how)

        true = judge(flight(parachute)).flight.above()[1]
        # In the last four the first position after that is the highest one, but the payload is falling there already.
        for start, end in (5900, 6050), (5960, 6200), (5980, 6060), (5800, 6090), (5990, 6200), (5860, 6150), \
                (5970, 6000), (5900, 6000), (5750, 6010), (5710, 6000):
            s = judge(flight(parachute, blind(start, end)))
            self.assertAlmostEqual(s.flight.burst - T0, 5990, delta=5, msg=f"{start} to {end}")
            self.assertAlmostEqual(s.flight.above()[1], true, delta=30)
            self.assertGreaterEqual(s.flight.above()[1], true - 5)       # a time too early would make the marks easier
            self.assertEqual(states(s), {})
            self.assertIn("around the top, so the moment of the burst is worked out from the speeds before and after that.", s.report())
        # It burst 3 s before the first position after a minute without any. That one is the highest one that is known.
        s = judge(flight(lambda f: parachute(f, 7), blind(5950, 6000)))
        self.assertAlmostEqual(s.flight.burst - T0, 5997, delta=2)
        self.assertIn("There was no position for 60 s around the top, so the moment of the burst is worked out", s.report())

    def test_no_position_for_long_before_the_fall(self):
        """The first position after that is the greatest height that is known. The balloon burst before it, and nobody knows when."""
        s = judge(flight(blind(3000, 6010)))
        f = s.flight
        self.assertEqual((f.burst, f.top, f.above()[0]), (None, 29_250, None))
        self.assertAlmostEqual(f.above()[1], T0 + 6095, delta=1)
        self.assertEqual((states(s), line(s, SILENCE).how), ({CLIMB: NOT, SILENCE: NOT}, "Nobody saw it rise above 25 km."))
        self.assertIn("There was no position for 3,020 s around the top, so the moment of the burst and the greatest height are not known.",
                      f.notes)
        s = judge(flight(blind(-600, 6010)))                             # the first start of the logger had no fix, for example
        self.assertAlmostEqual(s.flight.launch, T0, delta=2)
        self.assertEqual((s.flight.burst, line(s, CLIMB).how), (None, "The burst was not seen."))
        self.assertIn("The altitude record begins in the fall, so the moment of the burst and the greatest height are not known.",
                      s.flight.notes)

    def test_one_position_alone_near_the_top(self):
        """It was on its way up there if it is as high as the climb before that leads, and else on its way down."""
        for at, burst in (5950, 5990), (5970, 5990), (6000, 5990), (6010, 5990), (6030, 5990):
            s = judge(flight(parachute, blind(5800, at), blind(at + 10, 6110)))
            self.assertAlmostEqual(s.flight.burst - T0, burst, delta=10, msg=at)
        for start, at, end, blank in ((5500, 5970, 6100, (5490, 6100)), (5500, 6010, 6100, (5490, 6100)), (5900, 5970, 6300, (5970, 6300))):
            f = judge(flight(parachute, blind(start, at), blind(at + 10, end))).flight
            self.assertEqual((f.burst, f.blank), (None, tuple(T0 + t for t in blank)))
        f = judge(flight(parachute, blind(5500, 5970), blind(5980, 6200))).flight                      # nobody knows how long it stayed up
        self.assertEqual((f.blank, f.above()[1]), ((T0 + 5490, T0 + 6200), T0 + 6200))

    def test_never_above_25_km(self):
        def low(f):
            for t, b in f.beacons[0].items():
                f.beacons[0][t] = replace(b, alt_cm=min(b.alt_cm, 2_500_000))
        s = judge(flight(low))
        self.assertEqual(states(s), {SILENCE: NOT, MESSAGES: FAIL})

        def again(f):                                                    # it is back at 25,000 m for a moment, and that is not above
            f.change([6100], alt_cm=2_480_000)
            f.change([6110], alt_cm=2_500_000)
        self.assertAlmostEqual(judge(flight(again)).flight.above()[1], T0 + 6095.6, delta=0.1)

    def test_ends_above_25_km(self):
        """The payload was lost at 27 km. Nobody knows how long the silence would have been."""
        s = judge(flight(deaf(range(5400, LAST + 1, 10)), sent(range(100, 5400, 300))), leave=["card"], recovered=False)
        self.assertEqual((line(s, SILENCE).state, line(s, WHOLE).state, s.verdict), (NOT, NOT, "FAILURE"))
        self.assertIn("The altitude record ends before the balloon came down.", s.report())

    def test_begins_above_25_km(self):
        s = judge(flight(deaf(range(-600, 5100, 10)), sent(range(5100, LAST, 300))), leave=["card"], recovered=True)
        self.assertEqual((s.flight.above()[0], line(s, SILENCE).state, line(s, SILENCE).how),
                         (None, NOT, "Nobody saw it rise above 25 km."))

    def test_launch_not_seen(self):
        """The first start of the logger is lost. The release in the flight record or --launch says when it was."""
        def late(f):
            f.unsaved = set(range(-600, 300, 10))
            f.stations[0].heard -= f.unsaved
        text = "654 of 780 beacons. The card holds 750 of them."
        s = judge(flight(late))
        self.assertEqual((round(s.flight.launch), line(s, WHOLE).how, s.intact), (T0 - 1, text, False))
        self.assertIn("The launch is not in the altitude record. Its time is taken from the flight record.", s.report())
        s = judge(flight(late), leave=["record"], launch=T0)
        self.assertEqual(line(s, WHOLE).how, text)
        self.assertIn("The launch was given by hand, because no record shows it. The first position is from 30 s after that, at 450 m.",
                      s.report())                                        # it is in a satellite message
        self.assertEqual(line(s, CLOCK).value, "100.0%")
        s = judge(flight(late), leave=["record"])
        self.assertEqual({states(s)[n] for n in (CLIMB, WHOLE, MESSAGES, CLOCK)}, {NOT})
        self.assertEqual((s.intact, "--launch" in s.report()), (False, True))

    def test_landing_not_seen(self):
        def early(f):
            f.unsaved = set(range(7700, LAST + 1, 10))                   # at 1,150 m
            f.stations[0].heard -= f.unsaved
            f.sent = {t: late for t, late in f.sent.items() if t not in f.unsaved}
        s = judge(flight(early))
        self.assertEqual(({states(s)[n] for n in (WHOLE, MESSAGES, CLOCK)}, s.intact), ({NOT}, False))
        s = judge(flight(early), landing=T0 + 7790)
        self.assertEqual((line(s, WHOLE).how, s.intact), ("674 of 780 beacons. The card holds 770 of them.", False))
        self.assertIn("The landing was given by hand, because no record shows it. The last position is from 100 s before that, at 1,250 m.",
                      s.report())

        def lower(f):
            f.unsaved = set(range(7760, LAST + 1, 10))                   # the last one is at 650 m
            f.stations[0].heard -= f.unsaved
            f.sent = {t: late for t, late in f.sent.items() if t not in f.unsaved}
        s = judge(flight(lower))                                         # nobody knows how much is missing, so nothing is met by it
        self.assertEqual((s.flight.landing, s.intact, states(s)), (T0 + 7750, False, {WHOLE: NOT, CLOCK: NOT, WARMTH: NOT}))
        self.assertIn("ends 350 m above the launch site, before the payload lay still", s.report())
        self.assertIn("nobody knows how much is missing. Give the landing with --landing.", line(s, CLOCK).how)
        s = judge(flight(lower, deaf(range(0, 4000, 10)), pulses(range(1, 4000))))
        self.assertEqual((line(s, WHOLE).state, line(s, CLOCK).state), (FAIL, FAIL))                      # that much is certain
        s = judge(flight(lower), landing=T0 + 7790)
        self.assertEqual((states(s), line(s, WHOLE).how), ({}, "680 of 780 beacons. The card holds 776 of them."))
        with self.assertRaisesRegex(SystemExit, "--landing cannot be right: there are newer positions from the air"):
            judge(flight(lower), landing=T0 + 7740)

    def test_wrong_ground_clock(self):
        for ahead in 7200.0, -7200.0:
            def wrong(f):
                f.stations[0].clock = ahead
                f.unsaved = {3000}
            s = judge(flight(wrong))
            self.assertEqual((states(s), line(s, ALONE).value), ({}, "3 in 16.0 min"))
            self.assertIn(f"7,201 s ahead of" if ahead > 0 else "7,199 s behind", s.report())
            self.assertNotIn("The flight record has the release", s.report())

    def test_wrong_inbox_clock(self):
        s = judge(flight(sent(range(100, 7700, 300), -31)))
        self.assertEqual(states(s), {MESSAGES: NOT, DELAY: NOT, ALONE: NOT})
        self.assertIn("arrived before it was sent", line(s, DELAY).how)
        s = judge(flight(sent(range(100, 7700, 300), -29)))
        self.assertEqual((states(s), line(s, DELAY).value), ({}, "0 s"))
        self.assertIn("One arrived before it was sent, so the clock that dated them was behind, and 29 s are added.", line(s, DELAY).how)

        def mixed(f):                                                    # one is 20 s early, so all the others are 20 s late, too
            f.sent = {t: 290 for t in range(100, 7000, 300)} | {7100: -20}
        s = judge(flight(mixed))
        self.assertEqual((line(s, DELAY).state, line(s, DELAY).value), (FAIL, "310 s"))

        def web(files):                                                  # unless another clock dated them
            rows = files["inbox"].read_text().splitlines()
            files["inbox"].write_text("\n".join(rows[:-1] + [rows[-1].replace(",mail,", ",web,")]) + "\n")
        s = judge(flight(mixed), edit=web)
        self.assertEqual((line(s, DELAY).state, line(s, DELAY).value), (PASS, "290 s"))

        def maker(late):                                                 # 100 s after it was made, but before the maker sent it on
            def change(files):
                rows = files["inbox"].read_text().splitlines()
                rows[1:] = [",".join([f"{T0 + 130 + 300 * n:.3f}", "mail", str(n), str(T0 + 130 + 300 * n + late), *r.split(",")[4:]])
                            for n, r in enumerate(rows[1:])]
                files["inbox"].write_text("\n".join(rows) + "\n")
            return change
        self.assertEqual(line(judge(edit=maker(30)), DELAY).value, "130 s")
        self.assertEqual(line(judge(edit=maker(31)), DELAY).state, NOT)

    def test_release_and_launch_differ(self):
        def late(f):
            f.entries[2] = by, "release", {}
        for by, text in (300, "299 s after"), (122, "121 s after"), (-119, "120 s before"):
            self.assertIn(f"The flight record has the release {text} the launch in the altitude record.", judge(flight(late)).report())
        for by in 121, -118:
            self.assertNotIn("The flight record has the release", judge(flight(late)).report())

    def test_start_that_can_be_from_the_bench(self):
        """The card stops in the air. Later the payload is switched on in a room, and nothing tells when. That must not fill the hole."""
        for at, radio in (7550, deaf(range(7550, LAST + 1, 10))), (5000, deaf()):
            def hole(f):
                f.unsaved.update(range(at, LAST + 1, 10))
                pulses(range(at, LAST + 1))(f)
            a, b = (judge(flight(hole, radio, *more)) for more in ((), (indoors,)))
            self.assertEqual([[(x.state, x.value, x.how) for x in s.lines["Radio link"] + s.lines["Clock experiment"]] for s in (a, b)][0],
                             [(x.state, x.value, x.how) for x in b.lines["Radio link"] + b.lines["Clock experiment"]])
            self.assertEqual((a.intact, b.intact, b.verdict), (False, False, a.verdict))
            self.assertEqual(b.flight.notes, ["Beacons on the card that are left out, because nothing tells when they were made: 60.",
                                              *a.flight.notes])

        def impact(f):                                                   # it wakes the card up, but there is no fix any more
            restart(7800)(f)
            f.unsaved.update(range(7550, 7800, 10))
        s = judge(flight(impact, blind(7800, LAST + 1), deaf(range(7550, LAST + 1, 10)), sent(range(30, 7500, 300))), landing=T0 + 7790)
        self.assertEqual((line(s, WHOLE).how, s.intact), ("659 of 780 beacons. The card holds 755 of them.", False))

    def test_start_without_fix_that_fills_the_time(self):
        """To within a minute, or it is left out."""
        for gap, kept in (40, True), (50, False):
            s = judge(flight(blind(3000, 3050), restart(3000), restart(3050, gap), deaf(range(3000, 3050, 10)), sent(range(100, 2900, 90))))
            self.assertEqual([round(m.t - T0) for m in s.flight.track if 2990 < m.t - T0 < 3100],
                             [*range(3000 if kept else 3050 + gap, 3050, 10), *range(3050 + gap, 3100, 10)])

        def tried(f):                                                    # ten beacons that somebody made in a room do not fit into 40 s
            f.beacons.insert(1, {9000 + 10 * n: replace(made(9000, n), **BLIND) for n in range(10)})
            f.packets.insert(1, {})
        s = judge(flight(restart(3000, 30), tried))
        self.assertEqual([round(m.t - T0) for m in s.flight.track], [t for t in sim.TIMES if not 3000 <= t < 3030])
        self.assertIn("Beacons on the card that are left out, because nothing tells when they were made: 10.", s.flight.notes)

    def test_clock_that_was_wrong_before_the_first_fix(self):
        """The station heard the logger before it had a fix, with a clock that was set later. The fixes date it, not that clock."""
        for wrong in -2400, 2400, -7200:
            f = flight(blind(-600, -300), lambda f: f.stations[0].rows.extend([(-308, "stop", b""), (-302, "start", b"")]))
            s = judge(f, edit=clock(lambda t: wrong * (t < -305)))
            self.assertEqual((s.flight.launch, states(s), line(s, DELAY).value), (T0, {}, "40 s"), wrong)

    def test_fpga_start_that_only_its_clock_shows(self):
        """It counts 41 heartbeats in a minute. Then it starts again with pulses, and the first 50 records of that are missing."""
        beats = [packets.Record(packets.NO_PPS, n, round(1.5 * n * sim.HZ), 0) for n in range(41)]
        later_ = [packets.Record(0, n, n * sim.HZ, sim.HZ) for n in range(50, 120)]
        names = [score.Made(T0 + t, beacon.Beacon(beacon.FPGA, t // 10, fpga_flags=r.flags, fpga_seq=r.seq, fpga_interval=r.interval))
                 for t, r in ((0, beats[0]), (60, beats[40]), (160, later_[0]), (220, later_[60]))]
        out = score.Flight.samples(types.SimpleNamespace(files=[(names, beats + later_, "F00000.BIN")], notes=[]))
        self.assertEqual(sorted(out), [T0 + t for t in range(160, 230)])

    def test_fpga_start_that_only_its_numbers_show(self):
        """It counts 51 pulses. 1000 s after its first start it starts again, counts heartbeats, and the first 40 of them are missing. So
        its clock is further on than before, but its numbers are not."""
        first = [packets.Record(0, n, n * sim.HZ, sim.HZ) for n in range(51)]
        beats = [packets.Record(packets.NO_PPS, n, round(1.5 * n * sim.HZ), 0) for n in range(40, 60)]
        later_ = [packets.Record(0, n, (n + 30) * sim.HZ, sim.HZ) for n in range(60, 120)]
        names = [score.Made(T0 + t, beacon.Beacon(beacon.FPGA, t // 10, fpga_flags=r.flags, fpga_seq=r.seq, fpga_interval=r.interval))
                 for t, r in ((0, first[0]), (50, first[50]), (1060, beats[0]), (1149, later_[59]))]
        out = score.Flight.samples(types.SimpleNamespace(files=[(names, first + beats + later_, "F00000.BIN")], notes=[]))
        self.assertEqual(sorted(out), [T0 + t for t in (*range(51), *range(1090, 1150))])

    def test_two_stations(self):
        """Together they hear everything, and what both hear counts once. A car without a place adds nothing to the distance."""
        def both(f):
            car = Station()
            car.rows = [(-700, "start", b""), (8440, "stop", b"")]
            car.heard = set(range(3000, 7800, 10))
            f.stations[0].heard -= set(range(3000, 7800, 10))
            f.stations[0].heard |= {3000, 3010}
            f.stations.append(car)
        s = judge(flight(both))
        self.assertEqual((line(s, WHOLE).how, line(s, WRONG).value), ("780 of 780 beacons. The card holds 780 of them.", "0 wrong of 902"))
        self.assertEqual((line(s, ALONE).state, line(s, ALONE).value), (FAIL, "never off"))        # the car was on
        alone = judge(flight(both), stations=[(0, 0, 300)])
        self.assertEqual((line(alone, FAR).state, line(alone, FAR).value),
                         (FAIL, "49.3 km, signal for 49.3 km"))                                    # 47.0 km to the east and 15.05 km up
        self.assertIn("from the station of receive log 1 to", line(alone, FAR).how)
        west = judge(flight(both), stations=[None, (0, -1, 300)])                                  # the car alone, 111.3 km to the west
        self.assertEqual(line(west, FAR).value, "232.7 km")
        self.assertIn("from the station of receive log 2 to", line(west, FAR).how)
        self.assertEqual(line(judge(flight(both), stations=[]), FAR).state, NOT)

    def test_heard_twice(self):
        def twice(f):
            f.stations[0].rows += [(t + 2, "good", beacon.encode(f.beacon(t))) for t in range(0, 600, 10)]
            deaf(range(10, 620, 10))(f)
            f.stations[0].rows = [r for r in f.stations[0].rows if not r[2] or r[0] == 2]
        s = judge(flight(twice))
        self.assertEqual((line(s, CLIMB).value, line(s, WRONG).value), ("89.8%", "0 wrong of 744"))

    def test_message_twice(self):
        """By mail and over the web: the first arrival counts."""
        def repeat(files):
            rows = files["inbox"].read_text().splitlines()
            more = [f"{float(r.split(',')[0]) + 500:.3f},web,{r.split(',', 2)[2]}" for r in rows[1:]]
            files["inbox"].write_text("\n".join([rows[0], *more[::2], *rows[1:], *more[1::2]]) + "\n")
        s = judge(edit=repeat)
        self.assertEqual((line(s, MESSAGES).value, line(s, DELAY).value), ("26, 4 of them made above 25 km", "40 s"))

    def test_message_with_an_old_position(self):
        """It has the same GPS time as the beacon before it, which only the station has."""
        def old(f):
            f.unsaved = {3000, 3010}
            f.stations[0].heard -= {3010}
            f.change([3010], time=T0 + 3000)
            f.sent[3010] = 40
        s = judge(flight(old))
        self.assertEqual((line(s, MESSAGES).value, line(s, WHOLE).how),
                         ("27, 4 of them made above 25 km", "683 of 780 beacons. The card holds 778 of them."))

    def test_message_that_the_card_contradicts(self):
        def foreign(files):
            with open(files["inbox"], "a") as f:
                f.write(f"{T0 + 3040},mail,99,{T0 + 3020},good,{FOREIGN.hex()}\n")
        s = judge(edit=foreign)
        self.assertEqual(line(s, MESSAGES).value, "26, 4 of them made above 25 km")
        self.assertIn("contradict the card, and are not counted: 1.", s.report())


class Window(unittest.TestCase):
    """The time in which the station was off, and its declaration in the flight record."""

    def alone(self, *changes, **given):
        return line(judge(flight(*changes), **given), ALONE)

    def entries(self, *changes):
        def change(f):
            for at, entry in changes:
                f.entries.insert(at, entry)
        return change

    def test_declaration(self):
        def forget(f):
            del f.entries[1]
        window = {"start_s": 100, "end_s": 1000}
        self.assertEqual((self.alone(forget).state, self.alone(forget).value), (FAIL, "not declared"))
        after = self.alone(forget, self.entries((2, (5, "window", window))))
        self.assertEqual((after.state, after.value), (FAIL, "not declared"))
        two = self.alone(self.entries((1, (-7150, "window", window))))
        self.assertIn("off from 1:45:00 to 2:01:00 after it. What", two.how)           # the last one before the release counts
        two = judge(flight(self.entries((3, (5, "window", window)))))
        self.assertEqual(states(two), {})
        self.assertIn("Line 4 of the flight record declares a window after the release. It is not used.", two.report())
        for start, end in ("soon", 5), (None, 5), (1e300, 1e301), (6300, 6300), (7260, 6300), (0, 86_400), (10 ** 400, 5), ([1], 5):
            x = self.alone(self.entries((2, (-9, "window", {"start_s": start, "end_s": end}))))
            self.assertEqual((x.state, x.value, "cannot be read" in x.how), (FAIL, "not declared", True), start)
        self.assertEqual(self.alone(self.entries((2, (-9, "window", {"start_s": 6300})))).value, "not declared")

    def test_declared_too_short(self):
        for end, state in (7200, PASS), (7199.9, FAIL):
            x = self.alone(self.entries((2, (-9, "window", {"start_s": 6300, "end_s": end}))))
            self.assertEqual((x.state, x.value), (state, "3 in 16.0 min" if state == PASS else "declared too short"))
        x = self.alone(self.entries((2, (-9, "window", {"start_s": 1799999999.7, "end_s": 1800000599.7}))))
        self.assertEqual(x.how, "The flight record declares a window of 10.0 min.")

    def test_declared_after_the_launch(self):
        """The release was typed late, and the window just before it. The altitude record knows when the balloon left."""
        def late(f):
            f.entries[1:3] = [(61.25, *f.entries[1][1:]), (100, "release", {})]
        x = self.alone(late)
        self.assertEqual((x.state, x.value, x.how), (FAIL, "declared too late", "The window entry in the flight record is from 0:01:00 "
                                                                                "after the launch."))

    def test_release_typed_twice(self):
        """The first one was too early. T+ counts from the newest one, but only what stands before the first one was declared in time."""
        def twice(f):
            f.entries[2:3] = [(-600, "release", {}), (-300, "window", {"start_s": 100, "end_s": 1000}), (0, "release", {})]
        s = judge(flight(twice))
        self.assertEqual(states(s), {})
        self.assertIn("off from 1:45:00 to 2:01:00 after it.", line(s, ALONE).how)
        self.assertNotIn("than declared", line(s, ALONE).how)
        self.assertNotIn("The flight record has the release", s.report())
        self.assertIn("Line 4 of the flight record declares a window after the release. It is not used.", s.report())

    def test_no_release(self):
        def forget(f):
            del f.entries[2]
        self.assertEqual((self.alone(forget).state, self.alone(forget).value), (FAIL, "not declared"))

    def test_broken_chain(self):
        def edit(at):
            def change(files):
                lines = files["record"].read_bytes().split(b"\n")
                lines[at] = lines[at].replace(b'"kind"', b'"Kind"' if at == 3 else b' "kind"')
                files["record"].write_bytes(b"\n".join(lines))
            return change
        for at in 0, 1, 2:                                                              # plan, window, release
            x = self.alone(edit=edit(at))
            self.assertEqual((x.state, "chain of the flight record is broken" in x.how), (NOT, True))
        def twice(f):                                                    # changed between the first release and the newest one
            f.entries[2:3] = [(-600, "release", {}), (-300, "note", {"text": "not yet"}), (0, "release", {})]
        self.assertEqual((self.alone(twice).state, self.alone(twice, edit=edit(4)).state), (PASS, NOT))
        s = judge(edit=edit(3))                                                         # the note at the end, nothing follows it
        self.assertEqual(states(s), {})

        def later(f):
            f.entries += [(LAST + 5, "note", {"text": "a"}), (LAST + 6, "note", {"text": "b"})]
        s = judge(flight(later), edit=edit(4))
        self.assertEqual(states(s), {})
        self.assertIn("The flight record: line 6 does not follow", s.report())

    def test_not_flown_as_declared(self):
        x = self.alone(off(6400, 7400))
        self.assertEqual(x.state, PASS)
        self.assertIn("It began 100 s later than declared. It ended 140 s later than declared.", x.how)
        self.assertIn("It began 5 s later than declared. It ended 5 s earlier than declared.", self.alone(off(6305, 7255)).how)
        x = self.alone()
        self.assertNotIn("than declared", x.how)
        self.assertIn("between 1:41:36, when the payload fell below 25 km, and the landing.", x.how)
        self.assertEqual((self.alone(off(5000, 6000)).state, self.alone(off(5000, 6000)).value), (FAIL, "never off"))      # above 25 km

    def test_only_the_time_below_25_km_counts(self):
        """It falls below 25 km at 6095 s. The times in the log are 1.25 s later than the GPS time."""
        x = self.alone(off(6020, 7000))
        self.assertEqual((x.state, x.value), (PASS, "3 in 15.1 min"))
        self.assertIn("It began 280 s earlier than declared. It ended 260 s earlier than declared. It began 76 s too high.", x.how)
        self.assertEqual(self.alone(off(6020, 6996.25)).state, PASS)                    # exactly 900 s
        self.assertEqual((self.alone(off(6020, 6996)).state, self.alone(off(6020, 6996)).value), (FAIL, "3 in 14.996 min"))
        for ahead in range(1, 10):                                       # 900 s stay 900 s, whatever the computer does with fractions
            self.assertEqual(self.alone(off(6300, 7200), lambda f: setattr(f.stations[0], "clock", ahead / 10)).state, PASS)
        x = self.alone(off(6050, 7500), sent([6080, 7480]))                             # one from too high, one that came too late
        self.assertEqual((x.state, x.value), (FAIL, "0 in 23.4 min"))
        x = self.alone(off(6880, 8300), sent([7000, 7760]))                             # the second one came after the landing
        self.assertEqual((x.state, x.value), (PASS, "1 in 15.2 min"))

        def low(f):                                                      # it never came above 25 km, so the whole fall counts
            f.change(sim.TIMES, alt_cm=0)
            for t in sim.TIMES:
                f.change([t], alt_cm=round(sim.height(t) * 80))
        self.assertIn("between 1:39:51, when the payload fell below 25 km, and the landing.", self.alone(low).how)

    def test_two_stops(self):
        """What counts is the stop that is long enough, and of those the one that was declared."""
        def stops(*times):
            def change(f):
                s = f.stations[0]
                s.rows[1:3] = [(t, "start" if n % 2 else "stop", b"") for n, t in enumerate(times)]
                s.heard = {t for t in sim.TIMES if not any(a <= t < b for a, b in zip(times[::2], times[1::2]))}
            return change
        x = self.alone(stops(6321, 6329, 6400, 7360))                                   # a stop of 8 s in the declared time
        self.assertEqual((x.state, x.value), (PASS, "3 in 16.0 min"))
        x = self.alone(stops(6100, 6200, 6300, 7260))                                   # and one before it
        self.assertEqual((x.state, x.value), (PASS, "3 in 16.0 min"))
        slow = hang(6590, 500)                                                          # it lands at 8290 s: time for two long stops
        self.assertEqual(self.alone(slow, stops(6300, 7260, 7270, 8280)).value, "3 in 16.0 min")       # the declared one, not the longest
        self.assertEqual(self.alone(slow, stops(6300, 7000, 7050, 8100)).value, "3 in 17.5 min")       # the one that is long enough

    def test_station_was_on(self):
        for rows in ([(-700, "start", b""), (8440, "stop", b"")],                       # never off
                     [(-700, "start", b""), (6300, "stop", b""), (7250, "bad_crc", b"x"), (7260, "start", b"")],      # it heard something
                     [(-700, "start", b""), (7260, "start", b""), (8440, "stop", b"")],                               # it broke down
                     [(-700, "start", b""), (6300, "stop", b"")]):                      # nothing shows when it was switched on again
            def change(f):
                f.stations[0].rows = rows
                f.stations[0].heard = {t for t in f.stations[0].heard if t < 6300 or rows[-1][0] > 7000}
            self.assertEqual(self.alone(change).state, FAIL)
        self.assertIn("The receive log shows no time in that part of the flight with a stop before it and a start after it.",
                      self.alone(change).how)

    def test_damaged_row_while_the_station_was_off(self):
        """It was on when it wrote that row, and nobody knows since when."""
        for damage in "\x00garbage", "1800007000.000,good,45,-110.0,-5.25,300,ab", "1800007000.000,gone,,,,,", "x,stop,,,,,":
            def change(files):
                rows = files["radio"][0].read_text().splitlines()
                rows.insert(next(n for n, r in enumerate(rows) if ",stop," in r) + 1, damage)
                files["radio"][0].write_text("\n".join(rows))
            s = judge(edit=change)
            self.assertEqual((line(s, ALONE).state, line(s, ALONE).value), (FAIL, "never off"), damage)
            self.assertIn("Rows of receive log 1 that cannot be read, and are left out: 1.", s.report())

        def last(files):                                                                # the same with a second log, after its last stop
            rows = files["radio"][0].read_text().splitlines()
            files["radio"][0].write_text("\n".join(rows + ["garbage"]))
        self.assertEqual(states(judge(edit=last)), {})

    def test_every_station_must_be_off(self):
        def change(f):
            f.stations.append(Station())                                                # off as declared, but the first one is on
            f.stations[0].rows = [(-700, "start", b""), (8440, "stop", b"")]
        self.assertEqual(self.alone(change).value, "never off")

        def short(f):
            f.stations.append(Station())                                                # on for a while only, as the first one is on
            f.stations[1].rows, f.stations[1].heard = [(1000, "start", b""), (2000, "stop", b"")], set()
        self.assertEqual(self.alone(short).value, "3 in 16.0 min")

    def test_two_logs_of_one_station(self):
        """Off on purpose needs a stop at the end of the first log. A crash leaves none."""
        for end, state in ([(6300, "stop", b"")], PASS), ([], FAIL):
            def split(f):
                second = Station()
                second.rows = [(7260, "start", b""), (8440, "stop", b"")]
                f.stations[0].rows = [(-700, "start", b""), *end]
                f.stations[0].heard, second.heard = ({t for t in f.stations[0].heard if (t > 6300) == late} for late in (False, True))
                f.stations.append(second)
            self.assertEqual(self.alone(split).state, state)

    def test_receiver_ran_after_the_last_stop(self):
        """An unreadable row shows that, and nobody knows from when on."""
        def split(f):
            f.stations.append(Station())
            f.stations[0].rows = [(-700, "start", b""), (6300, "stop", b"")]
            f.stations[1].rows = [(7260, "start", b""), (8440, "stop", b"")]
            f.stations[0].heard, f.stations[1].heard = set(range(-600, 6300, 10)), set(range(7260, 8400, 10))

        def torn(files):
            files["radio"][0].write_text(files["radio"][0].read_text() + "18000")
        self.assertEqual((self.alone(split).state, self.alone(split, edit=torn).state), (PASS, FAIL))

    def test_clock_set_in_flight(self):
        """The station's computer was an hour behind and got the right time while the receiver was off."""
        def behind(files):
            rows = files["radio"][0].read_text().splitlines()
            for i, row in enumerate(rows[1:], 1):
                t, rest = row.split(",", 1)
                if float(t) < T0 + 7000:
                    rows[i] = f"{float(t) - 3600:.3f},{rest}"
            files["radio"][0].write_text("\n".join(rows))
        x = self.alone(edit=behind, leave=["record"])
        self.assertEqual(x.state, NOT)
        s = judge(edit=behind)
        self.assertEqual([(round(b - a), round(b - T0)) for a, b in s.flight.off], [(960, 7259)])

        def step(files):                                                                # or 30 s after the start, while it ran
            rows = files["radio"][0].read_text().splitlines()
            for i, row in enumerate(rows[1:], 1):
                t, rest = row.split(",", 1)
                rows[i] = f"{float(t) - 3600 * (float(t) < T0 + 7290):.3f},{rest}"
            files["radio"][0].write_text("\n".join(rows))
        s = judge(edit=step, leave=["card", "record"], recovered=True)
        self.assertEqual(line(s, WHOLE).value, "87.7%")
        self.assertEqual([(round(b - a), round(b - T0)) for a, b in s.flight.off], [(960, 7259)])

    def test_clock_set_before_the_launch(self):
        """The station hears nothing after its window, so no beacon tells what its clock showed then. It goes by those right before the
        window, not by the first ones of the log. The report says that nothing checks this."""
        def again(f):                                                    # the receiver was stopped while the clock was set
            f.stations[0].rows += [(-405, "stop", b""), (-395, "start", b"")]
        quiet = deaf(range(6300, LAST + 1, 10))
        for wrong in -3600, -420, 420:
            for more in (), (again,):
                for end, value, state in (6600, "1 in 5.0 min", FAIL), (6900, "2 in 10.0 min", FAIL), (7260, "3 in 16.0 min", PASS):
                    s = judge(flight(off(6300, end), quiet, *more), edit=clock(lambda t: wrong * (t < -400)))
                    self.assertEqual((line(s, ALONE).value, line(s, ALONE).state), (value, state), (wrong, end))
                    self.assertIn("Receive log 1 has a time without a dated beacon. It goes by the clock as it was before that, or else "
                                  "after it. If somebody set the clock then, the times are wrong.", s.flight.notes)

    def test_second_log_without_a_beacon(self):
        """The receiver was started again under another name and hears nothing any more. It has the clock of the log from the same place."""
        def split(f):
            a, b = f.stations[0], Station()
            a.rows, b.rows = [(-700, "start", b""), (6300, "stop", b"")], [(6900, "start", b""), (8440, "stop", b"")]
            a.heard, b.heard = set(range(-600, 6300, 10)), set()
            a.clock, b.clock, b.place = ahead, ahead, place
            f.stations.append(b)
        note = "Receive log 2 has no beacon with a date, so nothing shows whether its clock was right. "
        for ahead in 0, 420, -420:
            place = Station().place
            s = judge(flight(split))
            self.assertEqual((line(s, ALONE).value, line(s, ALONE).state), ("2 in 10.0 min", FAIL), ahead)
            self.assertIn(note + "Its times go by the other log from the same place.", s.flight.notes)
        place = None                                                     # a car, for example: 420 s behind like the station, but who knows
        for more in (), (lambda f: setattr(f.stations[0], "place", None),):
            s = judge(flight(split, *more))
            self.assertEqual(line(s, ALONE).value, "1 in 3.0 min")
            self.assertIn(note + "Its times are used as they are.", s.flight.notes)
        ahead, place = 0, Station().place                                # the clock was set before the launch: the time next to it counts
        for wrong in 420, -420:
            s = judge(flight(split), edit=clock(lambda t: wrong * (t < -400)))
            self.assertEqual(line(s, ALONE).value, "2 in 10.0 min", wrong)

    def test_first_log_without_a_beacon(self):
        """That computer wrote the flight record, too, so the clock by the other log from the same place counts for the release."""
        def deaf_one(f):
            a, b = Station(), f.stations[0]
            a.rows, a.heard, a.clock, b.clock = [(-700, "start", b""), (LAST + 50, "stop", b"")], set(), ahead, ahead
            f.stations.insert(0, a)
        for ahead in 0, 420, -420:
            self.assertAlmostEqual(judge(flight(deaf_one)).flight.zero, T0, delta=2, msg=ahead)          # a beacon needs 1.25 s to arrive

    def test_clock_of_the_station_is_behind(self):
        """Then it dates what comes over the web too early. The receive log shows by how much."""
        def web(files):
            rows = files["inbox"].read_text().splitlines()
            rows[1:] = [f"{float(r.split(',')[0]) - 400:.3f},{route},{r.split(',', 2)[2]}" for r in rows[1:]]
            files["inbox"].write_text("\n".join(rows) + "\n")

        def slow(f):
            f.stations[0].clock = -400.0
        route = "web"
        s = judge(flight(slow), edit=web)
        self.assertEqual((states(s), line(s, DELAY).value), ({}, "39 s"))
        self.assertIn("By receive log 1 its clock was behind, so up to 399 s are added to those arrivals.", s.report())
        self.assertIn(" Our own computer dated 26 of them, which came over the web. Its clock was checked only if it is that of receive "
                      "log 1.", line(s, DELAY).how)
        route = "mail"                                                                  # that is dated by the mail server
        self.assertEqual(line(judge(flight(slow), edit=web), DELAY).state, NOT)

        def late(files):                                                 # ahead: they came sooner than it says, and nothing is taken off
            files["inbox"].write_text(files["inbox"].read_text().replace(",mail,", ",web,"))
        s = judge(flight(lambda f: setattr(f.stations[0], "clock", 30.0), sent(range(30, LAST, 300), 70)), edit=late)
        self.assertEqual((line(s, DELAY).value, s.flight.notes), ("70 s", ["The clock of receive log 1 was 31 s ahead of GPS time. "
                                                                           "Its times are corrected by that."]))


class OurClock(unittest.TestCase):
    """What the live screen tells the scorer about it, if no beacon by radio shows it."""

    def read(self, route="mail", **given):
        f = Flight()
        f.stations[0].clock, f.route = 300.0, route
        f.entries += [(t, "note", {"text": "all is well"}) for t in (600, 1200)]
        with tempfile.TemporaryDirectory() as folder:
            files = f.save(folder, 3003)
            return score.Flight(inbox=files["inbox"], record=files["record"], now=T0 + 3303, **given)

    def test_it_is_ahead(self):
        """By 300 s. It dated the flight record and what came over the web, but not what came by mail."""
        for route in "web", "mail":
            f = self.read(route, fast=300)
            self.assertEqual((f.now, f.released()[2]), (T0 + 3003, T0))
            self.assertEqual({arrived - sent for arrived, sent, _ in f.messages.values()}, {20}, route)

    def test_it_was_set(self):
        """By 100 s when the flight record had two lines, and by -30 s when it had four. What was written before is moved by as much."""
        f, moved = self.read(), self.read(jumps=[(2, 100), (4, -30)])
        self.assertEqual([moved.typed(n) - f.typed(n) for n in range(len(f.record))], [70, 70, -30, -30, 0])


class ReceiveLog(unittest.TestCase):
    """The reader alone. Seconds are GPS time, and ahead(t) is how far the computer's clock was ahead then."""

    def read(self, *runs, ahead=lambda t: 0, change={}, also=(), sets=()):
        """runs: (start, stop, seconds of the beacons that it heard). change: {second: what is different in that beacon}. also: (second,
        beacon) of what somebody else sent. sets: what the live screen saw, see logs.Log."""
        rows = [(t, word, None) for start, stop, _ in runs for t, word in ((start, "start"), (stop, "stop"))]
        rows += [(t, "good", replace(made(t, t // 10), **change.get(t, {}))) for _, _, times in runs for t in times]
        rows += [(t, "good", b) for t, b in also]
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder, "log.csv")
            path.write_text("time,result,size,rssi_dbm,snr_db,offset_hz,data\n" + "".join(
                f"{T0 + t + ahead(t):.3f},{word}," + (f"45,-110.0,-5.25,300,{beacon.encode(b).hex()}\n" if b else ",,,,\n")
                for t, word, b in sorted(rows, key=lambda row: row[0])))
            return logs.Log(path, sets)

    def test_clock_that_is_set_while_it_runs(self):
        """By 30 s, after 120 of 200 beacons. Each time goes by the beacons near it."""
        log = self.read((-5, 2005, range(0, 2000, 10)), ahead=lambda t: 30 * (t >= 1200), change={500: BLIND, 1500: BLIND})
        self.assertEqual([(t - T0, b.counter) for t, b in log.heard if not b.valid & beacon.FIX], [(500, 50), (1500, 150)])
        self.assertEqual([(run.start - T0, run.end - T0) for run in log.runs], [(-5, 2005)])
        self.assertEqual([log.shift(T0 + t) for t in (-5, 700, 1700, 2035)], [0, 0, 30, 30])

    def test_what_the_clock_shows_now(self):
        """The middle one of the last three beacons with a new date. When the GPS falls silent the payload repeats its last date, and that
        says nothing about our clock."""
        log = self.read((-5, 305, range(0, 300, 10)), ahead=lambda t: {250: 5, 260: 7, 270: 90}.get(t, 0),
                        change={t: {"time": T0 + 270} for t in (280, 290)})
        self.assertEqual((log.newest(), [b.counter for _, b in log.heard if not log.new(b)]), (7, [28, 29]))

    def test_clock_that_is_set_after_the_gps_fell_silent(self):
        """Three beacons repeat the date of the one before. Then the clock is set by 100 s, and only two more beacons come."""
        log = self.read((-5, 305, range(0, 300, 10)), ahead=lambda t: 100 * (t >= 280),
                        change={t: {"time": T0 + 200} for t in (210, 220, 230)})
        self.assertEqual([t - T0 for t, _ in log.heard], list(range(0, 300, 10)))

    def test_run_without_a_position(self):
        """It goes by the rest of the log."""
        log = self.read((0, 505, range(10, 500, 10)), (600, 620, [610]), (700, 1005, range(710, 1000, 10)), ahead=lambda t: 3600,
                        change={610: BLIND})
        self.assertEqual([(run.start - T0, run.end - T0) for run in log.runs], [(0, 505), (600, 620), (700, 1005)])
        self.assertEqual([t - T0 for t, b in log.heard if b.counter == 61], [610])

    def test_clock_that_is_set_near_a_run_without_a_date(self):
        """It goes by the last three beacons before it, or else by the first three after it."""
        runs, change = [(0, 505, range(10, 500, 10)), (600, 620, [610]), (700, 1005, range(710, 1000, 10))], {610: BLIND}
        for part, ahead in (runs, lambda t: 100 * (t > 465) + 100 * (t > 650)), (runs[1:], lambda t: 100 + 100 * (t > 735)):
            log = self.read(*part, ahead=ahead, change=change)
            self.assertEqual([(run.start - T0, run.end - T0) for run in log.runs], [(a, b) for a, b, _ in part])

    def test_wrong_gps_time(self):
        """Too late or too early, and it does not fit the beacons next to it. When it was received counts."""
        for wrong in 3600, 500, -500:
            log = self.read((-5, 505, range(0, 500, 10)), change={250: {"time": T0 + 250 + wrong}})
            self.assertEqual([t - T0 for t, _ in log.heard], list(range(0, 500, 10)))
            self.assertEqual([(run.start - T0, run.end - T0) for run in log.runs], [(-5, 505)])

    def test_wrong_dates_in_a_row(self):
        """The counter and the computer's clock go on evenly. So it is the GPS time that jumps."""
        wrong = {t: {"time": T0 + t + 20 * 86_400} for t in (*range(300, 600, 10), *range(940, 1000, 10))}
        wrong[400]["time"] = wrong[390]["time"]                          # it repeats the position of the one before
        for ahead in 0, 7200:
            log = self.read((-5, 1005, range(0, 1000, 10)), ahead=lambda t: ahead, change=wrong)
            self.assertEqual([t - T0 for t, _ in log.heard], list(range(0, 1000, 10)))
            self.assertEqual([(run.start - T0, run.end - T0) for run in log.runs], [(-5, 1005)])
            new = {10 * b.counter for b, new in log.misdated.items() if new}
            self.assertEqual((len(log.misdated), set(wrong) - new), (36, {300, 400, 410, 940}))
            self.assertEqual(log.shift(T0 + 450 + ahead), ahead)

    def test_wrong_date_or_wrong_clock(self):
        """What jumps against the counter was wrong. If the counter began again, the clock can have been set while the receiver was off."""
        def late(start, end):
            return {t: {"time": T0 + t + 20 * 86_400} for t in range(start, end, 10)}

        def again(start, end):
            return {t: {"counter": (t - start) // 10} for t in range(start, end, 10)}
        one, two = [(-5, 1005, range(0, 1000, 10))], [(-5, 505, range(0, 500, 10)), (600, 1005, range(610, 1000, 10))]
        both = {t: {**x, **late(700, 1000)[t]} for t, x in again(700, 1000).items()}
        for runs, clock_set, change, wrong in (
                (one, 970, {}, 0), (one, 30, {}, 0),                     # somebody sets the clock an hour ahead
                (one, 970, late(640, 940), 30), (one, 800, late(300, 600), 30),                           # and some dates are wrong, too
                (one, 9999, late(0, 60), 6), (two, 9999, late(610, 1000), 39),                            # at the start, or in a whole run
                (one, 9999, both, 30),                                   # wrong since the logger began again
                (two, 550, again(610, 1000), 0), (two, 550, {}, 0),      # set while the receiver was off
                ([two[0], (2400, 3105, range(2500, 3100, 10))], 1000,                              # the logger's clock is 3% slow
                 {t: {"counter": round(t / 10.3)} for t in range(2500, 3100, 10)}, 0)):
            with self.subTest(clock_set=clock_set, wrong=wrong, runs=len(runs)):
                log = self.read(*runs, ahead=lambda t: 3600 * (t >= clock_set), change=change)
                self.assertEqual([t - T0 for t, _ in log.heard], [t for _, _, times in runs for t in times])
                self.assertEqual((len(log.misdated), [(run.start - T0, run.end - T0) for run in log.runs]),
                                 (wrong, [(start, end) for start, end, _ in runs]))

    def test_a_date_that_only_its_sender_vouches_for(self):
        """A beacon carries no key, so anybody can send one with a date and a counter of his choice. Before, the newest beacon of a log
        began a new part of it if its counter went on as its date did, and it was dated by itself: one beacon that was dated an hour
        ahead moved the clock of the live screen by an hour. Now such beacons are dated by when they were heard."""
        for n in 1, 4, 6:
            also = [(491 + k, replace(made(491 + k, 409), time=T0 + 4091 + k, lat_e7=5_000_000)) for k in range(n)]
            log = self.read((-5, 505, range(0, 500, 10)), also=also)
            self.assertEqual([t - T0 for t, b in log.heard if b.lat_e7], [491 + k for k in range(n)])
            self.assertEqual((log.newest(), len(log.misdated), [(run.start - T0, run.end - T0) for run in log.runs]), (0, n, [(-5, 505)]))

    def test_who_sends_more_often_counts_no_more(self):
        """Five beacons a second for 200 s, dated an hour ahead with a counter to match, while the payload is heard every 10 s. Before,
        the first of them began a new part of the log, and from there on the beacons of the payload were dated an hour ahead too."""
        flood = [(500.1 + 0.2 * k, replace(made(500 + k // 5, 410 + k // 50), time=T0 + 4100 + k // 5, lat_e7=5_000_000 + k))
                 for k in range(1000)]
        log = self.read((-5, 1005, range(0, 1000, 10)), also=flood)
        self.assertEqual([t - T0 for t, b in log.heard if not b.lat_e7], list(range(0, 1000, 10)))
        self.assertEqual((log.newest(), len(log.misdated), [(run.start - T0, run.end - T0) for run in log.runs]), (0, 1000, [(-5, 1005)]))

    def test_one_early_beacon_buys_a_burst_nothing(self):
        """As in the third review. One beacon 50 s before the payload's first, dated an hour ahead, and from 500 s on five a second
        for 200 s with that hour and counters to match. A level counted each of its beacons, up to one in 10 s since its first. With
        the early beacon the whole burst counted, so it led from its 53rd beacon on, and by the end of it the 71 beacons of the
        payload were all dated an hour off. Now a level counts the 10-s steps of our clock in which it was heard: 21 for the
        burst with its early beacon, and 71 for the payload."""
        flood = [(-50, replace(made(-50, 355), time=T0 + 3550, lat_e7=4_999_999))]
        flood += [(500.1 + 0.2 * k, replace(made(500 + k // 5, 410 + k // 50), time=T0 + 4100 + k // 5, lat_e7=5_000_000 + k))
                  for k in range(1000)]
        log = self.read((-55, 705, range(0, 701, 10)), also=flood)
        self.assertEqual([t - T0 for t, b in log.heard if not b.lat_e7], list(range(0, 701, 10)))
        self.assertEqual((log.newest(), len(log.misdated), [(run.start - T0, run.end - T0) for run in log.runs]), (0, 1001, [(-55, 705)]))

    def test_two_beacons_at_once_count_as_one_step_and_a_little(self):
        """A level counts the 10-s steps of our clock in which it was heard, but no more of them than the time since its first beacon
        allows. The payload was heard once. Then two beacons come a second apart, dated an hour ahead, one on each side of a step of
        our clock. They count as one step and a tenth: that is more than the payload's one, so their date stands, but only until
        the payload is heard again. Without that limit they would count as two steps, as many as the payload has after its second
        beacon, and of two dates heard as often the one that led stands: the hour would stay until the payload's third beacon."""
        pair = [(t, replace(made(t, 360 + n), time=T0 + t + 3600, lat_e7=5_000_000 + n)) for n, t in enumerate((9, 10))]
        for ours, newest in ([5], -3600), ([5, 15], 0), ([5, 15, 25], 0):
            self.assertEqual(self.read((-5, 35, ours), also=pair).newest(), newest, ours)

    def test_one_beacon_in_the_first_step_and_one_in_each_after_it(self):
        """What stays open as long as a beacon carries no key, as in the fourth review. A level counts its 10-s steps, but no more of
        them than the time since its first beacon allows. Who is heard once in the payload's first step, once more in the next
        step before the payload, and from there on every 10 s, counts a little more than the payload each time his beacon comes:
        his hour stands from each of his beacons to the payload's next, for as long as he sends, and the payload loses no
        beacon. Without his beacon in the first step nothing moves."""
        def hour(n, t):
            return t, replace(made(t, 360 + n), time=T0 + t + 3600, lat_e7=5_000_000 + n)
        his = [hour(n, t) for n, t in enumerate((9, *range(10, 600, 10)))]
        for first, end, newest in (0, 11, -3600), (0, 16, 0), (0, 291, -3600), (0, 296, 0), (0, 591, -3600), (0, 596, 0), (1, 591, 0):
            log = self.read((-5, 605, [t for t in range(5, 600, 10) if t < end]), also=[row for row in his[first:] if row[0] < end])
            self.assertEqual(log.newest(), newest, (first, end))

    def test_who_loses_no_beacon_overtakes_a_payload_that_loses_some(self):
        """What stays open as long as a beacon carries no key. The dates that were heard in the most 10-s steps of our clock are right,
        and a sender near the receiver is heard in every step, which a payload far away is not. Here he begins 25 s after the
        payload: one beacon every 10 s, dated an hour ahead with a counter to match. While the payload has lost two beacons or
        fewer, nothing moves. With the third one he was heard in more steps, and from there on his hour stands, also after the
        payload is heard again without a gap."""
        strange = [(t, replace(made(t, 360 + t // 10), time=T0 + t + 3600, lat_e7=5_000_000 + t)) for t in range(25, 1000, 10)]
        for lost, newest in ((300, 310), 0), ((300, 310, 320), -3600), ((300, 310, 320, 330), -3600):
            log = self.read((-5, 1005, [t for t in range(0, 1000, 10) if t not in lost]), also=strange)
            self.assertEqual(log.newest(), newest, lost)

    def test_dates_that_come_while_the_payload_is_silent(self):
        """What stays open as long as a beacon carries no key. Six beacons in a row, over 45 s or more, are taken for a clock that was set
        back, if none of the payload comes between them. One whose date falls behind is taken at once for a clock that was set
        forward, but by no more than the time since the payload was heard. Both end with the next beacon of the payload here,
        where it was heard 50 times before them: see the next test."""
        def ahead(t, k):                                                 # dated an hour ahead, with a counter to match
            return t, replace(made(t, 360 + t // 10), time=T0 + t + 3600, lat_e7=5_000_000 + k)

        def behind(t, by):
            return t, replace(made(t, (t - by) // 10), time=T0 + t - by, lat_e7=5_000_000)
        six, quiet, back = [ahead(505 + 9 * k, k) for k in range(6)], range(0, 500, 10), [*range(0, 500, 10), 600]
        for n, (ours, also, heard, newest) in enumerate((
                (quiet, six, [t + 3600 for t, _ in six], -3600),         # from 505 to 550 s
                (quiet, six[:5], [t for t, _ in six[:5]], 0),
                (quiet, [ahead(505 + 12 * k, k) for k in range(5)], [505 + 12 * k for k in range(5)], 0),    # five, in 48 s
                (quiet, [ahead(505 + 8 * k, k) for k in range(6)], [505 + 8 * k for k in range(6)], 0),      # in 40 s
                ([*quiet, 530], six, [t for t, _ in six], 0),            # one of the payload comes between them
                (back, six, [t for t, _ in six], 0),                     # the payload is heard again at 600 s
                (quiet, [behind(550, 50)], [500], 0), (back, [behind(550, 50)], [550], 0),
                (quiet, [behind(550, 70)], [550], 0))):                  # more than the 60 s since the payload was heard
            log = self.read((-5, 705, ours), also=also)
            self.assertEqual(([t - T0 for t, b in log.heard if b.lat_e7], log.newest()), (heard, newest), n)

    def test_six_in_a_row_stand_longer_where_a_part_is_young(self):
        """What stays open as long as a beacon carries no key, as in the fourth review. Six beacons in a row, one in each 10-s step,
        set the clock ahead while the payload is silent. Its next beacon takes that back only if the payload was then heard in
        more steps of that part than they were: after six steps before them it was. After five, their hour stands until its
        second beacon, and after three until its fourth."""
        def ahead(t, k):
            return t, replace(made(t, 360 + t // 10), time=T0 + t + 3600, lat_e7=5_000_000 + k)
        for before, after, newest in (6, 1, 0), (5, 1, -3600), (5, 2, 0), (3, 3, -3600), (3, 4, 0):
            last = 10 * (before - 1)
            ours = [*range(0, last + 1, 10), *(last + 110 + 10 * k for k in range(after))]
            log = self.read((-5, last + 255, ours), also=[ahead(last + 15 + 10 * k, k) for k in range(6)])
            self.assertEqual(log.newest(), newest, (before, after))

    def test_a_level_reaches_40_s_to_each_side_of_its_first_beacon(self):
        """What stays open as long as a beacon carries no key, as in the fourth review. Dates are of one kind while they lie within 40 s
        of the first of that kind in a part of the log. Without a strange beacon that first one is the payload's: two beacons
        dated 38 s back move the clock by that much, and dated 45 s back they move nothing and are found wrong. If the first row
        of the part is a strange beacon dated 39 s back, the payload's dates lie at one edge of the kind that it began: two
        beacons dated up to 79 s back move the clock then."""
        def back(t, by, n):
            return t, replace(made(t, 400 + n), time=T0 + t - by, lat_e7=5_000_000 + n)
        first = [back(-3, 39, 0)]
        for before, by, newest in ((), 38, 38), ((), 45, 0), (first, 45, 45), (first, 79, 79), (first, 81, 0):
            log = self.read((-5, 1005, range(0, 1000, 10)), also=[*before, back(1003, by, 1), back(1004, by, 2)])
            self.assertEqual((log.newest(), len(log.misdated)), (newest, 2 * (not newest)), (len(before), by))

    def test_of_two_dates_heard_as_often_the_older_one_stands(self):
        """The log has one beacon of the payload, and then one that is dated an hour ahead with a counter to match. Each date was heard
        once, so the older one stands, and our clock is not moved. What stays open: if the strange one comes first, it stands
        until the payload was heard twice."""
        def hour(t):
            return t, replace(made(t, 360 + t // 10), time=T0 + t + 3600, lat_e7=5_000_000)
        log = self.read((-5, 25, [0]), also=[hour(11)])
        self.assertEqual((log.newest(), [bool(b.lat_e7) for b in log.misdated]), (0, [True]))
        self.assertEqual([self.read((-5, 25, ours), also=[hour(1)]).newest() for ours in ([10], [10, 20])], [-3600, 0])

    def test_dates_that_the_payload_repeats_are_no_wrong_dates(self):
        """A GPS that reports nothing leaves the date as it is, so in three beacons it is 10, 20 and 30 s old. That is no other level
        of our clock (APART), and none of the three counts as a beacon with a wrong date."""
        stale = {t: {"time": T0 + 200} for t in (210, 220, 230)}
        for ahead in 0, 7200:
            log = self.read((-5, 505, range(0, 500, 10)), ahead=lambda t: ahead, change=stale)
            self.assertEqual((log.misdated, [b.counter for _, b in log.heard if not log.new(b)]), ({}, [21, 22, 23]))

    def test_a_date_before_the_newest_one_shows_no_clock_that_was_set_forward(self):
        """A date that falls behind our clock is taken for a clock that was set forward only if it is not before the newest date that
        was heard, so nobody can claim more of it than the time since that beacon. Here the receiver is started again, and a beacon
        comes with a count that began again and a date of the day before. Or one comes with the payload's next count and a date
        15 s before its newest. The count speaks against neither, the date does: both are dated by when they were heard."""
        for runs, at, odd in (([(-5, 505, range(0, 500, 10)), (600, 705, [])], 650, replace(made(650, 0), time=T0 + 650 - 86_400)),
                              ([(-5, 705, range(0, 500, 10))], 550, replace(made(550, 50), time=T0 + 475))):
            log = self.read(*runs, also=[(at, replace(odd, lat_e7=5_000_000))])
            self.assertEqual(([t - T0 for t, b in log.heard if b.lat_e7], log.newest(), len(log.misdated)), ([at], 0, 1))

    def test_dates_that_fall_behind_do_not_win_by_lasting(self):
        """Six beacons in a row over 45 s show a clock that was set back, because nothing else can show one. A clock that was set
        forward shows with its first beacon or not at all. Here the receiver is started again and six beacons come, with counts that
        began again and dates of the day before: all six are dated by when they were heard, and our clock is not a day ahead."""
        also = [(605 + 9 * k, replace(made(605 + 9 * k, k), time=T0 + 605 + 9 * k - 86_400, lat_e7=5_000_000)) for k in range(6)]
        log = self.read((-5, 505, range(0, 500, 10)), (600, 705, []), also=also)
        self.assertEqual(([t - T0 for t, b in log.heard if b.lat_e7], log.newest(), len(log.misdated)),
                         ([605 + 9 * k for k in range(6)], 0, 6))

    def test_a_clock_that_the_live_screen_saw_being_set(self):
        """Back by 600 s at 800 s, while the receiver was off for longer than that. No row is older than the one before it, so the log
        alone shows it only with the sixth beacon after that, and until then it dates what it hears 600 s too early. The live
        screen has a second clock, which nobody can set. It tells the reader by how much the first one was set and how many rows the
        log had before that, and then the first beacon is dated right. That number may be too small. What stood in the log before
        is not touched. And a beacon dated as before the clock was set, which takes back what only the log showed, changes nothing
        then."""
        def read(last, sets=(), also=()):
            return self.read((-5, 305, range(0, 300, 10)), (1000, last + 8, range(1010, last + 1, 10)), ahead=lambda t: -600 * (t >= 800),
                             sets=sets, also=also)
        for last, sets, heard, start in ((1010, (), 410, 400), (1050, (), 450, 400), (1060, (), 1060, 1000),
                                         (1010, [(32, -600)], 1010, 1000), (1010, [(5, -600)], 1010, 1000),
                                         (1010, [(32, 600)], 410, 400), (1010, [(34, -600)], 410, 400)):
            log = read(last, sets)
            self.assertEqual((log.heard[-1][0] - T0, log.runs[1].start - T0, log.rows), (heard, start, 35 + (last - 1010) // 10),
                             (last, sets))
        old = (1065, replace(made(1065, 46), time=T0 + 465, lat_e7=5_000_000))
        for sets, heard in ((), 410), ([(32, -600)], 1010):
            self.assertEqual([t - T0 for t, _ in read(1060, sets, [old]).heard][-7:-1], [heard + 10 * k for k in range(6)])

    def test_inside_a_level_two_dates_move_our_clock(self):
        """What stays open, as in the third review. A level is 40 s wide, because a GPS that reports nothing leaves a date up to 30 s
        old, and inside it the dates of all beacons count alike. Two beacons after the payload's newest, dated 39 s back, are the
        middle one of the last three: our clock seems to be 39 s ahead, until the payload's next two. One such beacon moves
        nothing."""
        def back(t):
            return t, replace(made(t, t // 10), time=T0 + t - 39, lat_e7=5_000_000)
        for also, ours, newest in (([back(491), back(492)], range(0, 500, 10), 39), ([back(491)], range(0, 500, 10), 0),
                                   ([back(491), back(492)], range(0, 520, 10), 0)):
            log = self.read((-5, 525, ours), also=also)
            self.assertEqual((log.newest(), log.misdated), (newest, {}), (len(also), len(ours)))

    def test_the_run_of_a_time(self):
        """The clock was 100 s ahead in the first run. The nearest beacons in its last minutes are those of the second one."""
        log = self.read((-5, 1000, range(0, 910, 10)), (1110, 2005, range(1120, 2000, 10)), ahead=lambda t: 100 * (t <= 1000))
        self.assertEqual([log.shift(T0 + t) for t in (500, 1095, 1500)], [100, 100, 0])
        self.assertEqual([(run.start - T0, run.end - T0) for run in log.runs], [(-5, 1000), (1110, 2005)])

    def test_short_stop_does_not_hide_the_window(self):
        def more(f):
            for t in 1003, 6253, 7603:                                                  # between two beacons
                f.stations[0].rows += [(t, "stop", b""), (t + 5, "start", b"")]
        s = judge(flight(more))
        self.assertEqual((len(s.flight.off), line(s, ALONE).value), (4, "3 in 16.0 min"))


class Output(unittest.TestCase):
    def test_diagnostics(self):
        s = judge()
        usual = ["Received in the fall: 46.7%, 84 of 180 beacons.", "Received within 200 km: 87.7%, 684 of 780 beacons.",
                 "Received without the time in which the station was off: 100.0%, 684 of 684 beacons.",
                 "Longest silence above 25 km without that time: 10 s."]
        self.assertEqual(s.extras(), usual)
        s = judge(flight(off(5000, 6000), lambda f: f.change(range(3000, 4000, 10), lon_e7=30_000_000)))      # 334 km away
        self.assertEqual((line(s, SILENCE).state, line(s, SILENCE).value), (FAIL, "1,000 s"))
        self.assertEqual(s.extras(), ["Received in the fall: 100.0%, 180 of 180 beacons.",
                                      "Received within 200 km: 85.3%, 580 of 680 beacons.",
                                      "Received without the time in which the station was off: 100.0%, 680 of 680 beacons.",
                                      "Longest silence above 25 km without that time: 10 s."])
        self.assertEqual(judge(leave=["radio"]).extras(), [])
        for degrees, text in (0.7, usual[1]), (0.72, "Received within 200 km: 87.5%, 673 of 769 beacons."):   # 78 or 80 km further away
            s = judge(stations=[(0, -degrees, 300)])
            self.assertEqual(s.extras()[1], text)

        def more(f):                                                      # before the launch, after the landing, and for a moment
            f.stations[0].rows += [(t, "start" if n % 2 else "stop", b"") for n, t in enumerate((-503, -303, 1003, 1059, 8003, 8303))]
            f.stations[0].heard -= {t for t in sim.TIMES if -503 <= t < -303 or 1003 <= t < 1059 or 8003 <= t < 8303}
        self.assertEqual(judge(flight(more)).extras()[2],
                         "Received without the time in which the station was off: 99.3%, 679 of 684 beacons.")

    def test_seal(self):
        """The one that was sent belongs to the line before the first release."""
        def twice(f):
            f.entries.insert(3, (60, "release", {}))
        for f in Flight(), flight(twice):
            with tempfile.TemporaryDirectory() as folder:
                files = f.save(folder)
                lines = files["record"].read_bytes().split(b"\n")
                s = score.Score(score.Flight(**files))
            self.assertIn(f"Seal of the last line before the release: {flight_record.show(flight_record.seal(lines[1]))}. ", s.report())
        s = judge(flight(lambda f: f.entries.pop()))
        self.assertIn("The release is the last line of the flight record, so the chain does not show whether it was changed.", s.report())

    def test_headlines(self):
        s = judge(flight(pulses(range(1, 800)), sent([])))
        for text in "## Radio link: met\n", "## Satellite link: not met\n", "## Clock experiment: not met\n":
            self.assertIn(text, s.report())
        self.assertIn("Seconds of the flight without a clock reading: 799, the first of them 0:00:01 after the launch.", s.report())

    def test_span(self):
        for seconds, text in ((0, "0:00:00"), (3723.4, "1:02:03"), (-977, "-0:16:17"), (59.6, "0:01:00"), (90000, "25:00:00"),
                              (-0.2, "0:00:00")):
            self.assertEqual(score.span(seconds), text)

    def test_no_position(self):
        """The station may be somebody's home, and the landing somebody's garden."""
        def move(f):
            f.stations[0].place = 7.135791, -3.246802, 98765.0
            for t, b in f.beacons[0].items():
                f.beacons[0][t] = replace(b, lat_e7=79_753_100, lon_e7=-38_642_000 + b.lon_e7)
            f.unsaved = {3000}
            f.stations[0].rows.append((3003, "good", FOREIGN))
        with tempfile.TemporaryDirectory() as folder:
            judge(flight(move)).write(pathlib.Path(folder) / "new")
            text = "".join(p.read_text(encoding="utf-8") for p in (pathlib.Path(folder) / "new").iterdir())
        self.assertGreater(len(text), 100_000)
        self.assertEqual(re.findall(r"7\.1357|7\.975|3\.2468|3\.8\d{3}|71357|797531|32468|38\d{5}|98,?765", text), [])

    def test_files(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = pathlib.Path(folder)
            s = judge(flight(pulses(range(1, 11)), lambda f: f.change(range(3000, 3070, 10), valid=sim.ALL ^ beacon.BOARD)))
            s.write(folder)
            rows = (folder / "drift.csv").read_text(encoding="utf-8").splitlines()
            self.assertEqual(rows[0], "seconds_after_launch,part,board_c,clock_error_ppm")
            self.assertEqual(len(rows), 1 + 7780)
            # 11 s after the launch: the beacon at 10 s has 19.93 C. 2.5 - 0.0035 * 5.073 ** 2 = 2.41 ppm = 28.9 ticks, so 29 of 12 million
            self.assertEqual(rows[1], "11,climb,19.93,2.417")
            self.assertEqual(rows[1 + 7780 - 1], "7790,fall,20.00,3.250")          # 2.5 - 0.0875 + 0.8 = 3.2125 ppm = 38.55, so 39 ticks
            self.assertEqual(sum(r.split(",")[1] == "climb" for r in rows), 5980)
            self.assertEqual([r for r in rows if ",," in r],
                             [f"{t},climb,,{round(sim.drift(t) * 12) / 12:.3f}" for t in range(3021, 3040)])
            picture = ET.parse(folder / "drift.svg").getroot()
            dots = picture.findall("{*}circle")
            self.assertEqual(len(dots), 2 + 100 + 31)                              # two in the legend, then one a minute
            wide, high = (float(v) for v in picture.get("viewBox").split()[2:])
            for d in dots:
                self.assertTrue(4 <= float(d.get("cx")) <= wide - 4 and 4 <= float(d.get("cy")) <= high - 4)
            self.assertEqual((folder / "report.md").read_text(encoding="utf-8"), s.report())
            self.assertNotIn("SIMULATED", "".join(p.read_text(encoding="utf-8") for p in folder.iterdir()))
            judge(flight(pulses(range(0, LAST + 1))), leave=["card"], recovered=True).write(folder)       # no chart of an earlier run stays
            self.assertEqual({p.name for p in folder.iterdir()}, {"report.md", "drift.csv"})

    def test_outside(self):
        for windows, seconds in ([], 100), ([(10, 50)], 60), ([(10, 50), (20, 30)], 60), ([(40, 60), (10, 50)], 50), \
                ([(-50, -10), (90, 200)], 90), ([(-5, 105)], 0):
            self.assertEqual(score.outside(0, 100, windows), seconds, windows)

    def test_ticks(self):
        for low, high, text in ((-20, 20, "-20 -10 0 10 20"), (-4.6, 3.3, "-6 -4 -2 0 2 4"), (2.41, 2.42, "2.41 2.42"), (3, 3, "3 3.01"),
                                (-20.5, 20.5, "-30 -20 -10 0 10 20 30")):
            self.assertEqual(" ".join(f"{v:g}" for v in score.ticks(low, high)), text)

    def test_times(self):
        for text in "1800000000", "2027-01-15T08:00:00Z", "2027-01-15T08:00:00", "2027-01-15T10:00:00+02:00":
            self.assertEqual(score.when(text), T0)

    def run_it(self, *args):
        r = subprocess.run([sys.executable, score.__file__, *map(str, args)], capture_output=True, cwd=pathlib.Path(score.__file__).parent)
        return r.returncode, r.stdout.decode(), r.stderr.decode()

    def test_demo(self):
        with tempfile.TemporaryDirectory() as folder:
            code, text, _ = self.run_it("--demo", "--out", folder)
            files = {p.name: p.read_text(encoding="utf-8") for p in pathlib.Path(folder).iterdir()}
        self.assertEqual((code, set(files)), (0, {"report.md", "drift.csv", "drift.svg"}))
        self.assertEqual(text.split(), files["report.md"].split())
        clock = re.search(r"\*\*PASS\*\* Seconds with a clock reading: ([0-9.]+)%", files["report.md"])
        self.assertGreater(float(clock[1]), 99.5)        # its FPGA's count goes on by each interval, as measured: none is doubted
        self.assertIn("**SIMULATED DATA.", files["report.md"].splitlines()[2])
        self.assertEqual(files["drift.csv"].splitlines()[0], "# SIMULATED DATA")
        self.assertIn(">SIMULATED DATA.", files["drift.svg"])

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = pathlib.Path(folder)
            files = Flight().save(folder)
            code, text, _ = self.run_it("--out", folder / "out", "--card", files["card"], "--radio", files["radio"][0], 0, 0, 300,
                                        "--inbox", files["inbox"], "--record", files["record"])
            self.assertEqual((code, text.splitlines()[0]), (0, "# Flight score: FULL SUCCESS"))
            car = files["radio"][0].rename(folder / "car.csv")                         # its place belongs to its log, whatever the order
            for more, km in ((["--radio", car], ""), (["--radio", car, "--radio", car, 0, "-1.5", 0], "288.4 km"),
                             (["--radio", car, 0, "-1.5", 0, "--radio", car], "288.4 km")):
                code, text, _ = self.run_it("--out", folder / "out", "--card", files["card"], *more)
                self.assertIn(f"Greatest distance: {km}{', ' * bool(km)}target", text)
            for args, words in (([], "--out"), (["--out", folder], "nothing to score"),
                                (["--out", folder, "--inbox", files["inbox"]], "--recovered"),
                                *[(["--out", folder, "--card", files["card"], "--radio", car, *place], "LAT LON METRES")
                                  for place in ([0], [0, 0], [0, 0, 0, 0], ["a", 0, 0], [91, 0, 0], [0, 181, 0], ["nan", 0, 0], [car])]):
                code, _, error = self.run_it(*args)
                self.assertNotEqual(code, 0)
                self.assertIn(words, error)


if __name__ == "__main__":
    unittest.main()
