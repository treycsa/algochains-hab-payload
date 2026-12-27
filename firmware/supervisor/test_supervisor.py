"""Compile the supervisor logic and drive it from Python.   python test_supervisor.py [cc]"""
import calendar
import ctypes as C
import datetime
import math
import pathlib
import random
import struct
import subprocess
import sys
import tempfile
import unittest

here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1] / "ground"))
import beacon
from packets import Record, encode

CC = sys.argv.pop(1) if len(sys.argv) > 1 else "cc"
folder = tempfile.TemporaryDirectory()
lib_path = pathlib.Path(folder.name, "s.so")
subprocess.run([CC, "-std=c99", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined", "-fsanitize-trap=undefined", "-shared", "-fPIC",
                str(here / "supervisor.c"), str(here / "beacon.c"), "-o", str(lib_path)], check=True)
lib = C.CDLL(str(lib_path))


def nav_pvt(when=(2027, 3, 1, 12, 0, 5), lat=1.5, lon=-2.5, alt_m=30123.45, fix=3, ok=1, valid=7, bad_position=0):
    p = bytearray(92)
    struct.pack_into("<HBBBBBB", p, 4, *when, valid)
    p[20], p[21], p[78] = fix, ok, bad_position
    struct.pack_into("<iiii", p, 24, round(lon * 1e7), round(lat * 1e7), 0, round(alt_m * 1000))
    return ubx(1, 7, p)


def ubx(cls, id_, payload):
    body = bytes([cls, id_]) + struct.pack("<H", len(payload)) + bytes(payload)
    a = b = 0
    for x in body:
        a = (a + x) & 255
        b = (b + a) & 255
    return b"\xb5\x62" + body + bytes([a, b])


class Rig:
    def __init__(self, t=0):
        self.s, self.t, self.out = C.create_string_buffer(1024), t, C.create_string_buffer(beacon.SIZE)
        lib.supervisor_init(self.s, C.c_uint32(t))

    def bytes(self, name, data):
        for x in data:
            getattr(lib, f"supervisor_{name}_byte")(self.s, C.c_uint8(x), C.c_uint32(self.t))

    def set(self, name, value):
        getattr(lib, "supervisor_" + name)(self.s, C.c_float(value), C.c_uint32(self.t))

    def poll(self, wait=0):
        """Return (beacon or None, reset wanted)."""
        self.t = (self.t + wait) & 0xFFFFFFFF
        todo = lib.supervisor_poll(self.s, C.c_uint32(self.t), self.out)
        if not todo & 1:
            return None, bool(todo & 2)
        (b,), skipped = beacon.decode(self.out.raw)
        assert skipped == 0
        return b, bool(todo & 2)


