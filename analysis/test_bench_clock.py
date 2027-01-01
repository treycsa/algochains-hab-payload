import math
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import bench_clock as m
from bench_clock import beacon, packets

ROOT = pathlib.Path(__file__).resolve().parent.parent
MISSING = next((tool for tool in ("cc", "c++") if not shutil.which(tool)), None)
if not MISSING:
    sys.path.insert(0, str(ROOT / "firmware" / "supervisor" / "sim"))
    import fly

FRESH = beacon.BOARD | beacon.FPGA


def packet(seq, second=None, flags=0):
    return packets.Record(flags, seq, m.HZ * (1 + (seq if second is None else second)), m.HZ + seq % 7)


def card(records, every=10, board=lambda t: 20.0):
    """The two files of a logger that heard these packets, with a beacon after every tenth."""
    newest = records[every - 1 :: every]
    return (b"".join(map(packets.encode, records)),
            b"".join(beacon.encode(beacon.Beacon(valid=FRESH, counter=n, board_cc=round(100 * board(r.ticks / m.HZ)), fpga_flags=r.flags,
                                                 fpga_seq=r.seq, fpga_interval=r.interval)) for n, r in enumerate(newest)))


def judge(clock_files, beacon_files):
    c = m.read_clock(clock_files, beacon_files)[0]
    return m.judge_clock(c)[0], c


class Clock(unittest.TestCase):
    def test_nothing_missing(self):
        f, b = card([packet(n) for n in range(100)])
        state, c = judge([f], [b])
        self.assertEqual((state, c.packets, c.missing, c.starts, c.beacons), ("PASS", 100, 0, 1, 10))

    def test_packets_taken_out_are_counted(self):
        whole = [packet(n) for n in range(100)]
        _, b = card(whole)
        kept = [r for r in whole if r.seq not in (41, 42, 77)]
        state, c = judge([b"".join(map(packets.encode, kept))], [b])
        self.assertEqual((state, c.missing, c.unknown, c.starts), ("FAIL", 3, 0, 1))

    def test_the_end_is_missing(self):
        """No number shows that. The beacons do."""
        whole = [packet(n) for n in range(100)]
        state, c = judge([b"".join(map(packets.encode, whole[:85]))], [card(whole)[1]])
        self.assertEqual((state, c.missing, c.unknown), ("FAIL", 0, 2))                    # those that name 89 and 99

    def test_one_changed_byte(self):
        f, b = card([packet(n) for n in range(100)])
        f = bytearray(f)
        f[20 * 50 + 9] ^= 1
        state, c = judge([bytes(f)], [b])
        self.assertEqual((state, c.missing, c.bad_bytes), ("FAIL", 1, 20))

    def test_a_new_start_of_the_fpga_is_not_lost_packets(self):
        f, b = card([packet(n) for n in range(50)] + [packet(n) for n in range(30)])
        state, c = judge([f], [b])
        self.assertEqual((state, c.starts, c.missing), ("FAIL", 2, 0))
        f, b = card([packet(n) for n in range(50)] + [packet(n) for n in range(30) if n != 4])
        self.assertEqual((judge([f], [b])[1].starts, judge([f], [b])[1].missing), (2, 1))

    def test_a_new_set_of_files_goes_on_counting(self):
        one, two = card([packet(n) for n in range(50)]), card([packet(n) for n in range(53, 100)])
        state, c = judge([one[0], two[0]], [one[1], two[1]])
        self.assertEqual((state, c.starts, c.missing), ("FAIL", 1, 3))

    def test_dropped_and_silent(self):
        f, b = card([packet(n, flags=packets.DROPPED * (n == 5)) for n in range(100)])
        self.assertEqual((judge([f], [b])[0], judge([f], [b])[1].dropped), ("FAIL", 1))
        quiet = beacon.encode(beacon.Beacon(counter=99))
        f, b = card([packet(n) for n in range(100)])
        self.assertEqual(judge([f], [quiet + b])[0], "PASS")                              # before the first packet came
        self.assertEqual((judge([f], [b + quiet])[0], judge([f], [b + quiet])[1].silent), ("FAIL", 1))

    def test_no_fpga_data_is_a_result_of_its_own(self):
        quiet = beacon.encode(beacon.Beacon())
        for files in ([b""], [], [b"\x00\xff" * 500]):
            state, c = judge(files, [quiet] * 5)
            self.assertEqual((state, c.missing), ("NO FPGA DATA", 0))
            self.assertNotIn("Missing", m.show(c))
        self.assertEqual(judge([card([packet(0)])[0]], [])[0], "NOT JUDGED")


