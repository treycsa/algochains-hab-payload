"""Test the seal's C code against published values, Python's own hashes and ground/seal.py.   python test_seal.py [cc|clang|gcc]

The published values are NIST's examples for SHA-256 and those of RFC 4231 for HMAC-SHA-256. All of this runs on a computer: it
shows nothing about the logger board, and not how long a seal takes there.
"""
import collections
import ctypes as C
import hashlib
import hmac
import pathlib
import random
import subprocess
import sys
import tempfile
import unittest

here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1] / "ground"))
import beacon  # noqa: E402
import seal  # noqa: E402
from beacon import Beacon  # noqa: E402
from packets import crc16  # noqa: E402

CC = sys.argv.pop() if sys.argv[-1] in ("cc", "clang", "gcc") else "cc"
folder = tempfile.TemporaryDirectory()
lib_path = pathlib.Path(folder.name, "seal.so")
subprocess.run([CC, "-std=c99", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined", "-fsanitize-trap=undefined", "-shared", "-fPIC",
                str(here / "seal.c"), str(here / "beacon.c"), "-o", str(lib_path)], check=True)
lib = C.CDLL(str(lib_path))
rng = random.Random(11)


class Key(C.Structure):
    _fields_ = [("key", C.c_uint8 * 16), ("crc", C.c_uint16), ("there", C.c_uint8)]


def some(n):
    return bytes(rng.randrange(256) for _ in range(n))


def any_beacon():
    """A beacon with any value that fits in each field."""
    def number(bits, signed=False):
        return rng.randrange(1 << bits) - (1 << bits - 1) * signed
    return Beacon(number(7), number(32), number(32), number(32, True), number(32, True), number(32, True), number(16, True),
                  number(16, True), number(32), number(16), number(4), number(32), number(32), number(4))


def closed(k, raw):
    """What seal_beacon() makes of a beacon in a buffer of 50 bytes: (the bytes to send, the buffer afterwards)."""
    buffer = C.create_string_buffer(raw + b"\xee" * (50 - len(raw)), 50)
    return lib.seal_beacon(C.byref(k), buffer), buffer.raw


def sha256(data):
    out = C.create_string_buffer(32)
    lib.seal_sha256(data, C.c_uint32(len(data)), out)
    return out.raw


def mac(key, data):
    out = C.create_string_buffer(32)
    lib.seal_hmac(key, C.c_uint32(len(key)), data, C.c_uint32(len(data)), out)
    return out.raw


def load(raw, k=None):
    """(whether the C code takes these bytes for a whole key file, the key as it then holds it)."""
    k = Key() if k is None else k
    return bool(lib.seal_load(C.byref(k), raw, C.c_uint32(len(raw)))), k


def sealed(k, data):
    """The seal as the C code makes it, or None if it makes none. Then it must not have written anything."""
    out = C.create_string_buffer(b"\xee" * 5, 5)
    if lib.seal_make(C.byref(k), data, C.c_uint32(len(data)), out):
        return out.raw
    assert out.raw == b"\xee" * 5
    return None


