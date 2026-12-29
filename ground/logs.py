"""Reads the receive log (receiver.py) and the satellite log (inbox.py). A row that cannot be read is counted and left out."""
import math
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass, field
from statistics import median

import beacon
import seal
from beacon import FIX

REJECTED = "bad_crc", "no_crc", "not_ours"
WAIT = 120, 900        # seconds without a beacon of ours, by radio and by satellite, after which one that no seal proves counts again
OURS, LATE, STRANGE, UNSURE = "ours", "copy", "strange", "unsure"                      # what a seal says: see by_seal()
APART = 40             # seconds between how far our clock is ahead of two beacons' dates, at most, if nobody set it between them
LASTS = 6, 45          # beacons in a row, and seconds from the first to the last, that show a clock which was set back


def table(path):
    """The rows of a log. None of its fields holds a comma or a quote, so a damaged byte spoils its own row and no other."""
    with open(path, encoding="utf-8", errors="replace") as f:
        names = f.readline().strip().split(",")
        for line in f:
            yield dict(zip(names, line.replace("\0", "").strip().split(",")))


def moment(value):
    """Seconds as a number. What is none, or more than any clock of ours can show, is an error."""
    t = float(str(value))
    if not abs(t) < 1e11:
        raise ValueError(value)
    return t


def one_beacon(data):
    """The beacon in these bytes if they are exactly one with a right checksum, with a seal or without, else None. This does not
    look at the seal: by_seal() does, with the key of the flight."""
    found = beacon.one(data)
    return found[0] if found else None


def steady(seconds, steps):
    """Can the logger's counter go up by so many steps in that time? A step is 10 s, and its clock can be 5% off."""
    return steps > 0 and abs(seconds - 10 * steps) <= 40 + 0.05 * seconds


def goes_on(a, b):
    """Was b made 10 s after a, by the GPS times of the two? Then its position is a new one, even if their date is wrong."""
    return abs(b.time - a.time - 10) <= 5


def reading(text):
    """A figure in a row, or None if there is none that can be read."""
    try:
        return moment(text)
    except ValueError:
        return None


def by_seal(key, heard, wait, known=()):
    """What the seals say about beacons that came one way: by one receiver, or into the inbox. heard: [(time, bytes, beacon)] in the
    order in which they came, the time by the clock that wrote the log. Without a key nobody is judged, and all are OURS. With the
    key of the flight each is one of these:

    OURS: it carries the seal of that key, or the payload's card has it (`known`). Only the payload can have made it.
    LATE: it is ours, and it is a copy. The payload sends each beacon once, so somebody else sent this one. Either it came before, bit
      for bit, or a beacon of ours that came before it has a count and a GPS time that are both as high, or higher. That one's date may
      be ahead of our clock by `wait` seconds at most: a wrong date that stayed would take out all that comes after the logger starts
      again. Mail can change the order of what it carries, so in the inbox a late one counts: read_inbox().
    STRANGE: it does not carry that seal, and the last one of ours before it, or the next one after it, came within `wait` seconds.
      The payload seals every beacon while it has its key, so this is somebody else's. In rare cases it is one of ours whose damage
      does not show. A copy says nothing about who sends now, so it does not stand for ours here. And over a clock that was set back
      by more than `wait` nobody can tell how much time went by.
    UNSURE: it does not carry that seal, and none of ours came that near. Either the payload has lost its key, or it is out of
      hearing and somebody else sends. Nobody can tell which. It counts as before there were seals, and who goes by it says so.

    What stays open. Somebody can send a beacon of ours that we did not hear. If no newer one from the same start of the logger came
    before it, or if it has no GPS time, it passes: it is true, and as late as he likes. It also stands for ours for `wait` seconds:
    if the payload has lost its key, its own beacons are left out for so long. If our clock is behind by more than `wait`, only copies
    bit for bit are found. After the logger has started again, a beacon of ours with a GPS time from before that is taken for a copy.
    Each receiver is judged by itself, because the clocks of two can differ. A seal does not stop jamming or false GPS signals. And
    whoever has the key, from a payload that was found or from a file that was shown, makes beacons that are OURS."""
    if key is None:
        return [OURS] * len(heard)
    marks, top, seen = [], [], set()                 # top: (count, GPS time) of ours, the higher the count the older the time
    for t, raw, b in heard:
        if not seal.proven(key, raw) and b not in known:
            marks.append(UNSURE)
            continue
        i = bisect_left(top, (b.counter,))
        late = b in seen or bool(b.valid & FIX) and i < len(top) and top[i][1] >= b.time
        marks.append(LATE if late else OURS)
        seen.add(b)
        if b.valid & FIX and b.time < t + wait:
            while i and top[i - 1][1] <= b.time:
                i -= 1
                del top[i]
            top.insert(i, (b.counter, b.time))
    for way in (1, -1):                              # what the last of ours before each one says, then what the next one after it says
        ours = past = None
        for n in range(len(heard))[::way]:
            t = heard[n][0]
            if past is not None and way * (past - t) > wait:                    # the clock was set back here
                ours = None
            past = t
            if marks[n] == OURS:
                ours = t
            elif marks[n] == UNSURE and ours is not None and abs(t - ours) <= wait:
                marks[n] = STRANGE
    return marks


