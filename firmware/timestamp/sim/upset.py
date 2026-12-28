"""What one flipped register bit does to the packets of the timestamp core, as radiation could flip it. In simulation only.

    python upset.py [--moments 24]     about 20 s for each moment on one processor; needs iverilog
    python upset.py --rates            how often it would happen

The proof in ../formal shows that the core goes on by itself after any flip. This shows which numbers are wrong until then,
and which of them the programs on the ground would take for real. A flip in the FPGA's configuration is not simulated."""
import argparse
import collections
import concurrent.futures
import os
import pathlib
import random
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "ground"))
from packets import NO_INTERVAL, NO_PPS, Record, decode
from stats import HZ, ppm

REGISTERS = (("sync", 2), ("pps_q", 1), ("ticks", 48), ("last_pps", 48), ("have_pps", 1), ("quiet", 32), ("seq", 32), ("dropped", 1),
             ("shift", 144), ("left", 5), ("crc", 16), ("frame", 10), ("bits", 4), ("div", 16))  # as in tb_upset.v
NAMES = [(name, k) for name, width in REGISTERS for k in range(width)]
PERIOD, PULSE = 3000, 6103                # clocks between two pulses; when the core takes the third one
PACKET = 20 * (10 * 4 + 1)                # clocks that a packet takes in the simulation
SENDING = 20 * (10 * 104 + 1) / HZ        # part of each second in which the board sends
STEP_PPM = 1.0                            # proposed: no crystal moves this far for one second and back


def moments(count, seed=1):
    """Half of them while a packet is sent and half between two packets, each with a counter value from a flight of 3.7 hours.
    None in the last 1,400 clocks before a pulse, 3 ms on the board: what the flip sets off then would run into the next packet."""
    r = random.Random(seed)
    sending, idle = (PULSE + 3, PULSE + PACKET - 3), (PULSE + PACKET + 5, PULSE + PERIOD - 1400)
    return [(r.randint(*(sending if i % 2 else idle)), r.randrange(HZ, int(3.7 * 3600 * HZ))) for i in range(count)]


def simulate(program, folder, some, step=1):
    folder.mkdir()
    (folder / "times.txt").write_text("".join(f"{at} {start:x}\n" for at, start in some))
    subprocess.run(["vvp", "-n", str(program), f"+step={step}"], cwd=folder, check=True, capture_output=True)
    *lines, end = (folder / "upset.log").read_text().split("\n")[1:-1]
    assert end == "END", "simulation did not finish"
    return [(int(at), int(bit), decode(bytes.fromhex(sent))[0]) for at, bit, sent in (line.split(" ") for line in lines)]


def run(some, step=1):
    """[(moment, bit, packets)]. Bit -1 is the run in which nothing is flipped."""
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t)
        subprocess.run(["iverilog", "-g2012", "-o", str(t / "upset"), str(HERE.parent / "rtl/timestamp_core.v"), str(HERE / "tb_upset.v")], check=True)
        with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
            jobs = [pool.submit(simulate, t / "upset", t / str(i), [m], step) for i, m in enumerate(some)]
            return [r for j in jobs for r in j.result()]


def on_board(r, good, scale):
    """The packet with the interval that the real board would send."""
    return Record(r.flags, r.seq, r.ticks, max(0, min(good.interval + round((r.interval - good.interval) * scale), 2**32 - 1)))


def scale(at, name):
    """A flipped number is wrong by as many ticks on the board as here. A false pulse comes at a moment, and those are further apart there."""
    if name not in ("sync", "pps_q"):
        return 1
    return (10 * 104 + 1) / (10 * 4 + 1) if at < PULSE + PACKET else HZ / PERIOD


def judge(good, got, scale=1):
    """What is wrong with the packets of one run. Each entry: (kind, packets after the flip, error in ticks, error in ppm or None)."""
    by_ticks, by_seq, out, seen = {g.ticks: g for g in good}, {g.seq: g for g in good}, [], set()
    for r in got:
        g = by_ticks.get(r.ticks) or by_seq.get(r.seq)
        moved = r.ticks - g.ticks if g else 0
        if g is None or moved and abs(moved).bit_count() != 1:  # one flipped bit moves a number by a power of two
            out.append(("extra heartbeat" if r.flags & NO_PPS else "false pulse", 0, 0, None))
            continue
        seen.add(g.seq)
        nth = g.seq - 2
        if moved:
            out.append(("count", nth, moved, None))
        if r.seq != g.seq:
            out.append(("sequence", nth, r.seq - g.seq, None))
        if r.flags != g.flags:
            out.append(("flags", nth, r.flags ^ g.flags, None))
        if r.interval != g.interval and not r.flags & NO_PPS:
            out.append(("interval", nth, r.interval - g.interval, ppm(on_board(r, g, scale))))
    return out + [("lost", g.seq - 2, 0, None) for g in good if g.seq not in seen]


