"""The launch-day countdown: every item is go or no-go by a rule fixed in advance. Standard library only.

python countdown.py NAME --radio RECEIVE_LOG.csv --inbox SATELLITE_LOG.csv --site-height METRES --battery-min VOLTS --key KEY_FILE
python countdown.py --check NAME.jsonl [SEAL]    check a flight record, and say which of its lines a seal belongs to. This seal is
                                                 a checksum, and is meant to be filmed. It is not the seal on a beacon (seal.py)
python countdown.py --paper                      print the list for the helpers

Two steps cannot be undone: the fill and the release. Each has a poll, which is go only when every item that it needs is go and
still good. Nothing overrides a no-go. After a crash start it again with the same NAME: all that it knows is in NAME.jsonl.
Run it on the computer that writes the receive log, because the clock check can only see the clock of that one.
It only reads the two logs, and it sends nothing. It has run with made-up logs only, never at a launch.
Only a beacon with the seal of this flight's key (--key) counts for the live checks: by_key(). The key is never written down.
"""
import argparse
import bisect
import collections
import functools
import math
import os
import pathlib
import queue
import re
import sqlite3
import sys
import threading
import time

import beacon
import packets
import seal
from flight_record import WHY, Record, check, show
from logs import OURS, WAIT, by_seal
from stats import MAX_PPM, ppm

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "analysis"))
from flight_budget import air, residuals  # noqa: E402

# PLAN is docs/MISSION_PLAN.md. "Ours" is a starting value of this program, because no document gives one.
NOW, MORNING, DAY = 300, 6 * 3600, 12 * 3600    # s that an answer stays good. Ours: wind changes in minutes, and nothing counts a day later
MOVED = 2 * 3600                                # s that T-0 may move until the answers in TIED are void. Ours
EARLY = {"fill": MOVED, "release": NOW}         # s from a poll that is go to T-0, at most. Ours
WIND, GUST = {1: 5, 2: 10}, {1: 8, 2: 10}       # mph by helpers. A gust stays under 8 with one, and may reach 10 with two. PLAN 4.3
SUMMER_KM, OTHER_KM = 200, 400                  # drift, May to September and the other months. PLAN G1
BEACONS, HEARD = 30, 27                         # 5 minutes with one every 10 s (supervisor.h), and 90% of them (PLAN 3.1)
FRESH = 30                                      # s: three missed beacons, as in supervisor.h
FIT = 5                                         # of a run's newest are asked if the next beacon fits. Ours: two odd ones decide nothing
APART = 8                                       # s between two beacons, at least, for a check to be go. Ours: the payload's are 10 s apart
TRIED = 20                                      # beacons back, whose runs are tried. Ours: so many fill the 10 s between two of ours
SITE_M = 50                                     # between the GPS height and --site-height. Ours
CLOCK = 10                                      # s between the clock and GPS time, or that it may be set back. Ours: one beacon
FAST = 60                                       # s: a clock that is further ahead makes every typed answer void, see fast(). Ours
MESSAGE = 900                                   # s: three satellite messages at one every 5 minutes (satellite.h)
RESTART = 900                                   # s without a restart. Ours: one every 5 minutes passes a look at 5 minutes
WINDOW, BELOW = 900, 25000                      # s with the radio station off (PLAN 3.2), and m: above it no gap is allowed (PLAN 3.1)
SHARE, CLIMB_SD, BURST_SD = 0.7, 0.61, 2500     # m/s and m, see cases()
TIMER_MAX = 240                                 # minutes, cutter.h
BAYS = 450                                      # g in all payload bays together, until T5 allows more. PLAN 4.1

RADIO_LOG = "time,result,size,rssi_dbm,snr_db,offset_hz,data"
INBOX_LOG = "received,route,momsn,transmitted,result,data"

