import os
import random
import shutil
import tempfile
import unittest

import config_upset as m
from packets import NO_INTERVAL, NO_PPS, Record

SECOND = 12_000_000
READY = bool(shutil.which("cc") and m.chip_file() and (m.BUILD / "flight.asc").exists() and (m.BUILD / "pins.pcf").exists())


@unittest.skipUnless(READY, 'no built flight file: run firmware/boards/icebreaker/build.sh first')
class Flight(unittest.TestCase):
    """A few flips only. The full study takes minutes and is not part of the check."""
    @classmethod
    def setUpClass(cls):
        cls.design = m.Design(m.Chip(m.chip_file()))
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.program = m.compile_simulator(cls.folder.name)
        text, floating = cls.design.netlist()
        assert not floating
        cls.good = m.simulate(cls.program, text, 0)

    def flip(self, bit):
        return m.outcome(self.design, self.program, self.good, bit)

    def table_bits(self, cell):
        x, y, z = cell
        return [(x, y, b) for b in self.design.chip.lc[z]]

    def test_without_a_flip_the_packets_are_right(self):
        """Pulses at 0, 1, 2, 4 and 5 s and one heartbeat 18,012,000 ticks after the third pulse."""
        self.assertEqual([r.flags for r in self.good], [NO_INTERVAL, 0, 0, NO_PPS | NO_INTERVAL, 0, 0])
        self.assertEqual([r.interval for r in self.good], [0, SECOND, SECOND, 0, 2 * SECOND, SECOND])
        first = self.good[0].ticks
        self.assertEqual([r.ticks - first for r in self.good], [0, SECOND, 2 * SECOND, 2 * SECOND + 18_012_000, 4 * SECOND, 5 * SECOND])
        self.assertEqual([r.seq for r in self.good], list(range(6)))

    def test_every_bit_is_in_one_group(self):
        r = random.Random(3)
        tiles = sorted(self.design.tiles)
        known = {"none", "logic", "two outputs on one wire", "a setting without a description", "clock buffers", "pin and PLL settings",
                 "no description of this bit"}
        same = self.design.netlist()
        for _ in range(400):
            x, y = r.choice(tiles)
            rows = self.design.tiles[x, y][1]
            bit = x, y, (r.randrange(len(rows)), r.randrange(len(rows[0])))
            group = self.design.group(*bit)
            self.assertIn(group, known)
            if group == "none":  # and then the logic in front of the output is the same
                self.assertEqual(self.design.netlist(bit), same, bit)

    def test_a_flip_is_taken_back(self):
        before = self.design.netlist()
        self.design.netlist(self.table_bits(self.design.counters[5])[0])
        self.assertEqual(self.design.netlist(), before)

    def test_a_counter_bit_without_its_register(self):
        """Bit 9 of the 20 switches the register of a cell on (icebox.py). Without it this bit of the counter feeds itself and swings."""
        self.assertEqual(self.flip(self.table_bits(self.design.counters[3])[9]), "not known: the logic never settles")

    def test_some_random_flips(self):
        bits = [b for x, y, z in sorted(self.design.used) for b in self.table_bits((x, y, z)) if self.design.group(*b) == "logic"]
        seen = {self.flip(b) for b in random.Random(2).sample(bits, 24)}
        self.assertIn(m.KINDS[0], seen)
        self.assertGreater(len(seen), 2)

    def test_two_outputs_on_one_wire_is_never_harmless(self):
        x, y = next(iter(self.design.used))[:2]
        rows = self.design.tiles[x, y][1]
        clash = [b for b in ((x, y, (r, c)) for r in range(len(rows)) for c in range(len(rows[0]))) if self.design.group(*b) == "two outputs on one wire"]
        for b in clash[:5]:
            self.assertTrue(self.flip(b).startswith("not known"), b)


class Judge(unittest.TestCase):
    GOOD = [Record(0, n, 5000 + SECOND * n, SECOND) for n in range(5)]

    def changed(self, **new):
        return [Record(**{**vars(r), **{k: f(getattr(r, k)) for k, f in new.items()}}) for r in self.GOOD]

    def test_kinds_by_hand(self):
        j = lambda got: m.KINDS.index(m.judge(self.GOOD, got))
        self.assertEqual(j(self.GOOD), 0)
        self.assertEqual(j([]), 1)
        self.assertEqual(j(self.GOOD[:3]), 2)
        self.assertEqual(j(self.changed(seq=lambda s: s | 64)), 3)
        self.assertEqual(j(self.changed(interval=lambda i: i ^ 1 << 22)), 3)             # far from a whole second
        self.assertEqual(j(self.changed(interval=lambda i: i ^ 1 << 6)), 4)              # 64 ticks: 5 ppm, and the counts say otherwise
        slow = [Record(0, n, 5000 + (SECOND - 512) * n, SECOND - 512) for n in range(5)]  # count and interval agree
        self.assertEqual(j(slow), 5)

    def test_range(self):
        # Wilson, 10 of 100: 5.52% to 17.44%
        low, high = m.range95(10, 100)
        self.assertAlmostEqual(low, 0.0552, places=4)
        self.assertAlmostEqual(high, 0.1744, places=4)


if __name__ == "__main__":
    unittest.main()
