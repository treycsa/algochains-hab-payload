"""Ground-side decoder for timestamp_core packets. Standard library only."""
from __future__ import annotations

import struct
from dataclasses import dataclass

SYNC, SIZE, VERSION = b"\xa5\x5a", 20, 1
NO_PPS, NO_INTERVAL, DROPPED, SATURATED = 1, 2, 4, 8


@dataclass(frozen=True)
class Record:
    flags: int
    seq: int
    ticks: int
    interval: int


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021 if crc & 0x8000 else crc << 1) & 0xFFFF
    return crc


def encode(r: Record) -> bytes:
    body = SYNC + bytes([VERSION, r.flags]) + struct.pack(">I", r.seq)
    body += r.ticks.to_bytes(6, "big") + struct.pack(">I", r.interval)
    return body + struct.pack(">H", crc16(body))


def decode(stream: bytes) -> tuple[list[Record], int]:
    """Return the valid records and the number of bytes skipped to find them."""
    records, skipped, i = [], 0, 0
    while i < len(stream):
        p = stream[i : i + SIZE]
        if len(p) < SIZE and p[:3] == (SYNC + bytes([VERSION]))[: len(p)]:
            break  # a packet still arriving is not an error
        if (len(p) == SIZE and p[:2] == SYNC and p[2] == VERSION
                and crc16(p[:-2]) == int.from_bytes(p[-2:], "big")):
            records.append(Record(p[3], int.from_bytes(p[4:8], "big"),
                                  int.from_bytes(p[8:14], "big"), int.from_bytes(p[14:18], "big")))
            i += SIZE
        else:
            skipped, i = skipped + 1, i + 1
    return records, skipped
