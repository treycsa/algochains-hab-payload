"""The flight as far as the logs know it, for the dashboard. The marks are those of score.py, applied to the flight so far.

A log can hold anything after a crash or a full disk, so what cannot be read is left out here and never stops the page.
"""
import copy
import datetime
import math
import time
from statistics import median

import beacon
import countdown
import predict
import score
from places import seen
from stats import beacon_figures

NUMBERS = {"release": ["time"], "t0": ["at"], "hold": [], "window": ["start_s", "end_s"], "check pin": ["time"], "check timer": ["value"],
           "plan": ["climb_m_s", "burst_m", "land_m_s", "ground_m"]}                 # that an entry of the flight record needs here
SENSE = {"climb_m_s": (1, 20), "burst_m": (2000, 47000), "land_m_s": (1, 20), "ground_m": (-500, 6000),      # a damaged one can be 1e300
         "value": (1, 1000), "time": (1e9, 5e9), "at": (1e9, 5e9)}
SLOW = 2 * 0.61                       # m/s: twice the scatter of 23 past flights around their planned climb (FLIGHT_BUDGET section 3)
EMPTY = 6.0                           # V: below that the 5 V supply stops (POWER_HEATING_BUDGET section 7, eight cells in series)
LAST = 120                            # s: so long before the landing the receiver should be on again. Ours
FRESH = 180                           # s after the burst: before that its speed is not known well enough to stop the receiver. Ours
SURE = 600, 1200                      # s after the estimate: by then every real flight lay on the ground, if its fall was measured or not
RINGS = 1, 2, 5, 10, 20, 50, 100, 200, 500                                           # km
POINTS = "N NE E SE S SW W NW".split()
OTHER = 6                             # positions in 15 minutes that fit each other, but not the rest: a second track. Ours
PUBLIC = """phase clock quiet plan marks map events height radio_s satellite_s outside_c height_m height_s rate_m_s away_km lands_s
made_up old_s""".split()


def look(now, radio=None, inbox=None, record=None, station=None, behind=0, jumps=(), sets=(), key=None):
    """All that the pages show. The first three are paths of logs. `now` is the clock of this computer. At the look before this one it was
    found to be `behind` by so many seconds. `jumps`, `sets`, `key`: see score.Flight."""
    def flight(fast):
        return score.Flight(radio=[radio] if radio else [], stations=[station] if station else [], inbox=inbox, record=record, now=now,
                            fast=fast, jumps=jumps, sets=sets, key=key)
    f = flight(0)
    fast = ahead(f, behind)
    if fast:
        f = flight(fast)
    zero = f.launch if f.zero is None else f.zero                      # T+ counts from the release that counts for the score
    fell = falls(f, f.down or math.inf)
    if f.down and not rests(f) and (not fell or f.at(f.down) > level(f) + 300):  # a minute at one place is enough only near the ground
        f.down, f.landing, fell = None, f.now, falls(f)
    phase = "landed" if f.down else "falling" if fell else \
        "ground" if zero is None and f.top is None else "rising"       # rising: the balloon carries it, even if it only floats
    heard, off, new = f.logs and f.logs[0].heard, window(f), f.track and f.now - f.track[-1].t < 900
    start = -math.inf if zero is None else zero - 300
    begin = f.h[0][0] if zero is None and f.h else zero
    figures = beacon_figures([m.b for m in f.track])
    tile, quiet = receiver(f, phase, zero, fell)
    out = {"phase": phase, "clock": clock(f, zero, phase, now), "receiver": tile, "quiet": quiet, "marks": marks(f, phase, off, fell),
           "ahead": f.logs[0].newest() if f.logs else None,            # by the receive log, or None if it does not show that
           "behind": max(0, -fast), "lines": len(f.record or ()), "rows": f.logs[0].rows if f.logs else 0,
           "plan": [] if zero is None and phase != "ground" else plan(f), "map": None, "events": [],
           "height": [[round(t - begin), x] for t, x in thin([p for p in f.h if p[0] > start and phase != "ground"])],
           "beacons": figures, "notes": f.notes, "station": bool(station),
           "radio_s": f.now - heard[-1][0] if heard else None, "snr_db": f.logs[0].snr[heard[-1][1]] if heard else None,
           "satellite_s": sent(f),
           "outside_c": figures["last"].get("outside_c") if new else None}
    if f.h:
        t, x = f.h[-1]
        s, y = next((p for p in f.h[::-1] if t - p[0] >= 60), f.h[0])
        out.update(height_m=x, height_s=f.now - t, rate_m_s=(x - y) / (t - s) if 0 < t - s <= 600 else None)
        if phase == "rising":
            out["climb_m_s"] = climbs(f, begin)
        for name, at in ("25 km", (f.above() or [None])[0]), ("burst", burst(f, fell)), ("landing", f.landing):
            if at not in (None, f.now):
                out["events"].append([name, round(at - begin), f.at(at)])
    places = predict.tidy([(m.t, *m.place) for m in f.track if m.sure])          # one wild position would shrink the map for all time
    near = station or places and places[0][1:]                         # every made-up flight of these programs starts near 0 N 0 E
    out["made_up"] = bool(near) and max(abs(near[0]), abs(near[1])) < 1
    if places:
        base = station or places[0][1:]
        flat = [(t, *(v / 1000 for v in seen(base, p))) for t, *p in places if t > start or t == places[-1][0]]
        _, east, north, up = flat[-1]
        out.update(place=places[-1][1:3], place_s=f.now - places[-1][0], away_km=math.hypot(east, north, up))
        if station and out["away_km"] >= 0.2:                          # nearer than that the GPS cannot tell the direction
            bearing = math.degrees(math.atan2(east, north)) % 360
            out["aim"] = {"bearing": bearing, "point": point(bearing),
                          "up": math.degrees(math.atan2(up, math.hypot(east, north)))}
        events = [(name, min(flat, key=lambda p: abs(p[0] - begin - t))) for name, t, _ in out["events"] if name != "25 km"]
        out["map"] = draw(flat, events, bool(station), phase)
        if phase in ("rising", "falling"):
            out["landing"] = spot = landing(f, base, places[-1], fell)
            if "place" in spot:
                out["crew_map"] = draw(flat, events, bool(station), phase, spot)
                if spot["km"] and phase == "falling" and spot["in_s"] > 60:      # the camera gets this time, but not the place
                    out["lands_s"] = spot["in_s"]
        # From the launch site. If nobody heard it there, that is where the station stands.
        out["drift_km"] = math.dist(flat[0][1:3] if flat[0][3] < 1 else (0, 0), flat[-1][1:3])
    out["warnings"] = unsealed(f) + two(f, places, station) + warnings(f, out, zero, begin)
    out["cautions"] = cautions(f, out, zero, begin)
    return out


