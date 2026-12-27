"""The flight as far as the logs know it, for the dashboard. The marks are those of score.py, applied to the flight so far.

A log can hold anything after a crash or a full disk, so what cannot be read is left out here and never stops the page.
"""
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

FINAL = "Accepted packets that are wrong", "Longest silence above 25 km"             # once missed, no later beacon can mend them
NUMBERS = {"release": ["time"], "t0": ["at"], "hold": [], "window": ["start_s", "end_s"], "check pin": ["time"], "check timer": ["value"],
           "plan": ["climb_m_s", "burst_m", "land_m_s", "ground_m"]}                 # that an entry of the flight record needs here
SENSE = {"climb_m_s": (1, 20), "burst_m": (2000, 47000), "land_m_s": (1, 20), "ground_m": (-500, 6000),      # a damaged one can be 1e300
         "value": (1, 1000), "time": (1e9, 5e9), "at": (1e9, 5e9)}
SLOW = 2 * 0.61                       # m/s: twice the scatter of 23 past flights around their planned climb (FLIGHT_BUDGET section 3)
EMPTY = 6.0                           # V: below that the 5 V supply stops (POWER_HEATING_BUDGET section 7, eight cells in series)
RINGS = 1, 2, 5, 10, 20, 50, 100, 200, 500                                           # km
POINTS = "N NE E SE S SW W NW".split()
PUBLIC = """phase clock quiet plan marks map events height radio_s satellite_s outside_c height_m height_s rate_m_s away_km lands_s
made_up""".split()


def look(now, radio=None, inbox=None, record=None, station=None):
    """All that the pages show. The first three are paths of logs, `now` is the clock of this computer."""
    f = score.Flight(radio=[radio] if radio else [], stations=[station] if station else [], inbox=inbox, record=record, now=now)
    zero = f.released()[2]
    zero = f.launch if zero is None else zero
    phase = "landed" if f.h and f.landing != f.now else "falling" if f.top is not None and f.burst != f.now else \
        "ground" if zero is None and f.top is None else "rising"
    heard, off, new = f.logs and f.logs[0].heard, window(f), f.track and f.now - f.track[-1].t < 900
    start = -math.inf if zero is None else zero - 300
    begin = next((t for t, _ in f.h if t > start), None) if zero is None else zero
    figures = beacon_figures([m.b for m in f.track])
    satellite = arrived(f)
    advice, quiet = receiver(f, phase, zero, satellite)
    out = {"phase": phase, "clock": clock(f, now), "receiver": advice, "quiet": quiet, "plan": plan(f), "marks": marks(f, phase, off),
           "map": None, "events": [],
           "height": [[round(t - begin), x] for t, x in thin([p for p in f.h if p[0] > start and phase != "ground"])],
           "beacons": figures, "notes": f.notes, "station": bool(station),
           "radio_s": f.now - heard[-1][0] if heard else None, "snr_db": f.logs[0].snr[heard[-1][1]] if heard else None,
           "satellite_s": satellite,
           "outside_c": figures["last"].get("outside_c") if new else None}
    if f.h:
        t, x = f.h[-1]
        s, y = next((p for p in f.h[::-1] if t - p[0] >= 60), f.h[0])
        out.update(height_m=x, height_s=f.now - t, rate_m_s=(x - y) / (t - s) if 0 < t - s <= 600 else None)
        if phase == "rising" and f.top is not None and zero is not None and t - zero >= 300:
            since = max(zero, t - 600)
            out["climb_m_s"] = (x - f.at(since)) / (t - since)
        for name, at in ("25 km", (f.above() or [None])[0]), ("burst", f.burst), ("landing", f.landing):
            if at not in (None, f.now):
                out["events"].append([name, round(at - begin), f.at(at)])
    places = [(m.t, m.place) for m in f.track if m.sure]               # one wild position would shrink the map for the whole flight
    near = station or places and places[0][1]                          # every made-up flight of these programs starts near 0 N 0 E
    out["made_up"] = bool(near) and max(abs(near[0]), abs(near[1])) < 1
    if places:
        base = station or places[0][1]
        flat = [(t, *(v / 1000 for v in seen(base, p))) for t, p in places if t > start or t == places[-1][0]]
        _, east, north, up = flat[-1]
        out["away_km"] = math.hypot(east, north, up)
        if station and out["away_km"] >= 0.2:                          # nearer than that the GPS cannot tell the direction
            bearing = math.degrees(math.atan2(east, north)) % 360
            out["aim"] = {"bearing": bearing, "point": point(bearing),
                          "up": math.degrees(math.atan2(up, math.hypot(east, north)))}
        events = [(name, min(flat, key=lambda p: abs(p[0] - begin - t))) for name, t, _ in out["events"] if name != "25 km"]
        out["map"] = draw(flat, events, bool(station), phase)
        if phase in ("rising", "falling") and zero is not None:
            out["landing"] = spot = landing(f, base)
            if "place" in spot:
                out["crew_map"] = draw(flat, events, bool(station), phase, spot)
                if spot["km"] and phase == "falling" and spot["in_s"] > 60:      # the camera gets this time, but not the place
                    out["lands_s"] = spot["in_s"]
        out["drift_km"] = math.dist(flat[0][1:3], flat[-1][1:3])
    out["warnings"], out["cautions"] = warnings(f, out, zero), cautions(f, out, zero)
    return out


