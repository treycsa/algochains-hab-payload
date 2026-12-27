"""Test the outside air probe code against a simulated MCP9601.   python test_probe.py [cc|clang|gcc]

The simulated chip follows the register list in Adafruit's library. It is not a real one.
"""
import ctypes as C
import pathlib
import struct
import subprocess
import sys
import tempfile
import unittest

here = pathlib.Path(__file__).resolve().parent
CC = sys.argv.pop() if sys.argv[-1] in ("cc", "clang", "gcc") else "cc"
folder = tempfile.TemporaryDirectory()
lib_path = pathlib.Path(folder.name, "probe.so")
subprocess.run([CC, "-std=c99", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined", "-fsanitize-trap=undefined", "-shared", "-fPIC",
                str(here / "probe.c"), "-o", str(lib_path)], check=True)
lib = C.CDLL(str(lib_path))
WRITE, READ = C.CFUNCTYPE(C.c_int, C.c_uint8, C.c_uint8), C.CFUNCTYPE(C.c_int, C.c_uint8, C.POINTER(C.c_uint8), C.c_uint8)


class Probe(C.Structure):
    _fields_ = [("write", C.c_void_p), ("read", C.c_void_p), ("found", C.c_uint8)]


class Chip:
    def __init__(self, id_=0x41):
        self.regs, self.id, self.air, self.there, self.running, self.fault = {4: 0, 5: 0, 6: 0}, id_, 20.0, True, True, 0
        self.fail_from, self.calls, self.stops, self.stopped = 10**9, 0, None, False
        self.p, self.keep = Probe(), (WRITE(self.write), READ(self.read))
        lib.probe_init(C.byref(self.p), *self.keep)

    def answers(self):
        self.calls += 1
        return self.there and self.calls < self.fail_from

    def write(self, reg, value):
        if not self.answers():
            return 0
        self.regs[reg] = value
        return 1

    def read(self, reg, out, size):
        if not self.answers():
            return 0
        if self.stops is not None and (reg == 0 or self.stopped):   # it loses contact in the middle of its answer
            self.stopped, self.there = True, self.stops == 0
            for i in range(size):
                out[i] = self.stops
            return 1
        data = {0x20: bytes([self.id, 0x11]), 0: struct.pack(">h", round(self.air * 16)),
                4: bytes([self.regs[4] | self.fault])}.get(reg) or bytes([self.regs.get(reg, 0)])
        for i in range(size):
            out[i] = data[i]
        return 1

    def second(self):
        """One second passes, then one poll. Returns the reading or None."""
        if self.running:
            self.regs[4] |= 0x40
        self.calls, value = 0, C.c_float(999)
        return value.value if lib.probe_poll(C.byref(self.p), C.byref(value)) else None


class TestProbe(unittest.TestCase):
    def test_cold_air(self):
        c = Chip()
        for air in (20, 0, -0.0625, -40.0625, -56.5, -77, -80, -119.9375):
            c.air = air
            self.assertEqual(c.second(), air)

    def test_stuck_chip_is_not_repeated(self):
        c = Chip()
        self.assertEqual(c.second(), 20)
        c.running = False
        self.assertEqual([c.second() for _ in range(3)], [None] * 3)

    def test_broken_wire_and_impossible_numbers(self):
        c = Chip()
        for c.fault in (0x10, 0x20, 0x30):
            self.assertIsNone(c.second())
        c.fault = 0
        for c.air in (-120.0625, -270, 60.0625, 1200):
            self.assertIsNone(c.second())
        self.assertEqual(c.p.found, 1)

    def test_changed_settings_are_put_right(self):
        for reg, bad in ((5, 0x10), (6, 0x01)):         # another wire type, or asleep
            c = Chip()
            c.regs[reg] = bad
            self.assertIsNone(c.second())
            self.assertEqual((c.regs[5], c.regs[6]), (0, 0))
            self.assertEqual(c.second(), 20)

    def test_chip_that_stops_in_the_middle_of_its_answer(self):
        """Nobody sends, so the board reads ones. Or the data wire is held low: the board reads zeros, and takes them for answers."""
        for level in (0xFF, 0):
            c = Chip()
            self.assertEqual(c.second(), 20)
            c.stops = level
            self.assertEqual([c.second(), c.second()], [None, None])

    def test_missing_wrong_or_failing_chip(self):
        other = Chip(id_=0x40)
        self.assertIsNone(other.second())
        self.assertEqual(other.p.found, 0)
        c = Chip()
        c.there = False
        self.assertIsNone(c.second())
        self.assertEqual(c.p.found, 0)
        c.there = True
        self.assertEqual(c.second(), 20)
        for c.fail_from in range(1, 8):                 # the wire bus fails at each step in turn
            self.assertIsNone(c.second())
            self.assertEqual(c.p.found, 1)
        c.fail_from = 10**9
        self.assertEqual(c.second(), 20)


if __name__ == "__main__":
    unittest.main()
