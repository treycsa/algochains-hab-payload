"""Test the battery meter program against simulated INA228 meters.   python -m unittest test_meter   (from this folder)

The simulated meter follows TI's datasheet. It is not a real one, so these tests show only that the program agrees with
the datasheet on paper. Expected values are worked out by hand in the comments.
"""
import contextlib
import csv
import io
import os
import pathlib
import signal
import sys
import tempfile
import unittest
from unittest import mock

import meter


class Chip:
    """One INA228 with a 0.015 ohm shunt. Works out its registers from volts and amps, not with the program's constants."""

    def __init__(self, volts, amps):
        self.volts, self.amps, self.there, self.answer = volts, amps, True, None
        self.power_on()

    def power_on(self):
        self.r, self.joules, self.pointer = {0x00: 0, 0x01: 0xFB68, 0x02: 0x1000, 0x3E: 0x5449, 0x3F: 0x2281}, 0.0, 0

    def step(self):                                        # amps per step of CURRENT, from SHUNT_CAL (datasheet, 8.1.2)
        return self.r[0x02] / (13107.2e6 * 0.015)

    def run(self, seconds):
        self.joules += abs(self.volts * self.amps) * seconds

    def transfer(self, data, size):
        if not self.there:
            raise OSError(121, "Remote I/O error")         # what Linux says when nothing answers
        self.pointer = data[0]
        if len(data) == 3:
            assert self.pointer in (0, 1, 2), "not a register that this program should write"
            value = data[1] << 8 | data[2]
            if self.pointer == 0 and value & 0x8000:
                self.power_on()
            else:
                self.r[self.pointer] = value
        if not size:
            return b""
        if self.answer is not None:
            return bytes([self.answer]) * size
        value, right = {
            0x05: (round(self.volts / 195.3125e-6) << 4, 3),
            0x07: ((round(self.amps / self.step()) & 0xFFFFF) << 4, 3),
            0x09: (int(self.joules / (16 * 3.2 * self.step())), 5),
        }.get(self.pointer) or (self.r[self.pointer], 2)
        assert size == right, "wrong size for this register"
        return value.to_bytes(size, "big")


