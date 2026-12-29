"""Tests of fault_mix.py: does it see what it should see? Three short checks need no compiler.   python test_fault_mix.py"""
import contextlib
import io
import json
import os
import pathlib
import shutil
import tempfile
import unittest
from unittest import mock

import fault_mix as mix

MISSING = next((tool for tool in ("cc", "c++") if not shutil.which(tool)), None)
FINE = {"beacon": 10, "position": 10, "pulses": 0, "restarts": 0, "false": 0, "wrong": [], "unfed": 481}


def killed(library, todo, done):
    """In place of mix.work: seed 1 kills its worker, the others end well."""
    for seed in iter(todo.recv, None):
        if seed == 1:
            os._exit(3)
        done.send({"seed": seed, "together": FINE, "more": {}})


class TestJudge(unittest.TestCase):
    def test_finds_only_what_neither_explains(self):
        a, b = {**FINE, "position": 600}, {**FINE, "pulses": 300, "restarts": 1}
        self.assertEqual(mix.judge(a, b, {**FINE, "position": 650, "pulses": 320, "restarts": 1}), {})
        self.assertEqual(mix.judge(a, b, {**FINE, "position": 3000}), {"position": (600, 10, 3000)})
        self.assertEqual(mix.judge(a, b, {**FINE, "restarts": 9}), {"restarts": (0, 1, 9)})

    def test_a_false_field_counts_at_once(self):
        lie = {**FINE, "false": 1, "wrong": ["outside"]}
        self.assertEqual(mix.judge(FINE, FINE, lie), {"false": ([], [], ["outside"])})
        self.assertEqual(mix.judge(lie, FINE, lie), {})


class TestRows(unittest.TestCase):
    def test_a_damaged_log_keeps_the_good_rows(self):
        # A power cut, a binary tail, and JSON that is not a trial row: the farm still reports.
        with tempfile.TemporaryDirectory() as out:
            out = pathlib.Path(out)
            (out / "rows-0.jsonl").write_bytes(
                b'{"seed": 1, "more": {}, "together": {"unfed": 10}, "faults": [["card-slow", 100.0]]}\n'
                b'{"seed": 2, "tog\n'
                b'null\n'
                b'[1, 2]\n'
                b'{"seed": 3, "together": {}, "more": null}\n'
                b'{"note": "not a row"}\n'
                b'{"seed": 4, "together": {"unfed": 20}, "more": {"false": [[], [], ["outside"]]},'
                b' "faults": [["restart-every-minute", 200.0]]}\n'
                b'{"seed": 5, "more": {}}\xc3'
            )
            self.assertEqual([r["seed"] for r in mix.rows([out])], [1, 3, 4])
            with contextlib.redirect_stdout(io.StringIO()) as printed:
                mix.report([out])
            text = printed.getvalue()
            self.assertIn("3 seeds", text)
            self.assertIn("20 ms", text)
            self.assertIn("false: 1 seeds, such as [4]", text)
            self.assertIn("restart-every-minute (1)", text)

    def test_an_empty_log_prints_zero(self):
        with tempfile.TemporaryDirectory() as out:
            out = pathlib.Path(out)
            (out / "rows-0.jsonl").write_bytes(b"")
            with contextlib.redirect_stdout(io.StringIO()) as printed:
                mix.report([out])
            self.assertIn("0 seeds, 0 flights", printed.getvalue())


@unittest.skipUnless(hasattr(os, "fork"), "the planted worker needs fork")
class TestCampaign(unittest.TestCase):
    def test_a_death_is_kept_and_the_rest_goes_on(self):
        import multiprocessing
        with tempfile.TemporaryDirectory() as out, mock.patch.object(mix, "work", killed), \
                mock.patch.object(mix, "multiprocessing", multiprocessing.get_context("fork")):
            out = pathlib.Path(out)
            (out / "rows-0.jsonl").write_text('{"seed": 0, "more": {}}\n{"seed": 2, "tog\n')     # the second was cut short
            self.assertEqual(mix.campaign(out, 1, 2, 0, 4, None), "done")
            rows = list(mix.rows([out]))
            self.assertEqual(sorted(r["seed"] for r in rows), [0, 1, 2, 3])
            self.assertEqual([r for r in rows if "died" in r], [{"seed": 1, "died": "exit 3"}])


@unittest.skipIf(MISSING, f"no {MISSING}")
class TestFlights(unittest.TestCase):
    def test_a_seed_flies_the_same_again(self):
        self.assertEqual(json.dumps(mix.trial(3)), json.dumps(mix.trial(3)))


if __name__ == "__main__":
    unittest.main()
