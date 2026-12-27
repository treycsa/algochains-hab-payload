import pathlib
import subprocess
import sys
import tempfile
import unittest

import beacon
from bench import compare
from beacon import Beacon

HERE = pathlib.Path(__file__).resolve().parent
ALL = beacon.FIX | beacon.BATTERY | beacon.BOARD | beacon.FPGA


def made(counters, **fields):
    return b"".join(beacon.encode(Beacon(**{"valid": ALL, "counter": n, "time": 1000 + 10 * n, **fields})) for n in counters)


class Bench(unittest.TestCase):
    def test_what_was_never_heard_counts_as_lost(self):
        card = made(range(100))
        for heard in (range(50), range(50, 100), range(0, 100, 2)):
            r = compare([card], made(heard))
            self.assertEqual((r["heard"], r["heard_pct"], r["not_on_card"]), (50, 50, 0))
        self.assertEqual(compare([card], b"")["heard_pct"], 0)

    def test_heard_but_not_on_the_card(self):
        r = compare([made([0, 1, 3])], made([0, 1, 2, 3]))
        self.assertEqual((r["missing"], r["heard"], r["not_on_card"]), (1, 3, 1))
        self.assertEqual(compare([made([5])], made([5], battery_mv=1))["not_on_card"], 1)     # same counter, other content

    def test_restarts(self):
        r = compare([made(range(10)), made(range(4)), made([0, 1, 0])])       # the last file holds two starts
        self.assertEqual((r["starts"], r["on_card"], r["missing"]), (4, 17, 0))

    def test_lowest_values_leave_out_what_was_not_measured(self):
        r = compare([made([0], battery_mv=12100, board_cc=-2950) + made([1], battery_mv=9000, board_cc=500, fpga_resets=2)
                     + made([2], valid=0)])
        self.assertEqual((r["battery_v"], r["board_c"], r["outside_c"], r["fpga_resets"]), ((9, 12.1), (-29.5, 5), None, 2))
        self.assertAlmostEqual(r["fix_pct"], 200 / 3)

    def test_cut_off_file_and_nothing_at_all(self):
        self.assertEqual(compare([made(range(3))[:-7]])["on_card"], 2)
        self.assertIsNone(compare([b""], b"")["heard_pct"])

    def test_program(self):
        with tempfile.TemporaryDirectory() as folder:
            card, heard, empty = (pathlib.Path(folder, n) for n in ("B00000.BIN", "heard.bin", "none.bin"))
            card.write_bytes(made(range(4)))
            heard.write_bytes(made(range(3)))
            empty.write_bytes(b"")
            run = lambda *a: subprocess.run([sys.executable, HERE / "bench.py", *a], capture_output=True, text=True, check=True).stdout
            self.assertIn("75.0% of those on the card", run(card, "--heard", heard))
            self.assertIn("no data", run(empty))


if __name__ == "__main__":
    unittest.main()
