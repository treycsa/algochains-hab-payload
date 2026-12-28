"""The radio beacon: what the supervisor sends down every 10 s. Standard library only.

45 bytes, big endian. Fields without their valid bit are sent as zero.
  0-1   A5 5B      2  version 01      3  valid bits
  4-7   beacon counter                8-11 GPS time, unix seconds
  12-15 latitude, 1e-7 deg (signed)   16-19 longitude, 1e-7 deg (signed)
  20-23 altitude, cm (signed)         24-25 outside temperature, 0.01 C (signed)
  26-27 board temperature, 0.01 C     28-31 pressure, Pa
  32-33 battery, mV                   34    low 4 bits: flags of the newest FPGA record
                                            high 4 bits: FPGA resets since the logger started, 15 = 15 or more
  35-38 its sequence                  39-42 its interval, ticks
  43-44 CRC-16/CCITT-FALSE over bytes 0-42
A beacon with a seal has version 02 and 50 bytes. Bytes 0-42 say the same, and then come
  43-47 the seal over bytes 0-42 (seal.py)
  48-49 CRC-16/CCITT-FALSE over bytes 0-47
The checksum shows damage, to everybody: a bit that flips anywhere, in the seal too, gives a beacon that is not read. The seal shows
who made the beacon, to those who have the key of the flight. firmware/supervisor/beacon.c is the sending side, and seal.c puts the
seal on.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

from packets import crc16

SYNC, SIZE, VERSION = b"\xa5\x5b", 45, 1
SEALED, SEAL = 2, 5                                 # the version of a beacon with a seal, and the bytes of that seal
SIZES = {VERSION: SIZE, SEALED: SIZE + SEAL}        # {version: the bytes of a whole beacon}
# CARD: the logger's memory card is taking data. The others say which fields are fresh.
FIX, OUTSIDE, BOARD, PRESSURE, BATTERY, FPGA, CARD = (1 << i for i in range(7))
BODY = struct.Struct(">2sBBIIiiihhIHBII")           # bytes 0-42: what a beacon says


@dataclass(frozen=True)
class Beacon:
    valid: int = 0
    counter: int = 0
    time: int = 0
    lat_e7: int = 0
    lon_e7: int = 0
    alt_cm: int = 0
    outside_cc: int = 0
    board_cc: int = 0
    pressure_pa: int = 0
    battery_mv: int = 0
    fpga_flags: int = 0
    fpga_seq: int = 0
    fpga_interval: int = 0
    fpga_resets: int = 0


def body(b: Beacon, version: int = VERSION) -> bytes:
    """Bytes 0 to 42: all that the beacon says."""
    *fields, resets = (getattr(b, f) for f in Beacon.__dataclass_fields__)
    fields[-3] = min(resets, 15) << 4 | fields[-3] & 15
    return BODY.pack(SYNC, version, *fields)


def encode(b: Beacon) -> bytes:
    """The 45 bytes of a beacon without a seal. seal.close() gives the 50 of one with a seal."""
    said = body(b)
    return said + struct.pack(">H", crc16(said))


def read(stream: bytes) -> tuple[list[tuple[Beacon, bytes, bytes | None]], int]:
    """([(beacon, its bytes, its seal or None)], the number of bytes skipped to find them). A beacon counts if the checksum at its
    end is right: 45 bytes, or 50 with a seal. Whether that seal is right, only the key can tell: seal.proven(key, its bytes).
    The stream may end in the beginning of a beacon that somebody is still writing: from there on nothing counts as skipped."""
    found, skipped, i, unfinished = [], 0, 0, None
    while i < len(stream):
        size = SIZES.get(stream[i + 2]) if stream[i : i + 2] == SYNC and i + 2 < len(stream) else None
        p = stream[i : i + (size or SIZE)]
        if size and len(p) == size and crc16(p[:-2]) == int.from_bytes(p[-2:], "big"):
            fields = list(BODY.unpack(p[: BODY.size])[2:])
            resets, fields[-3] = divmod(fields[-3], 16)
            found.append((Beacon(*fields, resets), p, p[BODY.size : -2] or None))
            i, unfinished = i + size, None          # what looked unfinished before this one was rubbish
        else:
            if unfinished is None and len(p) < (size or SIZE) and (size or p == SYNC[: len(p)]):
                unfinished = skipped                # a beacon may begin here, and its end is not there yet
            skipped, i = skipped + 1, i + 1
    return found, skipped if unfinished is None else unfinished


def decode(stream: bytes) -> tuple[list[Beacon], int]:
    """Return the valid beacons, with a seal or without, and the number of bytes skipped to find them."""
    found, skipped = read(stream)
    return [b for b, _, _ in found], skipped


def one(data: bytes) -> tuple[Beacon, bytes, bytes | None] | None:
    """(beacon, its bytes, its seal or None) if these bytes are exactly one whole beacon, as a radio packet or a satellite message
    has to be. Else None."""
    found, _ = read(data)
    return found[0] if len(found) == 1 and found[0][1] == data else None
