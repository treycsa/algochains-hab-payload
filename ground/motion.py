"""Turn a motion file from the logger's memory card into a table.

    python motion.py M00000.BIN > motion.csv

20 bytes a record, big endian: A5 4D, logger time in ms, acceleration x y z
(2048 counts per g), turning x y z (16.4 counts per degree a second), CRC-16.
firmware/supervisor/motion.c is the writing side. Standard library only.
"""
import struct
import sys

from packets import crc16

SYNC, BODY = b"\xa5\x4d", struct.Struct(">2sI6h")
SIZE = BODY.size + 2


def decode(data):
    """Return ([(ms, (ax, ay, az) in g, (rx, ry, rz) in degrees a second)], bytes skipped)."""
    rows, skipped, i = [], 0, 0
    while i < len(data):
        p = data[i:i + SIZE]
        if len(p) < SIZE and p[:2] == SYNC[:len(p)]:
            break                                             # cut off at the end of the file
        if len(p) == SIZE and p[:2] == SYNC and crc16(p[:-2]) == int.from_bytes(p[-2:], "big"):
            _, ms, *v = BODY.unpack(p[:-2])
            rows.append((ms, tuple(x / 2048 for x in v[:3]), tuple(x / 16.4 for x in v[3:])))
            i += SIZE
        else:
            skipped, i = skipped + 1, i + 1
    return rows, skipped


def main(path):
    with open(path, "rb") as f:
        rows, skipped = decode(f.read())
    print("seconds,x_g,y_g,z_g,total_g,x_dps,y_dps,z_dps")
    for ms, a, r in rows:
        print(f"{ms / 1000:.3f}", *(f"{v:.3f}" for v in (*a, sum(x * x for x in a) ** 0.5)), *(f"{v:.1f}" for v in r), sep=",")
    print(f"{len(rows)} readings, {skipped} damaged bytes skipped", file=sys.stderr)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
