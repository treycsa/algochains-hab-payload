"""Link and clock figures from one captured byte stream. Standard library only.

    python stats.py capture.bin > records.csv
"""
from __future__ import annotations

import csv
import sys

from packets import NO_INTERVAL, NO_PPS, SATURATED, decode

HZ = 12_000_000        # both boards count at a nominal 12 MHz
MAX_PPM = 500          # further off than any working crystal: not a clock reading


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


def summarise(data: bytes, points: int = 400) -> dict:
    records, bad_bytes = decode(data)
    out = {"received": len(records), "bad_bytes": bad_bytes, "lost": 0, "restarts": 0,
           "elapsed_s": 0.0, "longest_gap_s": 0.0, "pps": 0, "odd_intervals": 0,
           "delivery_pct": None, "pps_pct": None, "ppm_now": None, "series": []}
    clock, timed = 0.0, []
    for i, r in enumerate(records):
        if i:
            prev = records[i - 1]
            if r.seq <= prev.seq or r.ticks <= prev.ticks:
                out["restarts"] += 1       # what was lost around a restart is unknown
            else:
                gap = (r.ticks - prev.ticks) / HZ
                clock += gap
                out["lost"] += r.seq - prev.seq - 1
                out["longest_gap_s"] = max(out["longest_gap_s"], gap)
        if not r.flags & NO_PPS:
            out["pps"] += 1
            error = ppm(r)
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


def write_csv(data: bytes, target) -> None:
    w = csv.writer(target, lineterminator="\n")
    w.writerow(["seq", "flags", "ticks", "interval", "ppm"])
    for r in decode(data)[0]:
        error = ppm(r)
        w.writerow([r.seq, r.flags, r.ticks, r.interval, "" if error is None else f"{error:.4f}"])


if __name__ == "__main__":
    with open(sys.argv[1], "rb") as f:
        write_csv(f.read(), sys.stdout)
