import shutil
import unittest

import upset as m
from packets import Record

SECOND = 12_000_000


@unittest.skipUnless(shutil.which("iverilog"), "no iverilog")
class Flips(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = m.study(m.moments(4, seed=7))  # two moments while a packet is sent, two between packets
        cls.idle = [r for r in cls.rows if r[0] >= m.PULSE + m.PACKET]

    def test_every_register_bit_was_flipped(self):
        self.assertEqual(len(self.rows), 4 * 360)
        self.assertEqual(len({r[1:3] for r in self.rows}), 360)

    def test_the_packets_go_on_after_every_flip(self):
        """As the proof says. The last two pulses of the run always have a packet."""
        for at, name, k, _, got in self.rows:
            self.assertGreaterEqual(len([r for r in got if not r.flags & m.NO_PPS]), 5, (at, name, k))
            self.assertEqual(got[-1].interval, SECOND, (at, name, k))

    def test_a_wrong_interval_lasts_for_one_packet(self):
        for at, name, k, faults, _ in self.rows:
            self.assertLessEqual(len([f for f in faults if f[0] == "interval"]), 1, (at, name, k))

    def test_a_flip_in_the_counter_stays(self):
        faults = next(r[3] for r in self.idle if r[1:3] == ("ticks", 20))
        self.assertGreaterEqual(len([f for f in faults if f[0] == "count" and abs(f[2]) == 1 << 20]), 3)

    def test_between_packets_only_two_registers_give_a_reading_that_is_believed(self):
        """500 ppm of a second are 6,000 ticks, so bits 0 to 12. Bit 31 is 178.96 s, close enough to 179."""
        bits = {r[1:3] for r in self.idle if m.believed(r[3])}
        low = {(n, k) for n in ("ticks", "last_pps") for k in range(13)}
        self.assertLessEqual(low, bits)
        self.assertLessEqual(bits - low, {("ticks", 31), ("last_pps", 31)})

    def test_the_two_checks_leave_only_tiny_errors(self):
        left = [e for r in self.rows if not m.disagrees(r[4]) and not m.jumps(r[3]) for e in m.believed(r[3])]
        self.assertTrue(left)
        self.assertLess(max(map(abs, left)), 0.7)  # 8 ticks


class Judge(unittest.TestCase):
    GOOD = [Record(0, n, 5000 + SECOND * n, SECOND) for n in range(8)]

    def test_what_is_right_has_no_faults(self):
        self.assertEqual(m.judge(self.GOOD, self.GOOD), [])
        self.assertFalse(m.disagrees(self.GOOD))

    def test_error_by_hand(self):
        got = list(self.GOOD)
        got[4] = Record(0, 4, got[4].ticks, SECOND + 1024)
        (kind, nth, ticks, error), = m.judge(self.GOOD, got)
        self.assertEqual((kind, nth, ticks), ("interval", 2, 1024))
        self.assertAlmostEqual(error, 1024 / SECOND * 1e6, places=6)
        self.assertTrue(m.disagrees(got))

    def test_far_off_is_not_believed_but_179_seconds_are(self):
        for bit, believed in ((12, True), (13, False), (30, False), (31, True)):
            got = list(self.GOOD)
            got[4] = Record(0, 4, got[4].ticks, SECOND + (1 << bit))
            self.assertEqual(bool(m.believed(m.judge(self.GOOD, got))), believed, bit)

    def test_lost_and_extra(self):
        got = self.GOOD[:4] + [Record(3, 4, 40_010_300, 0)] + self.GOOD[5:]
        self.assertEqual({f[0] for f in m.judge(self.GOOD, got)}, {"extra heartbeat", "lost"})

    def test_a_good_reading_after_a_heartbeat_is_not_doubted(self):
        """Two pulses 2 s apart with a heartbeat after 1.501 s. The interval runs from pulse to pulse, not from the heartbeat."""
        beat = Record(m.NO_PPS | m.NO_INTERVAL, 1, 5000 + 18_012_000, 0)
        good = [Record(0, 0, 5000, SECOND), beat, Record(0, 2, 5000 + 2 * SECOND, 2 * SECOND), Record(0, 3, 5000 + 3 * SECOND, SECOND)]
        self.assertFalse(m.disagrees(good))
        wrong = good[:3] + [Record(0, 3, 5000 + 3 * SECOND, SECOND + 16)]  # the check still works once pulses are back
        self.assertTrue(m.disagrees(wrong))

    def test_rates_by_hand(self):
        # 360 x 1.26e-14 x 14,400 x 3.7 = 2.417e-7; 832,720 bits: 5.590e-4
        r = m.rates()
        self.assertAlmostEqual(r["registers"] * 1e7, 2.417, places=2)
        self.assertAlmostEqual(r["configuration"] * 1e4, 5.590, places=2)


if __name__ == "__main__":
    unittest.main()