BOTH, RELEASE = ("fill", "release"), ("release",)       # what the fill needs, the release still needs
TIED = ("airspace", "drift", "late burst", "landing", "recovery", "contact")        # these hold for one T-0 only
# They are asked in this order: what takes long comes first, and what gets old fast comes last.
Item = collections.namedtuple("Item", "name answer question go keep polls section")
ITEMS = [Item(*row) for row in (
    ("T-0", "time", "Planned release, local time (hh:mm)?", "no hold since, the fill within 2 hours of it, the release within 5 minutes",
     DAY, BOTH, "6.1"),
    ("tests", "tests", "Section 8 tests that have NOT passed (T3 T6, or none)?", "none, or waived with its risk",
     DAY, BOTH, "G1, 8"),
    ("rules", "yes", "Regulatory checklist of section 6 complete, every point?", "yes", DAY, BOTH, "G1, 6"),
    ("notam", "yes", "Notice and NOTAM filed 6-24 h before, T-0 within 30 min of their time?", "yes, given after the newest T-0",
     DAY, BOTH, "G1, 6.1"),
    ("permission", "yes", "Permission for this site, and to go in and recover?", "yes", DAY, BOTH, "6.4"),
    ("airspace", "yes", "Chart checked: path clear of controlled and military airspace, or agreed?", "yes", DAY, BOTH, "6.4"),
    ("osiris", "yes", "Osiris pre-flight: airspace, satellites, fire/weather, sanctions screen?", "yes", MORNING, BOTH, "4.3, 6.4"),
    ("helpers", "digit", "How many helpers here, without you, did the fill and release three times (T10)?", "at least 1",
     MORNING, BOTH, "4.3, 8"),
    ("drift", "number", "Forecast made last evening: 90th percentile of the drift, km (like 120)?",
     "at most 200 km May to September, 400 km other months", DAY, BOTH, "G1"),
    ("late burst", "number", "Same forecast, late burst and slow fall: drift, km (like 150)?",
     "same limit; it can stop a launch, never allow one", DAY, BOTH, "G1"),
    ("landing", "yes", "Today's landing area free of towns, highways, water, restricted airspace?", "yes", MORNING, BOTH, "4.3, 6.4"),
    ("recovery", "yes", "Recovery plan for that area? Off maintained roads it takes two helpers.", "yes", MORNING, BOTH, "G1, 4.3"),
    ("tracker", "yes", "Backup tracker seen live this morning on its own service, not our beacon?", "yes", MORNING, BOTH, "G1"),
    ("contact", "yes", "Contact at home reached, with the route and the time to raise the alarm?", "yes", MORNING, BOTH, "4.3"),
    ("window", "window", "Radio-off window declared?", "15 minutes between 25 km and the ground in the planned case", DAY, BOTH, "3.2"),
    ("key", "yes", "Seal key made after the last rehearsal, and never filmed or sent?", "yes", DAY, BOTH, "4.3"),
    ("bays", "whole", "What do all payload bays weigh together, grams (like 430)?", f"at most {BAYS} g on flight 1, until T5 allows more",
     DAY, BOTH, "4.1"),
    ("cut-down 1", "yes", "First cut-down set, on its own battery and its own trigger?", "yes", MORNING, BOTH, "4.1"),
    ("timer", "whole", "Second cut-down, the timer: set to how many minutes?", "from the planned burst to the planned landing",
     MORNING, BOTH, "4.1"),
    ("read back", "yes", "Helpers have read the whole list back to you?", "yes", MORNING, BOTH, "4.3"),
    ("anchor", "yes", "Balloon line tied to the ground anchor, not held by hand only?", "yes", MORNING, BOTH, "4.3"),
    ("neck lift", "yes", "Neck lift on the scale as planned?", "yes, after a fill poll that was go", MORNING, RELEASE, "FLIGHT_BUDGET 1"),
    ("pin", "yes", "Timer: pin in, off and on, single blinks, pull the pin. Two blinks now?",
     "yes, after the minutes were set, and no cut before the planned burst", MORNING, RELEASE, "4.1"),
    ("sky", "yes", "At most half the sky cloudy, sight over 5 miles, landing in daylight?", "yes", NOW, BOTH, "6.1"),
    ("wind", "number", "Steady wind now, mph (like 4.5)?", "at most 5 with one helper, 10 with two", NOW, BOTH, "4.3"),
    ("gusts", "number", "Strongest gust now, mph (like 7.5)?", "under 8 with one helper, at most 10 with two", NOW, BOTH, "4.3"),
    ("camera", "yes", "Payload camera recording?", "yes", NOW, RELEASE, "4.1"),
    ("clear", "yes", "Everybody clear of the balloon, the line and the payload?", "yes", NOW, RELEASE, "6.5"),
    ("radio", "live", "Beacons heard by radio in the last 5 minutes",
     f"{HEARD} of {BEACONS} by their counter, newest {FRESH} s old or less", 0, BOTH, "3.1"),
    ("restarts", "live", "Restarts of the payload's logger", "none for 15 minutes", 0, BOTH, "4.1"),
    ("memory card", "live", "Payload memory card", "took data for 5 minutes", 0, BOTH, "3.3"),
    ("fix", "live", "GPS fix and its height", f"within {SITE_M} m of --site-height", 0, BOTH, "4.1"),
    ("battery", "live", "Payload battery", "--battery-min or more", 0, BOTH, "4.1"),
    ("temperatures", "live", "Both temperature sensors", "both report", 0, BOTH, "4.1"),
    ("fpga", "live", "Flight FPGA", f"sequence rising, clock error below {MAX_PPM} ppm", 0, BOTH, "4.1"),
    ("satellite", "live", "Satellite message", "in the last 15 minutes, its bytes heard by radio in them too", 0, BOTH, "3.2"),
    ("clock", "live", "Clock of the computer that writes the receive log, against GPS time", f"{CLOCK} s apart or less", 0, BOTH, "3.2"),
)]
NAMED = {item.name: item for item in ITEMS}
PATTERNS = {"yes": "y|yes|n|no", "digit": r"\d", "whole": r"\d{1,4}", "number": r"\d{1,3}(\.\d+)?"}
HELP = """Enter   ask what is open           a number   ask that item
f       poll before the fill       r          poll before the release
h       hold, also at a question   l          list
n       note                       w          radio-off window
q       quit; the same NAME carries on
released   type it, then press Enter at the moment the balloon is let go
At a question: Enter = later, b = back"""


def log(path, header):
    """(time, bytes) for each good row. A line without its line end is still being written, and a damaged one is left out."""
    try:
        lines = pathlib.Path(path).read_bytes().decode("ascii", "replace").replace("\r", "").split("\n")[:-1]
    except OSError:
        return []
    names, out = header.split(","), []
    for line in lines[1:] if lines[:1] == [header] else ():
        row = dict(zip(names, line.split(",")))
        try:
            if row["result"] == "good":
                out.append((float(row[names[0]]), bytes.fromhex(row["data"])))
        except (KeyError, ValueError):
            pass
    return out


def by_key(rows, key):
    """What the seal says of each of these rows, [(time, bytes)]: see logs.by_seal(). Without a key all are ours, as before there
    were seals. With the key of the flight only those that are OURS count here, however long none of ours was heard: before the
    launch the payload stands beside the receiver, and one that has lost its key must not fly."""
    if key is None:
        return [OURS] * len(rows)
    whole = [beacon.one(raw) for _, raw in rows]
    marks = iter(by_seal(key, [(t, raw, one[0]) for (t, raw), one in zip(rows, whole) if one], WAIT[0]))
    return [next(marks) if one else None for one in whole]


def fits(run, at, b, ahead):
    """Whether the beacon `b`, heard at the time `at`, can be the next one of `run`. Its count is higher than the newest one's, and
    more than half of the run's newest five (FIT) agree with it. So one that fits a strange beacon before it, and not ours, starts a
    run of its own. It agrees with one of them if 10 s have passed for each count more, with up to 10 s less or 30 s more: the payload
    makes a beacon every 10 s and holds that rhythm (supervisor.c). And its GPS time is as far behind this computer's clock as that
    one's was, 40 s more or less: a GPS that reports nothing leaves the time up to 30 s old (supervisor.h). Where one of the two has
    no GPS time, the times are not compared."""
    newest = run[: -FIT - 1 : -1]
    if not newest or b.counter <= newest[0][1].counter:
        return False
    yes = 0
    for heard, old, was, _ in newest:
        late = at - heard - 10 * (b.counter - old.counter)
        yes += -CLOCK <= late <= FRESH and (None in (ahead, was) or abs(ahead - was) <= FRESH + CLOCK)
    return 2 * yes > len(newest)


