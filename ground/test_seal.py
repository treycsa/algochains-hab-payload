"""The ground's side of the seal. firmware/supervisor/test_seal.py compares it with the payload's side and with published values."""
import contextlib
import hashlib
import io
import os
import pathlib
import random
import tempfile
import unittest

import seal
from packets import crc16

rng = random.Random(5)
KEYS = [bytes(rng.randrange(256) for _ in range(seal.KEY)) for _ in range(20)]        # made here, so that no file holds a key


def flips(data):
    """The bytes with each single bit flipped in turn."""
    for i in range(8 * len(data)):
        yield data[: i // 8] + bytes([data[i // 8] ^ 1 << i % 8]) + data[i // 8 + 1 :]


class Seal(unittest.TestCase):
    def test_it_is_the_start_of_an_hmac(self):
        """Worked out here from the two hashes of RFC 2104, without the library's own function for it."""
        for key in KEYS:
            data = bytes(rng.randrange(256) for _ in range(45))
            padded = key + bytes(64 - len(key))
            inner = hashlib.sha256(bytes(x ^ 0x36 for x in padded) + data).digest()
            whole = hashlib.sha256(bytes(x ^ 0x5C for x in padded) + inner).digest()
            self.assertEqual(seal.make(key, data), whole[:5])
        self.assertEqual((seal.SIZE, seal.KEY), (5, 16))

    def test_one_changed_bit_anywhere_breaks_it(self):
        """In the beacon, in the seal or in the key: 360, 40 and 128 bits, each in turn."""
        key, data = KEYS[0], bytes(rng.randrange(256) for _ in range(45))
        good = seal.make(key, data)
        self.assertTrue(seal.right(key, data, good))
        self.assertTrue(seal.right(key, data, bytearray(good)))
        for other in flips(data):
            self.assertFalse(seal.right(key, other, good))
        for other in flips(good):
            self.assertFalse(seal.right(key, data, other))
        for other in flips(key):
            self.assertFalse(seal.right(other, data, good))
        self.assertFalse(seal.right(key, data, good[:4]))
        self.assertFalse(seal.right(key, data, good + b"\0"))
        self.assertFalse(seal.right(key, data, b""))

    def test_a_key_has_16_bytes(self):
        for size in (0, 15, 17, 32):
            for use in (lambda key: seal.make(key, b"x"), lambda key: seal.right(key, b"x", bytes(5)), seal.line):
                with self.assertRaises(ValueError):
                    use(bytes(size))


class KeyFile(unittest.TestCase):
    def test_what_is_written_can_be_read(self):
        for key in KEYS:
            text = seal.line(key)
            self.assertEqual((len(text), text[-1], text[32]), (38, "\n", " "))
            for form in (text, text[:-1], text[:-1] + "\r\n", text.upper(), text + "\n\r\n"):
                self.assertEqual(seal.read(form), key)

    def test_a_damaged_file_is_refused(self):
        """Each character in turn made into another hex digit, into a letter that is none, or left out. And more or less than a key."""
        text = seal.line(KEYS[1])[:-1]
        for i in range(len(text)):
            for other in ("0" if text[i] != "0" else "1", "g", ""):
                with self.assertRaises(ValueError, msg=(i, other)):
                    seal.read(text[:i] + other + text[i + 1 :])
        for other in ("", "\n", text + " ", " " + text, text + "0", text + "\n" + text, text + "\nx", text.replace(" ", "  "),
                      text.replace(" ", "\t"), "\ufeff" + text, text[:32], text[:32] + " ", text[33:]):
            with self.assertRaises(ValueError, msg=other):
                seal.read(other)

    def test_one_flipped_bit_in_a_key_or_its_check_is_always_seen(self):
        """That is why the check is a CRC and not the start of a hash: for 16 bytes it misses no single bit, whatever the key."""
        for key in KEYS:
            check = crc16(key)
            self.assertTrue(all(crc16(other) != check for other in flips(key)))

    def test_keys_in_other_text(self):
        """As check.py looks for them. A run of hex digits that is longer is not a key, nor is one whose check does not fit."""
        a, b = seal.line(KEYS[2])[:-1], seal.line(KEYS[3])[:-1]
        text = f"the key: {a}\nand\t{b.upper()}."
        self.assertEqual(seal.found(text), [(9, KEYS[2]), (text.index("\t") + 1, KEYS[3])])
        wrong = a[:-1] + ("0" if a[-1] != "0" else "1")
        for other in ("", "f" + a, a + "0", wrong, a.replace(" ", "\n"), "0123456789abcdef" * 4, "f6e1c1f2 " * 9):
            self.assertEqual(seal.found(other), [], other)


class Command(unittest.TestCase):
    def run_it(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                seal.main(list(args))
                code = 0
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue() + (code if isinstance(code, str) else "")

    def test_new_makes_a_key_once_and_never_shows_it(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder, "key.txt")
            code, said = self.run_it("new", str(path))
            raw = path.read_bytes()
            key = seal.read(raw.decode("ascii"))
            self.assertEqual((code, len(raw), raw[-1:]), (0, 38, b"\n"))
            self.assertIn(f"check digits {crc16(key):04x}", said)
            self.assertNotIn(key.hex()[:8], said)
            code, _ = self.run_it("new", str(path))                     # a second key for the same flight would not fit the payload's
            self.assertTrue(isinstance(code, str) and "there already" in code)
            self.assertEqual(path.read_bytes(), raw)
            code, said = self.run_it("check", str(path))
            self.assertEqual(code, 0)
            self.assertNotIn(key.hex()[:8], said)
            if os.name != "nt":
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)        # nobody else on this computer reads it
            other = pathlib.Path(folder, "other.txt")
            self.run_it("new", str(other))
            self.assertNotEqual(other.read_bytes(), raw)

    def test_check_refuses_what_is_no_key(self):
        with tempfile.TemporaryDirectory() as folder:
            path, text = pathlib.Path(folder, "key.txt"), seal.line(KEYS[4])
            other = text[:-2] + ("0" if text[-2] != "0" else "1") + "\n"          # its last check digit is another one
            for raw, why in ((b"hello\n", "not a key file"), (text.replace(" ", "  ").encode(), "not a key file"),
                             (other.encode(), "do not fit"), (b"\xff\xfe" + text.encode("utf-16-le"), "")):
                path.write_bytes(raw)
                code, said = self.run_it("check", str(path))
                self.assertTrue(isinstance(code, str) and why in code, (raw, code))
            code, said = self.run_it("check", str(pathlib.Path(folder, "none.txt")))
            self.assertTrue(isinstance(code, str))
        for args in ((), ("new",), ("make", "x"), ("check", "a", "b")):
            code, said = self.run_it(*args)
            self.assertTrue(isinstance(code, str) and "seal.py new FILE" in code, args)


if __name__ == "__main__":
    unittest.main()
