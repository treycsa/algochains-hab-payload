"""Test the supervisor logic from Python.   python test_supervisor.py [cc|clang|gcc]"""
import calendar
import ctypes as C
import datetime
import math
import random
import struct
import unittest
from dataclasses import replace

from rig import Rig, beacon, lib, nav_pvt, ubx
from packets import Record, encode


class Supervisor(unittest.TestCase):
    def test_everything_reaches_the_beacon(self):
        r = Rig()
        r.bytes("gps", nav_pvt())
        r.bytes("fpga", encode(Record(2, 77, 5, 12_000_024)))
        for name, v in (("outside", -76.99), ("board", 21.5), ("pressure", 101325), ("battery", 6.123)):
            r.set(name, v)
        b, reset = r.poll()
        self.assertFalse(reset)
        self.assertEqual(b, beacon.Beacon(63, 0, calendar.timegm((2027, 3, 1, 12, 0, 5)), 15_000_000, -25_000_000,
                                          3_012_345, -7699, 2150, 101325, 6123, 2, 77, 12_000_024))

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
        for name, values in (("outside", (-120.1, 85.1, math.nan, math.inf)), ("board", (-300, math.nan)),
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

    def test_fpga_that_never_answers_is_left_on_after_ten_resets(self):
        r, resets, last = Rig(), 0, None
        for _ in range(1000):
            b, reset = r.poll(1000)
            resets, last = resets + reset, b or last
        self.assertEqual((resets, last.fpga_resets), (10, 10))
        r.bytes("fpga", encode(Record(9, 1, 2, 3)))         # it speaks again: guarded again
        self.assertEqual(sum(r.poll(1000)[1] for _ in range(1000)), 10)
        b = r.poll(10_000)[0]
        self.assertEqual((b.fpga_resets, b.fpga_flags), (15, 0))      # 15 or more

    def test_silent_wires_are_switched_off_and_on_once_a_minute(self):
        r = Rig()
        asked = []
        for s in range(1, 400):
            r.t += 1000
            if s <= 100:
                lib.supervisor_wires(r.s, C.c_uint32(r.t))
                r.bytes("gps", nav_pvt())
            if lib.supervisor_poll(r.s, C.c_uint32(r.t), r.out) & 8:
                asked.append(s)
        self.assertEqual(asked, [160, 220, 280, 340])
        lib.supervisor_wires(r.s, C.c_uint32(r.t + 5))        # answered later in the same pass
        self.assertFalse(lib.supervisor_poll(r.s, C.c_uint32(r.t), r.out) & 8)

    def test_silent_gps_receiver_has_its_power_cut_less_and_less_often(self):
        def asks(r, seconds, data=b""):
            got = []
            for s in range(1, seconds + 1):
                r.t += 1000
                lib.supervisor_wires(r.s, C.c_uint32(r.t))            # all other parts answer
                r.bytes("gps", data)
                if lib.supervisor_poll(r.s, C.c_uint32(r.t), r.out) & 8:
                    got.append(s)
            return got
        r = Rig()
        self.assertEqual(asks(r, 500, nav_pvt(fix=0)), [])            # without a fix it still reports
        self.assertEqual(asks(r, 2000, b"\xff"), [60, 180, 420, 900, 1380, 1860])
        self.assertEqual(asks(r, 1, nav_pvt(fix=0)), [])              # it speaks again, but the cuts have not brought a position
        self.assertEqual(asks(r, 500), [480])
        self.assertEqual(asks(r, 1, nav_pvt()), [])                   # now there is one: guarded as at first
        self.assertEqual(asks(r, 200), [60, 180])
        self.assertEqual(asks(Rig(50_000), 70), [60])                 # the minute begins when the set-up has ended

    def test_gps_receiver_that_starts_slowly(self):
        """From power-on to its first report it needs 130 s. Each cut lets it begin again, but soon the wait is longer than that."""
        r, start, cuts = Rig(), 0, []
        for s in range(1, 1000):
            r.t += 1000
            lib.supervisor_wires(r.s, C.c_uint32(r.t))
            if s - start >= 130:
                r.bytes("gps", nav_pvt())
            if lib.supervisor_poll(r.s, C.c_uint32(r.t), r.out) & 8:
                cuts.append(s)
                start = s
        self.assertEqual(cuts, [60, 180])

    def test_silent_wires_do_not_count_for_the_gps_receiver(self):
        r = Rig()
        asked = 0
        for s in range(2000):
            r.t += 1000
            if s >= 1000:
                lib.supervisor_wires(r.s, C.c_uint32(r.t))
            asked += bool(lib.supervisor_poll(r.s, C.c_uint32(r.t), r.out) & 8)
        self.assertEqual(asked, 16 + 4)               # the last of 16 at 960 s, then after 1, 2, 4 and 8 minutes

    def test_card_flag_follows_the_card(self):
        r, seen = Rig(), []
        for working in (0, 1, 1, 0, 1):
            lib.supervisor_card(r.s, C.c_uint8(working))
            seen.append(bool(r.poll(10_000)[0].valid & beacon.CARD))
        self.assertEqual(seen, [False, True, True, False, True])

    def test_garbage_does_not_count_as_a_heartbeat(self):
        r = Rig()
        hits = 0
        for _ in range(31):
            r.bytes("fpga", encode(Record(0, 1, 2, 3))[:-1] + b"\x00")
            hits += r.poll(1000)[1]
        self.assertEqual(hits, 1)

    def test_a_flipped_bit_is_soon_forgotten(self):
        """Each bit of the supervisor's memory in turn is wrong at a moment when both frames are half received. Nothing outside that memory
        may change, the power of the wires may be cut once at most, and from half a minute later on the beacons come every 10 s with the
        right readings. The number of a beacon and that of the FPGA's resets can stay wrong: they are only passed on."""
        packet, report = encode(Record(0, 77, 5, 12_000_024)), nav_pvt()
        r, fill = Rig(), b"\xaa" * 1024
        C.memmove(r.s, fill, 1024)
        lib.supervisor_init(r.s, C.c_uint32(0))
        size = r.s.raw.index(b"\xaa" * 16)                 # it clears all of its own memory

        def run(seconds):
            got = {}
            for s in range(1, seconds + 1):
                lib.supervisor_wires(r.s, C.c_uint32(r.t))
                lib.supervisor_card(r.s, C.c_uint8(1))
                for name, v in (("outside", -50), ("board", 10), ("pressure", 50_000), ("battery", 12)):
                    r.set(name, v)
                if s % 3 == 0:
                    r.bytes("fpga", packet)
                    r.bytes("gps", report)
                b, reset = r.poll(1000)
                if b:
                    got[s] = replace(b, counter=0, fpga_resets=0), reset
            return got
        right = [*run(25).values()][-1]
        self.assertEqual((right[0].valid, right[1]), (127, False))
        r.bytes("fpga", packet[:9])
        r.bytes("gps", report[:70])
        t, before = r.t, int.from_bytes(r.s.raw[:size], "little")
        for bit in range(8 * size):
            r.t, r.cuts = t, 0
            C.memmove(r.s, (before ^ 1 << bit).to_bytes(size, "little") + fill, 1024)
            for _ in range(5):                              # passes before the next report
                r.poll()
            r.bytes("fpga", packet[9:])
            r.bytes("gps", report[70:])
            late = {s: b for s, b in run(55).items() if s > 30}
            self.assertLessEqual(r.cuts, 1, f"byte {bit // 8}, bit {bit % 8}")
            self.assertEqual(r.s.raw[size:], fill[size:], f"byte {bit // 8}, bit {bit % 8}")
            self.assertEqual([*late.values()], [right] * len(late), f"byte {bit // 8}, bit {bit % 8}")
            self.assertEqual({b - a for a, b in zip(late, [*late][1:])}, {10}, f"byte {bit // 8}, bit {bit % 8}")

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