def falls(f, until=math.inf):
    """Since when has it come down faster than a balloon that still carries it: in a minute, or in less time by as much as that, and since
    then on the whole? Else None. One wrong height does not end the fall."""
    down, j, since = [p for p in f.h if f.peak is not None and f.peak <= p[0] <= until], 0, None
    for t, x in down[1:]:
        while t - down[j + 1][0] >= 60:
            j += 1
        s, y = down[j]
        if since is None and predict.deep(y) - predict.deep(x) >= predict.HELD * max(t - s, 60):
            since, high = s, y
        elif since is not None and predict.deep(high) - predict.deep(min(x, last)) < predict.HELD * (t - since):
            since = None
        last = x
    return since


def burst(f, fell):
    """When it burst, or was cut loose after it had floated for a while. None if it does not fall, or nobody knows."""
    return fell and f.burst and (fell if fell > f.burst + 120 else f.burst)


def rests(f):
    """Has it been at one place for five minutes, now or when it had come down? In calm air a balloon can hang still for one. And after the
    landing somebody can carry the payload away."""
    p = [m for m in f.track if m.sure]
    old = [m for m in p if m.t <= p[-1].t - 280][-3:]                  # by satellite alone there can be hours between two of these
    if old and score.same(p[-1], [m for m in old if m.t > p[-1].t - 900] or old):
        return True
    lay = [m for m in p if f.down and m.t >= f.down]
    return any(score.same(m, lay[:1]) for m in [m for m in lay if m.t >= f.down + 280][:1])


def climbs(f, begin):
    """Its mean speed in the last ten minutes, or since the last position before a silence. None in the first few minutes, and when it comes
    down, as it does after the burst. It can leave the ground later than the record says, so this begins 100 m above the ground, if it has
    come so far. And one height decides nothing: by satellite the newest one can come from the first seconds of the fall."""
    (r, z), (t, x), low = f.h[-2:][0], f.h[-1], min(x for _, x in f.h)
    if x - z < -5 * (t - r):
        return None
    before = max((a for a, _ in f.h if t - 2400 < a <= t - 240), default=t)    # after 40 minutes it can have burst, and nobody knows
    late = [p for p in f.h if p[0] >= max(begin, min(before, t - 600))]
    s, y = next((p for p in late if p[1] > low + 100), late[0] if late else (t, x))
    speed = max(((b - y) / (a - s) for a, b in ((r, z), (t, x)) if a - s >= 240), default=-math.inf)
    return speed if speed > -2 else None


def level(f):
    """The height of the ground: that of the launch site, or else the planned one. If nobody knows either, that of the sea: then it does
    not land too early on this page."""
    return (newest(f.record, "plan") or {}).get("ground_m", 0) if f.site is None else f.site


def sinks(f):
    """How fast it falls, by its heights alone and in m/s at 1,500 m: at first sight, and measured. None for what nobody knows yet."""
    return (None, None) if f.peak is None else predict.falls([(t, 0, 0, x) for t, x in f.h if t >= f.peak], level(f))


def lands(f):
    """In how many seconds it can be on the ground, by its newest height: at the planned speed, or sooner if it falls faster."""
    (t, x), (first, real) = f.h[-1], sinks(f)
    speed = max((newest(f.record, "plan") or {}).get("land_m_s", predict.SLOW), (first if real is None else real) or 0)
    return (predict.deep(x) - predict.deep(min(x, level(f)))) / speed - (f.now - t)


def ahead(f, behind):
    """By how much the clock of this computer is ahead, or behind if that is negative, as far as no beacon by radio corrects it. It dates
    what comes over the web. So it seems to be ahead if each of the last three of these messages came more than 5 minutes after it was
    sent. It is behind if it shows less than the newest beacon does, and it stays so when time goes on: that is `behind`."""
    web = [(t, t - sent) for t, sent, route in (f.messages or {}).values() if route == "web"][-3:]
    if len(web) == 3 and max(web)[0] <= f.told:                        # what comes later than now came before somebody set it
        least = min(late for _, late in web) - max(0, f.late())
        if least > 300:
            return least
    behind = max(behind, future(f))
    return 0 if behind <= 30 or f.logs and any(f.logs[0].ahead) else -behind