class Hashes(unittest.TestCase):
    def test_published_values_of_sha256(self):
        """NIST's examples, and the value for no bytes at all, which is Python's own."""
        for data, value in ((b"abc", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"),
                            (b"", "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
                            (b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq",
                             "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"),
                            (b"a" * 1_000_000, "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0")):
            self.assertEqual(sha256(data).hex(), value)
            self.assertEqual(hashlib.sha256(data).hexdigest(), value)       # so a value that is typed wrong here shows as that

    def test_published_values_of_hmac(self):
        """RFC 4231, test cases 1 to 4, 6 and 7. Case 5 is a value that was cut short, and adds nothing here."""
        long = (b"This is a test using a larger than block-size key and a larger than block-size data. The key needs to be hashed "
                b"before being used by the HMAC algorithm.")
        for key, data, value in (
                (b"\x0b" * 20, b"Hi There", "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7"),
                (b"Jefe", b"what do ya want for nothing?", "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843"),
                (b"\xaa" * 20, b"\xdd" * 50, "773ea91e36800e46854db8ebd09181a72959098b3ef8c122d9635514ced565fe"),
                (bytes(range(1, 26)), b"\xcd" * 50, "82558a389a443c0ea4cc819899f2083a85f0faa3e578f8077a2e3ff46729665b"),
                (b"\xaa" * 131, b"Test Using Larger Than Block-Size Key - Hash Key First",
                 "60e431591ee0b67f0d8a26aacbf5b77f8e0bc6213728c5140546040f0ee37f54"),
                (b"\xaa" * 131, long, "9b09ffa71b942fcb27635fbcd5b0e944bfdc63644f0713938a7f51535c3a35e2")):
            self.assertEqual(mac(key, data).hex(), value)
            self.assertEqual(hmac.new(key, data, hashlib.sha256).hexdigest(), value)

    def test_every_length(self):
        """The hash fills its last block differently from 56 bytes on, and a key longer than 64 bytes is hashed first."""
        for n in range(300):
            data, key = some(n), some(1 + n % 150)
            self.assertEqual(sha256(data), hashlib.sha256(data).digest(), n)
            self.assertEqual(mac(key, data), hmac.new(key, data, hashlib.sha256).digest(), n)


class Seal(unittest.TestCase):
    def test_the_same_seal_as_the_ground(self):
        for size in (45, 45, 45, 45, 0, 1, 50, 64, 340) * 40:
            key, data = some(16), some(size)
            took, k = load(seal.line(key).encode())
            self.assertEqual((took, bytes(k.key), k.crc, k.there), (True, key, crc16(key), 1))
            self.assertEqual(sealed(k, data), seal.make(key, data))
            self.assertTrue(seal.right(key, data, sealed(k, data)))

    def test_without_a_key_there_is_no_seal(self):
        """And none either if a flipped bit says that there is a key: the CRC of 16 zero bytes is not zero."""
        k = Key()
        self.assertIsNone(sealed(k, some(45)))
        k.there = 1
        self.assertIsNone(sealed(k, some(45)))
        self.assertNotEqual(crc16(bytes(16)), 0)

    def test_one_flipped_bit_in_the_stored_key_makes_no_wrong_seal(self):
        """Each bit of the 20 bytes in turn. A flip in the key or in its CRC ends the sealing: the beacon then goes out unsealed,
        which the ground marks, and not with a wrong seal, which the ground would take for a stranger's. A flip in the unused
        bits changes nothing."""
        self.assertEqual((C.sizeof(Key), Key.crc.offset, Key.there.offset), (20, 16, 18))
        for _ in range(5):
            key, data = some(16), some(45)
            k, good, kinds = load(seal.line(key).encode())[1], seal.make(key, data), collections.Counter()
            for bit in range(160):
                raw = bytearray(bytes(k))
                raw[bit // 8] ^= 1 << bit % 8
                got = sealed(Key.from_buffer_copy(bytes(raw)), data)
                self.assertIn(got, (None, good), bit)
                self.assertEqual(got is None, bit < 145, bit)           # the key, its CRC, and the lowest bit of `there`
                kinds[got] += 1
            self.assertEqual(kinds, {None: 145, good: 15})


class Beacons(unittest.TestCase):
    def test_a_sealed_beacon_as_the_ground_makes_it(self):
        """The 45 bytes of version 01 become the 50 of seal.close(): version 02, the seal after what the beacon says, the checksum
        of both. Done once more, the same 50 come out."""
        for _ in range(300):
            key, b = some(16), any_beacon()
            k = load(seal.line(key).encode())[1]
            n, out = closed(k, beacon.encode(b))
            self.assertEqual((n, out), (50, seal.close(key, b)))
            self.assertEqual(beacon.read(out), ([(b, out, out[43:48])], 0))
            self.assertTrue(seal.proven(key, out))
            self.assertEqual(closed(k, out), (50, out))

    def test_without_a_key_the_beacon_goes_out_as_it_was(self):
        """45 bytes, version 01, and not a byte after them is touched. Also with a key or a CRC in which one bit has flipped: each
        of their 144 bits in turn."""
        raw = beacon.encode(any_beacon())
        good = bytes(load(seal.line(some(16)).encode())[1])
        self.assertEqual(closed(Key.from_buffer_copy(good), raw)[0], 50)
        flipped = [good[: bit // 8] + bytes([good[bit // 8] ^ 1 << bit % 8]) + good[bit // 8 + 1 :] for bit in range(144)]
        for stored in [bytes(20), *flipped]:
            self.assertEqual(closed(Key.from_buffer_copy(stored), raw), (45, raw + b"\xee" * 5))

    def test_a_bit_that_flips_before_the_seal_stays_damage(self):
        """Each of the 360 bits of a finished beacon in turn. It goes out as it is, and the ground does not read it. Before, it got
        a new checksum and a right seal: 320 of them read as beacons of ours that say what nobody measured."""
        raw, k = beacon.encode(any_beacon()), load(seal.line(some(16)).encode())[1]
        for bit in range(360):
            other = raw[: bit // 8] + bytes([raw[bit // 8] ^ 1 << bit % 8]) + raw[bit // 8 + 1 :]
            self.assertEqual(closed(k, other), (45, other + b"\xee" * 5), bit)
            self.assertEqual(beacon.read(other)[0], [], bit)
        for version in (0, 3, 255):                                     # with a right checksum, but no beacon that the ground knows
            other = raw[:2] + bytes([version]) + raw[3:43]
            other += crc16(other).to_bytes(2, "big")
            self.assertEqual(closed(k, other), (45, other + b"\xee" * 5), version)


class KeyFile(unittest.TestCase):
    def same(self, raw):
        """Both sides take these bytes for a key file, with the same key, or both refuse them. Returns whether they took them."""
        took, k = load(raw)
        try:
            key = seal.read(raw.decode("latin-1"))
        except ValueError:
            key = None
        self.assertEqual(took, key is not None, raw)
        self.assertEqual(bytes(k), bytes(20) if key is None else key + crc16(key).to_bytes(2, sys.byteorder) + b"\x01\x00", raw)
        return took

    def test_whole_files(self):
        for _ in range(50):
            text = seal.line(some(16)).encode()
            for form in (text, text[:-1], text[:-1] + b"\r\n", text.upper(), text + b"\n\r\n\n"):
                self.assertTrue(self.same(form), form)

    def test_damaged_files(self):
        """Each character in turn made into another, or left out. A file that is cut short, and one with something before or after."""
        text = seal.line(some(16)).encode()[:-1]
        took = 0
        for i in range(len(text)):
            for other in (b"0", b"1", b"a", b"F", b"g", b"G", b" ", b"\n", b"\r", b"\t", b"\0", b"\xff", b"", b"00"):
                took += self.same(text[:i] + other + text[i + 1 :])
        self.assertLessEqual(took, 4 * len(text))                       # only where the other character was the same one
        for other in [text[:n] for n in range(len(text))] + [b" " + text, text + b" ", text + b"0", text + b"\n" + text, text + b"\nx",
                                                             text + b"\0", b"\xef\xbb\xbf" + text, text.replace(b" ", b"  ")]:
            self.assertFalse(self.same(other), other)
        text = seal.line(b"\x05" + some(15)).encode()                 # g is the letter after f: it must not pass for the digit 0
        self.assertEqual((self.same(text), self.same(b"g" + text[1:]), self.same(b"G" + text[1:])), (True, False, False))

    def test_any_bytes(self):
        """3,000 key files, each with up to three random edits: a character changed, left out or put in. Both sides say the same
        about each. They take those that nothing has changed, about a third, and refuse the others."""
        took = 0
        for _ in range(3000):
            raw = seal.line(some(16)).encode()
            for _ in range(rng.randrange(4)):
                at, other = rng.randrange(len(raw) + 1), bytes([rng.choice(b"0123456789abcdefABCDEF  \n\r\tg\0\xff")])
                raw = raw[:at] + other * rng.randrange(2) + raw[at + rng.randrange(2) :]
            took += self.same(raw)
        self.assertTrue(750 < took < 1500, took)

    def test_a_refused_file_leaves_no_key_behind(self):
        key = some(16)
        took, k = load(seal.line(key).encode())
        self.assertTrue(took and bytes(k.key) == key)
        took, k = load(b"not a key", k)
        self.assertEqual((took, bytes(k)), (False, bytes(20)))


if __name__ == "__main__":
    unittest.main()
