"""The supervisor logic, compiled for this computer and driven from Python."""
import ctypes as C
import pathlib
import struct
import subprocess
import sys
import tempfile

here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1] / "ground"))
import beacon  # noqa: E402

CC = sys.argv.pop() if sys.argv[-1] in ("cc", "clang", "gcc") else "cc"
folder = tempfile.TemporaryDirectory()
lib_path = pathlib.Path(folder.name, "s.so")
subprocess.run([CC, "-std=c99", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined", "-fsanitize-trap=undefined", "-shared", "-fPIC",
                str(here / "supervisor.c"), str(here / "beacon.c"), "-o", str(lib_path)], check=True)
lib = C.CDLL(str(lib_path))


def nav_pvt(when=(2027, 3, 1, 12, 0, 5), lat=1.5, lon=-2.5, alt_m=30123.45, fix=3, ok=1, valid=7, bad_position=0):
    p = bytearray(92)
    struct.pack_into("<HBBBBBB", p, 4, *when, valid)
    p[20], p[21], p[78] = fix, ok, bad_position
    struct.pack_into("<iiii", p, 24, round(lon * 1e7), round(lat * 1e7), 0, round(alt_m * 1000))
    return ubx(1, 7, p)


def ubx(cls, id_, payload):
    body = bytes([cls, id_]) + struct.pack("<H", len(payload)) + bytes(payload)
    a = b = 0
    for x in body:
        a = (a + x) & 255
        b = (b + a) & 255
    return b"\xb5\x62" + body + bytes([a, b])


class Rig:
    def __init__(self, t=0):
        self.s, self.t, self.out = C.create_string_buffer(1024), t, C.create_string_buffer(beacon.SIZE)
        self.cuts = 0                       # how often the power of the wires was to be cut
        lib.supervisor_init(self.s, C.c_uint32(t))

    def bytes(self, name, data):
        for x in data:
            getattr(lib, f"supervisor_{name}_byte")(self.s, C.c_uint8(x), C.c_uint32(self.t))

    def set(self, name, value):
        getattr(lib, "supervisor_" + name)(self.s, C.c_float(value), C.c_uint32(self.t))

    def poll(self, wait=0):
        """Return (beacon or None, reset wanted)."""
        self.t = (self.t + wait) & 0xFFFFFFFF
        todo = lib.supervisor_poll(self.s, C.c_uint32(self.t), self.out)
        self.cuts += todo >> 3 & 1
        if not todo & 1:
            return None, bool(todo & 2)
        (b,), skipped = beacon.decode(self.out.raw)
        assert skipped == 0
        return b, bool(todo & 2)