def future(f):
    """So many seconds after now the newest beacon was made that has a date of its own. More than 0 cannot be: then our clock is behind."""
    return max((m.t for m in f.track if m.new), default=0) - f.told


def unsealed(f):
    """The warning that this page goes by beacons which no seal proves: see logs.by_seal(). None without the key of the flight, and
    none while every beacon of the last 15 minutes is ours by its seal."""
    late = [m for m in f.track if m.t > f.now - 900]
    doubt = sum(m.b in f.unsure for m in late)
    return [f"{doubt} of the {len(late)} beacons of the last 15 minutes do not carry the seal of this flight, and none that does was "
            "heard near them. Either the payload has lost its key, or it is out of hearing and somebody else sends beacons like "
            "ours. Nobody can tell which: believe no place, height or speed on this page until the backup tracker has confirmed "
            "it."] if doubt else []


def two(f, places, station):
    """A warning if the positions of the last 15 minutes do not form one track, else nothing. A beacon carries no key: whoever
    knows our radio settings can send some that this page takes for ours, and nothing in them tells which are. So this says what is
    seen: how many do not fit the longest row of them, which of the two this page follows, and where the newest of the others is.
    A few wrong fixes are no reason. Six that fit each other are, or twelve of any kind, or two that came by satellite, which
    sends one in five minutes. Both kinds must lie in those 15 minutes. After a silence a strange track alone is one track: if the
    payload can have got there in that time, at 130 m/s, the page follows it and this says nothing.

    The 15 minutes are those in which the beacons were heard, and a position that came by radio counts here whatever date its
    beacon carries: the date is the sender's word. Before, a second track with dates an hour ahead was followed, and this said
    nothing. So was one with more beacons than ours that were dated half a minute off: by the clock that they set, ours carried old
    positions, and only new ones were compared. One thing is left out: a beacon with a date that does not fit this page's clock,
    if it carries both the date and the position of an earlier one that is compared here itself and its date is not found wrong.
    That is what a silent GPS sends. Before, the position alone told such a beacon, and a payload that lay still sent nothing
    else: where a second sender set the clock, only his positions were compared. Then every earlier beacon made a repeat, also one
    without a fix or from before the 15 minutes, which is not compared: whoever sent the date and the position of our next beacon
    ahead of it kept ours out again, and while the payload lies still and repeats its position exactly, anybody can know both.
    What stays open: such beacons with a fix, heard in the 15 minutes, are compared themselves, at the time at which they were
    heard, and ours that follow with the same date and position are their repeats. All sent at one moment, they stand for ours
    for as long as that moment lies in the 15 minutes: a track that leaves our place meanwhile forms one track with them, and
    this says nothing. Beacons that are ours bit for bit have no such end: the track keeps a beacon once, at the time at which it
    was first heard, so ours never comes here."""
    odd, known, recent = {b for log in f.logs for b in log.misdated}, set(), {}
    for m in f.track:                                                  # in the order of their times
        pair = m.b.time, m.place
        if m.t > f.now - 900 and (m.new or m.heard and m.b.valid & beacon.FIX and (m.b in odd or pair not in known)):
            recent[m.t, *m.place] = m
            known.add(pair)
    apart = {(t + i / 1e4, *p): (t, *p) for i, (t, *p) in enumerate(sorted(recent))}       # tidy() takes only one for each time
    row = [apart[p] for p in predict.tidy(apart, 0)]
    left = set(recent) - set(row)
    rest, fit = sorted(left), [apart[p] for p in predict.tidy([p for p in apart if apart[p] in left], 0)]
    if len(fit) < OTHER and len(rest) < 2 * OTHER and sum(recent[p].b in (f.messages or ()) for p in fit) < 2:
        return []
    mine, others = (rest, row) if places and places[-1] in rest else (row, rest)
    t, *place = others[-1]
    near = [q for q in mine if q[0] <= t][-1:] + [q for q in mine if q[0] > t][:1]
    km, aim = max(math.hypot(*seen(q[1:], place)) for q in near) / 1000, ""
    if station:
        east, north, _ = seen(station, place)
        aim = f", bearing {math.degrees(math.atan2(east, north)) % 360:.0f}\u00b0"
    return [f"{len(rest):,} of the {len(recent):,} positions of the last 15 minutes do not fit the other {len(row):,}: nothing flies "
            "from one to the next that fast. " + f"This page follows the {len(mine):,}. " * bool(places and places[-1] in recent)
            + f"The newest of the {len(others):,}, {span(f.now - t)} ago: {place[0]:.5f}, {place[1]:.5f} at {place[2] / 1000:.1f} km{aim}, "
            f"{km:,.1f} km away. Either somebody else sends beacons like ours, or its GPS is broken. Believe no place, height or "
            "speed on this page until the backup tracker has told which is true."]