class Bench(unittest.TestCase):
    def setUp(self):
        self.now, self.events = 0.0, []
        self.chips = {0x40: Chip(12.0, 0.25), 0x41: Chip(5.5, 1.5)}
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.name = os.path.join(folder.name, "run")
        self.addCleanup(signal.signal, signal.SIGINT, signal.getsignal(signal.SIGINT))
        for target, new in (("time.sleep", self.sleep), ("time.monotonic", lambda: self.now), ("time.time", lambda: 1.8e9 + self.now)):
            patch = mock.patch(target, new)
            patch.start()
            self.addCleanup(patch.stop)

    def sleep(self, seconds):
        self.now += seconds
        for chip in self.chips.values():
            chip.run(seconds)
        while self.events and self.now >= self.events[0][0]:
            self.events.pop(0)[1]()

    def transfer(self, address, data, size=0):
        if address not in self.chips:
            raise OSError(121, "Remote I/O error")
        return self.chips[address].transfer(data, size)

    def program(self, *arguments):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["meter.py", *arguments]), mock.patch.object(meter, "open_i2c", lambda: self.transfer), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            meter.main()
        return out.getvalue()

    def record(self, seconds, *arguments, events=()):
        self.events = [*events, (seconds, lambda: signal.raise_signal(signal.SIGINT))]
        out = self.program(self.name, *arguments)
        with open(self.name + ".csv", newline="") as file:
            return out, list(csv.DictReader(file))

    def test_volts_amps_and_energy(self):
        out, rows = self.record(3600.5)
        main, heater = rows[-2:]
        self.assertEqual((main["string"], heater["string"]), ("main", "heater"))
        self.assertAlmostEqual(float(main["volts"]), 12, 2)
        self.assertAlmostEqual(float(main["amps"]), 0.25, 3)
        self.assertAlmostEqual(float(main["wh"]), 3.0, 1)                       # 12 V x 0.25 A for an hour
        self.assertAlmostEqual(float(heater["wh"]), 8.25, 1)                    # 5.5 V x 1.5 A for an hour
        self.assertAlmostEqual(float(heater["wh_check"]), 8.25, 1)
        self.assertGreater(len(rows), 2 * 3400)
        self.assertIn("not empty yet", out)
        self.assertNotIn("meets", out)
        self.assertNotIn("FAILS", out)

    def test_settings(self):
        self.record(2)
        # Current step 10 A / 2^19 = 19.0735 uA. 13107.2e6 x 19.0735e-6 x 0.015 = 3750.
        # 0xF902: mode 15, then 4, 4 and 0 (0.54, 0.54 and 0.05 ms), then 2 (16 readings): 16 x 1.13 ms = 18 ms.
        self.assertEqual([self.chips[0x40].r[i] for i in range(3)], [0, 15 << 12 | 4 << 9 | 4 << 6 | 0 << 3 | 2, 3750])

    def test_short_dip_is_kept(self):
        chip = self.chips[0x40]
        dip = (5.2, lambda: setattr(chip, "volts", 7.0)), (5.3, lambda: setattr(chip, "volts", 12.0))
        out, rows = self.record(10.5, "--only", "main", events=dip)
        self.assertEqual({row["string"] for row in rows}, {"main"})
        self.assertAlmostEqual(min(float(row["volts_min"]) for row in rows), 7, 2)
        self.assertGreater(min(float(row["volts"]) for row in rows), 11)
        self.assertIn("lowest voltage before that: 7.00 V", out)

    def test_empty_ends_the_count(self):
        chip = self.chips[0x41]
        chip.amps = 15 / 5.5                                                    # 15 W, so 12.5 Wh in 3,000 s
        out, _ = self.record(3300, "--only", "heater", events=[(3000, lambda: setattr(chip, "volts", 3.0))])
        self.assertRegex(out, r"heater: 12\.5\d? Wh until it stayed under 3\.2 V")
        self.assertIn("meets the 11.3 Wh of T2, if the thermometers", out)
        self.assertIn("lowest voltage before that: ", out)

    def test_weak_packs_fail(self):
        for seconds, words, not_words in ((2880, "FAILS the 10.8 Wh of T2", "cannot fly"), (1800, "cannot fly", "meets")):
            with self.subTest(seconds):                                         # 12 V x 1 A: 9.6 Wh and 6 Wh
                self.name += "x"
                self.now, chip = 0.0, Chip(12.0, 1.0)
                self.chips[0x40] = chip
                out, _ = self.record(seconds + 5, "--only", "main", events=[(seconds, lambda: setattr(chip, "volts", 5.0))])
                self.assertIn(words, out)
                self.assertNotIn(not_words, out)

    def test_pack_connected_late(self):
        chip = self.chips[0x40]
        chip.volts, chip.amps = 0.0, 0.0
        out, _ = self.record(20, "--only", "main", events=[(10, lambda: vars(chip).update(volts=12.0, amps=0.25))])
        self.assertIn("not empty yet", out)

    def test_meter_loses_its_power(self):
        chip = self.chips[0x40]
        out, rows = self.record(3600.5, "--only", "main", events=[(1800, chip.power_on)])
        self.assertEqual([row["note"] for row in rows].count("restart"), 1)
        self.assertEqual(chip.r[2], 3750)
        self.assertAlmostEqual(float(rows[-1]["wh"]), 3.0, 1)                   # at most two seconds are lost
        energies = [float(row["wh"]) for row in rows]
        self.assertEqual(energies, sorted(energies))
        self.assertIn("main: at least 3.0", out)
        self.assertIn("NOT MEASURED", out)

    def test_restart_on_a_weak_pack_is_no_verdict(self):
        chip = self.chips[0x40]
        out, _ = self.record(1000, "--only", "main", events=[(500, chip.power_on), (900, lambda: setattr(chip, "volts", 5.0))])
        self.assertIn("at least", out)
        self.assertIn("NOT MEASURED", out)
        self.assertNotIn("FAILS", out)

    def test_sum_that_falls_is_a_restart(self):
        chip = self.chips[0x40]
        _, rows = self.record(1000, "--only", "main", events=[(500, lambda: setattr(chip, "joules", 0.0))])
        self.assertEqual([row["note"] for row in rows].count("restart"), 1)
        self.assertAlmostEqual(float(rows[-1]["wh"]), 0.83, 1)                  # 3 W x 1,000 s

    def test_loose_wire_loses_no_energy(self):
        chip = self.chips[0x40]
        gap = (100, lambda: setattr(chip, "there", False)), (700, lambda: setattr(chip, "there", True))
        out, rows = self.record(3600.5, "--only", "main", events=gap)
        self.assertGreater([row["note"] for row in rows].count("no answer"), 500)
        self.assertNotIn("restart", {row["note"] for row in rows})
        self.assertAlmostEqual(float(rows[-1]["wh"]), 3.0, 1)
        self.assertIn("did not answer", out)

    def test_stuck_wires_are_no_reading(self):
        for stuck in 0x00, 0xFF:
            with self.subTest(stuck):
                self.name += "x"
                self.now, self.chips[0x40] = 0.0, Chip(12.0, 0.25)
                chip = self.chips[0x40]
                jam = (10, lambda: setattr(chip, "answer", stuck)), (20, lambda: setattr(chip, "answer", None))
                _, rows = self.record(60, "--only", "main", events=jam)
                self.assertEqual({round(float(row["volts"])) for row in rows if row["volts"] and row["note"] == ""} - {12}, set())
                self.assertLess(float(rows[-1]["wh"]), 0.06)                    # 3 W for a minute is 0.05 Wh

    def test_wires_swapped(self):
        self.chips[0x40].amps = -0.25
        out, rows = self.record(30, "--only", "main")
        self.assertAlmostEqual(float(rows[-1]["amps"]), -0.25, 3)
        self.assertAlmostEqual(float(rows[-1]["wh_check"]), 0.025, 2)           # 3 W for 30 s, counted as positive like the meter's own sum
        self.assertGreater(float(rows[-1]["wh_check"]), 0)
        self.assertIn("swap the two wires", out)

    def test_energy_that_does_not_fit_is_no_result(self):
        rows = [dict(string="main", volts=v, volts_min=v, wh="11.5", wh_check="9.0", note="") for v in ("12.0", "5.0")]
        text = "\n".join(meter.result(rows, "main"))
        self.assertIn("NOT MEASURED", text)
        self.assertNotIn("meets", text)

    def test_file_that_ends_in_the_middle_of_a_row(self):
        self.record(10, "--only", "main")
        path = pathlib.Path(self.name + ".csv")
        path.write_bytes(path.read_bytes()[:-12])
        self.assertIn("main: ", self.program("--read", str(path)))

    def test_refuses(self):
        self.record(2)
        before = pathlib.Path(self.name + ".csv").read_bytes()
        self.events = [(self.now + 3, lambda: signal.raise_signal(signal.SIGINT))]               # in case it does not refuse
        with self.assertRaisesRegex(SystemExit, "exists"):
            self.program(self.name)
        self.assertEqual(pathlib.Path(self.name + ".csv").read_bytes(), before)
        del self.chips[0x41]
        with self.assertRaisesRegex(SystemExit, "heater string at address 0x41"):
            self.program(self.name + "2")
        self.chips[0x40].r[0x3F] = 0x2381
        with self.assertRaisesRegex(SystemExit, "main string"):
            self.program(self.name + "2")
        self.assertFalse(os.path.exists(self.name + "2.csv"))
        with self.assertRaises(SystemExit):
            self.program()

    def test_marks_are_those_of_the_test_sheet(self):
        sheet = (pathlib.Path(__file__).resolve().parents[1] / "docs" / "BENCH_TESTS.md").read_text(encoding="utf-8")
        for name, (good, fly) in meter.MARKS_WH.items():
            self.assertRegex(sheet, rf"{name} string of \d cells at −30 °C \| At least {good} Wh, measured\. Below {fly} Wh it cannot fly")
        self.assertIn(f"At least {meter.EMPTY_V['main']} V, on the meter", sheet)


if __name__ == "__main__":
    unittest.main()