class Supervisor(unittest.TestCase):
    def test_everything_reaches_the_beacon(self):
        r = Rig()
        r.bytes("gps", nav_pvt())
        r.bytes("fpga", encode(Record(2, 77, 5, 12_000_024)))
        for name, v in (("outside", -39.99), ("board", 21.5), ("pressure", 101325), ("battery", 6.123)):
            r.set(name, v)
        b, reset = r.poll()
        self.assertFalse(reset)
        self.assertEqual(b, beacon.Beacon(63, 0, calendar.timegm((2027, 3, 1, 12, 0, 5)), 15_000_000, -25_000_000,
                                          3_012_345, -3999, 2150, 101325, 6123, 2, 77, 12_000_024))

    def test_dates(self):
        for when in ((2028, 2, 29, 23, 59, 59), (2027, 1, 1, 0, 0, 0), (2027, 12, 31, 1, 2, 3), (2000, 3, 1, 0, 0, 0)):
            r = Rig()
            r.bytes("gps", nav_pvt(when))
            self.assertEqual(r.poll()[0].time, calendar.timegm(when))

    def test_unusable_gps_is_not_a_position(self):
        for bad in (dict(fix=2), dict(fix=0), dict(ok=0), dict(valid=3), dict(bad_position=1)):
            r = Rig()
            r.bytes("gps", nav_pvt(**bad))
            b, _ = r.poll()
            self.assertEqual((b.valid, b.lat_e7, b.alt_cm), (0, 0, 0))

    def test_out_of_range_readings_are_left_out(self):
        r = Rig()
        for name, values in (("outside", (-40.1, 85.1, math.nan, math.inf)), ("board", (-300, math.nan)),
                             ("pressure", (1200, 29999, 110001, math.nan)), ("battery", (-1, 21, math.nan))):
            for v in values:
                r.set(name, v)
        self.assertEqual(r.poll()[0].valid, 0)

    def test_every_single_bit_error_is_refused(self):
        for name, frame in (("fpga", encode(Record(0, 1, 2, 3))), ("gps", nav_pvt())):
            for i in range(8 * len(frame)):
                bad = bytearray(frame)
                bad[i // 8] ^= 1 << i % 8
                r = Rig()
                r.bytes(name, bad)
                self.assertEqual(r.poll()[0].valid, 0, (name, i))

    def test_finds_frames_in_noise(self):
        rng = random.Random(5)
        for trial in range(300):
            r = Rig()
            noise = bytes(rng.choice(b"\xa5\x5a\x01\xb5\x62\x07\x5c\x00") for _ in range(rng.randrange(60)))
            r.bytes("fpga", noise + encode(Record(0, trial, 9, 12_000_000)) * 2)
            r.bytes("gps", noise + ubx(1, 3, bytes(16)) + nav_pvt() * 2)
            b, _ = r.poll()
            self.assertEqual((b.valid, b.fpga_seq), (beacon.FIX | beacon.FPGA, trial))

    def test_old_readings_expire_and_do_not_come_back(self):
        r = Rig()
        r.set("board", 20)
        seen = [r.poll(10_000 if i else 0)[0].valid for i in range(6)]
        self.assertEqual(seen, [4, 4, 4, 4, 0, 0])
        for _ in range(3):                        # to just past a full turn of the clock
            r.poll(0x55555555)
        self.assertEqual(r.poll(0xFFFFFFFF - r.t + 12_000)[0].valid, 0)

    def test_rhythm_across_the_clock_wrap(self):
        r = Rig(0xFFFFFFFF - 25_000)
        sent = []
        for step in range(1000):
            b, _ = r.poll(100 if step else 0)
            if b:
                sent.append((step, b.counter))
        self.assertEqual(sent, [(i * 100, i) for i in range(10)])

    def test_a_long_stall_sends_one_beacon_not_a_burst(self):
        r = Rig()
        r.poll()
        self.assertEqual(r.poll(95_000)[0].counter, 1)
        self.assertIsNone(r.poll(1)[0])

    def test_silent_fpga_is_reset_once_per_30_s(self):
        r = Rig()
        resets = [s for s in range(1, 101) if r.poll(1000)[1]]
        self.assertEqual(resets, [30, 60, 90])
        for _ in range(100):                      # a live FPGA is left alone, with or without GPS pulses
            r.bytes("fpga", encode(Record(3, 0, 0, 0)))
            self.assertFalse(r.poll(1500)[1])

    def test_garbage_does_not_count_as_a_heartbeat(self):
        r = Rig()
        hits = 0
        for _ in range(31):
            r.bytes("fpga", encode(Record(0, 1, 2, 3))[:-1] + b"\x00")
            hits += r.poll(1000)[1]
        self.assertEqual(hits, 1)

    def test_gps_setup_message(self):
        out = C.create_string_buffer(32)
        lib.supervisor_gps_setup(out)
        keys = ((0x20110021, 8), (0x10720001, 1), (0x10720002, 0), (0x20910006, 1))
        self.assertEqual(out.raw, ubx(0x06, 0x8A, bytes([0, 1, 0, 0]) + b"".join(struct.pack("<IB", *k) for k in keys)))

    def test_gps_setup_repeats_until_confirmed_and_after_a_power_loss(self):
        def asks(r, seconds, data=b""):
            got = []
            for s in range(1, seconds + 1):
                r.t += 1000
                r.bytes("gps", data)
                if lib.supervisor_poll(r.s, C.c_uint32(r.t), r.out) & 4:
                    got.append(s)
            return got
        r = Rig()
        self.assertTrue(lib.supervisor_poll(r.s, C.c_uint32(0), r.out) & 4)
        self.assertEqual(asks(r, 11, nav_pvt()), [5, 10])                 # reports alone are not enough
        r.bytes("gps", ubx(5, 0, b"\x06\x8a") + ubx(5, 1, b"\x06\x01"))   # refused, and another message
        self.assertEqual(asks(r, 5), [4])
        r.bytes("gps", ubx(5, 1, b"\x06\x8a"))
        self.assertEqual(asks(r, 100, nav_pvt(fix=0)), [])                # confirmed; no fix yet is fine
        self.assertEqual(asks(r, 45), [31, 36, 41])                       # silent: it lost its settings

    def test_whole_flight(self):
        """Three simulated hours, one step a second, with a GPS power loss and a hung FPGA."""
        start, top, end = calendar.timegm((2027, 3, 1, 15, 0, 0)), 7200, 10_800
        gps_off, fpga_hung = range(3000, 3120), 5000
        low = 7200 * math.log(101_325 / 30_000)               # height where the sensor's range ends

        def height(t):
            return 32_000 * (t / top if t < top else (end - t) / (end - top))

        r, gps_ready, fpga_alive, seq, beacons, resets = Rig(), False, True, 0, [], []
        for t in range(end):
            r.t = 1000 * t
            if t in gps_off:
                gps_ready = False
            elif gps_ready:
                when = datetime.datetime.fromtimestamp(start + t, datetime.timezone.utc).timetuple()[:6]
                r.bytes("gps", nav_pvt(when, 0, t / 60_000, height(t)))
            if t == fpga_hung:
                fpga_alive = False
            if fpga_alive:
                r.bytes("fpga", encode(Record(0, seq, t, 12_000_000)))
                seq += 1
            r.set("outside", 15 - 6.5 * min(height(t), 11_000) / 1000)
            r.set("pressure", 101_325 * math.exp(-height(t) / 7200))
            todo = lib.supervisor_poll(r.s, C.c_uint32(r.t), r.out)
            if todo & 1:
                beacons.append((t, beacon.decode(r.out.raw)[0][0]))
            if todo & 2:
                resets.append(t)
                fpga_alive, seq = True, 0
            if todo & 4 and t not in gps_off:
                gps_ready = True
                r.bytes("gps", ubx(5, 1, b"\x06\x8a"))

        self.assertEqual([(t, b.counter) for t, b in beacons], [(10 * i, i) for i in range(1080)])
        self.assertEqual(resets, [fpga_hung - 1 + 30])
        self.assertEqual(beacons[-1][1].fpga_seq, beacons[-1][0] - resets[0] - 1)
        self.assertAlmostEqual(max(b.alt_cm for _, b in beacons) / 100, 32_000, delta=1)
        for t, b in beacons[1:]:
            fix = not gps_off.start + 30 <= t < gps_off.stop + 10
            self.assertEqual(bool(b.valid & beacon.FIX), fix, t)
            self.assertEqual(bool(b.valid & beacon.PRESSURE), min(height(t), height(max(0, t - 30))) < low, t)
            self.assertTrue(b.valid & beacon.FPGA, t)
            if fix and t not in gps_off:
                self.assertAlmostEqual(b.alt_cm / 100, height(t), delta=1, msg=t)
                self.assertEqual(b.time, start + t)


if __name__ == "__main__":
    unittest.main()