def warnings(f, x, zero):
    """What the crew has to know at once."""
    out, p, height = [], newest(f.record, "plan"), x.get("height_m")
    if x["phase"] != "landed" and x["beacons"]["last"].get("card_ok") is False:
        out.append("The memory card takes no data. What we hear is the only record.")
    if x["phase"] not in ("rising", "falling") or zero is None:
        return out
    if f.record is not None and f.released()[0] is None:
        out.append("It flies, but the flight record has no release. Type it in the countdown now, or the radio-off window does not count.")
    t, due, climb = f.now - zero, timer(f), x.get("climb_m_s")
    at = t - x.get("height_s", 0)                                      # the time of the newest height
    if climb is not None and p and climb < p["climb_m_s"] - SLOW:
        burst, planned = at + (p["burst_m"] - height) / max(climb, 0.5), (p["burst_m"] - p["ground_m"]) / p["climb_m_s"]
        soon, then = (after(60 * round(s / 60))[:-3] for s in (burst, planned))
        out.append(f"Slow climb: {climb:.1f} m/s, planned {p['climb_m_s']:g}. "
                   + (f"It hardly rises any more at {height / 1000:.1f} km." if climb < 0.5 else
                      f"At this rate it bursts at about {soon}, not at {then}.")
                   + " It will drift further." + (f" The timer cuts at {after(due)}." if due and due > t else ""))
    if due and x["phase"] == "rising" and height is not None and at > due + 120:
        out.append(f"The cut-down timer was due at {after(due)}, and it does not fall yet. Both cut-downs may have failed.")
    out += x.get("landing", {}).get("danger", [])
    limit = countdown.SUMMER_KM if 5 <= time.localtime(zero).tm_mon <= 9 else countdown.OTHER_KM
    if x.get("drift_km", 0) > limit:
        out.append(f"It has drifted {x['drift_km']:.0f} km, past our limit of {limit} km.")
    left, dark = battery(f), f.track[-1].t - f.h[-1][0] if f.h else 0
    if left is not None:
        out.append("The battery is running down. At this rate everything but the backup tracker stops in about "
                   f"{max(left, 1):.0f} minutes. Write the landing estimate down now.")
    if dark > 300:
        out.append(f"No position for {span(dark)}, although it is heard. The map and the landing estimate are that old.")
    radio, satellite, late = silence(f, x, t)
    if radio > 300 and late and x["quiet"] is None:
        spot = x.get("landing", {})
        out.append(f"Nothing by radio or satellite for {min(radio, satellite) / 60:.0f} minutes. "
                   + (f"By the estimate it landed at {spot['at']}. Go to the estimated place." if spot.get("in_s", 1) < 0 else
                      "The payload's logger or its power may have stopped."))
    return out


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


def cautions(f, x, zero):
    """What is not right, but no reason for haste."""
    if x["phase"] not in ("rising", "falling") or zero is None:
        return []
    up, out = [m for m in f.track if m.t > zero], []
    radio, satellite, late = silence(f, x, f.now - zero)
    if not (radio > 300 and late):                                     # else there is a warning
        low = x["phase"] == "falling" and x.get("height_m", 0) < 3000  # it goes behind the horizon
        if radio > 180 and f.logs and not low and not (f.off and f.off[-1][1] == f.now):
            out.append(f"Nothing by radio for {span(radio)}. Does the receiver run, and does the antenna point at the payload?")
        if late and f.messages is not None and "No satellite" not in x["receiver"][1]:
            out.append(f"No satellite message for {span(satellite)}.")
    again = [b.t for a, b in zip(up, up[1:]) if b.b.counter <= a.b.counter]
    if again:
        times = f" {len(again)} times, the last time" if len(again) > 1 else ""
        out.append(f"The payload's logger started again{times} at {after(60 * round((again[-1] - zero) / 60))[:-3]}.")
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


