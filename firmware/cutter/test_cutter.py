"""Test the cut-down timer on this computer.   python test_cutter.py [cc|clang|gcc]"""
import ctypes as C
import pathlib
import subprocess
import sys
import tempfile
import unittest

here = pathlib.Path(__file__).resolve().parent
CC = sys.argv.pop() if sys.argv[-1] in ("cc", "clang", "gcc") else "cc"
folder = tempfile.TemporaryDirectory()
path = pathlib.Path(folder.name, "cutter.so")
subprocess.run([CC, "-std=c99", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined", "-fsanitize-trap=undefined", "-shared", "-fPIC",
                str(here / "cutter.c"), "-o", str(path)], check=True)
lib = C.CDLL(str(path))
GET, SET = C.CFUNCTYPE(C.c_uint8, C.c_uint16), C.CFUNCTYPE(None, C.c_uint16, C.c_uint8)
STEP = 500


class Board:
    def __init__(self, cut_after=150, clock=0, memory=None):
        self.memory, self.cut_after = memory or [0xFF] * 1024, cut_after
        self.t, self.on, self.pin, self.writes = 0, [], True, [0] * 1024
        self.get = GET(lambda a: self.memory[a])
        self.set = SET(self.write)
        self.power_up(clock)

    def write(self, address, value):
        self.memory[address] = value
        self.writes[address] += 1

    def power_up(self, clock=0):
        self.c, self.offset, self.wire = C.create_string_buffer(128), clock - self.t, False
        self.ok = lib.cutter_init(self.c, self.get, self.set, C.c_uint16(self.cut_after), C.c_uint8(self.pin), self.now())

    def now(self):
        return C.c_uint32((self.t + self.offset) & 0xFFFFFFFF)

    def run(self, minutes):
        """Run on; self.on collects the seconds at which the wire was switched on."""
        for _ in range(int(minutes * 60000 / STEP)):
            self.t += STEP
            wire = bool(lib.cutter_poll(self.c, C.c_uint8(self.pin), self.now()))
            if wire and not self.wire:
                self.on.append(self.t / 1000)
            self.wire = wire


class TestCutter(unittest.TestCase):
    def test_cuts_on_time_six_times_and_stops(self):
        for clock in (0, 2**32 - 3_600_000):              # the second one makes the clock wrap in flight
            b = Board(clock=clock)
            b.run(30)
            b.pin = False
            b.run(200)
            self.assertEqual(len(b.on), 6)
            self.assertAlmostEqual(b.on[0], 30 * 60 + 10 + 150 * 60, delta=2)
            self.assertAlmostEqual(b.on[-1] - b.on[0], 150, delta=3)
            self.assertFalse(b.wire)

    def test_never_cuts_with_the_pin_in(self):
        b = Board(cut_after=1)
        b.run(600)
        self.assertEqual((b.on, sum(b.writes)), ([], 0))

    def test_a_pin_that_slips_out_briefly_does_not_start_it(self):
        b = Board(cut_after=1)
        for _ in range(20):
            b.pin = False
            b.run(8 / 60)
            b.pin = True
            b.run(1)
        self.assertEqual(b.on, [])

    def test_restarts_in_flight_do_not_stop_the_cut(self):
        b = Board()
        b.run(1)
        b.pin = False
        for _ in range(30):                               # the board restarts every 5.5 minutes
            b.run(5.5)
            b.power_up()
        b.run(60)
        self.assertEqual(len(b.on), 6)
        self.assertGreaterEqual(b.on[0], 150 * 60)
        self.assertLess(b.on[0], (150 + 1 + 30 / 4) * 60 + 10)     # at most 15 s lost each time

    def test_a_board_that_restarts_every_59_s_still_cuts(self):
        b = Board()
        b.pin = False
        b.run(1)
        while not b.on and b.t < 10 * 3_600_000:
            b.run(59 / 60)
            b.power_up()
        b.run(5)
        self.assertEqual(len(b.on), 6)
        self.assertLess(b.on[0], 150 * 60 * 59 / 45 + 60)

    def test_a_pin_wire_that_shorts_as_the_board_restarts_does_not_clear_it(self):
        b = Board()
        b.pin = False
        b.run(100)
        b.pin = True
        b.power_up()
        b.run(0.9)
        b.pin = False
        b.run(60)
        self.assertEqual(len(b.on), 6)
        self.assertAlmostEqual(b.on[0], 150 * 60 + 10, delta=16)

    def test_no_cut_while_a_crew_clears_it(self):
        b = Board(cut_after=5)
        b.pin = False
        b.run(4.9)
        b.pin = True
        b.power_up()
        b.run(100)
        self.assertEqual(b.on, [])
        self.assertEqual(set(b.memory), {0xFF})

    def test_a_shorted_pin_wire_in_flight_does_not_stop_it(self):
        b = Board()
        b.pin = False
        b.run(20)
        b.pin = True
        b.run(200)
        self.assertEqual(len(b.on), 6)

    def test_a_wire_that_resets_the_board_cannot_do_it_forever(self):
        b = Board(cut_after=1)
        b.pin = False
        b.power_up()
        resets = 0
        for _ in range(3600):
            b.run(1 / 60)
            if b.wire:
                resets += 1
                b.power_up()
        self.assertEqual(resets, 6)

    def test_ground_reset_needs_the_pin_in_at_power_up(self):
        b = Board(cut_after=5)
        b.pin = False
        b.power_up()
        b.run(3)
        b.pin = True
        b.power_up()
        b.run(30)
        self.assertEqual(b.on, [])
        self.assertEqual(set(b.memory), {0xFF})
        start = b.t / 1000
        b.pin = False
        b.run(10)
        self.assertAlmostEqual(b.on[0] - start, 310, delta=2)

    def test_bad_times_never_cut(self):
        for minutes in (0, 241, 256, 65535):
            b = Board(cut_after=minutes)
            b.pin = False
            self.assertEqual(b.ok, 0)
            b.run(300)
            self.assertEqual(b.on, [])

    def test_each_memory_byte_is_written_twice_a_flight_at_most(self):
        b = Board(cut_after=240)
        b.pin = False
        b.run(300)
        self.assertEqual(len(b.on), 6)
        self.assertLessEqual(max(b.writes), 2)


if __name__ == "__main__":
    unittest.main()
