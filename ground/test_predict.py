"""python -m unittest test_predict   (from this folder)

Made-up balloons in made-up winds, moved second by second on the WGS84 earth. predict.py works in layers on a round earth, so the
landing it finds is compared with one that was worked out in another way. Positions start at 0 N 0 E or at another round number.
"""
import bisect
import contextlib
import io
import math
import pathlib
import random
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import beacon
import predict
from predict import NoEstimate, air, landing

T0 = 1_800_000_000
A, E2 = 6378137.0, 6.69437999014e-3                # WGS84
CALM, EAST = (lambda z: (0, 0)), (lambda z: (20, 0))


def turning(z):
    """Strongest at 12 km, and it turns by 12 degrees with every kilometre."""
    speed, angle = 5 + 2.5 * min(z, 24000 - z, key=abs) / 1000 if z < 24000 else 5, math.radians(z / 1000 * 12)
    return speed * math.sin(angle), speed * math.cos(angle)


def wild(rng, times):
    """A position for each of these times, somewhere between 20 and 60 degrees south. Too far for any step from or to the flights here."""
    return [(t, rng.uniform(-60, -20), rng.uniform(-170, 170), rng.uniform(0, 30000)) for t in times]


def moved(lat, lon, height, east, north):
    w = 1 - E2 * math.sin(math.radians(lat)) ** 2
    lat += math.degrees(north / (A * (1 - E2) / w ** 1.5 + height))
    return lat, (lon + math.degrees(east / ((A / math.sqrt(w) + height) * math.cos(math.radians(lat)))) + 180) % 360 - 180


def fly(wind=turning, lat=0.0, lon=0.0, site=300, climb=5.0, burst=31000, land=4.5, ground=None, wait=600, stay=0, chute=lambda z: 1,
        every=10):
    """Fixes (time, latitude, longitude, height) of a flight that is released at T0, and the landing in the same form. `stay`: seconds
    at the greatest height. `chute`: how many times faster than planned it falls at a height."""
    ground = site if ground is None else ground
    out, t, z = [(t, lat, lon, site) for t in range(T0 - wait, T0, every)], T0, site
    while z < burst + climb:
        if (t - T0) % every == 0:
            out.append((t, lat, lon, z))
        z, t = z + climb, t + 1
        lat, lon = moved(lat, lon, z, *wind(z))
    for t in range(t, t + stay + 1):
        if (t - T0) % every == 0 and stay:
            out.append((t, lat, lon, z))
            lat, lon = moved(lat, lon, z, *(every * v for v in wind(z)))
    top = t
    while z > ground:
        if (t - T0) % every == 0:
            out.append((t, lat, lon, z))
        speed = land * math.sqrt(air(1500) / air(z)) * (1 + 0.02 * min(max(z / 1000 - 16, 0), 7)) * chute(z)
        z, t = z - speed * (1.6 if t < top + 45 else 1), t + 1          # untidy in its first seconds
        lat, lon = moved(lat, lon, z, *wind(z))
    return out, (t, lat, lon, ground)


def until(fixes, height, falling=True):
    """What was heard when it first passed that height, on the way down or on the way up."""
    top = max(range(len(fixes)), key=lambda i: fixes[i][3])
    n = next(i for i in range(top if falling else 0, len(fixes)) if (fixes[i][3] <= height if falling else fixes[i][3] >= height))
    return fixes[: n + 1]