def warnings(f, x, zero, begin):
    """What the crew has to know at once. First what can hurt somebody, then what can lose the payload, and last what spoils the record."""
    people, payload, record, p, height = [], [], [], newest(f.record, "plan"), x.get("height_m")
    if x["phase"] in ("rising", "falling") and f.record is not None and f.released()[0] is None:
        record.append("It flies, but the flight record has no release. Type it in the countdown now, or the radio-off window does not "
                      "count.")
    if future(f) > 30:                                                 # somebody set it back, and too few beacons by radio came since then
        record.append(f"The clock of this computer is at least {span(future(f))} behind. Set it, or this page does not notice a silence.")
    if f.fast:
        record.append((f"Each of the last satellite messages came {span(f.fast)} or more after it was sent. So the clock of this computer "
                       "seems to be ahead by that much." if f.fast > 0 else
                       f"The clock of this computer is at least {span(-f.fast)} behind.") + " This page allows for that. Set it.")
    if x["phase"] != "landed" and x["beacons"]["last"].get("card_ok") is False:
        record.append("The memory card takes no data. What we hear is the only record.")
    if x["phase"] not in ("rising", "falling"):
        return record
    if fast := predict.too_fast(*sinks(f)):
        people.append(fast)
    t, due, climb = f.now - begin, timer(f, zero), x.get("climb_m_s")
    at = t - x.get("height_s", 0)                                      # the time of the newest height
    if x["phase"] == "rising" and rests(f) and (height > level(f) + 100 or x["drift_km"] > 1):         # nobody heard it burst and fall
        payload.append(f"It has not moved for at least 5 minutes, at {height / 1000:.1f} km above the sea. Either it lies on the ground "
                       "there, or its GPS hangs.")
        climb = None
    tied = climb is not None and height < next((z for s, z in f.h if s < begin + 60), -math.inf) + 100
    if climb is not None and climb < (p["climb_m_s"] - SLOW if p else 0.5):
        text = f"Slow climb: {round(climb, 1) + 0.0:.1f} m/s".replace("-", "\u2212") + (f", planned {p['climb_m_s']:g}. " if p else ". ")
        if tied:
            text += "It has not left the ground."
        elif climb < 0.5:
            text += f"It hardly rises any more at {height / 1000:.1f} km. It will drift further."
        elif height >= p["burst_m"]:
            text += f"It is higher than its planned burst at {p['burst_m'] / 1000:g} km already. It will drift further."
        else:
            burst, planned = at + (p["burst_m"] - height) / climb, (p["burst_m"] - p["ground_m"]) / p["climb_m_s"]
            soon, then = (after(60 * round(s / 60))[:-3] for s in (burst, planned))
            text += ("" if zero is None else f"At this rate it bursts at about {soon}, not at {then}. ") + "It will drift further."
        payload.append(text + (f" The timer cuts at {after(due)}." if due and due > t else ""))
    if due and climb is not None and at > due + 120 and not tied:
        people.append(f"The cut-down timer was due at {after(due)}, and it does not fall yet. Either the timer is late, or both cut-downs "
                      "have failed. Tell air traffic control.")
    limit = countdown.SUMMER_KM if 5 <= time.localtime(begin).tm_mon <= 9 else countdown.OTHER_KM
    if x.get("drift_km", 0) > limit:
        people.append(f"It has drifted {x['drift_km']:.0f} km, past our limit of {limit} km.")
    left = battery(f)
    if left is not None:
        payload.append("The battery is running down. At this rate everything but the backup tracker stops in about "
                       f"{max(left, 1):.0f} minutes. Write the landing estimate down now.")
    blind = f.track[-1].t - (f.h[-1][0] if f.h else max(begin, f.track[0].t)) if f.track else 0
    if blind > 300:
        payload.append(f"No position for {span(blind)}, although it is heard. " + (
            "The map and the landing estimate are that old." if f.h else "So there is no map and no landing estimate."))
    radio, satellite, late = silence(f, x, t)
    if radio > 300 and late and not deaf(f):
        spot, what = x.get("landing", {}), ("Either its logger or its power has stopped, or something here has: check the receiver, the "
                                            "antenna and the internet connection.")
        left = spot.get("in_s", lands(f) if x["phase"] == "falling" else 1)
        if left < 0:
            sure = spot.get("sure", SURE[0])
            by = "plan" if x["phase"] == "rising" else "estimate" if spot.get("place") else "speed of its fall"
            what = f"By the {by} it landed at {hour(f.now + left)}" + (
                ", but nobody heard it fall. Only the backup tracker can tell where it is." if by == "plan" else
                f". That can be {sure / 60:.0f} minutes too early, so wait." if left >= -sure else
                ". Go to the estimated place." if by == "estimate" else
                ". This page cannot tell where. Go to its newest position, or to that of the backup tracker.")
        payload.append(f"Nothing by radio or satellite for {min(radio, satellite) / 60:.0f} minutes. {what}")
    return people + payload + record


def deaf(f):
    """Is the receiver off? Then its log ends with a stop."""
    return bool(f.off) and f.off[-1][1] == f.now


def silence(f, x, t):
    """Seconds without a beacon by radio and without a message, and whether the second is longer than usual."""
    radio, satellite = (t if x[k] is None else x[k] for k in ("radio_s", "satellite_s"))
    rare = len(f.messages or ()) >= 90                                 # after 100 it sends only one every 30 minutes (satellite.h)
    return radio, satellite, satellite > (2700 if rare else 900)


