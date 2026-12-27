"""Made-up captures for trying the dashboard. Nothing here is a measurement."""
import math
import random

import beacon
from packets import NO_INTERVAL, NO_PPS, Record, encode
from stats import HZ


def capture(seconds: int, drift, loss=0.0, outages=(), corrupt=0.0, seed=1) -> bytes:
    """drift(t) is the clock error in ppm; outages are (start, end) seconds without PPS."""
    rng, out, ticks, last, quiet, seq = random.Random(seed), bytearray(), 1000.0, None, 0.0, 0

    def send(flags, at, interval):
        nonlocal seq
        packet = bytearray(encode(Record(flags, seq, int(at), interval)))
        seq += 1
        if rng.random() < corrupt:
            packet[rng.randrange(len(packet))] ^= 1 << rng.randrange(8)
        if rng.random() >= loss:
            out.extend(packet)

    for t in range(seconds):
        ticks += HZ * (1 + drift(t) / 1e6)
        if any(a <= t < b for a, b in outages):
            quiet += 1
            if quiet % 1.501 < 1:                     # the core's 1.501 s timeout
                send(NO_PPS | NO_INTERVAL, ticks, 0)
            continue
        quiet = 0.0
        send(NO_INTERVAL if last is None else 0, ticks, 0 if last is None else int(ticks) - int(last))
        last = ticks
    return bytes(out)


def beacons(seconds: int, loss=0.05, blackout=(9000, 9180), seed=3) -> bytes:
    """An invented climb to 32 km and fall, over an invented place at 0 N 0 E."""
    rng, out, peak = random.Random(seed), bytearray(), seconds * 0.7
    for n, t in enumerate(range(0, seconds, 10)):
        alt = 32000 * t / peak if t < peak else 32000 * ((seconds - t) / (seconds - peak)) ** 1.6
        outside = 15 - 6.5 * alt / 1000 if alt < 11000 else -56.5 + max(0, alt - 20000) / 1000
        board = 20 - 28 * math.sin(math.pi * t / seconds)
        interval = round(HZ * (1 + (4 + 0.012 * (board - 25) * abs(board - 25) / 10) / 1e6))
        pressure = round(101325 * math.exp(-alt / 7200))
        b = beacon.Beacon(beacon.FIX | beacon.OUTSIDE | beacon.BOARD | beacon.BATTERY | beacon.FPGA | beacon.CARD
                          | (beacon.PRESSURE if pressure >= 30000 else 0),
                          n, 1_800_000_000 + t, t * 300, t * 900, int(alt * 100), int(outside * 100),
                          int(board * 100), pressure if pressure >= 30000 else 0, int(6300 - 0.05 * t),
                          0, t, interval)
        if rng.random() >= loss and not blackout[0] <= t < blackout[1]:
            out.extend(beacon.encode(b))
    return bytes(out)


def demo(seconds=3 * 3600):
    sky = capture(seconds, lambda t: 4 - 14 * math.sin(math.pi * t / seconds) ** 2,
                  loss=0.06, outages=[(4000, 4090)], corrupt=0.004)
    twin = capture(seconds, lambda t: 2.5 + 0.3 * math.sin(t / 1500), seed=2)
    return sky, twin
