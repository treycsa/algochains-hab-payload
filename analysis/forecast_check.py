"""How far wrong is a drift forecast for one day? Needs numpy, numcodecs and eccodes.

python forecast_check.py sites.csv [cache_folder] [private_table.csv]

Takes past ensemble forecasts (30 runs of NOAA's GEFS for the same hour, from NOAA's public archive), flies the drift
study's normal flight through every run, and compares the landings with the one the ERA5 wind record gives.
Keep sites.csv and private_table.csv out of this public repository: daily drifts can be matched to a place.
The first run downloads about 100 GB and keeps about 3 GB.
"""
import csv
import datetime
import http.client
import pathlib
import sys
import urllib.request
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import numpy as np

import drift_check as c
import drift_study as d

BUCKET = "https://noaa-gefs-pds.s3.amazonaws.com/"
LEVELS = [5, 7, 10, 20, 30, 50, 70, 100, 150, 200, 250, 300, 400, 500, 600, 700, 850, 925]
RUNS = range(1, 31)
HOUR = 18  # UTC. The forecasts are kept every 3 hours; the study launches at 17:00.
LEADS = (18, 66)  # hours ahead: the run of the night before, and the run two days earlier
LIMIT = 200  # km, May to September
ROWS, COLUMNS = d.ROWS // 2 + 1, d.COLUMNS // 2 + 1  # the same corner as the study's grid, at 0.5 degree


def parts(index):
    """(level, component) -> first and last byte, from a GRIB index file."""
    parsed = []
    for line in index.splitlines():
        if not line:
            continue
        fields = line.split(":")
        if len(fields) < 5:
            continue
        try:
            start = int(fields[1])
        except ValueError:
            continue
        parsed.append((start, fields))
    starts = [start for start, _ in parsed] + [None]
    found = {}
    for i, (start, fields) in enumerate(parsed):
        if fields[3] in ("UGRD", "VGRD") and fields[4].endswith(" mb"):
            try:
                level = int(fields[4][:-3])
            except ValueError:
                continue
            later = next((s for s in starts[i + 1:] if s is None or s > start), None)
            found[level, "UV".index(fields[3][0])] = (start, later and later - 1)
    return found


def unpack(message):
    import eccodes
    handle = eccodes.codes_new_from_message(message)
    try:
        assert eccodes.codes_get(handle, "Ni") == 720 and eccodes.codes_get(handle, "latitudeOfFirstGridPointInDegrees") == 90
        values = eccodes.codes_get_values(handle).reshape(361, 720)
    finally:
        eccodes.codes_release(handle)
    top, left = round((90 - d.NORTH) * 2), round((d.WEST + 360) * 2)
    return values[top:top + ROWS, left:left + COLUMNS]


def run(day, lead, number):
    """One forecast run as component, level, row, column."""
    start = datetime.datetime.combine(day, datetime.time(HOUR)) - datetime.timedelta(hours=lead)
    out = np.full((2, len(LEVELS), ROWS, COLUMNS), np.nan, "f4")
    for kind in "ab":
        url = (f"{BUCKET}gefs.{start:%Y%m%d}/{start:%H}/atmos/pgrb2{kind}p5/"
               f"gep{number:02d}.t{start:%H}z.pgrb2{kind}.0p50.f{lead:03d}")
        idx = urllib.request.urlopen(url + ".idx", timeout=60).read().decode("utf-8", "replace")
        for (level, part), (first, last) in parts(idx).items():
            if level in LEVELS:
                out[part, LEVELS.index(level)] = unpack(d.fetch(url, first, "" if last is None else last))
    assert np.isfinite(out).all(), url
    return out


def runs(task):
    """All 30 runs for one day and lead, or None where the archive lacks one."""
    day, lead, cache = task
    path = cache / f"gefs{day:%Y%m%d}f{lead:03d}.npy"
    if not path.exists():
        try:
            with ThreadPoolExecutor(15) as pool:
                got = np.stack(list(pool.map(lambda number: run(day, lead, number), RUNS)))
        except (OSError, http.client.HTTPException, AssertionError, UnicodeDecodeError, ValueError, IndexError) as error:
            print(f"left out {day} at {lead} h: {error}", flush=True)
            return None
        part = path.with_suffix(".part.npy")
        np.save(part, got.astype("f2"))
        part.rename(path)
    return path


