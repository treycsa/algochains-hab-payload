"""The ground's side of the seal. firmware/supervisor/test_seal.py compares it with the payload's side and with published values."""
import contextlib
import hashlib
import io
import os
import pathlib
import random
import tempfile
import unittest
from unittest import mock

import beacon
import live
import logs
import packets
import score
import seal
import simulate_flight
from beacon import Beacon
from packets import crc16

rng = random.Random(5)
KEYS = [bytes(rng.randrange(256) for _ in range(seal.KEY)) for _ in range(20)]        # made here, so that no file holds a key


def any_beacon():
    """A beacon with any value that fits in each field."""
    def number(bits, signed=False):
        return rng.randrange(1 << bits) - (1 << bits - 1) * signed
    return Beacon(number(7), number(32), number(32), number(32, True), number(32, True), number(32, True), number(16, True),
                  number(16, True), number(32), number(16), number(4), number(32), number(32), number(4))


def flips(data):
    """The bytes with each single bit flipped in turn."""
    for i in range(8 * len(data)):
        yield data[: i // 8] + bytes([data[i // 8] ^ 1 << i % 8]) + data[i // 8 + 1 :]


class Pages(unittest.TestCase):
    def test_the_pages_take_a_beacon_with_a_seal(self):
        """The crew's pages and the scorer read every row of a log through logs.one_beacon(), as this does. A beacon with a seal
        is one beacon to them, and says what it says without one. They do not look at the seal, so one made with another key reads
        the same. Two beacons in one packet, a beacon that lacks a byte and one with a byte more are none, with a seal or
        without. Before, a beacon with a seal was none: a flight that seals would have shown nothing."""
        for _ in range(20):
            b = any_beacon()
            plain, sealed, other = beacon.encode(b), seal.close(KEYS[0], b), seal.close(KEYS[1], b)
            self.assertEqual([logs.one_beacon(data) for data in (plain, sealed, other)], [b, b, b])
            for data in (plain + sealed, sealed + plain, sealed + sealed, sealed[:-1], sealed + b"\0", plain[:-1], plain + b"\0",
                         plain + sealed[43:48], b""):
                self.assertIsNone(logs.one_beacon(data), data.hex())

    def test_a_flight_that_seals_scores_and_shows_as_the_same_flight_without_a_seal(self):
        """The made-up flight, written twice: as it is, and with a seal on every beacon, on the card, in the receive log and in the
        satellite messages. The scorer's report is the same, and so is all that the pages show at six moments from the ground to
        the landing. Before, the scorer and the pages found no beacon in the logs of a flight that seals."""
        def with_a_seal(x):
            return seal.close(KEYS[0], x) if isinstance(x, Beacon) else packets.encode(x)

        def flight(folder, pack):
            with mock.patch.object(simulate_flight, "data", pack):
                f = simulate_flight.Flight()
                files = f.save(folder)
                sizes = {len(bytes.fromhex(row.split(",")[-1])) for path in (files["radio"][0], files["inbox"])
                         for row in path.read_text().splitlines()[1:] if ",good," in row}
                out = [score.Score(score.Flight(**files), True).report()]
                for until in (-300, 600, 3003, 6100, 7400, simulate_flight.LAST + 600):
                    files = f.save(folder, until)
                    out.append(live.look(simulate_flight.T0 + until, radio=files["radio"][0], inbox=files["inbox"],
                                         record=files["record"], station=files["stations"][0]))
                return sizes, out

        with tempfile.TemporaryDirectory() as folder:                   # one folder for both, so that no name in a result differs
            (plain, without), (sealed, with_one) = flight(folder, simulate_flight.data), flight(folder, with_a_seal)
        self.assertEqual((plain, sealed), ({45}, {50}))
        self.assertEqual(with_one, without)
        self.assertIn("# Flight score: ", without[0])
        self.assertEqual([x["phase"] for x in without[1:]], ["ground", "rising", "rising", "falling", "falling", "landed"])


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


class Sealed(unittest.TestCase):
    """A beacon with its seal, as a radio packet, a satellite message or a part of a file: 50 bytes, version 02."""

    def test_what_is_closed_can_be_read(self):
        for key in KEYS:
            b = any_beacon()
            plain, raw = beacon.encode(b), seal.close(key, b)
            self.assertEqual((len(raw), raw[:2], raw[2], raw[3:43]), (50, plain[:2], 2, plain[3:43]))
            self.assertEqual((raw[43:48], raw[48:]), (seal.make(key, raw[:43]), crc16(raw[:48]).to_bytes(2, "big")))
            self.assertEqual((beacon.read(raw), beacon.one(raw), beacon.decode(raw)),
                             (([(b, raw, raw[43:48])], 0), (b, raw, raw[43:48]), ([b], 0)))
            self.assertEqual((beacon.read(plain), beacon.one(plain), beacon.decode(plain)),
                             (([(b, plain, None)], 0), (b, plain, None), ([b], 0)))
            others = plain, raw[:45], raw[:48], raw[:49], raw + bytes(1), plain + raw[43:48], raw[:43] + raw[45:] + raw[43:45]
            self.assertEqual((seal.proven(key, raw), [seal.proven(key, other) for other in others]), (True, [False] * 7))
        self.assertEqual((beacon.SIZE, beacon.SEAL, beacon.VERSION, beacon.SEALED, beacon.SIZES), (45, seal.SIZE, 1, 2, {1: 45, 2: 50}))

    def test_a_sealed_beacon_costs_one_satellite_credit(self):
        """One credit pays for 50 bytes of a satellite message (docs/PARTS_LIST.md), and a byte more costs a second credit for every
        message of the flight. So a sealed beacon has no room left: whoever adds a byte to it has to take one away."""
        self.assertLessEqual(max(beacon.SIZES.values()), 50)
        self.assertLessEqual(len(seal.close(KEYS[0], any_beacon())), 50)

    def test_a_flipped_bit_is_damage_and_a_new_checksum_makes_no_right_seal(self):
        """Each of the 400 bits in turn, in what the beacon says, in its seal and in its checksum. As it is, the beacon is not read
        at all: that is damage, and nobody is taken for a stranger. With the checksum worked out anew, which anybody can do, it is
        read and proves nothing. Neither does the key of another flight."""
        key, b = KEYS[1], any_beacon()
        raw, read = seal.close(key, b), 0
        for other in flips(raw):
            self.assertEqual(beacon.read(other)[0], [])
        for other in flips(raw[:48]):
            for _, data, _ in beacon.read(other + crc16(other).to_bytes(2, "big"))[0]:
                read += 1
                self.assertFalse(seal.proven(key, data))
        self.assertEqual(read, 360)             # all but the 24 bits that say that this is a beacon, and of which kind
        self.assertEqual((seal.proven(key, raw), seal.proven(KEYS[2], raw)), (True, False))
        self.assertEqual([seal.right(key, raw[:43], x) for x in (raw[43:48], raw[43:47], raw[43:49], b"", None)], [True] + [False] * 4)

    def test_both_kinds_in_one_file(self):
        """As on the card or in the receiver's file: rubbish first, then beacons with and without a seal. The file ends in the
        middle of a sealed one."""
        key, (a, b, c, d) = KEYS[5], [any_beacon() for _ in range(4)]
        stream = b"\x00\xa5\x7f" + beacon.encode(a) + seal.close(key, b) + beacon.encode(c) + seal.close(key, d)[:47]
        found, skipped = beacon.read(stream)
        self.assertEqual(([x for x, _, _ in found], [mark for _, _, mark in found], skipped),
                         ([a, b, c], [None, seal.close(key, b)[43:48], None], 3))
        self.assertEqual([seal.proven(key, data) for _, data, _ in found], [False, True, False])
        self.assertEqual(beacon.decode(stream), ([a, b, c], 3))

    def test_a_file_that_ends_in_the_middle_of_a_beacon(self):
        """Somebody is still writing it. Nothing of the unfinished beacon counts as skipped, whatever its kind and at every length."""
        key, b = KEYS[6], any_beacon()
        for whole in (beacon.encode(b), seal.close(key, b)):
            for cut in range(1, len(whole)):
                self.assertEqual(beacon.read(whole + whole[:cut]), (beacon.read(whole)[0], 0), cut)
                self.assertEqual((beacon.read(whole[:cut]), beacon.one(whole[:cut])), (([], 0), None), cut)
            # and what begins like a beacon inside the unfinished one does not move the place from where nothing is counted
            self.assertEqual(beacon.read(b"zz" + whole[:20] + b"\xa5" + whole[:3]), ([], 2))

    def test_rubbish_that_begins_like_a_beacon_hides_no_whole_one(self):
        """Bytes like the start of a beacon, and then a whole beacon ends the file. Where the rubbish begins, fewer bytes are left
        than a sealed beacon has: it could be one that somebody is still writing. The whole one after it shows that it is not."""
        key, b = KEYS[8], any_beacon()
        for whole in (beacon.encode(b), seal.close(key, b)):
            for rubbish in (b"\xa5\x5b\x02", b"\xa5\x5b\x02\x00", b"\xa5\x5b", b"\xa5", b"\xa5\x5b\x01", b"\xa5\x5b\x02" * 3,
                            seal.close(key, b)[:47], beacon.encode(b)[:44]):
                found, skipped = beacon.read(rubbish + whole)
                self.assertEqual(([x for x, _, _ in found], skipped), ([b], len(rubbish)), rubbish)

    def test_exactly_one(self):
        """What a radio packet or a satellite message has to be: one whole beacon and nothing else."""
        key, b = KEYS[7], any_beacon()
        plain, sealed, third = beacon.encode(b), seal.close(key, b), beacon.body(b, 3)

        def summed(data):
            return data + crc16(data).to_bytes(2, "big")

        for data, good in ((plain, True), (sealed, True), (sealed[:45], False), (sealed[:49], False), (plain + bytes(5), False),
                           (plain + plain, False), (sealed + sealed, False), (plain + sealed, False), (b"\0" + plain, False),
                           (sealed + b"\0", False), (plain[:44], False), (b"", False), (summed(third), False),
                           (summed(third + bytes(5)), False), (summed(sealed[:43]), False), (summed(plain[:43] + sealed[43:48]), False)):
            self.assertEqual(beacon.one(data) is not None, good, data.hex())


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

    def hidden(self, key, said):
        """No six digits of the key in a row, in small letters or capitals."""
        for i in range(2 * seal.KEY - 5):
            self.assertNotIn(key.hex()[i : i + 6], said.lower())

    def test_new_makes_a_key_once_and_never_shows_it(self):
        """The key is what the system's source of random bytes gives. The name of its file has to end in .key: git ignores such a file."""
        with tempfile.TemporaryDirectory() as folder:
            path, key = pathlib.Path(folder, "flight 1.key"), KEYS[3]
            with mock.patch("secrets.token_bytes", lambda n: key[:n]):
                code, said = self.run_it("new", str(path))
            raw = path.read_bytes()
            self.assertEqual((code, raw), (0, seal.line(key).encode()))
            self.assertIn(f"check digits {crc16(key):04x}", said)
            self.hidden(key, said)
            code, _ = self.run_it("new", str(path))                     # a second key for the same flight would not fit the payload's
            self.assertTrue(isinstance(code, str) and "there already" in code)
            self.assertEqual(path.read_bytes(), raw)
            code, said = self.run_it("check", str(path))
            self.assertEqual(code, 0)
            self.hidden(key, said)
            if os.name != "nt":
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)        # nobody else on this computer reads it
            made = [pathlib.Path(folder, name) for name in ("b.key", "C.KEY")]
            for room in ({"side_effect": OSError(28, "No space left on device")}, {"return_value": 10}):        # for nothing, for a part
                with mock.patch("os.write", **room):
                    code, _ = self.run_it("new", str(made[0]))
                self.assertIn("No space left on device", str(code))
                self.assertFalse(made[0].exists())                      # what is left would stand in the way of the next try
            self.assertEqual([self.run_it("new", str(p))[0] for p in made], [0, 0])
            self.assertEqual(len({raw, *(p.read_bytes() for p in made)}), 3)
            for name, why in (("key.txt", "has to end in .key"), ("key", "has to end in .key"), ("no/a.key", ""), ("", "")):
                code, said = self.run_it("new", str(pathlib.Path(folder, name)))
                self.assertTrue(isinstance(code, str) and why in code, (name, code))
            self.assertEqual(sorted(p.name for p in pathlib.Path(folder).iterdir()), ["C.KEY", "b.key", "flight 1.key"])

    def test_check_refuses_what_is_no_key(self):
        with tempfile.TemporaryDirectory() as folder:
            path, text = pathlib.Path(folder, "key.txt"), seal.line(KEYS[4])
            other = text[:-2] + ("0" if text[-2] != "0" else "1") + "\n"          # its last check digit is another one
            for raw, why in ((b"hello\n", "not a key file"), (text.replace(" ", "  ").encode(), "not a key file"),
                             (other.encode(), "do not fit"), (b"\xff\xfe" + text.encode("utf-16-le"), "")):
                path.write_bytes(raw)
                code, said = self.run_it("check", str(path))
                self.assertTrue(isinstance(code, str) and why in code, (raw, code))
                self.hidden(KEYS[4], said)                              # a damaged file is a key with one digit wrong
            code, said = self.run_it("check", str(pathlib.Path(folder, "none.txt")))
            self.assertTrue(isinstance(code, str))
        for args in ((), ("new",), ("make", "x"), ("check", "a", "b")):
            code, said = self.run_it(*args)
            self.assertTrue(isinstance(code, str) and "seal.py new FILE" in code, args)


if __name__ == "__main__":
    unittest.main()
