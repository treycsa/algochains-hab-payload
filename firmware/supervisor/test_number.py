"""The program's number.   python -m unittest test_number"""
import pathlib
import re
import shutil
import tempfile
import unittest

from number import FILES, HERE, number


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
        self.assertEqual(sorted(copied.split()), sorted(FILES))


if __name__ == "__main__":
    unittest.main()
