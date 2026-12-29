"""The seal on a beacon: the first five bytes of HMAC-SHA-256 over all that the beacon says (its first 43 bytes), with a key of 16
random bytes that is made for one flight. It says who made a beacon and hides nothing: everybody can still read one. Five bytes are
few for a seal, and enough here: a stranger has to guess one of a million million, and every guess is a beacon on the air.
firmware/supervisor/seal.c makes the same seal on the payload, and firmware/supervisor/test_seal.py compares the two. A beacon with
its seal is 50 bytes, and beacon.py has the layout. Standard library only.

    python seal.py new FILE      make the key of a flight and write its file. A file that is there already is left alone. On a Mac or
                                 on Linux only its owner can read it. On Windows it is as open as the folder that it lies in
    python seal.py check FILE    is this a whole key file? It prints the four check digits, never the key

A key file is one line: 32 hex digits, a space, and 4 hex digits, which are the CRC of the 16 bytes as a beacon has it. The payload
refuses a file that is damaged, and then sends its beacons without a seal. One copy goes to the payload, one stays on the ground. A
key lives for one flight, and is made after the last rehearsal: beacons that a rehearsal sent with it would pass as ours in the
flight. It is never put into this repository, shown on film or sent in a message: whoever has it can make beacons that pass as ours.
The name of its file ends in .key, because .gitignore keeps such files out. Under another name check.py finds a key by the form above.
The seal of the flight record (flight_record.py) is something else: a checksum, which is meant to be filmed.

The ground programs that are given the key (--key FILE) go by the seal: logs.by_seal() has the rule, and what it leaves open. The
receiver and the inbox keep every beacon as it came, and judge none. The payload reads the key from the file SEAL.KEY on its card:
python seal.py new SEAL.KEY there, or copy the file. A seal does not stop jamming or false GPS signals, a copy of a real beacon
carries a real seal, and the key is on the card of a payload that somebody finds."""
import errno
import hashlib
import hmac
import os
import re
import secrets
import sys

import beacon
from packets import crc16

SIZE, KEY = 5, 16
FORM = re.compile(r"(?<![0-9a-fA-F])([0-9a-fA-F]{32}) ([0-9a-fA-F]{4})(?![0-9a-fA-F])")       # a key, in a file of its own or in any text


def make(key, data):
    """The seal of these bytes."""
    if len(key) != KEY:
        raise ValueError(f"a key has {KEY} bytes, not {len(key)}")
    return hmac.new(key, data, hashlib.sha256).digest()[:SIZE]


def right(key, data, seal):
    """Is this the seal of these bytes? None, which is what beacon.read() gives for a beacon without one, is not. How long the answer
    takes does not show how much of a wrong seal is right."""
    return seal is not None and hmac.compare_digest(make(key, data), seal)


def close(key, b):
    """The 50 bytes of this beacon with its seal: what it says, the seal of that, and the checksum of both. seal_beacon() in seal.c
    makes the same from the 45 bytes of the beacon without a seal."""
    raw = beacon.body(b, beacon.SEALED)
    raw += make(key, raw)
    return raw + crc16(raw).to_bytes(2, "big")


def proven(key, raw):
    """Did somebody with this key make this beacon? These are the bytes of one whole beacon as beacon.read() gives them: its checksum
    is not looked at again here. A beacon without a seal proves nothing: between what it says and its checksum there is no byte."""
    said = beacon.BODY.size
    return right(key, raw[:said], raw[said:-2])


def line(key):
    """The text of a key file."""
    if len(key) != KEY:
        raise ValueError(f"a key has {KEY} bytes, not {len(key)}")
    return f"{key.hex()} {crc16(key):04x}\n"


def found(text):
    """(place, key) of every whole key in a text: it has the form of a key file, and its CRC is right."""
    return [(m.start(), bytes.fromhex(m[1])) for m in FORM.finditer(text) if crc16(bytes.fromhex(m[1])) == int(m[2], 16)]


def read(text):
    """The key in the text of a key file. ValueError if it is anything but one whole key and the end of its line, as seal_load() in
    seal.c has it."""
    m = FORM.fullmatch(text.rstrip("\r\n"))
    if not m:
        raise ValueError("not a key file: it is 32 hex digits, a space and 4 hex digits")
    if crc16(bytes.fromhex(m[1])) != int(m[2], 16):
        raise ValueError("a damaged key file: its check digits do not fit")
    return bytes.fromhex(m[1])


def load(path):
    """The key in the key file at this path. It ends the program with plain words if there is no whole key: a program that was told
    to go by the seals must not go on without them."""
    try:
        with open(path, encoding="ascii", newline="") as f:
            return read(f.read())
    except (OSError, ValueError) as error:
        sys.exit(f"{path}: {error}")


def main(args):
    if len(args) != 2 or args[0] not in ("new", "check"):
        sys.exit("python seal.py new FILE     or     python seal.py check FILE")
    command, path = args
    if command == "new":
        if not path.lower().endswith(".key"):
            sys.exit(f"{path}: the name has to end in .key. .gitignore keeps such files out of this repository, which is public.")
        text = line(secrets.token_bytes(KEY)).encode("ascii")
        try:
            handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)      # for its owner alone. Windows does not do that
        except FileExistsError:
            sys.exit(f"{path} is there already. A key is made once for a flight: move the old file away first.")
        except OSError as error:
            sys.exit(f"{path}: {error.strerror}")
        try:
            try:
                if os.write(handle, text) != len(text):         # the disk had room for a part of it
                    raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
            finally:
                os.close(handle)
        except OSError as error:                                # a full disk: a file without a key would stand in the way of the next try
            os.remove(path)
            sys.exit(f"{path}: {error.strerror}")
    key = load(path)
    print(f"{path}: a whole key, check digits {crc16(key):04x}. Keep it out of this repository, off film and out of every message.")


if __name__ == "__main__":
    main(sys.argv[1:])
