"""The flight top and the twin top must report the same PPS edges."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "ground"))
from packets import decode

edges, streams = [], {"S": bytearray(), "T": bytearray()}
for line in open(sys.argv[1]):
    kind, *rest = line.split()
    if kind == "E":
        edges.append(int(rest[0]))
    elif kind in streams:
        assert rest[1] == "1", "bad stop bit"
        streams[kind].append(int(rest[0], 16))
(sky, skipped_s), (twin, skipped_t) = (decode(bytes(s)) for s in streams.values())
want = [0] + [(b - a) * 12e6 / 1e9 for a, b in zip(edges, edges[1:])]
ok = len(edges) == len(sky) == len(twin) == 4 and not skipped_s and not skipped_t
for s, t, w in zip(sky, twin, want):
    print(f"seq={s.seq}/{t.seq} flags={s.flags}/{t.flags} interval={s.interval}/{t.interval} true={w:.1f}")
    ok = ok and (s.seq, s.flags) == (t.seq, t.flags) and abs(s.interval - w) <= 2 and abs(t.interval - w) <= 2
print("PASS: boards agree" if ok else "FAIL: boards disagree")
sys.exit(0 if ok else 1)
