"""A made-up flight, written as the files that a real one leaves behind. Nothing here is a measurement.

Its numbers are round, so that a score can be worked out by hand. Seconds count from the launch:
     -600      0  on the ground at 300 m
        0   5990  climbs at 5 m/s to 30,250 m: 600 beacons with both ends, above 25 km from 4940 s
     5990   6290  falls at 50 m/s to 15,250 m, below 25 km from 6095 s
     6290   7790  falls at 10 m/s to 250 m: 780 beacons from launch to landing
     7790   8390  on the ground
It starts at 0 N 0 E and drifts east along the equator until it lands. The board cools from 20 to -20 C at the burst and
warms again.
The station hears everything but is off on purpose from 6300 to 7260 s, which is 16 minutes and 96 beacons.
"""
import hashlib
import json
import math
import pathlib
import random
from dataclasses import replace
from functools import lru_cache

import beacon
import packets
from packets import NO_INTERVAL, Record
from stats import HZ

T0 = 1_800_000_000                     # GPS time of the launch
FIRST, BURST, LANDING, LAST = -600, 5990, 7790, 8390
TIMES = range(FIRST, LAST + 1, 10)     # of the beacons
WINDOW = 6300, 7260
ALL = beacon.FIX | beacon.OUTSIDE | beacon.BOARD | beacon.BATTERY | beacon.FPGA | beacon.CARD

data = lru_cache(maxsize=None)(lambda x: (beacon if isinstance(x, beacon.Beacon) else packets).encode(x))    # the tests ask often


def height(t):
    if t <= BURST:
        return 300 + 5 * max(t, 0)
    return 30250 - 50 * (t - BURST) if t <= 6290 else max(250, 15250 - 10 * (t - 6290))


def board(t):
    return 20 - 40 * min(max(t, 0), BURST) / BURST + 40 * min(max(t - BURST, 0), 1800) / 1800


def outside(t):
    """Celsius, as in the standard atmosphere."""
    return 15 - 0.0065 * height(t) if height(t) < 11000 else -56.5 + 0.001 * max(0, height(t) - 20000)


def drift(t):
    """Clock error in ppm: a curve over the temperature, and a lag that sets climb and fall apart."""
    return 2.5 - 0.0035 * (board(t) - 25) ** 2 + (0.8 if t > BURST else 0)