@unittest.skipIf(MISSING, f"no {MISSING}")
class SimulatedCard(unittest.TestCase):
    """The files that the real flight program writes in the simulator, against what the simulated FPGA sent."""

    def check(self, fault, state, **counts):
        f = fly.fly(fault)
        files = [[data for name, data in sorted(f.card.items()) if name[0] == kind] for kind in "FB"]
        got, c = judge(*files)
        self.assertEqual((got, {k: getattr(c, k) for k in counts}), (state, counts))
        return f, c

    def test_perfect(self):
        f, c = self.check("none", "PASS", missing=0, starts=1, unknown=0)
        self.assertLessEqual(len(f.fpga.sent) - c.packets, 10)                             # what came after the last beacon

    def test_lost_packets_are_those_that_the_fpga_sent(self):
        for fault in ("restart", "card-out", "fpga-wire-noisy"):
            with self.subTest(fault):
                f, c = self.check(fault, "FAIL", starts=1)
                data = b"".join(d for name, d in sorted(f.card.items()) if name[0] == "F")
                have = {r.seq for r in packets.decode(data)[0]}
                self.assertEqual(c.missing, sum(min(have) < r.seq < max(have) and r.seq not in have for _, r in f.fpga.sent))
                self.assertGreater(c.missing, 5)

    def test_logger_switched_the_fpga_off_and_on(self):
        self.check("fpga-hangs", "FAIL", starts=2, missing=0)

    def test_broken_wire(self):
        self.check("fpga-wire-broken", "NO FPGA DATA", missing=0)


class Crystal(unittest.TestCase):
    def cold_test(self, crystal, minutes=range(0, 200, 10), board=lambda t: 20 - 45 * math.sin(math.pi * t / 12000)):
        f, b = card([packet(n) for n in range(12000)], board=board)
        _, run, beacons = m.read_clock([f], [b])
        return m.pair(m.board_history(run, beacons), [(60 * t, crystal(60 * t, board)) for t in minutes])

    def test_the_line_comes_back(self):
        pairs = self.cold_test(lambda t, board: 3 + 1.1 * board(t))
        offset, slope, worst = m.line(pairs)
        self.assertAlmostEqual(offset, 3, delta=0.1)
        self.assertAlmostEqual(slope, 1.1, delta=0.01)
        self.assertLess(worst, 0.2)                                                        # beacons are 10 s apart
        self.assertEqual(m.judge_crystal(pairs)[0], "PASS")

    def test_by_hand(self):
        """Logger 0, 10, 20 and crystal 1, 14, 21: slope 200 / 200 = 1, offset 12 - 10 = 2, distances -1, 2, -1."""
        offset, slope, worst = m.line([(0, 1), (10, 14), (20, 21)])
        self.assertAlmostEqual(offset, 2)
        self.assertAlmostEqual(slope, 1)
        self.assertAlmostEqual(worst, 2)

    def test_a_crystal_that_lags_behind_fails(self):
        late = lambda seconds: self.cold_test(lambda t, board: board(max(0, t - seconds)))
        self.assertEqual(m.judge_crystal(late(60))[0], "PASS")
        self.assertEqual(m.judge_crystal(late(900))[0], "FAIL")

    def test_one_wrong_reading_fails(self):
        pairs = self.cold_test(lambda t, board: board(t) + 6 * (t == 6000))
        self.assertEqual(m.judge_crystal(pairs)[0], "FAIL")

    def test_too_little_is_not_judged(self):
        self.assertEqual(m.judge_crystal([])[0], "NOT JUDGED")
        self.assertEqual(m.judge_crystal(self.cold_test(lambda t, board: board(t), range(0, 90, 10)))[0], "NOT JUDGED")
        warm = self.cold_test(lambda t, board: board(t), board=lambda t: 20 + t / 1000)
        self.assertEqual(m.judge_crystal(warm)[0], "NOT JUDGED")
        self.assertEqual(self.cold_test(lambda t, board: 0, range(1000, 1100, 10)), [])    # long after the last beacon

    def test_only_until_the_fpga_starts_again(self):
        f, b = card([packet(n) for n in range(500)] + [packet(n) for n in range(100)])
        _, run, beacons = m.read_clock([f], [b])
        history = m.board_history(run, beacons)
        self.assertEqual((len(run), history[-1][0]), (500, 500))
        self.assertEqual(history, sorted(history))

    def test_steepest(self):
        """At -40 C, x is -65: 1.1e-4 x 65^3 = 30.2 ppm, so A1 is at most (50 - 30.2) / 65 = 0.305. Slope 0.305 + 3.3e-4 x 65^2 = 1.70."""
        self.assertAlmostEqual(m.steepest(-40), 1.70, delta=0.005)


    def test_measured_slope(self):
        """A clock that gains 0.5 ppm for each degree: at 12 MHz that is 6 ticks a second."""
        board = lambda t: 20 - t / 100
        make = lambda n, flags=0: [packets.Record(flags, i, m.HZ * (1 + i), m.HZ + round(6 * board(i))) for i in range(n)]

        def slope(records):
            f, b = card(records, board=board)
            _, run, beacons = m.read_clock([f], [b])
            return m.measured_slope(run, m.board_history(run, beacons))
        self.assertAlmostEqual(slope(make(4000)), 0.5, delta=0.01)
        self.assertIsNone(slope(make(4000, packets.NO_PPS | packets.NO_INTERVAL)))         # no GPS in the cold box
        self.assertIsNone(slope(make(300)))                                                # 3 degrees are one step


