"""Made-up captures for trying the dashboard. Nothing here is a measurement."""
import math
import random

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


def demo(seconds=3 * 3600):
    sky = capture(seconds, lambda t: 4 - 14 * math.sin(math.pi * t / seconds) ** 2,
                  loss=0.06, outages=[(4000, 4090)], corrupt=0.004)
    twin = capture(seconds, lambda t: 2.5 + 0.3 * math.sin(t / 1500), seed=2)
    return sky, twin
