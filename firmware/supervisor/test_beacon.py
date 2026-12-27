"""Compile beacon.c and compare it with ground/beacon.py.   python test_beacon.py [cc]"""
import pathlib
import random
import subprocess
import sys
import tempfile

here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1] / "ground"))
from beacon import Beacon, decode, encode

MAIN = """#include <stdio.h>
#include "beacon.h"
int main(void) { beacon_t b; long long v[14]; uint8_t o[BEACON_SIZE];
 while (scanf("%lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld", v, v+1, v+2, v+3, v+4, v+5, v+6, v+7, v+8, v+9, v+10, v+11, v+12, v+13) == 14) {
  b.valid=v[0]; b.counter=v[1]; b.time=v[2]; b.lat_e7=v[3]; b.lon_e7=v[4]; b.alt_cm=v[5]; b.outside_cc=v[6]; b.board_cc=v[7];
  b.pressure_pa=v[8]; b.battery_mv=v[9]; b.fpga_flags=v[10]; b.fpga_seq=v[11]; b.fpga_interval=v[12]; b.fpga_resets=v[13];
  beacon_encode(&b, o); for (int i = 0; i < BEACON_SIZE; i++) printf("%02x", o[i]); puts(""); } return 0; }
"""
U32, I32, I16 = (0, 2**32 - 1), (-(2**31), 2**31 - 1), (-(2**15), 2**15 - 1)
RANGES = [(0, 127), U32, U32, I32, I32, I32, I16, I16, U32, (0, 65535), (0, 15), U32, U32, (0, 15)]
FIELD_BIT = [0, 0, 1, 1, 1, 1, 2, 4, 8, 16, 32, 32, 32, 0]
rng = random.Random(7)
rows = [[r[0] for r in RANGES], [r[1] for r in RANGES]]
rows += [[rng.randint(*r) for r in RANGES] for _ in range(2000)]
with tempfile.TemporaryDirectory() as d:
    main, exe = pathlib.Path(d, "main.c"), pathlib.Path(d, "t.exe")
    main.write_text(MAIN)
    subprocess.run([sys.argv[1] if len(sys.argv) > 1 else "cc", "-std=c99", "-Wall", "-Wextra", "-fsanitize=undefined",
                    "-fno-sanitize-recover", f"-I{here}", str(main), str(here / "beacon.c"), "-o", str(exe)], check=True)
    text = "\n".join(" ".join(map(str, r)) for r in rows)
    got = subprocess.run([str(exe)], input=text, capture_output=True, text=True, check=True).stdout.split()
want = [Beacon(*(v if not bit or r[0] & bit else 0 for v, bit in zip(r, FIELD_BIT))) for r in rows]
assert len(got) == len(rows) and got == [encode(b).hex() for b in want]
assert decode(bytes.fromhex("".join(got))) == (want, 0)
print(f"PASS: {len(rows)} beacons identical in C and Python")