def runs(rows):
    """(runs, how many came a second time) for the beacons in `rows`, [(time heard, bytes, time heard as the log has it)] from old to
    new. A run is a list of (time heard, beacon, how far its GPS time was behind that, time heard as the log has it). A beacon that
    fits no run begins one: the payload has started again, or somebody else sent it. The same bytes once more belong to no run,
    because the payload sends no beacon twice. Each is tried against the longest run and the runs of the 20 beacons before it (TRIED),
    not against all, so a flood of them cannot make this slow. Twenty fill the time between two of the payload's. Where more than
    that lie between two, its run can be cut, and the radio check is then no-go."""
    found, seen, twice, longest, last = [], set(), 0, [], collections.deque(maxlen=TRIED)
    for at, raw, t in rows:
        b = beacon.decode(raw)[0]
        if b and raw in seen:
            twice += 1
        elif b:
            seen.add(raw)
            ahead = at - b[0].time if b[0].valid & beacon.FIX else None
            run = next((r for r in {id(r): r for r in (longest, *reversed(last))}.values() if fits(r, at, b[0], ahead)), None)
            if run is None:
                run = []
                found.append(run)
            run.append((at, b[0], ahead, t))
            last.append(run)
            longest = max(longest, run, key=len)
    return found, twice


def live(options, now):
    """{item: (go, value, limit)}, measured from the two logs. What is not there is no-go.
    The longest run of beacons that still goes on decides. A check is go only if every beacon of that run from the last 30 s says so,
    and two of them were heard 8 s apart or more. Where they were not, the beacon before them is asked too, if it is a minute old at
    most. So one beacon alone turns nothing to go, whoever sent it, and two in one burst do not either. The newest beacon is not
    counted for the radio check: the 30 counts before its own are. While a beacon of another run is fresh, nobody can tell a payload
    that has started again from a stranger, and the restarts and the clock are no-go.
    Where a row is newer than the row after it, somebody set this computer's clock back between the two: no sender can do that. The
    step is taken out of the times before it, with the 10 s that the payload lets pass from one beacon to the next. So a clock that
    is set back cuts no run and makes no old beacon new. One that is set forward by more than 30 s cuts the run: after a silence as
    long, nobody can tell the payload's next beacon from a stranger's.
    What this does not catch without the key of the flight: one with the payload's next count, sent before the payload's own,
    joins its run. It can turn a check to no-go, and the payload's own beacon then counts as one of another run for 30 s. One with
    a count that this receiver missed, sent at the time that fits, is counted for the radio check like the payload's own: 26 of 30
    become 27 (test_a_missed_count_that_somebody_else_sends). A sender who covers every beacon of the payload with one of his own
    is not noticed. And while no beacon of the payload is heard, a stranger's run is taken for it.
    With that key (--key) only a beacon that carries its seal is taken, and no copy that comes after a newer one: by_key(). The
    others are counted in the radio check's value. Then none of this is left, but what logs.by_seal() names stays open."""
    radio = log(options.radio, RADIO_LOG)
    rows, known, step, after, left = [], set(), 0.0, math.inf, 0
    for (t, raw), mark in zip(reversed(radio), reversed(by_key(radio, getattr(options, "key", None)))):
        if t > after:
            step += t - after + 10
        after = t
        if not -CLOCK <= now - t + step <= MESSAGE:
            break                       # too old. Or newer than now: the clock was set back since, and no age is known
        if mark != OURS:
            left += now - t + step <= 10 * BEACONS + 10                 # heard in the last five minutes, and counted for nothing
            continue
        known.add(raw)                  # an old beacon that comes late does not show that the modem works
        if now - t + step <= 10 * BEACONS + 10:                         # 30 counts and the newest one
            rows.append((t - step, raw, t))
    found, twice = runs(rows[::-1])
    going = [run for run in found if now - run[-1][0] <= FRESH and run[-1][0] == run[-1][3]]         # heard since the clock was set
    best = max(going, key=len) if going else max(found, key=lambda run: run[-1][0], default=[])       # of two as long, the older one
    heard, fresh = best[::-1], bool(going)
    other = sorted(now - one[0] for run in found if run is not best for one in run)
    near = fresh and bool(other) and other[0] <= FRESH
    n = sum(now - one[0] <= FRESH for one in heard) if fresh else 0
    while 0 < n < len(heard) and heard[0][0] - heard[n - 1][0] < APART and now - heard[n][0] <= 2 * FRESH:
        n += 1                          # after two or three that were missed, the beacon before them is asked too
    late = heard[:n]
    both = n > 1 and late[0][0] - late[-1][0] >= APART
    few = "" if both or not fresh else "one beacon so far" if n < 2 else "beacons too close"
    b = heard[0][1] if fresh else beacon.Beacon()               # no valid bit is set in this one, so all but the satellite fail
    count = sum(b.counter - BEACONS <= one[1].counter < b.counter for one in heard) if fresh else 0
    rising = all(new[1].fpga_seq > old[1].fpga_seq for new, old in zip(heard, heard[1:BEACONS]))     # one alone shows nothing: `few`
    ages = [now - t for t, raw in log(options.inbox, INBOX_LOG) if raw in known and -CLOCK <= now - t <= MESSAGE]   # its own clock
    full = sum(not one[1].valid & beacon.CARD for one in heard[:BEACONS])
    both_bits, strange = beacon.OUTSIDE | beacon.BOARD, "a beacon of another run"
    nothing = "not reported" if fresh else "no fresh beacon" if os.path.exists(options.radio) else "no such log"

    def got(x, bits, text):
        return text if x.valid & bits == bits else nothing

    def of_all(judge):
        """(go, value) from the beacons that are asked: that of the newest one that is no-go, or else that of the newest."""
        judged = [judge(one[1]) for one in late] or [judge(b)]
        go, value = next((one for one in judged if not one[0]), judged[0])
        return (False, few) if go and few else (bool(go), value)

    def fix(x):
        return x.valid & beacon.FIX and abs(x.alt_cm / 100 - options.site_height) <= SITE_M, got(x, beacon.FIX, f"{x.alt_cm / 100:.0f} m")

    def battery(x):
        volts = x.battery_mv / 1000
        return x.valid & beacon.BATTERY and volts >= options.battery_min, got(x, beacon.BATTERY, f"{volts:g} V")

    def warm(x):
        return x.valid & both_bits == both_bits, got(x, both_bits, f"{x.outside_cc / 100:g} C outside, {x.board_cc / 100:g} C on the board")

    def fpga(x):
        error = ppm(packets.Record(x.fpga_flags, x.fpga_seq, 0, x.fpga_interval)) if x.valid & beacon.FPGA else None
        return (rising and error is not None and round(abs(error), 3) < MAX_PPM,        # rounded: a float at the limit can lie below it
                got(x, beacon.FPGA, "no clock reading" if error is None else f"{error:.1f} ppm"))

    def clock():
        """(go, value). Only beacons that were heard since the clock was last set back say how it goes now. The value stands alone
        only if those that are asked all have a GPS time and all say go, or all say no-go: it is the smallest of them then. For
        no-go the radio check has to be go as well, 27 of the run's newest 31 beacons have to carry a GPS time that lies 40 s from
        that value at most, and none may lie further from it. Before that, too few beacons say so to believe them rather than this
        computer's clock, and one without a GPS time says nothing. A value over a minute needs more: each of those GPS times has
        to read over a minute too. The beacons that are asked can be two rows of anybody's, and dated 40 s further back than the
        payload's they carried a clock that was 25 s fast over the minute. fast() goes by a value that stands alone."""
        since = [(bool(x.valid & beacon.FIX), abs(t - x.time), t - x.time, at) for at, x, _, t in late if at == t]
        if few or len(since) < 2 or since[0][3] - since[-1][3] < APART:
            return False, few or nothing if not since else few or "set a moment ago"
        said = [f"{lag:+.0f} s" if fix else nothing for fix, _, lag, _ in since]
        if all(fix for fix, _, _, _ in since) and len({off <= CLOCK for _, off, _, _ in since}) == 1:
            _, off, lag, _ = min(since)
            lags = [t - x.time for at, x, _, t in heard[: BEACONS + 1] if x.valid & beacon.FIX and at == t]
            far = [f"{one:+.0f} s" for one in lags if abs(one - lag) > FRESH + CLOCK or round(one) <= FAST < round(lag)]
            few_say_so = min(count, len(lags) - len(far)) < HEARD
            return off <= CLOCK, f"{lag:+.0f} s" + ("" if off <= CLOCK else f", by fewer than {HEARD} beacons" if few_say_so else
                                                   f", {far[0]} in a beacon before" if far else "")
        odd = next((i for i, value in enumerate(said) if value != said[0]), 0)
        return False, said[0] + (f", {said[odd]} in {'the beacon' if odd == 1 else 'a beacon'} before" if odd else "")

    return {
        "radio": (count >= HEARD, f"{count} of {BEACONS}" + (f", newest {now - heard[0][0]:.0f} s old" if heard else "")
                  + f", {len(other)} of another run" * bool(other) + f", {twice} heard twice" * bool(twice)
                  + f", {left} not ours by the seal" * bool(left), f"at least {HEARD}"),
        "restarts": (10 * b.counter >= RESTART and both and not near, f"{strange} {max(0, other[0]):.0f} s ago" if near else
                     nothing if not fresh else few or f"none for {b.counter // 6} min", "none for 15 minutes"),
        "memory card": (fresh and both and not full, nothing if not fresh else
                        f"took no data in {full} of {len(heard[:BEACONS])} beacons" if full else few or "takes data",
                        "took data for 5 minutes"),
        "fix": (*of_all(fix), f"{options.site_height:g} m, {SITE_M} m more or less"),
        "battery": (*of_all(battery), f"at least {options.battery_min:g} V"),
        "temperatures": (*of_all(warm), "both report"),
        "fpga": (*of_all(fpga), f"sequence rising, below {MAX_PPM} ppm"),
        "satellite": (bool(ages), f"{min(ages):.0f} s ago" if ages else "none" if os.path.exists(options.inbox) else "no such log",
                      "by satellite and by radio within 15 minutes"),
        "clock": (*((False, f"not judged: {strange}") if near else clock()), f"{CLOCK} s apart or less"),
    }


