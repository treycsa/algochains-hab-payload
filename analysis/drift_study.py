"""How far past winds would have carried this flight. Needs numpy and numcodecs (pip install numpy numcodecs).

python drift_study.py sites.csv [cache_folder]

sites.csv has the columns name,lat,lon. Keep it out of this public repository: it says where we may launch.
The first run downloads a few GB of ERA5 winds from Google's public bucket and keeps 540 MB in the cache folder.
"""
import csv
import datetime
import http.client
import math
import pathlib
import struct
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import flight_budget as f

BUCKET = "https://storage.googleapis.com/gcp-public-data-arco-era5/ar/full_37-1h-0p25deg-chunk-1.zarr-v3/"
YEARS = range(2021, 2026)
DAYS = (3, 10, 17, 24)  # of every month
HOUR = 17  # UTC
# Pressure levels used (hPa), and their places in the ERA5 file.
PRESSURE = [5, 7, 10, 20, 30, 50, 70, 100, 150, 200, 250, 300, 350, 400, 450, 500, 600, 700, 775, 825, 875, 925, 975, 1000]
PLACES = [3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 16, 17, 18, 19, 20, 21, 23, 25, 27, 29, 31, 33, 35, 36]
NORTH, WEST, ROWS, COLUMNS = 46.0, -130.0, 84, 140  # corner and size of the 0.25 degree grid kept
GROUND = 1000.0  # m, launch and landing height
CASES = {"normal": (32000.0, 5.0, 4.5), "high and slow": (33500.0, 5.0, 3.5)}  # burst m, climb m/s, landing m/s at 1,500 m. Normal landing matches the reviewed two-cut-down design [estimated].


def fetch(url, first, last):
    for attempt in range(4):
        try:
            request = urllib.request.Request(url, headers={"Range": f"bytes={first}-{last}"})
            return urllib.request.urlopen(request, timeout=60).read()
        except (OSError, http.client.HTTPException):
            if attempt == 3:
                raise
            time.sleep(1 + attempt)


