"""python -m unittest test_countdown   (from this folder)

Made-up beacons at 0 N 0 E and a clock that the tests set. No radio, no modem and no launch is involved.
"""
import argparse
import contextlib
import hashlib
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

import beacon
import countdown
import flight_record
import seal
from beacon import BATTERY, BOARD, CARD, FIX, FPGA, OUTSIDE, Beacon
from countdown import ITEMS, TIED, Countdown
from flight_record import Record, check, read
from packets import NO_PPS
from stats import HZ

T = 1_800_000_000.0             # a made-up launch morning
TYPED = [item for item in ITEMS if item.answer != "live"]
LIVE = {item.name for item in ITEMS if item.answer == "live"}
GOOD = {"tests": "none", "helpers": 2, "drift": 120.0, "late burst": 150.0, "bays": 430, "timer": 120, "wind": 3.0,
        "gusts": 5.0}                                                                                                   # all others: yes
PLAN = {"climb_m_s": 5.0, "burst_m": 32000.0, "land_m_s": 4.5, "ground_m": 1000.0}  # bursts at 6200 s = 103.3 min, lands at 155.1 min


def sample(n, gps, **other):
    """One beacon of a payload that stands on the ground, 1,000 m up, made 1 s before it is heard."""
    fields = dict(valid=FIX | OUTSIDE | BOARD | BATTERY | FPGA | CARD, counter=n, time=int(gps) - 1, lat_e7=100, lon_e7=200,
                  alt_cm=100_000, outside_cc=1500, board_cc=2000, battery_mv=6300, fpga_seq=10 * n, fpga_interval=HZ + 24)
    return beacon.encode(Beacon(**{**fields, **other}))


def radio_line(t, raw):
    return f"{t:.3f},good,{len(raw)},-92.0,7.5,310,{raw.hex()}\n"


def inbox_line(t, raw, result="good"):
    return f"{t:.3f},mail,7,{t - 20:.0f},{result},{raw.hex()}\n"


def answers(now, values={}, ages={}, states={}, without=(), t0=None, plan=PLAN, first=None, fill=(22000, "go"),
            more=()):
    """The record of a countdown in which every typed item is go, with the changes that a test asks for. `first` is the T-0 of the day
    before, `fill` the age and the result of the fill poll, and `more` are entries that come on top."""
    t0 = now if t0 is None else t0
    entries = [{"time": now - 43200, "kind": "t0", "at": first or t0}, {"time": now - ages.get("T-0", 0), "kind": "t0", "at": t0},
               {"time": now - 86400, "kind": "plan", **plan},
               {"time": now - fill[0], "kind": "poll", "name": "fill", "state": fill[1], "open": []}]
    entries += [{"time": now - ages.get(i.name, 0), "kind": "check", "item": i.name, "state": states.get(i.name, "go"),
                 "value": values.get(i.name, GOOD.get(i.name, "yes")), "limit": "", "note": ""} for i in TYPED if i.name not in without]
    return sorted([*entries, *more], key=lambda e: e["time"])


class Memory:
    """A record that is not on the disk, for the many short tests."""
    seal = "0" * 64

    def __init__(self, entries):
        self.entries = entries

    def add(self, now, kind, **fields):
        self.entries.append({"time": now, "kind": kind, **fields})


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.path = self.folder / "flight.jsonl"
        self.options = argparse.Namespace(radio=self.folder / "radio.csv", inbox=self.folder / "inbox.csv",
                                          site_height=1000.0, battery_min=6.0)
        self.logs()

    def logs(self, change=lambda k, fields: fields, lost=(), sat=(20, 160)):
        """Both logs at the time T: a beacon every 10 s for 15 minutes, the newest (k = 0) 4 s old, and number k = 20 also by satellite."""
        rows = {k: (T - 4 - 10 * k, sample(500 - k, T - 4 - 10 * k, **change(k, {}))) for k in range(90, -1, -1)}
        self.options.radio.write_text(countdown.RADIO_LOG + "\n" + "".join(radio_line(*row) for k, row in rows.items() if k not in lost))
        self.options.inbox.write_text(countdown.INBOX_LOG + "\n" + inbox_line(T - sat[1], rows[sat[0]][1]))
        return rows

    def bad(self, now=T):
        """The live checks that are no-go."""
        return {name for name, (go, _, _) in countdown.live(self.options, now).items() if not go}

    def poll(self, name="release", now=T, **changes):
        """The items that a poll finds open, when all the others are go."""
        said = []
        c = Countdown(Memory(answers(now, **changes)), self.options, None, said.append, lambda: now, lambda: 0.0)
        c.decide(name, now)
        entry = c.record.entries[-1]
        self.assertEqual((entry["kind"], entry["name"], entry["state"]), ("poll", name, "no-go" if entry["open"] else "go"))
        self.assertIn(f"{name.upper()} POLL: " + ("NO-GO. Do not" if entry["open"] else "GO. It lasts"), said[-1])
        self.said = said[-1]
        measured = {e["item"]: e["state"] for e in c.record.entries[-1 - len(LIVE) : -1]}          # it stands in the record before the poll
        self.assertEqual(measured, {name: "no-go" if name in entry["open"] else "go" for name in LIVE})
        return set(entry["open"])


class Polls(Case):
    def test_every_item_missing_old_and_no_go_in_turn(self):
        self.assertEqual((self.poll("fill"), self.poll("release")), (set(), set()))
        self.assertGreater(len(TYPED), 20)
        for item in TYPED:
            for poll in item.polls:
                for change in ({"without": {item.name}}, {"ages": {item.name: item.keep + 1}}, {"states": {item.name: "no-go"}}):
                    self.assertIn(item.name, self.poll(poll, **change), change)
        live = countdown.live
        for name in LIVE:
            with mock.patch("countdown.live", lambda *a: {**live(*a), name: (False, "", "")}):
                self.assertEqual((self.poll("fill"), self.poll("release")), ({name}, {name}))
        self.assertEqual(self.poll(now=T + 3600), LIVE)                   # the logs have got old, the answers are new
        self.options.radio.unlink()
        self.assertEqual(self.poll(), LIVE)

    def test_the_release_needs_all_that_the_fill_needs(self):
        self.assertEqual({p for i in ITEMS for p in i.polls}, {"fill", "release"})
        self.assertTrue(all("release" in i.polls for i in ITEMS))

    def test_each_answer_one_second_before_and_after_it_gets_old(self):
        self.assertEqual([i.name for i in TYPED if i.keep == 300], ["sky", "wind", "gusts", "camera", "clear"])
        self.assertEqual({i.keep for i in TYPED}, {300, 6 * 3600, 12 * 3600})
        for item in TYPED:
            keep = 7200 - 6200 if item.name == "pin" else item.keep         # cut 120 min after the pin, planned burst 6200 s after release
            before = {"pin": "timer", "notam": "T-0"}.get(item.name, item.name)     # what has to be answered before this item
            for seconds, old in ((keep - 1, False), (keep, False), (keep + 1, True)):
                self.assertEqual(item.name in self.poll(ages={item.name: seconds, before: seconds}), old, (item.name, seconds))
        for lasts, changes in ((300, {}), (200, {"ages": {"gusts": 100}}), (61, {"t0": T - 239}),
                               (30, {"ages": {"pin": 970, "timer": 970}})):
            self.poll(**changes)
            self.assertIn(f"It lasts {lasts} s at most", self.said)         # until an answer is old, T-0 has passed, the cut is too early

    def test_wind_and_gust_limits_for_0_1_2_and_3_helpers(self):
        for crew, wind, gust, bad in (
                (1, 5, 7.99, set()), (1, 5.01, 7.99, {"wind"}), (1, 5, 8, {"gusts"}),
                (2, 10, 10, set()), (2, 10.01, 10.01, {"wind", "gusts"}), (2, 9, 10.01, {"gusts"}),
                (3, 10, 10, set()), (3, 10.01, 10.01, {"wind", "gusts"}), (0, 0, 0, {"helpers", "wind", "gusts"}),
                (2, 5, 4.9, {"gusts"})):                                    # no gust is below the steady wind
            self.assertEqual(self.poll(values={"helpers": crew, "wind": wind, "gusts": gust}), bad, (crew, wind, gust))

    def test_a_no_is_no_go_when_all_else_is_go(self):
        c = Countdown(Memory(answers(T)), self.options, None, None, lambda: T, lambda: 0.0)
        for item in TYPED:
            if item.answer == "yes":
                self.assertEqual([bool(c.rule(item, value, T, T)[0]) for value in ("yes", "no")], [True, False], item.name)

    def test_the_drift_limit_goes_by_the_month_of_the_release(self):
        for day, most in (((4, 30, 23, 59), 400), ((5, 1, 0, 0), 200), ((9, 30, 23, 59), 200), ((10, 1, 0, 0), 400)):
            at = time.mktime((2027, *day, 0, 0, 0, -1))
            for name in ("drift", "late burst"):
                for km, bad in ((most, set()), (most + 0.01, {name}), (1, set()), (0, {name})):     # no flight drifts 0 km
                    self.assertEqual(self.poll("fill", values={name: km}, t0=at), {"T-0", *bad}, (day, name, km))   # it is still January

    def test_the_bays_weigh_450_g_at_most(self):
        """PLAN 4.1: with full bays the parachute would land it at 4.99 m/s on a hot day, and 5 is the limit."""
        for grams, bad in (0, set()), (450, set()), (451, {"bays"}), (1200, {"bays"}):
            self.assertEqual((self.poll("fill", values={"bays": grams}), self.poll(values={"bays": grams})), (bad, bad))
            self.assertEqual("NO-GO  bays: 1200 (at most 450 g on flight 1, until T5 allows more)" in self.said, grams == 1200)

    def test_the_timer_cuts_between_the_planned_burst_and_the_planned_landing(self):
        for minutes, bad in ((103, {"timer", "pin"}), (104, set()), (155, set()), (156, {"timer"})):
            self.assertEqual(self.poll(values={"timer": minutes}), bad, minutes)
        long = {**PLAN, "climb_m_s": 2.6}           # lands after 250 minutes, and the timer ends at 240
        self.assertEqual((self.poll(values={"timer": 240}, plan=long), self.poll(values={"timer": 241}, plan=long)), (set(), {"timer"}))
        c = Countdown(Memory(answers(T)), self.options, None, None, lambda: T, lambda: 0.0)         # late burst 119.4, early landing 140.8
        for minutes, words in ((104, "before the burst in the late case"), (119, "before the burst in the late case"),
                               (120, "planned burst to planned landing"), (140, "planned burst to planned landing"),
                               (141, "after the landing in the early case"), (155, "after the landing in the early case")):
            self.assertEqual(c.rule(countdown.NAMED["timer"], minutes, T, T), (True, f"104 to 155 min, {words}"))
        self.assertEqual(c.rule(countdown.NAMED["pin"], "yes", T, T), (True, f"runs since {hhmm(T)}, cuts 17 min after the planned burst"))

    def test_a_timer_answer_after_the_pin_asks_for_the_pin_again(self):
        self.assertEqual(self.poll(ages={"pin": 60, "timer": 61}), set())
        self.assertEqual(self.poll(ages={"pin": 60, "timer": 59}), {"pin"})
        self.assertEqual(self.poll(ages={"pin": 1840, "timer": 1840}), {"pin"})     # cut at 5360 s, planned burst at 6200 s
        self.assertIn(f"NO-GO  pin: yes (runs since {hhmm(T - 1840)}, cuts 14 min before the planned burst)", self.said)

    def test_a_plan_for_another_site_height_does_not_count(self):
        for ground, bad in ((1000.0, set()), (3281.0, {"window", "timer", "pin"}), (999.0, {"window", "timer", "pin"})):
            self.assertEqual(self.poll(plan={**PLAN, "ground_m": ground}), bad)
        self.assertIn("(for a 999 m site, type w)", self.said)

    def test_the_neck_lift_counts_after_a_fill_poll_that_was_go(self):
        for age, state, bad in ((100, "go", set()), (99, "go", {"neck lift"}), (101, "no-go", {"neck lift"}),
                                (100 + 43200, "go", set()), (101 + 43200, "go", {"neck lift"})):        # that was on another day
            self.assertEqual(self.poll(ages={"neck lift": 100}, fill=(age, state)), bad)

    def test_the_next_questions_are_for_the_release_only_after_a_fill_poll_that_was_go(self):
        for age, state, poll in ((43200, "go", "release"), (43201, "go", "fill"), (60, "no-go", "fill")):
            said = []
            Countdown(Memory(answers(T, fill=(age, state))), self.options, lambda: "", said.append, lambda: T, lambda: 0.0).questions()
            self.assertIn(f"for the {poll}", said[-1])

    def test_a_forecast_counts_for_a_t0_that_moves_by_2_hours_at_most(self):
        for moved, bad in ((7200, set()), (7201, set(TIED)), (-7200, set()), (-7201, set(TIED))):
            self.assertEqual(self.poll(ages=dict.fromkeys(TIED, 60), first=T - moved), bad)
        self.assertEqual(set(TIED), {"airspace", "drift", "late burst", "landing", "recovery", "contact"})

    def test_a_new_t0_asks_for_the_notam_again(self):
        self.assertEqual(self.poll(ages={"T-0": 60, "notam": 60}), set())
        self.assertEqual(self.poll(ages={"T-0": 59, "notam": 60}), {"notam"})

    def test_the_release_is_within_5_minutes_of_t0_and_a_hold_ends_only_with_a_new_t0(self):
        for t0, fill, release in ((T - 301, {"T-0"}, {"T-0"}), (T - 300, set(), set()), (T + 300, set(), set()), (T + 301, set(), {"T-0"}),
                                  (T + 7200, set(), {"T-0"}), (T + 7201, {"T-0"}, {"T-0"})):         # the fill comes at most 2 hours before
            self.assertEqual((self.poll("fill", t0=t0), self.poll(t0=t0)), (fill, release))
        self.assertIn("NO-GO  T-0: too early, it is in 120 min. To go now set a new one", self.said)
        self.poll(t0=T - 301)
        self.assertRegex(self.said, r"NO-GO  T-0: .*\(it has passed\)")
        for hold, bad in ((T - 61, set()), (T - 59, {"T-0"})):
            self.assertEqual(self.poll(ages={"T-0": 60, "notam": 60}, more=[{"time": hold, "kind": "hold", "reason": "test"}]), bad)

    def test_no_answer_from_before_a_fast_clock_counts(self):
        for value, bad in (("+61 s", {i.name for i in TYPED}), ("+60 s", set()), ("-61 s", set()), ("no such log", set())):
            clock = {"time": T, "kind": "check", "item": "clock", "state": "no-go", "value": value, "limit": "", "note": ""}
            self.assertEqual(self.poll(more=[clock]), bad, value)       # a GPS that has lost its fix looks up to 30 s fast, supervisor.h
        for ahead, bad in ((10, set()), (11, {i.name for i in TYPED})):         # nor one from before the clock was set back by over 10 s
            self.assertEqual(self.poll(more=[{"time": T + ahead, "kind": "note", "text": "x"}]), bad)

    def test_what_a_question_has_to_name(self):
        for name, words in (("helpers", "without you"), ("helpers", "did the fill and release three times (T10)"), ("rules", "every point"),
                            ("tracker", "on its own service"), ("landing", "free of"), ("clear", "Everybody clear"),
                            ("clock", "the computer that writes the receive log"),
                            ("notam", "filed 6-24 h before, T-0 within 30 min of their time"),                    # 14 CFR 101.37
                            ("osiris", "airspace, satellites, fire/weather, sanctions screen"),
                            ("sky", "At most half the sky cloudy, sight over 5 miles, landing in daylight")):      # 101.33 and 101.35
            self.assertIn(words, countdown.NAMED[name].question)


