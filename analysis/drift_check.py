"""Does the drift study land real balloons in the right place? Needs numpy and numcodecs.

python drift_check.py                         summarise drift_check.csv
python drift_check.py FLIGHTS [cache_folder]  rebuild it from output/csv in a clone of
                                              https://github.com/edgeofspace/historicaldata

Each real flight is simulated with ERA5 winds for its own launch hour and place, in three ways:
  winds   follows the balloon's real height through the whole flight, so only the winds and the path method are tested
  shape   uses the flight's own burst height, climb rate and fall time, with the study's climb and fall shape
  blind   uses the same burst height, climb rate and landing speed for every flight, as a plan made in advance would
"""
import csv
import datetime
import pathlib
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import drift_study as d

TABLE = pathlib.Path(__file__).with_name("drift_check.csv")
WAYS = ("winds", "shape", "blind")
EPOCH = datetime.datetime(1900, 1, 1)
TRACK_FIELDS = ("packettime", "altitude_m", "latitude", "longitude", "info")
TABLE_FIELDS = ("flight", "date", "real_km") + tuple(
    f"{way}_{what}" for way in WAYS for what in ("km", "miss_km"))


def _finite(text):
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if np.isfinite(value) else None


def track(path):
    """UTC start, then seconds, height, latitude and longitude of every fix, in time order."""
    try:
        text = pathlib.Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    reader = csv.DictReader(text.splitlines())
    names = reader.fieldnames or []
    if any(field not in names for field in TRACK_FIELDS):
        return None
    rows, when = [], []
    for row in reader:
        try:
            instant = datetime.datetime.fromisoformat(row["packettime"] or "")
        except (TypeError, ValueError):
            continue
        if not row["latitude"] or not row["altitude_m"]:
            continue
        rows.append(row)
        when.append(instant)
    # Some 2026 files give local time. The radio packet itself carries UTC as /HHMMSSh.
    shifts = []
    for r, t in zip(rows, when):
        stamp = re.match(r"[/@](\d\d)(\d\d)(\d\d)h", r["info"] or "")
        if stamp:
            h, m, s = map(int, stamp.groups())
            shifts.append(round((h * 3600 + m * 60 + s - t.hour * 3600 - t.minute * 60 - t.second) / 3600) % 24)
    if not shifts:
        return None
    shift = datetime.timedelta(hours=int(np.median(shifts)))
    fixes = {}
    for r, t in zip(rows, when):
        lat, lon, alt = _finite(r["latitude"]), _finite(r["longitude"]), _finite(r["altitude_m"])
        if lat is None or lon is None or alt is None:
            continue
        if lat == lon == 0:
            continue  # the receiver had no position yet
        fixes.setdefault(t + shift, (alt, lat, lon))
    times = sorted(fixes)
    if not times:
        return None
    seconds = np.array([(t - times[0]).total_seconds() for t in times])
    return times[0], seconds, *np.array([fixes[t] for t in times]).T


def problem(seconds, z, lat, lon):
    """Why a track cannot be used, or None. Set before any simulated landing was compared."""
    if len(seconds) < 2:
        return "too few fixes"
    if not (d.WEST + 2 < lon.min() and lon.max() < d.WEST + d.COLUMNS / 4 - 2):
        return "outside the wind grid"
    if z.max() < 15000:
        return "never reached 15 km"
    if np.diff(seconds).max() > 600:
        return "gap over 10 minutes"
    if z[0] > 3000 or z[-1] > z[0] + 3000:
        return "launch or landing not recorded"
    return None


def numbers(seconds, z):
    """Burst height, climb rate and landing speed (at 1,500 m) that give this flight's height and times."""
    top = int(z.argmax())
    unit = d.profile(z[top], 1.0, 1.0, z[0], z[-1])
    fall = sum(s for _, s in unit) - (z[top] - z[0])
    return z[top], (z[top] - z[0]) / seconds[top], fall / (seconds[-1] - seconds[top])


def winds_at(hour, cache):
    path = cache / f"h{hour}.npy"
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        np.save(path, np.stack([d.wind("u_component_of_wind", hour), d.wind("v_component_of_wind", hour)]))
    return np.load(path)[None]


def nearest_hour(start):
    return round((start - EPOCH).total_seconds() / 3600)


