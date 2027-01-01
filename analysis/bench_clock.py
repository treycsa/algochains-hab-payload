"""Did the logger's card keep every clock packet of a bench test, and does the logger's temperature stand for the crystal's? For T1,
V and T2 of docs/BENCH_TESTS.md. Standard library only.

    python bench_clock.py FOLDER                            all F and B files of one test
    python bench_clock.py FOLDER --crystal READINGS.csv     also compare the temperatures

Packets carry a number, so one that is missing between two others shows. What the FPGA sent before the first packet on the card
or after the last one cannot be known from this file. Each beacon also names the newest packet the logger had, and that one has
to be on the card. When the FPGA starts again its numbers begin at 0: that is counted as a start, not as lost packets, and what
was lost just before it stays unknown.

READINGS.csv has a line "minutes,celsius" and then one line for each reading of a thermometer on the FPGA's crystal: minutes since
the payload was switched on, and degrees. A straight line is laid through crystal against logger, because the logger's chip may
be a steady amount off. What counts is how far a reading still lies from that line. "Crystal" stands for the part that makes the
FPGA's clock. On the iCEBreaker that is U7, most likely a silicon clock and not a quartz crystal (docs/PART_LIMITS.md).

With GPS pulses in the same run it also says how fast the clock really changed with the temperature.

Tested on files from the simulated flight program and on made-up readings only. Nothing here has met a real board.
"""
import argparse
import csv
import math
import pathlib
import sys
from bisect import bisect_left
from dataclasses import dataclass

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "ground"))
import beacon  # noqa: E402
import packets  # noqa: E402
from stats import HZ, ppm  # noqa: E402

NEAR_S = 30                     # a logger reading at most this far from the thermometer's

# Proposed limits for the thermometer in T2.
SCATTER_C = 2.0                 # no reading further from the line
READINGS, SPAN_C = 10, 30       # fewer readings, or a smaller range at the crystal, show nothing about the cold

# The iCEBreaker's clock is most likely a SiT2001 of +-25 ppm. Nobody publishes how steep its curve is, so T2 has to measure it.
SILICON_PPM = 25
STEP_C, STEP_READINGS = 5, 60   # the clock's error is averaged over steps of so many degrees, each with at least a minute of pulses

# The UPduino's is taken for an AT-cut quartz crystal of +-50 ppm (docs/UPDUINO_PORT.md). Such a crystal is off by A1 x + A3 x^3 ppm,
# with x in C from 25 C. A3 is typical: https://rfengineer.net/rf-oscillators/tcxo-vs-ocxo/
# A1 depends on the cut. Assumed: any value that keeps it within RATED ppm over COLD to HOT.
A3, REFERENCE, RATED, COLD, HOT = 1.1e-4, 25, 50, -40, 85


@dataclass
class Clock:
    packets: int = 0            # on the card
    missing: int = 0            # numbers left out between two packets
    dropped: int = 0            # packets in which the FPGA says that it had to drop one
    starts: int = 0             # of the FPGA
    first: int = 0              # number of the first packet on the card
    bad_bytes: int = 0
    beacons: int = 0
    silent: int = 0             # beacons without a fresh packet, after the first one that had one
    unknown: int = 0            # beacons whose packet is not on the card


def read_clock(clock_files, beacon_files):
    """What the files hold, oldest first. Returns the counts, the packets of the FPGA's first run and all beacons."""
    out, records, run = Clock(), [], []
    for data in clock_files:
        found, bad = packets.decode(data)
        records += found
        out.bad_bytes += bad
    out.packets = len(records)
    out.first = records[0].seq if records else 0
    before = None
    for r in records:
        if before is None or r.seq <= before.seq or r.ticks <= before.ticks:
            out.starts += 1
        else:
            out.missing += r.seq - before.seq - 1
        out.dropped += bool(r.flags & packets.DROPPED)
        if out.starts == 1:
            run.append(r)
        before = r
    beacons = [b for data in beacon_files for b in beacon.decode(data)[0]]
    out.beacons = len(beacons)
    on_card = {(r.flags & 15, r.seq, r.interval) for r in records}
    heard = False
    for b in beacons:
        if b.valid & beacon.FPGA:
            heard = True
            out.unknown += (b.fpga_flags, b.fpga_seq, b.fpga_interval) not in on_card
        else:
            out.silent += heard
    return out, run, beacons


def judge_clock(c):
    """(state, why)"""
    if not c.packets:
        noise = f" The files hold {c.bad_bytes:,} bytes that are no packets." if c.bad_bytes else ""
        return "NO FPGA DATA", "Check the wire from the FPGA and the version of the logger's program." + noise
    if not c.beacons:
        return "NOT JUDGED", "There are no beacons to compare with."
    faults = [f"{text}: {n:,}" for n, text in (
        (c.missing, "packets missing"), (c.dropped, "packets dropped by the FPGA"), (c.starts - 1, "new starts of the FPGA"),
        (c.silent, "beacons without a fresh packet"), (c.unknown, "beacons whose packet is not on the card")) if n]
    return ("FAIL", "; ".join(faults) + ".") if faults else ("PASS", "Every number is there.")


def board_history(run, beacons):
    """[(seconds since the FPGA started, logger's temperature)], by the FPGA's own clock and only until it starts again."""
    ticks = {(r.flags & 15, r.seq, r.interval): r.ticks for r in run}
    out = []
    for b in beacons:
        at = ticks.get((b.fpga_flags, b.fpga_seq, b.fpga_interval))
        if at is not None and b.valid & beacon.FPGA and b.valid & beacon.BOARD and (not out or at / HZ > out[-1][0]):
            out.append((at / HZ, b.board_cc / 100))
    return out


