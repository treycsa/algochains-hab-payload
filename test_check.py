"""python -m unittest test_check"""
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "ground"))
import seal
from beacon import FIX, Beacon, encode

for name in [n for n in os.environ if n.startswith("GIT_")]:  # a git hook sets them, and then the tests would change the real repo
    del os.environ[name]
HEAD = "import atexit, os, subprocess, sys, time, unittest\nclass T(unittest.TestCase):\n    def test_one(self): pass\n"
GOOD = HEAD + "    def test_two(self): self.assertEqual(1, 1)\n"
BOARD = "firmware/boards/icebreaker/build.sh"
FALLBACK = "firmware/boards/upduino/build.sh"
PROOFS = "firmware/timestamp/formal/prove.py"


class Check(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name, "a repo")
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "ground").mkdir()
        shutil.copy(HERE / "check.py", self.root)
        for name in ("beacon.py", "packets.py", "seal.py"):
            shutil.copy(HERE / "ground" / name, self.root / "ground")

    def write(self, files):
        for name, content in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content if isinstance(content, bytes) else content.encode())

    def check(self, files, *options, **env):
        self.write(files)
        p = subprocess.run([sys.executable, "check.py", *options], cwd=self.root, capture_output=True, timeout=120, env={**os.environ, **env}, input=b"typed\n")
        self.assertEqual(p.stderr.decode(), "")
        return p.returncode, "\n".join(p.stdout.decode("utf-8").splitlines()) + "\n"

    def git(self, *command, address="x@example.com", **env):
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=x", "-c", f"user.email={address}", "-c", "commit.gpgsign=false", *command],
                       check=True, env={**os.environ, **env})

    def tools(self, scripts={}, remove=None):
        """A folder with only git and sh in it, and the made-up tools: what a computer without the real ones would find."""
        folder = self.root.parent / "tools"
        folder.mkdir(exist_ok=True)
        for name in ("git", "sh", "dirname", "mkdir", "cat"):
            if not (folder / name).exists():
                os.symlink(shutil.which(name), folder / name)
        for name, script in scripts.items():
            path = folder / name
            path.write_text("#!/bin/sh\n" + script)
            path.chmod(0o755)
        if remove:
            (folder / remove).unlink()
        return str(folder)

    def test_passes_and_counts(self):
        code, out = self.check({"a/test_good.py": GOOD, "b c/test_also.py": GOOD, "b c/test_script.py": "print('PASS: 7 of 7')\n"})
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"passed +\d+ s  a/test_good.py: 2 tests")
        self.assertRegex(out, r"passed +\d+ s  b c/test_also.py: 2 tests")
        self.assertRegex(out, r"passed +\d+ s  b c/test_script.py: PASS: 7 of 7")
        self.assertIn("3 passed, 0 failed", out)
        self.assertRegex(self.check({"a/test_good.py": HEAD}, "a")[1], r"a/test_good.py: 1 test\n")

    def test_every_way_to_fail(self):
        for why, source, said in [
            ("a wrong result", GOOD + "    def test_bad(self): self.assertEqual(1, 2)\n", "1 != 2"),
            ("crash at import", "import unittest\nraise RuntimeError('broken')\n", "broken"),
            ("a package that nobody expects", "import unittest\nimport nunpy\n", "nunpy"),
            ("one test that needs a package we do know", GOOD + "    def test_x(self): raise ModuleNotFoundError(\"No module named 'numpy'\")\n", "FAILED"),
            ("no test in it", "import unittest\n", "no test ran"),
            ("ends early", HEAD + "    def test_x(self): os._exit(0)\n", "no result"),
            ("kills itself", HEAD + "    def test_x(self): os.abort()\n", "exit code"),
            ("fails but says all is well", GOOD + "    def test_bad(self): self.fail()\natexit.register(os._exit, 0)\n", "FAILED"),
            ("passes, then dies", GOOD + "atexit.register(os._exit, 3)\n", "exit code 3"),
            ("a script that says so", "print('FAILED: 3 of 7')\n", "FAILED: 3 of 7"),
            ("a script that says nothing", "x = 1\n", "no result"),
            ("a script that stops", "print('PASS')\nraise SystemExit(1)\n", "exit code 1"),
            ("a script that fails before its last line", "print('FAILED: case 3')\nprint('PASS: 6 of 7')\n", "FAILED: case 3"),
            ("a script that fails after it passed", "print('PASS: 3')\nprint('FAILED: 1')\n", "FAILED: 1"),
            ("a script that counts both", "print('PASSED 3, FAILED 4')\n", "FAILED 4"),
            ("a script with a rate", "print('PASS rate: 0 of 7')\n", "0 of 7"),
            ("the result of another run in it", "import unittest\nprint('Ran 1 test in 0.1s\\n\\nOK\\nand then')\nraise SystemExit(0)\n", "no result"),
            ("strange output", "import sys\nsys.stdout.buffer.write(b'\\xff\\xfe FAILED \\x00\\n')\n", "FAILED"),
        ]:
            with self.subTest(why):
                code, out = self.check({"test_it.py": source, "z/test_good.py": GOOD})
                self.assertEqual(code, 1, out)
                self.assertRegex(out, r"failed +\d+ s  test_it.py")
                self.assertIn(said, out)
                self.assertIn("1 passed, 1 failed", out)
        self.assertEqual(self.check({"test_it.py": "print('PASS')\nassert False\n"}, PYTHONOPTIMIZE="1")[0], 1)
        self.assertEqual(self.check({"test_it.py": "import os\nprint('FAILED' if 'GIT_EDITOR' in os.environ else 'PASS')\n"}, GIT_EDITOR="x")[0], 0)
        self.assertEqual(self.check({"test_it.py": "import sys\nprint('FAILED' if sys.stdin.read() else 'PASS')\n"})[0], 0)  # and no test can wait for our keyboard

    def test_a_known_fault_is_named(self):
        code, out = self.check({"test_it.py": GOOD + "    @unittest.expectedFailure\n    def test_x(self): self.fail()\n"})
        self.assertEqual(code, 0, out)
        self.assertIn("test_it.py: 3 tests, 1 of them known to fail", out)

    def test_every_way_to_write_a_file(self):
        latin = "import unittest\n# caf\xe9\n".encode("latin-1") + GOOD.encode()
        code, out = self.check({"test_latin.py": b"# coding: latin-1\n" + latin, "test_mark.py": b"\xef\xbb\xbf" + GOOD.encode(), "test_two_3.py": "import unittest\nraise RuntimeError\n"})
        self.assertRegex(out, r"passed .*test_latin.py: 2 tests")
        self.assertRegex(out, r"passed .*test_mark.py: 2 tests")
        self.assertRegex(out, r"failed .*test_two_3.py")

    def test_tracked_files_are_run_and_looked_at(self):
        self.write({"test_it.py": "import unittest\nraise RuntimeError\n", "notes.txt": "/ho" + "me/someone"})
        self.git("add", "test_it.py", "notes.txt")
        code, out = self.check({})
        self.assertRegex(out, r"failed .*test_it.py")
        self.assertIn("notes.txt:1: a home folder", out)
        (self.root / "notes.txt").unlink()  # git still lists it
        self.assertEqual(self.check({"test_it.py": GOOD})[0], 0)

    def test_no_test_at_all_is_not_a_pass(self):
        code, out = self.check({"notes.txt": "x"})
        self.assertEqual(code, 1)
        self.assertIn("no test found", out)

    @unittest.skipIf(os.name == "nt", "on Windows a child that outlives its parent is not stopped")
    def test_a_child_left_behind_is_stopped(self):
        left = self.root / "left"
        child = f"import time; time.sleep(2); open({str(left)!r}, 'w')"
        self.check({"test_child.py": GOOD + f"subprocess.Popen([sys.executable, '-c', {child!r}])\n"})
        time.sleep(3)
        self.assertFalse(left.exists())

    def test_a_hang_is_stopped_with_everything_it_started(self):
        left = self.root / "left"
        child = f"import time; time.sleep(4); open({str(left)!r}, 'w')"
        code, out = self.check({"test_hang.py": HEAD + f"    def test_x(self):\n        subprocess.run([sys.executable, '-c', {child!r}])\n"}, "--limit", "2")
        self.assertEqual(code, 1, out)
        self.assertIn("stopped after 2 s", out)
        time.sleep(4)
        self.assertFalse(left.exists())

    def test_a_child_left_behind_does_not_keep_us_waiting(self):
        start = time.monotonic()
        code, out = self.check({"test_child.py": GOOD + "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(8)'])\n"})
        self.assertEqual(code, 0, out)
        self.assertLess(time.monotonic() - start, 7)

    def test_what_cannot_run_here_is_named_and_strict_counts_it(self):
        numpy = "import unittest\nraise ModuleNotFoundError(\"No module named 'numpy'\")\n"
        some = GOOD + "    @unittest.skip('needs a board')\n    def test_three(self): pass\n"
        every = "import unittest\n" "@unittest.skip('needs a radio')\nclass T(unittest.TestCase):\n    def test_one(self): pass\n"
        for source, said in [(numpy, "skipped .*: no numpy"), (every, "skipped .*: needs a radio"), (some, "partly .*: 2 tests, 1 skipped: needs a board")]:
            with self.subTest(said):
                code, out = self.check({"test_it.py": source})
                self.assertEqual(code, 0, out)
                self.assertRegex(out, said)
                self.assertEqual(self.check({}, "--strict")[0], 1)

    @unittest.skipIf(os.name == "nt", "needs a computer with sh and links")
    def test_missing_tools(self):
        wants_cc = GOOD + "CC = '%s'\n" % "".join("cc")  # joined here, so that this file does not seem to need one
        code, out = self.check({"test_c.py": wants_cc, PROOFS: "print('PASS')\n", BOARD: "exit 1\n"}, PATH=self.tools())
        self.assertEqual(code, 0, out)
        for line in (r"skipped .* test_c.py: no cc", rf"skipped .* {PROOFS}: no yosys", rf"skipped .* {BOARD}: no yosys"):
            self.assertRegex(out, line)
        self.assertEqual(self.check({}, "--strict", PATH=self.tools())[0], 1)
        code, out = self.check({}, PATH=self.tools({"yosys": "exit 0", "cc": "exit 0"}))
        self.assertRegex(out, rf"passed .* {PROOFS}: PASS")
        self.assertRegex(out, r"passed .* test_c.py: 2 tests")
        rig, asks = GOOD + "    def test_x(self):\n        import rig\n", GOOD + "import shutil\nCC = shutil.which('cc')\n"
        code, out = self.check({"test_c.py": rig, "test_asks.py": asks}, PATH=self.tools(remove="cc"))
        self.assertRegex(out, r"skipped .* test_c.py: no cc")
        self.assertRegex(out, r"passed .* test_asks.py: 2 tests")

    @unittest.skipUnless(os.name != "nt" and shutil.which("cc"), "no C compiler here")
    def test_each_address_is_checked(self):
        """The C code adds up 500 numbers, or one that is no longer its own. Nobody notices that without the checker."""
        adds = "int f(const int *p, int n) { int s = 0; for (int i = 0; i < n; i++) s += p[i]; return s; }"
        text = ("import ctypes, os, subprocess, tempfile, unittest\nclass T(unittest.TestCase):\n    def test_it(self):\n"
                "        with tempfile.TemporaryDirectory() as d:\n"
                f"            open(d + '/x.c', 'w').write({adds!r})\n"
                f"            subprocess.run([{''.join('cc')!r}, '-shared', '-fPIC', 'x.c', '-o', 'x.so'], check=True, cwd=d)\n"
                "            ctypes.CDLL(d + '/x.so').f((ctypes.c_int * 500)(), %d)\n")
        files = {"test_good.py": text % 500, "test_bad.py": text % 501, "test_python.py": GOOD, "test_check.py": text % 501, BOARD: "exit 1\n"}
        code, out = self.check(files, "test_good.py", "test_bad.py")
        self.assertEqual(code, 0, out)
        code, out = self.check({}, "--strict", "--addresses")
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"passed .* test_good.py: 1 test\n")
        self.assertRegex(out, r"failed .* test_bad.py(?s:.*)heap-buffer-overflow")
        self.assertIn("1 passed, 1 failed.", out)                                 # nothing that is not C, no FPGA file, not itself

    @unittest.skipIf(os.name == "nt", "needs a computer with sh and links")
    def test_an_address_checker_that_does_not_work(self):
        """It is tried first. Without it the tests would pass as always, and look as if somebody had watched them."""
        files = {"test_c.py": GOOD + "CC = '%s'\n" % "".join("cc")}
        for script in "exit 0", "exit 1", "echo /bin/sh":
            code, out = self.check(files, "--addresses", PATH=self.tools({"cc": script}))
            self.assertRegex(out, r"skipped .* test_c.py: the address checker does not work here")
            self.assertEqual((code, self.check({}, "--addresses", "--strict", PATH=self.tools())[0]), (0, 1))
        if real := shutil.which("cc"):
            drop = 'for a do shift; [ "$a" = -fsanitize=address ] || set -- "$@" "$a"; done\nexec %s "$@"\n' % shlex.quote(real)
            code, out = self.check(files, "--addresses", PATH=self.tools({"cc": drop}))
            self.assertRegex(out, r"skipped .* test_c.py: the address checker does not work here")
            self.assertEqual((code, self.check({}, "--addresses", "--strict", PATH=self.tools())[0]), (0, 1))

    @unittest.skipIf(os.name == "nt", "needs a computer with sh and links")
    def test_flight_file(self):
        others = "yosys-abc", "icetime", "icepack", "iceunpack", "icebox_vlog"
        path = self.tools({"yosys": "echo Yosys 9.9", "nextpnr-ice40": "echo Version 8.8 >&2", **dict.fromkeys(others, "exit 0")})
        build = "mkdir -p build\nprintf abc > build/flight.bin\nprintf abc > build/old\necho \"Max frequency for clock 'c': 40.15 MHz (PASS at 12.00 MHz)\"\necho \"Max frequency for clock 'c': 38.02 MHz (PASS at 12.00 MHz)\"\n"
        code, out = self.check({BOARD: build}, PATH=path)
        self.assertEqual(code, 0, out)
        self.assertIn("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", out)  # SHA-256 of abc
        self.assertRegex(out, r"passed .*38\.02 MHz")
        for text in ("Yosys 9.9", "Version 8.8"):
            self.assertIn(text, out)
        speed, file = "echo 'Max frequency: 38.02 MHz'\n", "mkdir -p build\nprintf abc > build/flight.bin\n"
        self.assertEqual(self.check({BOARD: speed + file}, "firmware", PATH=path)[0], 0)
        for broken in (build + "echo 'clock constraint: FAILED'\n", "echo stopped\nexit 1\n", "echo nothing built\n", speed, file.replace("abc", "x"), speed + "cat build/old > build/flight.bin\ntrue\n"):
            code, out = self.check({BOARD: broken}, PATH=path)
            self.assertEqual(code, 1, out)
            self.assertRegex(out, rf"failed .* {BOARD}")
            self.assertNotIn("ba7816bf", out)  # never the hash of an older file
            self.check({BOARD: build}, PATH=path)
        code, out = self.check({FALLBACK: "exit 1\n"}, PATH=path)
        self.assertEqual(code, 1, out)
        self.assertRegex(out, rf"failed .* {FALLBACK}")
        self.assertRegex(self.check({FALLBACK: build}, PATH=path)[1], rf"passed .* {FALLBACK}")
        (self.root.parent / "tools" / "icebox_vlog").unlink()
        self.assertRegex(self.check({}, PATH=path)[1], rf"skipped .* {BOARD}: no icebox_vlog")

    def test_new_files_count_ignored_ones_do_not(self):
        bad = "import unittest\nraise RuntimeError\n"
        code, out = self.check({".gitignore": "work/\n", "work/test_old.py": bad, "work/notes.txt": "/ho" + "me/someone/x", "new/test_new.py": GOOD})
        self.assertEqual(code, 0, out)
        self.assertNotIn("work/", out)
        self.assertIn("new/test_new.py", out)

    def test_a_key_file_cannot_be_added_to_this_repo(self):
        """With this repo's own .gitignore, wherever it lies: ground/seal.py makes no key file with another ending. Under another name
        this program finds it."""
        rules, key = (HERE / ".gitignore").read_text(encoding="utf-8"), seal.line(bytes(range(16)))
        code, out = self.check({".gitignore": rules, "flight1.key": key, "ground/logs/FLIGHT1.KEY": key})
        self.assertIn("none found", out)
        code, out = self.check({"ground/flight1.txt": key})
        self.assertEqual(code, 1, out)
        self.assertIn("ground/flight1.txt", out)
        self.assertIn("the key of a seal", out)

    def test_chosen_folder_only(self):
        code, out = self.check({"a/test_a.py": GOOD, "ab/test_b.py": "import unittest\nraise RuntimeError\n"}, "a")
        self.assertEqual(code, 0, out)
        self.assertIn("1 passed", out)
        p = subprocess.run([sys.executable, "check.py", "a", "nowhere"], cwd=self.root, capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stderr.strip()), (1, "no test in nowhere"))  # a mistyped name must not look like a pass
        p = subprocess.run([sys.executable, "../check.py", "test_a.py"], cwd=self.root / "a", capture_output=True, text=True)
        self.assertIn("a/test_a.py: 2 tests\n1 passed", p.stdout)

    def test_private_things_are_found_and_never_shown(self):
        # Each is put together here, so that this file does not hold it.
        north = "44.4444"  # made up
        west = "111.1111"
        us = encode(Beacon(FIX, 1, 1800000000, int(44.44e7), int(-111.11e7), 0))
        shut = seal.close(bytes(range(16)), Beacon(FIX, 1, 1800000000, int(44.44e7), int(-111.11e7), 0))  # the same beacon with a seal
        word = "a1B2" * 10
        for kind, private in [
            ("a home folder", "C:\\Us" + "ers\\someone\\x"), ("a home folder", "c:" + "/users/someone"), ("a home folder", "/Us" + "ers/someone/x"),
            ("a home folder", "see /ho" + "me/someone"), ("a home folder", "/c/us" + "ers/someone"), ("a home folder", "/mnt/c/Us" + "ers/someone"), ("a home folder", "\\Us" + "ers\\someone"),
            ("a home folder", "C--Us" + "ers-someone"), ("a home folder", "file:///c%3A/Us" + "ers/someone"), ("a home folder", "-I/ho" + "me/someone/include"),
            ("a network address", "host 10.1" + ".2.3"), ("a network address", "ssh box" + ".tail1234.ts" + ".net"), ("a network address", "printer" + ".local"),
            ("a network address", "a1:b2:" + "c3:d4:e5:f6"), ("a network address", "fd00:1:2:" + "3:4:5:6:7"),
            ("a network address", "fe80:" + ":1a2b"), ("a network address", "A1-B2-" + "C3-D4-E5-F6"),
            ("a phone number", "(555) 010" + "-9999"), ("a phone number", "+1 555 " + "010 9999"), ("a phone number", "(555)" + "010-9999"), ("a phone number", "+1555" + "0109999"),
            ("an e-mail address", "some.one" + "@mail.org"), ("an e-mail address", "SOME.ONE" + "@MAIL.ORG"),
            ("a key", "-----BEGIN OPENSSH " + "PRIVATE KEY-----"), ("a key", "gh" + "p_" + "a1B2" * 9), ("a key", "AK" + "IA" + "ABCD1234" * 2),
            ("a key", "https://hooks.slack" + ".com/services/T0/B0/x"), ("a key", "token = '" + "0f" * 20 + "'"),
            ("a key", "TELEGRAM_TO" + f'KEN="{word}"'), ("a key", "MY_API_K" + f"EY = '{word}'"), ("a key", "MAIL_PASS" + f"WORD={word}"), ("a key", "export MAP_K" + f"EY={word}"),
            ("a key", "github_" + "pat_" + word), ("a key", "sk" + "-" + word), ("a key", "xox" + "b-" + word), ("a key", "AI" + "za" + word), ("a key", "hf" + "_" + word),
            ("a key", "ey" + f"J{word}.ey" + "J" + word), ("a key", "https://discord" + ".com/api/webhooks/1"), ("a key", "1234567890" + ":AA" + "a1B2_-" * 6),
            ("a key", "tskey" + "-auth-" + word), ("a key", "xapp" + "-1-" + word), ("a key", "glpat" + "-" + word), ("a key", "npm" + "_" + word), ("a key", "pypi" + "-" + word),
            ("a key", "AS" + "IA" + "ABCD1234" * 2), ("a key", "rk_li" + "ve_" + word),
            ("a modem number", "30023" + "4" + "010123456"),
            ("the key of a seal", seal.line(bytes(range(16)))[:-1]), ("the key of a seal", "KEY " + seal.line(bytes(range(16, 32))).upper()[:-1] + "."),
            ("a position", f"{north},-{west}"), ("a position", f'{{"lon": -{west}, "lat": {north}}}'), ("a position", f"{north} N, {west} W"),
            *(("a position", f"{a}, -{b}") for a, b in (("19.9999", "155.5555"), ("64.4444", "149.9999"), ("47.1111", "67.7777"), ("25.5555", "80.4444"))),  # the corners
            ("a position", f"N{north} W{west}"), ("a position", f"{north}, \u2212{west}"), ("a position", f"iridium_latitude={north}&iridium_longitude=-{west}"),
            ("a position", f"lat_e7=444_444_000, lon_e7=-{1_111_111_000:_}"), ("a position", repr(Beacon(FIX, 1, 1800000000, int(44.44e7), int(-111.11e7), 0))),
            ("a position", "https://maps.app" + ".goo.gl/x"), ("a position", "https://maps.apple" + ".com/x"), ("a position", "GPS" + "Latitude: 4"),
            ("a position", f"{north}000,-{west}000".replace(".", "")), ("a position", "44°26" + "'40\" N"), ("a position", f"+{north}-{west}/"),
            ("a position", "GNGGA,1,4426.6640" + ",N,11106.6660,W,1"), ("a position", "https://www.google" + ".com/maps/@1"), ("a position", "good," + us.hex()), ("a position", b"\x00\x01" + us),
            ("a position", "good," + shut.hex()), ("a position", b"\x00\x01" + shut),
            ("a position", b"\xff\xd8Exif\x00\x00MM" + b"\x88\x25" + b"\x00\x04\x00\x00\x00\x01"),
            ("a position", b"\xff\xd8Exif\x00\x00II" + b"\x25\x88" + b"\x04\x00\x01\x00\x00\x00"),
        ]:
            with self.subTest(kind=kind, private=private):
                raw = private if isinstance(private, bytes) else private.encode()
                code, out = self.check({"test_it.py": GOOD, "notes.txt": b"one\ntwo\n" + raw + b"\nlast"})
                self.assertEqual(code, 1, out)
                self.assertIn(f"notes.txt:3: {kind}", out)
                self.assertNotIn(raw.decode("utf-8", "replace"), out)
        for text, line in [(f'one\n"latitude": {north},\n  "longitude": -{west}\n', 2), ("0.125 W\n" * 40 + f"{north}, -{west}\n", 41)]:
            self.assertIn(f"notes.txt:{line}: a position", self.check({"test_it.py": GOOD, "notes.txt": text})[1])
            self.assertIn(f"notes.txt:{line}: a position", self.check({"test_it.py": GOOD, "notes.txt": text.encode("utf-16")})[1])  # PowerShell writes it with >
        source = (self.root / "check.py").read_text(encoding="utf-8")
        self.assertIn("ALLOWED = {", source)
        code, out = self.check({"check.py": source.replace("ALLOWED = {", "ALLOWED = {('notes.txt', 'a position'): 'made up', ", 1)})
        self.assertEqual(code, 0, out)

    @unittest.skipIf(os.name == "nt", "needs a computer with sh and links")
    def test_a_link_shows_where_it_leads(self):
        os.symlink("/ho" + "me/someone/x", self.root / "link")
        self.assertIn("link:1: a home folder", self.check({"test_it.py": GOOD})[1])

    def test_what_a_later_commit_removed_is_public_too(self):
        self.write({"test_it.py": GOOD, "notes.txt": "sk" + "-" + "a1B2" * 10})
        self.git("add", "notes.txt", "test_it.py")
        self.git("commit", "-q", "-m", "one")
        self.write({"notes.txt": "nothing"})
        self.git("commit", "-q", "-a", "-m", "two")
        code, out = self.check({})
        self.assertEqual(code, 1)
        self.assertRegex(out, r"private  notes.txt in \w{7}:1: a key")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")  # too late, it is public now
        self.assertEqual(self.check({})[0], 0)

    def test_what_a_test_leaves_behind_is_looked_at(self):
        code, out = self.check({"test_it.py": GOOD + "open('left.txt', 'w').write('/ho' + 'me/someone')\n"})
        self.assertEqual(code, 1, out)
        self.assertIn("left.txt:1: a home folder", out)

    def test_what_a_new_commit_says_is_looked_at(self):
        for address, message, kinds in [("x@example.com", "ok", []), ("some.one" + "@mail.org", "ok", ["an e-mail address"] * 2),
                                        ("x@example.com", "ok\n\nsee /ho" + "me/someone", ["a home folder"])]:
            self.git("commit", "-q", "--allow-empty", "-m", message, address=address)
            code, out = self.check({"test_it.py": GOOD})
            self.assertEqual((code, re.findall(r"private  commit \w+:\d+: (.*)", out)), (1 if kinds else 0, kinds), out)
            self.git("update-ref", "refs/remotes/origin/main", "HEAD")  # it is public now, too late to change
        self.assertEqual(self.check({})[0], 0)
        self.git("commit", "-q", "--allow-empty", "-m", "ok", GIT_COMMITTER_EMAIL="some.one" + "@mail.org")
        self.assertRegex(self.check({})[1], r"commit \w+:3: an e-mail address")

    def test_harmless_things_are_not_flagged(self):
        near_zero = encode(Beacon(FIX, 1, 1800000000, 1234567, -2345678, 0)).hex()
        no_fix = encode(Beacon(0, 1, 1800000000, int(44.44e7), int(-111.11e7), 0)).hex()
        no_key = seal.line(bytes(range(16)))[:-2] + "0"  # the form of a seal's key with a wrong check digit
        self.assertNotEqual(no_key + "\n", seal.line(bytes(range(16))))
        code, out = self.check({"test_it.py": GOOD, "notes.txt": "\n".join([
            "http://127.0.0.1:8877/data", "noreply@anthropic.com", "x@example.com", "0.123, -0.456", "version 2.2.1", "section 4.1.1.7", near_zero, no_fix, "https://a.org/home/page", "KEY=$KEY", "secret('MAIL_PASSWORD')",
            "1+x@users.noreply.github.com", "2026-12-27 12:34:56", "100 200 300 400", "0026.6640,N,00006.6660,W",
            "20.125 C and 101.325 kPa", "gps.localtime()", "f6e1c1f2 " * 9, "12:34:56", "C:/temp/x", "b45d4794c5828ee305d8450d1c86fac694f93e0130c562c0ad964e74eacefd69", no_key])})
        self.assertEqual(code, 0, out)

    def test_needs_a_clone(self):
        shutil.rmtree(self.root / ".git", ignore_errors=True)
        p = subprocess.run([sys.executable, "check.py"], cwd=self.root, capture_output=True, text=True, env={**os.environ, "GIT_CEILING_DIRECTORIES": str(self.root.parent)})
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("git", p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main()