def rebuild(folder, cache):
    flights = []
    for path in sorted(pathlib.Path(folder).glob("eoss-???.csv")):
        got = track(path)
        why = "no UTC time" if got is None else problem(*got[1:])
        if why:
            print(f"left out {path.stem}: {why}")
        else:
            flights.append((path.stem, *got))
    with ThreadPoolExecutor(12) as pool:
        list(pool.map(lambda hour: winds_at(hour, cache), {nearest_hour(start) for _, start, *_ in flights}))
    own = [numbers(seconds, z) for _, _, seconds, z, _, _ in flights]
    common = np.median(own, axis=0)
    print("same for every flight: burst %.0f m, climb %.2f m/s, landing %.2f m/s" % tuple(common))
    with open(TABLE, "w", newline="") as out:
        table = csv.writer(out, lineterminator="\n")
        table.writerow(["flight", "date", "burst_m", "climb_m_s", "landing_m_s", "real_km"]
                       + [f"{way}_{what}" for way in WAYS for what in ("km", "miss_km")])
        for (name, start, seconds, z, lat, lon), mine in zip(flights, own):
            winds = winds_at(nearest_hour(start), cache)
            plans = {"winds": list(zip((z[1:] + z[:-1]) / 2, np.diff(seconds))),
                     "shape": d.profile(*mine, z[0], z[-1]), "blind": d.profile(*common, z[0], z[-1])}
            row = [name, start.date(), f"{mine[0]:.0f}", f"{mine[1]:.2f}", f"{mine[2]:.2f}",
                   f"{d.distance(lat[0], lon[0], lat[-1], lon[-1]):.1f}"]
            for way in WAYS:
                a, b = d.fly(winds, lat[0], lon[0], plans[way])
                row += [f"{d.distance(lat[0], lon[0], a, b)[0]:.1f}", f"{d.distance(lat[-1], lon[-1], a, b)[0]:.1f}"]
            table.writerow(row)


def summary():
    try:
        text = TABLE.read_text(encoding="utf-8", errors="replace")
    except OSError as err:
        raise ValueError(f"drift_check.csv: {err.strerror}") from err
    reader = csv.DictReader(text.splitlines())
    names = reader.fieldnames or []
    missing = [field for field in TABLE_FIELDS if field not in names]
    if missing:
        raise ValueError("drift_check.csv: missing column(s): " + ", ".join(missing))
    rows = []
    for row in reader:
        if any(_finite(row.get(field)) is None for field in TABLE_FIELDS[2:]):
            continue
        day = row.get("date") or ""
        if len(day) < 7 or not day[5:7].isdigit():
            continue
        rows.append(row)
    if not rows:
        print("0 flights on 0 days")
        return
    real = np.array([float(r["real_km"]) for r in rows])
    days = np.array([r["date"] for r in rows])
    summer = np.array([5 <= int(day[5:7]) <= 9 for day in days])
    names = np.unique(days)
    draw = np.random.default_rng(1).integers(0, len(names), (4000, len(names)))
    groups = [np.flatnonzero(days == day) for day in names]
    print(f"{len(rows)} flights on {len(names)} days, real drift {real.min():.0f} to {real.max():.0f} km")
    print("way,flights,count,median miss km,90th percentile miss km,largest miss km,"
          "mean of simulated minus real km,95% low,95% high,simulated total / real total")
    for way in WAYS:
        far, miss = (np.array([float(r[f"{way}_{what}"]) for r in rows]) for what in ("km", "miss_km"))
        for label, pick in (("all", real >= 0), ("May to September", summer), ("other months", ~summer), ("real drift over 100 km", real > 100)):
            # Flights on one day share the same wind, so whole days are redrawn, not flights.
            means = []
            for one in draw:
                chosen = np.concatenate([groups[i] for i in one])
                chosen = chosen[pick[chosen]]
                if len(chosen):
                    means.append((far - real)[chosen].mean())
            low, high = np.percentile(means, (2.5, 97.5))
            print(f"{way},{label},{pick.sum()},{np.median(miss[pick]):.1f},{np.percentile(miss[pick], 90):.1f},{miss[pick].max():.1f},"
                  f"{(far - real)[pick].mean():+.1f},{low:+.1f},{high:+.1f},{far[pick].sum() / real[pick].sum():.2f}")


if __name__ == "__main__":
    try:
        if len(sys.argv) > 1:
            rebuild(sys.argv[1], pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else "era5_cache"))
        summary()
    except ValueError as err:
        sys.exit(err)