def battery(f):
    """Minutes until the battery is empty, if it goes on falling as in the last 60 beacons, at most half an hour. Else None."""
    volts = [(m.t, m.b.battery_mv / 1000) for m in f.track if m.b.valid & beacon.BATTERY and m.t > f.track[-1].t - 1800][-60:]
    n = len(volts) // 3                                                # by satellite alone there are only about six
    (s, a), (t, b) = ([median(v) for v in zip(*part)] for part in (volts[:n], volts[-n:])) if n else ((0, 0), (0, 0))
    left = (t + (b - EMPTY) / (a - b) * (t - s) - f.now) / 60 if b < a else math.inf
    return left if left < 30 else None


def cautions(f, x, zero, begin):
    """What is not right, but no reason for haste."""
    out, typed = [], f.releases()
    if typed and typed[-1][1] != f.zero:
        out.append(f"The flight record has one more release, at {after(typed[-1][1] - f.zero)}. T+ goes by the one at the launch.")
    if x["phase"] == "landed" and "place" in x:
        lay = next(m.place for m in f.track if m.sure and m.t >= f.down)
        moved = math.hypot(*seen(lay, (*x["place"], lay[2]))[:2]) / 1000
        if moved > 1:
            out.append(f"It lay at {lay[0]:.5f}, {lay[1]:.5f}. Its newest position is {moved:.1f} km from there. Somebody moves it, or "
                       "that position is wrong.")
    if x["phase"] not in ("rising", "falling"):
        return out
    real, plan = sinks(f)[1], (newest(f.record, "plan") or {}).get("land_m_s")
    if real and plan and 1.3 * plan < real <= predict.HARD:
        out.append(f"It falls faster than planned: it will hit the ground with about {real:.1f} m/s, not {plan:g}. Keep away from there.")
    up = [m for m in f.track if m.t > begin]
    radio, satellite, late = silence(f, x, f.now - begin)
    if not (radio > 300 and late):                                     # else there is a warning
        low = x["phase"] == "falling" and x.get("height_m", 0) < 3000  # it goes behind the horizon
        if radio > 180 and f.logs and not low and not deaf(f):
            out.append(f"Nothing by radio for {span(radio)}. Does the receiver run, and does the antenna point at the payload?")
        if late and f.messages is not None and "No satellite" not in x["receiver"][1]:
            out.append(f"No satellite message for {span(satellite)}.")
    again = [b.t for a, b in zip(up, up[1:]) if b.b.counter <= a.b.counter]
    if again:
        times = f" {len(again)} times, the last time" if len(again) > 1 else ""
        out.append(f"The payload's logger started again{times} "
                   + (f"{span(f.now - again[-1])} ago." if zero is None else f"at {after(60 * round((again[-1] - zero) / 60))[:-3]}."))
    late = [m for m in up if m.t > up[-1].t - 400]                     # by satellite alone there is one every 5 minutes
    if len(late) > 1:
        gone = [name for bit, name in ((beacon.OUTSIDE, "the outside temperature"), (beacon.BOARD, "the board temperature"),
                                       (beacon.BATTERY, "the battery voltage"), (beacon.FPGA, "the clock experiment"))
                if not any(m.b.valid & bit for m in late)]
        if gone:
            out.append(f"Its beacons come without {' and '.join(gone)}.")
    b = f.track[-1].b if f.track else None
    if b and b.valid & beacon.FIX and b.valid & beacon.OUTSIDE and 800_000 < b.alt_cm < 2_000_000:       # there it is about -40 to -55 °C
        same = b.valid & beacon.BOARD and abs(b.outside_cc - b.board_cc) < 500
        if same or b.outside_cc > -1000:
            out.append(f"The outside probe reads {b.outside_cc / 100:.0f} °C at {b.alt_cm / 100_000:.0f} km, "
                       f"{'like the board' if same else 'too warm for the air there'}. It may be measuring the inside of the box.")
    return out


def landing(f, base, new, fell):
    """Where predict.py expects it to land, or why it cannot say. For the crew only: `km` holds nine in ten of the real flights. `new` is
    the newest position."""
    p = newest(f.record, "plan") or {}
    ground, sure = p.get("ground_m") if f.site is None else f.site, SURE[0]
    if ground is not None and new[3] < ground + 50 and fell:
        (at, lat, lon, high), known = new, None
        text = "That is its newest position. It is as low there as the launch site, so it has landed, or it will soon."
    else:
        try:
            x = predict.landing([(m.t, *m.place) for m in f.track if m.new], ground, p.get("burst_m"), p.get("land_m_s"))
        except predict.NoEstimate as why:
            return {"why": why.args[0]}
        lat, lon, high, at, known = x["lat"], x["lon"], x["ground"], x["time"], predict.figures(x)
        sure = SURE[not x["moment"].startswith("down")]
        text = " ".join([*(d for d in predict.doubts(x) if "FAST" not in d and "faster" not in d), predict.proof(x)])     # said elsewhere
        text += " That is the circle." * bool(known)
        if known and fell:
            text += f" All of them were on the ground {sure / 60:.0f} minutes after the estimated time."
    east, north, _ = seen(base, (lat, lon, high))
    return {"place": [lat, lon], "east": east / 1000, "north": north / 1000, "away_km": math.hypot(east, north) / 1000,
            "point": point(math.degrees(math.atan2(east, north))), "in_s": at - f.now, "km": known[1] if known else None,
            "at": hour(at), "text": text, "sure": sure}


def hour(t):
    return time.strftime("%H:%M", time.localtime(t))