def wind(name, hour):
    """One wind component on our grid at every level. Reads only the compressed blocks that hold it."""
    from numcodecs import blosc
    url = f"{BUCKET}{name}/{hour}.0.0.0"
    row = 1440 * 4
    top = round((90 - NORTH) * 4)
    left = round((WEST + 360) * 4)
    head = fetch(url, 0, 16383)
    version, codec, flags, size, total, block, packed = struct.unpack("<BBBBIII", head[:16])
    count = -(-total // block)
    starts = struct.unpack(f"<{count}i", head[16:16 + 4 * count])
    order = sorted(starts) + [packed]
    ends = dict(zip(order, order[1:]))
    out = []
    for place in PLACES:
        a = (place * 721 + top) * row
        b = a + ROWS * row
        lo, hi = a // block, (b - 1) // block
        used = starts[lo:hi + 1]
        data = fetch(url, min(used), max(ends[s] for s in used) - 1)
        header = 16 + 4 * len(used)
        frame = struct.pack("<BBBBIII", version, codec, flags, size, min(total - lo * block, len(used) * block), block, header + len(data))
        frame += struct.pack(f"<{len(used)}i", *[s - min(used) + header for s in used]) + data
        raw = blosc.decompress(frame)[a - lo * block:b - lo * block]
        out.append(np.frombuffer(raw, "<f4").reshape(ROWS, 1440)[:, left:left + COLUMNS])
    return np.stack(out)


def load(cache):
    """Winds as flight, component, level, row, column."""
    cache.mkdir(parents=True, exist_ok=True)
    years = []
    for year in YEARS:
        path = cache / f"w{year}.npy"
        if not path.exists():
            def one(when):
                hour = int((datetime.datetime(year, *when, HOUR) - datetime.datetime(1900, 1, 1)).total_seconds() // 3600)
                return np.stack([wind("u_component_of_wind", hour), wind("v_component_of_wind", hour)])
            with ThreadPoolExecutor(24) as pool:
                got = np.stack(list(pool.map(one, [(m, d) for m in range(1, 13) for d in DAYS])))
            assert np.isfinite(got).all()
            np.save(path, got)
        try:
            got = np.load(path)
        except (OSError, ValueError, EOFError) as error:
            raise ValueError(f"{path.name}: not a wind cache") from error
        if not np.isfinite(got).all():
            raise ValueError(f"{path.name}: wind cache is not finite")
        years.append(got)
    return np.concatenate(years)


def height(hpa):
    """Height (m) of a pressure in the 1976 standard atmosphere."""
    low, high = 0.0, 47000.0
    for _ in range(50):
        mid = (low + high) / 2
        h = 6356766.0 * mid / (6356766.0 + mid)
        base, temp, lapse = max(layer for layer in f.LAYERS if layer[0] <= h)
        pressure = f.air(mid) * f.R * (temp + lapse * (h - base)) / f.M_AIR / 100
        low, high = (mid, high) if pressure > hpa else (low, mid)
    return low


HEIGHTS = np.array([height(p) for p in PRESSURE])


def slices(low, high, step=250.0):
    """Middle height and thickness of every layer from low to high."""
    try:
        low, high, step = float(low), float(high), float(step)
    except (TypeError, ValueError) as error:
        raise ValueError("slice heights and step must be numbers") from error
    if not all(map(math.isfinite, (low, high, step))) or step <= 0:
        raise ValueError("slice step must be a finite number greater than 0")
    if high <= low:
        raise ValueError("slice top must be above the bottom")
    count = max(1, math.ceil((high - low) / step))
    thick = (high - low) / count
    return [(low + (i + 0.5) * thick, thick) for i in range(count)]


def profile(burst, up, land, start=GROUND, end=GROUND):
    """Middle height and seconds of every step, up and then down."""
    try:
        burst, up, land, start, end = map(float, (burst, up, land, start, end))
    except (TypeError, ValueError) as error:
        raise ValueError("profile numbers must be finite") from error
    if not all(map(math.isfinite, (burst, up, land, start, end))):
        raise ValueError("profile numbers must be finite")
    if up <= 0 or land <= 0:
        raise ValueError("climb and landing speeds must be greater than 0")
    if burst <= start or burst <= end:
        raise ValueError("burst height must be above launch and landing")
    fall = land * math.sqrt(f.air(1500))
    return ([(z, thick / up) for z, thick in slices(start, burst)]
            + [(z, thick * math.sqrt(f.air(z)) / fall) for z, thick in reversed(slices(end, burst))])


def fly(winds, lat, lon, steps):
    """Landing latitudes and longitudes, one per flight. Winds stay fixed during the flight."""
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError) as error:
        raise ValueError("lat and lon must be numbers") from error
    if not (math.isfinite(lat) and math.isfinite(lon)):
        raise ValueError("lat and lon must be finite")
    day = np.arange(len(winds))
    lats, lons = np.full(len(winds), lat), np.full(len(winds), lon)
    for z, seconds in steps:
        i = int(np.clip(np.searchsorted(-HEIGHTS, -z), 1, len(HEIGHTS) - 1))
        share = min(max((z - HEIGHTS[i]) / (HEIGHTS[i - 1] - HEIGHTS[i]), 0), 1)
        y, x = np.clip((NORTH - lats) * 4, 0, ROWS - 1.01), np.clip((lons - WEST) * 4, 0, COLUMNS - 1.01)
        r, c = y.astype(int), x.astype(int)
        dy, dx = y - r, x - c

        def at(part, level):
            w = winds[day, part, level]
            return ((1 - dy) * ((1 - dx) * w[day, r, c] + dx * w[day, r, c + 1])
                    + dy * ((1 - dx) * w[day, r + 1, c] + dx * w[day, r + 1, c + 1]))
        u, v = ((1 - share) * at(part, i) + share * at(part, i - 1) for part in (0, 1))
        lats = lats + v * seconds / 111195
        lons = lons + u * seconds / (111195 * np.cos(np.radians(lats)))
    return lats, lons


def distance(lat, lon, lats, lons):
    a, b, c, d = map(np.radians, (lat, lon, lats, lons))
    return 6371 * 2 * np.arcsin(np.sqrt(np.sin((c - a) / 2) ** 2 + np.cos(a) * np.cos(c) * np.sin((d - b) / 2) ** 2))


def load_sites(path):
    """Read name,lat,lon. An empty file is no sites. Damaged cards raise ValueError."""
    path = pathlib.Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"{path.name}: not UTF-8") from error
    except OSError as error:
        raise ValueError(f"{path.name}: {error.strerror}") from error
    reader = csv.DictReader(text.splitlines())
    names = reader.fieldnames
    if not names:
        return []
    missing = {"name", "lat", "lon"} - set(names)
    if missing:
        raise ValueError(f"{path.name}: missing required column(s): {', '.join(sorted(missing))}")
    sites = []
    for line, row in enumerate(reader, 2):
        if None in row or any(row[column] is None for column in ("name", "lat", "lon")):
            raise ValueError(f"{path.name}:{line}: row has missing or extra values")
        try:
            lat, lon = float(row["lat"]), float(row["lon"])
        except ValueError:
            raise ValueError(f"{path.name}:{line}: lat and lon must be numbers") from None
        if not (math.isfinite(lat) and math.isfinite(lon)):
            raise ValueError(f"{path.name}:{line}: lat and lon must be finite")
        if not -90 <= lat <= 90:
            raise ValueError(f"{path.name}:{line}: lat must be between -90 and 90")
        sites.append((row["name"], lat, lon))
    return sites


def main():
    if len(sys.argv) < 2:
        raise SystemExit("usage: drift_study.py sites.csv [cache_folder]")
    try:
        sites = load_sites(sys.argv[1])
        winds = load(pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else "era5_cache"))
    except (OSError, ValueError) as error:
        raise SystemExit(f"drift_study: {error}") from None
    months = np.tile(np.repeat(np.arange(1, 13), len(DAYS)), len(YEARS))
    seasons = {"May to September": (months > 4) & (months < 10), "other months": (months < 5) | (months > 9)}
    for case, numbers in CASES.items():
        steps = profile(*numbers)
        print(f"\n{case}: {sum(s for _, s in steps) / 3600:.1f} h\nsite,season,flights,median km,90th percentile km,longest km,over 200 km,over 400 km")
        for name, lat, lon in sites:
            far = distance(lat, lon, *fly(winds, lat, lon, steps))
            for season, pick in seasons.items():
                d = far[pick]
                print(f"{name},{season},{len(d)},{np.median(d):.0f},{np.percentile(d, 90):.0f},{d.max():.0f},{(d > 200).sum()},{(d > 400).sum()}")


if __name__ == "__main__":
    main()
