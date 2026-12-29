"""Random made-up flights to check score.py, by somebody who did not write it. Standard library only.

    python score_check.py [HOW_MANY] [FIRST_SEED]

Each flight has its own physics, winds, losses and faults. Its files are written here byte by byte from the formats that are
documented in beacon.py, receiver.py, inbox.py, flight_record.py and timestamp_core.v, without their code. So a mistake that score.py
shares with those programs shows as well. The right answers come from what happened in the flight, not from the files.

A mark that is met or missed by less than NEAR is not compared, because score.py knows launch, burst and landing to a few seconds only.
The rest has to agree. Nothing here is a measurement.
"""
import binascii
import hashlib
import json
import math
import pathlib
import random
import statistics
import struct
import sys
import tempfile

T0 = 1_810_000_000          # GPS time of the first launch
HZ = 12_000_000
NEAR = {"Received in the climb": 0.7, "Received over the whole flight": 0.7, "Greatest distance": 1.0, "Longest silence above 25 km": 25,
        "Median delivery time": 3, "Messages while the radio station was off": 20, "Seconds with a clock reading": 0.5, "height": 60}


def seal(body):
    return body + struct.pack(">H", binascii.crc_hqx(body, 0xFFFF))


def xyz(lat, lon, up):
    """Metres from the centre of the Earth, on the WGS84 ellipsoid."""
    lat, lon, f = math.radians(lat), math.radians(lon), 1 / 298.257223563
    c = 1 / math.sqrt(math.cos(lat) ** 2 + (1 - f) ** 2 * math.sin(lat) ** 2)
    r = 6378137 * c + up
    return r * math.cos(lat) * math.cos(lon), r * math.cos(lat) * math.sin(lon), (6378137 * (1 - f) ** 2 * c + up) * math.sin(lat)


def density(z):
    """Kilograms in a cubic metre of the standard atmosphere, by its pressure and temperature."""
    p, t, low = 101325.0, 288.15, 0.0
    for top, lapse in ((11000, -0.0065), (20000, 0.0), (32000, 0.001), (47000, 0.0028)):
        d = min(z, top) - low
        warm = t + lapse * d
        p *= math.exp(-0.0341632 * d / t) if not lapse else (warm / t) ** (-0.0341632 / lapse)
        t, low = warm, top
        if z <= top:
            break
    return p / 287.05 / t


class Trip:
    """What really happens, second by second. Seconds count from the launch."""

    def __init__(self, seed):
        r = self.r = random.Random(seed)
        self.site, self.field = r.uniform(0, 2000), r.uniform(0, 2000)
        self.lat, self.lon = r.uniform(-60, 60), r.uniform(-179, 179)
        self.top = r.choice((r.uniform(20_000, 29_000), *[r.uniform(30_500, 36_000)] * 4))
        rate, wave, sink = r.uniform(3.8, 6.5), r.uniform(0, 0.8), r.uniform(3.5, 6)
        jet, base, way, turn = r.uniform(5, 60), r.uniform(1, 8), r.uniform(0, 6.283), r.uniform(-1.5, 1.5)
        up, east, north, t = self.site, 0.0, 0.0, 0
        self.path, self.burst = [(up, east, north)], None
        while True:
            if self.burst is None:
                speed = rate + wave * math.sin(t / 400)
                if up + speed >= self.top:
                    self.burst = t
            if self.burst is not None:
                since = t - self.burst                                   # it tumbles, and then hangs on the parachute
                speed = -min(9.8 * (since + 1), sink * math.sqrt(1.225 / density(up)))
            wind = base + jet * math.exp(-(((up - 11_500) / 4000) ** 2)) + 0.4 * max(0, up - 20_000) / 1000
            course = way + turn * up / 30_000
            up, east, north, t = up + speed, east + wind * math.cos(course), north + wind * math.sin(course), t + 1
            if self.burst is not None and up <= self.field:
                self.path.append((self.field, east, north))
                break
            self.path.append((up, east, north))
        self.landing = t
        self.peak = max(p[0] for p in self.path)

    def place(self, t):
        up, east, north = self.path[min(max(round(t), 0), self.landing)]
        return self.lat + north / 111_200, (self.lon + east / (111_320 * math.cos(math.radians(self.lat))) + 180) % 360 - 180, up

    def below(self, metres):
        """The last second above that height."""
        return max((t for t, p in enumerate(self.path) if p[0] > metres), default=None)

    def above(self, metres):
        return next((t for t, p in enumerate(self.path) if p[0] > metres), None)


