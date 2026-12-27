"""The program's number, and build.sh, which writes it into the program.   python -m unittest test_number"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from number import FILES, HERE, number

# Stands in for arduino-cli: it has the versions that it is told to have, and notes what it is asked to compile.
TOOL = """#!/bin/sh
case "$1 $2" in
"core list") echo "ID              Installed Latest Name"; [ -z "$CORE" ] || echo "SparkFun:apollo3 $CORE     2.2.1  SparkFun Apollo3 Boards" ;;
"lib list") [ -z "$SDFAT" ] || echo "SdFat           $SDFAT     2.3.0  user"; [ -z "$BME" ] || echo "SparkFun BME280 $BME    -      user" ;;
*) echo "$*" > asked ;;
esac
"""
VERSIONS = {"CORE": "2.2.1", "SDFAT": "2.1.2", "BME": "2.0.11"}


class Number(unittest.TestCase):
    def test_any_change_gives_another_number(self):
        with tempfile.TemporaryDirectory() as name:
            folder = pathlib.Path(name)
            (folder / "flight").mkdir()
            for f in FILES:
                shutil.copy(HERE / f, folder / f)
            seen = {number(False), number(True)}
            self.assertEqual({number(False, folder), number(True, folder)}, seen)
            for f in FILES:
                old = (folder / f).read_bytes()
                (folder / f).write_bytes(b"*" + old[1:])                         # one character, and the length stays
                seen.add(number(False, folder))
                (folder / f).write_bytes(old.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
                self.assertEqual(number(False, folder), number(False), f)
        self.assertEqual(len(seen), 2 + len(FILES))
        self.assertTrue(all(re.fullmatch("[0-9a-f]{8}", n) for n in seen), seen)

    def test_it_covers_what_is_built(self):
        copied = re.search(r"^cp (.*) build/flight/$", (HERE / "build.sh").read_text(encoding="utf-8"), re.M)[1]
        self.assertEqual(sorted(["build.sh", *copied.split()]), sorted(FILES))
        # With an #ifndef, a word for the compiler could build the other version under this number.
        self.assertNotIn("ifndef", (HERE / "flight" / "flight.ino").read_text(encoding="utf-8"))

    def test_the_command(self):
        for words, answer in ([], number(False)), (["--satellite"], number(True)), (["1"], ""), (["--satellite", "x"], ""):
            done = subprocess.run([sys.executable, "number.py", *words], cwd=HERE, capture_output=True, text=True)
            self.assertEqual((done.stdout.strip(), done.returncode), (answer, 0 if answer else 1), words)


@unittest.skipIf(os.name == "nt" or not shutil.which("python3"), "build.sh needs a Unix shell and python3")
class Build(unittest.TestCase):
    def build(self, *words, unix=True, **other):
        """(what build.sh said, the lines of the program that it changed, what it asked arduino-cli to compile)"""
        with tempfile.TemporaryDirectory() as name:
            folder = pathlib.Path(name)
            (folder / "flight").mkdir()
            for f in (*FILES, "number.py"):
                text = (HERE / f).read_bytes().replace(b"\r\n", b"\n")
                (folder / f).write_bytes(text if unix or f == "build.sh" else text.replace(b"\n", b"\r\n"))
            (folder / "arduino-cli").write_text(TOOL)
            (folder / "arduino-cli").chmod(0o755)
            said = subprocess.run(["sh", "build.sh", *words], cwd=folder, capture_output=True, text=True, env={
                **os.environ, **VERSIONS, **other, "PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"})
            asked, to = folder / "asked", folder / "build" / "flight"
            if not asked.exists():
                return said.stdout + said.stderr, None, None
            self.assertEqual(sorted(p.name for p in to.iterdir()), sorted(f.split("/")[-1] for f in FILES if f != "build.sh"))
            changed = []
            for f in FILES[1:]:
                old, new = ((p / f.split("/")[-1]).read_text().splitlines() for p in ((folder / f).parent, to))
                changed += [b for a, b in zip(old, new) if a != b]
                self.assertEqual(len(old), len(new), f)
            return said.stdout, changed, asked.read_text().split()

    def test_it_writes_the_number_and_the_version_into_the_program(self):
        for unix in (True, False):
            for words, satellite in ([], False), (["--satellite"], True), (["--satellite", "--verbose"], True):
                text, changed, asked = self.build(*words, unix=unix)
                self.assertEqual(changed, ["#define SATELLITE 1"] * satellite + [f'#define PROGRAM "{number(satellite)}"'])
                self.assertEqual(text, f"Program {number(satellite)}\n")
                self.assertEqual((asked[0], asked[asked.index("--fqbn") + 1], asked[-1], "--verbose" in asked),
                                 ("compile", "SparkFun:apollo3:sfe_artemis_atp", "build/flight", "--verbose" in words))

    def test_it_stops_at_another_version(self):
        for part, name in ("CORE", "SparkFun:apollo3 2.2.1"), ("SDFAT", "SdFat 2.1.2"), ("BME", "SparkFun BME280 2.0.11"):
            for other in ("2.2.10", "12.2.1", "2.1.20", "2.1.2-beta", "2.3.0", ""):
                self.assertEqual(self.build(**{part: other}), (f"needs {name}\n", None, None))


if __name__ == "__main__":
    unittest.main()