def record(t, start=FIRST - 60):
    """What the FPGA sends for the pulse at second t if it was switched on just before `start`."""
    if t == start:
        return Record(NO_INTERVAL, 0, HZ // 3, 0)
    return Record(0, t - start, HZ // 3 + (t - start) * HZ, round(HZ * (1 + drift(t) / 1e6)))


def made(t, number, fpga=FIRST - 60):
    """The beacon made at second t."""
    r = record(t, fpga)
    return beacon.Beacon(ALL, number, T0 + t, 0, min(max(t, 0), LANDING) * 1400, height(t) * 100, round(outside(t) * 100),
                         round(board(t) * 100), 0, 6200, r.flags, r.seq, r.interval)


class Station:
    """A receiver. Its log has the rows given here and one for each beacon that it heard."""

    def __init__(self):
        self.place = 0.0, 0.0, 300.0
        self.clock = 0.0                                                  # how far its computer is ahead
        self.rows = [(FIRST - 100, "start", b""), (WINDOW[0], "stop", b""), (WINDOW[1], "start", b""), (LAST + 50, "stop", b"")]
        self.heard = {t for t in TIMES if not WINDOW[0] <= t < WINDOW[1]}
        self.snr = {}                                                     # {second: signal-to-noise ratio in dB}, -5.25 for the others


class Flight:
    """Change its parts, then save() them."""

    def __init__(self):
        self.beacons = [{t: made(t, n) for n, t in enumerate(TIMES)}]     # one for each start of the logger: {second: beacon}
        self.packets = [{t: record(t) for t in range(FIRST, LAST + 1)}]
        self.unsaved = set()                                              # beacons that the card misses
        self.stations = [Station()]
        self.sent = {t: 40 for t in range(30, LAST, 300)}                 # satellite: {second: delivery time}
        self.entries = [(-7200, "plan", {"climb_m_s": 5, "burst_m": 30250, "land_m_s": 10, "ground_m": 300}),
                        (-7100, "window", {"start_s": WINDOW[0], "end_s": WINDOW[1], "from_m": 15150, "to_m": 5550}),
                        (0, "release", {}), (LAST, "note", {"text": "found"})]

    def beacon(self, t):
        return next(b[t] for b in self.beacons if t in b)

    def change(self, times, **fields):
        for b in self.beacons:
            b.update([(t, replace(b[t], **fields)) for t in times if t in b])

    def save(self, folder, until=math.inf):
        """Write the files into the folder as they are at second `until`. Returns the arguments for score.Flight."""
        folder = pathlib.Path(folder)
        card = folder / "card"
        card.mkdir(exist_ok=True)
        for n, (beacons, records) in enumerate(zip(self.beacons, self.packets)):
            (card / f"B{n:05}.BIN").write_bytes(b"".join(data(b) for t, b in beacons.items() if t not in self.unsaved))
            (card / f"F{n:05}.BIN").write_bytes(b"".join(map(data, records.values())))
        logs = []
        for n, s in enumerate(self.stations):
            rows = s.rows + [(t + 1.25, "good", data(self.beacon(t))) for t in s.heard]
            text = "time,result,size,rssi_dbm,snr_db,offset_hz,data\n"
            for t, result, x in sorted((row for row in rows if row[0] <= until), key=lambda row: row[0]):
                db = s.snr.get(t - 1.25, -5.25)
                text += f"{T0 + t + s.clock:.3f},{result}," + (f"{len(x)},{db - 114.0},{db},300,{x.hex()}\n" if x else ",,,,\n")
            logs.append(folder / f"radio{n}.csv")
            logs[-1].write_text(text)
        text = "received,route,momsn,transmitted,result,data\n"
        for n, (t, late) in enumerate((t, late) for t, late in self.sent.items() if t + late <= until):
            text += f"{T0 + t + late:.3f},mail,{n},{T0 + t + late // 2},good,{data(self.beacon(t)).hex()}\n"
        (folder / "inbox.csv").write_text(text)
        lines, seal = [], "0" * 64
        for t, kind, fields in (e for e in self.entries if e[0] <= until):
            lines.append(json.dumps({"time": T0 + t + self.stations[0].clock, "kind": kind, **fields, "prev": seal}).encode())
            seal = hashlib.sha256(lines[-1]).hexdigest()
        (folder / "record.jsonl").write_bytes(b"".join(line + b"\n" for line in lines))
        return {"card": card, "radio": logs, "stations": [s.place for s in self.stations], "inbox": folder / "inbox.csv",
                "record": folder / "record.jsonl"}


def demo():
    """The same flight with some of the disorder of a real one."""
    f, rng = Flight(), random.Random(3)
    noise = {t: rng.choice((-2, -1, 0, 0, 1, 2)) for t in f.packets[0]}
    f.packets = [{t: replace(r, interval=r.interval + noise[t]) for t, r in f.packets[0].items()}]
    for t, b in f.beacons[0].items():
        f.beacons[0][t] = replace(b, fpga_interval=b.fpga_interval + noise[t], board_cc=b.board_cc + rng.randrange(-60, 61),
                                  lat_e7=round(3e6 * math.sin(max(b.lon_e7, 0) / 3.4e6)))
    f.stations[0].heard = {t for t in f.stations[0].heard if t < 0 or height(t) > 1500 and rng.random() > 0.03}
    f.stations[0].rows += [(t, "bad_crc", rng.randbytes(45)) for t in (5003, 5404, 6095)]
    f.sent = {t: rng.randrange(20, 90) for t in f.sent if rng.random() > 0.1}
    f.entries.insert(2, (-7000, "t0", {"at": T0 - 20}))
    return f