@functools.lru_cache
def fall(climb, burst, land, ground):
    """(seconds after release, height) from the burst to the ground, every 10 m. `land` is the speed at 1,500 m, and thin air makes it
    faster, as in DRIFT_STUDY. The ground is as high as the site."""
    t, steps, speed = (burst - ground) / climb, math.ceil((burst - ground) / 10), land * math.sqrt(air(1500))
    path, step = [(t, burst)], (burst - ground) / steps
    for i in range(steps):
        t += step * math.sqrt(air(burst - (i + 0.5) * step)) / speed
        path.append((t, burst - (i + 1) * step))
    return path


def cases(climb, burst, land, ground):
    """The fall after an early, the planned and a late burst. 23 past flights missed their computed climb by 0.61 m/s and their burst by
    2.5 km (one standard deviation, FLIGHT_BUDGET section 3). Both errors at once count 0.7 each, one over the root of two, because two
    independent ones are seldom large together. It is no guarantee: window() says how many of those 23 would have missed."""
    return [fall(climb + k * SHARE * CLIMB_SD, burst - k * SHARE * BURST_SD, land, ground) for k in (1, 0, -1)]


def below_25_km(path):
    return next(t for t, height in path if height <= BELOW)


def misses(start, falls):
    """What is wrong with a window from `start` in each of the three cases, "" where it fits."""
    return ["it is still above 25 km at the start" if start < below_25_km(path) else
            "it has landed before the end" if start + WINDOW > path[-1][0] else "" for path in falls]


