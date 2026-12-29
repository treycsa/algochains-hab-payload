"""Scores a flight against section 3 of docs/MISSION_PLAN.md. Standard library only.

    python score.py --out report --card CARD --radio station.csv LAT LON METRES --inbox satellite.csv --record flight.jsonl
    python score.py --out report --demo

--radio comes once for each receive log, with the place of its station if that stood still.
--key FILE is the key of the flight. With it the scorer goes by the seals on the beacons: logs.by_seal() has the rule.
Writes report.md, drift.csv and drift.svg. No position is in them: the station may be somebody's home.
An input may be missing. What depends on it is then NOT MEASURED, and that never counts as met.

How the plan is read. This was settled before the first flight:
  Every beacon from launch to landing counts, also while the station was off on purpose and beyond 200 km.
  The card holds the beacons that were made, not those that were sent. One that the radio did not send counts as lost.
  So does one that nobody has: a hole in the counter, or more than 30 s without a beacon. A restart takes less.
  A beacon that was heard and falls into a hole of the card counts as received. One that contradicts the card is a wrong packet.
  A packet counts for the distance with its own position. If that is not a new one, the closer one of the two around it counts.
  The signal to spare there is that of the middle one of all beacons made at nine tenths of that distance or more while the
  station was on. One that was lost has none. The last packet before the horizon alone would tell nothing about the distance.
  Of those without a new position, a lost one counts if it can have been that far away, and a received one if it certainly was.
  It is taken from the signal-to-noise ratio. The strength in dBm is not used, because nobody has checked those readings.
  If the station heard nothing with a date after a stop, only its own clock says when it was on again, and somebody can have set
  that. Then no more than 20 minutes count as off.
  Exactly on the mark is a PASS, and no figure is rounded across its mark.
  Launch, burst and landing are worked out from the heights, to a few seconds. So each share can be a beacon or two off, and the
  longest silence some seconds.
  The delivery time starts at the GPS time in the message, when the beacon was made. So it is a little too long.
  The radio-off window counts as it was flown: the time off between the fall below 25 km and the landing, at least 15 minutes.
  It has to be declared before the launch, and for at least 15 minutes. The report names what was flown differently.
  "Log intact" means that the card holds every beacon of the flight, and one from after the landing: it did not end in the air.
  A start of the logger that nothing dates counts only where it fills the time between two others. It can be from the bench.
  The flight record is taken to have the clock of the first receive log: both programs run on the station's computer.
  If consecutive FPGA records have consecutive numbers, the earlier has a pulse and the later is unflagged, their count and
  interval must fit or neither reading is a clock reading.
  A launch or landing that is given by hand counts only where no record shows it, and only if the payload can have been there.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import math
import pathlib
import re
import sys
import tempfile
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass
from statistics import median, median_low

import beacon
import flight_record
import packets
import seal
from beacon import BOARD, FIX, FPGA
from logs import LATE, STRANGE, WAIT, Log, goes_on, moment, read_inbox, steady
from places import distance
from stats import HZ, doubted, ppm

PASS, FAIL, NOT = "PASS", "FAIL", "NOT MEASURED"
HIGH = 25_000          # metres: "above 25 km" in the plan
OFF = 15 * 60          # seconds that the radio station has to be off
REACH = 100_000        # metres that the signal has to cover
WEAKEST = -20          # dB: the lowest signal-to-noise ratio that the receiver reads at our setting, SF12 (SX1276 datasheet, table 13)
GROUND = 4500          # metres: no ground in the 48 states is higher
DAY = 86_400           # seconds: no flight lasts longer
SLOW = 300             # seconds: a mail server's clock is not taken to be further behind than that, whatever the logs say


@dataclass
class Made:
    """One beacon that the payload made."""
    t: float | None              # GPS time at which it was made
    b: beacon.Beacon
    new: bool = False            # its position is from a new fix, not repeated from an earlier beacon
    card: bool = False
    heard: tuple = ()            # numbers of the receive logs that hold it
    sure: bool = False           # its position is new and fits the ones next to it

    @property
    def place(self):
        return self.b.lat_e7 / 1e7, self.b.lon_e7 / 1e7, self.b.alt_cm / 100


# ---- the inputs

def dated(beacons, heard=None, sent=None):
    """The beacons of one start of the logger, each with its time. That is the GPS time inside it. The counter, one step
    every 10 s, fills in where there was no new fix, and shows a time that cannot be right. A start that never had a fix
    goes by the times at which its beacons were `heard`.

    The date of a whole start can be wrong too. The station's clock can tell, but only by beacons whose own date differs from it,
    because that clock is known by the beacons. The satellite's clock tells it: a message is `sent` within the hour. But a mail
    says itself when it was sent, and anybody can write one. So where most messages fit the date as it stands, one that says it
    was sent before its beacon was made is not believed: one such mail, dated a day back, moved a whole card by a day."""
    beacons = [b for _, b in sorted({b.counter: b for b in beacons}.items())]                        # each number once
    fixes = [(b.counter, b.time) for b in beacons if b.valid & FIX] or [(b.counter, heard[b]) for b in beacons if b in (heard or ())]
    if not fixes:
        return [Made(None, b, card=True) for b in beacons]
    half = len(fixes) // 2
    steps = [(t - s) / (d - c) for (c, s), (d, t) in zip(fixes, fixes[half:])] if half else []
    step = median([x for x in steps if 9.5 <= x <= 10.5] or [10])    # the logger's clock can be a few percent off
    start = median_low(t - step * c for c, t in fixes)               # that of a real fix, so at least one fits
    good = []
    for c, t in fixes:
        if abs(t - step * c - start) < 100 and (not good or t > good[-1][1]):
            good.append((c, t))

    def time(c):
        i = bisect_left(good, (c,))
        if i < len(good) and good[i][0] == c:
            return good[i][1]
        if 0 < i < len(good):
            (d, s), (e, t) = good[i - 1], good[i]
            return s + (c - d) * (t - s) / (e - d)
        d, s = good[max(i - 1, 0)]
        return s + step * (c - d)

    own, heard, sent = {c for c, _ in good}, heard or {}, sent or {}
    radio = median([heard[b] - time(b.counter) for b in beacons if b in heard and b.valid & FIX and abs(heard[b] - b.time) > 1000] or [0])
    late, gaps = radio if abs(radio) > 1000 else 0, sorted(sent[b] - time(b.counter) for b in beacons if b in sent)
    fine = [gap for gap in gaps if -30 <= gap - late <= 3600]
    after = (fine if 2 * len(fine) > len(gaps) else gaps or [None])[0]
    if after is not None and not -30 <= after - late <= 3600:
        late = 0 if -30 <= after <= 3600 else after
    return [Made(time(b.counter) + late, b, bool(b.valid & FIX) and (b.counter in own or goes_on(a, b)), True)
            for a, b in zip(beacons[:1] + beacons, beacons)]


def card_files(folder):
    """[(file, its beacons)] for the files with beacons on the card, in the order of their names."""
    return [(p, beacon.decode(p.read_bytes())[0]) for p in sorted(folder.iterdir()) if re.fullmatch(r"B\d+\.BIN", p.name, re.I)]


def read_card(folder, heard, sent):
    """[(beacons, FPGA records or None, name of the file with the records)] for each start of the logger, the oldest first. And how many
    beacons are left out, because nothing tells when they were made."""
    found = card_files(folder)
    # The first beacon of a start holds no measurement, so it is the same after each start and does not tell when this one was.
    copies = Counter(b for _, beacons in found for b in set(beacons))
    heard, sent = ({b: t for b, t in x.items() if copies[b] < 2 and b.valid & ~beacon.CARD} for x in (heard, sent))
    files = []
    for path, beacons in found:
        other = path.with_name(("F" if path.name[0] == "B" else "f") + path.name[1:])
        records = packets.decode(other.read_bytes())[0] if other.exists() else None
        if beacons:
            files.append((dated(beacons, heard, sent), records, other.name))
    # A start that nothing dates follows the one before it, if that fills the time up to the next one, to within a minute. Any other can
    # be from the bench, before the flight or after it. It would hide what the card did not take.
    line, guess = [m for made, _, _ in files for m in made], set()
    for old, m in zip(line, line[1:]):
        if m.t is None and old.t is not None:
            m.t = old.t + 10 * max(1, m.b.counter - old.b.counter)
            guess.add(id(m))
    for new, m in zip(line[:0:-1], line[-2::-1]):
        if id(m) in guess and id(new) not in guess and 0 < new.t - m.t < 60:
            guess.remove(id(m))
    kept = [f for f in files if f[0][0].t is not None and id(f[0][0]) not in guess]
    return kept, len(line) - sum(len(made) for made, _, _ in kept)


# ---- the flight

def follows(a, b):
    """Do both beacons come from the same start of the logger, a before b?"""
    return steady(b.t - a.t, b.b.counter - a.b.counter)


def room(card, m):
    """Can the card have missed this beacon? It has room at both ends, at a restart and where the counter skips."""
    i = bisect_left([c.t for c in card], m.t)
    near = [None, *card, None][max(0, i - 1) : i + 3]
    if any(x and x.b.counter == m.b.counter and abs(x.t - m.t) < 10 for x in near):
        return False                                                 # the card has this very beacon, with other bytes
    return any(not (a and b and follows(a, b)) or a.b.counter < m.b.counter < b.b.counter for a, b in zip(near, near[1:])
               if not (a and a.t - 10 > m.t or b and b.t + 10 < m.t))


def one_flight(track, when):
    """The beacons of the flight that goes on at that time, or without one of the longest flight. None lasts a day. So what is further than
    that from the rest is another test in the same files, or has a wrong date."""
    parts = []
    for m in track:
        if not parts or m.t - parts[-1][-1].t > DAY:
            parts.append([])
        parts[-1].append(m)

    def fits(part):
        low = min(m.b.alt_cm for m in part)
        return sum(m.b.alt_cm - low > 50_000 for m in part) if when is None else -min(abs(m.t - when) for m in part)
    return max(parts, key=fits, default=[])


def apart(m, others):
    """Metres to the north, to the east and up from the position of m to the middle one of the others."""
    lat, lon, half = m.b.lat_e7, m.b.lon_e7, 1_800_000_000
    north = median(o.b.lat_e7 - lat for o in others) * 0.0111195
    east = median((o.b.lon_e7 - lon + half) % (2 * half) - half for o in others) * 0.0111195 * math.cos(math.radians(lat / 1e7))
    return north, east, median(o.b.alt_cm - m.b.alt_cm for o in others) / 100


def trust(track):
    """Marks the new positions that fit the two before and the two after them. One wrong fix must not decide a rule."""
    new = []
    for m in track:
        if m.new and (not new or m.t > new[-1].t):
            new.append(m)
    for i, m in enumerate(new):
        near = new[max(0, i - 2) : i + 3]
        north, east, up = apart(m, near)
        step = max((b.t - a.t for a, b in zip(near, near[1:])), default=0)
        wide = 100 + 10 * (near[-1].t - near[0].t)
        # The newest two can be the first ones of a fall, and nothing after them shows that yet.
        m.sure = -wide <= up <= (100 + 150 * step if i > len(new) - 3 else wide) and max(abs(north), abs(east)) <= 100 + 100 * step


def same(m, others):
    """Is it the same place and height, as well as GPS can tell?"""
    north, east, up = apart(m, others)
    return abs(up) <= 30 and max(abs(north), abs(east)) <= 100


def lies(p, i, way):
    """Did the payload lie still at p[i] for the minute after it (way 1) or before it (way -1)? What hangs in an updraft falls on
    later. So of the positions in those five minutes, only one in ten may be more than 100 m lower. That much can be wrong fixes."""
    j = i
    while abs(j - i) < 3 or abs(p[j].t - p[i].t) < 60:
        j += way
        if not 0 <= j < len(p):
            return False
    if not same(p[i], p[min(i, j) : max(i, j) + 1]):
        return False
    more = [o for o in p if 0 <= way * (o.t - p[i].t) <= max(300, abs(p[j].t - p[i].t))]
    return 10 * sum(o.b.alt_cm < p[i].b.alt_cm - 10_000 for o in more) <= len(more)


def thick(z):
    """Root of the air's density at z metres, against sea level. A parachute needs that much longer for each metre."""
    return math.exp(-z / 15_000)


