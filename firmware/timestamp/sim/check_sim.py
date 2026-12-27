"""Judge a simulation log against a model that never looks at the Verilog."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "ground"))
from packets import DROPPED, NO_INTERVAL, NO_PPS, SATURATED, Record, crc16, decode, encode

LATENCY = 2      # ticks from the pin to the latched count
TIMEOUT = 2000   # as in the test bench
PACKET = 20 * (10 * 4 + 1)  # 20 bytes, 10 bits, 4 clocks, 1 clock between bytes


def expected(edges, end, jump_at, jump):
    out, seq, last, dropped, free_at = [], 0, None, False, 0
    pending = [e + LATENCY for e in edges]
    quiet_from = -1
    while True:
        deadline = quiet_from + TIMEOUT
        is_pps = bool(pending) and pending[0] <= deadline
        now = pending.pop(0) if is_pps else deadline
        if now + PACKET >= end:
            return out
        usable = is_pps and last is not None
        flags = (0 if is_pps else NO_PPS) | (0 if usable else NO_INTERVAL) | (DROPPED if dropped else 0)
        ticks = now + (jump if now >= jump_at else 0)
        gap = ticks - last if usable else 0
        if gap >= 1 << 32:
            flags, gap = flags | SATURATED, (1 << 32) - 1
        if now >= free_at:
            out.append(Record(flags, seq, ticks, gap))
            dropped, free_at = False, now + PACKET + 1
        else:
            dropped = True
        seq += 1
        last = ticks if is_pps else last
        quiet_from = now


def main(path):
    assert crc16(b"123456789") == 0x29B1  # published check value
    edges, data, end, jump = [], bytearray(), 0, None
    for line in open(path):
        kind, *rest = line.split()
        if kind == "E":
            edges.append(int(rest[0]))
        elif kind == "B":
            assert rest[1] == "1", "bad stop bit"
            data.append(int(rest[0], 16))
        elif kind == "J":
            jump = (int(rest[0]), int(rest[1]))
        else:
            end = int(rest[0])
    assert end, "simulation did not finish"
    got, skipped = decode(bytes(data))
    want = expected(edges, end, *jump)
    for r in got:
        print(f"seq={r.seq:2} flags={r.flags:04b} ticks={r.ticks:6} interval={r.interval}")
    ok = got == want and skipped == 0 and bytes(data) == b"".join(map(encode, want))
    ok = ok and all(any(r.flags & f for r in got) for f in (NO_PPS, DROPPED, SATURATED))
    # the stream is the supervisor heartbeat: never silent for longer than this
    silence = max(b - a for a, b in zip([0] + [e.ticks % jump[1] for e in got], [e.ticks % jump[1] for e in got]))
    ok = ok and silence <= TIMEOUT + PACKET
    # any single flipped bit must cost the packet
    first = encode(want[0])
    ok = ok and all(not decode(bytes(b ^ (1 << k) if n == i else b for n, b in enumerate(first)))[0]
                    for i in range(len(first)) for k in range(8))
    print(f"{'PASS' if ok else 'FAIL'}: {len(got)} packets, {len(want)} expected, {skipped} stray bytes")
    if not ok:
        print("expected:", *want, sep="\n  ")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
