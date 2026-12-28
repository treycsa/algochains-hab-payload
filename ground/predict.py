"""Where the payload will land, from the beacons heard so far. Standard library only, no internet, no forecast.

    python predict.py flight1.bin flight1-satellite.bin [--ground METRES] [--burst METRES --land M_S]

The balloon drifts with the wind, so its climb measures the wind at every height. The parachute then falls through the same heights.
How fast it falls is measured on the way down. Before that the planned burst height and landing speed (at 1,500 m) are needed.
Give it all beacon files of the flight, from the receiver and from the satellite inbox. It says why when it has no honest estimate.
Checked with real flights in analysis/predict_check.py. All of them are by one group, in one area, with that group's parachutes. It shows
how far off it was for them only while this flight is like them.
"""
import argparse
import datetime
import math
import pathlib
import sys
import time
from bisect import bisect_right

import beacon

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "analysis"))
from flight_budget import air  # noqa: E402

R = 6371000                            # metres, the earth
LAYER = 250                            # metres
GAP, START = 4000, 1000                # metres of the climb that may go unheard, in one piece and at its start: more makes it clearly worse
RECENT = 300                           # seconds back over which the climb and the fall are measured
CLIMB = 20000                          # metres: a rising balloon below this has not met the winds that matter yet
SLOW, HARD = 3, 9                      # m/s: what a good parachute can land at. Hardly a minute of the real falls above 1 km was outside
HELD = 2                               # m/s: what comes down more slowly than that still hangs on the balloon, or lies on the ground
BACK = 60                              # positions before the one that is tried. Further back than that, the tries are counted
SPARE = 200_000                        # so many tries further back, in one tidying. Ours: 130 wild positions in a flight of four hours
RISE, OLD = 3.5, 3                     # m/s and hours: one real flight rose more slowly before its last kilometre, and none took longer
AHEAD = 300                            # seconds by which a position can be later than the clock of this computer
HIGH = 31000                           # metres: few real flights went higher, and until their fall was measured they were farther off
# How far real flights landed from the first estimate of each moment: (km for half of them, km for nine in ten, flights, days). The days are
# in two halves, and each figure is that of the worse half. analysis/predict_check.py makes this table.
MISS = {
    "radio": {
        "up 20": (12.0, 28.5, 61, 47), "up 25": (6.1, 21.6, 53, 42), "burst": (3.2, 9.9, 63, 48),
        "down 20": (2.1, 4.7, 61, 46), "down 15": (2.4, 5.0, 61, 46), "down 10": (1.7, 3.6, 61, 46),
        "down 5": (1.6, 3.9, 61, 46), "down 3": (1.2, 2.2, 61, 46), "down 2": (0.8, 1.9, 61, 46),
        "down 1": (0.7, 2.4, 61, 46), "up 20 high": (15.1, 30.5, 11, 11), "up 25 high": (12.9, 21.7, 11, 11),
        "burst high": (7.0, 17.8, 11, 11)
    },
    "satellite": {
        "up 20": (11.1, 28.2, 59, 46), "up 25": (6.1, 20.9, 53, 42), "burst": (2.9, 8.8, 61, 46),
        "down 20": (2.0, 3.9, 38, 32), "down 15": (2.3, 4.1, 60, 45), "down 10": (1.9, 3.3, 61, 46),
        "down 5": (1.4, 3.5, 59, 44), "down 3": (1.0, 2.8, 31, 26), "down 2": (0.9, 2.1, 40, 34),
        "down 1": (0.6, 1.9, 36, 32), "up 20 high": (15.0, 31.5, 11, 11), "up 25 high": (13.1, 22.9, 11, 11),
        "burst high": (6.9, 17.6, 11, 11)
    },
}


class NoEstimate(Exception):
    """Says why there is none, and with a second argument what to do about it here."""

    def __str__(self):
        return " ".join(self.args)