def landing(f, base):
    """Where predict.py expects it to land, or why it cannot say. For the crew only: `km` holds nine in ten of the real flights."""
    p = newest(f.record, "plan") or {}
    try:
        x = predict.landing([(m.t, *m.place) for m in f.track if m.new], p.get("ground_m") if f.site is None else f.site,
                            p.get("burst_m"), p.get("land_m_s"))
    except predict.NoEstimate as why:
        return {"why": why.args[0]}
    (east, north, _), known, doubts = seen(base, (x["lat"], x["lon"], x["ground"])), predict.figures(x), predict.doubts(x)
    return {"place": [x["lat"], x["lon"]], "east": east / 1000, "north": north / 1000, "away_km": math.hypot(east, north) / 1000,
            "point": point(math.degrees(math.atan2(east, north))), "in_s": x["time"] - f.now, "km": known[1] if known else None,
            "at": time.strftime("%H:%M", time.localtime(x["time"])), "danger": [d for d in doubts if "TOO FAST" in d],
            "text": " ".join([*(d for d in doubts if "TOO FAST" not in d), predict.proof(x)])}


def point(bearing):
    return POINTS[round(bearing / 45) % 8]


def receiver(f, phase, zero, satellite):
    """What to do with the receiver: ([a few words, why, is it urgent], until when it is off on purpose or None).

    The radio-off window shows that the satellite link works alone (mission plan 3.2). Its time was declared before the release, but the
    balloon can burst late or not at all. So the page waits until it falls below 25 km, and never gives away the only link that works.
    """
    w, t, off = window(f), None if zero is None else f.now - zero, f.off
    start, end = w or (0, 0)
    long = max(end - start, score.OFF + 30)                            # with less than 15 minutes nothing is shown
    silent = "" if f.messages is None or satellite is not None and satellite <= 900 else \
        "No satellite message yet." if satellite is None else f"No satellite message for {span(satellite)}."
    if not f.logs:
        return ["No receive log", "This page cannot tell if the receiver is on.", False], None
    if t is None:
        return [after(start), f"Stop the receiver then for {span(long)}, if it has fallen below 25 km.", False] if w else \
            ["Not declared", "The countdown asks for it.", False], None
    if w:
        try:
            w = "declared" not in score.alone(f)[1]                    # it says so if the declaration does not count
        except score.Missing:
            pass
    low, below = phase == "falling" and f.h[-1][1] <= score.HIGH, (f.above() or (None, f.burst))[1] or zero
    if off and off[-1][1] == f.now:                                    # it is off: the log ends with a stop
        end = max(off[-1][0], below) - zero + long
        for why, true in (("It has landed.", phase == "landed"), ("No window was declared in time.", not w), (silent, silent),
                          ("The window is over.", t >= end),
                          (f"The window begins at {after(start)}.", t < start - 120), ("It has not fallen below 25 km yet.", not low)):
            if true:
                return ["Start the receiver", why, True], None
        return [f"{span(end - t)} left", f"The receiver stays off until {after(end)}.", False], end
    if not w:
        return ["Not declared", "Leave the receiver on.", False], None
    if any(b - max(a, below) >= score.OFF for a, b in off):
        return ["Over", "The receiver stays on to the end.", False], None
    if phase == "landed":
        return ["Not flown", "It has landed. The receiver stays on.", False], None
    if t < start:
        return [f"In {span(start - t)}", f"Stop the receiver at {after(start)} for {span(long)}, if it has fallen below 25 km.",
                t > start - 120 and phase == "falling"], None
    if not low:
        return ["Not yet", "It has to fall below 25 km first. Leave the receiver on.", False], None
    if silent:
        return ["Not now", silent + " The radio is the only link, so leave the receiver on.", False], None
    way = plan(f)
    if way and way[-1][0] - next((s for s, m in way[1:] if m <= f.h[-1][1]), way[-1][0]) < long:
        return ["Too late", f"It lands in less than {span(long)}. Leave the receiver on.", False], None
    return ["Stop the receiver", f"Stop its program for {span(long)}, so that its log shows it.", True], None