class Sheet(unittest.TestCase):
    def test_damaged_thermometer_rows_do_not_hide_later_readings(self):
        with tempfile.TemporaryDirectory() as folder:
            readings = pathlib.Path(folder) / "readings.csv"
            readings.write_text("minutes,celsius\n0,20\n1,\nnot-a-time,18\n2,NaN\n3,17\n")
            self.assertEqual(m.read_thermometer(readings), [(0, 20), (180, 17)])
            readings.write_text("minutes,temperature\n0,20\n")
            self.assertEqual(m.read_thermometer(readings), [])

    def test_limits_are_those_of_the_bench_sheet(self):
        sheet = (ROOT / "docs" / "BENCH_TESTS.md").read_text(encoding="utf-8")
        self.assertIn(f"No reading more than {m.SCATTER_C:.0f} °C from the line", sheet)
        self.assertIn(f"at least {m.READINGS} readings over at least {m.SPAN_C} °C", sheet)
        self.assertIn(f"up to {m.SCATTER_C * m.steepest(-40):.1f} ppm", sheet)
        even = 2 * m.SILICON_PPM / (m.HOT - m.COLD)                                        # 50 ppm over 125 C
        self.assertIn(f"2 °C would be {m.SCATTER_C * even:.1f} ppm", sheet)
        self.assertIn(f"at most ±{m.SILICON_PPM} ppm", (ROOT / "docs" / "PART_LIMITS.md").read_text(encoding="utf-8"))

    def test_program(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = pathlib.Path(folder)
            run = lambda *a: subprocess.run([sys.executable, ROOT / "analysis" / "bench_clock.py", folder, *a], capture_output=True, text=True)
            self.assertIn("no F or B files", run().stderr)
            f, b = card([packet(n) for n in range(3000)], board=lambda t: 20 - t / 60)
            (folder / "F00000.BIN").write_bytes(f)
            (folder / "B00000.BIN").write_bytes(b)
            self.assertEqual(run().returncode, 0)
            readings = folder / "readings.csv"
            for error, code, word in ((0, 0, "PASS"), (9, 1, "FAIL")):
                readings.write_text("minutes,celsius\n" + "".join(f"{t},{25 - t + error * (t == 20)}\n" for t in range(1, 50, 3 if not error else 1)))
                p = run("--crystal", readings)
                self.assertEqual((p.returncode, re.search(r"Temperature: (\w+)", p.stdout)[1]), (code, word), p.stdout)
            (folder / "F00000.BIN").write_bytes(f[:20000] + f[20020:])
            self.assertEqual(run().returncode, 1)


if __name__ == "__main__":
    unittest.main()
