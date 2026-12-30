"""How far do real balloons land from the estimate of ground/predict.py? Standard library only.

python predict_check.py            summarise predict_check.csv
python predict_check.py --rebuild  make it again. Reads 28 MB from https://github.com/edgeofspace/historicaldata (GPL-3.0), keeps none of it

The flights are those of drift_check.csv whose record shows the landing. Each one is played back fix by fix: at most one in every 10 s, as
our beacon would give, 5% of them lost, and again with one fix every 5 minutes, or 2 minutes from 25 km on, like our satellite messages.
The records start in the air, so 15 minutes on the ground at their first position are put before them. At every fix predict.py sees what was
heard until then, and nothing else. The first estimate of each moment counts.

Days, not flights, are dealt out in turn: "made" were used to choose the constants in predict.py, "kept" were first looked at after that.
Invented flights are played in the same way. Their rows show the tests whether the table still belongs to these two programs.
"""
import argparse
import csv
import datetime
import math
import pathlib
import random
import statistics
import sys
import time
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "ground"))
import predict  # noqa: E402

FLIGHTS, TABLE = HERE / "drift_check.csv", HERE / "predict_check.csv"
SOURCE = "https://raw.githubusercontent.com/edgeofspace/historicaldata/50fe0d69d82b84489a8928a2a9be38d6a8ab8895/output/csv/{}.csv"
MOMENTS = "up 20", "up 25", "burst", "down 20", "down 15", "down 10", "down 5", "down 3", "down 2", "down 1"
FEWEST = 10                             # flights. Fewer say nothing about nine in ten


def load(path, need=()):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as err:
        sys.exit(f"{path.name}: {err.strerror or err}")
    reader = csv.DictReader(text.splitlines())
    missing = [k for k in need if k not in (reader.fieldnames or ())]
    if missing:
        sys.exit(f"{path.name} is missing " + ", ".join(missing) + ".")
    return list(reader)


def flights():
    """The rows of drift_check.csv, each with its half of the days."""
    kept = []
    for r in load(FLIGHTS, ("flight", "date", "burst_m", "landing_m_s")):
        try:
            burst, land = float(r["burst_m"]), float(r["landing_m_s"])
        except (TypeError, ValueError):
            continue
        if not r["date"] or not all(map(math.isfinite, (burst, land))):
            continue
        kept.append(r)
    days = sorted({r["date"] for r in kept})
    return [r | {"half": ("made", "kept")[days.index(r["date"]) % 2]} for r in kept]


def plan():
    """Burst height and landing speed that a plan would have named: the same for every flight, from the days "made"."""
    made = [r for r in flights() if r["half"] == "made"]
    if not made:
        sys.exit("No planned flights remain.")
    return [statistics.median(float(r[key]) for r in made) for key in ("burst_m", "landing_m_s")]


def read(name):
    """[(unix time, latitude, longitude, height)] of a flight, straight from the source."""
    for wait in (0, 2, 5, 10, 20, 40, 60, 60, 60, 60):          # it is often busy for a moment
        time.sleep(wait)
        try:
            text = urllib.request.urlopen(SOURCE.format(name), timeout=60).read().decode("utf-8", "replace")
            break
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503):
                raise
    else:
        sys.exit("The source does not answer. Try again later.")
    fixes = []
    for r in csv.DictReader(text.splitlines()):
        if r["latitude"] and r["altitude_m"] and not float(r["latitude"]) == float(r["longitude"]) == 0:
            t = datetime.datetime.fromisoformat(r["packettime"]).replace(tzinfo=datetime.timezone.utc).timestamp()
            fixes.append((t, float(r["latitude"]), float(r["longitude"]), float(r["altitude_m"])))
    return sorted(fixes)


def touchdown(fixes):
    """The first fix on the ground, or None if the record ends in the air. It must have come down at less than 2 m/s for 20 s, lie less
    than 1,500 m above the first fix, and nothing after it may lie more than 50 m lower. Set before any estimate was compared."""
    top = max(range(len(fixes)), key=lambda i: fixes[i][3])
    for j in range(top + 1, len(fixes)):
        old = next((a for a in fixes[j - 1 : top : -1] if fixes[j][0] - a[0] >= 20), None)
        if old and fixes[j][3] < fixes[0][3] + 1500 and old[3] - fixes[j][3] < 2 * (fixes[j][0] - old[0]) \
                and min(f[3] for f in fixes[j:]) > fixes[j][3] - 50:
            return fixes[j]