def km(a, b):
    """Between two fixes, on a round earth."""
    a, b = [[math.radians(v) for v in f[1:3]] for f in (a, b)]
    h = math.sin((b[0] - a[0]) / 2) ** 2 + math.cos(a[0]) * math.cos(b[0]) * math.sin((b[1] - a[1]) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


class Case(unittest.TestCase):
    def hits(self, fixes, real, limit=0.25, seconds=30, **options):
        x = landing(fixes, **options)
        self.assertLess(km((0, x["lat"], x["lon"]), real), limit, x)
        self.assertLess(abs(x["time"] - real[0]), seconds, x)
        return x

    def refuses(self, text, fixes, **options):
        with self.assertRaisesRegex(NoEstimate, text):
            landing(fixes, **options)


class Landing(Case):
    def test_it_finds_the_landing_in_every_wind_and_everywhere(self):
        for wind in (CALM, EAST, turning):
            for lat, lon in ((0, 0), (60, 10), (-45, 179.9), (0, -179.9)):
                fixes, real = fly(wind, lat, lon)
                for height, falling in ((21000, False), (28000, False), (29000, True), (20000, True), (10000, True), (3000, True),
                                        (800, True)):
                    if wind is turning and not falling:
                        continue                                        # nobody can know the wind above the balloon
                    with self.subTest(wind=wind, lat=lat, lon=lon, height=height, falling=falling):
                        heard = until(fixes, height, falling)
                        x = self.hits(heard, real, 0.6 if height > 20000 else 0.2, burst=31000, land=4.5)
                        self.assertEqual((x["falling"], x["from"]), (falling, heard[-1]))
                        self.assertAlmostEqual(x["away_km"], km(heard[-1], (0, x["lat"], x["lon"])), delta=0.1)
                        self.assertEqual(x["ground"], 300)
        self.assertGreater(km(fixes[0], real), 20)                      # so that the wind of this test means something

    def test_the_landing_is_on_the_other_side_of_180_degrees(self):
        fixes, real = fly(EAST)
        heard = until(fixes, 10000)
        x = landing([(t, a, o + 179.99 - heard[-1][2], z) for t, a, o, z in heard])
        self.assertAlmostEqual(x["lon"], real[2] - heard[-1][2] + 179.99 - 360, delta=0.002)

    def test_the_bearing_points_from_the_newest_position_to_the_landing(self):
        for wind, bearing in (((0, 20), 0), ((20, 0), 90), ((0, -20), 180), ((-20, 0), 270), ((20, 20), 45)):
            x = landing(until(fly(lambda z: wind)[0], 10000))
            self.assertLess(abs((x["bearing"] - bearing + 180) % 360 - 180), 1)
            self.assertTrue(0 <= x["bearing"] < 360)

    def test_lost_doubled_and_shuffled_beacons_change_little(self):
        rng = random.Random(1)
        fixes, real = fly()
        for height in (25000, 12000, 4000):
            heard = [f for f in until(fixes, height) if rng.random() > 0.4]
            mixed = heard + rng.sample(heard, 200)
            rng.shuffle(mixed)
            self.hits(mixed, real, 0.4, burst=31000, land=4.5)
            self.assertEqual(landing(mixed, land=4.5), landing(heard, land=4.5))

    def test_many_wild_positions_do_not_make_it_slow(self):
        """Nine between two real ones. A security review made one look at the live page take 4 s in this way, because each was tried
        against all before it. Now 200,000 tries go further back than 60 positions, and these use them up."""
        fixes, real = fly()
        heard, rng, steps = until(fixes, 10000), random.Random(1), []
        strange = wild(rng, [t + k + 0.5 for t, *_ in heard[-150:] for k in range(9)])
        with mock.patch.object(predict, "step", lambda a, b, step=predict.step: steps.append(0) or step(a, b)):
            tidied = predict.tidy(heard + strange)
        self.assertEqual((tidied, len(strange), predict.BACK, predict.SPARE), (heard, 1350, 60, 200_000))
        self.assertLess(len(steps), (predict.BACK + 1) * (len(heard) + len(strange)) + predict.SPARE)

    def test_a_long_time_of_wild_positions_does_not_cut_the_track(self):
        """A GPS that is wrong for 100 beacons in a row. The first right position after them follows the last right one before them."""
        fixes, real = fly()
        heard, rng = until(fixes, 10000), random.Random(2)
        for first in (300, len(heard) - 130):                       # with more right ones after them than before, or fewer
            right = heard[:first] + heard[first + 100 :]
            self.assertEqual(predict.tidy(right + wild(rng, [f[0] for f in heard[first : first + 100]])), right)

    def test_what_counting_the_tries_costs(self):
        """Ours are 100 positions, 1,000 seconds without any, and 50 more. Somebody else sent 120 that fit each other, 10 degrees away,
        before ours began. With a wild position in each of the 1,000 seconds the tries are used up. Then our row goes on if it is
        the longest one before the wild ones, and else it begins again. Of two rows as long, the newer one goes on. Looking back
        at all, as before, ours went on in every case."""
        fixes, real = fly()
        heard, rng = until(fixes, 10000), random.Random(3)
        ours, other = heard[:100] + heard[200:250], [(t - 1200, lat + 10, lon, z) for t, lat, lon, z in heard[:120]]
        silent = range(heard[100][0], heard[200][0])
        few, many = wild(rng, silent[::10]), wild(rng, silent)
        self.assertEqual((len(few), len(many)), (100, 1000))
        self.assertEqual(predict.tidy(other + ours + few), ours)                # all are tried, and our 150 are the longest row
        self.assertEqual(predict.tidy(ours + many), ours)
        self.assertEqual(predict.tidy(other + ours + many), other)              # our row begins again and has 50
        self.assertEqual(predict.tidy(ours + few, 0), ours)                     # without any tries further back: 100 are enough
        self.assertEqual(predict.tidy(other + ours + few, 0), other)
        self.assertEqual(predict.tidy(other[:100] + ours + many, 0), ours)      # two rows of 100 before the wild ones: ours is the newer

    def test_wild_positions_are_left_out(self):
        fixes, real = fly()
        heard = until(fixes, 10000)
        clean, t = landing(heard), heard[-1][0]
        self.assertEqual(predict.tidy(heard), heard)
        for wild in ([(t + 10, 0, 0, 0)], [(t + 10, *heard[-1][1:3], 40000)], [(t + 10, 10, 10, 9900)], [(T0 + 95, 0, 0.1, 700)],
                     [(T0 + 2000 + 10 * i + 5, 1, 1, 10300) for i in range(150)], [(t - 5, float("nan"), 0, 10100)],
                     [(t - 5, 95, 0, 10100)],
                     [(T0 + 505, *heard[0][1:3], 46999)], [(T0 - 5000, 50, 50, 300)]):
            with self.subTest(wild=wild[0]):
                self.assertEqual(landing(heard + wild), clean)
        self.assertEqual(predict.tidy([]), [])
        self.assertEqual(predict.tidy([(0, 0, 0, 300), (0, 0, 0, 310)]), [(0, 0, 0, 310)])              # of two at one time the later one
        last = next(f for f in heard if f[0] == T0 + 1000)              # it cannot get from here to the wild one, 5 km and 5 s away,
        gap = [f for f in heard if not last[0] < f[0] < last[0] + 60]   # but from the wild one to the next. The longer row is the right one
        wild = last[0] + 5, last[1] + 0.05, *last[2:]
        self.assertEqual(landing(gap + [wild]), landing(gap))

    def test_a_wait_on_the_ground_changes_nothing(self):
        rng = random.Random(2)
        fixes, real = fly(wait=10800)
        fixes = [(t, a, o, z + rng.uniform(-8, 8)) for t, a, o, z in fixes]
        x = self.hits(until(fixes, 5000), real)
        self.assertAlmostEqual(x["ground"], 300, delta=60)
        self.assertNotEqual(x["ground"], fixes[0][3])                   # taken at the release, not from the first beacon

    def test_the_real_fall_counts_and_not_the_plan(self):
        for land in (3, 7):
            fixes, real = fly(land=land)
            x = self.hits(until(fixes, 15000), real, land=4.5, burst=31000)
            self.assertEqual(x["how"], "measured")
            self.assertAlmostEqual(x["land_m_s"], land, delta=0.15)

    def test_just_after_the_burst_the_plan_has_to_do(self):
        fixes, real = fly()
        early = until(fixes, 29500)
        self.assertEqual(self.hits(early, real, 0.4, land=4.5)["how"], "planned")
        self.refuses("How fast it falls is not clear yet. Ask again in a minute, or give the planned landing speed with --land", early)
        top = max(fixes, key=lambda f: f[3])[0]
        for seconds, how in ((70, "planned"), (110, "planned"), (130, "measured")):
            self.assertEqual(self.hits([f for f in fixes if f[0] <= top + seconds], real, 0.6, 60, land=4.5)["how"], how)

    def test_a_dip_on_the_way_up_is_no_fall(self):
        heard = until(fly()[0], 25000, False)
        dip = heard[:-2] + [(t, a, o, z - 300) for t, a, o, z in heard[-2:]]
        self.assertEqual((heard[-3][3] - dip[-1][3], landing(dip, burst=31000, land=4.5)["falling"]), (200, False))

    def test_it_rises_above_the_planned_burst(self):
        heard = until(fly(burst=33000)[0], 32000, False)
        x, y = landing(heard, burst=31000, land=4.5), landing(heard, burst=heard[-1][3], land=4.5)
        self.assertEqual(x | {"burst": 0}, y | {"burst": 0})
        self.assertEqual((x["burst"], y["burst"]), (31000, 32000))

    def test_a_parachute_that_opens_late(self):
        fixes, real = fly(chute=lambda z: 3 if z > 15000 else 1)
        self.hits(until(fixes, 11000), real, 0.3, land=4.5)
        self.hits(until(fixes, 5000), real, 0.3)
        fixes, real = fly(chute=lambda z: 1 if z > 15000 else 0.6)
        self.hits(until(fixes, 10000), real, 0.3)

    def test_the_height_of_the_landing_area(self):
        for ground in (0, 1500):
            fixes, real = fly(ground=ground)
            self.hits(until(fixes, 8000), real, ground=ground)
            x = landing(until(fixes, 8000))
            self.assertEqual(x["ground"], 300)
            self.assertGreater(abs(x["time"] - real[0]), 60)

    def test_the_flight_of_yesterday(self):
        old, _ = fly(EAST, 1, 1, burst=35000)
        fixes, real = fly()
        old = [(f[0] - 86400, *f[1:]) for f in old]
        self.assertEqual(landing(old + until(fixes, 9000)), landing(until(fixes, 9000)))
        late = [f for f in until(fixes, 9000) if f[0] >= T0 + 400]      # its release was not heard, so only the silence divides the two
        self.assertEqual(landing(old + late, ground=300), landing(late, ground=300))

    def test_a_balloon_that_floats_first(self):
        fixes, real = fly(burst=22000, stay=5400)
        for height in (21000, 9000):
            x = self.hits(until(fixes, height), real, land=4.5)
            self.assertAlmostEqual(x["hours"], (x["from"][0] - T0) / 3600, delta=0.02)
        self.refuses("hardly rises any more", [f for f in fixes if f[0] < T0 + 6000], burst=31000, land=4.5)
        top = next(f[0] for f in fixes if f[3] >= 22000)                # and sinks by 150 m in that time
        sinks = [(t, a, o, z - 150 * min(max(t - top, 0) / 5400, 1)) for t, a, o, z in fixes]
        self.assertEqual(self.hits(until(sinks, 21000), real, 0.4, 60, land=4.5)["how"], "planned")
        self.assertEqual(landing(until(fly(burst=22000, stay=10800)[0], 21000), land=4.5)["ground"], 300)
        for seconds, how in ((110, "planned"), (130, "measured")):      # after the burst, not after the greatest height
            self.assertEqual(landing([f for f in sinks if f[0] <= top + 5400 + seconds], land=4.5)["how"], how)

    def test_satellite_messages_alone(self):
        fixes, real = fly()
        for height in (22000, 14000, 6000):
            heard = until(fixes, height)
            some = heard[::30] + ([heard[-1]] if (len(heard) - 1) % 30 else [])
            x = self.hits(some, real, 0.6, 60, land=4.5)
            self.assertEqual((x["log"], landing(heard, land=4.5)["log"]), ("satellite", "radio"))

    def test_the_moment(self):
        fixes, _ = fly(site=1000)
        for height, falling, moment in ((20500, False, "up 20"), (24900, False, "up 20"), (25100, False, "up 25"), (29000, True, "burst"),
                                        (21500, True, "burst"), (20900, True, "down 20"), (15900, True, "down 15"),
                                        (10900, True, "down 10"),
                                        (6100, True, "down 10"), (5900, True, "down 5"), (3900, True, "down 3"), (2900, True, "down 2"),
                                        (1900, True, "down 1")):
            self.assertEqual(landing(until(fixes, height, falling), burst=31000, land=4.5)["moment"], moment, height)
        self.assertEqual(predict.moment(9000, 0, True, "planned", 31000), "burst")

    def test_a_high_flight_has_its_own_figures_until_its_fall_is_measured(self):
        """Our plan goes higher than most real flights did."""
        fixes, _ = fly(burst=32500)
        for height, falling, burst, moment in ((21000, False, 31000, "up 20"), (21000, False, 31001, "up 20 high"),
                                               (26000, False, 33000, "up 25 high"), (31500, False, 30000, "up 25 high"),
                                               (31500, True, 30000, "burst high"), (22000, True, None, "burst high"),
                                               (20000, True, 33000, "down 20")):
            self.assertEqual(landing(until(fixes, height, falling), burst=burst, land=4.5)["moment"], moment, (height, burst))
        self.assertEqual(landing(until(fly(burst=30900)[0], 30000), burst=33000, land=4.5)["moment"], "burst")   # it did not get there


class Unheard(Case):
    def test_the_wind_of_a_layer(self):
        """Two steps that share the layer from 500 to 750 m: a fifth of 50 s at 10 m/s and three tenths of 100 s at 20 m/s."""
        def fixes(*moves):
            t, metres, out = 0, 0, []
            for seconds, speed, height in moves:
                t, metres = t + seconds, metres + seconds * speed
                out.append((t, 0.0, math.degrees(metres / predict.R), height))
            return out
        wind, unheard = predict.winds(fixes((0, 0, 100), (50, 10, 600), (100, 20, 1100)), 100, 5000)
        self.assertEqual(unheard, [])
        for layer, speed in ((0, 10), (1, 10), (2, 17.5), (3, 20), (4, 20), (9, 20)):         # above the highest layer, its wind has to do
            self.assertAlmostEqual(wind(layer)[0], speed, delta=1e-6)
        self.assertAlmostEqual(predict.winds(fixes((0, 0, 100), (30, 7, 100)), 100, 100)[0](0)[0], 7, delta=1e-6)     # in level flight

    def test_a_short_gap_in_the_climb_costs_nothing(self):
        fixes, real = fly()
        x = self.hits([f for f in until(fixes, 10000) if not T0 < f[0] < T0 + 760], real, 0.5)
        self.assertEqual(x["unheard"], [])

    def test_a_long_gap_is_told(self):
        fixes, _ = fly()
        x = landing([f for f in until(fixes, 15000) if not T0 + 340 < f[0] < T0 + 1200])
        (low, high), = x["unheard"]
        self.assertEqual((low, high), (2000, 6300))
        self.assertIsNone(predict.figures(x))
        self.assertIn("The wind between 2.0 and 6.3 km is a guess", predict.words(x, T0))
        gone = [f for f in until(fixes, 15000) if not T0 + 1940 < f[0] < T0 + 3340]
        self.assertEqual(landing(gone)["unheard"], [(10000, gone[-1][3])])                       # only as far as it still has to fall

    def test_a_gap_above_the_payload_does_not_matter(self):
        fixes, real = fly()
        x = self.hits([f for f in until(fixes, 6000) if not T0 + 1500 < f[0] < T0 + 4000], real)
        self.assertEqual(x["unheard"], [])

    def test_the_start_was_not_heard(self):
        fixes, real = fly(site=1000)
        late = [f for f in until(fixes, 9000) if f[0] >= T0 + 190]      # 1,950 m
        self.refuses("in the air already when the first beacon came. Give the height of the ground", late)
        self.assertEqual(self.hits(late, real, 0.5, ground=1000)["unheard"], [])
        later = [f for f in late if f[0] >= T0 + 300]
        self.assertEqual(landing(later, ground=1000)["unheard"], [(1000, 2500)])
        self.assertEqual(landing([f for f in later if f[3] > 8000 or f[0] < T0 + 2000], ground=1000)["unheard"], [(1000, 2500)])
        self.refuses("not known in most of the heights below it", [f for f in later if f[0] >= T0 + 900], ground=1000)

    def test_two_gaps_count_together(self):
        """8.8 km without wind, in two pieces: less than half of the 17.9 km below it, but more than half of 17 km."""
        fixes = [f for f in fly()[0] if not (T0 + 100 < f[0] < T0 + 980 or T0 + 1500 < f[0] < T0 + 2380)]
        self.assertEqual(landing(until(fixes, 18300))["unheard"], [(800, 5200), (7800, 12200)])
        self.refuses("not known in most of the heights below it", until(fixes, 17300))

    def test_only_the_fall_was_heard(self):
        fixes, _ = fly()
        self.refuses("Only the fall was heard", [f for f in until(fixes, 9000) if f[0] > T0 + 6200], ground=300)


class Refusals(Case):
    def test_each_has_its_reason(self):
        fixes, real = fly()
        few = [fixes[0], fixes[80], fixes[-1]]
        self.refuses("Fewer than four", few)
        self.refuses("Fewer than four", [])
        self.refuses("Fewer than four", few * 5)
        self.refuses("Fewer than four", [fixes[50], fixes[300], fixes[600]])
        self.refuses("not risen by 500 m yet", until(fixes, 700, False))
        self.refuses("still rising at 9.0 km, and the wind above it is not measured yet. Ask again above 20 km",
                     until(fixes, 9000, False), burst=31000, land=4.5)
        for options in ({}, {"burst": 31000}, {"land": 4.5}):
            self.refuses("Give the planned burst height with --burst and the planned landing speed with --land",
                         until(fixes, 21000, False), **options)
        self.refuses("and the ground is at 2500 m. If the landing area is lower, give its height", until(fixes, 2400), ground=2500)

    def test_it_has_landed(self):
        fixes, real = fly(ground=900)
        rest = [(real[0] + 10 * i, *real[1:]) for i in range(1, 60)]
        for heard in (fixes + rest[:20], fixes + rest, (fixes + rest)[::31]):
            self.refuses(f"It has landed. Its newest position is {real[1]:.5f}, {real[2]:.5f}", heard)

    def test_a_slow_leak_is_no_fall_under_a_parachute(self):
        fixes, _ = fly(burst=24000, stay=600)
        t, lat, lon, z = until(fixes, 24000, False)[-1]
        up = [f for f in fixes if f[0] <= t]
        self.refuses("so slowly that the balloon must still carry it", up + [(t + 10 * i, lat, lon, z - 10 * i) for i in range(1, 200)])
        self.refuses("so slowly that the balloon must still carry it",
                     until(fixes, 12000) + [(t + 9000 + 10 * i, lat, lon, 11900) for i in range(60)])


class Troubles(Case):
    """Flights that go another way than the real ones did. The estimate can be far off then, and it has to say so."""
    def each(self, fixes, **options):
        """[(newest fix, estimate or the reason why there is none)] for every beacon from the first one above 20 km on."""
        out = []
        for n in range(next(i for i, f in enumerate(fixes) if f[3] >= 20000), len(fixes)):
            try:
                out.append((fixes[n], landing(fixes[: n + 1], **options)))
            except NoEstimate as why:
                out.append((fixes[n], str(why)))
        return out

    def test_a_good_flight_has_figures_at_every_beacon(self):
        for f, x in self.each(fly()[0], burst=31000, land=4.5)[1:]:
            self.assertIsNotNone(predict.figures(x), (f, x))

    def test_a_balloon_that_sinks_first_and_then_bursts(self):
        """The window over which the fall is measured must not reach back into the time before it."""
        fixes, real = fly(burst=27000, stay=2400)
        top = next(f[0] for f in fixes if f[3] >= 27000)
        fixes = [(t, a, o, z - 0.4 * min(max(t - top, 0), 2400)) for t, a, o, z in fixes]
        fixes = [f for f in fixes if f[3] >= 300]
        refused = False
        for f, x in self.each(fixes, burst=31000, land=4.5):
            since = f[0] - top - 2400
            if isinstance(x, str):
                refused = refused or "balloon must still carry it" in x
                self.assertLess(since, 60, x)
            elif x["how"] == "measured" and predict.figures(x):
                self.assertTrue(4.3 < x["land_m_s"] < 7.3, (f, x))      # 1.6 times as fast in its first 45 s
            elif 300 < f[0] - top and since < 0:
                self.assertIsNone(predict.figures(x), (f, x))
            if since > 180:
                self.assertIsNotNone(predict.figures(x), (f, x))
        self.assertTrue(refused)

    def test_a_balloon_that_leaks_and_comes_off_at_10_km(self):
        fixes, real = fly(burst=26000, chute=lambda z: 1 if z < 10000 else 0.53)         # first like something that lands at 2.4 m/s
        off, top = next(f[0] for f in fixes if f[0] > T0 + 6000 and f[3] < 10000), max(fixes, key=lambda f: f[3])[0]
        for f, x in self.each(fixes, burst=31000, land=4.5):
            if x["falling"] and top + 70 < f[0] < off:                  # its first 45 s look like a real fall
                self.assertIsNone(predict.figures(x), (f, x))
                self.assertIn("That is slow for a parachute. If the balloon still holds it" if x["how"] == "measured" else
                              "It comes down slowly. The balloon can still hold it", predict.words(x, T0))
            if f[0] > off + 130:
                self.assertAlmostEqual(x["land_m_s"], 4.5, delta=0.1)
                self.assertIsNotNone(predict.figures(x), (f, x))

    def test_a_fall_that_starts_slowly_is_told_at_once(self):
        fixes, _ = fly(burst=26000, chute=lambda z: 0.3)
        slow = [x for f, x in self.each(fixes, land=4.5, burst=31000) if not isinstance(x, str) and x["falling"] and x["how"] == "planned"]
        self.assertGreater(len(slow), 3)
        for x in slow:
            self.assertIsNone(predict.figures(x))
            self.assertIn("It comes down slowly. The balloon can still hold it, and then it lands somewhere else.", predict.words(x, T0))

    def test_a_fall_without_a_parachute_is_told_at_the_first_message(self):
        """By satellite, two minutes apart. The burst came after the last one before it, so it fell at least so fast."""
        for faster, after, told in (4, 0, True), (4, 60, True), (1, 0, False), (1, 60, False), (1.8, 60, False):
            fixes, _ = fly(chute=lambda z: faster)
            top = max(fixes, key=lambda f: f[3])[0]
            some = [f for f in fixes if f[0] <= top - 120 and f[0] % 120 == 0]
            some += [f for f in fixes if f[0] in (top - after, top - after + 120)]
            x = landing(some, burst=31000, land=4.5)
            said = predict.words(x, T0)
            self.assertEqual(("IT FALLS TOO FAST so far." in said, "Only this one position shows a fall." in said), (told, not told), said)
            self.assertEqual((predict.figures(x) is None, x["fall_m_s"] is None), (told, not told))
        fixes, _ = fly(chute=lambda z: 3)                               # in less than a minute a wrong height can look like that
        top = max(fixes, key=lambda f: f[3])[0]
        for seconds, told in (50, False), (60, True):
            x = landing([f for f in fixes if f[0] <= top] + [f for f in fixes if f[0] == top + seconds], burst=31000, land=4.5)
            self.assertEqual(x["fall_m_s"] is not None, told)

    def test_the_first_sight_of_a_fall_takes_20_seconds(self):
        heard = until(fly()[0], 26000, False)
        t, lat, lon, z = heard[-1]
        fallen = [(t + 10 * i, lat, lon, z - depth) for i, depth in enumerate((600, 800, 1100, 1500), 1)]
        for n, a, b in (2, 1, 2), (3, 1, 3), (4, 2, 4):                 # from the first position in the fall on, then over the last 20 s
            x = landing(heard + fallen[:n], burst=31000, land=4.5)
            self.assertAlmostEqual(x["fall_m_s"], predict.fall(fallen[a - 1], fallen[b - 1]), delta=1e-9)

    def test_a_parachute_that_opens_at_8_km(self):
        fixes, real = fly(chute=lambda z: 4 if z > 8000 else 1)
        opens = next(f[0] for f in fixes if f[0] > T0 + 6200 and f[3] < 8000)
        for f, x in self.each(fixes, burst=31000, land=4.5):
            if x["falling"] and x["fall_m_s"] and f[0] < opens:         # from the second position in the fall on
                self.assertIn("IT FALLS TOO FAST", predict.words(x, T0))
                self.assertIsNone(predict.figures(x))
            if f[0] > opens + 130:
                self.assertAlmostEqual(x["land_m_s"], 4.5, delta=0.1)
                self.assertIsNotNone(predict.figures(x))

    def test_a_parachute_that_tears_at_9_km(self):
        fixes, real = fly(chute=lambda z: 1 if z > 9000 else 3)
        tears = next(f[0] for f in fixes if f[0] > T0 + 6200 and f[3] < 9000)
        for f, x in self.each(fixes, burst=31000, land=4.5):
            if tears + 70 < f[0]:                                       # down to the ground
                self.assertIn("IT FALLS TOO FAST", predict.words(x, T0))
                self.assertIsNone(predict.figures(x))

    def test_a_balloon_that_rises_slowly(self):
        for climb, known in ((3.4, False), (3.6, True)):
            x = landing(until(fly(climb=climb)[0], 21000, False), burst=31000, land=4.5)
            self.assertAlmostEqual(x["climb_m_s"], climb, delta=0.01)
            self.assertEqual(predict.figures(x) is not None, known)

    def test_the_climb_of_the_last_five_minutes_counts(self):
        """150 s at 5 m/s and 150 s at 4 m/s."""
        heard = until(fly()[0], 21000, False)
        t, lat, lon, z = heard[-1]
        heard += [(t + 10 * i, lat, lon, z + 40 * i) for i in range(1, 16)]
        self.assertAlmostEqual(landing(heard, burst=31000, land=4.5)["climb_m_s"], 4.5, delta=0.001)

    def test_the_fall_of_the_last_five_minutes_counts(self):
        """From the 200th second after a change on, 200 s and 100 s are mixed."""
        fixes, _ = fly(chute=lambda z: 1 if z > 9000 else 1.5)
        change = next(f[0] for f in fixes if f[0] > T0 + 6200 and f[3] < 9000)
        x = landing([f for f in fixes if f[0] <= change + 200])
        self.assertAlmostEqual(x["land_m_s"], 4.5 * (100 + 1.5 * 200) / 300, delta=0.12)

    def test_it_hardly_rises_any_more(self):
        heard = until(fly()[0], 24000, False)
        t, lat, lon, z = heard[-1]
        for rate, stays in ((0.8, True), (1.2, False)):
            slow = heard + [(t + 10 * i, lat, lon, z + rate * 10 * i) for i in range(1, 40)]
            if stays:
                self.refuses("hardly rises any more", slow, burst=31000, land=4.5)
            else:
                self.assertIsNone(predict.figures(landing(slow, burst=31000, land=4.5)))

    def test_one_wrong_height_on_the_way_up(self):
        heard = until(fly()[0], 26000, False)
        for wrong in (-600, -1500, -2500):
            x = landing(heard[:-1] + [(*heard[-1][:3], heard[-1][3] + wrong)], burst=31000, land=4.5)
            self.assertIn("Only this one position shows a fall. If its height is wrong, so is all of this.", predict.words(x, T0))
        for wrong in (-600, -2500, 400, 1500, 9000):
            bad = [*heard[:-2], (*heard[-2][:3], heard[-2][3] + wrong), heard[-1]]
            x, y = landing(bad, burst=31000, land=4.5), landing(heard, burst=31000, land=4.5)
            self.assertLess(km((0, x["lat"], x["lon"]), (0, y["lat"], y["lon"])), 1, wrong)
            self.assertFalse(x["falling"])

    def test_a_wrong_date(self):
        """It is left out as long as the clock of the computer shows that it is wrong. After that it does not fit the others."""
        fixes, real = fly()
        for at in (20, 560):                                            # on the ground, and at 25 km
            for off in (3600, 86400, 1024 * 604800, -86400, -1024 * 604800):
                for number in 1, 2:
                    bad = [(f[0] + off, *f[1:]) if at <= i < at + number else f for i, f in enumerate(fixes)]
                    for n in (at + number, at + number + 1, at + 60, at + 380):
                        clock = fixes[n - 1][0]
                        some, told = predict.timely(bad[:n], clock)
                        with self.subTest(at=at, off=off, n=n, number=number):
                            late = sum(f[0] > clock + 300 for f in bad[:n])
                            self.assertEqual((len(some), told == ""), (n - late, late == 0))
                            clean = [f for i, f in enumerate(fixes[:n]) if not at <= i < at + number]
                            try:
                                wanted = landing(clean, burst=31000, land=4.5)
                            except NoEstimate as why:
                                self.refuses(str(why)[:20], some, burst=31000, land=4.5)
                            else:
                                x = landing(some, burst=31000, land=4.5)
                                self.assertLess(km((0, x["lat"], x["lon"]), (0, wanted["lat"], wanted["lon"])), 0.05)
                                self.assertEqual((x["from"], x["moment"]), (wanted["from"], wanted["moment"]))

    def test_what_the_clock_leaves_out(self):
        clock = T0 + 5000
        some = [(clock + s, 1.0, 2.0, 300.0) for s in (400, 86400, 300, -10, 301)]
        kept, told = predict.timely(some, clock)
        self.assertEqual([f[0] - clock for f in kept], [300, -10])
        self.assertEqual(told, "LEFT OUT: 3 of the 5 positions, dated later than the clock of this computer says. "
                               "If it is slow, set it. The last of them: 1.00000, 2.00000, 0.3 km high, at 16 Jan 2027 09:23:20 UTC.")
        self.assertEqual(predict.timely(kept, clock), (kept, ""))

    def test_two_flights_on_one_day(self):
        for pause in (900, 5 * 3600):                                   # with beacons in between, and silent in between
            old, end = fly(EAST, burst=33000)
            rest = [(end[0] + 10 * i, *end[1:]) for i in range(1, 91)]
            new, real = fly(wait=pause if pause < 3600 else 600)
            shift = rest[-1][0] + pause + 10 - T0
            new = [(f[0] + shift, *f[1:]) for f in new]
            for height, falling in ((21000, False), (15000, True), (3000, True)):
                both, alone = (landing(some + until(new, height, falling), burst=31000, land=4.5) for some in (old + rest, []))
                self.assertLess(km((0, both["lat"], both["lon"]), (0, alone["lat"], alone["lon"])), 0.05)
                self.assertAlmostEqual(both["hours"], alone["hours"], delta=0.02)
                self.assertEqual(both["moment"], alone["moment"])

    def test_it_is_found_after_hours(self):
        fixes, real = fly()
        for hours in (1, 1.9, 3, 30):
            for some in fixes, until(fixes, 2300), until(fixes, 3000, False):       # last heard on the ground, 2 km above it, in the climb
                for number in 1, 2, 8:
                    found = [(real[0] + hours * 3600 + 10 * i, *real[1:]) for i in range(number)]
                    self.refuses(f"It has landed. Its newest position is {real[1]:.5f}, {real[2]:.5f}", some + found)
        moved = [(t + 7200, a, o + 0.3, z) for t, a, o, z in fixes[:6]]            # heard before the release and after the landing only
        self.refuses("not risen by 500 m yet, or nobody heard it rise", fixes[:20] + moved)

    def test_a_landing_far_above_the_launch_site(self):
        fixes, real = fly(ground=2800)
        self.refuses("It has landed", fixes + [(real[0] + 10 * i, *real[1:]) for i in range(1, 20)])

    def test_what_drifts_at_one_height_has_not_landed(self):
        """It sank from 3,000 to 1,500 m, and the balloon still carries it there."""
        rise = [(T0 + 10 * i, 0, 1e-4 * max(i, 0), 300 + 50 * max(i, 0)) for i in range(-30, 55)]
        sink = [(T0 + 540 + 10 * i, 0, 0.0054 + 1e-4 * i, max(3000 - 25 * i, 1500)) for i in range(1, 160)]            # with 1.1 m/s
        for east, text in (5e-4, "At 1.5 km it comes down so slowly that the balloon must still carry it"), (0, "It has landed"):
            for rough in 0, 1e-4:                                       # a GPS that lies still says places some 10 m apart
                drift = [(t, a + rough * (i % 4), 0.0114 + east * (i - 60) if i > 60 else o, z) for i, (t, a, o, z) in enumerate(sink, 1)]
                self.refuses(text, rise + drift)

    def test_slowly_down_near_the_ground_is_no_landing(self):
        fixes, _ = fly()
        t, lat, lon, z = until(fixes, 2500)[-1]
        self.refuses("so slowly that the balloon must still carry it",
                     until(fixes, 2500) + [(t + 10 * i, lat, lon, z - 15 * i) for i in range(1, 40)])

    def test_the_release_is_found_whatever_comes_before_and_after_it(self):
        fixes, real = fly()
        for some in ([(T0 - 600 + 10 * i, 0.0, 0.0, 300 + (18 if i % 12 < 2 else 0)) for i in range(60)],         # lifted now and then
                     [(T0 - 600 + 10 * i, 0.0, 0.0, 300 + (i % 2) * 25) for i in range(60)]):                     # rough heights
            x = landing(some + [f for f in until(fixes, 9000) if f[0] >= T0])
            self.assertAlmostEqual(x["ground"], 300, delta=30)
            self.assertAlmostEqual(x["hours"], (x["from"][0] - T0) / 3600, delta=0.03)
        slow = [(T0 - 400 + 10 * i, 0.0, 0.0, 300 + 15.0 * i) for i in range(40)]            # 1.5 m/s in its first 600 m
        late = [(t, a, o, z + 600 * (1 - min(max(z - 300, 0), 9000) / 9000)) for t, a, o, z in fixes if t >= T0]
        waits = [(T0 - 1000 + 10 * i, 0.0, 0.0, 300.0) for i in range(60)]
        self.assertEqual(landing(waits + slow + until(late, 9000))["ground"], 300)

    def test_it_sinks_or_hangs_still_on_its_way_up(self):
        """That is neither its release nor the end of another flight."""
        def held(at, depth, half):
            return [(t, a, o, z - depth * max(0, 1 - abs(t - T0 - at) / half)) for t, a, o, z in fly()[0]]
        for at, depth, half in ((400, 500, 100), (1500, 500, 100), (1500, 800, 100), (1500, 1800, 100), (250, 350, 1), (110, 90, 1)):
            with self.subTest(at=at, depth=depth):                      # hangs still, sinks by 300 and by 1,300 m, and single wrong heights
                heard = until(held(at, depth, half), 9000)
                x = landing(heard)
                self.assertEqual(x["ground"], 300)
                self.assertAlmostEqual(x["hours"], (heard[-1][0] - T0) / 3600, delta=0.02)
        late = [f for f in until(held(1500, 800, 100), 9000) if f[0] > T0 + 200]
        self.refuses("in the air already when the first beacon came", late)

    def test_it_was_switched_on_far_below_the_launch_site(self):
        fixes, _ = fly(site=1800)
        driven = [(T0 - 1100 + 10 * i, 0.0, 0.0, 300 + 15 * i) for i in range(100)]        # until shortly before the release
        wrong = [(T0 - 230 + 10 * i, 0.0, 0.0, 1500) for i in range(13)]                   # the first heights of a receiver can be
        for before, ground in (wrong, None), (driven, 1800):
            some = before + [f for f in until(fixes, 9000) if f[0] > before[-1][0]]
            x = landing(some, ground)
            self.assertEqual((x["ground"], x["site"]), (1800, 1800))
            self.assertAlmostEqual(x["hours"], (x["from"][0] - T0) / 3600, delta=0.02)
            self.assertIsNotNone(predict.figures(x))
        self.refuses("It was heard at 300 m, and later it stayed at 1800 m. Was that the launch site, or did it hang in the air", some)

    def test_it_hangs_in_the_air_for_long(self):
        """As long as that it can also have been driven up a mountain. In the upper three quarters of its climb it can not."""
        fixes, _ = fly()
        for height, minutes, asks in ((700, 20, False), (900, 20, True), (2800, 5, False), (2800, 20, True), (2800, 60, True),
                                      (7800, 60, True), (8300, 60, False), (10300, 60, False)):
            t, lat, lon, z = until(fixes, height, False)[-1]
            some = [f if f[0] <= t else (f[0] + 60 * minutes, *f[1:]) for f in until(fixes, 9000)]
            some += [(t + s, lat, lon, z) for s in range(10, 60 * minutes, 10)]
            with self.subTest(height=height, minutes=minutes):
                if asks:
                    self.refuses(f"It was heard at 300 m, and later it stayed at {z:.0f} m", some)
                    if height < 7800:                                  # the answer is 300 m, and then it was not released up there
                        x = landing(some, 300)
                        self.assertEqual((x["site"], x["ground"]), (None, 300))
                        self.assertNotIn("METRES?", predict.words(x, x["from"][0]))
                        x = landing(some, z)                           # or it was the launch site
                        self.assertEqual((x["site"], x["ground"]), (z, z))
                    if height == 7800:
                        self.refuses("not known in most of the heights below it", some, ground=300)
                        continue
                    x = landing(some, 300)                              # what it met before that long stop does not count
                    self.assertEqual([(a, round(b, -2)) for a, b in x["unheard"]], [(300, 2800)] if height == 2800 else [])
                    self.assertEqual(predict.figures(x) is None, height == 2800)
                else:
                    self.assertAlmostEqual(landing(some)["ground"], 300 if height > 700 else 700, delta=5)

    def test_rising_air_near_the_ground(self):
        """It carries the parachute for a while, and that is no balloon."""
        x = landing(until(fly(chute=lambda z: 1 if z > 1100 else 0.5)[0], 800))
        self.assertAlmostEqual(x["land_m_s"], 3.43, delta=0.05)         # 2.25 m/s for 134 of the 300 s
        self.assertIsNotNone(predict.figures(x))

    def test_a_parachute_that_tears_near_the_ground(self):
        fixes, _ = fly(chute=lambda z: 1 if z > 1200 else 3)
        tears = next(f[0] for f in fixes if f[0] > T0 + 6200 and f[3] < 1200)
        for f, x in self.each(fixes, burst=31000, land=4.5):
            if f[0] >= tears + 30:
                self.assertIn("IT FALLS TOO FAST. The parachute does not hold it. Keep people away.", predict.words(x, T0))
                self.assertIsNone(predict.figures(x))

    def test_the_fall_is_measured_from_the_last_odd_minute_on(self):
        """20 s after a change to 5 m/s the last minute is still slower than 3 m/s, or faster than 9. The rest: 40 s at 5 and 60 at 4."""
        def falls(*parts):
            depth, out = predict.deep(12000), [(0, 0.0, 0.0, 12000)]
            for seconds, speed in parts:
                for _ in range(seconds // 10):
                    depth -= 10 * speed
                    k = bisect.bisect_left(predict.DEEP, depth)
                    part = (depth - predict.DEEP[k - 1]) / (predict.DEEP[k] - predict.DEEP[k - 1])
                    out.append((out[-1][0] + 10, 0.0, 0.0, predict.LAYER * (k - 1 + part)))
            return out
        for odd in 1.9, 12:
            self.assertAlmostEqual(predict.measured(falls((100, odd), (60, 5), (60, 4)), 0), 4.4, delta=1e-6)
            self.assertAlmostEqual(predict.measured(falls((100, odd), (10, 5)), 0), (50 * odd + 10 * 5) / 60, delta=1e-6)
            self.assertIsNone(predict.measured(falls((100, odd), (70, 5)), 0))
            self.assertAlmostEqual(predict.measured(falls((100, odd), (80, 5)), 0), 5, delta=1e-6)
        self.assertAlmostEqual(predict.measured(falls((400, 5), (100, 4)), 0), (200 * 5 + 100 * 4) / 300, delta=1e-6)

    def test_now_and_then_is_satellite(self):
        fixes, _ = fly()
        heard = until(fixes, 6000)
        self.assertEqual(landing(heard[::12] + [heard[-1]])["log"], "satellite")         # every 2 minutes
        holes = [f for i, f in enumerate(heard) if i % 24 < 4 or i % 24 in (12, 23) or i == len(heard) - 1]     # 2 of 6 gaps
        times = [f[0] for f in holes]
        self.assertAlmostEqual(sum(b - a > 60 for a, b in zip(times, times[1:])) / len(times), 1 / 3, delta=0.02)
        self.assertEqual(landing(holes)["log"], "radio")


class Words(unittest.TestCase):
    x = {"time": T0 + 5400, "lat": 1.23456, "lon": -2.34567, "ground": 312.4, "falling": True, "how": "measured", "land_m_s": 4.52,
         "away_km": 12.34, "bearing": 91.7, "from": (T0 + 4000, 1.2, -2.4, 9876.5), "climb_m_s": None, "burst": None, "plan_m_s": 4.5,
         "site": 300, "fall_m_s": 4.6, "unheard": [], "hours": 1.8, "moment": "down 10", "log": "radio"}
    rises = {"falling": False, "how": "planned", "climb_m_s": 5.04, "burst": 33000, "fall_m_s": None, "moment": "up 25 high"}
    miss = {"radio": {"down 10": (1.7, 12, 29, 23), "burst": (3, 9.9, 63, 48), "up 25 high": (12.9, 21.7, 11, 10)}, "satellite": {}}
    none = "\nThe real flights that this was tested with were not like this one, so nobody knows how far off it can be."

    def say(self, **change):
        with mock.patch.object(predict, "MISS", self.miss):
            return predict.words(self.x | change, T0 + 4012)

    def test_every_line(self):
        self.assertEqual(self.say(), "Newest position: 1.20000, -2.40000, 9.9 km high, at 09:06:40 UTC, 12 seconds ago.\n"
                         "It falls like something that lands at 4.5 m/s. Planned were 4.5 m/s.\n"
                         "It should land near 1.2346, -2.3457 at about 09:30 UTC, on ground at 312 m.\n"
                         "That is 12.3 km east of the newest position (92 degrees) and 23 minutes after it.\n"
                         "At least half of 29 real flights on 23 days landed within 1.7 km of such an estimate, nine in ten within 12 km.")
        self.assertEqual(self.say(**self.rises).splitlines()[1:], [
            "It rises at 5.0 m/s. By the plan it bursts at 33.0 km and lands at 4.5 m/s.",
            "It should land near 1.2346, -2.3457 at about 09:30 UTC, on ground at 312 m.",
            "That is 12.3 km east of the newest position (92 degrees) and 23 minutes after it.",
            "Only 11 real flights on 10 days burst above 31 km. Half of them landed within 12.9 km of such an estimate, "
            "nine in ten within 21.7 km."])
        lines = self.say(how="planned", moment="burst").splitlines()
        self.assertEqual((lines[1], *lines[4:]), (
            "It is falling. By the plan it lands at 4.5 m/s.",
            "How fast it really falls is not measured yet. In two minutes it is.",
            "At least half of 63 real flights on 48 days landed within 3 km of such an estimate, nine in ten within 9.9 km."))
        self.assertIn("lands at 4.5 m/s.\nIt should", self.say(plan_m_s=None))
        with mock.patch.object(predict, "MISS", self.miss):              # read 10 minutes later: they still count from the position
            self.assertIn("(92 degrees) and 23 minutes after it.", predict.words(self.x, T0 + 4600))

    def test_what_is_unusual_is_told_and_then_there_are_no_figures(self):
        planned = {"how": "planned", "moment": "burst"}
        for change, line, known in (
                ({"log": "satellite"}, "", False), ({"moment": "down 5"}, "", False),
                ({"land_m_s": 5.8}, "", True), ({"land_m_s": 5.9}, "It falls much faster than planned.", True),
                ({"land_m_s": 9}, "It falls much faster than planned.", True), ({"land_m_s": 9, "plan_m_s": None}, "", True),
                ({"land_m_s": 9.1}, "IT FALLS TOO FAST. The parachute does not hold it. Keep people away.", False),
                ({"land_m_s": 3.5}, "", True), ({"land_m_s": 3, "plan_m_s": None}, "", True),
                ({"land_m_s": 3, "plan_m_s": 3.8}, "", True),
                ({"land_m_s": 3.4}, "It falls much more slowly than planned. If the balloon still holds it, it lands somewhere else.",
                 True),
                ({"land_m_s": 2.9}, "That is slow for a parachute. If the balloon still holds it, it lands somewhere else.", False),
                (planned, "How fast it really falls is not measured yet. In two minutes it is.", True),
                (planned | {"fall_m_s": 3}, "How fast it really falls is not measured yet. In two minutes it is.", True),
                (planned | {"fall_m_s": 2.9}, "It comes down slowly. The balloon can still hold it, and then it lands somewhere else.",
                 False),
                (planned | {"fall_m_s": 9}, "How fast it really falls is not measured yet. In two minutes it is.", True),
                (planned | {"fall_m_s": 9.1}, "IT FALLS TOO FAST so far. If that goes on for another minute, "
                                              "the parachute does not hold it.", False),
                ({"fall_m_s": 2.9}, "", True), ({"fall_m_s": 9.1}, "", True),              # not once the fall is measured
                (planned | {"land_m_s": 9.1}, "How fast it really falls is not measured yet. In two minutes it is.", False),
                (self.rises | {"land_m_s": 9.1}, "", False), (self.rises | {"land_m_s": 2.9}, "", False),   # a hard and a soft plan
                (planned | {"fall_m_s": None}, "Only this one position shows a fall. If its height is wrong, so is all of this.", True),
                (self.rises | {"climb_m_s": 3.5}, "", True),
                (self.rises | {"climb_m_s": 3.4}, "It rises slowly. It can stay up for much longer than this assumes.", False),
                (self.rises | {"burst": 9876.5}, "It is higher than that already. This is where it lands if it bursts now.", True),
                (self.rises | {"burst": 9877}, "", True),
                ({"hours": 3}, "", True),
                ({"hours": 3.1}, "It was released 3.1 hours ago. The wind that it met then can have changed.", False),
                ({"hours": 3.1, "site": None}, "It was released at least 3.1 hours ago. The wind that it met then can have changed.",
                 False),
                ({"ground": 1800}, "", True), ({"site": None}, "", True),
                ({"ground": 5250}, "It was released at 300 m. Is the ground where it lands really at 5250 METRES?", True),
                ({"site": 2000}, "It was released at 2000 m. Is the ground where it lands really at 312 METRES?", True),
                ({"unheard": [(2000, 7000)]}, "The wind between 2.0 and 7.0 km is a guess, because that part of the climb was not heard, "
                                              "or came before a long stop. It can land much farther off.", False)):
            with self.subTest(change=change):
                said = self.say(**change)
                self.assertEqual("real flights on" in said, known, said)
                self.assertEqual(said.endswith(self.none), not known)
                self.assertEqual("".join(said.splitlines()[4:-1]), line)

    def test_the_directions(self):
        for bearing, name in ((0, "north"), (44, "north-east"), (90, "east"), (135, "south-east"), (180, "south"), (220, "south-west"),
                              (270, "west"), (315, "north-west"), (350, "north"), (359.9, "north"), (23, "north-east"), (22, "north")):
            self.assertIn(f"km {name} of", self.say(bearing=bearing))

    def test_how_old_the_newest_position_is(self):
        for age, told in ((0, "0 seconds ago"), (-4, "0 seconds ago"), (-5, "later than the clock of this computer says"),
                          (119, "119 seconds ago"), (121, "2 minutes ago"), (5400, "90 minutes ago")):
            self.assertEqual(predict.where((T0, 1, 2, 3049), T0 + age),
                             f"Newest position: 1.00000, 2.00000, 3.0 km high, at 08:00:00 UTC, {told}.")


class Program(unittest.TestCase):
    def run_it(self, files, *options, days=-4000):
        """The clock of this computer counts, so the flights are moved into the past."""
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for i, fixes in enumerate(files):
                paths.append(pathlib.Path(folder, f"{i}.bin"))
                paths[-1].write_bytes(b"".join(
                    beacon.encode(beacon.Beacon(beacon.FIX if len(f) == 4 else 0, n, int(f[0]) + 86400 * days, round(f[1] * 1e7),
                                                round(f[2] * 1e7), round(f[3] * 100)))
                    for n, f in enumerate(fixes)))
            return self.start(*map(str, paths), *options)

    def start(self, *words):
        return subprocess.run([sys.executable, predict.__file__, *words], capture_output=True, text=True, timeout=60)

    def test_radio_and_satellite_files_together(self):
        fixes, real = fly()
        heard = until(fixes, 10000)
        x, a = landing(heard), self.run_it([heard[:300], heard[250:]])
        self.assertEqual((a.returncode, a.stderr), (0, ""))
        self.assertIn(f"It should land near {x['lat']:.4f}, {x['lon']:.4f} at about", a.stdout)
        stale = [(heard[-1][0] + 10 * i, *heard[-1][1:], "no fix") for i in range(1, 30)]       # they repeat the last position
        self.assertEqual(a.stdout, self.run_it([heard[250:], heard[:300] + stale]).stdout)

    def test_options(self):
        fixes, _ = fly()
        rising = until(fixes, 25000, False)
        for burst, land, ground in ((31000, 4.5, 800), (28000, 6, -100)):
            a = self.run_it([rising], "--burst", str(burst), "--land", str(land), "--ground", str(ground))
            x = landing(rising, ground, burst, land)
            self.assertIn(f"By the plan it bursts at {burst / 1000:.1f} km and lands at {land:.1f} m/s.\n"
                          f"It should land near {x['lat']:.4f}, {x['lon']:.4f} at about", a.stdout)
            self.assertIn(f"on ground at {ground} m.", a.stdout)
        a = self.run_it([rising])
        self.assertEqual(a.returncode, 1)
        self.assertRegex(a.stdout, r"\ANewest position: -?\d.\d{5}, \d.\d{5}, 25.0 km high, at 09:22:20 UTC, \d+ minutes ago\.\n\Z")
        self.assertTrue(a.stderr.startswith("No estimate. It is still rising, and its plan is not known. Give the planned burst"), a.stderr)
        a = self.run_it([[]])
        self.assertEqual((a.returncode, a.stdout, a.stderr), (1, "", "No estimate. Fewer than four positions were heard.\n"))
        a = self.start("no such file.bin")
        self.assertEqual((a.returncode, a.stdout), (2, ""))
        self.assertIn("no such file.bin: No such file or directory", a.stderr)
        self.assertNotIn("Traceback", a.stderr)
        for wrong in (("--burst", "31"), ("--burst", "310000"), ("--land", "0"), ("--land", "45"), ("--ground", "nan"),
                      ("--ground", "9000")):
            a = self.run_it([rising], *wrong)
            self.assertEqual(a.returncode, 2)
            self.assertIn("is not between", a.stderr)

    def test_an_old_position_is_told(self):
        fixes = until(fly()[0], 10000)
        for age, told in ((60, r"6\d seconds ago\."), (1800, r"30 minutes ago\.")):
            now = [(f[0] - fixes[-1][0] + int(time.time()) - age, *f[1:]) for f in fixes]
            self.assertRegex(self.run_it([now], days=0).stdout, told)

    def test_wrong_dates_are_told(self):
        fixes = until(fly()[0], 10000)
        wrong = [(f[0] + 4100 * 86400, *f[1:]) for f in fixes[:2]]
        good, a = self.run_it([fixes]), self.run_it([fixes, wrong])
        self.assertEqual((good.returncode, a.returncode, a.stderr), (0, 0, ""))
        first, rest = a.stdout.split("\n", 1)
        self.assertEqual(rest.splitlines()[1:], good.stdout.splitlines()[1:])
        self.assertRegex(first, rf"^LEFT OUT: 2 of the {len(fixes) + 2} positions, .* 0.3 km high, at \d\d \w{{3}} 20\d\d 07:50:10 UTC\.$")

    def test_slow_clock(self):
        """Three beacons from the future can be wrong. With four of them it is the clock, and it must not hide the newest position."""
        fixes = until(fly()[0], 10000)
        late = [(f[0] - fixes[-1][0] + int(time.time()) + 3000, *f[1:]) for f in fixes]                  # 50 minutes slow
        good, a = self.run_it([fixes]), self.run_it([late], days=0)
        self.assertEqual((a.returncode, a.stderr), (0, ""))
        lines = a.stdout.splitlines()
        self.assertRegex(lines[0], r"^THE CLOCK OF THIS COMPUTER IS SLOW, by at least (49|50) minutes\. Set it\.$")
        self.assertIn("10.0 km high, at", lines[1])
        self.assertTrue(lines[1].endswith(" UTC, later than the clock of this computer says."), lines[1])
        self.assertEqual([lines[2], *lines[4:]], [good.stdout.splitlines()[1], *good.stdout.splitlines()[3:]])
        for n in 3, 4:
            some = [(f[0] - fixes[-1 - n][0] + 1_000_000, *f[1:]) for f in fixes]
            some[-n:] = [(f[0] + 400, *f[1:]) for f in some[-n:]]
            left, told = predict.timely(some, 1_000_000)
            self.assertEqual((len(some) - len(left), told[:9]), ((3, "LEFT OUT:") if n == 3 else (0, "THE CLOCK")))

    def test_a_wild_position_is_not_the_newest(self):
        """Also where there is no estimate, and the position is all that the crew gets."""
        rising = until(fly()[0], 25000, False)
        a, b = self.run_it([rising]), self.run_it([rising + [(rising[-1][0] + 10, rising[-1][1] + 3, *rising[-1][2:])]])
        self.assertEqual((a.returncode, b.returncode, b.stderr), (1, 1, a.stderr))
        self.assertEqual(b.stdout.split(" UTC")[0], a.stdout.split(" UTC")[0])

    def test_the_newest_position_is_never_hidden(self):
        """One beacon from where it lies, hours after the last one."""
        fixes, real = fly()
        for some in until(fixes, 2300), until(fixes, 3000, False):
            a = self.run_it([some + [(real[0] + 9360, *real[1:])]])
            place = f"{real[1]:.5f}, {real[2]:.5f}"
            self.assertEqual((a.returncode, a.stderr), (1, f"No estimate. It has landed. Its newest position is {place}.\n"))
            self.assertTrue(a.stdout.startswith(f"Newest position: {place}, 0.3 km high"), a.stdout)


if __name__ == "__main__":
    unittest.main()
