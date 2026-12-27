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
firmware/supervisor/beacon.c is the sending side.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

from packets import crc16

SYNC, SIZE, VERSION = b"\xa5\x5b", 45, 1
# CARD: the logger's memory card is taking data. The others say which fields are fresh.
FIX, OUTSIDE, BOARD, PRESSURE, BATTERY, FPGA, CARD = (1 << i for i in range(7))
BODY = struct.Struct(">2sBBIIiiihhIHBII")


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


def encode(b: Beacon) -> bytes:
    *fields, resets = (getattr(b, f) for f in Beacon.__dataclass_fields__)
    fields[-3] = min(resets, 15) << 4 | fields[-3] & 15
    body = BODY.pack(SYNC, VERSION, *fields)
    return body + struct.pack(">H", crc16(body))


def decode(stream: bytes) -> tuple[list[Beacon], int]:
    """Return the valid beacons and the number of bytes skipped to find them."""
    beacons, skipped, i = [], 0, 0
    head = SYNC + bytes([VERSION])
    while i < len(stream):
        p = stream[i : i + SIZE]
        if len(p) < SIZE and p[:3] == head[: len(p)]:
            break
        if len(p) == SIZE and p[:3] == head and crc16(p[:-2]) == int.from_bytes(p[-2:], "big"):
            fields = list(BODY.unpack(p[:-2])[2:])
            resets, fields[-3] = divmod(fields[-3], 16)
            beacons.append(Beacon(*fields, resets))
            i += SIZE
        else:
            skipped, i = skipped + 1, i + 1
    return beacons, skipped