def on_study_grid(winds):
    """Forecast winds (run, component, level, row, column) on the drift study's levels and 0.25 degree grid."""
    winds = winds.astype("f4")
    fine = np.empty(winds.shape[:3] + (2 * ROWS - 1, 2 * COLUMNS - 1), "f4")
    fine[..., ::2, ::2] = winds
    fine[..., 1::2, ::2] = (winds[..., 1:, :] + winds[..., :-1, :]) / 2
    fine[..., 1::2] = (fine[..., :-1:2] + fine[..., 2::2]) / 2
    fine = fine[..., :d.ROWS, :d.COLUMNS]
    mine = np.array([d.height(p) for p in LEVELS])  # falling
    out = np.empty(fine.shape[:2] + (len(d.HEIGHTS),) + fine.shape[3:], "f4")
    for k, z in enumerate(d.HEIGHTS):
        i = int(np.clip(np.searchsorted(-mine, -z), 1, len(mine) - 1))
        share = min(max((z - mine[i]) / (mine[i - 1] - mine[i]), 0), 1)
        out[:, :, k] = (1 - share) * fine[:, :, i] + share * fine[:, :, i - 1]
    return out


def one_day(task):
    day, lead, cache, sites = task
    path = runs((day, lead, cache))
    if path is None:
        return []
    forecast = on_study_grid(np.load(path))
    hour = c.nearest_hour(datetime.datetime.combine(day, datetime.time(HOUR)))
    record = c.winds_at(hour, cache)
    steps, rows = d.profile(*d.CASES["normal"]), []
    for name, lat, lon in sites:
        lats, lons = d.fly(forecast, lat, lon, steps)
        a, b = d.fly(record, lat, lon, steps)
        middle = lats.mean(), lons.mean()
        far = d.distance(lat, lon, lats, lons)
        rows.append([name, day, lead, *np.percentile(far, (50, 90)), far.max(), d.distance(lat, lon, a, b)[0],
                     d.distance(*middle, a, b)[0], np.percentile(d.distance(*middle, lats, lons), 90)])
    return rows


COLUMN_NAMES = ["area", "date", "lead_h", "median_km", "p90_km", "max_km", "record_km", "miss_km", "radius90_km"]


def summary(rows):
    print("lead,season,area,days,median miss km,90th percentile miss km,largest miss km,record past forecast 90th percentile %,"
          "by km (90th percentile),landing outside 90% circle %,forecast over 200,record over 200,both,record over 200 but forecast not")
    for lead in LEADS:
        for season in ("May to September", "other months"):
            for area in ["all"] + sorted({r[0] for r in rows}):
                pick = np.array([r[3:] for r in rows if r[2] == lead and (5 <= r[1].month <= 9) == (season[0] == "M") and area in ("all", r[0])])
                if not len(pick):
                    continue
                _, p90, _, record, miss, radius = pick.T
                stop, over = p90 > LIMIT, record > LIMIT
                print(f"{lead},{season},{area},{len(pick)},{np.median(miss):.0f},{np.percentile(miss, 90):.0f},{miss.max():.0f},"
                      f"{100 * (record > p90).mean():.0f},{np.percentile(record - p90, 90):+.0f},{100 * (miss > radius).mean():.0f},"
                      f"{stop.sum()},{over.sum()},{(stop & over).sum()},{(over & ~stop).sum()}")


def main():
    cache = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else "era5_cache")
    cache.mkdir(parents=True, exist_ok=True)
    sites = [(r["name"], float(r["lat"]), float(r["lon"])) for r in csv.DictReader(open(sys.argv[1]))]
    days = [datetime.date(y, m, day) for y in d.YEARS for m in range(1, 13) for day in d.DAYS]
    tasks = [(day, lead, cache, sites) for lead in LEADS for day in days if lead == LEADS[0] or 5 <= day.month <= 9]
    with ProcessPoolExecutor(5) as pool:
        rows = [row for got in pool.map(one_day, tasks) for row in got]
    if len(sys.argv) > 3:
        with open(sys.argv[3], "w", newline="") as out:
            csv.writer(out).writerows([COLUMN_NAMES] + rows)
    summary(rows)


if __name__ == "__main__":
    main()