def point(bearing):
    return POINTS[round(bearing / 45) % 8]


def receiver(f, phase, zero, fell):
    """What to do with the receiver: ([a few words, why, is it urgent], until when it is off on purpose or None)."""
    (what, why, urgent), quiet = advice(f, phase, zero, fell)
    w, t = window(f), f.now - (zero or 0)
    if w and f.logs and t < w[1] and (t >= w[0]) != (quiet is not None or what == "Stop the receiver"):
        why += " The countdown goes only by the declared time, so follow this page."
    return [what, why, urgent], quiet


def advice(f, phase, zero, fell):
    """The radio-off window shows that the satellite link works alone (mission plan 3.2). Its time was declared before the release, but the
    balloon can burst early, late or not at all. So the page waits until it falls below 25 km and its speed is measured, and does not wait
    for the declared time if it would land too soon after that. It never gives away the only link that works, and it wants the receiver on
    when the payload lands or falls too fast."""
    w, off, satellite = window(f), f.off, sent(f)
    (start, end), t = w or (0, 0), f.now - (zero or 0)
    long = max(end - start, score.OFF + 30)                            # with less than 15 minutes nothing is shown
    silent = "This page is not told of a satellite log." if f.messages is None else "No satellite message yet." if satellite is None else \
        f"No satellite message for {span(satellite)}." if satellite > 900 else ""
    if not f.logs:
        return ["No receive log", "This page cannot tell if the receiver is on.", False], None
    if phase == "ground":
        return [after(start), f"Stop the receiver then for {span(long)}, if it has fallen below 25 km."
                + f" {silent}" * (f.messages is None), False] if w else ["Not declared", "The countdown asks for it.", False], None
    why = ""
    if w:
        try:
            why = score.alone(f)[1]
        except score.Missing as missing:
            why = str(missing)
        w = "declared" not in why                                      # it says so if the declaration does not count
    broken = "The flight record is damaged before the release, so the window does not count." if "chain" in why else ""
    low, left = phase == "falling" and f.h[-1][1] <= score.HIGH, lands(f) if phase == "falling" else math.inf
    below, fast = (f.above() or (None, f.burst))[1] or zero, predict.too_fast(*sinks(f))
    spare = t + left - start - long - 2 * LAST                         # seconds that are left over if it is off at the declared time
    if deaf(f):
        since = max(off[-1][0], below) - zero if w else 0
        least = since + score.OFF + 10                                 # with less than that it does not count
        end = max(least, min(since + long, t + left - LAST / 2))
        for why, true in (("It has landed.", phase == "landed"), ("It falls too fast.", fast),
                          (broken or "No window was declared in time.", not w),
                          (silent, silent and not t < least < t - (satellite or math.inf) + 900 + LAST),      # not if it was nearly over
                          ("It can land before the window is over.", t + left < least), ("The window is over.", t >= end),
                          (f"The window begins at {after(start)}.", t < start - 120 and spare > 300),       # 300: it changes a little
                          ("It has not fallen below 25 km yet.", not low)):
            if true:
                return ["Start the receiver", why, True], None
        return [f"{span(end - t)} left", f"The receiver stays off until {after(end)}.", False], end
    if not w:
        return ["Does not count" if broken else "Not declared", f"{broken} Leave the receiver on.".strip(), False], None
    if any(b - max(a, below) >= score.OFF for a, b in off):
        return ["Over", "The receiver stays on to the end.", False], None
    if phase == "landed":
        return ["Not flown", "It has landed. The receiver stays on.", False], None
    if fast:
        return ["Not now", "It falls too fast. Leave the receiver on.", False], None
    if left < long + LAST:
        return ["Too late", "It can land before the window would be over. Leave the receiver on.", False], None
    wait = t < start and spare >= 0
    if f.messages is None or silent and low and not wait:
        return ["Not now", silent + " The radio is the only link that is known to work, so leave the receiver on.", False], None
    if wait:
        return [f"In {span(start - t)}", f"Stop the receiver at {after(start)} for {span(long)}, if it has fallen below 25 km.",
                t > start - 120 and phase == "falling" and not silent], None
    if not low:
        return ["Not yet", "It has to fall below 25 km first. Leave the receiver on.", False], None
    if sinks(f)[1] is None or f.now - max(fell, f.burst or 0) < FRESH:
        return ["Not yet", "It has just begun to fall. Leave the receiver on until its speed is measured.", False], None
    return ["Stop the receiver", f"Stop its program for {span(long)}, so that its log shows it."
            + f" It lands early, so do not wait until {after(start)}." * (t < start), True], None


def sent(f):
    """Seconds since the payload sent the newest message that has come, or None. An old one can come late. What a mail says about that
    itself counts as far as score.Flight.said() believes it."""
    return max(0, f.now - max(f.said().values())) if f.messages else None


def span(seconds):
    return f"{seconds:.0f} s" if seconds < 120 else f"{seconds / 60:.0f} min"


def after(seconds):
    return f"T+{datetime.timedelta(seconds=round(seconds))}"


def timer(f, zero):
    """When the cut-down timer fires, in seconds after the release, or None. It runs from the moment at which its pin was pulled."""
    first = f.released()[0]
    pin, minutes = (newest((f.record or [])[:first], kind) for kind in ("check pin", "check timer"))
    if first is None or not pin or not minutes or pin.get("value") != "yes":
        return None
    line = next(n for n, (e, _, _) in enumerate(f.record) if e is pin)
    return f.typed(line) + 60 * minutes["value"] - zero


