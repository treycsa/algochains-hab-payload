"""Reads the receive log (receiver.py) and the satellite log (inbox.py). A row that cannot be read is counted and left out."""
import math
from collections import Counter
from dataclasses import dataclass, field
from statistics import median

import beacon
from beacon import FIX

REJECTED = "bad_crc", "no_crc", "not_ours"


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
    """The beacon in these bytes if they are exactly one with a right checksum, else None."""
    found = beacon.decode(data)[0] if len(data) == beacon.SIZE else []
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


@dataclass
class Run:
    """One time in which the receiver ran."""
    began: bool                                      # with a start row, and nothing unreadable came before that
    ended: bool = False                              # with a stop row
    rows: list = field(default_factory=list)         # (time by this computer's clock, beacon or None)
    start: float = math.inf                          # GPS time of the first and of the last row
    end: float = -math.inf


class Log:
    """One receive log."""

    def __init__(self, path):
        self.runs, self.rejected = [], Counter()
        self.broken = self.wrong = 0
        self.snr = {}                                # {beacon: how far its signal was above the noise in dB, or None}
        run, torn = None, False
        for row in table(path):
            try:
                t, result, data = moment(row["time"]), row["result"], bytes.fromhex(row["data"])
                if result not in ("start", "stop", "restart", "good", *REJECTED) or len(data) != int(row["size"] or 0):
                    raise ValueError(result)
            except (ValueError, KeyError):
                self.broken, torn = self.broken + 1, True
                continue
            if run is None:
                run = Run(result == "start" and not torn)
                self.runs.append(run)
            b, torn = one_beacon(data) if result == "good" else None, False
            run.rows.append((t, b))
            if b:
                self.snr[b] = reading(row.get("snr_db"))
            self.wrong += result == "good" and b is None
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
        """Where the GPS time jumps, and the counter goes on as this computer's clock does, a date is wrong. Where the clock jumps and the
        other two go on, somebody set it, and a new part of the log begins. Most dates in a part are right."""
        parts, out, old = [[]], {}, None
        for run in self.runs:
            for t, b in run.rows:
                if b and b.valid & FIX:
                    if old:
                        s, a, before = old
                        steps = b.counter - a.counter
                        if abs(b.time - a.time - (t - s)) > 40 and (steady(b.time - a.time, steps) or steps <= 0 and run is not before):
                            parts.append([])
                    parts[-1].append((t - b.time, b))
                    old = t, b, run
        for part in filter(None, parts):
            usual = median(error for error, _ in part)
            for (_, a), (error, b) in zip([part[0], *part], part):
                if abs(error - usual) > 1000:                         # one that repeats an old fix is less than a minute off
                    out[b] = goes_on(a, b)
        return out

    def set_clock(self, spare=()):
        """Take the clock's error out of every row: the middle one of the ten beacons before and after it. They must come from the same run,
        because the clock can be set while the receiver is off. A run without a beacon goes by the last three before it, or else by the
        first three after it. spare: the errors of another log, for one that has no beacon with a date at all."""
        self.heard, self.spare = [], [*spare]                         # heard: (GPS time, beacon)
        for i, (run, errors) in enumerate(zip(self.runs, self.ahead)):
            run.start, run.end = math.inf, -math.inf
            fixed, n = [b for _, b in run.rows if self.new(b)], 0
            before, after = ([s for some in part for _, s in some] for part in (self.ahead[:i], self.ahead[i:]))
            errors = [s for _, s in errors] or before[-3:] or after[:3] or self.spare or [0]
            for t, b in run.rows:
                if b is None:
                    continue
                t -= median(errors[max(0, n - 10) : n + 11] or errors)
                if self.dates(b):
                    # The clock can be set in a run, too. Then the GPS time of a beacon counts, if it fits that of the one before
                    # or after it.
                    if abs(t - b.time) > 40 and any(abs(b.time - a.time - 10 * (b.counter - a.counter)) < 40
                                                    for a in fixed[max(0, n - 1) : n + 2] if a != b):
                        t = b.time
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


def read_inbox(path, log=None):
    """{beacon: (first arrival, transmitted, route)}, the number of rows that cannot be used, and the most seconds added to an arrival.

    What came over the web was dated by our own computer. If its clock was behind, by the receive log, that is added."""
    messages, bad, added = {}, 0, 0
    for row in table(path):
        try:
            if row["result"] == "not_ours":
                continue
            t, sent, route, b = moment(row["received"]), moment(row["transmitted"]), row["route"], one_beacon(bytes.fromhex(row["data"]))
            if row["result"] != "good" or b is None:
                raise ValueError
        except (ValueError, KeyError):
            bad += 1
            continue
        behind = -log.shift(t) if log and route == "web" else 0
        if behind > 0:
            t, added = t + behind, max(added, behind)
        messages[b] = min(messages.get(b, (t, sent, route)), (t, sent, route))
    return messages, bad, added
