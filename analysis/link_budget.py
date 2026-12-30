"""Radio link budget for the 50-byte beacon out to 400 km. Standard library only.

python link_budget.py                  print the budget tables
python link_budget.py --check          compare free-space loss with a real 2019 flight
python link_budget.py --extract DIR    rebuild lora_flight_2019.csv from a clone of
                                       github.com/FabienFerrero/HAB_Relay_STM32Contest
"""
import cmath
import csv
import datetime
import json
import math
import pathlib
import re
import statistics
import sys

MHZ = 915.0
WAVELENGTH = 299.792458 / MHZ  # m
EARTH = 6371.0  # km
BENT_EARTH = EARTH * 4 / 3  # standard refraction
BEACON_BYTES = 50                 # with its seal, 45 without
BEACON_PERIOD = 10.0  # s

# SX1276 typical sensitivity in dBm (datasheet rev 7, table 10), by bandwidth in kHz and spreading factor.
SENSITIVITY = {
    125: {7: -123, 8: -126, 9: -129, 10: -132, 11: -133, 12: -136},
    500: {7: -116, 8: -119, 9: -122, 10: -125, 11: -128, 12: -130},
}
# Gains and losses in dB. LINK_BUDGET.md section 3 gives the basis of each.
TX_DBM = 17.0
TX_CABLE = -0.5
WHIP_PEAK = 0.0  # dBi at the horizon
AIR = -0.5
YAGI = 9.0
POINTING = -1.0
RX_CABLE = -2.7
SITE_NOISE = -3.0
FADE_SD = 5.0  # packet to packet
SYSTEMATIC_SD = 4.1  # whip 2, site noise 3, receiver 2, combined
CAUTIOUS = -1.28 * SYSTEMATIC_SD  # 9 in 10 cases are better than this
SOIL = 4.0  # relative permittivity of dry ground


def airtime(size, sf, bw_khz, coding=1, preamble=8):
    """Seconds on air, explicit header and CRC on (SX1276 datasheet section 4.1.1.7)."""
    symbol = 2**sf / (bw_khz * 1000)
    slow = 2 if symbol > 0.016 else 0
    blocks = math.ceil((8 * size - 4 * sf + 28 + 16) / (4 * (sf - slow)))
    return (preamble + 4.25 + 8 + max(blocks, 0) * (coding + 4)) * symbol


def allowed(sf, bw_khz, size=BEACON_BYTES):
    """How 47 CFR 15.247 lets one packet of this size be sent."""
    if bw_khz >= 500:
        return "one channel"
    return "hop 50 channels" if airtime(size, sf, bw_khz) <= 0.4 else "hop inside the packet"


def path(ground_km, height_km, mast_m=0.0):
    """Slant range in km and elevation in degrees, over a 4/3 earth."""
    a, b = BENT_EARTH + mast_m / 1000, BENT_EARTH + height_km
    angle = ground_km / BENT_EARTH
    slant = math.sqrt(a * a + b * b - 2 * a * b * math.cos(angle))
    return slant, math.degrees(math.asin((b * math.cos(angle) - a) / slant))


def lost_below(ground_km, mast_m):
    """Height in km at which the payload sets behind a smooth horizon."""
    angle = ground_km / BENT_EARTH - math.acos(BENT_EARTH / (BENT_EARTH + mast_m / 1000))
    return BENT_EARTH / math.cos(angle) - BENT_EARTH if angle > 0 else 0.0


def free_space(km, mhz=MHZ):
    return 32.45 + 20 * math.log10(km * mhz)


def whip(elevation):
    """Vertical dipole shape in dB below its peak, floored at -20 where swing fills the null."""
    e = math.radians(elevation)
    shape = math.cos(math.pi / 2 * math.sin(e)) / max(math.cos(e), 1e-6)
    return max(20 * math.log10(max(shape, 1e-6)), -20.0)


def ground(elevation, mast_m):
    """Gain in dB from the reflection off smooth, flat, dry ground, vertical polarisation."""
    s = math.sin(math.radians(elevation))
    root = math.sqrt(SOIL - 1 + s * s)
    reflection = (SOIL * s - root) / (SOIL * s + root)
    return 20 * math.log10(abs(1 + reflection * cmath.exp(-4j * math.pi * mast_m * s / WAVELENGTH)))


def margin(ground_km, height_km, sf=12, bw_khz=500, mast_m=None, extra=0.0):
    """Median dB above the level where packets start to fail. mast_m None leaves the ground out."""
    slant, elevation = path(ground_km, height_km, mast_m or 0.0)
    if elevation <= 0:
        return -math.inf
    level = TX_DBM + TX_CABLE + WHIP_PEAK + whip(elevation) - free_space(slant) + AIR + YAGI + POINTING + RX_CABLE
    if mast_m is not None:
        level += ground(elevation, mast_m)
    return level + SITE_NOISE + extra - SENSITIVITY[bw_khz][sf]


