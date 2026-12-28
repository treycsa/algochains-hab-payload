"""score.py against the random flights of score_check.py. The long run is by hand: python score_check.py 1000"""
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
        verdicts = Counter()
        for seed in range(30):
            wrong, compared, right, _ = score_check.compare(seed, score)
            self.assertEqual(wrong, [], seed)
            self.assertGreaterEqual(len(compared), 4, seed)
            verdicts[right] += 1
        self.assertGreater(len(verdicts), 2)

    def test_finds_a_mistake(self):
        """Each of these makes score.py kinder. The flights were picked because they show it."""
        for seed, mark, old, new in ((3, "Greatest distance", "WEAKEST = -20", "WEAKEST = -23"),
                                     (14, "Received over the whole flight", "need(f.landing, NO_LANDING), 80)", "need(f.landing, NO_LANDING), 75)"),
                                     (8, "Seconds with a clock reading", "100 * n >= 90 * seconds", "100 * n >= 80 * seconds"),
                                     (76, "verdict", "if not self.intact:", "if False:")):
            with self.subTest(mark):
                self.assertEqual(score_check.compare(seed, score)[0], [])
                self.assertIn(mark, [what[0] for what in score_check.compare(seed, planted(old, new))[0]])


if __name__ == "__main__":
    unittest.main()