def read_thermometer(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        if not {"minutes", "celsius"} <= set(rows.fieldnames or ()):
            return []
        out = []
        for row in rows:
            try:
                minutes, celsius = float(row["minutes"]), float(row["celsius"])
            except (TypeError, ValueError):
                continue
            if math.isfinite(minutes) and math.isfinite(celsius):
                out.append((60 * minutes, celsius))
        return out


def pair(history, readings):
    """[(logger, crystal)] for each reading that has a logger's temperature close to it."""
    times, out = [t for t, _ in history], []
    for t, crystal in readings:
        i = bisect_left(times, t)
        near = history[max(0, i - 1) : i + 1]
        if near and min(abs(t - s) for s, _ in near) <= NEAR_S:
            (t0, c0), (t1, c1) = near[0], near[-1]
            share = min(1, max(0, (t - t0) / (t1 - t0))) if t1 > t0 else 0
            out.append((c0 + share * (c1 - c0), crystal))
    return out


def line(pairs):
    """offset, slope and largest distance of crystal = offset + slope x logger, by least squares."""
    n = len(pairs)
    mx, my = (sum(p[k] for p in pairs) / n for k in (0, 1))
    spread = sum((x - mx) ** 2 for x, _ in pairs)
    if not spread:
        return None
    slope = sum((x - mx) * (y - my) for x, y in pairs) / spread
    offset = my - slope * mx
    return offset, slope, max(abs(y - offset - slope * x) for x, y in pairs)


def steepest(at_least):
    """The most ppm per degree that such a crystal can have between at_least and HOT, whatever its A1."""
    ends = [t - REFERENCE for t in (COLD, HOT)]
    bounds = [sorted((s * RATED - A3 * x**3) / x for s in (-1, 1)) for x in ends]
    low, high = max(b[0] for b in bounds), min(b[1] for b in bounds)
    slopes = [a1 + 3 * A3 * x * x for a1 in (low, high) for x in (0, at_least - REFERENCE, ends[1])]
    return max(map(abs, slopes))


def judge_crystal(pairs):
    span = max((y for _, y in pairs), default=0) - min((y for _, y in pairs), default=0)
    fit = line(pairs) if pairs else None
    if len(pairs) < READINGS or span < SPAN_C or not fit:
        return "NOT JUDGED", f"{len(pairs)} usable readings over {span:.1f} C. It takes {READINGS} over {SPAN_C} C."
    offset, slope, worst = fit
    how = f"crystal = {offset:.2f} + {slope:.3f} x logger. The furthest of {len(pairs)} readings lies {worst:.2f} C from that."
    return ("PASS" if worst <= SCATTER_C else "FAIL"), how


def measured_slope(run, history):
    """The most ppm per C by which the clock's error changed from one step of the logger's temperature to the next, or None."""
    times, steps = [t for t, _ in history], {}
    for r in run:
        error, i = ppm(r), bisect_left(times, r.ticks / HZ)
        if error is not None and i < len(times) and times[i] - r.ticks / HZ <= NEAR_S:
            steps.setdefault(math.floor(history[i][1] / STEP_C), []).append((history[i][1], error))
    means = {k: [sum(p[n] for p in v) / len(v) for n in (0, 1)] for k, v in steps.items() if len(v) >= STEP_READINGS}
    slopes = [abs((means[k + 1][1] - e) / (means[k + 1][0] - c)) for k, (c, e) in means.items() if k + 1 in means]
    return max(slopes, default=None)


def show(c, crystal=None, slope=None):
    state, why = judge_clock(c)
    out = [f"Clock packets on the card   {c.packets:,}, the first has number {c.first}",
           f"Missing between them        {c.missing:,}",
           f"Dropped by the FPGA         {c.dropped:,}",
           f"Starts of the FPGA          {c.starts} (1 means that it never started again)",
           f"Damaged bytes               {c.bad_bytes:,}",
           f"Beacons without a packet    {c.silent:,} of {c.beacons:,}",
           f"Beacon's packet not on card {c.unknown:,}",
           f"Clock packets: {state}. {why}"] if c.packets else [f"Clock packets: {state}. {why}"]
    if crystal is not None:
        out.append("Temperature: {}. {}".format(*judge_crystal(crystal)))
        out.append("Clock against temperature: no steady GPS pulses over two steps, so its steepness is not known." if slope is None else
                   f"Clock against temperature: at most {slope:.2f} ppm for each C, so {SCATTER_C:.0f} C are up to {SCATTER_C * slope:.1f} ppm.")
    return "\n".join(out)


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("folder", type=pathlib.Path)
    a.add_argument("--crystal", type=pathlib.Path, metavar="READINGS.csv")
    a = a.parse_args()
    clock_files, beacon_files = ([p.read_bytes() for p in sorted(a.folder.glob(f"{kind}[0-9]*.BIN"))] for kind in "FB")
    if not clock_files and not beacon_files:
        sys.exit(f"There are no F or B files in {a.folder}.")
    c, run, beacons = read_clock(clock_files, beacon_files)
    history = board_history(run, beacons)
    crystal = pair(history, read_thermometer(a.crystal)) if a.crystal else None
    print(show(c, crystal, measured_slope(run, history)))
    sys.exit(judge_clock(c)[0] != "PASS" or crystal is not None and judge_crystal(crystal)[0] != "PASS")


if __name__ == "__main__":
    main()