def heard(margin_db):
    """Share of beacons received when the signal scatters by FADE_SD."""
    return 0.5 * (1 + math.erf(margin_db / FADE_SD / math.sqrt(2)))


def mast_gain(site_noise=-SITE_NOISE, amplifier=False):
    """dB won by moving the receiver to the antenna (0.5 dB of cable left) or by putting a 1 dB noise figure,
    20 dB amplifier there. site_noise is what outside noise costs the planned set-up, in dB."""
    ratio = lambda db: 10 ** (db / 10)
    receiver = 174 - 10 * math.log10(500e3) + SENSITIVITY[500][12] + 20  # noise figure; SF12 decodes at -20 dB SNR
    before = ratio(receiver - RX_CABLE)
    outside = before * (ratio(site_noise) - 1)
    after = ratio(1.0) + (before - 1) / ratio(20.0) if amplifier else ratio(receiver + 0.5)
    return 10 * math.log10((before + outside) / (after + outside))


def report():
    print(f"Radio settings, {BEACON_BYTES}-byte beacon every 10 s")
    for bw, sfs in SENSITIVITY.items():
        for sf, level in sfs.items():
            t = airtime(BEACON_BYTES, sf, bw)
            print(f"  SF{sf:<2} {bw} kHz  {t:.3f} s  {t / BEACON_PERIOD:5.1%} duty  {level} dBm  {allowed(sf, bw)}")
    print("\nSF12, 500 kHz, payload at 30 km. Chances are for one beacon: expected / cautious")
    print("  km   elev  loss dB  no ground        1.6 m mast       3 m mast         lost below km")
    for km in (10, 50, 100, 200, 260, 300, 350, 400, 500):
        slant, elevation = path(km, 30)
        cells = []
        for mast in (None, 1.6, 3.0):
            m = margin(km, 30, mast_m=mast)
            cells.append(f"{m:5.1f} {heard(m):4.0%}/{heard(m + CAUTIOUS):4.0%}")
        print(f"  {km:<4} {elevation:4.1f}  {free_space(slant):6.1f}  " + "  ".join(cells) + f"  {lost_below(km, 3):6.1f}")
    print("\nThe same at 400 km as the payload comes down")
    for height in (30, 25, 20, 15, 10):
        ms = [margin(400, height, mast_m=mast) for mast in (None, 1.6, 3.0)]
        print(f"  {height} km  {path(400, height)[1]:4.1f} deg  " + "  ".join(f"{m:5.1f} {heard(m):4.0%}" for m in ms))
    for name, amplifier in (("Receiver", False), ("Amplifier", True)):
        print(f"{name} at the antenna: {mast_gain(amplifier=amplifier):+.1f} dB at this site noise, {mast_gain(0, amplifier):+.1f} dB at a silent site")


# --- Check against a real flight ---------------------------------------------------------------

DATA = pathlib.Path(__file__).with_name("lora_flight_2019.csv")
FLIGHT_START = "2019-06-11T13:28:00Z"
FLIGHT_SECONDS = 7560
NODES = ("dip", "dip2", "patch")
FLIGHT_MHZ, FLIGHT_DBM = 868.0, 14.0  # the power is the usual European setting, not stated by the authors


def seconds(stamp):
    parse = lambda s: datetime.datetime.fromisoformat(s.rstrip("Z")[:26])
    return (parse(stamp) - parse(FLIGHT_START)).total_seconds()


def signal(rssi, snr):
    """Signal power alone. Gateways report signal plus noise."""
    return rssi + snr - 10 * math.log10(1 + 10 ** (snr / 10))