class Made:
    """The files of one trip, and the right answers."""

    def __init__(self, seed):
        self.trip = trip = Trip(seed)
        r = self.r = trip.r
        self.day = T0 + 86_400 * (seed % 300)
        self.first, self.last = -r.randrange(700, 3000), trip.landing + r.randrange(400, 2500)
        self.clock = r.choice((0, 0, r.uniform(-3, 3), r.uniform(-900, 900)))      # by how much the station's computer is ahead
        self.trouble = r.choice(("none", "none", "none", "card misses some", "card stops in the air", "logger restarts", "no fixes for a while",
                                 "FPGA restarts", "no pulses for a while"))
        self.kind = r.random() < 0.5                                          # half of the flights go well but for one trouble
        own = random.Random(f"a bit sticks {seed}")                           # its own dice: every other flight stays as it was
        self.stuck = None                                                     # (from when, which bit) of the register of the last pulse
        if self.trouble == "none" and own.random() < 0.5:
            self.trouble, self.stuck = "a bit sticks in the FPGA", (own.randrange(300, trip.landing - 300), own.randrange(13))
        self.beacons()
        self.station()
        self.satellite()
        self.window()

    def board(self, t):
        """Celsius: cools in the climb, lags, warms again."""
        x = self.trip.burst
        return 22 - 45 * min(max(t, 0), x) / x + 30 * min(max(t - x, 0) / 2500, 1) + 0.5 * math.sin(t / 60)

    def error(self, t):
        return self.crystal - 0.034 * (self.board(t) - 25) ** 2 / 10

    def beacons(self):
        r, trip = self.r, self.trip
        step = 10 * r.uniform(0.985, 1.015)                                   # the logger's own crystal is worse than the FPGA's
        self.crystal = r.uniform(-20, 20)
        lost = {"no fixes for a while": r.randrange(60, 280), "no pulses for a while": r.randrange(300, 2400)}
        self.dark = None
        if self.trouble in lost:                                              # kept away from launch, burst and landing: those are other tests
            a = r.choice([r.uniform(400, trip.burst - 3000), r.uniform(trip.burst + 400, trip.burst + 900)])
            self.dark = a, a + lost[self.trouble]
        nofix = self.dark if self.trouble == "no fixes for a while" else (0, 0)
        nopps = self.dark if self.trouble == "no pulses for a while" else (0, 0)
        again = r.uniform(300, trip.landing - 300)
        # The FPGA: one record for each pulse, and one 1.501 s after a pulse that no other followed. Its count goes on with its own
        # crystal, so the interval of a pulse is how far the count went on since the pulse before. The scorer compares the two.
        # A stuck bit: from then on that bit of the register which holds the count of the last pulse reads as 1. Where it was 0, the
        # interval of the next pulse is too short, by up to 341 ppm, and looks like a reading. The count beside it shows that it is
        # not one. Nobody can tell which of the two records is wrong, so the reading of neither counts.
        self.records, self.pulses, wrong = [[]], [], set()                    # [(time, 20 bytes, fields for the beacon)], one list per file
        zero = round(r.uniform(0.1, 0.9) * HZ)
        seq, count, before, power = 0, zero, None, False
        t = self.first - 5
        while t <= self.last:
            if self.trouble == "FPGA restarts" and not power and t > again:
                seq, count, before, power = 0, zero, None, True
            here = not nopps[0] <= t < nopps[1]
            if here or before is not None and (t - before) % 3 == 2:          # in an outage: about two in three seconds have a record
                flags, gap = (0, 0) if here else (3, 0)
                if here and before is None:
                    flags = 2
                elif here:
                    gap = count - last
                    if gap < 2 ** 32:
                        self.pulses.append(t)
                    else:
                        flags, gap = 8, 2 ** 32 - 1
                self.records[-1].append((t, struct.pack(">HBBI", 0xA55A, 1, flags, seq) + (count + (not here) * HZ // 500)
                                         .to_bytes(6, "big") + struct.pack(">I", gap), (flags, seq, gap)))
                seq += 1
                if here:
                    before, last = t, count
                    if self.stuck and t >= self.stuck[0] and not last >> self.stuck[1] & 1:
                        last |= 1 << self.stuck[1]
                        wrong.update((t, t + 1))                              # the interval of the next pulse, and this one beside it
            count += round(HZ * (1 + self.error(t) / 1e6))
            t += 1
        self.pulses = [p for p in self.pulses if p not in wrong]
        # The logger: a beacon about every 10 s. A new start begins with an empty one.
        self.made, starts, t, number = [], [0], self.first + r.random(), 0    # made: [(time, 45 bytes, place or None, number of the start)]
        newest = 0
        while t < self.last:
            while newest + 1 < len(self.records[0]) and self.records[0][newest + 1][0] + 0.1 < t:
                newest += 1
            if self.trouble == "logger restarts" and len(starts) == 1 and t > again:
                starts.append(len(self.made))
                number, t = 0, t + 12
            valid, body = 64, [0] * 12
            place = None
            if number:
                valid = 1 | 2 | 4 | 16 | 32 | 64
                lat, lon, up = trip.place(math.floor(t))
                fix = [math.floor(t) + self.day, round((lat + r.gauss(0, 2e-5)) * 1e7), round((lon + r.gauss(0, 2e-5)) * 1e7),
                       round((up + r.gauss(0, 3)) * 100)]
                place = lat, lon, up
                if nofix[0] <= t < nofix[1]:
                    valid, fix, place = valid & ~1, [0] * 4, None
                flags, seq, gap = self.records[0][newest][2]
                body = fix + [round(-5000 + r.gauss(0, 50)), round(100 * self.board(t) + r.gauss(0, 20)), 0, 11_800, flags, seq, gap]
            self.made.append((t, seal(struct.pack(">HBBIIiiihhIHBII", 0xA55B, 1, valid, number, *body[:11])), place, len(starts) - 1))
            number += 1
            t += step
        stop = r.uniform(trip.burst, trip.landing - 100)
        hole = r.uniform(100, trip.landing - 700)
        self.saved = [not (self.trouble == "card stops in the air" and m[0] > stop or self.trouble == "card misses some" and hole < m[0] < hole + 300)
                      for m in self.made]
        if self.trouble == "card stops in the air":
            self.pulses = [p for p in self.pulses if p <= stop]
            self.records[0] = [x for x in self.records[0] if x[0] <= stop]
        if len(starts) > 1:                                                   # the FPGA's records go into the file of the start
            cut = self.made[starts[1]][0]
            self.records = [[x for x in self.records[0] if x[0] < cut - 12], [x for x in self.records[0] if x[0] >= cut]]
            self.pulses = [p for p in self.pulses if not cut - 12 <= p < cut]

    def station(self):
        r, trip = self.r, self.trip
        lat, lon, up = trip.place(0)
        self.here = lat + r.uniform(-0.05, 0.05), lon + r.uniform(-0.05, 0.05), up + r.uniform(0, 30)
        fall = trip.below(25_000)
        begin = trip.burst + 300 if fall is None else fall + r.choice((r.uniform(30, 400), r.uniform(30, 400), r.uniform(-300, 0)))
        self.off = begin, begin + r.choice((r.uniform(905, 1100), r.uniform(905, 1100), r.uniform(500, 1300)))
        far = math.dist(xyz(*self.here), xyz(*trip.place(trip.landing)))
        self.reach = max(far, 60_000) * 10 ** (r.uniform(-4, 22) / 20)        # where the middle signal is as weak as can be read
        if self.kind and self.off[0] > (fall or 0):
            self.off = self.off[0], self.off[0] + 930
            self.reach = max(far, 100_000) * 10 ** (r.uniform(6, 22) / 20)
        fade, bad = r.choice((1, 2, 4)), r.choice((0, 0.02) if self.kind else (0, 0.02, 0.05, 0.1, 0.2))
        # Sometimes a silence that begins at this height in the climb.
        deep = r.uniform(26_000, 34_000) if r.random() < (0.1 if self.kind else 0.3) else math.inf
        begins = trip.above(deep) if deep < trip.peak else None
        self.quiet = (begins, begins + r.uniform(150, 600)) if begins else (0, 0)
        self.heard, self.snr = [], []
        for t, _, _, _ in self.made:
            away = math.dist(xyz(*self.here), xyz(*trip.place(t)))
            db = round(4 * (-20 + 20 * math.log10(self.reach / max(away, 1)) + r.gauss(0, fade))) / 4
            sees = away < 4120 * (math.sqrt(max(trip.place(t)[2], 0)) + math.sqrt(max(self.here[2], 0)))      # not below the horizon
            self.snr.append(min(db, 10))
            deaf = self.off[0] - 0.7 < t < self.off[1] or self.quiet[0] <= t < self.quiet[1]
            self.heard.append(sees and db >= -20 and r.random() >= bad and not deaf)

    def satellite(self):
        r = self.r
        every, fail, usual = r.uniform(240, 420), r.choice((0, 0.1) if self.kind else (0, 0.1, 0.3, 0.7)), \
            r.choice((30, 60, 120) if self.kind else (30, 60, 120, 500))
        self.sent, t = {}, self.first + 200.0                                 # {number of the beacon: seconds until it arrives}
        while t < self.last:
            i = max((k for k, m in enumerate(self.made) if m[0] <= t), default=0)
            if r.random() >= fail and self.made[i][2]:
                self.sent[i] = t - self.made[i][0] + usual * r.lognormvariate(0, 0.4)
            t += every

    def window(self):
        r = self.r
        self.said = r.choice(("before", "before", "before", "before", "never", "too short", "too late"))
        long = 600 if self.said == "too short" else 900
        self.plan = round(self.off[0] + r.uniform(-120, 120)), 0
        self.plan = self.plan[0], self.plan[0] + long
        window = r.uniform(200, 900) if self.said == "too late" else -r.uniform(100, 9000), "window", \
            {"start_s": self.plan[0], "end_s": self.plan[1], "from_m": 20_000, "to_m": 9000}
        self.entries = [(-9100, "note", {"text": "made up"}), (r.uniform(-4, 4), "release", {}), (self.last, "note", {"text": "end"})]
        if self.said != "never":
            self.entries = sorted([*self.entries, window], key=lambda e: e[0])

    def save(self, folder):
        folder = pathlib.Path(folder)
        (folder / "card").mkdir()
        for n, records in enumerate(self.records):
            (folder / "card" / f"B{n:05}.BIN").write_bytes(b"".join(m[1] for m, ok in zip(self.made, self.saved) if ok and m[3] == n))
            (folder / "card" / f"F{n:05}.BIN").write_bytes(b"".join(seal(x[1]) for x in records))
        rows = [(self.first - 60, "start", b"", 0), (self.off[0], "stop", b"", 0), (self.off[1], "start", b"", 0), (self.last + 60, "stop", b"", 0)]
        rows += [(m[0] + 0.6, "good", m[1], db) for m, ok, db in zip(self.made, self.heard, self.snr) if ok]
        rows += [(self.r.uniform(self.first, self.off[0]), "bad_crc", self.r.randbytes(45), -19) for _ in range(self.r.randrange(5))]
        with open(folder / "radio.csv", "w", newline="\n") as f:
            f.write("time,result,size,rssi_dbm,snr_db,offset_hz,data\n")
            for t, what, x, db in sorted(rows, key=lambda q: q[0]):
                f.write(f"{self.day + t + self.clock:.3f},{what}," + (f"{len(x)},{db - 111},{db},120,{x.hex()}\n" if x else ",,,,\n"))
        with open(folder / "inbox.csv", "w", newline="\n") as f:
            f.write("received,route,momsn,transmitted,result,data\n")
            for n, (i, late) in enumerate(self.sent.items()):
                t = self.day + self.made[i][0]
                f.write(f"{t + late:.3f},mail,{n},{math.floor(t + late * 0.6)},good,{self.made[i][1].hex()}\n")
        lines, mark = [], "0" * 64
        for t, kind, more in self.entries:
            lines.append(json.dumps({"time": round(self.day + t + self.clock, 3), "kind": kind, **more, "prev": mark}).encode())
            mark = hashlib.sha256(lines[-1]).hexdigest()
        (folder / "record.jsonl").write_bytes(b"\n".join(lines) + b"\n")
        return {"card": folder / "card", "radio": [folder / "radio.csv"], "stations": [self.here], "inbox": folder / "inbox.csv",
                "record": folder / "record.jsonl"}

    def answers(self):
        """{mark: (is it met, how far from the mark)}, from section 3 of the plan and from the reading of it at the top of score.py."""
        trip, out = self.trip, {}
        real = [(t, ok, place) for (t, _, place, _), ok in zip(self.made, self.heard) if 0 <= t <= trip.landing]
        high, low = trip.above(25_000), trip.below(25_000)

        def mark(name, value, target, more=True):
            out[name] = value >= target if more else value <= target, abs(value - target)
        for name, end, target in (("Received in the climb", trip.burst, 90), ("Received over the whole flight", trip.landing, 80)):
            part = [ok for t, ok, _ in real if t <= end]
            mark(name, 100 * sum(part) / len(part), target)
        away = [math.dist(xyz(*self.here), xyz(*trip.place(t))) for t, _, _ in real]
        far = max((d for d, (_, ok, place) in zip(away, real) if ok and place), default=0)
        spare = [d * 10 ** ((db + 20) / 20) if ok else 0 for d, (t, ok, _), db in
                 zip(away, real, [s for m, s in zip(self.made, self.snr) if 0 <= m[0] <= trip.landing])
                 if d >= 0.9 * far and not self.off[0] - 0.7 < t < self.off[1]]
        carried = max(far, statistics.median_low(spare) if spare else 0, 1)
        out["Greatest distance"] = carried >= 100_000, abs(20 * math.log10(carried / 100_000))
        out["Accepted packets that are wrong"] = True, math.inf
        if high is not None and trip.peak - 25_000 > NEAR["height"]:
            points = [high, *(t for t, ok, _ in real if ok and high < t < low), low]
            free = trip.burst, trip.burst + 120
            silent = [b - a - max(0, min(b, free[1]) - max(a, free[0])) for a, b in zip(points, points[1:])]
            mark("Longest silence above 25 km", max(silent), 300, False)
        all_sent = [(self.made[i][0], late) for i, late in self.sent.items()]
        flown = [(t, late) for t, late in all_sent if 0 <= t <= trip.landing]
        # Counted twice: with every moment 20 s against it, and 20 s in its favour. Only if both say the same it is clear.
        clear = []
        for slack in (-20, 20):
            there = [t for t, late in all_sent if -slack <= t and t + late <= trip.landing + slack]
            clear.append(len(there) >= 10 and high is not None and any(high - slack < t < low + slack for t in there))
        out["Messages in the flight"] = clear[0], math.inf if clear[0] == clear[1] else 0
        if flown:
            mark("Median delivery time", statistics.median(late for _, late in flown), 300, False)
        a, b = max(self.off[0], low if low is not None else trip.burst), min(self.off[1], trip.landing)
        inside = [min(t - a, b - t - late) for t, late in flown]
        good = max(inside, default=-math.inf) >= 0
        near = min([abs(b - a - 900), *map(abs, inside)])
        out["Messages while the radio station was off"] = (b - a >= 900 and good and self.said == "before", near if self.said == "before" else math.inf)
        mark("Seconds with a clock reading", 100 * sum(0 < p <= trip.landing for p in self.pulses) / trip.landing, 90)
        self.whole = all(ok for m, ok in zip(self.made, self.saved) if 0 <= m[0] <= trip.landing)
        return out

    def verdict(self, out):
        """Section 3.4, or None where a mark is too near to say."""
        links = [n for n in out if n in NAMES[:8]]
        radio, satellite = [n for n in links if n in NAMES[:5]], [n for n in links if n in NAMES[5:8]]
        if any(out[n][1] < NEAR.get(n, 0.001) for n in out) or abs(self.trip.peak - 30_000) < NEAR["height"] or len(links) < 8:
            return None
        ways = [all(out[n][0] for n in part) for part in (radio, satellite)]
        if all(ways) and self.whole and out[NAMES[8]][0] and self.trip.peak >= 30_000:
            return "FULL SUCCESS"
        return "PARTIAL SUCCESS" if any(ways) else "FAILURE"


NAMES = ["Received in the climb", "Received over the whole flight", "Greatest distance", "Accepted packets that are wrong", "Longest silence above 25 km",
         "Messages in the flight", "Median delivery time", "Messages while the radio station was off", "Seconds with a clock reading"]


def compare(seed, score):
    """[(mark, what score.py says, what is right)] where the two differ, the marks that were compared, and the verdict or None."""
    made = Made(seed)
    out, wrong, compared = made.answers(), [], []
    with tempfile.TemporaryDirectory() as folder:
        result = score.Score(score.Flight(**made.save(folder)))
    lines = {line.name: line for part in result.lines.values() for line in part}
    for name, (met, near) in out.items():
        if near < NEAR.get(name, 0.001):
            continue
        compared.append((name, met))
        if lines[name].state == "NOT MEASURED" and made.trouble == "card stops in the air":
            continue                                                          # nobody saw the landing, and that never counts as met
        if (lines[name].state == "PASS") != met:
            wrong.append((name, f"{lines[name].state} {lines[name].value}", f"{'met' if met else 'missed'}, {near:.1f} from the mark"))
    right = made.verdict(out)
    # A card that ends in the air can leave the landing open. Then the verdict may be harsher than what happened, but never kinder.
    order = ["FAILURE", "PARTIAL SUCCESS", "FULL SUCCESS"]
    harsher = right and made.trouble == "card stops in the air" and order.index(result.verdict) < order.index(right)
    if right and result.verdict != right and not harsher:
        wrong.append(("verdict", result.verdict, right))
    f = result.flight
    for name, seen, real in (("launch", f.launch, 0), ("burst", f.burst, made.trip.burst), ("landing", f.landing, made.trip.landing)):
        if made.trouble != "card stops in the air" and (seen is None or abs(seen - made.day - real) > 15):
            wrong.append((name, seen and round(seen - made.day, 1), real))
    return wrong, compared, right, made


def main():
    import collections

    import score
    many, first = (int(x) for x in [*sys.argv[1:], "200", "0"][:2]) if len(sys.argv) != 2 else (int(sys.argv[1]), 0)
    marks, verdicts, bad = collections.Counter(), collections.Counter(), 0
    for seed in range(first, first + many):
        wrong, compared, right, made = compare(seed, score)
        marks.update(compared)
        verdicts[right] += 1
        bad += bool(wrong)
        for what in wrong:
            print(f"seed {seed} ({made.trouble}, window declared: {made.said}): {what[0]}: score.py says {what[1]}, right is {what[2]}")
    for name in NAMES:
        print(f"{name}: met {marks[name, True]}, missed {marks[name, False]}")
    print("Verdicts:", ", ".join(f"{n} {v or 'too near to say'}" for v, n in verdicts.most_common()))
    print(f"{many} flights, {bad} with a difference.")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
