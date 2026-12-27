"""Test the motion sensor code against a simulated ICM-20948.   python test_motion.py [cc|clang|gcc]

The simulated sensor follows SparkFun's register list. It is not a real one.
"""
import ctypes as C
import pathlib
import struct
import subprocess
import sys
import tempfile
import unittest

here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1] / "ground"))
import motion  # noqa: E402

CC = sys.argv.pop() if sys.argv[-1] in ("cc", "clang", "gcc") else "cc"
folder = tempfile.TemporaryDirectory()
lib_path = pathlib.Path(folder.name, "motion.so")
subprocess.run([CC, "-std=c99", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined", "-fsanitize-trap=undefined", "-shared", "-fPIC",
                str(here / "motion.c"), str(here / "beacon.c"), "-o", str(lib_path)], check=True)
lib = C.CDLL(str(lib_path))
WRITE, READ = C.CFUNCTYPE(C.c_int, C.c_uint8, C.c_uint8), C.CFUNCTYPE(C.c_int, C.c_uint8, C.POINTER(C.c_uint8), C.c_uint8)


class Sensor:
    def __init__(self, id_=0xEA):
        self.id, self.t, self.there, self.resets = id_, 0, True, 0
        self.power_on()

    def power_on(self):
        self.banks = [{0x00: self.id, 0x06: 0x41}, {}, {0x01: 0x01, 0x14: 0x01}, {}]
        self.bank, self.quiet_to = 0, 0

    def write(self, reg, value):
        if not self.there or self.t < self.quiet_to:
            return 0
        if reg == 0x7F:
            self.bank = value >> 4
        elif self.bank == 0 and reg == 6 and value & 0x80:
            self.power_on()
            self.resets, self.quiet_to = self.resets + 1, self.t + 50
        else:
            self.banks[self.bank][reg] = value
        return 1

    def read(self, reg, out, size):
        if not self.there or self.t < self.quiet_to:
            return 0
        data = [self.banks[self.bank].get(reg + i, 0) for i in range(size)]
        if self.bank == 0 and reg == 0x2D and self.banks[0][6] == 1:
            assert (self.banks[2][0x14], self.banks[2][0x01]) == (0x37, 0x37)     # 16 g, 2000 degrees a second, about 6 Hz
            data = struct.pack(">6h", 0, -2048, 32767, 164, -164, self.t % 1000)[:size]
        for i, x in enumerate(data):
            out[i] = x
        return 1


def run(sensor, seconds, start=0, at=None):
    m, out, log = C.create_string_buffer(64), C.create_string_buffer(20), b""
    write, read = WRITE(sensor.write), READ(sensor.read)
    lib.motion_init(m, write, read, C.c_uint32(start))
    for ms in range(int(seconds * 1000)):
        sensor.t = ms
        if at:
            at(ms)
        if lib.motion_poll(m, C.c_uint32((start + ms) & 0xFFFFFFFF), out):
            log += out.raw
    return motion.decode(log)


class TestMotion(unittest.TestCase):
    def test_ten_readings_a_second_with_the_right_scale(self):
        s = Sensor()
        rows, skipped = run(s, 10)
        self.assertEqual((skipped, s.resets), (0, 1))
        self.assertAlmostEqual(len(rows), 98, delta=1)
        self.assertEqual({b[0] - a[0] for a, b in zip(rows, rows[1:])}, {100})
        ms, a, r = rows[5]
        self.assertEqual(a[:2], (0, -1))
        self.assertAlmostEqual(a[2], 16, delta=0.001)
        self.assertEqual(r, (10, -10, (ms % 1000) / 16.4))

    def test_sensor_that_loses_power_is_set_up_again(self):
        s = Sensor()
        rows, _ = run(s, 20, at=lambda ms: s.power_on() if ms == 8000 else None)
        times = [ms for ms, _, _ in rows]
        self.assertEqual(s.resets, 2)
        self.assertLess(max(b - a for a, b in zip(times, times[1:])), 5500)
        self.assertGreater(times[-1], 19800)

    def test_missing_or_unknown_sensor(self):
        s = Sensor()
        s.there = False

        def plug(ms):
            s.there = ms > 12000
        rows, _ = run(s, 30, at=plug)
        self.assertGreater(rows[0][0], 12000)
        self.assertGreater(len(rows), 100)
        other = Sensor(id_=0x71)
        self.assertEqual(run(other, 20)[0], [])
        self.assertLessEqual(other.resets, 5)

    def test_clock_wraps(self):
        self.assertAlmostEqual(len(run(Sensor(), 10, start=2**32 - 5000)[0]), 98, delta=1)

    def test_decoder_skips_damage(self):
        s = Sensor()
        out, m, log = C.create_string_buffer(20), C.create_string_buffer(64), []
        write, read = WRITE(s.write), READ(s.read)
        lib.motion_init(m, write, read, 0)
        for s.t in range(3000):
            if lib.motion_poll(m, s.t, out):
                log.append(out.raw)
        data = b"".join(log[:5]) + b"\xa5\x4d\x00" + b"".join(log[5:10]) + log[10][:7]
        rows, skipped = motion.decode(data)
        self.assertEqual((len(rows), skipped), (10, 3))


if __name__ == "__main__":
    unittest.main()