class Part:
    """A part of a receive log in which nobody set the clock: its rows, and the levels of that clock against the dates in them."""

    def __init__(self, rows=()):
        self.rows, self.near, self.lead = [], {}, None                # rows: (time, clock ahead of the date by, beacon, run, level)
        for row in rows:
            self.add(row)

    def add(self, row):
        """Takes a row and returns its level: [what its first beacon showed, the time of that one, the 10-s steps of our clock in which
        it was heard, how many of them count]. They count up to one in 10 s since the first: the payload sends no more. So a burst
        counts once. Before, each beacon counted up to that, and one beacon sent long before a burst let the whole burst count: it
        moved the clock of the live screen by an hour while the payload was heard. `lead` is the level that counts most, and of two
        that count the same the one that led first."""
        t, error = row[:2]
        key = round(error / APART)
        level = self.lead if self.lead and abs(error - self.lead[0]) <= APART else next(
            (x for k in (key, key - 1, key + 1) for x in self.near.get(k, ()) if abs(error - x[0]) <= APART), None)
        if level is None:
            level = [error, t, set(), 0]
            self.near.setdefault(key, []).append(level)
        level[2].add(t // 10)
        level[3] = min(len(level[2]), 1 + (t - level[1]) / 10)
        self.rows.append((*row[:4], level))
        if self.lead is None or level[3] > self.lead[3]:
            self.lead = level
        return level


def parts(dated, hints=()):
    """The parts of a stretch of a receive log in which no row is older than the one before it: see Log.wrong_dates(). dated: its beacons
    with a date, as (time, clock ahead of the date by, beacon, run). hints: [(place in `dated`, seconds)]: the live screen saw that the
    clock was set by so many seconds, and what stands from that place on was heard after that, or shortly before it."""
    done, found, old, streak, last, denied, hints = [], [Part()], [], 0, None, [], [*hints]
    for n, row in enumerate(dated):                                   # old: the levels of the parts in `found` before its newest one
        t, error, b, run = row                                        # streak: so many rows at the end can show a clock that was set
        part = found[-1]                                              # denied: levels of the part that began with a wrong date
        level = part.add(row)
        if level is part.lead:
            streak, last, denied = 0, row, []                         # last: the newest row at the level of the part
            continue
        back = next((k for k, was in enumerate(old) if abs(error - was) <= APART), None)
        if back is not None:                                          # a level from before: nobody set the clock since then
            found[back:] = [Part(r for p in found[back:] for r in p.rows)]
            del old[back:]
            streak, last, denied = 0, next(r[:4] for r in reversed(found[-1].rows) if r[4] is found[-1].lead), []
            continue
        _, shown, a, before = last
        steps = b.counter - a.counter
        if streak and abs(error - part.rows[-1 - streak][1]) <= APART:
            streak += 1
        elif any(level is x for x in denied):
            streak = 0
        else:                                                         # the counter goes on as the date does, or else the date is wrong
            streak = int(steady(b.time - a.time, steps) or steps <= 0 and run is not before)
            denied += [level] * (not streak)
        seen, moved = 0, 0
        for k, (place, by) in enumerate(hints, 1):                    # what the live screen saw, one clock set after the other
            if place > n:
                break
            moved += by
            if abs(moved) > APART and abs(error - shown - moved) <= APART:
                seen = k
        if seen or streak == 1 and error > shown and b.time >= a.time or \
                streak >= LASTS[0] and error < shown and t - part.rows[-streak][0] >= LASTS[1]:
            new = part.rows[-max(streak, 1):]
            found[-1] = Part(part.rows[:-len(new)])
            if seen:                                                  # nothing that comes later takes that back
                del hints[:seen]
                done, found, old = done + found, [], []
            else:
                old.append(found[-1].lead[0])
            found.append(Part(new))
            streak, last, denied = 0, found[-1].rows[-1][:4], []
    return done + found


@dataclass
class Run:
    """One time in which the receiver ran."""
    began: bool                                      # with a start row, and nothing unreadable came before that
    ended: bool = False                              # with a stop row
    rows: list = field(default_factory=list)         # (time by this computer's clock, beacon or None)
    start: float = math.inf                          # GPS time of the first and of the last row
    end: float = -math.inf


class Log:
    """One receive log. sets: [(rows, seconds)]. The live screen saw that the clock of its computer was set by so many seconds, and at
    its last look before that the log had so many rows. key: the key of the flight. With it, a beacon that is not ours by its seal
    is heard and not counted, as one with a wrong checksum is: see by_seal(). known: the beacons on the payload's card."""

    def __init__(self, path, sets=(), key=None, known=()):
        self.runs, self.rejected, self.sets = [], Counter(), [*sets]
        self.broken = self.wrong = 0
        self.snr = {}                                # {beacon: how far its signal was above the noise in dB, or None}
        rows = []                                    # (time, result, bytes, its beacon, signal), or None for a row that cannot be read
        for row in table(path):
            try:
                t, result, data = moment(row["time"]), row["result"], bytes.fromhex(row["data"])
                if result not in ("start", "stop", "restart", "good", *REJECTED) or len(data) != int(row["size"] or 0):
                    raise ValueError(result)
            except (ValueError, KeyError):
                rows.append(None)
                continue
            rows.append((t, result, data, one_beacon(data) if result == "good" else None, row.get("snr_db")))
        heard = [n for n, row in enumerate(rows) if row and row[3]]
        marks = dict(zip(heard, by_seal(key, [(rows[n][0], rows[n][2], rows[n][3]) for n in heard], WAIT[0], known)))
        self.sealed = sum(len(rows[n][2]) == beacon.SIZES[beacon.SEALED] for n in heard)           # beacons with a seal, whoever's
        self.left = Counter(mark for mark in marks.values() if mark in (LATE, STRANGE))            # heard, and not counted
        self.unsure = {rows[n][3] for n in heard if marks[n] == UNSURE} - {rows[n][3] for n in heard if marks[n] == OURS}
        run, torn = None, False
        for n, row in enumerate(rows):
            if row is None:
                self.broken, torn = self.broken + 1, True
                continue
            t, result, _, b, signal = row
            if run is None:
                run = Run(result == "start" and not torn)
                self.runs.append(run)
            torn = False
            self.wrong += result == "good" and b is None
            if marks.get(n) in (LATE, STRANGE):
                b = None
            run.rows.append((t, b))
            if b:
                self.snr[b] = reading(signal)
            self.rejected[result] += result in REJECTED
            if result == "stop":
                run.ended, run = True, None
        if torn and run is None:
            self.runs.append(Run(False))             # an unreadable row after the last stop shows that a receiver ran again
        self.misdated = self.wrong_dates()           # {beacon: is its position a new one}
        self.first = {}                              # {date: the first beacon that has it}
        for b in (b for run in self.runs for _, b in run.rows if self.dates(b)):
            self.first.setdefault(b.time, b)
        # by how much its clock was ahead, for each run
        self.ahead = [[(t, t - b.time) for t, b in run.rows if self.new(b)] for run in self.runs]
        self.set_clock()

    def dates(self, b):
        """Is this a beacon with a GPS time that can be right?"""
        return b and b.valid & FIX and b not in self.misdated

    def new(self, b):
        """Is it the first one with its date? When the GPS falls silent, the payload repeats its last date for half a minute. Those beacons
        would make our clock seem to be ahead."""
        return self.dates(b) and self.first[b.time] is b

    def wrong_dates(self):
        """{beacon whose date is not believed: is its position a new one}. self.part: {beacon with a date: the number of its part}.
        self.rows: how many rows the log has.

        How far this computer's clock is ahead of the dates in the beacons stays as it is until somebody sets the clock. Then a new part
        of the log begins. A beacon carries no key: anybody can send one with a date and a counter of his choice, and a date that
        began a new part moved the clock of the live screen by an hour with one beacon. So only this begins a part:
        - A row that is older than the row before it. The clock was set back, and no sender can make such a row.
        - What the live screen saw itself (`sets`): the clock was set by so many seconds, and a date after that shows it. Nothing
          that comes later takes that back.
        - A date that falls behind our clock by more than 40 s (APART), if it is not before the newest date of the part: the clock
          can have been set forward. That is believed at once. Nobody can claim more of it than the time since the part's newest
          beacon, and it moves our clock back, never ahead.
        - A date that runs ahead of our clock by more than 40 s, if six beacons in a row carry it, 45 s or more from the first to the
          last (LASTS), and none between them has the date of the part. The clock was set back while nothing was heard.
        In the last two the counter has to go on as the date does, or to begin again in another run of the receiver: else the date
        is wrong and not our clock, and so are the dates that go on from it. And a level that comes back was never gone: what lay
        between was no clock that somebody set. In a part the level that was heard in the most 10-s steps of our clock is right,
        and the other dates are wrong. A beacon that comes a second time says nothing.

        What stays open: after 41 s without a beacon of the payload one strange beacon can set our clock back by up to that time, and
        after 45 s six of them can set it ahead by any time. The first ends with the next beacon of the payload. The six end with it
        only if the payload was heard in six 10-s steps of that part before them, else when it was heard in more steps than they
        were. Who knows what our clock showed before somebody set it can take that back with one beacon, unless the live screen saw
        it: the beacons since then are dated wrong until they were heard in more steps than those before. Who is heard in more
        10-s steps than the payload in a part, or in as many from its start, is taken for it. Who is heard in a part's first step
        after the payload, in the next one before it and then every 10 s, counts a little more than the payload from each of his
        beacons to the payload's next. And a level reaches 40 s to each side of its first beacon, with the dates of all its beacons
        counting alike: two that are dated up to 40 s off move our clock by so much until the payload's next two, and up to 80 s
        off if a strange beacon dated 40 s off was the first of that part."""
        out, self.part, stretches, seen, before, k = {}, {}, [([], [])], set(), -math.inf, 0
        for run in self.runs:
            for t, b in run.rows:
                stretches[-1][1].extend((len(stretches[-1][0]), by) for rows, by in self.sets if rows == k)
                if t < before:
                    stretches.append(([], []))
                before, k = t, k + 1
                if b and b.valid & FIX and b not in seen:
                    seen.add(b)
                    stretches[-1][0].append((t, t - b.time, b, run))
        self.rows = k
        for n, part in enumerate(part for dated, hints in stretches if dated for part in parts(dated, hints)):
            for (_, _, a, _, _), (_, _, b, _, level) in zip([part.rows[0], *part.rows], part.rows):
                self.part[b] = n
                if level is not part.lead:
                    out[b] = goes_on(a, b)
        return out

    def set_clock(self, spare=()):
        """Take the clock's error out of every row: the middle one of the ten beacons before and after it. They must come from the same run,
        because the clock can be set while the receiver is off, and from the same part of the log (see wrong_dates), because it can be
        set in a run, too. A row without a date of its own goes by the part of the beacon before it. A run without a beacon goes by the
        last three before it, or else by the first three after it. spare: the errors of another log, for one that has no beacon with a
        date at all. The date in a beacon itself is never taken for the time at which it was heard: anybody can write one."""
        self.heard, self.spare = [], [*spare]                         # heard: (GPS time, beacon)
        for i, (run, errors) in enumerate(zip(self.runs, self.ahead)):
            run.start, run.end = math.inf, -math.inf
            sides, n = [self.part[b] for _, b in run.rows if self.new(b)], 0
            before, after = ([s for some in part for _, s in some] for part in (self.ahead[:i], self.ahead[i:]))
            errors = [s for _, s in errors] or before[-3:] or after[:3] or self.spare or [0]
            for t, b in run.rows:
                if b is None:
                    continue
                side = sides[n if self.new(b) else max(0, n - 1)] if sides else None
                near = range(max(0, n - 10), min(len(sides), n + 11))
                t -= median([errors[k] for k in near if sides[k] == side] or errors)
                if self.dates(b):
                    n += self.new(b)
                    if abs(t - b.time) < 100:                         # it certainly ran when it heard this
                        run.start, run.end = min(run.start, b.time), max(run.end, b.time)
                self.heard.append((t, b))
                run.start, run.end = min(run.start, t), max(run.end, t)
            if run.rows:                                              # the first and the last row go by the three beacons next to them
                run.start = min(run.start, run.rows[0][0] - median(errors[:3]))
                run.end = max(run.end, run.rows[-1][0] - median(errors[-3:]))

    def newest(self):
        """How far this computer's clock is ahead now, by the last three beacons with a new date, or None if there is none. Somebody can
        have set it back, and then it shows for the second time what it showed before."""
        errors = [s for some in self.ahead for _, s in some]
        return median(errors[-3:]) if errors else None

    def shift(self, t):
        """How far this computer's clock was ahead of GPS time when it showed t."""
        for run, errors in zip(self.runs, self.ahead):
            times = [a for a, _ in run.rows]
            if errors and min(times) <= t <= max(times):
                break
        else:
            errors = [e for some in self.ahead for e in some]
        near = sorted(errors, key=lambda e: abs(e[0] - t))[:21]
        return median([s for _, s in near] or self.spare or [0.0])


def read_inbox(path, log=None, key=None, known=()):
    """{beacon: (first arrival, transmitted, route)}, the number of rows that cannot be used, the most seconds added to an arrival,
    the number of messages that are left out because their beacon is not ours by its seal, and the beacons that count although
    no seal proves them: see by_seal(), with the key of the flight and the beacons on the payload's card.

    What came over the web was dated by our own computer. If its clock was behind, by the receive log, that is added. Mail can
    come in another order than it was sent in, so an older beacon after a newer one is no copy here."""
    messages, bad, added, rows = {}, 0, 0, []
    for row in table(path):
        try:
            if row["result"] == "not_ours":
                continue
            t, sent, route, data = moment(row["received"]), moment(row["transmitted"]), row["route"], bytes.fromhex(row["data"])
            b = one_beacon(data)
            if row["result"] != "good" or b is None:
                raise ValueError
        except (ValueError, KeyError):
            bad += 1
            continue
        rows.append((t, sent, route, data, b))
    marks = by_seal(key, [(t, data, b) for t, _, _, data, b in rows], WAIT[1], known)
    for (t, sent, route, _, b), mark in zip(rows, marks):
        if mark == STRANGE:
            continue
        behind = -log.shift(t) if log and route == "web" else 0
        if behind > 0:
            t, added = t + behind, max(added, behind)
        messages[b] = min(messages.get(b, (t, sent, route)), (t, sent, route))
    unsure = {row[4] for row, mark in zip(rows, marks) if mark == UNSURE}
    unsure -= {row[4] for row, mark in zip(rows, marks) if mark in (OURS, LATE)}
    return messages, bad, added, marks.count(STRANGE), unsure