def arrived(f):
    """Seconds since the newest satellite message came, or None."""
    if not f.messages:
        return None
    t, _, route = max(f.messages.values())
    if route == "web" and f.logs:                                      # our own computer dated it, and its clock can be ahead
        t -= max(0, f.logs[0].shift(t))
    return f.now - t


def span(seconds):
    return f"{seconds:.0f} s" if seconds < 120 else f"{seconds / 60:.0f} min"


def after(seconds):
    return f"T+{datetime.timedelta(seconds=round(seconds))}"


def timer(f):
    """When the cut-down timer fires, in seconds after the release, or None. It runs from the moment at which its pin was pulled."""
    first, n, _ = f.released()
    pin, minutes = (newest((f.record or [])[:first], kind) for kind in ("check pin", "check timer"))
    good = n is not None and pin and minutes and pin.get("value") == "yes"
    return pin["time"] + 60 * minutes["value"] - f.record[n][0]["time"] if good else None


def public(x):
    """What the camera may see of it: no coordinate, and nothing that the crew typed."""
    out = {k: x[k] for k in PUBLIC if k in x}
    return {**out, "clock": {k: k == "hold" or v for k, v in x["clock"].items()}} if "clock" in x else out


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


def clock(f, now):
    """Seconds since the release, or until the planned one. A hold stops the count."""
    e = newest(f.record, "release") or newest(f.record, "t0", "hold")
    if e and e["kind"] == "hold":
        return {"hold": str(e.get("reason", ""))}
    if e:
        return {"s": now - e["time" if e["kind"] == "release" else "at"], "release": e["kind"] == "release"}
    return {} if f.launch is None else {"s": f.now - f.launch, "release": True}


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


def marks(f, phase, off):
    """{link: [(name, state, value, target)]}. The state is met, missed, open (it can still be met) or None for no data."""
    out = {"Radio link": [], "Satellite link": []}
    for link, rows in out.items():
        for name, target, rule in score.RULES[link]:
            state, value = None, ""
            try:
                if phase != "ground":
                    state, value, _ = rule(f)
            except score.Missing:
                pass
            if value:                       # without the card no share of the packets can be a PASS, but it is on its mark
                over = phase == "landed" or name in FINAL or "declared" in value or rule is score.climb and phase == "falling"
                state = "met" if state != score.FAIL else "missed" if over else "open"
                if value == "never off" and not over and off:
                    value = f"planned from {after(off[0])}"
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
        """The text at the first of these places where it lies on nothing else, or at the very first one if there is none."""
        found, size = [], 13 * len(text)                               # as wide as on a phone, where the letters are largest
        for x, y in places:
            side = "start" if x < 80 else "end" if x > wide - 80 else "middle"
            x += 8 * ((side == "end") - (side == "start"))
            left = x - size * {"start": 0, "middle": 0.5, "end": 1}[side]
            covers = any(left < d and a < left + size and y - 20 < e and b < y + 6 for a, b, d, e in taken)
            found.append((covers, len(found), (left, y - 20, left + size, y + 6),
                          f'<text class="{name}" x="{x:.1f}" y="{y:.1f}" text-anchor="{side}">{text}</text>'))
        if not found:
            return ""
        _, _, box, label = min(found)
        taken.append(box)
        return label

    step = next((r for r in RINGS if 4 * r >= max(math.hypot(*p[1:3]) for p in (*flat, *ends))), RINGS[-1])
    corner = max(math.dist((x0, y0), c) for c in ((0, 0), (wide, 0), (0, high), (wide, high))) / scale
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {wide} {high}" role="img" aria-label="Map of the flight, north is up">']
    (x, y), south = at(*flat[-1][1:3]), sum(p[2] for p in flat) < 0    # the station's name goes to the other side of the track
    dots = [(name, *at(*p[1:3])) for name, p in events]
    taken = [(a - 7, b - 7, a + 7, b + 7) for a, b in ((x0, y0), (x, y), *(d[1:] for d in dots))] + [(wide - 45, 0, wide, 62)]
    under, above = (x0, y0 + 28), (x0, y0 - 16)
    names = [words("ground station" if station else "first position", *((above, under) if south else (under, above)))]
    names += [words(name, (a, b - 14), (a, b + 28)) for name, a, b in dots]
    if spot:
        (a, b), r = at(spot["east"], spot["north"]), scale * (spot["km"] or 0)
        out_of_it = r if r < 50 else 0                                 # below or above a small circle, inside a big one
        names.append(words("should land here", (a, b + 28 + out_of_it), (a, b - 16 - out_of_it)))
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