def propose(falls):
    """The start halfway through the time that fits all three cases, or only the planned one. On a full minute if there is one."""
    for some in (falls, falls[1:2]):
        low, high = max(map(below_25_km, some)), min(path[-1][0] for path in some) - WINDOW
        if low <= high:
            break
    start = 60 * round((low + high) / 120)
    return start if low <= start <= high else round((low + high) / 2)


def number(text):
    return float(text) if "." in text else int(text)


def plus(seconds):
    return f"T+{seconds // 60:.0f} min" + (f" {seconds % 60:.0f} s" if seconds % 60 >= 1 else "")


def local(t, form="%H:%M"):
    return time.strftime(form, time.localtime(t))


def verdict(name, go, why):
    return f"{'GO' if go else 'NO-GO':5}  {name}: {why}"


def newest(entries, kind, **match):
    """The first entry of a kind, or None. It is the newest where the entries run from new to old."""
    return next((e for e in entries if e["kind"] == kind and all(e[k] == v for k, v in match.items())), None)


def cut(entries):
    """When the timer cuts, or None. It runs from the pin until it is reset, and question() takes a no only after a reset."""
    pin, timer = newest(entries, "check", item="pin"), newest(entries, "check", item="timer")
    return pin["time"] + 60 * timer["value"] if pin and pin["value"] == "yes" and timer else None


def fast(clock):
    """Whether the value of the clock check is over a minute ahead, and says nothing else. live() writes it so only if every beacon
    that is asked finds that, in a run that passes the radio check, in which 27 or more of the newest 31 beacons carry a GPS time of
    their own, and each of those lies within 40 s of the value and reads over a minute too. Up to 30 s can be a GPS that has lost
    its fix (supervisor.h). A sender can still make this true if those 27 are his and none of the 31 is one of the payload's with a
    GPS time. That needs minutes in which the payload is not heard or has no fix: a beacon carries no key yet. And he can keep it
    from being true: one row of his that reads a minute or less, within 40 s of the value, does so while it is one of the 31."""
    found = re.fullmatch(r"\+(\d+) s", clock)
    return bool(found) and int(found[1]) > FAST


class Back(Exception):
    """A command was typed at a question."""