class Live(Case):
    def change(self, newest=None, **every):
        """The same logs with other fields in every beacon, or only in the newest one."""
        self.logs(lambda k, fields: {**every, **(newest if newest and k == 0 else {})})
        return self.bad()

    def test_the_values_that_go_into_the_record(self):
        def values(now=T):
            return [value for _, value, _ in countdown.live(self.options, now).values()]
        self.assertEqual(values(), ["30 of 30, newest 4 s old", "none for 83 min", "takes data", "1000 m", "6.3 V",
                                    "15 C outside, 20 C on the board", "2.0 ppm", "160 s ago", "+1 s"])
        self.assertEqual(values(T + 40), ["0 of 30, newest 44 s old", *["no fresh beacon"] * 6, "200 s ago", "no fresh beacon"])
        self.change(valid=0)
        self.assertEqual(values()[1:], ["none for 83 min", "took no data in 30 of 30 beacons", *["not reported"] * 4, "160 s ago",
                                        "not reported"])
        self.change(fpga_flags=NO_PPS)
        self.assertEqual(values()[6], "no clock reading")
        self.assertEqual(values(T + 3600)[7], "none")
        for path in (self.options.radio, self.options.inbox):
            path.unlink()
        self.assertEqual(values(), ["0 of 30", *["no such log"] * 8])

    def test_beacons_with_a_seal_are_judged_as_those_without(self):
        """50 bytes with a seal read as the same beacons without one: every check gives the same answer, because the countdown does
        not look at a seal. The satellite message counts if its bytes were heard by radio too, seal and all. The same beacon
        without its seal is not what the payload sent, so it does not count."""
        plain = countdown.live(self.options, T)
        with mock.patch.object(beacon, "encode", lambda b: seal.close(bytes(range(16)), b)):
            rows = self.logs()
        self.assertEqual(({len(raw) for _, raw in rows.values()}, countdown.live(self.options, T), self.bad()), ({50}, plain, set()))
        bare = beacon.encode(beacon.decode(rows[20][1])[0][0])
        self.options.inbox.write_text(countdown.INBOX_LOG + "\n" + inbox_line(T - 160, bare))
        self.assertEqual((len(bare), self.bad(), countdown.live(self.options, T)["satellite"][1]), (45, {"satellite"}, "none"))

    def test_beacons_heard(self):
        """Of the 30 beacons before the newest one. That one is not counted: it may be a stranger's until the next has come."""
        self.assertEqual((self.bad(), countdown.live(self.options, T)["radio"][1]), (set(), "30 of 30, newest 4 s old"))
        self.logs(lost=range(1, 4))
        self.assertEqual(self.bad(), set())                         # 27 of 30
        self.logs(lost=range(1, 5))
        self.assertEqual(self.bad(), {"radio"})                     # 26 of 30
        text = self.options.radio.read_text()
        self.options.radio.write_text(text + text.splitlines(True)[-1])
        self.assertEqual(self.bad(), {"radio"})                     # the same beacon twice is one beacon
        self.assertEqual(self.bad(T - 4), {"radio"})
        for lost, bad in (((1, 2, 3, 31), set()), ((1, 2, 3, 30), {"radio"})):      # the one from 310 s before the newest is number 31
            self.logs(lost=lost)
            self.assertEqual(self.bad(), bad)
        self.logs(lost=range(1, 6))                                 # the beacon before the newest is over a minute old
        self.assertEqual((self.bad(), countdown.live(self.options, T)["battery"][1]), (LIVE - {"satellite"}, "one beacon so far"))

    def test_the_newest_beacon_is_fresh(self):
        self.assertEqual(self.bad(T - 4 + 30), set())
        self.assertEqual(self.bad(T - 4 + 31), LIVE - {"satellite"})

    def test_a_good_row_that_is_no_beacon_is_left_out(self):
        with open(self.options.radio, "a") as f:
            f.write(radio_line(T, bytes(45)))
        self.assertEqual((self.bad(), countdown.live(self.options, T)["radio"][1]), (set(), "30 of 30, newest 4 s old"))

    def test_beacons_from_before_a_payload_restart_do_not_count(self):
        for highest, bad in ((27, {"restarts"}), (26, {"restarts", "radio"})):          # 27 and 26 since the restart, and the newest one
            self.logs(lambda k, fields: {"counter": highest - k, "fpga_seq": 10 * (highest - k) + 5} if k <= highest else fields)
            self.assertEqual(self.bad(), bad)
        # 24 since the restart, and three older ones whose counters would fill the gaps
        self.logs(lambda k, fields: {"counter": 26 - k if k < 27 else max(0, 34 - k), "fpga_seq": 1000 - k},
                  lost=(19, 20, 21, *range(30, 91)), sat=(5, 30))
        self.assertEqual(self.bad(), {"restarts", "radio"})

    def test_the_logger_runs_for_15_minutes(self):
        """One that starts again and again passes every other check in between. The counter tells how long it has run, so the receiver
        need not have heard the start."""
        for ago, heard, bad, text in ((40, 90, {"restarts"}, "none for 6 min"), (89, 90, {"restarts"}, "none for 14 min"),
                                      (89, 30, {"restarts"}, "none for 14 min"), (90, 90, set(), "none for 15 min")):
            self.logs(lambda k, fields: {"counter": ago - k if k <= ago else 500 - k}, lost=range(heard, 91))
            self.assertEqual((self.bad(), countdown.live(self.options, T)["restarts"][1]), (bad, text))
        self.logs(lost=range(0, 91, 2))                             # gaps are no restarts
        self.assertNotIn("restarts", self.bad())
        self.assertEqual(countdown.RESTART, 900)

    def test_a_card_that_stops_now_and_then(self):
        for since, bad, text in ((29, {"memory card"}, "took no data in 1 of 30 beacons"), (30, set(), "takes data")):
            self.logs(lambda k, fields: {"valid": FIX | OUTSIDE | BOARD | BATTERY | FPGA} if k == since else {})
            self.assertEqual((self.bad(), countdown.live(self.options, T)["memory card"][1]), (bad, text))

    def test_height_battery_and_temperatures(self):
        for cm, bad in ((105_000, set()), (105_001, {"fix"}), (95_000, set()), (94_999, {"fix"})):
            self.assertEqual(self.change({"alt_cm": cm}), bad)
        for mv, bad in ((6000, set()), (5999, {"battery"})):
            self.assertEqual(self.change({"battery_mv": mv}), bad)
        every = FIX | OUTSIDE | BOARD | BATTERY | FPGA | CARD
        for bit, bad in ((FIX, {"fix", "clock"}), (OUTSIDE, {"temperatures"}), (BOARD, {"temperatures"}), (BATTERY, {"battery"}),
                         (FPGA, {"fpga"}), (CARD, {"memory card"})):
            self.assertEqual(self.change({"valid": every & ~bit}), bad)

    def test_fpga(self):
        for ticks, bad in ((12_005_999, set()), (12_006_000, {"fpga"}), (11_994_001, set()), (11_994_000, {"fpga"})):     # 500 ppm
            self.assertEqual(self.change({"fpga_interval": ticks}), bad)
        for fields in ({"fpga_flags": NO_PPS}, {"fpga_seq": 4990}, {"fpga_seq": 3}):         # no pulse, not rising, started again
            self.assertEqual(self.change(fields), {"fpga"})
        for k, bad in ((29, {"fpga"}), (30, set())):                # number k is the last from before it started again, 294 and 304 s ago
            self.logs(lambda n, fields: {"fpga_seq": 1000 - n + 9999 * (n >= k)})
            self.assertEqual(self.bad(), bad)
        self.logs(lost=range(2, 31), sat=(40, 160))                 # two beacons show that it rises
        self.assertEqual(self.bad(), {"radio"})
        self.logs(lost=range(1, 31), sat=(40, 160))                 # one beacon alone shows nothing
        self.assertEqual(self.bad(), LIVE - {"satellite"})

    def test_the_computers_clock(self):
        for off, bad in ((-10, set()), (-11, {"clock"}), (10, set()), (11, {"clock"})):
            self.assertEqual(self.change({"time": int(T) - 4 + off}), bad)

    def test_satellite(self):
        for age, bad in ((900, set()), (901, {"satellite"}), (-10, set()), (-11, {"satellite"})):    # the mail server has its own clock
            self.logs(sat=(20, age))
            self.assertEqual(self.bad(), bad)
        self.logs(sat=(90, 60))                                     # a message that comes now with a beacon heard 900 or 901 s ago
        self.assertEqual((self.bad(T - 4), self.bad(T - 3)), (set(), {"satellite"}))
        rows = self.logs()
        for line in (inbox_line(T - 60, sample(500, T)), inbox_line(T - 60, rows[5][1], "not_ours")):       # not heard by radio, not ours
            self.options.inbox.write_text(countdown.INBOX_LOG + "\n" + line)
            self.assertEqual(self.bad(), {"satellite"})

    def test_a_log_that_is_missing_empty_or_from_yesterday(self):
        self.assertEqual(self.bad(T + 86400), LIVE)
        for path, bad in ((self.options.radio, LIVE), (self.options.inbox, {"satellite"})):
            good = path.read_bytes()
            header, rows = good.split(b"\n", 1)
            for data in (b"", header + b"\n", b"\xff\x00\n" * 9, rows, None):
                path.unlink() if data is None else path.write_bytes(data)
                self.assertEqual(self.bad(), bad)
            path.write_bytes(good)

    def test_a_log_that_grows_or_ends_in_the_middle_of_a_line(self):
        radio, inbox = self.options.radio.read_bytes(), self.options.inbox.read_bytes()
        lines = radio.splitlines(True)
        self.options.radio.write_bytes(b"".join(lines[:-4]))        # the newest is 44 s old
        self.assertEqual(self.bad(), LIVE - {"satellite"})
        self.options.radio.write_bytes(radio)
        self.assertEqual(self.bad(), set())
        for cut in range(1, len(lines[-1])):
            self.options.radio.write_bytes(radio[:-cut])
            self.assertIn("newest 14 s", countdown.live(self.options, T)["radio"][1])       # so the last whole line counts
            self.assertEqual(self.bad(), set())
        for cut in range(1, len(inbox.splitlines(True)[-1])):
            self.options.inbox.write_bytes(inbox[:-cut])
            self.assertIn("satellite", self.bad())
        self.options.inbox.write_bytes(inbox)
        for end in (b"", b"\n"):                                    # the receiver died in the middle of a line and was started again
            self.options.radio.write_bytes(b"".join([*lines[:-3], b"1800000,good,45,-9" + end, *lines[-3:]]))
            self.assertEqual(self.bad(), set())

    def test_a_clock_that_is_set_back_makes_no_old_beacon_new(self):
        self.logs(sat=(0, 4))
        for back in (3600, 300):                                    # set back by so much just now, so the age of every beacon is unknown
            self.assertEqual(self.bad(T - back), LIVE)
        self.assertEqual((self.bad(T - 4 - 10), self.bad(T - 4 - 11)), (set(), LIVE))       # 10 s change no age much
        for first, n in ((0, 6), (6, 30)):                          # set back by 300 s, then 6 and 30 more beacons
            with open(self.options.radio, "a") as f:
                f.writelines(radio_line(T - 300 + 10 * i, sample(501 + i, T + 10 * i)) for i in range(first, n))
            found = countdown.live(self.options, T - 306 + 10 * n)      # the run goes on, and its count with it. After 30, the rows
            few = ", by fewer than 27 beacons" * (n < 27)               # from before lie around now again. Six say too little
            self.assertEqual((found["radio"][1], found["battery"][:2], found["clock"][:2]),
                             ("30 of 30, newest 4 s old", (True, "6.3 V"), (False, "-299 s" + few)), n)

    def test_the_beacons_before_a_clock_that_was_set_back_are_10_s_older(self):
        """The clock is set back by 5 minutes, and one beacon comes under the new clock. The newest one from before is taken to be
        10 s older than that one, because the payload lets 10 s pass from one beacon to the next. So a weak battery in the third one
        before is asked for 30 s after it and no longer. Without those 10 s every old beacon would be asked for 10 s more."""
        self.logs(lambda k, fields: {"battery_mv": 5900} if k == 2 else {})
        with open(self.options.radio, "a") as f:
            f.write(radio_line(T - 300, sample(501, T)))
        self.assertEqual([countdown.live(self.options, T - 300 + s)["battery"][:2] for s in (0, 1)],
                         [(False, "5.9 V"), (True, "6.3 V")])


