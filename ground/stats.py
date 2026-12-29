"""Link and clock figures from one captured byte stream. Standard library only.

    python stats.py capture.bin > records.csv
"""
from __future__ import annotations

import csv
import sys

import beacon
from packets import NO_INTERVAL, NO_PPS, SATURATED, Record, decode

HZ = 12_000_000        # both boards count at a nominal 12 MHz
MAX_PPM = 500          # further off than any working crystal: not a clock reading
HEARTBEAT = 1.5 * HZ   # the FPGA sends a heartbeat 1.501 s after its last record: a shorter interval has none inside


def ppm(record):
    """Counter error against GPS over the last interval, or None.

    Positive means that the board's clock runs fast. After missed pulses the
    interval spans several seconds, so it is divided by the nearest whole number.
    """
    if record.flags & (NO_PPS | NO_INTERVAL | SATURATED):
        return None
    seconds = round(record.interval / HZ)
    if seconds < 1:
        return None
    error = (record.interval / (seconds * HZ) - 1) * 1e6
    return error if abs(error) <= MAX_PPM else None


def joined(a, b):
    """True if the FPGA made b right after a, by what the two count: b has no flags, and their counts are as far apart as the
    interval that b names, so a came with the pulse before it. That interval is too short for a heartbeat between them. Then no
    record lies between them, whatever their numbers say: one flipped bit in the FPGA's number looks like a million lost packets,
    or like a restart (docs/RADIATION.md, check 3)."""
    return not b.flags and b.interval == b.ticks - a.ticks < HEARTBEAT


def doubted(records):
    """The places in `records` of those whose clock reading is not used. Of two with numbers that follow each other, the later one
    without flags and the earlier one with a pulse, the counts must be as far apart as the interval of the later one. If they are
    not, a bit was flipped in one of them, and nobody can tell in which (docs/RADIATION.md, check 1). So neither is used."""
    return {i + k for i, (a, b) in enumerate(zip(records, records[1:])) for k in (0, 1)
            if not b.flags and not a.flags & NO_PPS and b.seq == a.seq + 1 and b.ticks - a.ticks != b.interval}


def summarise(data: bytes, points: int = 400) -> dict:
    records, bad_bytes = decode(data)
    doubt = doubted(records)
    out = {"received": len(records), "bad_bytes": bad_bytes, "lost": 0, "restarts": 0,
           "elapsed_s": 0.0, "longest_gap_s": 0.0, "pps": 0, "odd_intervals": 0,
           "delivery_pct": None, "pps_pct": None, "ppm_now": None, "series": []}
    clock, timed = 0.0, []
    for i, r in enumerate(records):
        if i:
            prev, together = records[i - 1], joined(records[i - 1], r)
            if not together and (r.seq <= prev.seq or r.ticks <= prev.ticks):
                out["restarts"] += 1       # what was lost around a restart is unknown
            else:
                gap = (r.ticks - prev.ticks) / HZ
                clock += gap
                out["lost"] += 0 if together else r.seq - prev.seq - 1
                out["longest_gap_s"] = max(out["longest_gap_s"], gap)
        if not r.flags & NO_PPS:
            out["pps"] += 1
            error = None if i in doubt else ppm(r)           # one that is doubted counts with the odd intervals
            if error is not None:
                timed.append((clock, error))
            elif not r.flags & NO_INTERVAL:
                out["odd_intervals"] += 1
    if records:
        out["elapsed_s"] = clock
        out["delivery_pct"] = 100 * len(records) / (len(records) + out["lost"])
        out["pps_pct"] = min(100.0, 100 * out["pps"] / (clock + 1))
    if timed:
        out["ppm_now"] = timed[-1][1]
        size = max(1, -(-len(timed) // points))
        for i in range(0, len(timed), size):
            part = timed[i : i + size]
            out["series"].append([round(sum(p[k] for p in part) / len(part), 4) for k in (0, 1)])
    return out


def summarise_beacons(data: bytes, points: int = 400) -> dict:
    """Radio link figures and the flight's state. Loss comes from the beacon counter, so only what was lost between the first beacon
    heard and the last one is in it. score.py has the figures for the whole flight."""
    return beacon_figures(*beacon.decode(data), points)


def beacon_figures(beacons, bad_bytes=0, points=400):
    out = {"received": len(beacons), "bad_bytes": bad_bytes, "lost": 0, "restarts": 0,
           "longest_gap_s": 0, "elapsed_s": 0, "delivery_pct": None, "peak_m": None,
           "last": {}, "altitude": [], "drift": []}
    start = previous = fixed = None
    for b in beacons:
        if previous:
            if b.counter > previous.counter:
                out["lost"] += b.counter - previous.counter - 1
            else:
                out["restarts"] += 1
        previous = b
        if b.valid & beacon.FIX:
            start = b.time if start is None else start
            if fixed is not None:
                out["longest_gap_s"] = max(out["longest_gap_s"], b.time - fixed)
            fixed, out["elapsed_s"] = b.time, b.time - start
            out["altitude"].append([b.time - start, b.alt_cm / 100])
        if b.valid & beacon.FPGA and b.valid & beacon.BOARD:
            error = ppm(Record(b.fpga_flags, b.fpga_seq, 0, b.fpga_interval))
            if error is not None:
                out["drift"].append([b.board_cc / 100, round(error, 3)])
    if beacons:
        out["delivery_pct"] = 100 * len(beacons) / (len(beacons) + out["lost"])
        for bit, name, value in (
                (beacon.FIX, "position", [b.lat_e7 / 1e7, b.lon_e7 / 1e7]), (beacon.FIX, "altitude_m", b.alt_cm / 100),
                (beacon.OUTSIDE, "outside_c", b.outside_cc / 100), (beacon.BOARD, "board_c", b.board_cc / 100),
                (beacon.PRESSURE, "pressure_hpa", b.pressure_pa / 100), (beacon.BATTERY, "battery_v", b.battery_mv / 1000)):
            if b.valid & bit:
                out["last"][name] = value
        out["last"]["card_ok"] = bool(b.valid & beacon.CARD)
        out["last"]["fpga_resets"] = b.fpga_resets
    if out["altitude"]:
        out["peak_m"] = max(a for _, a in out["altitude"])
    for name in ("altitude", "drift"):
        out[name] = out[name][:: max(1, -(-len(out[name]) // points))]
    return out


def write_csv(data: bytes, target) -> None:
    w = csv.writer(target, lineterminator="\n")
    w.writerow(["seq", "flags", "ticks", "interval", "ppm"])
    records = decode(data)[0]
    doubt = doubted(records)
    for i, r in enumerate(records):
        error = None if i in doubt else ppm(r)               # as on the page: a reading that is doubted is not one
        w.writerow([r.seq, r.flags, r.ticks, r.interval, "" if error is None else f"{error:.4f}"])


if __name__ == "__main__":
    with open(sys.argv[1], "rb") as f:
        write_csv(f.read(), sys.stdout)