class Countdown:
    def __init__(self, record, options, read, say, clock=time.time, steady=time.monotonic):
        self.record, self.options, self.read, self.say, self.clock, self.steady = record, options, read, say, clock, steady
        self.last, self.shown, poll = (clock(), steady()), None, newest(reversed(record.entries), "poll")
        self.go = poll["name"] if poll and poll["state"] == "go" else ""        # tick() watches this go until it is over

    def counting(self, now, until=math.inf):
        """The entries up to the time `until` that count, from new to old. It ends where the clock was set back or was found to be fast,
        because the ages before that are not known."""
        after = now
        for e in reversed(self.record.entries):
            if e["time"] > after + CLOCK or e.get("item") == "clock" and fast(e["value"]):
                return
            after = e["time"]
            if after <= until:
                yield e

    def answer(self, name, now):
        return newest(self.counting(now), "check", item=name)

    def filled(self, at, now):
        """Whether the newest fill poll before the time `at` was go."""
        poll = newest(self.counting(now, at), "poll", name="fill")
        return bool(poll) and poll["state"] == "go" and at - poll["time"] <= DAY

    def rule(self, item, value, at, now):
        """(go, limit in words) for an answer from the time `at`, by what the others say now: a helper who leaves makes the wind no-go."""
        name, t0, plan = item.name, newest(self.counting(now), "t0"), newest(self.counting(now), "plan")
        words = item.go.removeprefix("yes, ")
        if value == "no":
            return False, words
        if name == "T-0":
            if next(e["kind"] for e in self.counting(now) if e["kind"] in ("hold", "t0")) == "hold":
                return False, "HOLD, a new T-0 ends it"
            left = t0["at"] - now
            return left >= -NOW, f"T-{max(0, left) / 60:.0f} min" if left >= -NOW else "it has passed"
        if name in ("notam", *TIED) and not t0:
            return False, "T-0 first"
        if name == "notam":
            return t0["time"] <= at, words
        if name in TIED:
            then = newest(self.counting(now, at), "t0")
            if not then or abs(t0["at"] - then["at"]) > MOVED:
                return False, "answered for a T-0 more than 2 h away"
        if name == "helpers":
            return value >= 1, words
        if name == "bays":
            return value <= BAYS, words
        if name in ("drift", "late burst"):
            most = SUMMER_KM if 5 <= time.localtime(t0["at"]).tm_mon <= 9 else OTHER_KM
            return 1 <= value <= most, f"1 to {most} km in the month of T-0"
        if name in ("wind", "gusts"):
            helpers, wind = self.answer("helpers", now), self.answer("wind", now)
            crew = min(helpers["value"], 2) if helpers else 0
            if not crew:
                return False, "no helper, no flight"
            who = "with 1 helper" if crew == 1 else "with 2 helpers"
            if name == "wind":
                return value <= WIND[crew], f"at most {WIND[crew]} mph {who}"
            if not wind:
                return False, "steady wind first"
            low, most = (value < GUST[1], "under") if crew == 1 else (value <= GUST[2], "at most")
            return low and value >= wind["value"], f"{most} {GUST[crew]} mph {who}, not below the wind"
        if name == "neck lift":
            return self.filled(at, now), words
        if name in ("window", "timer", "pin"):
            if not plan:
                return False, "window first"
            if plan["ground_m"] != self.options.site_height:
                return False, f"for a {plan['ground_m']:g} m site, type w"
            if name == "window":
                return True, "declared before the release"
            early, planned, late = cases(plan["climb_m_s"], plan["burst_m"], plan["land_m_s"], plan["ground_m"])
            burst, land = planned[0][0], planned[-1][0]
            if name == "timer":
                first, last = math.ceil(burst / 60), min(int(land // 60), TIMER_MAX)
                go = first <= value <= last
                words = ("before the burst in the late case" if go and 60 * value < late[0][0] else
                         "after the landing in the early case" if go and 60 * value > early[-1][0] else "planned burst to planned landing")
                return go, f"{first} to {last} min, {words}"
            timer = self.answer("timer", now)
            if not timer or timer["time"] > at:
                return False, "pulled before the minutes were set"
            spare = at + 60 * timer["value"] - now - burst      # s from the planned burst to the cut, if it were released now
            side = "after" if spare >= 0 else "before"
            return spare >= 0, f"runs since {local(at)}, cuts {abs(spare) / 60:.0f} min {side} the planned burst"
        return True, words

    def judge(self, item, now, measured):
        """(go, value and limit in words) for an item as it stands now."""
        if item.answer == "live":
            go, value, limit = measured[item.name]
        else:
            e = self.answer(item.name, now)
            if not e:
                return False, "not answered"
            if now - e["time"] > item.keep:
                return False, f"the answer is too old, {(now - e['time']) / 60:.0f} min"
            value = e["value"]
            go, limit = self.rule(item, value, e["time"], now) if e["state"] == "go" else (False, e["limit"])
        return go, value if limit == "yes" or value == "no" else f"{value} ({limit})"

    def measure(self, now, poll=False):
        """The live checks. They are written down for a poll, and when the clock is fast, because counting() has to know that."""
        measured = live(self.options, now)
        ahead = fast(measured["clock"][1])
        for item, (go, value, limit) in measured.items() if poll or ahead else ():
            self.record.add(now, "check", item=item, state="go" if go else "no-go", value=value, limit=limit, note="")
        if ahead:
            self.say("THE CLOCK IS FAST. Set it first: no answer from before that counts.")
        return measured

    def open(self, poll, now, measured=None):
        """{item: why} for everything that is not go now and that this poll needs."""
        measured, t0 = measured or self.measure(now), newest(self.counting(now), "t0")
        found = {item.name: self.judge(item, now, measured) for item in ITEMS if poll in item.polls}
        if found["T-0"][0] and now < t0["at"] - EARLY[poll]:
            found["T-0"] = False, f"too early, it is in {(t0['at'] - now) / 60:.0f} min. To go now set a new one"
        return {name: why for name, (go, why) in found.items() if not go}

    def answered(self, now, item, value, go, limit, note=""):
        self.record.add(now, "check", item=item.name, state="go" if go else "no-go", value=value, limit=limit, note=note)
        self.say("\n  ".join([verdict(item.name, *self.judge(item, now, self.measure(now))), *filter(None, note.split("; "))]))

    def poll(self, name, now):
        """Write down whether a poll is go, and what it goes by. Returns what is not go, and the live checks."""
        measured = self.measure(now, poll=True)
        left = self.open(name, now, measured)
        self.record.add(now, "poll", name=name, state="no-go" if left else "go", open=list(left))
        self.go = "" if left else name
        return left, measured

    def decide(self, name, now):
        left, measured = self.poll(name, now)
        if left:
            self.tell(f"{name.upper()} POLL: NO-GO. Do not {name}.", left)
        else:
            lasts = bisect.bisect(range(NOW + 1), False, key=lambda s: bool(self.open(name, now + s, measured))) - 1
            self.say(f"{name.upper()} POLL: GO. It lasts {lasts} s at most, then poll again.")

    def tell(self, title, left):
        self.say("\n".join([title, *(verdict(name, False, why) for name, why in left.items())]))

    def seal(self, why=WHY):
        self.say(f"RECORD SEAL  {show(self.record.seal)}\nSend it to the contact at home now, or film it.\n{why}")

    def line(self):
        """The next typed line. While nobody types, the clock is looked after."""
        while (line := self.read()) is None:
            self.tick()
        return line.strip()

    def ask(self, question, pattern):
        """What was typed, once it fits the pattern, or None for an empty line. Everything else is asked again."""
        while True:
            self.say(question)
            asked, line = self.steady(), self.line()
            if line.lower() in ("b", "q", "h", "hold", "released"):
                raise Back(line.lower())
            if self.steady() - asked < 0.5:
                self.say("Typed too fast, it does not count.")      # a key that is hit twice must not answer the next question
            elif not line:
                return None
            elif re.fullmatch(pattern, line, re.I):
                return line
            else:
                self.say("Not understood.")

    def yes(self, question):
        return (self.ask(question + " (y/n)", PATTERNS["yes"]) or "n")[0] in "yY"

    def question(self, item):
        """Ask one item and write down the answer."""
        if item.answer in ("time", "tests", "window"):
            return {"time": self.set_t0, "tests": self.tests, "window": self.window}[item.answer](item)
        now = self.clock()
        if item.answer == "live":
            return self.say(verdict(item.name, *self.judge(item, now, self.measure(now))) + "\nThis is measured, not asked.")
        pin = newest(reversed(self.record.entries), "check", item="pin")
        if item.name == "pin" and pin and pin["value"] == "yes":        # it still blinks twice, so a second yes alone would say nothing
            if not self.yes(f"It runs since {local(pin['time'])}. Was it reset: pin in, off and on, single blinks?"):
                return self.say(verdict("pin", *self.judge(item, now, {})))
        text = self.ask(item.question + " (y/n)" * (item.answer == "yes"), PATTERNS[item.answer])
        if text:
            now, value = self.clock(), {"y": "yes", "n": "no"}.get(text[0].lower()) or number(text)
            self.answered(now, item, value, *self.rule(item, value, now, now))

    def set_t0(self, item):
        text = self.ask(item.question, r"([01]?\d|2[0-3]):[0-5]\d")
        if text:
            now = self.clock()
            day, (hour, minute) = time.localtime(now), map(int, text.split(":"))
            today, tomorrow = (time.mktime((day.tm_year, day.tm_mon, day.tm_mday + n, hour, minute, 0, 0, 0, -1)) for n in (0, 1))
            at = today if today > now else tomorrow
            self.record.add(now, "t0", at=at)
            self.answered(now, item, local(at, "%a %d %b %H:%M"), True, item.go)

    def tests(self, item):
        text = self.ask(item.question, r"none|T?([1-9]|10)([ ,]+T?([1-9]|10))*")
        if text:
            risks = {f"T{n}": self.ask(f"T{n} is not passed. To waive it, type the risk in words. Enter = not waived.", r"\S+ .*\S")
                     for n in sorted({int(n) for n in re.findall(r"\d+", text)})}
            self.answered(self.clock(), item, " ".join(risks) or "none", all(risks.values()), item.go,
                          "; ".join(f"{name}: {risk or 'not waived'}" for name, risk in risks.items()))

    def window(self, item):
        """Work the fall out for three cases and declare when the radio station is off."""
        numbers = []
        for text, pattern in (("Planned climb, m/s (like 5.0)?", r"[2-9](\.\d+)?"),     # below 2 m/s the timer ends before the burst
                              ("Planned burst, m above the sea (like 32000)?", r"\d{5}"),
                              ("Planned landing speed at 1,500 m, m/s (like 4.5)?", r"[1-9](\.\d+)?")):
            typed = self.ask(text, pattern)
            if not typed:
                return
            numbers.append(number(typed))
        climb, burst, land = numbers
        if burst + SHARE * BURST_SD > 47000:
            return self.say("REFUSED: the late case is above 47 km, where the air model ends.")
        ground, names = self.options.site_height, ("early", "planned", "late")
        falls = cases(climb, burst, land, ground)
        proposal = propose(falls)
        past = [fall(climb + dv, min(burst + dh, 47000), land, ground) for *_, dv, dh in residuals()]
        self.say("\n".join([
            "Minutes after release   burst  25 km  ground",
            *(f"  {name:20}{path[0][0] / 60:7.0f}{below_25_km(path) / 60:7.0f}{path[-1][0] / 60:8.0f}" for name, path in zip(names, falls)),
            f"Early and late are {SHARE} of the scatter of {len(past)} past flights: {CLIMB_SD} m/s of climb",
            f"and {BURST_SD} m of burst height (FLIGHT_BUDGET section 3). It is no guarantee:",
            f"with the errors of those {len(past)} flights {sum(map(bool, misses(proposal, past)))} would have missed this window.",
            *(["No window fits all three. This is the middle of the planned fall:"] if any(misses(proposal, falls)) else []),
            f"Receiver off from {plus(proposal)} to {plus(proposal + WINDOW)}."]))
        while True:
            typed = self.ask("y = take it, or type another start in minutes. Enter = later.", r"y|yes|\d{2,3}")
            if not typed:
                return
            start = 60 * int(typed) if typed.isdecimal() else proposal
            wrong = misses(start, falls)
            if not wrong[1]:
                break
            self.say(f"REFUSED: in the planned case {wrong[1]}.")
        note = "; ".join(f"{name} case: {why}" for name, why in zip(names, wrong) if why)
        heights = [10 * round(next(height for t, height in falls[1] if t >= s) / 10) for s in (start, start + WINDOW)]
        now, released = self.clock(), newest(self.record.entries, "release")
        self.record.add(now, "plan", climb_m_s=climb, burst_m=burst, land_m_s=land, ground_m=ground)
        self.record.add(now, "window", start_s=start, end_s=start + WINDOW, from_m=heights[0], to_m=heights[1])
        self.answered(now, item, f"{plus(start)} to {plus(start + WINDOW)}", not released, "declared before the release", note)
        self.say(f"In the planned fall that is from {heights[0]} down to {heights[1]} m."
                 + "\nIt is written down, but the one from before the release still counts." * bool(released))
        self.seal()

    def questions(self):
        """Ask all that is open for the next poll. The pin waits until the fill was go, because it starts the timer."""
        poll = "release" if self.filled(self.clock(), self.clock()) else "fill"
        for item in ITEMS:
            if poll in item.polls and item.answer != "live" and not self.judge(item, self.clock(), {})[0]:
                self.question(item)
        left = self.open(poll, self.clock())
        self.tell(f"Still open for the {poll}:" if left else f"All go. Type {poll[0]} for the {poll} poll.", left)

    def release(self, now):
        self.record.add(now, "release")     # first, so that no broken check keeps it out and nothing comes between the last seal and it
        left, _ = self.poll("release", now)
        self.tell(f"RELEASED {local(now, '%H:%M:%S')}. T+ counts from here. Tell air traffic control the time now.\n"
                  f"The poll was {'NO-GO:' if left else 'GO.'}", left)
        self.seal("It fixes the time of the release. What was decided before it is proved only\nby a seal that was sent before it.")

    def orders(self, now, release):
        """What to do now, by the window and the timer from before the first release. A restart works it out again."""
        entries = self.record.entries
        before = entries[: entries.index(newest(entries, "release"))][::-1]
        t, window, due = now - release["time"], newest(before, "window"), cut(before)
        if not window:
            text = "Receiver ON: no window was declared before the release."
        elif t < window["start_s"]:
            text = f"Receiver ON until {plus(window['start_s'])}."
        elif t < window["end_s"]:       # only the clock is known here, and a late burst or a dead modem would make the radio the only link
            text = (f"STOP THE RECEIVER until {plus(window['end_s'])}, but only if it has fallen"
                    "\nbelow 25 km and satellite messages arrive. If not, leave it on.")
        else:
            text = "START THE RECEIVER once it was off for 15 full minutes: less does\nnot count. Then it stays on to the end."
        if due:
            text += f"\nTimer cuts at T+{(due - release['time']) / 60:.0f} min." if now < due else "\nThe cut-down timer is due."
        return text

    def tick(self):
        now, steady = self.clock(), self.steady()
        jump, self.last = now - self.last[0] - (steady - self.last[1]), (now, steady)
        release, due = newest(reversed(self.record.entries), "release"), cut(self.record.entries[::-1])
        if abs(jump) > 1:       # one note with the old time and one with the new, so that a step back shows in the record for good
            self.record.add(now - jump, "note", text="here the clock of this computer was set, or it slept")
            self.record.add(now, "note", text=f"the clock jumped by {jump:+.0f} s")
            self.say(f"THE CLOCK JUMPED BY {jump:+.0f} s.\n" + (
                "If somebody set it, T+ and the receiver times are now off by as much." if release else
                f"After a step back of more than {CLOCK} s every answer is asked again."))
        if release:
            shown = self.orders(now, release), int((now - release["time"]) // 60)
            if shown != self.shown:
                self.say(f"T+{shown[1]} min  {shown[0]}" + "\a" * (self.shown is not None and shown[0] != self.shown[0]))
                self.shown = shown
            return
        left = self.open(self.go, now) if self.go else {}
        if left:
            self.tell("THE FILL GO IS OVER. If no gas flows yet, do not start it." if self.go == "fill" else
                      "THE GO IS OVER. Do not release.", left)
            self.go = ""
        shown = "timer", int((due - now) // 60) if due else None
        if shown != self.shown and shown[1] in range(10):
            self.say(f"THE TIMER CUTS IN {shown[1]} MIN, still on the ground. Pin in, and switch it off.\a")
            self.shown = shown

    def do(self, command):
        now, released = self.clock(), newest(reversed(self.record.entries), "release")
        if command == "released":
            if not released or self.yes(f"T+ counts from {local(released['time'], '%H:%M:%S')}. Was that typed too early?"):
                self.release(now)
        elif command == "n":
            text = self.ask("Note:", ".+")
            if text:
                self.record.add(self.clock(), "note", text=text)
        elif command == "w":
            self.window(NAMED["window"])
        elif released:
            self.say("After the release: n = note, w = window, q = quit,\nreleased = the last one was too early, count from now")
        elif command == "":
            self.questions()
        elif command == "f":
            self.decide("fill", now)
        elif command == "r":
            self.decide("release", now)
            self.seal()
            if self.go:
                self.say("Type  released  now, and press Enter at the moment the balloon is let go.")
        elif command in ("h", "hold"):
            self.record.add(now, "hold", reason="not given")        # at once, because nobody may have the time to type a reason
            reason = self.ask("HOLD. Why? Enter = no reason.", ".+")
            if reason:
                self.record.add(self.clock(), "hold", reason=reason)
        elif command == "l":
            measured = self.measure(now)
            rows = [(self.judge(item, now, measured), f"{n:2} ", item.name) for n, item in enumerate(ITEMS, 1)]
            for (go, why), n, name in sorted(rows, key=lambda r: not r[0][0]):      # no-go last, because the top scrolls away
                self.say(n + verdict(name, go, why))
        elif command.isdecimal() and 1 <= int(command) <= len(ITEMS):
            self.question(ITEMS[int(command) - 1])
        elif command != "b":
            self.say(HELP)

    def run(self):
        self.say("This record may be published. Type no names and no places.")
        limits = f"battery at least {self.options.battery_min:g} V, site at {self.options.site_height:g} m"
        self.record.add(self.clock(), "note", text=f"started, {limits}")
        command = "l"
        while command != "q":
            try:
                self.do(command)
                if not newest(self.record.entries, "release"):
                    self.say(f"[T-0: {self.judge(ITEMS[0], self.clock(), {})[1]}]\n"
                             "Enter = questions, f = fill poll, r = release poll, ? = help")
                command = self.line().lower()
            except Back as back:
                command = back.args[0]


def keyboard():
    """A function that returns the next typed line, or None after a second without one, so that the count goes on."""
    lines = queue.Queue()

    def wait():
        for line in open(0, errors="backslashreplace", closefd=False):      # sys.stdin, held by a thread, would disturb the end of Python
            lines.put(line)
        lines.put("q")

    def read():
        try:
            return lines.get(timeout=1)
        except queue.Empty:
            return None

    threading.Thread(target=wait, daemon=True).start()
    return read


def paper():
    print("Every item has to be GO, with an answer that is not too old. Nobody can overrule a NO-GO.")
    for poll, title in (("fill", "BEFORE THE FILL. The helium cannot be put back."),
                        ("release", "BEFORE THE RELEASE. Also ask again what has got old since the fill.")):
        print(f"\n{title}\n")
        for n, item in enumerate(ITEMS, 1):
            if item.polls[0] == poll or poll == "release" and item.keep <= NOW:
                keep = f"{item.keep // 3600} h" if item.keep >= 3600 else f"{item.keep // 60} min"
                print(f"[ ] {n:2} {item.question}\n       GO: {item.go}\n       plan {item.section}; "
                      + ("measured by the program" if item.answer == "live" else f"good for {keep}"))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("name", metavar="NAME", nargs="?")
    parser.add_argument("--radio", metavar="RECEIVE_LOG.csv")
    parser.add_argument("--inbox", metavar="SATELLITE_LOG.csv")
    parser.add_argument("--site-height", type=float, metavar="METRES")
    parser.add_argument("--battery-min", type=float, metavar="VOLTS")
    parser.add_argument("--key", type=seal.load, metavar="KEY_FILE")
    parser.add_argument("--check", nargs="+", metavar=("NAME.jsonl", "SEAL"))
    parser.add_argument("--paper", action="store_true")
    options = parser.parse_args()
    sys.stdout.reconfigure(errors="backslashreplace")       # a typed note may hold a character that this console cannot show
    if options.paper:
        return paper()
    if options.check:
        try:
            sys.exit(check(options.check[0], "".join(options.check[1:])))
        except OSError as error:
            sys.exit(str(error))
    if None in (options.name, options.radio, options.inbox, options.site_height, options.battery_min, options.key):
        parser.error("NAME, --radio, --inbox, --site-height, --battery-min and --key are all needed: there are no defaults")
    path = options.name.removesuffix(".jsonl") + ".jsonl"
    lock = sqlite3.connect(path + ".lock", timeout=0)       # an empty file. The system frees the lock when the program ends or crashes
    try:
        lock.execute("BEGIN EXCLUSIVE")
    except sqlite3.OperationalError:
        sys.exit(f"Another countdown runs on {path}. Use that one.")
    try:
        Countdown(Record(path, time.time()), options, keyboard(), functools.partial(print, flush=True)).run()
    except KeyboardInterrupt:
        pass
    print(f"The record is {path}. The same NAME carries on with it.")


if __name__ == "__main__":
    main()