def surface(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(math.radians, (lat1, lon1, lat2, lon2))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH * math.asin(math.sqrt(h))


def track(results):
    """Fresh GPS fixes as (seconds, lat, lon, height in m). Repeats of an old fix are dropped."""
    fixes, last = [], None
    for row in json.loads((results / "Sensor_polytechnice_bkp.txt").read_text()):
        t = seconds(row["time"])
        if 0 <= t < FLIGHT_SECONDS and row["gps_3"]:
            m = dict(re.findall(r"(\w+):(-?[\d.]+)", row["gps_3"]))
            fix = tuple(float(m[k]) for k in ("latitude", "longitude", "altitude"))
            if fix != last and fix[2] != 30000:  # 30000 is a filler value
                fixes.append((t, *fix))
            last = fix
    return fixes


def place(fixes, t):
    for a, b in zip(fixes, fixes[1:]):
        if a[0] <= t <= b[0]:
            f = (t - a[0]) / (b[0] - a[0])
            return [x + f * (y - x) for x, y in zip(a[1:], b[1:])]
    return None


def packets(results, node):
    """Yield (seconds, {gateway: (rssi, snr, lat, lon, height)}) for packets heard in flight."""
    with open(results / f"GW_{node}.txt", encoding="utf-8-sig") as f:
        for row in csv.reader(f):
            if len(row) < 8 or not row[0].startswith("2019-06-11") or not 0 <= seconds(row[0]) < FLIGHT_SECONDS:
                continue
            names, *columns = (json.loads(c or "[]") for c in row[1:7])
            yield seconds(row[0]), {
                n: v for n, *v in zip(names, *columns)
                if None not in v[:4] and -150 < v[0] < -20 and -25 < v[1] < 20
            }


def extract(clone):
    """One row per node, gateway and 100 km band: how often it heard the node, and how strongly."""
    results = pathlib.Path(clone) / "results"
    fixes = track(results)
    rows = []
    for node in NODES:
        sent = [(place(fixes, t), got) for t, got in packets(results, node)]
        sent = [(at, got) for at, got in sent if at]
        gateways = {n: v[2:] for _, got in sent for n, v in got.items()}
        for number, (name, (lat, lon, height)) in enumerate(sorted(gateways.items()), 1):
            bands = {}
            for at, got in sent:
                km = surface(at[0], at[1], lat, lon)
                horizon = lost_below(km, max(height or 0, 10))
                bands.setdefault(int(km // 100) * 100, []).append((km, at[2] / 1000 - horizon, got.get(name)))
            for band, seen in sorted(bands.items()):
                got = [(km, clear, *v) for km, clear, v in seen if v]
                if not got:
                    continue
                levels = [signal(g[2], g[3]) for g in got]
                q = statistics.quantiles(levels, n=4) if len(levels) >= 20 else None
                med = lambda i: statistics.median(g[i] for g in got)
                rows.append([node, number, band, f"{med(0):.0f}", f"{med(1):.1f}", len(got), len(seen), f"{med(2):.0f}",
                             f"{med(3):.1f}", f"{statistics.median(levels):.1f}", f"{(q[2] - q[0]) / 1.349:.1f}" if q else ""])
    with open(DATA, "w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow("node gateway band_km median_km km_above_horizon heard sent rssi_dbm snr_db signal_dbm spread_db".split())
        out.writerows(rows)


def _band_row(raw):
    """One table row above the horizon, or None if a field is missing, short, or not a number."""
    try:
        horizon = float(raw["km_above_horizon"])
        if not math.isfinite(horizon) or horizon <= 0:
            return None
        band = int(raw["band_km"])
        heard, sent = int(raw["heard"]), int(raw["sent"])
        if sent <= 0 or heard < 0:
            return None
        median_km = float(raw["median_km"] or 1) or 1
        signal_dbm = float(raw["signal_dbm"])
        if not math.isfinite(median_km) or median_km <= 0 or not math.isfinite(signal_dbm):
            return None
    except (KeyError, TypeError, ValueError):
        return None
    spread = raw.get("spread_db")
    try:
        spread_db = float(spread) if spread not in (None, "") else None
    except (TypeError, ValueError):
        spread_db = None
    if spread_db is not None and not math.isfinite(spread_db):
        spread_db = None
    return {"band_km": band, "median_km": median_km, "heard": heard, "sent": sent,
            "signal_dbm": signal_dbm, "spread_db": spread_db}


def bands():
    """Per 100 km band. "sent" counts log entries that at least one station heard, so shares run high."""
    try:
        f = open(DATA, encoding="utf-8-sig", errors="replace")
    except OSError:
        return {}
    rows = []
    with f:
        for raw in csv.DictReader(f):
            row = _band_row(raw)
            if row:
                rows.append(row)
    out = {}
    for band in sorted({r["band_km"] for r in rows}):
        here = [r for r in rows if r["band_km"] == band]
        busy = [r for r in here if r["heard"] >= 20]
        excess = [FLIGHT_DBM - free_space(r["median_km"], FLIGHT_MHZ) - r["signal_dbm"] for r in busy]
        shares = sorted(r["heard"] / r["sent"] for r in busy)
        spreads = [r["spread_db"] for r in busy if r["spread_db"] is not None]
        out[band] = {
            "links": len(here), "heard": sum(r["heard"] for r in here), "busy": len(busy),
            "excess": statistics.median(excess) if excess else None,
            "spread": statistics.median(spreads) if spreads else None,
            "share": statistics.median(shares) if shares else None, "best": shares[-1] if shares else None,
        }
    return out


def check():
    print("2019 flight, 868 MHz. Loss beyond free space, for links with 20 or more packets")
    for band, b in bands().items():
        line = f"  {band}-{band + 100} km  {b['links']:4} links {b['heard']:5} packets"
        if b["busy"] and b["excess"] is not None:
            line += f"  {b['busy']:3} busy: {b['excess']:+5.1f} dB"
            if b["spread"] is not None:
                line += f", spread {b['spread']:.1f} dB"
            if b["share"] is not None:
                line += f", heard {b['share']:.0%}, best {b['best']:.0%}"
        print(line)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--extract"]:
        extract(sys.argv[2])
    elif sys.argv[1:] == ["--check"]:
        check()
    else:
        report()