def later(x, seconds):
    """The same so many seconds later, while the logs cannot be read: nothing new is known, and what was known gets older."""
    out, c, spot = {**x, "old_s": seconds}, x["clock"], x.get("landing", {})
    out.update({k: x[k] + seconds for k in ("radio_s", "satellite_s", "height_s", "place_s") if x.get(k) is not None})
    if "s" in c:
        out["clock"] = {**c, "s": c["s"] + seconds}
    blind = "The logs cannot be read, so nobody sees if the satellite link works."
    if x["quiet"] is not None:
        left = x["quiet"] - out["clock"]["s"]
        out["receiver"] = [f"{span(left)} left", *x["receiver"][1:]]
        if seconds > LAST or left <= 0:
            out.update(quiet=None, receiver=["Start the receiver", blind if left > 0 else "The window is over.", True])
    elif seconds > 10 and x["receiver"][0].startswith(("Stop", "In ")):
        out["receiver"] = ["Not now", blind + " Leave the receiver on, whatever the countdown says.", False]
    if "in_s" in spot:
        out["landing"] = {**spot, "in_s": spot["in_s"] - seconds}
        if out.pop("lands_s", 0) - seconds > 60:
            out["lands_s"] = x["lands_s"] - seconds
    return out


def public(x):
    """What the camera may see of it: no coordinate, nothing that the crew typed, and no digits that nobody needs."""
    def short(v):
        return round(v, 1) if isinstance(v, float) else {k: short(a) for k, a in v.items()} if isinstance(v, dict) \
            else [short(a) for a in v] if isinstance(v, (list, tuple)) else v
    out = {k: short(x[k]) for k in PUBLIC if k in x}
    return {**out, "clock": {k: k == "hold" or v for k, v in out["clock"].items()}} if "clock" in out else out