class Flight:
    """What the inputs say, before anything is judged. All times are GPS time, a ground clock's error is taken out.

    stations: the place of the station of each receive log, or None.
    now, by the station's clock: the flight goes on. An end that nobody has seen yet is taken to be now.
    fast: by so many seconds that clock is ahead, or behind if it is negative, if no beacon by radio shows it.
    jumps: [(lines, seconds)]. It was set by so many seconds when the flight record had so many lines, and no beacon by radio shows it.
    sets: [(rows, seconds)]. It was set by so many seconds when receive log 1 had so many rows: see logs.Log.
    key: the key of the flight. With it a beacon that is not ours by its seal is left out, and `unsure` holds those that count
    although no seal proves them: see logs.by_seal(). What the card has is ours without a seal."""

    def __init__(self, card=None, radio=(), stations=(), inbox=None, record=None, launch=None, landing=None, now=None, fast=0, jumps=(),
                 sets=(), key=None):
        self.notes, self.stations, self.fast = [], [*stations, *[None] * (len(radio) - len(stations))], fast
        self.jumps = jumps
        known = {b for _, beacons in card_files(pathlib.Path(card)) for b in beacons} if card and key else ()
        self.logs = [Log(p, () if n else sets, key, known) for n, p in enumerate(radio)]
        self.other_clocks()
        self.messages, bad, added, strange, unsure = (read_inbox(inbox, self.logs[0] if self.logs else None, key, known) if inbox else
                                                      (None, 0, 0, 0, set()))
        if fast and self.messages:                                    # our own computer dated what came over the web
            self.messages = {b: (t - fast * (route == "web"), sent, route) for b, (t, sent, route) in self.messages.items()}
        first = {}
        for log in self.logs:
            for t, b in log.heard:
                first[b] = min(t, first.get(b, t))
        mails = [(b, t, sent) for b, (t, sent, route) in (self.messages or {}).items() if route != "web"]
        pairs = [first[b] - t for b, t, _ in mails if b.valid & FIX and abs(first.get(b, math.inf) - b.time) <= 5]
        shown = max(0.0, median_low(pairs)) if pairs else 0.0         # a sender can add one of his own, and he cannot change the others
        agreed = min([sent - t for _, t, sent in mails], default=0)   # a sender can add a mail, but he cannot change those of the others
        self.slow = min(SLOW, max(shown, agreed))                     # s by which the mail server's clock is behind, at least
        self.files, undated = read_card(pathlib.Path(card), {b: t for log in self.logs for t, b in log.heard},
                                        self.said()) if card else ([], 0)
        self.record = flight_record.read(pathlib.Path(record).read_bytes()) if record else None
        for n, log in enumerate(self.logs, 1):
            errors = [s for run in log.ahead for _, s in run]
            ahead = median(errors) if errors else 0
            if abs(ahead) > 30:
                self.notes.append(f"The clock of receive log {n} was {abs(ahead):,.0f} s {'ahead of' if ahead > 0 else 'behind'} "
                                  "GPS time. Its times are corrected by that.")
            if log.broken:
                self.notes.append(f"Rows of receive log {n} that cannot be read, and are left out: {log.broken:,}.")
        if undated:
            self.notes.append(f"Beacons on the card that are left out, because nothing tells when they were made: {undated:,}.")
        if bad:
            self.notes.append(f"Rows of the satellite log that cannot be used, and are left out: {bad:,}.")
        if self.slow >= 1:
            self.notes.append(f"The clock of the mail server was at least {self.slow:,.0f} s behind: " + (
                "the receiver heard a beacon that long after the server says it got the message with it."
                if shown >= agreed else "every mail says that it was sent that long after the server got it, or later.")
                + " So much is added to the times of that server.")
        if added >= 1:
            self.notes.append("Our own computer dated what came over the web. By receive log 1 its clock was behind, so up to "
                              f"{added:,.0f} s are added to those arrivals.")
        self.unsure = self.seals(key, strange, unsure)
        self.now = self.told = None if now is None else now - fast - self.late()                         # told: by the clock
        self.merge()
        self.phases(launch, landing)
        self.slots = self.fill()
        self.known = [(m.t, m.place) for _, m in self.slots if m and m.sure]
        self.off = self.silences(self.logs)

    def seals(self, key, strange, unsure):
        """The beacons that count although no seal proves them, with notes on what the seals said: see logs.by_seal(). strange,
        unsure: what the satellite log gave."""
        carry = sum(log.sealed for log in self.logs)
        if key is None:
            if carry:
                self.notes.append(f"Beacons by radio that carry a seal: {carry:,}. No key was given (--key), so nobody looked at the "
                                  "seals, and a beacon of somebody else's counts like ours.")
            return set()
        copies, off = (sum(log.left[mark] for log in self.logs) for mark in (LATE, STRANGE))
        unsure = unsure.union(*(log.unsure for log in self.logs))
        if off or strange:
            self.notes.append("Left out, because they do not carry the seal of this flight and beacons of ours came in the same "
                              f"minutes: {off:,} by radio and {strange:,} satellite messages. Somebody else sent them.")
        if copies:
            self.notes.append(f"Copies of our own beacons that came by radio after newer ones, and are left out: {copies:,}. The "
                              "payload sends each beacon once, so somebody sent them again.")
        if unsure:
            counted = {b for log in self.logs for _, b in log.heard} | set(self.messages or ())
            self.notes.append(f"Beacons that count although they do not carry the seal of this flight: {len(unsure):,}. None of ours "
                              f"came to the same receiver within {WAIT[0] // 60} minutes of them, or by satellite within "
                              f"{WAIT[1] // 60}. So the payload "
                              "has lost its key, or somebody else sent them: nobody can tell."
                              + " No beacon at all carries that seal: is --key the key of this flight?" * (counted <= unsure))
        return unsure

    def other_clocks(self):
        """A time in which a receiver heard no beacon with a date goes by the beacons before it. A log without any goes by the nearest
        ones in another log from the same place. Nothing checks either, so there is a word about it."""
        for n, (log, place) in enumerate(zip(self.logs, self.stations), 1):
            times = [t for run in log.runs for t, _ in run.rows]
            if any(log.ahead) or not times:
                if any(run.rows and not errors for run, errors in zip(log.runs, log.ahead)):
                    self.notes.append(f"Receive log {n} has a time without a dated beacon. It goes by the clock as it was before that, or "
                                      "else after it. If somebody set the clock then, the times are wrong.")
                continue
            errors = [e for other, there in zip(self.logs, self.stations) if place and there == place for run in other.ahead for e in run]
            near = sorted(errors, key=lambda e: abs(e[0] - times[0]))[:3]
            log.set_clock([s for _, s in near])
            self.notes.append(f"Receive log {n} has no beacon with a date, so nothing shows whether its clock was right. " + (
                "Its times go by the other log from the same place." if near else "Its times are used as they are."))

    def said(self):
        """{beacon: when its message was sent}. A mail says that itself, and the mail server says when the mail came. Only the server's
        time is one that no sender can set, so the other is believed up to it: four mails that dated themselves and their beacons an
        hour ahead moved the clock of the whole flight. The server's clock can be slow: then all positions of a radio-off window
        were left out. Two things show a slow clock, and the server's time is moved by the greater of the two, `slow`:
        - The receiver heard a beacon, in the second in which it was made, after the server says it got the message with it. A
          beacon that somebody sends again later shows nothing. Of all such beacons the middle one counts, the lower of two:
          before, the one that showed most did, and a sender who mailed a beacon of his own 290 s before he sent it by radio
          made the server's clock look that slow. Now he needs more such beacons than the payload has.
        - Every mail says that it was sent after the server got it. The least that they say counts: a sender can add a mail, but
          he cannot change those of the others, so one of his own can make this less and not more.
        It is 5 minutes at most (SLOW): whoever can write a mail that the inbox takes can mail a beacon of his own before he sends
        it by radio, and while no message of the payload has come, his mails are all there are. If one mail says less than the
        others, good positions can be left out, and a note counts them. What comes over the web is dated by our own clock, which
        can be slow. So there the sender's time stays."""
        return {b: sent if route == "web" else min(sent, t + self.slow) for b, (t, sent, route) in (self.messages or {}).items()}

    def late(self):
        """How far the clock of the station's computer is ahead now, by its receive log. 0 if that does not show it."""
        return self.logs and self.logs[0].newest() or 0

    def gps(self, t):
        """GPS time when the clock of the station's computer showed t."""
        return t - self.fast - (self.logs[0].shift(t) if self.logs else 0)

    def merge(self):
        """All beacons that are known, in the order in which they were made."""
        card = sorted((m for made, _, _ in self.files for m in made), key=lambda m: m.t)
        self.on_card = {m.b for m in card}
        more, copies = {}, {}
        for log in self.logs:
            for t, b in log.heard:
                if b not in self.on_card and b not in more:
                    more[b] = Made(t, b, log.misdated.get(b, bool(b.valid & FIX) and abs(t - b.time) <= 5))
        lost = 0
        for b, sent in self.said().items():
            if b not in self.on_card and b not in more:
                own = bool(b.valid & FIX) and -30 < sent - b.time < 3600    # the payload sends the newest beacon, never an old one
                lost += not own and bool(b.valid & FIX) and -30 < self.messages[b][1] - b.time < 3600
                more[b] = Made(b.time if own else sent, b, own)
        if lost:
            self.notes.append(f"Satellite messages by mail whose position is left out: {lost:,}. The time in their beacon is 30 s or more "
                              "after the time at which the mail server got the message, and only that time is one that no sender can "
                              "set. If the clock of the server was slow by so much, good positions are lost here.")
        self.strangers = {b for b, m in more.items() if not room(card, m)}
        everything = sorted(card + [m for b, m in more.items() if b not in self.strangers], key=lambda m: m.t)
        release = self.released()[2]
        self.track = one_flight(everything, self.now if release is None else release)
        if len(self.track) < len(everything):
            self.notes.append(f"Beacons from more than a day before or after the others: {len(everything) - len(self.track):,}. They are "
                              "left out, because they are from another test or have a wrong date.")
            first, last = self.track[0].t, self.track[-1].t
            self.files = [f for f in self.files if first <= f[0][0].t <= last]
        for m in self.track:
            copies.setdefault(m.b, []).append(m)
        for n, log in enumerate(self.logs):
            for t, b in log.heard:                                    # the first ones of two starts are equal: it is that of the time
                m = min(copies.get(b, ()), key=lambda m: abs(m.t - t), default=None)
                if m and n not in m.heard and (abs(m.t - t) < 30 or len(copies[b]) < 2 and b.valid & ~beacon.CARD):
                    m.heard += (n,)
        trust(self.track)
        if self.logs and self.on_card and not any(m.card and m.heard for m in self.track):
            self.notes.append("None of the received beacons is on this card. Is it the card of this flight?")

    def releases(self):
        """[(line, time)] of the release entries in the flight record."""
        found = []
        for n, (e, _, _) in enumerate(self.record or ()):
            try:
                if e["kind"] == "release":
                    found.append((n, self.typed(n)))
            except (TypeError, KeyError, ValueError):
                pass
        return found

    def typed(self, n):
        """GPS time at which line n of the flight record was written."""
        return self.gps(moment(self.record[n][0]["time"])) + sum(by for lines, by in self.jumps if n < lines)

    def released(self):
        """(line of the first release entry in the flight record, line of the newest one, its time), or three times None.
        A second one says that the first was typed too early. T+ counts from the newest."""
        found = self.releases()
        return (found[0][0], *found[-1]) if found else (None, None, None)

    # Launch, burst and landing. h is the altitude record: (time, metres) of the positions that can be trusted.

    def phases(self, launch, landing):
        if None not in (launch, landing) and landing <= launch:
            raise SystemExit("--landing has to be after --launch.")
        p = [m for m in self.track if m.sure]
        h = self.h = self.line = [(m.t, m.b.alt_cm / 100) for m in p]
        self.launch = self.burst = self.landing = None
        self.top = self.peak = None                                   # the greatest height, and the time of the last position near it
        self.site = None                                              # height of the launch site
        self.blank = None                                             # (start, end) of a time around the top that nothing tells about
        self.cut = False                                              # is the landing only the end of the altitude record?
        self.down = None                                              # time of the first position on the ground. It can have landed before
        self.exact = True                                             # do positions show each of these moments to a few seconds?
        if self.now is not None and h:
            self.now = max(self.now, h[-1][0])
        releases, up, down = [t for _, t in self.releases()], h, h
        self.zero = releases[-1] if releases else None                # the release that counts
        if len(h) >= 3 and max(x for _, x in h) - min(x for _, x in h) >= 500:
            i = self.summit()
            self.peak, up, down = h[i][0], h[: i + 1], h[i:]
            self.burst = self.bursting(i)
            self.launch = self.ground(p, i, -1)
            for release in releases[::-1] if self.launch is None else ():
                why, self.exact = self.impossible("launch", release, up), False
                self.notes.append(f"The release in the flight record cannot be the launch: {why}." if why else
                                  "The launch is not in the altitude record. Its time is taken from the flight record.")
                if not why:
                    self.launch = release
                    break
            if releases and self.launch is not None:                  # one can also be typed again by mistake, hours later
                self.zero = min(releases, key=lambda t: abs(t - self.launch))
                if abs(self.zero - self.launch) > 120:
                    self.notes.append(f"The flight record has the release {abs(self.zero - self.launch):,.0f} s "
                                      f"{'after' if self.zero > self.launch else 'before'} the launch in the altitude record.")
            self.landing = self.ground(p, i, 1)
            self.cut = self.cut and self.landing is not None
        elif self.now is None:
            self.notes.append("There is no flight in the altitude record.")
        self.by_hand("launch", launch, up)
        self.by_hand("landing", landing, down)
        if self.landing is None and not self.down:
            self.landing = self.now

    def summit(self):
        """Finds the greatest height. Returns the number of the last position near it."""
        h = self.h
        # A height counts only as far as the climb before it leads, so a single wrong one does not win.
        self.top = max(min(x, y + (y - z) / (s - r) * (t - s) + 20) for (r, z), (s, y), (t, x) in zip(h, h[1:], h[2:]))
        i = max(k for k, q in enumerate(h) if q[1] >= self.top - 200)     # a balloon can float for a while before it bursts
        while i and h[i - 1][1] - h[i][1] > 5 * (h[i][0] - h[i - 1][0]):  # at this position it was falling already
            i -= 1
        return i

    def minute(self, k, way):
        """The first height that is at least a minute after h[k] (way 1) or before it (way -1), or None."""
        return next((q for q in self.h[k::way] if abs(q[0] - self.h[k][0]) >= 60), None)

    def bursting(self, i):
        """When the balloon burst, if h[i] is the last position near the top."""
        h = self.h
        if i + 1 == len(h):
            if self.now is None:
                self.notes.append("The altitude record ends before the balloon came down.")
            return self.now                                           # it is still climbing
        if not i:
            self.notes.append("The altitude record begins in the fall, so the moment of the burst and the greatest height are not known.")
            return None
        a, b = i, i + 1                                               # the last position in the climb, and the first one in the fall
        gap, before = h[i][0] - h[i - 1][0], self.minute(i - 1, -1)
        if gap > 25:                                                  # it can have burst before h[i]: that shows if it falls at once, or
            rate = (h[i - 1][1] - before[1]) / (h[i - 1][0] - before[0]) if before and gap <= 300 else None    # is lower than the climb led
            if h[b][0] - h[i][0] <= 25 or rate is not None and h[i][1] - h[i - 1][1] < 0.8 * rate * gap:
                a, b = i - 1, i
            elif rate is None:
                a = i - 1
        (t, x), (u, y) = h[a], h[b]
        if u - t <= 25:
            return t
        self.exact = False
        text, before, after = f"There was no position for {u - t:,.0f} s around the top, so the ", self.minute(a, -1), self.minute(b, 1)
        if u - t > 300 or not before or not after or after[1] >= y:
            self.blank = t, u
            self.notes.append(text + "moment of the burst and the greatest height are not known.")
            return None
        climb = max(0, (x - before[1]) / (t - before[0]))
        slow = (after[0] - u) / (thick(after[1]) - thick(y))          # it climbed on for s seconds and fell for the rest
        s = next((s for s in range(int(u - t)) if s + slow * (thick(y) - thick(x + climb * s)) >= u - t), u - t)
        if 0 < s < u - t:
            self.line = h[:b] + [(t + s, x + climb * s)] + h[b:]
        self.notes.append(text + "moment of the burst is worked out from the speeds before and after that.")
        return t + s

    def ground(self, p, i, way):
        """When the payload left the ground before the top h[i] (way -1), or reached it after that (way 1). None if nothing shows it."""
        h, name = self.h, "landing" if way > 0 else "launch"
        part = h[i:] if way > 0 else h[: i + 1]
        low = min(x for _, x in part)
        if self.top - low < 500:
            return None                                               # this side of the flight is not in the record
        deep = min(low + (self.top - low) / 4, GROUND)
        k = next((k for k in (range(i + 1, len(h)) if way > 0 else range(i, -1, -1)) if h[k][1] <= deep and lies(p, k, way)), None)
        if k is None and way > 0:
            k = self.last(p, i, deep)
        if k is None:
            return None
        self.down = h[k][0] if way > 0 else None
        (t, z), (u, y) = h[k], h[k - way]                             # on the ground, and the next one towards the top
        x = median(v for s, v in h if 0 <= way * (s - t) <= 60)       # the ground. At t it can be up to 30 m above that
        if way < 0:
            self.site = x
        text, far = f"There was no position for {abs(u - t):,.0f} s around the {name}", self.minute(k - way, -way)
        if y - x > 3000 or not far or far[1] <= y:
            if abs(u - t) <= 25:                                      # at most one beacon without a fix
                return t
            self.notes.append(f"{text}, and those before and after that do not tell when it was.")
            return None
        # A balloon climbs evenly. A parachute brakes as the air gets thicker. Both make at least 1 m/s, so t can be z - x seconds off.
        needed = (y - x) / (far[1] - y) if way < 0 else (thick(x) - thick(y)) / (thick(y) - thick(far[1]))
        if abs(u - t) > 60:
            self.exact = False
            self.notes.append(f"{text}. Its moment is worked out from the {'fall before' if way > 0 else 'climb after'} that.")
        return round(u + way * min(max(needed * abs(far[0] - u), 0), abs(u - t) + max(z - x, 0)), 3)

    def last(self, p, i, deep):
        """Number of the first of the last positions, if they show the landing although the record ends soon after it."""
        k = len(p) - 1
        if k == i:
            return None
        while k > i + 1 and same(p[-1], [p[k - 1]]):
            k -= 1
        if p[-1].t - p[k].t >= 60 and self.h[k][1] <= deep:           # two satellite messages from one place tell that it landed
            return k
        if self.now is not None or self.site is None or (up := self.h[-1][1] - self.site) >= 500:
            return None
        self.cut, self.exact = True, False
        self.notes.append(f"The altitude record ends {abs(up):,.0f} m {'above' if up >= 0 else 'below'} the launch site, before the "
                          "payload lay still for a minute. The landing is taken from the last positions.")
        return k

    def impossible(self, name, t, part):
        """Why t cannot be the launch or the landing, or "" if it can. part: the heights on that side of the top."""
        early = name == "launch"
        if not self.track or not self.track[0].t - 10_800 <= t <= self.track[-1].t + 10_800:
            return "it is not near the times in the logs"
        if self.peak is not None and (t > self.peak if early else t < self.peak):
            return f"the payload was at its greatest height {'before' if early else 'after'} that"
        if not part:
            return ""
        # Before the launch and after the landing it rests. Positions there have to agree for five minutes, or one alone has to be near
        # the lowest of all. Where none is known, the ground can be 2,000 m above that.
        low = min(x for _, x in self.h)
        rest = [q for q in part if (q[0] <= t if early else q[0] >= t)]
        rest = [q for q in rest if abs(q[0] - rest[-early][0]) <= 300]
        heights = [x for _, x in rest]
        still = len(rest) > 1 and max(heights) - min(heights) <= 100
        limit = max(heights) if still else low + (500 if rest else 2000)
        # The balloon climbs at 10 m/s at most, and nothing falls faster than 50 m/s all the way down.
        air = [q for q in part if (q[0] > t if early else q[0] < t)]
        wrong = [(s, x) for s, x in rest if x > limit] + [(s, x) for s, x in air if x > limit + (10 if early else 50) * abs(s - t)]
        if not wrong:
            return ""
        s, x = min(wrong, key=lambda q: abs(q[0] - t))
        when = "then" if abs(s - t) < 1 else f"{abs(s - t):,.0f} s {'after' if s > t else 'before'} that"
        return f"the payload was at {x:,.0f} m {when}"

    def by_hand(self, name, given, part):
        """A moment that was typed in after the flight. It counts only where no record shows that moment."""
        if given is None:
            return
        seen, cut = getattr(self, name), self.cut and name == "landing"
        if seen is not None and not cut:
            self.notes.append(f"--{name} is not used, because the records of the flight show the {name}. It is {abs(given - seen):,.0f} s "
                              f"{'after' if given > seen else 'before'} that.")
            return
        why = self.impossible(name, given, part)
        if cut and given <= max(t for t, _ in part if t < seen):
            why = "there are newer positions from the air"
        if why:
            raise SystemExit(f"--{name} cannot be right: {why}.")
        self.exact = False
        self.notes.append(f"The {name} was given by hand, because no record shows it.")
        if part:
            t, x = part[0 if name == "launch" else -1]
            self.notes[-1] += f" The {'first' if name == 'launch' else 'last'} position is from {abs(t - given):,.0f} s " \
                              f"{'after' if t > given else 'before'} that, at {x:,.0f} m."
        setattr(self, name, given)
        self.cut = False

    def at(self, t):
        """Height at a time, on a straight line between two positions."""
        if len(self.line) < 2:
            return self.line[0][1] if self.line else -math.inf
        i = min(max(bisect_left(self.line, (t,)), 1), len(self.line) - 1)
        (s, y), (u, x) = self.line[i - 1], self.line[i]
        return y + (x - y) * min(max((t - s) / (u - s), 0), 1)

    def around(self, t):
        """The position that is known for this time, or the ones before and after it: [(time, place)]."""
        i = bisect_left(self.known, (t,))
        return self.known[i : i + 1] if self.known[i : i + 1] and self.known[i][0] == t else self.known[max(0, i - 1) : i + 1]

    def above(self):
        """From when to when the payload was above 25 km. None for an end that was not seen, or None if it never was. If nobody knows
        when it came down through 25 km around the top, the end is the first position after that, the latest that it can be. If nobody
        knows when it rose through 25 km there, that end was not seen."""
        h = [q for q in self.line if (self.launch is None or q[0] >= self.launch) and (self.landing is None or q[0] <= self.landing)]
        high = [i for i, (_, x) in enumerate(h) if x > HIGH]
        if not high or self.top is not None and self.top <= HIGH:     # a single wrong height does not count for the top
            return None

        def cross(i):
            (s, y), (t, x) = h[i], h[i + 1]
            if self.blank and self.blank[0] <= s < self.blank[1]:
                return t if y > HIGH else None
            return s + (HIGH - y) * (t - s) / (x - y)
        return cross(high[0] - 1) if high[0] else None, cross(high[-1]) if high[-1] + 1 < len(h) else self.now

    def fill(self):
        """[(time, beacon)] of the flight: one for each that the payload made. The beacon is None where nobody has it."""
        out = [(m.t, m) for m in self.track[:1]]
        for a, b in zip(self.track, self.track[1:]):
            n = b.b.counter - a.b.counter - 1 if follows(a, b) else round((b.t - a.t) / 10) - 1 if b.t - a.t > 30 else 0
            out += [(a.t + (b.t - a.t) * k / (n + 1), None) for k in range(1, n + 1)] + [(b.t, b)]
        if out:                                                       # they can begin after the launch and end before the landing
            first, last = out[0][0], out[-1][0]
            if self.launch is not None:
                out[:0] = [(first - 10 * k, None) for k in range(int((first - self.launch) // 10), 0, -1)]
            if self.landing is not None:
                end = self.landing - 5 * (self.landing == self.now)   # in flight the newest one can still be on its way
                out += [(last + 10 * k, None) for k in range(1, int(min(end - last, DAY) // 10) + 1)]
        return [(t, m) for t, m in out if (self.launch is None or t >= self.launch) and (self.landing is None or t <= self.landing)]

    def silences(self, logs):
        """(start, end) of each stretch in which all of these were off for certain. Without a stop row one can have gone on until its next
        start, and without a start row it can have been on since its last stop."""
        on = []
        for log in logs:
            for before, run, after in zip([None, *log.runs], log.runs, [*log.runs[1:], None]):
                on.append((run.start if run.began else before.end if before else -math.inf,
                           run.end if run.ended else after.start if after else math.inf))
        out, end = [], None
        for a, b in sorted(on):
            if end is not None and a > end:
                out.append((end, a))
            end = b if end is None else max(end, b)
        # After the last stop there is no start that shows how long it was off. It counts only while the flight goes on.
        return out + ([(end, self.now)] if None not in (end, self.now) and end < self.now else [])

    def samples(self):
        """{GPS second: clock error in ppm} for every pulse that ends a real interval. No second counts twice.

        The FPGA's records carry no time of day. A beacon names the newest record at its time, and the ticks give the rest. A record
        whose count does not fit its interval gives no clock error: a flipped bit would be published as one."""
        starts, last = [], None
        for made, records, name in self.files:
            named = None if records is None else names(made, records)
            if named is None:
                self.notes.append(f"{name} " + ("is not on the card." if records is None else
                                                "does not fit the beacons that were made with it. It is left out."))
                continue
            doubt = doubted(records)
            for i, r in enumerate(records):
                if last is None or r.seq <= last.seq or r.ticks <= last.ticks:      # the FPGA started again
                    pulses, places, second, tick = [], [], 0, r.ticks
                    starts.append((pulses, places))
                last = r
                if not r.flags & packets.NO_PPS:
                    second, tick = second + round((r.ticks - tick) / HZ), r.ticks
                    if i not in doubt and ppm(r) is not None:
                        pulses.append((second, ppm(r)))
                if i in named:
                    places.append(named[i] - second - (r.ticks - tick) / HZ)
        out = {}
        for pulses, places in starts:
            if places:                                                # they place a start to about 2 s
                for second, error in pulses:
                    out[round(median(places)) + second] = error
        return out


def names(made, records):
    """{number of a record: GPS time} for the beacons that name it as the newest one, or None if most of them name none."""
    where = {}
    for i, r in enumerate(records):
        where.setdefault((r.seq, r.flags & 15, r.interval), []).append(i)
    found, hits, wanted, at, last = {}, 0, 0, 0, 0
    for m in made:
        if m.b.valid & FPGA:
            wanted += 1
            # After a restart of the FPGA the numbers come again. The counter tells how many records there can be since the last one.
            end = at + 12 * (m.b.counter - last) + 60
            i = next((i for i in where.get((m.b.fpga_seq, m.b.fpga_flags, m.b.fpga_interval), ()) if at <= i < end), None)
            if i is not None:
                found.setdefault(i, m.t)
                hits, at, last = hits + 1, i, m.b.counter
    return found if 2 * hits >= wanted else None


def outside(a, b, windows):
    """Seconds from a to b that lie in none of the windows."""
    total = 0
    for start, end in sorted(windows):
        total += max(0, min(start, b) - a)
        a = max(a, min(end, b))
    return total + max(0, b - a)


def span(seconds):
    """1:02:03, or -1:02:03 for a time before."""
    s = abs(round(seconds))
    return f"{'-' * (round(seconds) < 0)}{s // 3600}:{s // 60 % 60:02}:{s % 60:02}"


# ---- the rules. Each returns the state, the figure and how it was found

class Missing(Exception):
    """Something that the rule needs is not there."""


def need(value, why):
    if value is None:
        raise Missing(why)
    return value


NO_LAUNCH = "The launch was not seen. Give it with --launch."
NO_LANDING = "The landing was not seen. Give it with --landing."
NO_LOG = "There is no receive log."
CUT = " But the altitude record ends before the landing, and nobody knows how much is missing. Give the landing with --landing."


def figure(value, good, digits=1):
    """The value as text, with as many digits as it takes not to look better than it is."""
    while good(round(value, digits)) and not good(value):
        digits += 1
    return f"{value:,.{digits}f}"


def share(f, start, end, leave=(), near=lambda t: True):
    """Beacons received and beacons made from start to end."""
    inside = [m for t, m in f.slots if start <= t <= end and near(t) and not any(a <= t < b for a, b in leave)]
    return sum(bool(m and m.heard) for m in inside), len(inside)


def delivery(f, end, percent):
    if not f.logs:
        raise Missing(NO_LOG)
    got, made = share(f, need(f.launch, NO_LAUNCH), end)
    if not made:
        raise Missing("No beacon of the flight is known.")
    held = sum(bool(m and m.card) for t, m in f.slots if t <= end)
    how = f"{got:,} of {made:,} beacons. " + (f"The card holds {held:,} of them." if f.on_card else
                                              "Without a card, their counters and one every 10 s say how many were made.")
    return PASS if 100 * got >= percent * made else FAIL, figure(100 * got / made, lambda v: v >= percent) + "%", how


def climb(f):
    return delivery(f, need(f.burst, "The burst was not seen."), 90)


def whole(f):
    state, value, how = delivery(f, need(f.landing, NO_LANDING), 80)
    return (NOT, value, how + CUT) if state == PASS and f.cut else (state, value, how)


def horizon(a, b):
    """Metres at which the Earth comes between two heights in metres. The air bends radio waves a little around it."""
    return 4120 * (math.sqrt(max(a, 0)) + math.sqrt(max(b, 0)))


def reach(f):
    if not f.logs:
        raise Missing(NO_LOG)
    if not any(f.stations):
        raise Missing("The place of the station is not given.")
    far = []
    for _, m in f.slots:
        spots = f.around(m.t) if m else []
        if spots and (m.sure or len(spots) == 2 and spots[1][0] - spots[0][0] <= 120):
            far += [(min(distance(f.stations[n], place) for _, place in spots), n) for n in m.heard if f.stations[n]]
    if not far:
        raise Missing("No beacon was received from a known position.")
    metres, n = max(far)
    if metres > horizon(max(place[2] for _, place in f.known), f.stations[n][2]) + 50_000:
        raise Missing(f"The place of the station of receive log {n + 1} cannot be right: the payload would have been heard from "
                      f"{metres / 1000:,.0f} km, far below the horizon.")
    carried, spare = carries(f, max(metres, 1), f.stations[n])
    if metres < REACH and carried is None:
        raise Missing("The receive log does not say how strong the signal was.")

    def km(m):
        return figure(m / 1000, lambda v: 1000 * v >= REACH) + " km"
    good, value = max(metres, carried or 0) >= REACH, km(metres)
    if metres < REACH:
        value += ", signal for " + ("100 km or more" if good else km(max(metres, carried)))
    start = [place for t, place in f.known if f.launch is not None and t - f.launch <= 300][:1]
    gap = distance(f.stations[n], start[0]) if start else 0
    return PASS if good else FAIL, value, \
        f"Straight line from the station of receive log {n + 1} to the payload when it made a beacon that was received there.{spare}" + (
            f" That station stood {f'{gap / 1000:,.0f} km' if gap >= 1000 else 'less than 1 km'} from the launch site." if start else "")


def carries(f, metres, here):
    """How far the signal from about so many metres away would have carried in free space, and that in words. None if no log says how
    strong it was. here: the place of the station."""
    ears = {n: f.logs[n] for n, place in enumerate(f.stations) if place == here}                    # its receivers
    # If it heard nothing after a stop, only its own clock says how long it was off, and that can have been set.
    last = max((t for log in ears.values() for t, b in log.heard if log.dates(b)), default=0)
    off, out = [(a, b if a < last else min(b, a + 1200)) for a, b in f.silences(ears.values())], []
    for t, m in f.slots:
        spots = f.around(t)
        away = [max(distance(here, place), 1) for _, place in spots]
        heard = [ears[n].snr[m.b] for n in m.heard if n in ears] if m else []
        # Where only the positions before and after it are known, a lost one counts if it can have been there, a received one if it was.
        if (min if heard else max)(away) < 0.9 * metres or any(a <= t < b for a, b in off):
            continue
        if heard and len(spots) < 2 and spots[0][0] != t:             # one from before the first position, or from after the last one
            continue
        known = [db for db in heard if db is not None]
        if known or not heard:
            out.append(min(away) * 10 ** ((max(known) - WEAKEST) / 20) if known else 0)
    if not any(out):
        return None, ""
    middle = median_low(out)
    words = f" Of the {len(out):,} beacons made at nine tenths of that or more, " + (
        f"the middle one had {20 * math.log10(middle / metres):.1f} dB to spare by the radio chip's own, uncalibrated estimate."
        if middle else "half or more were lost.")
    return middle, words + (f" 100 km takes {20 * math.log10(REACH / metres):.1f} dB." if metres < REACH else "")


def honest(f):
    heard = [b for log in f.logs for _, b in log.heard]
    damaged, strange, same_ = sum(log.wrong for log in f.logs), sum(b in f.strangers for b in heard), sum(b in f.on_card for b in heard)
    wrong, accepted = damaged + strange, damaged + len(heard)
    if not accepted:
        raise Missing(NO_LOG if not f.logs else "No packet was accepted.")
    how = "Every checksum was computed again. "
    if not f.on_card:
        how += "There is no card to compare with."
    else:
        how += f"{same_:,} packets are the same on the card, byte for byte."
        if strange:
            how += f" The card contradicts {strange:,}."
        if absent := len(heard) - same_ - strange:
            how += f" The card has a hole where {absent:,} of them belong, so nobody can compare those."
    rejected, words = sum((log.rejected + log.left for log in f.logs), Counter()), \
        {"bad_crc": "with a wrong checksum", "no_crc": "without a checksum", "not_ours": "not from us",
         STRANGE: "without the seal of this flight", LATE: "copies of our own beacons"}
    how += f" Rejected and not counted: {', '.join(f'{n:,} {words[k]}' for k, n in sorted(rejected.items())) or 'none'}."
    return FAIL if wrong else PASS, f"{wrong:,} wrong of {accepted:,}", how


def longest(f, leave):
    start, end = f.above() or need(None, "The payload was never seen above 25 km.")
    need(start, "Nobody saw it rise above 25 km."), need(end, "Nobody saw it come below 25 km again.")
    points = [start, *(m.t for m in f.track if m.heard and start < m.t < end), end]
    burst = [(f.burst, f.burst + 120)] if f.burst is not None else []
    return max(outside(a, b, burst + leave) for a, b in zip(points, points[1:]))


def silence(f):
    if not f.logs:
        raise Missing(NO_LOG)
    gap = longest(f, [])
    if gap > 300 and f.blank and longest(f, [f.blank]) <= 300:
        raise Missing("Nobody saw when it burst, and the 2 minutes after that do not count.")
    return PASS if gap <= 300 else FAIL, figure(gap, lambda v: v <= 300, 0) + " s", \
        "Between two received beacons, by the GPS time in them. The 2 minutes after the burst are left out. It is known to about 10 s."


def flown(f):
    """{beacon: (made, first arrival)} of the messages with a position that were made in the flight, and the seconds that the arrivals
    were moved by: a message cannot arrive before it was sent, so a clock that says so was at least that much behind."""
    need(f.messages, "There is no satellite log.")
    start, end = need(f.launch, NO_LAUNCH), need(f.landing, NO_LANDING)
    out, behind, said = {}, Counter(), f.said()
    for m in f.track:
        if m.b in f.messages and m.b.valid & FIX and start <= m.t < end:
            t, _, route = f.messages[m.b]
            made = m.b.time if -30 < m.t - m.b.time < 100 else m.t    # the GPS time in it, if that can be right
            out[m.b] = made, t, route
            behind[route] = max(behind[route], made - t, said[m.b] - t)   # what a mail says itself counts only as far as said() lets it
    if max(behind.values(), default=0) > 30:
        raise Missing("A message arrived before it was sent, so the clock that dated the arrivals is wrong.")
    return {b: (made, t + behind[route]) for b, (made, t, route) in out.items()}, max(behind.values(), default=0)


def arrived(f):
    there = [made for made, t in flown(f)[0].values() if t <= f.landing]
    high = sum(f.at(made) > HIGH for made in there) if f.top is not None and f.top > HIGH else 0
    return PASS if len(there) >= 10 and high else FAIL, f"{len(there)}, {high} of them made above 25 km", \
        "Different messages with a position, made and received between launch and landing."


def prompt(f):
    messages, behind = flown(f)
    if not messages:
        raise Missing("There is no message from the flight.")
    middle = median(t - made for made, t in messages.values())
    how = f"The median of {len(messages)}: first arrival minus the GPS time in the message. The beacon was made then, and it was sent a " \
          "little later. So this is a little too long."
    if web := sum(f.messages[b][2] == "web" for b in messages):
        how += f" Our own computer dated {web} of them, which came over the web. Its clock was checked only if it is that of receive log 1."
    if behind >= 1:
        how += f" One arrived before it was sent, so the clock that dated them was behind, and {behind:,.0f} s are added."
    return PASS if middle <= 300 else FAIL, figure(middle, lambda v: v <= 300, 0) + " s", how


def alone(f):
    if f.record is None:
        raise Missing("There is no flight record.")
    first, newest, zero = f.released()
    if any(wrong for _, _, wrong in f.record[: None if first is None else newest + 2]):      # the line after a release vouches for it
        raise Missing("The chain of the flight record is broken before the release, so nobody knows what was declared.")
    if first is None:
        return FAIL, "not declared", "The flight record has no release entry, so nothing shows that the window was declared before it."
    entry = next((e for e, _, _ in f.record[:first][::-1] if e.get("kind") == "window"), None)
    if entry is None:
        return FAIL, "not declared", "The flight record has no window entry before the release."
    try:
        start, end, typed = moment(entry["start_s"]), moment(entry["end_s"]), f.gps(moment(entry["time"]))
    except (ValueError, TypeError, KeyError):
        start = end = typed = 0
    if not start < end < start + 86_400:
        return FAIL, "not declared", "The window entry in the flight record cannot be read."
    if round(end - start, 3) < OFF:
        return FAIL, "declared too short", f"The flight record declares a window of {(end - start) / 60:.1f} min."
    if typed >= need(f.launch, NO_LAUNCH):
        return FAIL, "declared too late", f"The window entry in the flight record is from {span(typed - f.launch)} after the launch."
    if not f.logs:
        raise Missing(NO_LOG)
    messages, _ = flown(f)
    below = need(f.above()[1] if f.above() else f.burst, "Nobody saw the payload come below 25 km.")

    def inside(a, b):
        return max(0, min(a[1], b[1]) - max(a[0], b[0]))
    zero = zero if f.zero is None else f.zero
    air, declared = (below, f.landing), (zero + start, zero + end)
    # Several stops can touch the fall. The one that is long enough counts, and of those the one that was declared.
    window = max(f.off, key=lambda w: (min(inside(w, air), OFF), inside(w, declared), inside(w, air)), default=None)
    how = f"Declared before the launch: off from {span(start)} to {span(end)} after it. What counts is the time off between " \
          f"{span(below - zero)}, when the payload fell below 25 km, and the landing."
    if window is None or not inside(window, air):
        return FAIL, "never off", how + " The receive log shows no time in that part of the flight with a stop before it and a start " \
                                        "after it."
    for word, real, plan in zip(("began", "ended"), window, declared):
        if abs(real - plan) >= 1:
            how += f" It {word} {abs(real - plan):,.0f} s {'later' if real > plan else 'earlier'} than declared."
    if window[0] < below:
        how += f" It began {below - window[0]:,.0f} s too high."
    if window[1] > f.landing:
        how += f" It ended {window[1] - f.landing:,.0f} s after the landing."
    seconds = inside(window, air)
    n = sum(made >= max(window[0], below) and t <= min(window[1], f.landing) for made, t in messages.values())
    good = seconds >= OFF and n
    if not good and f.blank and f.blank[1] == below > window[0]:
        raise Missing("Nobody saw when the payload came below 25 km, so nobody knows how long the station was off after that.")
    return PASS if good else FAIL, f"{n} in {figure(seconds / 60, lambda v: v >= 15)} min", \
        how + " A message counts if it was made and received in that time."


def covered(f):
    if not f.on_card:
        raise Missing("There is no card.")
    seconds, n = need(f.landing, NO_LANDING) - need(f.launch, NO_LAUNCH), len(f.drift)
    good = 100 * n >= 90 * seconds
    how = (f"{n:,} of {seconds:,.0f} s of flight have a pulse from the GPS and a real count since the one before, which the FPGA's "
           "running count does not contradict.")
    state = FAIL if not good else NOT if f.cut else PASS
    return state, figure(100 * n / seconds, lambda v: v >= 90) + "%", how + CUT * (state == NOT)


def temperatures(f):
    if not f.on_card:
        raise Missing("There is no card.")
    launch, landing = need(f.launch, NO_LAUNCH), need(f.landing, NO_LANDING)
    seen = [(t, c) for t, c in f.warm if launch <= t <= landing]
    ours = [c for _, c, _ in f.drift if c is not None]
    if not seen or not ours:
        raise Missing("There are no temperatures." if not seen else "There are no samples.")
    low, high = min(c for _, c in seen), max(c for _, c in seen)
    value = f"{min(ours):.2f} to {max(ours):.2f} °C"
    how = f"The readings of the flight go from {low:.2f} to {high:.2f} °C. This is the logger chip's own rough reading, not the crystal's."
    if min(ours) > low or max(ours) < high:
        return FAIL, value, how
    times = [launch, *(t for t, _ in seen), landing]
    blind = sum(b - a for a, b in zip(times, times[1:]) if b - a > 60)
    if blind:
        return NOT, value, how + f" But there is none for {blind:,.0f} s, and the payload sends none under -40 °C. So nobody knows the " \
                                 "whole range."
    return (NOT, value, how + CUT) if f.cut else (PASS, value, how)


def published(f):
    n = sum(c is not None for _, c, _ in f.drift)
    if not n:
        raise Missing("There are no samples with a temperature.")
    return PASS, f"{n:,} samples", "Written to drift.csv, and as a chart to drift.svg. Publishing them with the video is up to us."


RULES = {
    "Radio link": [("Received in the climb", "at least 90%", climb),
                   ("Received over the whole flight", "at least 80%", whole),
                   ("Greatest distance", "signal to spare for 100 km", reach),
                   ("Accepted packets that are wrong", "none", honest),
                   ("Longest silence above 25 km", "at most 300 s", silence)],
    "Satellite link": [("Messages in the flight", "at least 10, 1 of them above 25 km", arrived),
                       ("Median delivery time", "at most 300 s", prompt),
                       ("Messages while the radio station was off", "at least 1 in at least 15 min", alone)],
    "Clock experiment": [("Seconds with a clock reading", "at least 90%", covered),
                         ("Temperatures of the readings", "the whole range of the flight", temperatures),
                         ("Chart and data", "one of each", published)],
}


@dataclass
class Line:
    state: str
    name: str
    target: str
    value: str
    how: str


class Score:
    def __init__(self, flight, recovered=None):
        f = self.flight = flight
        inside = [m for _, m in f.slots]
        card = any(m and m.card for m in inside)
        if recovered is None and not card:
            raise SystemExit("There is no card of this flight. Say with --recovered yes or --recovered no whether the payload came back.")
        self.recovered = card if recovered is None else recovered
        self.whole = card and not f.cut and None not in (f.launch, f.landing) and all(m and m.card for m in inside)
        self.intact = self.whole and any(m.card and m.t > f.landing for m in f.track)
        f.warm = [(m.t, m.b.board_cc / 100) for m in f.track if m.b.valid & BOARD]

        def board(t):
            i = bisect_left(f.warm, (t,))
            near = min(f.warm[max(0, i - 1) : i + 1], key=lambda w: abs(w[0] - t), default=(math.inf, None))
            return near[1] if abs(near[0] - t) <= 30 else None
        # (GPS second, board temperature or None, ppm)
        f.drift = [] if None in (f.launch, f.landing) else \
            [(t, board(t), error) for t, error in sorted(f.samples().items()) if f.launch < t <= f.landing]
        self.lines = {}
        for link, rules in RULES.items():
            self.lines[link] = []
            for name, target, rule in rules:
                try:
                    state, value, how = rule(f)
                except Missing as e:
                    state, value, how = NOT, "", str(e)
                self.lines[link].append(Line(state, name, target, value, how))
        self.verdict, self.why = self.decide()

    def met(self, link):
        return all(line.state == PASS for line in self.lines[link])

    def decide(self):
        """Section 3.4 of the plan."""
        open_ = [line.name.lower() for lines in self.lines.values() for line in lines if line.state != PASS]
        if self.flight.top is None or self.flight.top < 30_000:
            open_.append("a height of 30 km")
        if not self.intact:
            open_.append("an intact log on the card")
        links = [link for link in ("Radio link", "Satellite link") if self.met(link)]
        if not self.recovered:
            return "FAILURE", "The payload was lost."
        if not open_:
            return "FULL SUCCESS", "Every mark was met, and the payload rose to 30 km and came back with its log intact."
        if links:
            return "PARTIAL SUCCESS", f"The payload came back and the {' and the '.join(links).lower()} met every mark. " \
                                      f"Missing for full success: {', '.join(open_)}."
        return "FAILURE", f"The payload came back, but no link met all its marks. Not met: {', '.join(open_)}."

    def report(self, simulated=False):
        f = self.flight
        out = [f"# Flight score: {self.verdict}", ""]
        if simulated:
            out += ["**SIMULATED DATA. Nothing on this page was measured.**", ""]
        out += [self.why, ""]
        if f.launch is not None:
            out.append(f"- Launch: {datetime.datetime.fromtimestamp(f.launch, datetime.timezone.utc):%Y-%m-%d %H:%M:%S} UTC")
            out += [f"- {name}: {span(t - f.launch)} later" for name, t in (("Burst", f.burst), ("Landing", f.landing)) if t is not None]
            if f.site is not None and f.landing is not None:
                up = f.at(f.landing) - f.site
                out[-1] += f". The height known for that time is {abs(up):,.0f} m {'above' if up >= 0 else 'below'} the launch site"
            out.append("- These times are good to a few seconds, so each share below can be a beacon or two off" if f.exact else
                       "- The notes further down say how these times were found. If one is wrong, so are the shares below")
        if f.top is not None:
            n = sum(x >= 30_000 for _, x in f.h)
            out.append(f"- Greatest height: {figure(f.top, lambda v: v >= 30_000, 0)} m, target 30,000 m. "
                       f"Positions at or above that: {n:,}")
        out.append("- Payload: " + ("lost" if not self.recovered else "came back. " + (
            "Its log is intact: the card holds every beacon of the flight" if self.intact else "Its log is not intact")))
        for link, lines in self.lines.items():
            out += ["", f"## {link}: {'met' if self.met(link) else 'not met'}", ""]
            for line in lines:
                out.append(f"- **{line.state}** {line.name}: {line.value + ', ' if line.value else ''}target {line.target}. {line.how}")
            if link == "Radio link":
                out.append(f"- **{NOT}** Command from the ground: an extra that does not count. The flight program cannot receive one.")
        notes = f.notes + self.remarks()
        if notes:
            out += ["", "## Look at these", "", *(f"- {n}" for n in notes)]
        extra = self.extras()
        if extra:
            out += ["", "## Not used for the verdict", "", "These only help to explain a loss.", "", *(f"- {n}" for n in extra)]
        return "\n".join(out) + "\n"

    def remarks(self):
        f, out = self.flight, []
        holes = [t for t, m in f.slots if m is None or not m.card]
        if f.on_card and holes and f.launch is not None:
            out.append(f"Beacons of the flight that the card misses: {len(holes):,}, the first of them "
                       f"{span(holes[0] - f.launch)} after the launch.")
        if self.whole and not self.intact:
            out.append("The card holds nothing from after the landing, so it does not show that its log is whole.")
        if f.on_card and None not in (f.launch, f.landing):
            have = {t for t, _, _ in f.drift}
            missing = [t for t in range(math.floor(f.launch) + 1, math.floor(f.landing) + 1) if t not in have]
            if missing:
                out.append(f"Seconds of the flight without a clock reading: {len(missing):,}, the first of them "
                           f"{span(missing[0] - f.launch)} after the launch.")
        strange = sum(b in f.strangers for b in f.messages or ())
        if strange:
            out.append(f"Satellite messages that contradict the card, and are not counted: {strange:,}.")
        if f.record is not None:
            first, newest, _ = f.released()
            broken = [n for n, (_, _, wrong) in enumerate(f.record, 1) if wrong]
            if broken:
                out.append(f"The flight record: line {broken[0]} {f.record[broken[0] - 1][2]}.")
            if first:
                out.append(f"Seal of the last line before the release: {flight_record.show(f.record[first - 1][1])}. Compare it with the "
                           "one that was sent before the launch. Only that proves that nothing was changed later.")
            if newest is not None and newest + 1 == len(f.record):
                out.append("The release is the last line of the flight record, so the chain does not show whether it was changed.")
            for n, (e, _, _) in enumerate(f.record, 1):
                if e and e.get("kind") == "window" and first is not None and n > first:
                    out.append(f"Line {n} of the flight record declares a window after the release. It is not used.")
        return out

    def extras(self):
        f, out = self.flight, []
        if not f.logs or None in (f.launch, f.landing):
            return out

        def add(words, got, made):
            if made:
                out.append(f"Received {words}: {100 * got / made:.1f}%, {got:,} of {made:,} beacons.")
        if f.burst is not None:
            (got, made), (up, all_up) = share(f, f.launch, f.landing), share(f, f.launch, f.burst)
            add("in the fall", got - up, made - all_up)
        place = next((s for s in f.stations if s), None)

        def near(t):
            return distance(place, min(f.around(t), key=lambda q: abs(q[0] - t))[1]) <= 200_000
        if place and f.known:
            add("within 200 km", *share(f, f.launch, f.landing, near=near))
        off = [w for w in f.off if w[1] - w[0] >= 60 and w[0] < f.landing and w[1] > f.launch]
        if off:
            add("without the time in which the station was off", *share(f, f.launch, f.landing, leave=off))
            try:
                out.append(f"Longest silence above 25 km without that time: {longest(f, off):,.0f} s.")
            except Missing:
                pass
        return out

    def write(self, folder, simulated=False):
        f = self.flight
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "report.md").write_text(self.report(simulated), encoding="utf-8")
        top = f.burst if f.burst is not None else max(f.h, key=lambda q: q[1])[0] if f.h else 0
        rows = [(round(t - f.launch), "climb" if t <= top else "fall", c, error) for t, c, error in f.drift]
        with open(folder / "drift.csv", "w", newline="", encoding="utf-8") as out:
            if simulated:
                out.write("# SIMULATED DATA\n")
            w = csv.writer(out, lineterminator="\n")
            w.writerow(["seconds_after_launch", "part", "board_c", "clock_error_ppm"])
            w.writerows((t, part, "" if c is None else f"{c:.2f}", f"{error:.3f}") for t, part, c, error in rows)
        minutes = {}
        for t, part, c, error in rows:
            if c is not None:
                minutes.setdefault((part, t // 60), []).append((c, error))
        dots = [(part, *(sum(v) / len(v) for v in zip(*values))) for (part, _), values in minutes.items()]
        (folder / "drift.svg").unlink(missing_ok=True)                # one of an earlier run would look like this flight's
        if dots:
            (folder / "drift.svg").write_text(chart(dots, simulated), encoding="utf-8")


# ---- the chart

def ticks(low, high):
    """Round numbers from below low to above high, seven at most."""
    step = next(s * 10.0 ** e for e in range(-2, 9) for s in (1, 2, 5) if high - low <= 5 * s * 10.0 ** e)
    first = math.floor(low / step)
    return [n * step for n in range(first, max(math.ceil(high / step), first + 1) + 1)]


def chart(dots, simulated=False):
    """Clock error against temperature. dots: (climb or fall, board temperature, ppm)."""
    wide, high, left, right, top, bottom = 360, 360, 44, 14, 104, 48
    xs, ys = (ticks(min(d[k] for d in dots), max(d[k] for d in dots)) for k in (1, 2))

    def x(v):
        return left + (v - xs[0]) / (xs[-1] - xs[0]) * (wide - left - right)

    def y(v):
        return high - bottom - (v - ys[0]) / (ys[-1] - ys[0]) * (high - top - bottom)

    def text(at_x, at_y, words, more=""):
        return f'<text x="{at_x:.1f}" y="{at_y:.1f}" {more}>{words}</text>'

    def number(v):
        return f"{v:g}".replace("-", "\u2212")

    def dot(part, at_x, at_y):
        look = 'r="3" fill="#257de0"' if part == "climb" else 'r="3.5" fill="#fff" stroke="#f47230" stroke-width="2"'
        return f'<circle cx="{at_x:.1f}" cy="{at_y:.1f}" {look}/>'

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {wide} {high}" role="img" font-family="system-ui, sans-serif" '
           'font-size="12" fill="#666">', "<title>Clock error against board temperature</title>",
           f'<rect width="{wide}" height="{high}" fill="#fff"/>',
           text(14, 24, "Clock error against temperature", 'font-size="16" font-weight="600" fill="#191919"'),
           text(14, 42, "SIMULATED DATA. Nothing here was measured.", 'font-weight="600" fill="#191919"') if simulated else "",
           text(wide - right, 66, "each dot: mean of one minute", 'text-anchor="end"')]
    for at, part in ((18, "climb"), (78, "fall")):
        if any(d[0] == part for d in dots):
            out += [dot(part, at, 62), text(at + 9, 66, part, 'fill="#191919"')]
    for v in ys:
        out += [f'<path d="M{left} {y(v):.1f}H{wide - right}" stroke="#e5e5e5"/>', text(left - 6, y(v) + 4, number(v), 'text-anchor="end"')]
    out += [text(x(v), high - bottom + 18, number(v), 'text-anchor="middle"') for v in xs]
    out += [text(left - 30, top - 8, "millionths (ppm) fast, or slow with \u2212"),
            text((left + wide - right) / 2, high - 10, "board temperature, °C", 'text-anchor="middle"')]
    out += [dot(part, x(a), y(b)) for part, a, b in dots]
    return "\n".join(out) + "\n</svg>\n"


def when(text):
    """Unix seconds, or a time such as 2027-05-01T14:03:20Z."""
    try:
        return moment(text)
    except ValueError:
        t = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
        return (t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)).timestamp()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", required=True, type=pathlib.Path, help="folder for the report, the data and the chart")
    p.add_argument("--card", type=pathlib.Path, help="folder with the files from the payload's memory card")
    p.add_argument("--radio", nargs="+", action="append", default=[], metavar=("LOG", "LAT LON METRES"),
                   help="a receive log, and where its station stood if it had a fixed place. Once for each log, that of the station first")
    p.add_argument("--inbox", type=pathlib.Path, help="satellite log")
    p.add_argument("--record", type=pathlib.Path, help="flight record")
    p.add_argument("--key", type=seal.load, metavar="FILE", help="the key of the flight: go by the seals on the beacons")
    p.add_argument("--recovered", choices=["yes", "no"], help="did the payload come back? Needed only without a readable card")
    p.add_argument("--launch", type=when, help="if no record shows it: unix seconds or 2027-05-01T14:03:20Z")
    p.add_argument("--landing", type=when, help="the same for the landing")
    p.add_argument("--demo", action="store_true", help="score a made-up flight")
    a = p.parse_args()
    try:
        places = [tuple(map(float, place)) or None for _, *place in a.radio]
    except ValueError:
        places = [()]
    if any(place is not None and (len(place) != 3 or not (abs(place[0]) <= 90 and abs(place[1]) <= 180)) for place in places):
        p.error("--radio takes one log, and then nothing or LAT LON METRES of its station")
    if a.demo and a.key:
        p.error("--demo takes no --key: the made-up flight has no seals")
    if a.demo:
        import simulate_flight
        with tempfile.TemporaryDirectory() as folder:
            flight = Flight(**simulate_flight.demo().save(folder))
    elif a.card or a.radio or a.inbox:
        flight = Flight(a.card, [pathlib.Path(log) for log, *_ in a.radio], places, a.inbox, a.record, a.launch, a.landing, key=a.key)
    else:
        p.error("there is nothing to score: give --card, --radio or --inbox")
    score = Score(flight, {"yes": True, "no": False, None: None}[a.recovered])
    score.write(a.out, a.demo)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(score.report(a.demo))


if __name__ == "__main__":
    main()
