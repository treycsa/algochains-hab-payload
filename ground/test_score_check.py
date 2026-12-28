"""score.py against the random flights of score_check.py. The long run is by hand: python score_check.py 1000"""
import tempfile
import types
import unittest
from collections import Counter
from pathlib import Path

import score
import score_check


def planted(old, new):
    """score.py with one mistake in it."""
    text = Path(score.__file__).read_text(encoding="utf-8")
    assert text.count(old) == 1, old
    module = types.ModuleType("score_with_a_mistake")
    module.__file__ = score.__file__
    score_check.sys.modules[module.__name__] = module
    exec(compile(text.replace(old, new), "score.py", "exec"), module.__dict__)
    return module


class Check(unittest.TestCase):
    def test_same_answers(self):
        verdicts, stuck = Counter(), []
        for seed in range(30):
            wrong, compared, right, made = score_check.compare(seed, score)
            self.assertEqual(wrong, [], seed)
            self.assertGreaterEqual(len(compared), 4, seed)
            verdicts[right] += 1
            stuck += [seed] * (made.trouble == "a bit sticks in the FPGA")
        self.assertGreater(len(verdicts), 2)
        self.assertEqual(stuck, [3, 6, 11, 16, 17, 25, 26])

    def test_a_bit_that_sticks(self):
        """Early in flight 11, on the lowest bit in flight 17, late in flight 3. The late one costs too few seconds to miss the mark:
        the rule is not too hard. The share of the seconds is compared as well. Met or missed alone would not show a rule that
        drops one record of a pair that disagrees and keeps the other."""
        name = "Seconds with a clock reading"
        for seed, met in ((3, True), (11, False), (17, False)):
            made = score_check.Made(seed)
            self.assertEqual((made.trouble, made.answers()[name][0]), ("a bit sticks in the FPGA", met), seed)
            with tempfile.TemporaryDirectory() as folder:
                result = score.Score(score.Flight(**made.save(folder)))
            line = next(x for part in result.lines.values() for x in part if x.name == name)
            right = 100 * sum(0 < p <= made.trip.landing for p in made.pulses) / made.trip.landing
            self.assertAlmostEqual(float(line.value.rstrip("%")), right, delta=0.5, msg=seed)

    def test_finds_a_mistake(self):
        """Each of these makes score.py kinder. The flights were picked because they show it."""
        for seed, mark, old, new in ((3, "Greatest distance", "WEAKEST = -20", "WEAKEST = -23"),
                                     (14, "Received over the whole flight", "need(f.landing, NO_LANDING), 80)", "need(f.landing, NO_LANDING), 75)"),
                                     (8, "Seconds with a clock reading", "100 * n >= 90 * seconds", "100 * n >= 80 * seconds"),
                                     # A bit sticks in the FPGA after two thirds of flight 17. Without the comparison of count and
                                     # interval, score.py takes a quarter of the flight's wrong intervals for clock readings.
                                     (17, "Seconds with a clock reading", "if i not in doubt and ppm(r) is not None:",
                                      "if ppm(r) is not None:"),
                                     (76, "verdict", "if not self.intact:", "if False:")):
            with self.subTest(mark):
                self.assertEqual(score_check.compare(seed, score)[0], [])
                self.assertIn(mark, [what[0] for what in score_check.compare(seed, planted(old, new))[0]])


if __name__ == "__main__":
    unittest.main()