class Strangers(Case):
    """Rows of the receive log that the payload did not send, or not at that time. Anybody with a transmitter can put them there. A
    security review did: one such row turned five checks to no-go and made every typed answer void, and one hid a weak battery."""
    ALL = FIX | OUTSIDE | BOARD | BATTERY | FPGA | CARD

    def also(self, *more, **logs):
        """Both logs as logs() makes them, with these (time, bytes) as rows of the receive log too, each at its place in time."""
        rows = self.logs(**logs)
        kept = [row for k, row in rows.items() if k not in logs.get("lost", ())]
        text = "".join(radio_line(*row) for row in sorted([*kept, *more], key=lambda row: row[0]))
        self.options.radio.write_text(countdown.RADIO_LOG + "\n" + text)
        return rows

    def read(self, now=T):
        return {name: (bool(go), value) for name, (go, value, _) in countdown.live(self.options, now).items()}

    def test_one_strange_beacon_decides_nothing(self):
        """As in the review: a count of 3, a weak battery and a GPS time of two minutes ago. It was heard 2, 30 or 31 s ago."""
        clean, odd = self.read(), sample(3, T - 125, battery_mv=5000, fpga_seq=1)
        for ago, changed in ((2, {"radio", "restarts", "clock"}), (30, {"radio", "restarts", "clock"}), (31, {"radio"})):
            self.also((T - ago, odd))
            found = self.read()
            self.assertEqual({name for name in found if found[name] != clean[name]}, changed)
            self.assertEqual(found["radio"], (True, "30 of 30, newest 4 s old, 1 of another run"))
            if ago < 31:
                self.assertEqual((found["restarts"], found["clock"]),
                                 ((False, f"a beacon of another run {ago} s ago"), (False, "not judged: a beacon of another run")))

    def test_of_the_clock_values_the_smallest_one_is_shown(self):
        """The beacons of the last 30 s all carry a GPS time, and all say go or all say no-go. A GPS time is never ahead of the clock
        that hears it, and a fix that is some seconds old makes that clock look faster than it is. So the smallest value stands."""
        for newest, before, said in ((4, 6, (True, "+4 s")), (6, 4, (True, "+4 s")), (14, 12, (False, "+12 s")),
                                     (12, 14, (False, "+12 s"))):
            self.logs(change=lambda k, f: {"time": int(T - 4 - 10 * k) - (newest if k == 0 else before if k < 3 else 1)})
            self.assertEqual(self.read()["clock"], said, (newest, before))
        self.logs(change=lambda k, f: {"time": int(T - 4 - 10 * k) - (12 if k < 2 else 1)})         # the one of 24 s ago says go
        self.assertEqual(self.read()["clock"], (False, "+12 s, +1 s in a beacon before"))

    def test_a_beacon_that_is_sent_again_decides_nothing(self):
        clean, rows = self.read(), self.logs()
        self.also((T - 2, rows[12][1]))                             # the payload's own one of two minutes ago, byte for byte
        self.assertEqual(self.read(), {**clean, "radio": (True, "30 of 30, newest 4 s old, 1 heard twice")})
        self.also((T - 2, rows[12][1]), (T - 1, rows[12][1]), lost=(12,))       # the receiver missed it then, so the first is no copy
        found = self.read()
        self.assertEqual({name for name in found if found[name] != clean[name]}, {"radio", "restarts", "clock"})
        self.assertEqual(found["radio"], (True, "29 of 30, newest 4 s old, 1 of another run, 1 heard twice"))
        self.also((T - 2, rows[40][1]))                             # one from before the 5 minutes that are looked at
        self.assertEqual(self.read()["radio"], (True, "30 of 30, newest 4 s old, 1 of another run"))

    def test_no_typed_answer_is_lost_by_such_a_row(self):
        """Before, each of these made the clock look fast by minutes, and with that no answer from before it counted. The third has
        the next count and a GPS time of an hour ago. For the fourth the payload's own newest has no GPS time, which speaks neither
        for that hour nor against it. The four before it speak against it, so the row is a run of its own."""
        no_fix = {"change": lambda k, f: {"valid": self.ALL & ~FIX, "time": 0} if k == 0 else {}}
        for odd, logs, left in ((sample(3, T - 125), {}, {"restarts", "clock"}), (self.logs()[12][1], {}, set()),
                                (sample(501, T - 3600), {}, {"restarts", "clock"}),
                                (sample(501, T - 3600), no_fix, {"fix", "restarts", "clock"})):
            self.also((T - 2, odd), **logs)
            said = []
            c = Countdown(Memory(answers(T)), self.options, None, said.append, lambda: T, lambda: 0.0)
            before = list(c.record.entries)
            self.assertFalse(countdown.fast(c.measure(T)["clock"][1]))
            self.assertEqual((said, c.record.entries), ([], before))            # no word about the clock, and nothing is written down
            self.assertEqual(self.poll(), left)                                 # so no typed answer is open
        self.assertEqual(self.read()["clock"], (False, "not judged: a beacon of another run"))

    def looks(self, now):
        """What a look at the time `now` finds, after it is seen that it calls no clock fast and writes nothing down."""
        said = []
        c = Countdown(Memory(answers(now)), self.options, None, said.append, lambda: now, lambda: 0.0)
        before = list(c.record.entries)
        found = c.measure(now)
        self.assertEqual((countdown.fast(found["clock"][1]), said, c.record.entries), (False, [], before), now - T)
        return {name: (bool(go), value) for name, (go, value, _) in found.items()}

    def test_a_row_while_no_beacon_of_ours_is_fresh(self):
        """As in the second review. The payload's newest beacon is 34 s old, or the payload is not on yet, and one row comes: a count
        of 3 with a GPS time of two minutes ago, or the payload's own beacon of 6 minutes ago once more. Before, that row was the
        only fresh one, so it decided: the clock looked fast by minutes, every typed answer was void, and its readings were go."""
        readings = ("restarts", "memory card", "fix", "battery", "temperatures", "fpga", "clock")
        for odd in (sample(3, T - 125), self.logs()[36][1]):
            for lost in (range(3), range(91)):
                self.also((T - 2, odd), lost=lost)
                found = self.looks(T)
                self.assertEqual({name: found[name] for name in readings}, dict.fromkeys(readings, (False, "one beacon so far")))
                self.assertEqual(self.poll() - {"satellite"}, LIVE - {"satellite"})         # and no typed answer is open

    def test_rows_that_go_on_with_our_counts(self):
        """As in the second review: three rows with the payload's next counts. The first has no GPS time, so no time speaks against
        it, and the next two say that it is an hour later than the clock has it. Or their GPS times lie 38, 76 and 114 s back, each
        near enough to the one before. They come in one burst after a beacon of the payload, or in its rhythm while it is not heard.
        Before, each was tried against the rows just before it: all three joined the run, the clock looked fast, and the next look
        made every typed answer void. Now more than half of the run's newest five have to agree, and those are the payload's."""
        typed = {i.name for i in TYPED}
        for back in ((None, 3600, 3600), (38, 76, 114)):
            for times, looks in (((-3, -2, -1), (0, 3, 8, 27, 28.5, 40)), ((6, 16, 26), (27, 30, 34, 37, 50))):
                self.also(*[(T + at, sample(501 + i, T + at - (gone or 0), **({} if gone else {"valid": self.ALL & ~FIX, "time": 0})))
                            for i, (at, gone) in enumerate(zip(times, back))])
                for now in looks:
                    self.looks(T + now)
                    self.assertFalse(self.poll(now=T + now) & typed, (back, times, now))
        self.assertEqual(self.looks(T + 37)["clock"], (False, "+77 s, by fewer than 27 beacons"))

    def test_a_weak_battery_and_two_good_rows(self):
        """As in the second review: the payload reports 5.9 V and no outside temperature, and two rows with its next counts say that
        all is well. Before, the newest two beacons decided, so for 8 s the release poll was go. Now every beacon of the last 30 s
        is asked. The rows come in one burst, or in the payload's rhythm while it is not heard."""
        weak = {"change": lambda k, f: {"battery_mv": 5900, "valid": self.ALL & ~OUTSIDE}}
        for times, looks in (((-2, -1), (0, 4, 8, 25)), ((6, 16), (17, 25))):
            self.also(*[(T + at, sample(501 + i, T + at)) for i, at in enumerate(times)], **weak)
            for now in looks:
                self.assertLessEqual({"battery", "temperatures"}, self.bad(T + now), (times, now))
                self.assertLessEqual({"battery", "temperatures"}, self.poll(now=T + now), (times, now))
        # What stays open, and live() and the README say so: after 30 s without a beacon of the payload, the two are taken for it
        self.assertEqual((self.bad(T + 27), self.read(T + 27)["battery"]), (set(), (True, "6.3 V")))

    def test_two_rows_in_one_burst_are_not_two_beacons(self):
        """The payload is not on. Two rows 1 s apart, the second with the next count, are a run of two. Its readings are not believed:
        the payload's own beacons lie 10 s apart. Two that do lie 10 s apart are taken for the payload's, as live() says."""
        for gap, value, bad in ((1, "beacons too close", LIVE), (7.5, "beacons too close", LIVE), (10, "6.3 V", {"radio", "satellite"})):
            self.also((T - 2 - gap, sample(700, T - 2 - gap)), (T - 2, sample(701, T - 2)), lost=range(91))
            self.assertEqual((self.read()["battery"][1], self.bad()), (value, bad), gap)

    def test_one_row_with_the_next_count_lifts_no_radio_count(self):
        """26 of the payload's last 30 beacons were heard. Before, a stranger's beacon with the next count made that 27: it was counted
        itself, and one that was missed 5 minutes ago was not counted any more."""
        self.logs(lost=(1, 2, 3, 29))
        self.assertEqual(self.read()["radio"], (False, "26 of 30, newest 4 s old"))
        self.also((T - 2, sample(501, T - 2)), lost=(1, 2, 3, 29))
        self.assertEqual(self.read()["radio"], (False, "26 of 30, newest 2 s old"))

    def test_a_missed_count_that_somebody_else_sends(self):
        """What stays open as long as a beacon carries no key. The receiver missed four of the payload's last 30 beacons, so the radio
        check is no-go. Then somebody sends a beacon of his own with one of the missed counts, 2 s after the payload sent that one,
        and with a GPS time to match. Nothing tells it from the payload's own beacon, so it is counted, and the check is go. This
        test holds that, so that nobody takes the check for more than it is."""
        self.logs(lost=(1, 2, 3, 29))
        self.assertEqual((self.read()["radio"], self.bad()), ((False, "26 of 30, newest 4 s old"), {"radio"}))
        self.also((T - 22, sample(498, T - 22, outside_cc=1400)), lost=(1, 2, 3, 29))
        self.assertEqual((self.read()["radio"], self.bad()), ((True, "27 of 30, newest 4 s old"), set()))

    def test_rows_in_a_burst_prove_no_15_minutes(self):
        """The payload started twelve and a half minutes ago. Before, 18 rows in 9 s, each with the next count, joined its run one after
        the other, and its count then said 15 minutes. Now each has to come 10 s after more than half of the five before it."""
        fields = {"change": lambda k, f: {"counter": 75 - k} if k < 76 else {}}
        self.logs(**fields)
        self.assertEqual(self.read()["restarts"], (False, "none for 12 min"))
        self.also(*[(T - 4 + i / 2, sample(75 + i, T - 4 + i / 2)) for i in range(1, 19)], **fields)
        go, value = self.read(T + 6)["restarts"]
        self.assertEqual((go, "another run" in value), (False, True), value)

    def test_the_crew_sets_the_clock_while_beacons_come(self):
        """The clock of this computer was 11 s, two minutes or an hour fast, or 25 s slow, and the crew sets it right. The run goes
        on and the radio check stays go: nothing is lost but the 20 s until two beacons have come under the new clock. Before, each
        of them cut the run, and the radio check was no-go for 5 minutes. A clock that was more than 30 s slow still cuts it."""
        def logs(wrong, since):
            """The usual logs, but the rows from before the newest ones were written while the clock was wrong by so much."""
            text = "".join(radio_line(t + wrong * (k >= since), raw) for k, (t, raw) in self.logs().items())
            self.options.radio.write_text(countdown.RADIO_LOG + "\n" + text)
        for wrong, radio, one in ((11, "30 of 30", "set a moment ago"), (120, "30 of 30", "set a moment ago"),
                                  (3600, "30 of 30", "set a moment ago"), (-25, "28 of 30", "+1 s, -24 s in the beacon before")):
            logs(wrong, 3)
            self.assertEqual((self.bad(), self.read()["radio"]), (set(), (True, radio + ", newest 4 s old")), wrong)
            logs(wrong, 1)                                          # one beacon since: it does not say alone how the clock goes now
            self.assertEqual((self.bad(), self.read()["clock"]), ({"clock"}, (False, one)), wrong)
        logs(-31, 3)
        self.assertEqual((self.bad(), self.read()["radio"]), ({"radio"}, (False, "2 of 30, newest 4 s old, 25 of another run")))

    def test_one_good_beacon_does_not_hide_a_payload_that_is_not_ready(self):
        """It comes 2 s after the payload's newest and carries the next count, so it fits the run. All is well in it."""
        cases = (({"battery_mv": 5900}, "battery"), ({"valid": self.ALL & ~OUTSIDE}, "temperatures"), ({"alt_cm": 160_000}, "fix"),
                 ({"fpga_interval": HZ + 9000}, "fpga"), ({"valid": self.ALL & ~CARD}, "memory card"))
        for fields, bad in cases:
            self.also((T - 2, sample(501, T - 2)), change=lambda k, f: fields)
            self.assertEqual((self.bad(), self.read()["radio"]), ({bad}, (True, "30 of 30, newest 2 s old")))
        self.also((T - 2, sample(501, T - 2)), change=lambda k, f: {"time": int(T - 4 - 10 * k) - 21})      # the clock is 20 s fast
        self.assertEqual((self.bad(), self.read()["clock"]), ({"clock"}, (False, "+1 s, +21 s in the beacon before")))

    def test_a_count_that_does_not_follow_is_no_proof_of_15_minutes(self):
        """The payload started 5 minutes ago. A beacon with a count of 14 hours does not belong to its run."""
        for ago, bad, value in ((2, {"restarts", "clock"}, "a beacon of another run 2 s ago"), (31, {"restarts"}, "none for 5 min")):
            self.also((T - ago, sample(5000, T - ago)), change=lambda k, f: {"counter": 30 - k} if k < 31 else {})
            self.assertEqual((self.bad(), self.read()["restarts"][1]), (bad, value))

    def test_two_good_beacons_before_ours_open_no_poll(self):
        """Each comes a second before one of the payload's and carries its count. The payload's own two then are a run of their own,
        and while that goes on the restarts and the clock are no-go. So the battery that the strangers report lets no poll be go:
        not while the payload's last beacon in their run is fresh, and not after it."""
        self.also((T - 15, sample(499, T - 15)), (T - 5, sample(500, T - 5)), change=lambda k, f: {"battery_mv": 5900})
        found = self.read()
        self.assertEqual((found["battery"], found["radio"]), ((False, "5.9 V"), (True, "30 of 30, newest 5 s old, 2 of another run")))
        self.assertEqual((self.bad(), self.poll()), ({"battery", "restarts", "clock"},) * 2)
        self.assertEqual((self.read(T + 7)["battery"], self.bad(T + 7), self.poll(now=T + 7)),
                         ((True, "6.3 V"), {"restarts", "clock"}, {"restarts", "clock"}))

    def test_a_second_sender_all_the_time(self):
        """Beacons in the same rhythm with counts of their own. Whichever run decides, the other keeps two checks no-go."""
        for after, n, radio in ((1, 30, "30 of 30, newest 4 s old, 30 of another run"),       # 30 of them against 31 of the payload's
                                (9, 32, "30 of 30, newest 9 s old, 31 of another run")):      # 31 against 31, and theirs began first
            self.also(*[(T - after - 10 * k, sample(9000 - k, T - after - 10 * k)) for k in range(n)])
            self.assertEqual(self.read()["radio"], (True, radio))
            self.assertEqual(self.bad(), {"restarts", "clock"})

    def test_a_row_after_the_clock_was_set_back_makes_no_old_run_fresh(self):
        """The payload falls silent, the crew sets the clock back by an hour, and then one strange row comes. Nothing tells how long
        the payload has been silent: the step is taken out of the times before that row as if 10 s lay between the two, so the
        payload's last beacon looks 14 s old. Only a run whose newest beacon was heard since the clock was set goes on. Else that
        one row would make the radio check go for a payload that says nothing."""
        self.logs()
        with open(self.options.radio, "a") as f:
            f.write(radio_line(T - 3298, sample(3, T - 3298)))
        self.assertEqual(self.read(T - 3294)["radio"], (False, "0 of 30, newest 4 s old, 30 of another run"))
        self.assertEqual(self.bad(T - 3294), LIVE)

    def test_a_few_beacons_do_not_call_the_clock_fast(self):
        """The payload's GPS has no fix yet, or reports nothing in three beacons. Then three rows come with its next counts in its
        rhythm, dated two minutes back. No time in the beacons before speaks against them, so they go on with its run, and all that
        are asked say that the clock is two minutes fast. Before, that value stood alone if no beacon of the run said another
        thing, and the next look made every typed answer void. Now 27 of the run's newest 31 have to say so with a GPS time of
        their own. In the third case 27 do, and one from before the three without a time says another thing. And the radio check
        has to be go: with four of the last 30 beacons missed, a clock that is two minutes fast is not called fast yet."""
        dark, typed = {"valid": self.ALL & ~FIX, "time": 0}, {i.name for i in TYPED}
        few, other = "by fewer than 27 beacons", "+1 s in a beacon before"
        for back, until, value in ((3, 91, few), (3, 6, few), (27, 30, other)):
            self.logs(lambda k, f: {"time": int(T - 4 - 10 * k) - 120} if k < back else dark if k < until else {})
            self.assertEqual(self.looks(T)["clock"], (False, "+120 s, " + value), (back, until))
            self.assertEqual((self.read()["radio"], self.poll() & typed), ((True, "30 of 30, newest 4 s old"), set()), (back, until))
        for lost, value in (((5, 9, 13), "+120 s"), ((5, 9, 13, 17), "+120 s, " + few)):
            self.logs(lambda k, f: {"time": int(T - 4 - 10 * k) - 120}, lost=lost)
            self.assertEqual(self.read()["clock"], (False, value), lost)

    def test_two_rows_cannot_carry_a_clock_over_the_minute(self):
        """As in the third review. This computer's clock is 21 to 59 s fast: that is no-go, and it makes no answer void. The
        payload's next three beacons are not heard, and two rows come 10 s apart with its next counts, dated 40 s further back.
        Only they are asked, and the 29 beacons before them lie within 40 s of what they say. Before, their value stood alone
        then. It was over a minute, so a look made every typed answer void. Now a value over a minute stands alone only if each
        GPS time of the newest 31 beacons reads over a minute too."""
        for fast in 21, 25, 59:
            rows = [(T + 6 + 10 * n, sample(501 + n, T, time=int(T + 6 + 10 * n) - fast - 40)) for n in range(2)]
            self.also(*rows, change=lambda k, f: {"time": int(T - 4 - 10 * k) - fast})
            self.assertEqual(self.looks(T + 30)["clock"], (False, f"+{fast + 40} s, by fewer than 27 beacons"), fast)
        self.logs(lambda k, f: {"time": int(T - 4 - 10 * k) - 61})                    # 61 s fast, by every beacon: that stands alone
        found = self.read()
        self.assertEqual((found["clock"], countdown.fast(found["clock"][1])), ((False, "+61 s"), True))
        self.logs(lambda k, f: {"time": int(T - 4 - 10 * k) - (60 if k == 30 else 61)})
        self.assertEqual(self.read()["clock"], (False, "+61 s, +60 s in a beacon before"))

    def test_one_row_keeps_a_fast_clock_from_voiding_the_answers(self):
        """What stays open, as in the fourth review. This computer's clock is 90 s fast, by every beacon: that value stands alone, and
        a look makes every typed answer void. One beacon of the payload is not heard, and a row comes in its place with its
        count, dated so that it reads 50 s. A value over a minute stands alone only if each of the newest 31 beacons reads over a
        minute too: while that row is one of them, for 5 minutes, the check is no-go and no answer is made void. A row that reads
        21 s lies more than 40 s from the value, so it is a beacon of another run. When it is older than 30 s it keeps nothing
        away. While it is fresh the clock is not judged at all, so no clock, however fast, makes an answer void then: one such
        row every 30 s does that for as long as it comes (the second look of the fourth review)."""
        def change(k, fields):
            return {"time": int(T - 4 - 10 * k) - 90}
        self.logs(change)
        found = self.read()
        self.assertEqual((found["clock"], countdown.fast(found["clock"][1])), ((False, "+90 s"), True))
        held, strange = "+90 s, +50 s in a beacon before", "not judged: a beacon of another run"
        for k, reads, value in (3, 50, held), (30, 50, held), (31, 50, "+90 s"), (3, 21, "+90 s"), (1, 21, strange), (2, 21, strange):
            self.also((T - 4 - 10 * k, sample(500 - k, T - 4 - 10 * k, time=int(T - 4 - 10 * k) - reads)), lost=(k,), change=change)
            found = self.read()
            self.assertEqual((found["clock"], countdown.fast(found["clock"][1])), ((False, value), value == "+90 s"), (k, reads))

    def test_one_mail_turns_the_satellite_check_to_go(self):
        """What stays open, as in the third review. A message counts for the satellite check if its bytes were heard by radio in the
        last 15 minutes. Who sent the mail is not looked at: with no message of the payload, one mail of anybody's with a beacon
        that this receiver heard turns the check to go."""
        rows = self.logs()
        self.options.inbox.write_text(countdown.INBOX_LOG + "\n")
        self.assertEqual(self.read()["satellite"], (False, "none"))
        self.options.inbox.write_text(countdown.INBOX_LOG + "\n" + inbox_line(T - 5, rows[1][1]))
        self.assertEqual(self.read()["satellite"], (True, "5 s ago"))

    def test_a_missed_beacon_that_comes_late_does_not_cut_the_run(self):
        """Somebody sends the payload's beacon of 24 s ago, which this receiver missed like the two around it. It fits the run. The
        payload's next one comes too soon after it, but in time after the one before, and that one is tried too."""
        rows = self.logs()
        self.also((T - 6, rows[2][1]), lost=(1, 2, 3))
        found = self.read()
        self.assertEqual(found["radio"], (True, "28 of 30, newest 4 s old"))
        self.assertEqual(found["clock"], (False, "+1 s, +19 s in the beacon before"))
        self.assertEqual(self.bad(), {"clock"})
        self.also((T - 6, rows[2][1]), (T + 6, sample(501, T + 6)), lost=(1, 2, 3))
        self.assertEqual((self.read(T + 10)["radio"], self.bad(T + 10)), ((True, "28 of 30, newest 4 s old"), {"clock"}))
        self.assertEqual(self.bad(T + 25), set())                   # 30 s after the late one, it is not asked any more

    def test_a_payload_that_starts_again_shows_with_its_first_beacon(self):
        self.logs(lambda k, fields: {"counter": 1 - k} if k < 2 else {})               # it started again 20 s ago
        found = self.read()
        self.assertEqual((found["radio"], found["restarts"]),
                         ((True, "28 of 30, newest 24 s old, 2 of another run"), (False, "a beacon of another run 4 s ago")))
        found = self.read(T + 7)                                    # 31 s after the last one of the run before: the new run decides
        self.assertEqual((found["radio"], found["restarts"]),
                         ((False, "1 of 30, newest 11 s old, 28 of another run"), (False, "none for 0 min")))

    def test_what_the_payload_itself_does_cuts_no_run(self):
        """A GPS that reports nothing leaves the time in two beacons 29 s old. And the logger is busy for 25 s, so ten beacons come late."""
        self.logs(lambda k, fields: {"time": int(T - 4 - 10 * k) - 29} if k in (1, 2) else {})
        self.assertEqual((self.bad(), self.read()["radio"]), ({"clock"}, (True, "30 of 30, newest 4 s old")))
        for late, radio in ((25, (True, "28 of 30, newest 4 s old")), (31, (False, "9 of 30, newest 4 s old, 18 of another run"))):
            self.also(*[(T - 4 - 10 * k + late, sample(500 - k, T - 4 - 10 * k + late)) for k in range(10)], lost=range(10))
            self.assertEqual(self.read(T + late)["radio"], radio)

    def test_what_fits_a_run(self):
        """10 s for each count more, at most 10 s less or 30 s more. A GPS time as far behind the clock, 40 s more or less. And more
        than half of the run's newest five have to say so."""
        def one(at, count, ahead=1.0):
            return at, Beacon(counter=count), ahead, at
        run = [one(T - 50, 2), one(T, 7)]
        for steps, late, fit in ((1, 0, True), (1, -10, True), (1, -10.5, False), (1, 30, True), (1, 30.5, False), (4, 30, True),
                                 (0, 0, False), (-1, 0, False)):
            self.assertEqual(countdown.fits(run, T + 10 * steps + late, Beacon(counter=7 + steps), 1.0), fit, (steps, late))
        for ahead, fit in ((41.0, True), (41.5, False), (-39.0, True), (-39.5, False), (None, True)):
            self.assertEqual(countdown.fits(run, T + 10, Beacon(counter=8), ahead), fit, ahead)
        self.assertEqual(countdown.fits([one(T - 50, 2, None), one(T, 7, None)], T + 10, Beacon(counter=8), 3600.0), True)
        # counts 0 to 4 came on time and the next ones 25 s late. Then one comes on time, which is too soon after each late one
        for late, fit in ((0, True), (1, True), (2, True), (3, False)):
            run = [one(T + 10 * c + 25 * (c > 4), c, None) for c in range(5 + late)]
            self.assertEqual(countdown.fits(run, T + 10 * len(run), Beacon(counter=len(run)), None), fit, late)
        # of a run of two or of four, half are not enough: its newer half came 25 s late, and the next is on time by the older half only
        for n in 2, 4:
            run = [one(T + 10 * c + 25 * (c >= n // 2), c, None) for c in range(n)]
            self.assertEqual(countdown.fits(run, T + 10 * n, Beacon(counter=n), None), False, n)
        # a run of five, a sixth beacon without a GPS time, and one that says it is an hour later: only the sixth has nothing against it
        run = [*[one(T + 10 * c, c) for c in range(5)], one(T + 50, 5, None)]
        self.assertEqual([countdown.fits(run[:n], T + 10 * n, Beacon(counter=n), 3601.0) for n in (5, 6)], [False, False])
        self.assertEqual((countdown.fits([], T, Beacon(), None), countdown.fits([one(T, 0)], T + 10, Beacon(counter=1), 1.0),
                          countdown.FIT), (False, True, 5))

    def test_a_strange_beacon_every_second(self):
        """Ten of them between two of the payload's. Its run still decides, and the two checks say that others are there."""
        self.also(*[(T - 299.5 + i, sample(40000 + 977 * i % 30011, T - 299.5 + i)) for i in range(300)])
        self.assertEqual(self.read()["radio"], (True, "30 of 30, newest 4 s old, 300 of another run"))
        self.assertEqual(self.bad(), {"restarts", "clock"})

    def test_a_flood_cannot_make_the_look_slow(self):
        """Twenty strange beacons a second: more than fit on the air. Each is tried against a few runs, not against all 6,000. Where
        the flood begins before the first of the payload's beacons that are looked at, its run is cut, as runs() says, and the radio
        check is no-go. Where it begins after that one, the payload's run is the longest from the start, and that one is always
        tried."""
        for start, cut in ((-309.98, {"radio"}), (-299.98, set())):
            self.also(*[(T + start + i / 20, sample(40000 + 977 * i % 30011, T + start + i / 20)) for i in range(int(-start * 20))])
            with mock.patch.object(countdown, "fits", wraps=countdown.fits) as tried:
                bad = self.bad()
            self.assertLess(tried.call_count, (countdown.TRIED + 1) * 6240)
            self.assertEqual(bad & {"radio", "restarts", "clock"}, {"restarts", "clock"} | cut, start)

    def test_twenty_beacons_fill_the_time_between_two_of_the_payloads(self):
        """TRIED goes by this. link_budget has the time on air, and the receiver listens at SF12 and 500 kHz (receiver.py)."""
        import link_budget
        import receiver
        on_air = link_budget.airtime(beacon.SIZE, 12, 500)
        self.assertEqual((receiver.SETTINGS[0x1D], receiver.SETTINGS[0x1E] >> 4), (0x92, 12))
        self.assertTrue(countdown.TRIED * on_air > 9.8 > (countdown.TRIED - 1) * on_air, on_air)


class Window(Case):
    # Worked out by hand for 5 m/s, 32 km and 4.5 m/s at 1,500 m, over ground at sea level. The fall takes the integral of the root of
    # the density divided by 4.5 times its root at 1,500 m, which has a closed form in each layer of the 1976 atmosphere: 231 s from 32
    # to 25 km, 264 s to 20 km, 840 s to 11 km, 2000 s to the ground. Early is 30.25 km at 5.427 m/s, late is 33.75 km at 4.573 m/s.
    HAND = {"early": (5574, 5759, 8863), "planned": (6400, 6631, 9735), "late": (7380, 7652, 10756)}

    def test_the_three_cases(self):
        for (name, hand), path in zip(self.HAND.items(), countdown.cases(5.0, 32000.0, 4.5, 0.0)):
            for a, b in zip(hand, (path[0][0], countdown.below_25_km(path), path[-1][0])):
                self.assertAlmostEqual(a, b, delta=10, msg=name)

    def test_the_proposal_lies_between_25_km_and_the_ground_in_all_three(self):
        falls = countdown.cases(5.0, 32000.0, 4.5, 0.0)
        self.assertEqual((countdown.propose(falls), countdown.misses(130 * 60, falls)), (130 * 60, ["", "", ""]))
        for start, bad in ((7652 - 15, 2), (8863 - 900 + 15, 0)):
            self.assertEqual([bool(why) for why in countdown.misses(start, falls)], [i == bad for i in range(3)])
        for ground in range(0, 1600, 100):          # where there is room, however little, it is found
            falls = countdown.cases(5.0, 32000.0, 4.5, float(ground))
            self.assertEqual(any(countdown.misses(countdown.propose(falls), falls)),
                             countdown.below_25_km(falls[2]) > falls[0][-1][0] - 900, ground)

    def test_the_proposal_fits_the_planned_case_when_no_window_fits_all_three(self):
        falls = countdown.cases(2.0, 26000.0, 7.0, 0.0)             # a slow climb: the late burst is much later than the early one is early
        self.assertEqual([bool(why) for why in countdown.misses(countdown.propose(falls), falls)], [True, False, True])

    def declare(self, *typed, ground=0.0):
        self.options.site_height = ground
        self.path.unlink(missing_ok=True)
        site = Site(self, "w", *typed)
        site.run()
        return site

    def test_declared(self):
        site = self.declare("5", "32000", "4.5", "y")
        plan, window = (next(e for e in site.entries() if e["kind"] == kind) for kind in ("plan", "window"))
        self.assertEqual({k: plan[k] for k in PLAN}, {**PLAN, "ground_m": 0.0})
        self.assertEqual((window["start_s"], window["end_s"]), (7800, 8700))
        self.assertAlmostEqual(window["from_m"], 10500, delta=60)
        self.assertAlmostEqual(window["to_m"], 4880, delta=60)
        self.assertEqual(site.entries()[-1]["value"], "T+130 min to T+145 min")
        self.assertRegex(site.text(), r"early +93 +96 +148\n +planned +107 +11[01] +162\n +late +123 +12[78] +179\n")       # HAND, min
        self.assertIn("Receiver off from T+130 min to T+145 min.", site.text())
        self.assertIn(f"In the planned fall that is from {window['from_m']} down to {window['to_m']} m.\nRECORD SEAL  ", site.text())
        self.assertIn("SEAL  " + flight_record.show(Record(self.path, 0).seal), site.text())
        self.assertNotIn("No window fits all three", site.text())
        self.assertEqual(countdown.plus(7337), "T+122 min 17 s")
        for ground, start in ((0.0, "130"), (1000.0, "125")):               # what docs/FLIGHT_BUDGET.md section 3 says of those flights
            text = self.declare("5", "32000", "4.5", "y", ground=ground).text()
            self.assertIn(f"Early and late are 0.7 of the scatter of 23 past flights: 0.61 m/s of climb\nand 2500 m of burst height "
                          "(FLIGHT_BUDGET section 3). It is no guarantee:\nwith the errors of those 23 flights 9 would have missed this "
                          f"window.\nReceiver off from T+{start} min", text)

    def test_refused(self):
        site = self.declare("5", "32000", "4.5", "110", "148", "")          # above 25 km at its start, on the ground before its end
        for why in ("it is still above 25 km at the start", "it has landed before the end"):
            self.assertEqual(site.text().count(f"REFUSED: in the planned case {why}."), 1)
        self.assertFalse([e for e in site.entries() if e["kind"] in ("plan", "window", "check")])
        for burst, bad in (("45250", False), ("45251", True)):              # the late burst is 1,750 m higher, the air model ends at 47 km
            self.assertEqual("REFUSED" in self.declare("5", burst, "4.5", "").text(), bad)
        for start in ("111", "147"):                                        # fits the planned case, so it is taken and the misses are named
            site = self.declare("5", "32000", "4.5", start)
            window = [e for e in site.entries() if e["kind"] == "window"][-1]
            self.assertEqual(window["start_s"], 60 * int(start))
            miss = "late case: it is still above 25 km at the start" if start == "111" else "early case: it has landed before the end"
            self.assertEqual(site.entries()[-1]["note"], miss)
            self.assertIn(f"(declared before the release)\n  {miss}\n", site.text())

    def test_no_window_fits_all_three(self):
        site = self.declare("5", "32000", "4.5", "y", ground=2000.0)
        self.assertIn("No window fits all three", site.text())
        window = next(e for e in site.entries() if e["kind"] == "window")
        self.assertAlmostEqual(window["start_s"], (6231 + 8880 - 900) / 2, delta=60)        # planned: at 25 km, and on the ground
        site = self.declare("5", "26000", "9.9", "y", ground=16000.0)       # 25 to 16 km in under 15 minutes: not even the planned case
        self.assertIn("REFUSED", site.text())

    def test_numbers_that_cannot_be(self):
        for typed, asked in ((("50", "1.9", "five", ""), "Planned climb"), (("5", "320", "320000", "3e4", ""), "Planned burst"),
                             (("5", "32000", "0", "10", "4,5", ""), "Planned landing")):    # below 2 m/s the timer ends before the burst
            site = self.declare(*typed)
            self.assertEqual(site.text().count("Not understood.\n" + asked), 3)
            self.assertFalse([e for e in site.entries() if e["kind"] in ("plan", "window")])


class Crash(Exception):
    pass


class Site:
    """A launch morning that never was: a payload on the ground, its logs, a clock that can be set, and one person who types."""

    def __init__(self, case, *script):
        self.case, self.gps, self.ran, self.sent = case, T, 0.0, 0
        self.off = 0.0006                   # s: an entry is rounded to 0.001 s, so its time can lie a little after now
        self.script, self.said, self.mail = list(script), [], []
        for path, header in ((case.options.radio, countdown.RADIO_LOG), (case.options.inbox, countdown.INBOX_LOG)):
            path.write_text(header + "\n")

    def clock(self):
        return self.gps + self.off

    def wait(self, seconds):
        """A beacon every 10 s, every 30th also by satellite, where it takes 40 s. The payload was switched on 10 minutes ago."""
        for _ in range(seconds):
            self.gps, self.ran = self.gps + 1, self.ran + 1
            if self.gps % 10 == 0:
                raw = sample(60 + self.sent, self.gps)
                with open(self.case.options.radio, "a") as f:
                    f.write(radio_line(self.clock(), raw))
                if self.sent % 30 == 0:
                    self.mail.append((self.gps + 40, raw))
                self.sent += 1
            if self.mail and self.mail[0][0] <= self.gps:
                with open(self.case.options.inbox, "a") as f:
                    f.write(inbox_line(*self.mail.pop(0)))

    def read(self):
        """The next line of the script after a second. A number waits that many seconds, a function changes something."""
        if self.case.path.exists():         # each entry is on the disk before the next question
            self.case.assertEqual(len(self.entries()), len(self.record.entries))
        step = self.script.pop(0) if self.script else "q"
        if isinstance(step, tuple):         # typed before anybody could have read the question
            self.ran += 0.1
            return step[0]
        self.wait(step if isinstance(step, int) else 1)
        if callable(step):
            step()
        return step if isinstance(step, str) else None

    def run(self, *script):
        """Start the program, or start it again on the same record."""
        self.script += script
        self.record = Record(self.case.path, self.clock())
        Countdown(self.record, self.case.options, self.read, lambda text: self.said.append((self.clock(), text)),
                  self.clock, lambda: self.ran).run()
        self.case.assertLess(max(map(len, self.text().splitlines()), default=0), 80)        # a small window breaks no line

    def entries(self):
        return [e for e, _, _ in read(self.case.path.read_bytes())]

    def text(self):
        return "\n".join(text for _, text in self.said)

    def polls(self):
        return [(e["name"], e["state"], e["open"]) for e in self.entries() if e["kind"] == "poll"]


def hhmm(t):
    return time.strftime("%H:%M", time.localtime(t))


# What is typed for every open question before the fill, in the order of the table
FILL = [hhmm(T + 1800), "T3 T6", "the cold box was not cold enough", "heard at 8 km only", "y", "y", "y", "y", "y", "1", "120", "150.5",
        "y", "y", "y", "y", "5.0", "32000", "4.5", "y", "y", "430", "y", "125", "y", "y", "y", "4", "6"]
# From the start to a release poll that is go: neck lift, pin, camera, clear, and a new T-0, because the balloon is ready early
READY = [600, "", *FILL, "f", "", "y", "y", "y", "y", "1", hhmm(T + 840), "4", "y", "r"]
BAYS, MINUTES, LIFT, PIN, WIND, GUSTS, RADIO = (str([item.name for item in ITEMS].index(name) + 1) for name in (
    "bays", "timer", "neck lift", "pin", "wind", "gusts", "radio"))
TIMER = ["14", "5", "32000", "4.5", "y", MINUTES, "125", PIN, "y"]          # the window, the minutes of the timer, and its pin is pulled


def crash():
    raise Crash


class Talk(Case):
    def test_what_the_person_sees(self):
        site = Site(self)

        def saw(*words):
            def look():
                text = site.text()
                site.said.clear()
                for some in words:
                    self.assertIn(some, text)
            return look

        def no_go_last():
            rows = re.findall(r"^[ \d]\d (GO|NO-GO) ", site.text(), re.M)
            self.assertEqual((len(rows), rows), (len(ITEMS), sorted(rows)))
        t0 = time.strftime("%a %d %b %H:%M", time.localtime(T + 1800))
        site.script = [
            saw("may be published", "\n 1 NO-GO  T-0: not answered\n 2 NO-GO  ", "\n29 NO-GO  radio: 0 of 30 (at least 27)\n",
                "[T-0: not answered]\nEnter ="),
            "1", saw("Planned release, local time (hh:mm)?"), hhmm(T + 1800), saw(f"GO     T-0: {t0} (T-30 min)\n[T-0: {t0} (T-30 min)]\n"),
            RADIO, saw("NO-GO  radio: 0 of 30 (at least 27)\nThis is measured, not asked."),
            BAYS, "12000", "1200", saw("grams (like 430)?\nNot understood.\nWhat do", "NO-GO  bays: 1200 (at most 450 g on flight 1"),
            "8", "1", saw("GO     helpers: 1 (at least 1)"), WIND, "6", saw("NO-GO  wind: 6 (at most 5 mph with 1 helper)"),
            "8", "2", WIND, "11.5", saw("NO-GO  wind: 11.5 (at most 10 mph with 2 helpers)"),
            WIND, "6", saw("GO     wind: 6 (at most 10 mph with 2 helpers)"),
            "4", ("y",), saw("within 30 min of their time? (y/n)\nTyped too fast"), "maybe", saw("Not understood.\nNotice and NOTAM"),
            "n", saw("NO-GO  notam: no\n"), "f", saw("FILL POLL: NO-GO. Do not fill.\nNO-GO  tests: not answered\nNO-GO  rules: not"),
            "override", saw(countdown.HELP), "0", saw(countdown.HELP), str(len(ITEMS) + 1), saw(countdown.HELP), "n", "the wind turns", 400,
            "l", no_go_last, saw("\n25 NO-GO  wind: the answer is too old, 7 min\n"),
            "r", lambda: self.assertNotIn("Type  released", site.text()), saw("RELEASE POLL: NO-GO. Do not release.\nNO-GO  T-0", "SEAL  "),
            "h", saw("HOLD. Why?"), "", saw(f"[T-0: {t0} (HOLD, a new T-0 ends it)]\nEnter ="),
            "released", 5, saw("The poll was NO-GO:\nNO-GO  T-0: ", "SEAL  ", "T+0 min  Receiver ON: no window was declared"),
            "r", saw("After the release: n = note")]
        site.run()
        self.assertEqual([e["text"] for e in site.entries() if e["kind"] == "note"],
                         ["started, battery at least 6 V, site at 1000 m", "the wind turns"])

    def test_enter_at_any_question_means_later(self):
        for item in TYPED:
            self.path.unlink(missing_ok=True)
            site = Site(self, str(ITEMS.index(item) + 1), "", "n", "")
            site.run()
            self.assertEqual([e["kind"] for e in site.entries()], ["note"], item.name)       # the first note only: started

    def test_a_hold_is_in_the_record_before_its_reason_and_ends_the_go(self):
        for script in (["h", "b"], ["h", ""], ["h", "gusts"], ["h", "q"], ["h", crash], ["h", "released"], [WIND, "HOLD"], [WIND, "h"]):
            self.path.unlink(missing_ok=True)
            site = Site(self, *READY, *script)
            with contextlib.suppress(Crash):
                site.run()
            self.assertEqual(site.polls()[1], ("release", "go", []))
            site.run(5, "r")                                                # started again
            self.assertEqual(site.polls()[-1], ("release", "no-go", ["T-0"]), script)
            reasons = [e["reason"] for e in site.entries() if e["kind"] == "hold"]
            self.assertEqual(reasons, ["not given", "gusts"] if "gusts" in script else ["not given"])
            self.assertEqual("THE GO IS OVER. Do not release.\nNO-GO  T-0: " in site.text(), "released" not in script)

    def test_a_whole_countdown(self):
        site = Site(self, 600, "", *FILL, "f", "h", "a truck on the lane", "r", "1", hhmm(T + 2100), "", "y", "b", 1200,
                    "", "y", "y", "y", "6", "7", "y", "y", "r", 60, WIND, "3", "r", crash)
        with self.assertRaises(Crash):
            site.run()
        polls = site.polls()
        self.assertEqual(polls[:2], [("fill", "go", []), ("release", "no-go", ["T-0", "neck lift", "pin", "camera", "clear"])])
        self.assertEqual([e["reason"] for e in site.entries() if e["kind"] == "hold"], ["not given", "a truck on the lane"])
        self.assertEqual(site.text().count("NOTAM filed"), 2)                                       # the new T-0 asks for it again
        self.assertNotIn("CLOCK", site.text())
        for words in ("All go. Type f for the fill poll.", "Still open for the release:\nNO-GO  wind: 6 (at most 5 mph with 1 helper)"):
            self.assertIn(words, site.text())
        self.assertEqual(polls[2:], [("release", "no-go", ["wind"]), ("release", "go", [])])        # 6 mph with one helper, then 3
        entries, asked = site.entries(), len(site.said)

        site.run("", "r", "released", 59)                                                           # again, with the same name
        self.assertEqual(site.entries()[: len(entries)], entries)
        later = [text for _, text in site.said[asked:]]
        self.assertIn("All go. Type r for the release poll.", later)
        self.assertIn("Type  released  now, and press Enter at the moment the balloon is let go.", later)
        self.assertRegex(later[-3], r"^RELEASED [\d:]{8}\. T\+ counts from here\. Tell air traffic control the time now\.\n"
                                    r"The poll was GO\.$")
        self.assertFalse([i.name for i in TYPED if any(i.question in text for text in later)])      # nothing is asked again
        self.assertEqual(site.polls()[4:], [("release", "go", []), ("release", "go", [])])
        lines = read(self.path.read_bytes())
        n, = (n for n, (e, _, _) in enumerate(lines) if e["kind"] == "release")
        release = lines[n][0]
        self.assertEqual(re.findall("SEAL  (.*)", "\n".join(later)),                                 # the one to send is of the line before
                         [flight_record.show(lines[n - 1][1]), flight_record.show(lines[-1][1])])     # the release, then one with its time
        tests = next(e for e in site.entries() if e.get("item") == "tests")
        self.assertEqual((tests["value"], tests["note"]), ("T3 T6", "T3: the cold box was not cold enough; T6: heard at 8 km only"))

        window = next(e for e in site.entries() if e["kind"] == "window")
        pin = next(e for e in site.entries() if e.get("item") == "pin")
        due = pin["time"] + 125 * 60 - release["time"]
        site.run(*[10] * 900)                                                                       # until T+151 min, started once more
        for order, at in (("timer is due", due), ("STOP THE RECEIVER", window["start_s"]), ("START THE RECEIVER", window["end_s"])):
            when, text = next(said for said in site.said if order in said[1])
            self.assertAlmostEqual(when - release["time"], at, delta=12, msg=order)
            self.assertTrue(text.endswith("\a"))                                                    # a bell, for one who does not look
        when = next(when for when, text in site.said if text.startswith("T+60 min"))
        self.assertAlmostEqual(when - release["time"], 3600, delta=12)
        self.assertEqual((site.text().count("T+5 min  Receiver ON until T+125 min"), site.text().count("\a")), (1, 3))
        self.assertIn(f"Timer cuts at T+{due / 60:.0f} min.", site.text())
        self.assertIn("STOP THE RECEIVER until T+140 min, but only if it has fallen\nbelow 25 km and satellite messages arrive. "
                      "If not, leave it on.\n", site.text())
        site.said.clear()
        site.run(10)                                                                                # and once more
        self.assertIn("START THE RECEIVER once it was off for 15 full minutes: less does\nnot count. Then it stays on to the end.\n",
                      site.text())

    def test_released_without_a_go_and_a_window_that_comes_too_late(self):
        site = Site(self, "3", "released", "w", "5", "32000", "4.5", "y", 60)                       # typed at a question
        site.run()
        kinds = [e["kind"] for e in site.entries() if e["kind"] in ("poll", "release", "window")]
        self.assertEqual(kinds, ["release", "poll", "window"])
        self.assertEqual((site.entries()[-1]["item"], site.entries()[-1]["state"]), ("window", "no-go"))
        self.assertEqual(site.polls()[0][:2], ("release", "no-go"))
        self.assertIn("no window was declared", site.text())
        self.assertIn("the one from before the release still counts", site.text())
        self.assertNotIn("STOP THE RECEIVER", site.text())
        site.script = [10] * 830                    # to T+138 min, inside the window that came too late
        site.run()
        self.assertNotIn("STOP THE RECEIVER", site.text())

    def test_a_second_released_says_that_the_first_was_too_early(self):
        site = Site(self, *READY, "released", *[10] * 9, "w", "5", "32000", "4.5", "130", "released", "n", "released", "",
                    "released", 8, "y", *[10] * 9)
        site.run()
        first, second = (e["time"] for e in site.entries() if e["kind"] == "release")
        self.assertAlmostEqual(second - first, 90 + 10, delta=0.01)         # the time of the word, not that of the yes
        self.assertEqual(re.findall(r"T\+(\d+) min  Receiver ON until T\+125 min", site.text()), ["0", "1", "0", "1"])     # the first one

    def test_a_timer_that_runs_is_reset_before_another_answer_counts(self):
        for typed, answers, runs in (((), 1, True), ((PIN, "n"), 1, True), ((PIN, ""), 1, True), ((PIN, "y", "y"), 2, True),
                                     ((PIN, "y", "n"), 2, False)):
            self.path.unlink(missing_ok=True)
            site = Site(self, *TIMER)
            site.run()
            site.off = -120                                                 # a restart and a clock that is set back do not stop it
            site.run(*typed, "released", 60)
            self.assertEqual(sum(e.get("item") == "pin" for e in site.entries()), answers)
            self.assertEqual("Timer cuts at T+12" in site.text(), runs, typed)

    def test_a_timer_that_is_about_to_cut_on_the_ground(self):
        site = Site(self, *TIMER, *[10] * 770)
        site.run()
        pin = next(e["time"] for e in site.entries() if e.get("item") == "pin")
        warned = [(when - pin, text) for when, text in site.said if "still on the ground" in text]
        self.assertEqual([text for _, text in warned],
                         [f"THE TIMER CUTS IN {n} MIN, still on the ground. Pin in, and switch it off.\a" for n in range(9, -1, -1)])
        self.assertAlmostEqual(warned[0][0], 115 * 60, delta=12)

    def test_started_again_with_another_site_height(self):
        site = Site(self, *READY)
        site.run()
        self.options.site_height = 1020.0                                   # which the GPS height still fits
        site.run("r")
        self.assertEqual(site.polls()[-2:], [("release", "go", []), ("release", "no-go", ["window", "timer", "pin"])])

    def test_answers_typed_under_a_fast_clock(self):
        site = Site(self)
        site.off = 900
        site.run(600, "", hhmm(T + 1800), *FILL[1:], WIND, "4")
        site.off = 0                                                        # set right while the program was not running
        site.wait(910)
        site.run("f")
        wind = [e["time"] for e in site.entries() if e.get("item") == "wind"][-1]
        self.assertTrue(0 < site.clock() - wind < 60)                       # it looks new, and is a quarter of an hour old
        self.assertTrue({i.name for i in TYPED if "fill" in i.polls} <= set(site.polls()[-1][2]))
        self.assertIn("THE CLOCK IS FAST. Set it first: no answer from before that counts.\nNO-GO  wind: not answered", site.text())

    def test_the_release_is_written_even_when_a_check_breaks(self):
        with mock.patch("countdown.live", side_effect=[countdown.live(self.options, T), ZeroDivisionError]):
            with self.assertRaises(ZeroDivisionError):
                Site(self, "released").run()
        self.assertEqual(read(self.path.read_bytes())[-1][0]["kind"], "release")

    def test_the_fill_go_ends_and_a_no_go_does_not(self):
        site = Site(self, 600, "", *FILL, "f", *[10] * 40)
        site.run()
        self.assertEqual(site.polls(), [("fill", "go", [])])
        self.assertEqual(site.text().count("THE FILL GO IS OVER. If no gas flows yet, do not start it.\nNO-GO  sky: the answer is "), 1)
        site.run("r", 5)
        site.run(5)                                                         # nor after a restart
        self.assertEqual((site.polls()[-1][1], site.text().count("GO IS OVER")), ("no-go", 1))

    def test_a_go_does_not_outlive_its_answers(self):
        site = Site(self, *READY, 200)
        site.run()
        self.assertEqual(site.polls()[-1], ("release", "go", []))
        self.assertNotIn("THE GO IS OVER", site.text())
        self.assertIn("SEAL  " + flight_record.show(Record(self.path, 0).seal), site.text())        # the poll is the newest line
        site.run(200)                                                       # started again, it still knows of the go
        self.assertEqual(site.text().count("THE GO IS OVER"), 1)
        self.assertEqual(len(site.polls()), 2)
        for script, why in (([10] * 40, "NO-GO  wind: the answer is too old, 5 min"), (("h", "", 5), "(HOLD, a new T-0 ends it)")):
            self.path.unlink()
            site = Site(self, *READY, *script)
            site.run()
            self.assertEqual(site.text().count("THE GO IS OVER"), 1)
            self.assertIn(why, site.text().split("THE GO IS OVER")[1])

    def test_nothing_but_a_yes_is_a_yes(self):
        for item in TYPED:
            if item.answer == "yes":
                wrong = ("1", "ok", "go", "yy", "yes!", "?", "none")
                site = Site(self, str(ITEMS.index(item) + 1), *wrong, "b")
                site.run()
                self.assertEqual((site.text().count(item.question), site.text().count("Not understood.")), (len(wrong) + 1, len(wrong)))
                self.assertFalse([e for e in site.entries() if e["kind"] == "check"], item.name)
        site = Site(self, "3", "Y", "4", "n", "5", ("y",), "", "go", "override")           # ("y",) comes 0.1 s after the question
        site.run()
        self.assertEqual([(e["item"], e["state"]) for e in site.entries() if e["kind"] == "check"], [("rules", "go"), ("notam", "no-go")])

    def test_an_open_test_needs_its_risk_in_words(self):
        for typed, state, value, note in ((("none",), "go", "none", ""),
                                          (("t10, 2", "", "too wet to drive"), "no-go", "T2 T10", "T2: not waived; T10: too wet to drive"),
                                          (("T11", "T3 and T4", "T3", "y", "it was too warm"), "go", "T3", "T3: it was too warm")):
            site = Site(self, "2", *typed)
            site.run()
            entry = [e for e in site.entries() if e["kind"] == "check"][-1]
            self.assertEqual((entry["state"], entry["value"], entry["note"]), (state, value, note))

    def test_items_in_any_order_say_what_has_to_come_first(self):
        site = Site(self, GUSTS, "5", WIND, "3", "9", "120", "4", "y", MINUTES, "120", PIN, "y", LIFT, "y")
        site.run()
        self.assertEqual([(e["item"], e["state"], e["limit"].split()[-1]) for e in site.entries() if e["kind"] == "check"],
                         [("gusts", "no-go", "flight"), ("wind", "no-go", "flight"), ("drift", "no-go", "first"),
                          ("notam", "no-go", "first"), ("timer", "no-go", "first"), ("pin", "no-go", "first"),
                          ("neck lift", "no-go", "go")])                                                    # after a fill poll that was go
        self.path.unlink()
        site = Site(self, "8", "2", GUSTS, "5", WIND, "3", GUSTS, "5")
        site.run()
        self.assertEqual([e["state"] for e in site.entries() if e.get("item") == "gusts"], ["no-go", "go"])     # steady wind first

    def test_a_helper_who_leaves_makes_the_wind_no_go_at_once(self):
        site = Site(self, "8", "2", WIND, "8", GUSTS, "9", "8", "1", "f", "8", "2", "f")
        site.run()
        self.assertTrue({"wind", "gusts"} <= set(site.polls()[0][2]))
        self.assertFalse({"wind", "gusts"} & set(site.polls()[1][2]))

    def test_t0_is_the_next_time_the_clock_shows_it(self):
        for now in (T, T + 43200):                                          # in every time zone midnight comes soon after one of them
            for ahead in (60, 3600, 86340):
                self.path.unlink(missing_ok=True)
                site = Site(self, "1", hhmm(now + ahead))
                site.off = now - T
                site.run()
                self.assertEqual(next(e["at"] for e in site.entries() if e["kind"] == "t0"), now + ahead)

    def test_a_clock_that_is_set(self):
        for wait, step, still_good in ((1, 0.5, True), (1, -0.5, True), (1, -1.5, True), (1, -9.5, True), (1, -10.5, False),
                                       (1, -120, False), (1, -3600, False), (1, 3600, False), (1, 400, False),
                                       (100, -60, False)):              # the last passes no entry on its way
            self.path.unlink(missing_ok=True)
            site = Site(self)
            site.script = [*READY, wait, lambda: setattr(site, "off", step), 5, "r"]
            site.run()
            self.assertEqual(site.polls()[-2], ("release", "go", []))
            name, state, left = site.polls()[-1]
            self.assertEqual(state, "go" if still_good else "no-go", step)
            self.assertEqual(sum("jumped" in e.get("text", "") for e in site.entries()), int(abs(step) > 1))
            self.assertEqual(" s.\nAfter a step back of more than 10 s every answer is asked again." in site.text(), abs(step) > 1)
            if step < -10:                                              # the age of an answer is not known any more, so none is left
                self.assertTrue({i.name for i in TYPED} <= set(left), step)
            elif step > 1:                                              # they are older than they should be, so the short ones are gone
                self.assertTrue({"wind", "gusts"} <= set(left), step)
        site.off = -7200                                                # set back while the program was not running
        site.run("r")
        self.assertTrue({i.name for i in TYPED} <= set(site.polls()[-1][2]))
        site.said.clear()
        site.run("released", 5, lambda: setattr(site, "off", 0), 5)
        self.assertIn("If somebody set it, T+ and the receiver times are now off by as much.", site.text())

    def program(self, *arguments, typed=b"", meanwhile=None):
        """The real program. Its keyboard stays open, as a real one does, and if it hangs it is stopped after 20 s."""
        with subprocess.Popen([sys.executable, countdown.__file__, *arguments], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT) as p:
            late = threading.Timer(20, p.kill)
            late.start()
            if meanwhile:
                next(line for line in p.stdout if b"? = help" in line)      # now it waits for a command
                meanwhile(p)
            p.stdin.write(typed)
            p.stdin.flush()
            out = p.stdout.read()
            late.cancel()
            return p.wait(), out.decode()

    def test_the_keyboard_and_the_command_line(self):
        name, key = str(self.folder / "real"), self.folder / "a.key"
        key.write_text(seal.line(bytes(range(16))))
        logs = ("--radio", str(self.options.radio), "--inbox", str(self.options.inbox), "--site-height", "1000", "--battery-min", "6")
        self.assertEqual(self.program(name, *logs)[0], 2)                                   # no countdown without a key
        logs += "--key", str(key)
        code, out = self.program(name, *logs, typed=b"\xff\xc3\nf\nq\n")                  # first, what is left of a half deleted character
        self.assertEqual((code, "FILL POLL: NO-GO" in out, "may be published" in out, "carries on with it" in out), (0, True, True, True))
        self.program(name, *logs, meanwhile=subprocess.Popen.kill)                          # a crash, after which it starts again

        def meanwhile(first):
            code, out = self.program(name + ".jsonl", *logs)                                # a second one on the same record
            self.assertEqual((code, "Another countdown runs on" in out, "Traceback" in out), (1, True, False))
            Record(name + ".jsonl", T).add(T, "note", text="caf\u00e9")                      # and somebody who writes to it all the same
        code, out = self.program(name, *logs, typed=b"released\nq\n", meanwhile=meanwhile)
        self.assertEqual((code, "RELEASED" in out), (0, True))
        subprocess.run([sys.executable, countdown.__file__, name, *logs], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       timeout=20, check=True)                                              # a keyboard that is closed ends it
        self.assertEqual(self.program(name)[0], 2)                                          # nothing has a default
        mark = flight_record.show(Record(name + ".jsonl", T).seal)
        with mock.patch.dict(os.environ, PYTHONIOENCODING="ascii"):
            code, out = self.program("--check", name + ".jsonl", *mark.split())             # typed as it is shown, in eight groups
        self.assertEqual(code, 0)
        for words in ("fill poll: NO-GO", "note: caf\\xe9", "RELEASE", "CHAIN: holds", "RECORD SEAL: its 32 digits match line"):
            self.assertIn(words, out)
        code, out = self.program("--check", name)                                           # which is no file
        self.assertEqual((code, "No such file" in out, "Traceback" in out), (1, True, False))
        paper = self.program("--paper")[1]
        for item in ITEMS:
            self.assertIn(item.question, paper)
            self.assertIn(item.go, paper)
        self.assertLessEqual(max(map(len, paper.splitlines())), 90)
        for words in ("Nobody can overrule a NO-GO", "[ ]  1 Planned release", "plan 6.4; good for 12 h", "plan 4.3; good for 5 min",
                      "plan 3.1; measured by the program"):
            self.assertIn(words, paper)
        fill, release = ({i.name for i in ITEMS if i.question in part} for part in paper.split("BEFORE THE RELEASE"))
        self.assertEqual(fill, {i.name for i in ITEMS if "fill" in i.polls})
        self.assertEqual(release, {i.name for i in ITEMS if i.keep <= 300 or "fill" not in i.polls})        # also wind, gusts, live checks


class Key(Case):
    """The live checks with the key of the flight: a beacon counts if it carries the seal of that key, and else not at all."""
    KEY = bytes(range(16))
    also, read, program = Strangers.also, Strangers.read, Talk.program

    def setUp(self):
        super().setUp()
        self.options.key = self.KEY

    def logs(self, *args, **more):
        """What the payload sends has its seal."""
        with mock.patch.object(beacon, "encode", lambda b: seal.close(self.KEY, b)):
            return super().logs(*args, **more)

    def test_all_is_as_without_seals_and_key(self):
        sealed, self.options.key = self.read(), None
        Case.logs(self)
        self.assertEqual((sealed, self.bad()), (self.read(), set()))

    def test_a_stranger_decides_nothing(self):
        """The beacons that nothing told from ours before, or that made a check no-go: an odd one, the next count with a weak battery,
        one with a seal of another key, one of ours a second time, and one in each second. Only the radio check speaks of them."""
        clean, rows = self.read(), self.logs()
        odd = sample(3, T - 125, battery_mv=5000, fpga_seq=1)
        for more in ([(T - 2, odd)], [(T - 2, sample(501, T - 2, battery_mv=5000))], [(T - 2, rows[12][1])],
                     [(T - 2, seal.close(bytes(16), beacon.decode(odd)[0][0]))],
                     [(T - s - 0.5, sample(500 - s // 10, T - s - 0.5, alt_cm=300_000)) for s in range(300)]):
            self.also(*more)
            found = self.read()
            self.assertEqual(found["radio"], (True, f"30 of 30, newest 4 s old, {len(more)} not ours by the seal"))
            self.assertEqual({**found, "radio": 0}, {**clean, "radio": 0})
        self.also((T - 311, odd))                                       # the value speaks of the last five minutes
        self.assertEqual(self.read(), clean)
        self.also((T - 150, bytes(45)))                                 # a damaged log: bytes that are no beacon
        self.assertEqual(self.read(), {**clean, "radio": (True, "30 of 30, newest 4 s old, 1 not ours by the seal")})

    def test_a_missed_count_that_somebody_else_sends(self):
        """Without the key this made the check go: see Strangers."""
        self.also((T - 22, sample(498, T - 22, outside_cc=1400)), lost=(1, 2, 3, 29))
        self.assertEqual((self.read()["radio"], self.bad()), ((False, "26 of 30, newest 4 s old, 1 not ours by the seal"), {"radio"}))

    def test_a_message_that_somebody_else_mails(self):
        """The satellite check goes by the bytes that the radio heard. A beacon that a stranger sends by radio and mails is none."""
        rows, odd = self.logs(), sample(480, T - 200, alt_cm=300_000)
        self.also((T - 199, odd))
        self.options.inbox.write_text(countdown.INBOX_LOG + "\n" + inbox_line(T - 160, odd))
        self.assertEqual((self.bad(), self.read()["satellite"]), ({"satellite"}, (False, "none")))
        self.options.inbox.write_text(countdown.INBOX_LOG + "\n" + inbox_line(T - 160, rows[20][1]))
        self.assertEqual(self.bad(), set())

    def test_a_payload_that_does_not_seal_must_not_fly(self):
        """Its card has the key of another flight, or none. No beacon counts, every live check is no-go, and the radio check says why."""
        self.options.key = bytes(16)
        self.assertEqual((self.bad(), self.read()["radio"]), (LIVE, (False, "0 of 30, 31 not ours by the seal")))
        self.options.key = self.KEY
        Case.logs(self)
        self.assertEqual((self.bad(), self.read()["radio"]), (LIVE, (False, "0 of 30, 31 not ours by the seal")))

    def test_the_key_is_in_nothing_that_the_program_writes(self):
        """Started with --key FILE, as on the day. Neither the flight record nor the screen has any eight digits of the key."""
        path, name = self.folder / "a.key", str(self.folder / "real")
        logs = ("--radio", str(self.options.radio), "--inbox", str(self.options.inbox), "--site-height", "1000", "--battery-min", "6")
        path.write_text(seal.line(self.KEY))
        code, out = self.program(name, *logs, "--key", str(path), typed=b"f\nq\n")
        record = pathlib.Path(name + ".jsonl").read_text()
        self.assertEqual((code, "FILL POLL: NO-GO" in out, '"name": "fill"' in record), (0, True, True))
        for text in (out, record):
            for i in range(25):
                self.assertNotIn(self.KEY.hex()[i : i + 8], text.lower())
        code, out = self.program(name, *logs, "--key", str(self.folder / "none.key"))
        self.assertEqual((code, "none.key" in out, "Traceback" in out), (1, True, False))


class Chain(Case):
    def setUp(self):
        super().setUp()
        self.record = Record(self.path, T)
        self.record.add(T + 0.12345, "hold", reason="gusts, \u00e9")
        self.record.add(T + 1, "t0", at=T + 3600)
        self.record.add(T + 2, "plan", **PLAN)
        self.record.add(T + 3, "window", start_s=7830, end_s=8730, from_m=10500, to_m=4880)
        self.record.add(T + 4, "check", item="wind", state="go", value=3.0, limit="at most 5 mph", note="")
        self.record.add(T + 5, "check", item="tests", state="go", value="T3", limit="none", note="T3: too warm")
        self.record.add(T + 6, "poll", name="fill", state="go", open=[])
        self.record.add(T + 7, "poll", name="release", state="no-go", open=["wind", "pin"])
        self.record.add(T + 8, "release")
        self.data = self.path.read_bytes()
        self.seals = [hashlib.sha256(line).hexdigest() for line in self.data.splitlines()]

    def check(self, data, seal=""):
        self.path.write_bytes(data)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check(self.path, seal)
        return code, out.getvalue()

    def test_format(self):
        lines = self.data.split(b"\n")
        self.assertEqual(lines[0], b'{"time": 1800000000.123, "kind": "hold", "reason": "gusts, \\u00e9", "prev": "' + b"0" * 64 + b'"}')
        for line, following in zip(lines, lines[1:-1]):
            self.assertEqual(json.loads(following)["prev"], hashlib.sha256(line).hexdigest())
        self.assertEqual((lines[-1], self.record.seal), (b"", self.seals[-1]))
        self.assertEqual(Record(self.path, T).entries, self.record.entries)
        self.assertEqual(flight_record.show("0123456789abcdef" * 4), "0123 4567 89ab cdef 0123 4567 89ab cdef")

    def test_whole_and_in_plain_words(self):
        words = f"""Times are UTC.
   1 2027-01-15 08:00:00 HOLD: gusts, \u00e9
   2 2027-01-15 08:00:01 planned release 2027-01-15 09:00:00
   3 2027-01-15 08:00:02 planned flight: climb 5.0 m/s, burst 32000.0 m, landing 4.5 m/s, ground 1000.0 m
   4 2027-01-15 08:00:03 radio station off on purpose from 130.5 to 145.5 min after release, in the fall from 10500 to 4880 m
   5 2027-01-15 08:00:04 wind: GO, 3.0 (at most 5 mph)
   6 2027-01-15 08:00:05 tests: GO, T3 (none) T3: too warm
   7 2027-01-15 08:00:06 fill poll: GO
   8 2027-01-15 08:00:07 release poll: NO-GO. Not go: wind, pin
   9 2027-01-15 08:00:08 RELEASE: the balloon was let go. T+ counts from here
CHAIN: holds, 9 lines. Newest record seal: {flight_record.show(self.seals[-1])}
"""
        why = """The chain shows damage, and an edit by someone who does not rebuild it, but
anybody can rebuild it, and it shows neither a change in the newest line nor
lines that are cut off at the end. Only a seal that left this computer before
the release proves that nothing was changed later.
"""
        self.assertEqual(self.check(self.data), (0, words + why))
        for n, mark in enumerate(self.seals, 1):
            shown = flight_record.show(mark)
            for given, digits in ((mark, 64), (shown, 32), (shown.upper().replace(" ", "-"), 32)):
                self.assertEqual(self.check(self.data, given), (0, words + f"RECORD SEAL: its {digits} digits match line {n}.\n" + why))
        none = "that is no seal. One has 32 digits, 0-9 and a-f."
        for given, answer in (("0" * 64, "belongs to no line of this record."), (self.seals[-1][:31], none), ("O" * 32, none)):
            self.assertEqual(self.check(self.data, given), (1, words + f"RECORD SEAL: {answer}\n" + why))

    def test_one_changed_byte(self):
        last = self.data.rstrip(b"\n").rfind(b"\n") + 1
        for i in range(len(self.data)):
            for flip in (1, 0x10):
                bad = bytearray(self.data)
                bad[i] ^= flip
                self.assertEqual(self.check(bytes(bad), self.record.seal)[0], 1, i)     # with the seal every change shows
                if i < last:
                    self.assertEqual(self.check(bytes(bad))[0], 1, i)                   # without it, all but one in the newest line

    def test_where_it_is_broken(self):
        data = self.data.replace(b'"at": 1800003600.0', b'"at": 1800003601.0')          # line 2, so line 3 does not follow
        for given, words in ((0, "its 64 digits match line 1.\n"), (1, "belongs to no line"),
                             (2, "line 3. But the chain is broken before it.\n"), (8, "line 9. But the chain is broken before it.\n")):
            code, out = self.check(data, self.seals[given])
            self.assertEqual((code, out.count("BROKEN: line 3 does not follow"), "CHAIN: broken at line 3." in out), (1, 1, True))
            self.assertIn(words, out)
        for data in (b"", b"\n", b"\xff\n", b"[]\n", b"{}\n"):
            code, out = self.check(data)
            self.assertEqual((code, "   1 cannot be read" in out, "CHAIN: broken at line 1." in out), (1, True, True))

    def test_a_line_that_json_gives_up_on(self):
        """Brackets, one inside the other, are no mistake of the usual kind for json. 100,000 of them stop the json of Python 3.11.
        That of Python 3.15 calls them a usual mistake, and three million stop it. Each is one more line that cannot be read."""
        for brackets in (100_000, 3_000_000):
            deep = self.data + b"[" * brackets + b"\n"
            code, out = self.check(deep)
            self.assertEqual((code, "  10 cannot be read" in out, "CHAIN: broken at line 10." in out), (1, True, True), brackets)
            self.assertEqual(read(deep)[-1][::2], (None, "cannot be read"), brackets)
            with self.assertRaisesRegex(SystemExit, "line 10 cannot be read"):
                Record(self.path, T)

    def test_a_line_that_json_reads_with_lists_inside_lists(self):
        """100,000 lists inside each other are a value that the json of Python 3.15 reads. A security review put one where a time, a
        kind or a reason belongs, and the scorer and the live screen stopped when they printed or compared it. Nothing here writes
        such a value, so the line cannot be read. A list of words, as a poll writes it, can."""
        deep = b"[" * 100_000 + b"]" * 100_000
        for line in (b'{"time": ' + deep + b', "kind": "release", "prev": "' + self.seals[-1].encode() + b'"}',
                     b'{"time": 1800000900.0, "kind": ' + deep + b', "prev": "' + self.seals[-1].encode() + b'"}',
                     b'{"time": 1800000900.0, "kind": "hold", "reason": {"a": 1}, "prev": "' + self.seals[-1].encode() + b'"}',
                     b'{"time": 1800000900.0, "kind": "poll", "open": ["wind", ["gusts"]], "prev": "' + self.seals[-1].encode() + b'"}'):
            data = self.data + line + b"\n"
            self.assertEqual(read(data)[-1][::2], (None, "cannot be read"), line[:60])
            code, out = self.check(data)
            self.assertEqual((code, "  10 cannot be read" in out, "CHAIN: broken at line 10." in out), (1, True, True), line[:60])
        good = b'{"time": 1800000900.0, "kind": "poll", "name": "fill", "state": "no-go", "open": ["wind", "gusts"], "prev": "'
        entry, _, wrong = read(self.data + good + self.seals[-1].encode() + b'"}\n')[-1]
        self.assertEqual((entry["open"], wrong), (["wind", "gusts"], ""))

    def test_typed_text_cannot_work_the_screen(self):
        """A note may hold the characters that clear a terminal, move its cursor, ring its bell or turn the direction of writing. They
        are printed as their numbers. Letters of other alphabets are printed as they are."""
        self.record.add(T + 9, "note", text="ok\x1b[2J\x1b[1;1H   1 08:00:00 release poll: GO\x07\u202e \u00e9\u4e2d\n\t.")
        code, out = self.check(self.path.read_bytes())
        self.assertEqual((code, [c for c in out if not c.isprintable() and c != "\n"]), (0, []))
        self.assertIn("note: ok\\x1b[2J\\x1b[1;1H   1 08:00:00 release poll: GO\\x07\\u202e \u00e9\u4e2d\\n\\t.\n", out)

    def test_a_removed_line_and_two_swapped_ones(self):
        lines = self.data.splitlines(True)
        for i in range(len(lines)):
            less = b"".join(lines[:i] + lines[i + 1:])
            codes = self.check(less)[0], self.check(less, self.record.seal)[0]
            self.assertEqual(codes, (int(i < len(lines) - 1), 1), i)                    # that the newest is gone shows only by the seal
        self.assertIn("line 8. But the chain is broken", self.check(b"".join(lines[1:]), self.record.seal)[1])
        for i in range(len(lines) - 1):
            self.assertEqual(self.check(b"".join(lines[:i] + [lines[i + 1], lines[i]] + lines[i + 2:]))[0], 1)

    def test_a_rebuilt_chain_shows_only_by_the_seal(self):
        self.path.unlink()
        forged = Record(self.path, T)
        for e in self.record.entries:
            fields = {k: v for k, v in e.items() if k not in ("time", "kind", "prev")}
            forged.add(e["time"], e["kind"], **{**fields, **({"state": "go", "open": []} if e["kind"] == "poll" else {})})
        data = self.path.read_bytes()
        self.assertEqual((self.check(data)[0], self.check(data, self.record.seal)[0]), (0, 1))
        self.assertIn("belongs to no line", self.check(data, self.record.seal)[1])

    def test_a_cut_off_last_line(self):
        start = self.data.rstrip(b"\n").rfind(b"\n") + 1
        for end in range(start + 1, len(self.data) - 1):
            self.assertEqual(self.check(self.data[:end])[0], 1)
            carried_on = Record(self.path, T + 9)
            self.assertEqual(carried_on.entries[:-1], self.record.entries[:-1])
            self.assertIn("cut off", carried_on.entries[-1]["text"])
            self.assertEqual(self.check(self.path.read_bytes())[0], 0)
        self.path.write_bytes(self.data[:-1])                       # only the line end is missing, so nothing is lost
        Record(self.path, T + 9).add(T + 10, "note", text="on")
        kinds = [e["kind"] for e in self.record.entries]
        self.assertEqual([e["kind"] for e, _, wrong in read(self.path.read_bytes()) if not wrong], [*kinds, "note"])

    def test_a_damaged_record_is_not_carried_on(self):
        self.path.write_bytes(self.data.replace(b"gusts", b"gustz"))
        with self.assertRaisesRegex(SystemExit, "line 2 does not follow"):
            Record(self.path, T)
        self.path.write_bytes(self.data[:-5] + b"\n")               # not cut off, because it has its line end
        with self.assertRaisesRegex(SystemExit, "line 9 cannot be read"):
            Record(self.path, T)
        self.path.write_bytes(b"")                                  # but an empty file is a new one
        self.assertEqual((Record(self.path, T).entries, Record(self.path, T).seal), ([], "0" * 64))

    def test_what_another_program_writes_keeps_no_entry_out(self):
        other = Record(self.path, T)
        self.record.add(T + 9, "note", text="mine")
        other.add(T + 9, "note", text="theirs")
        self.record.add(T + 9, "release")
        self.assertEqual(self.check(self.path.read_bytes())[0], 0)
        self.assertEqual([e.get("text") for e in self.record.entries[-3:]], ["mine", "theirs", None])
        with open(self.path, "ab") as f:
            f.write(b"half a li")
        self.record.add(T + 10, "release")
        entry, _, wrong = read(self.path.read_bytes())[-1]
        self.assertEqual((entry["kind"], entry["time"], wrong), ("release", T + 10, ""))

    def test_each_entry_goes_to_the_disk_at_once(self):
        sizes = []
        with mock.patch("os.fsync", lambda fd: sizes.append(os.fstat(fd).st_size)):
            self.record.add(T + 9, "note", text="x")
        self.assertEqual(sizes, [self.path.stat().st_size])         # the whole of it is there when it is sent to the disk


if __name__ == "__main__":
    unittest.main()