def heard(fixes, name):
    """What the ground would have: by radio, and by satellite alone."""
    rng, radio, satellite, (start, *place) = random.Random(name), {}, [], fixes[0]
    for f in fixes:
        radio.setdefault(f[0] // 10, f)
    radio = [(start - s, *place) for s in range(900, 0, -10)] + [f for f in radio.values() if rng.random() >= 0.05]
    for f in radio:
        if not satellite or f[0] - satellite[-1][0] >= (120 if f[3] >= 25000 else 300):
            satellite.append(f)
    return {"radio": radio, "satellite": satellite}


def far(a, b):
    """Kilometres between two fixes."""
    return math.hypot(*predict.step(a, b)) / 1000


def play(fixes, real, burst, land):
    """{moment: (km from the estimate to the landing, the same with the real height of the ground, km from the newest fix, minutes late)}"""
    out = {}
    for n in range(len(fixes)):
        if fixes[n][0] >= real[0]:
            break
        try:
            x = predict.landing(fixes[: n + 1], None, burst, land)
            name = x["moment"].removesuffix(" high")
            if name in out or not predict.alike(x):
                continue
            true = predict.landing(fixes[: n + 1], real[3], burst, land)
        except predict.NoEstimate:
            continue
        out[name] = (far((0, x["lat"], x["lon"]), real), far((0, true["lat"], true["lon"]), real), far(x["from"], real),
                     (real[0] - x["time"]) / 60)
    return out


def invented():
    """{name: fixes} of flights with the troubles that predict.py has rules for. The formulas are their own, so they do not move with it."""
    out = {}
    for name, (burst, silent, floats, late) in {"one": (29500, (0, 0), 0, 1), "two": (32500, (3000, 6600), 0, 1.8),
                                                "three": (27000, (12000, 15800), 1500, 1.4)}.items():
        fixes, t, z, x, y, top, rest = [], 0, 1500.0, 0.0, 0.0, None, 0
        while rest < 60:
            if t % 7 == 0 and (top or not silent[0] < z < silent[1]):
                fixes.append((1.6e9 + t, y / 111000, x / 111000, z))
            top = top or (t if z >= burst else None)
            if not top:
                rise = 5 + math.sin(t / 400)
            elif t < top + floats:
                rise = -0.4
            else:
                rise = -5 * math.exp((z - 1500) / 14500) * (1 + 0.2 * math.sin(t / 130)) * (late if z > 16000 else 1)
                rest += z == 1500
            x, y = x + 9 + 14 * math.sin(z / 4000) + t / 3000, y + 11 * math.cos(z / 6500)
            t, z = t + 1, max(z + rise, 1500)
        out[name] = fixes
    return out


def lines(name, date, half, fixes, burst, land):
    """The rows of a flight for the table. None if its record does not show the landing."""
    if real := touchdown(fixes):
        return [[name, date, half, how, moment] + [f"{v:.2f}" for v in numbers] for how, some in heard(fixes, name).items()
                for moment, numbers in play(some, real, burst, land).items()]


def rebuild():
    out = ["flight,date,half,heard,moment,miss_km,miss_km_true_ground,newest_km,minutes_late".split(",")]
    for r in flights():
        some = lines(r["flight"], r["date"], r["half"], read(r["flight"]), *plan())
        print(r["flight"], "left out: the record ends in the air" if some is None else "")
        out += some or []
    for name, fixes in invented().items():
        out += lines(name, "", "invented", fixes, *plan())
    with TABLE.open("w", newline="", encoding="utf-8") as file:         # only now: half a table looks like a whole one
        csv.writer(file, lineterminator="\n").writerows(out)


def within(part, values):
    """The smallest of the values that so large a part of them does not exceed."""
    return sorted(values)[math.ceil(part * len(values) - 1e-9) - 1]


def up(km):
    """Rounded up to a tenth."""
    return math.ceil(km * 10 - 1e-9) / 10


def rows(how, moment, half):
    """Those of the table. The half "high" is all flights that burst above predict.HIGH."""
    high = set()
    if half == "high":
        for r in flights():
            try:
                burst = float(r["burst_m"])
            except (TypeError, ValueError):
                continue
            if math.isfinite(burst) and burst > predict.HIGH:
                high.add(r["flight"])
    out = []
    for r in load(TABLE, ("flight", "date", "half", "heard", "moment",
                          "miss_km", "miss_km_true_ground", "newest_km", "minutes_late")):
        if (r.get("heard"), r.get("moment")) != (how, moment):
            continue
        if r.get("half") != half and r.get("flight") not in high:
            continue
        try:
            values = [float(r[k]) for k in ("miss_km", "miss_km_true_ground", "newest_km", "minutes_late")]
        except (TypeError, ValueError):
            continue
        if not all(map(math.isfinite, values)):
            continue
        out.append(r)
    return out


def table():
    """predict.MISS, rounded up: the figure of the worse half of the days. The flights above predict.HIGH are too few for halves."""
    out = {}
    for how in predict.MISS:
        out[how] = {}
        for name in [*MOMENTS, "up 20 high", "up 25 high", "burst high"]:
            moment, high = name.removesuffix(" high"), name.endswith("high")
            parts = [rows(how, moment, half) for half in (("high",) if high else ("made", "kept"))]
            if min(map(len, parts)) >= FEWEST:
                half, nine = (max(up(within(p, [float(r["miss_km"]) for r in some])) for some in parts) for p in (0.5, 0.9))
                out[how][name] = half, nine, sum(map(len, parts)), len({r["date"] for some in parts for r in some})
    return out


def summary():
    burst, land = plan()
    used = {r["flight"] for r in load(TABLE, ("flight", "date", "half", "heard", "moment",
                                             "miss_km", "miss_km_true_ground", "newest_km", "minutes_late"))
            if r["half"] != "invented"}
    print(f"{len(used)} of {len(flights())} flights. The records of the others end in the air. "
          f"Planned for all: burst {burst:.0f} m, landing {land:.2f} m/s")
    print("half,heard,moment,flights,days,half within km,nine in ten within km,largest miss km,"
          "the same with the real height of the ground,,,"
          "newest beacon: half within km,nine in ten within km,median minutes later than estimated")
    for half in ("made", "kept", "high"):
        for how in predict.MISS:
            for moment in MOMENTS:
                if some := rows(how, moment, half):
                    miss, true, newest, late = ([float(r[k]) for r in some]
                                                for k in ("miss_km", "miss_km_true_ground", "newest_km", "minutes_late"))
                    numbers = [f(v) for v in (miss, true) for f in (lambda v: within(0.5, v), lambda v: within(0.9, v), max)]
                    numbers += [within(0.5, newest), within(0.9, newest), statistics.median(late)]
                    print(half, how, moment, len(some), len({r["date"] for r in some}), *(f"{v:.1f}" for v in numbers), sep=",")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--rebuild", action="store_true")
    if p.parse_args().rebuild:
        rebuild()
    summary()