def faster(z):
    """In thin air these payloads fell faster than the formula for a parachute says: nothing up to 16 km, 14% from 23 km on."""
    return 1 + min(max(z - 16000, 0), 7000) * 2e-5


DEEP = [0.0]                           # by layer: metres of fall in the air at 1,500 m that last as long as the fall from there to 0 m
for k in range(47000 // LAYER):
    middle = (k + 0.5) * LAYER
    DEEP.append(DEEP[-1] + LAYER * math.sqrt(air(middle) / air(1500)) / faster(middle))


def deep(z):
    k = min(max(int(z // LAYER), 0), len(DEEP) - 2)
    return DEEP[k] + (DEEP[k + 1] - DEEP[k]) * (z / LAYER - k)


def step(a, b):
    """Metres to the east and to the north from fix a to fix b."""
    middle = math.radians((a[1] + b[1]) / 2)
    return math.radians((b[2] - a[2] + 180) % 360 - 180) * R * math.cos(middle), math.radians(b[1] - a[1]) * R


def tidy(fixes, spare=SPARE):
    """In time order, one for each time, without wild ones: the longest row in which the payload can have got from each to the next.
    Each is tried against those before it, newest first, until none further back can end a longer row. A wild one fits none and is
    tried against all, and thousands of them took seconds. So only `spare` tries in all, 200,000, go further back than 60 positions
    (BACK). After that, each is tried against the 60 before it and against the end of the longest row before those. The price then:
    after more than 60 wild ones in a row, only the longest row of those before them goes on, of two as long the newer one. A shorter
    one begins again."""
    fixes = sorted({f[0]: f for f in fixes}.values())
    row, last, most = [], [], []                       # for each fix: length of the longest row up to it, the one before it, longest so far
    far = None                                         # where the longest row ends, of the fixes more than BACK before this one

    def before(i):
        nonlocal spare
        yield from range(i - 1, max(i - BACK, 0) - 1, -1)
        for j in range(i - BACK - 1, -1, -1):
            if not spare:
                yield far
                break
            spare -= 1
            yield j
    for i, b in enumerate(fixes):
        best = 0, None
        if i > BACK and (far is None or row[i - BACK - 1] >= row[far]):
            far = i - BACK - 1
        for j in before(i):
            if most[j] <= best[0]:
                break
            a, dt = fixes[j], b[0] - fixes[j][0]
            if row[j] > best[0] and -200 - 250 * dt < b[3] - a[3] < 200 + 20 * dt and math.hypot(*step(a, b)) < 500 + 130 * dt:
                best = row[j], j
        row.append(best[0] + 1)
        last.append(best[1])
        most.append(max(row[i], most[-1] if most else 0))
    out, i = [], max(range(len(row)), key=lambda i: (row[i], i), default=None)
    while i is not None:
        out.append(fixes[i])
        i = last[i]
    return out[::-1]


def newest(track):
    """The part of it that belongs to the newest flight."""
    ground, high, low = min((f[3] for f in track), default=0), -1e9, None
    for i in range(len(track) - 1, -1, -1):                            # back in time: up to the top, then down to the release
        z = track[i][3]
        if low is None:
            high = max(high, z)
            low = z if z < high - 500 else None
        elif z > low + 500 and low < ground + 1500 or track[i + 1][0] - track[i][0] > 7200:
            return track[i + 1:]                                       # up again, or silent for long: that was another flight
        else:
            low = min(low, z)
    return track


def falls(track, ground):
    """How fast it falls after track[0], the last fix near the top, by the heights alone and in m/s at 1,500 m: at first sight, and
    measured without the first minute after the burst. None for what is not known yet."""
    top, *down = track
    first = None
    if len(down) > 1:
        first = fall(before(down, len(down) - 1, 20) or down[0], down[-1])
    elif down and down[-1][0] - top[0] >= 60 and fall(top, down[-1]) > HARD:
        first = fall(top, down[-1])                                    # at least that fast, because it burst later
    return first, measured([f for f in track if f[0] >= top[0] + 60], ground)


def too_fast(first, real):
    """The sentence for the crew if the parachute does not hold it, or an empty one."""
    if real is None and first is not None and first > HARD:
        return "IT FALLS TOO FAST so far. If that goes on for another minute, the parachute does not hold it."
    return "IT FALLS TOO FAST. The parachute does not hold it. Keep people away." if real is not None and real > HARD else ""


def before(track, i, seconds):
    """The newest fix that is at least so much older than track[i], or None."""
    return next((track[j] for j in range(i - 1, -1, -1) if track[i][0] - track[j][0] >= seconds), None)


def release(track, below):
    """Number of the newest fix up to which it had not risen for a minute, or None. A balloon can hang still on its way up too. But it came
    there by more than 500 m at more than 2 m/s, and that is no car."""
    for i in range(len(track) - 1, 0, -1):
        old = before(track, i, 60)
        if old and track[i][3] < below and track[i][3] - old[3] < track[i][0] - old[0] and not any(
                old[3] - f[3] > max(500, 2 * (old[0] - f[0])) for f in track[:i]):
            return i


def fall(a, b):
    """What it would land at, in m/s at 1,500 m, if it always fell as it did from fix a to fix b."""
    return (deep(a[3]) - deep(b[3])) / (b[0] - a[0])


def measured(down, ground):
    """The same from the last five minutes of the fall, or since it began to fall as if on a parachute. None in the first minute of that."""
    first, odd = before(down, len(down) - 1, RECENT), None
    begin = down.index(first) if first else 0
    for i in range(begin + 1, len(down)):
        minute = before(down, i, 60)
        if minute and (fall(minute, down[i]) > HARD or fall(minute, down[i]) < SLOW and down[i][3] > ground + 1000):
            begin, odd = i, fall(minute, down[i])                      # a balloon that still held it, or no parachute yet
    if begin == len(down) - 1 and odd is not None:
        return odd                                                     # and that is still so
    return fall(down[begin], down[-1]) if down and down[-1][0] - down[begin][0] >= 60 else None


def landing(fixes, ground=None, burst=None, land=None):
    """The estimate from [(unix time, latitude, longitude, metres above sea level)], as a dict. Raises NoEstimate."""
    track = newest(tidy(fixes))
    if len(track) < 4:
        raise NoEstimate("Fewer than four positions were heard.")
    now, high = track[-1], max(f[3] for f in track)
    top = max(i for i, f in enumerate(track) if f[3] >= high - 200)   # a balloon can float for a while before it bursts
    low = min(f[3] for f in track[: top + 1])
    if high - low < 500:
        raise NoEstimate("It has not risen by 500 m yet, or nobody heard it rise." if now[3] > high - 500 else
                         "Only the fall was heard, so the wind is not known.")
    start = release(track[: top + 1], low + (high - low) / 4)
    site = before(track, start, 60)[3] if start else None
    if ground is None and site is None:
        raise NoEstimate("It was in the air already when the first beacon came.", "Give the height of the ground with --ground.")
    if ground is None and site > low + 500:
        raise NoEstimate(f"It was heard at {low:.0f} m, and later it stayed at {site:.0f} m. Was that the launch site, or did it hang in "
                         "the air there?", "Give the height of the ground with --ground.")
    ground = site if ground is None else ground
    if site is not None and site > low + 500 and ground - low < site - ground:
        site = None                                                    # it only hung in the air there
    up = track[start or 0 : top + 1]
    falling, old = now[3] < high - 500, before(track, len(track) - 1, 60)
    dt = now[0] - old[0] if old else 0
    drifts = dt < 900 and old and math.hypot(*step(old, now)) > 100 + dt                             # something still carries it
    if falling and old and now[3] < ground + 3000 and abs(old[3] - now[3]) < 0.5 * dt and not drifts:
        raise NoEstimate(f"It has landed. Its newest position is {now[1]:.5f}, {now[2]:.5f}.")
    if now[3] <= ground:
        raise NoEstimate(f"It is at {now[3]:.0f} m, and the ground is at {ground:.0f} m.",
                         "If the landing area is lower, give its height with --ground.")

    speed, how, climb = land, "planned", None
    first, real = falls(track[top:], ground) if falling else (None, None)
    if real is not None:
        speed, how = real, "measured"
    if not falling and now[3] < CLIMB:
        raise NoEstimate(f"It is still rising at {now[3] / 1000:.1f} km, and the wind above it is not measured yet.",
                         f"Ask again above {CLIMB / 1000:g} km.")
    if speed is None or burst is None and not falling:
        raise NoEstimate(*("How fast it falls is not clear yet.",
                           "Ask again in a minute, or give the planned landing speed with --land.") if falling else
                         ("It is still rising, and its plan is not known.",
                          "Give the planned burst height with --burst and the planned landing speed with --land."))
    if speed < HELD:
        raise NoEstimate(f"At {now[3] / 1000:.1f} km it comes down so slowly that the balloon must still carry it, or it has landed.")
    wind, unheard = winds(up, ground, now[3])
    if sum(b - a for a, b in unheard) > (now[3] - ground) / 2:
        raise NoEstimate("The wind is not known in most of the heights below it, because that part of the climb was not heard, or came "
                         "before a long stop.")

    t, z, east, north = now[0], now[3], 0.0, 0.0
    if not falling:
        past = before(track, len(track) - 1, RECENT) or track[0]
        climb = (now[3] - past[3]) / (now[0] - past[0])
        if climb < 1:
            raise NoEstimate("It hardly rises any more, so nobody can tell when it will come down.")
        left = max(burst - z, 0) / climb
        e, n = step(past, now)
        east, north, t, z = e / (now[0] - past[0]) * left, n / (now[0] - past[0]) * left, t + left, max(burst, z)
    while z > ground:
        k = math.ceil(z / LAYER) - 1
        down = max(k * LAYER, ground)
        seconds, (e, n) = (deep(z) - deep(down)) / speed, wind(k)
        east, north, t, z = east + e * seconds, north + n * seconds, t + seconds, down
    lat = now[1] + math.degrees(north / R)
    lon = now[2] + math.degrees(east / (R * math.cos(math.radians((now[1] + lat) / 2))))
    return {"time": t, "lat": lat, "lon": (lon + 180) % 360 - 180, "ground": ground, "falling": falling, "how": how, "land_m_s": speed,
            "away_km": math.hypot(east, north) / 1000, "bearing": math.degrees(math.atan2(east, north)) % 360, "from": now,
            "climb_m_s": climb, "burst": burst, "plan_m_s": land, "site": site, "fall_m_s": first,
            "unheard": unheard, "hours": (now[0] - up[0][0]) / 3600,
            "moment": moment(now[3], ground, falling, how, high if falling else max(high, burst)), "log": log(track)}


def winds(up, ground, height):
    """The wind of the climb as a function: number of the layer -> metres per second to the east and to the north. And the pieces below
    `height` where it was not heard for too long, as (from, to)."""
    sums, low = {}, min(f[3] for f in up)
    unheard = [(ground, min(low, height))] if low - ground > START else []
    for a, b in zip(up, up[1:]):
        (east, north), (bottom, top) = step(a, b), sorted((a[3], b[3]))
        if top - bottom > GAP and bottom < height:
            unheard.append((max(bottom, ground), min(top, height)))
        for k in range(int(bottom // LAYER), int(top // LAYER) + 1):
            part = (min(top, (k + 1) * LAYER) - max(bottom, k * LAYER)) / (top - bottom) if top > bottom else 1
            sums[k] = [s + part * v for s, v in zip(sums.get(k, (0, 0, 0)), (b[0] - a[0], east, north))]
    known = sorted(k for k, s in sums.items() if s[0] > 0)

    def wind(k):
        seconds, east, north = sums[known[max(bisect_right(known, k) - 1, 0)]]
        return east / seconds, north / seconds
    return wind, unheard


def moment(height, ground, falling, how, top):
    """The row of MISS for an estimate. `top`: the greatest height, reached or planned."""
    if falling and how == "measured" and height - ground <= 20000:
        return next(f"down {h}" for h in (1, 2, 3, 5, 10, 15, 20) if height - ground <= 1000 * h)
    return ("burst" if falling else "up 25" if height >= 25000 else "up 20") + (" high" if top > HIGH else "")


def log(track):
    """Which column: with a beacon every 10 s, or only now and then as by satellite."""
    times = [f[0] for f in track]
    return "satellite" if sum(b - a > 60 for a, b in zip(times, times[1:])) > len(times) / 2 else "radio"


def alike(x):
    """Whether this flight is like the real ones: it climbs and falls like them, and the wind is known and not old."""
    seen = x["fall_m_s"] if x["how"] == "planned" and x["fall_m_s"] is not None else x["land_m_s"]
    good = SLOW <= seen <= HARD if x["falling"] else x["climb_m_s"] >= RISE
    return good and SLOW <= x["land_m_s"] <= HARD and x["hours"] <= OLD and not x["unheard"]


def figures(x):
    """How far off it was for them: (km for half of them, km for nine in ten, flights, days), or None."""
    return MISS[x["log"]].get(x["moment"]) if alike(x) else None


def place(fix, form="%H:%M:%S"):
    at = datetime.datetime.fromtimestamp(fix[0], datetime.timezone.utc)
    return f"{fix[1]:.5f}, {fix[2]:.5f}, {fix[3] / 1000:.1f} km high, at {at:{form}} UTC"


def where(fix, clock):
    """The newest position, and how old it is by the clock of this computer."""
    age = clock - fix[0]
    old = f"{max(age, 0):.0f} seconds ago" if age < 120 else f"{age / 60:.0f} minutes ago"
    return f"Newest position: {place(fix)}, {old if age > -5 else 'later than the clock of this computer says'}."


def timely(fixes, clock):
    """Those that can be true by the clock of this computer, and a line about the others. A beacon with a wrong date would pass for the
    newest one."""
    later = sorted(f for f in fixes if f[0] > clock + AHEAD)
    if len(later) > 3:                                                 # so many beacons do not err alike
        return fixes, f"THE CLOCK OF THIS COMPUTER IS SLOW, by at least {(later[-1][0] - clock) / 60:.0f} minutes. Set it."
    return [f for f in fixes if f[0] <= clock + AHEAD], (
        f"LEFT OUT: {len(later)} of the {len(fixes)} positions, dated later than the clock of this computer says. "
        f"If it is slow, set it. The last of them: {place(later[-1], '%d %b %Y %H:%M:%S')}." if later else "")


def doubts(x):
    """What is odd about this flight, or not known yet, as sentences."""
    speed, plan, falling, real, out = x["land_m_s"], x["plan_m_s"], x["falling"], x["how"] == "measured", []
    if fast := too_fast(x["fall_m_s"], speed if real else None):
        out.append(fast)
    elif real and plan and speed > 1.3 * plan:
        out.append("It falls much faster than planned.")
    elif real and (speed < SLOW or plan and speed < plan / 1.3):
        out.append(("That is slow for a parachute." if speed < SLOW else "It falls much more slowly than planned.") +
                   " If the balloon still holds it, it lands somewhere else.")
    elif falling and not real:
        seen = x["fall_m_s"]
        out.append("Only this one position shows a fall. If its height is wrong, so is all of this." if seen is None else
                   "It comes down slowly. The balloon can still hold it, and then it lands somewhere else." if seen < SLOW else
                   "How fast it really falls is not measured yet. In two minutes it is.")
    if not falling and x["climb_m_s"] < RISE:
        out.append("It rises slowly. It can stay up for much longer than this assumes.")
    if not falling and x["from"][3] >= x["burst"]:
        out.append("It is higher than that already. This is where it lands if it bursts now.")
    for low, high in x["unheard"]:
        out.append(f"The wind between {low / 1000:.1f} and {high / 1000:.1f} km is a guess, because that part of the climb was not heard, "
                   "or came before a long stop. It can land much farther off.")
    if x["hours"] > OLD:
        out.append(f"It was released {'at least ' * (x['site'] is None)}{x['hours']:.1f} hours ago. "
                   "The wind that it met then can have changed.")
    if x["site"] is not None and abs(x["ground"] - x["site"]) > 1500:
        out.append(f"It was released at {x['site']:.0f} m. Is the ground where it lands really at {x['ground']:.0f} METRES?")
    return out


def proof(x):
    """How far off such an estimate was for the real flights."""
    if known := figures(x):
        half, nine, flights, days = known
        return (f"Only {flights} real flights on {days} days burst above {HIGH / 1000:g} km. Half of them" if "high" in x["moment"] else
                f"At least half of {flights} real flights on {days} days") + \
            f" landed within {half:g} km of such an estimate, nine in ten within {nine:g} km."
    return "The real flights that this was tested with were not like this one, so nobody knows how far off it can be."


def words(x, clock):
    """The estimate in a few lines."""
    now, speed, plan, falling = x["from"], x["land_m_s"], x["plan_m_s"], x["falling"]
    point = "north north-east east south-east south south-west west north-west".split()[round(x["bearing"] / 45) % 8]
    to = datetime.datetime.fromtimestamp(x["time"], datetime.timezone.utc)
    real = x["how"] == "measured"
    out = [where(now, clock)]
    if real:
        out.append(f"It falls like something that lands at {speed:.1f} m/s." + (f" Planned were {plan:.1f} m/s." if plan else ""))
    elif falling:
        out.append(f"It is falling. By the plan it lands at {speed:.1f} m/s.")
    else:
        out.append(f"It rises at {x['climb_m_s']:.1f} m/s. "
                   f"By the plan it bursts at {x['burst'] / 1000:.1f} km and lands at {speed:.1f} m/s.")
    out.append(f"It should land near {x['lat']:.4f}, {x['lon']:.4f} at about {to:%H:%M} UTC, on ground at {x['ground']:.0f} m.")
    out.append(f"That is {x['away_km']:.1f} km {point} of the newest position ({x['bearing']:.0f} degrees) and "
               f"{(x['time'] - now[0]) / 60:.0f} minutes after it.")
    return "\n".join(out + doubts(x) + [proof(x)])


def between(low, high):
    def number(text):
        if not low <= float(text) <= high:
            raise argparse.ArgumentTypeError(f"{text} is not between {low} and {high}")
        return float(text)
    return number


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+", type=pathlib.Path, metavar="BEACONS.bin", help="raw beacons, from receiver.py or inbox.py")
    p.add_argument("--ground", type=between(-500, 6000), metavar="METRES",
                   help="height of the landing area. Without it, that of the launch site")
    p.add_argument("--burst", type=between(5000, 45000), metavar="METRES", help="planned burst height above the sea")
    p.add_argument("--land", type=between(2, 15), metavar="M_S", help="planned landing speed at 1,500 m")
    a = p.parse_args()
    try:
        found = [b for path in a.files for b in beacon.decode(path.read_bytes())[0] if b.valid & beacon.FIX]
    except OSError as why:
        p.error(f"{why.filename}: {why.strerror}")
    clock = time.time()
    fixes, left_out = timely([(b.time, b.lat_e7 / 1e7, b.lon_e7 / 1e7, b.alt_cm / 100) for b in found], clock)
    if left_out:
        print(left_out, flush=True)
    try:
        print(words(landing(fixes, a.ground, a.burst, a.land), clock))
    except NoEstimate as why:
        if track := tidy(fixes):
            print(where(track[-1], clock), flush=True)
        sys.exit(f"No estimate. {why}")


if __name__ == "__main__":
    main()