def believed(faults):
    """The wrong intervals that ppm() in ground/stats.py takes for a clock reading, in ppm."""
    return [error for kind, _, _, error in faults if kind == "interval" and error is not None]


def disagrees(records):
    """Proposed check 1: without a packet missing between them, two counts are as far apart as the later packet says.
    The earlier one must have come with a pulse: an interval runs from the last pulse, not from a heartbeat."""
    return any(not a.flags & NO_PPS and not b.flags and b.seq == a.seq + 1 and b.ticks - a.ticks != b.interval
               for a, b in zip(records, records[1:]))


def jumps(faults):
    """Proposed check 2: one reading stands out from those of the seconds before and after it."""
    return any(abs(error) > STEP_PPM for error in believed(faults))


def ranges(bits):
    """'ticks 0-12, 31' from [("ticks", 0), ...]"""
    bits, out = set(bits), []
    for name, _ in REGISTERS:
        runs = []
        for k in sorted(k for n, k in bits if n == name):
            if runs and runs[-1][1] == k - 1:
                runs[-1][1] = k
            else:
                runs.append([k, k])
        if runs:
            out.append(name + " " + ", ".join(f"{a}-{b}" if b > a else str(a) for a, b in runs))
    return "; ".join(out) or "none"


def study(some, step=1):
    good, rows = {}, []
    for at, bit, got in run(some, step):
        if bit < 0:
            good[at] = got
            assert [r.seq for r in got] == list(range(len(got))) and len(got) == 6, got
        else:
            rows.append((at, *NAMES[bit], judge(good[at], got, scale(at, NAMES[bit][0])), got))
    return rows


def report(rows):
    out = []
    for sending, title in ((False, "Flipped between two packets"), (True, "Flipped while a packet is sent")):
        part = [r for r in rows if (r[0] < PULSE + PACKET) == sending]
        out += [f"{title}: {len(part)} flips", f"  {'register':10}{'flips':>6}{'no harm':>9}  what is wrong (flips with it)"]
        for name, _ in REGISTERS:
            mine = [r for r in part if r[1] == name]
            kinds = collections.Counter(k for r in mine for k in {f[0] for f in r[3]})
            out.append(f"  {name:10}{len(mine):6}{sum(not r[3] for r in mine):9}  " + ", ".join(f"{k} {n}" for k, n in kinds.most_common()))
        wrong = [r for r in part if believed(r[3])]
        left = [r for r in wrong if not disagrees(r[4]) and not jumps(r[3])]
        worst = max((abs(e) for r in wrong for e in believed(r[3])), default=0)
        rest = max((abs(e) for r in left for e in believed(r[3])), default=0)
        once = [r for r in part if r[1] == "shift" and any(f[0] == "count" for f in r[3])]
        out += [f"  a wrong clock reading that the ground programs believe: {len(wrong)} of {len(part)}, up to {worst:.0f} ppm, "
                f"in at most {max((len(believed(r[3])) for r in wrong), default=0)} packet",
                "  bits: " + ranges((r[1], r[2]) for r in wrong),
                f"  still believed with both proposed checks: {len(left)}, up to {rest:.2f} ppm, bits: {ranges((r[1], r[2]) for r in left)}",
                f"  only the count is wrong, once: {len(once)}, of which check 1 finds {sum(disagrees(r[4]) for r in once)}", ""]
    return "\n".join(out)


# ==== How often. Sources are in docs/RADIATION.md.
FLUX = 4.0 * 3600             # neutrons above 10 MeV per cm2 and hour at the height where they are most, about 18 km
MARGIN = 10                   # for protons and heavier particles above that height: our guess, no source
PER_BIT = 1.26e-14            # cm2 per configuration bit: a different maker's 40 nm FPGA, measured with neutrons
CONFIGURATION = 104_090 * 8   # bits in the file for the flight FPGA, more than its configuration cells
HOURS = 3.7                   # one flight
ORBIT = 1 / 41.58             # flips a day in the configuration of a relative of the FPGA in orbit, 550 km, 45 degrees


def rates():
    """{part: expected flips in one flight}"""
    return {name: bits * PER_BIT * FLUX * HOURS for name, bits in (("registers", len(NAMES)), ("configuration", CONFIGURATION))}


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--moments", type=int, default=24)
    a.add_argument("--rates", action="store_true")
    a = a.parse_args()
    if a.rates:
        for name, n in rates().items():
            print(f"{name:14} {n:.1e} flips in a flight, once in {1 / n:,.0f} flights; with {MARGIN} times the particles once in {1 / n / MARGIN:,.0f}")
        print(f"relative of the FPGA in orbit: one hour has a flip in its configuration once in {24 / ORBIT:,.0f} hours")
    else:
        print(report(study(moments(a.moments))))


if __name__ == "__main__":
    main()