def thin(points, most=400):
    """Not more than so many of them, always with the last one."""
    return [*points[: -1 : max(1, -(-len(points) // most))], *points[-1:]]


def newest(entries, *kinds):
    """The newest usable entry of these kinds, or None. For an answer of the countdown the kind is "check" and its item."""
    for e, _, _ in (entries or [])[::-1]:
        kind = e and f"{e.get('kind')} {e.get('item', '')}".strip()
        if kind in kinds and all(isinstance(e.get(k), (int, float)) for k in NUMBERS[kind]) \
                and all(low <= e[k] <= high for k, (low, high) in SENSE.items() if k in NUMBERS[kind]):
            return e
    return None


def clock(f, zero, phase, now):
    """Seconds since the release, or until the planned one by the clock of this computer, as in countdown.py. A hold stops the count."""
    e = newest(f.record, "t0", "hold")
    if zero is not None:
        return {"s": f.now - zero, "release": True}
    if phase != "ground":
        return {"flies": True}                                         # nobody typed the release, and nobody heard the launch
    if e and e["kind"] == "hold":
        return {"hold": str(e.get("reason", ""))}
    return {"s": now - e["at"], "release": False} if e else {}


def window(f):
    """The time in which the station is off on purpose, in seconds after the release."""
    e = newest((f.record or [])[: f.released()[0]], "window")
    return [e["start_s"], e["end_s"]] if e and 0 < e["start_s"] < e["end_s"] < 86400 else None


def plan(f):
    """[(seconds after release, metres)] of the planned flight."""
    e = newest(f.record, "plan")
    try:
        path = [(0, e["ground_m"]), *thin(countdown.fall(*(e[k] for k in NUMBERS["plan"])), 60)] if e else []
        return [(round(s), round(m)) for s, m in path]
    except (ValueError, ArithmeticError):
        return []


def marks(f, phase, off, fell):
    """{link: [(name, state, value, target)]}. The state is met, missed, open (it can still be met) or None for no data."""
    out, air, sure = {"Radio link": [], "Satellite link": []}, copy.copy(f), copy.copy(f)
    if f.h:                                                            # sure: only what was before its newest position. After that it can
        sure.now = f.h[-1][0] + 1                                      # have come below 25 km, or landed
    if phase == "falling":                                             # air: it lands as soon as it can
        air.landing, sure.landing = f.now + min(0, lands(f)), sure.now
    for link, rows in out.items():
        for name, target, rule in score.RULES[link]:
            state, value = None, ""
            try:
                if phase != "ground":
                    state, value, _ = rule(air if rule is score.alone else f)
                    if rule is score.alone and state == score.PASS:    # it can have landed since its newest position
                        good, state, value = value, score.FAIL, "not sure yet"
                        if rule(sure)[0] == score.PASS:
                            state, value = score.PASS, good
            except score.Missing:
                pass
            if value:                       # without the card no share of the packets can be a PASS, but it is on its mark
                yet = value == "not declared" and off and f.released()[0] is None        # the crew can still type the release
                over = phase == "landed" or rule is score.honest or "declared" in value and not yet \
                    or rule is score.climb and fell and f.now - fell > 300 \
                    or rule is score.silence and score.longest(sure, []) > 300
                state = "met" if state != score.FAIL else "missed" if over else "open"
                if off and not over:
                    value = {"never off": f"planned from {after(off[0])}", "not declared": "not declared yet"}.get(value, value)
            rows.append((name, state, value, target))
    return out


def draw(flat, events, station, phase, spot=None):
    """The map: north is up, the rings are kilometres from the station, or from the first position. `spot`: the landing estimate."""
    wide, high, edge = 600, 440, 46
    ends = [(0, spot["east"] + d, spot["north"] + d) for d in (-(spot["km"] or 0), spot["km"] or 0)] if spot else []
    xs, ys = ([0, *(p[k] for p in (*flat, *ends))] for k in (1, 2))
    scale = min((wide - 2 * edge) / max(max(xs) - min(xs), 2.4), (high - 2 * edge) / max(max(ys) - min(ys), 2.4))        # pixels per km
    x0, y0 = (wide - scale * (max(xs) + min(xs))) / 2, (high + scale * (max(ys) + min(ys))) / 2

    def at(east, north):
        return x0 + scale * east, y0 - scale * north

    def words(text, *places, name=""):
        """The text at the first of these places where it lies on nothing, else at the first where it lies on the track only."""
        found, size = [], 13 * len(text)                               # as wide as on a phone, where the letters are largest
        for x, y in places:
            side = "start" if x < 80 else "end" if x > wide - 80 else "middle"
            x += 8 * ((side == "end") - (side == "start"))
            left = x - size * {"start": 0, "middle": 0.5, "end": 1}[side]
            covers = max((bad for a, b, d, e, bad in taken if left < d and a < left + size and y - 20 < e and b < y + 6), default=0)
            found.append((covers, len(found), (left, y - 20, left + size, y + 6),
                          f'<text class="{name}" x="{x:.1f}" y="{y:.1f}" text-anchor="{side}">{text}</text>'))
        if not found:
            return ""
        _, _, box, label = min(found)
        taken.append((*box, 2))
        return label

    step = next((r for r in RINGS if 4 * r >= max(math.hypot(*p[1:3]) for p in (*flat, *ends))), RINGS[-1])
    corner = max(math.dist((x0, y0), c) for c in ((0, 0), (wide, 0), (0, high), (wide, high))) / scale
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {wide} {high}" role="img" aria-label="Map of the flight, north is up">']
    (x, y), south = at(*flat[-1][1:3]), sum(p[2] for p in flat) < 0    # the station's name goes to the other side of the track
    dots = [(name, *at(*p[1:3])) for name, p in events]
    taken = [(a - r, b - r, a + r, b + r, 2) for a, b, r in ((x0, y0, 7), (x, y, 9), *((*d[1:], 7) for d in dots))]
    taken.append((wide - 45, 0, wide, 62, 2))                          # the arrow to the north
    taken += [(a - 2, b - 2, a + 2, b + 2, 1) for a, b in (at(*p[1:3]) for p in thin(flat))]           # the track is not as bad as a name
    under, above = (x0, y0 + 30), (x0, y0 - 16)
    names = [words("ground station" if station else "first position", *((above, under) if south else (under, above)))]
    names += [words(name, (a, b - 14), (a, b + 28)) for name, a, b in dots]
    if spot:
        (a, b), r = at(spot["east"], spot["north"]), scale * (spot["km"] or 0)
        out_of_it = r if r < 50 else 0                                 # below or above a small circle, inside a big one
        names.append(words("should land here", *((a, b + d) for d in (28 + out_of_it, -16 - out_of_it, 54 + out_of_it, -42 - out_of_it))))
    ahead = math.atan2(flat[-1][1], flat[-1][2])
    for r in range(step, min(int(corner), 12 * step) + 1, step):
        out.append(f'<circle class="ring" cx="{x0:.1f}" cy="{y0:.1f}" r="{scale * r:.1f}"/>')
        # beside the direction of the payload, and so of the track
        places = (at(r * math.sin(ahead + turn), r * math.cos(ahead + turn)) for turn in (0.35, -0.35, 0.8, -0.8))
        out.append(words(f"{r} km", *((a, b) for a, b in places if 24 < a < wide - 60 and 16 < b < high - 8), name="km"))
    lines, points = {"track": "", "gap": ""}, thin(flat)
    for (s, a, b, _), (t, c, d, _) in zip(points, points[1:]):
        lines["track" if t - s <= 60 else "gap"] += "M{:.1f} {:.1f}L{:.1f} {:.1f}".format(*at(a, b), *at(c, d))
    out += [f'<path class="{name}" d="{d}"/>' for name, d in lines.items()]
    if spot:
        (a, b), r = at(spot["east"], spot["north"]), scale * (spot["km"] or 0)
        out.append(f'<path class="aim" d="M{a - 9:.1f} {b:.1f}h18m-9 -9v18"/>')
        if r:
            out.append(f'<circle class="aim about" cx="{a:.1f}" cy="{b:.1f}" r="{r:.1f}"/>')
    out += [f'<circle class="event" cx="{a:.1f}" cy="{b:.1f}" r="4"/>' for _, a, b in dots]
    out.append(f'<path class="station" d="M{x0:.1f} {y0 - 8:.1f}l8 14h-16z"/>')
    out += [*names, f'<circle class="{phase}" cx="{x:.1f}" cy="{y:.1f}" r="8"/>']
    out.append(f'<path class="north" d="M{wide - 24} 40V14m-5 7l5-8 5 8"/><text x="{wide - 24}" y="56" text-anchor="middle">N</text></svg>')
    return "".join(out)
