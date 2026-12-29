"""Fly flight/flight.ino, the program for the logger board, through a whole simulated flight. Nothing is transmitted.

    python fly.py [--fault NAME] [--satellite] [--card FOLDER]     one flight, and what it lost
    python fly.py --all                                            a line for each fault

The program is compiled unchanged for this computer, with board.cpp in place of the board and its libraries. This file has the
parts around the board, the flight and the faults. A flight is half an hour on the ground, the climb and the fall of the heaviest
paper design (analysis/flight_budget.py), and half an hour on the ground. --card saves the memory card's files, for the programs
in ground/. Needs a C and a C++ compiler.

It shows what the program does when all parts behave as they are described here and in board.cpp. It cannot show the real timing
on the chip, electrical faults, the cold, or a mistake in one of the real libraries. Nothing here has met a real board.
"""
import _ctypes
import argparse
import binascii
import calendar
import collections
import ctypes as C
import functools
import heapq
import itertools
import math
import os
import pathlib
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2] / "analysis")]
import flight_budget as budget  # noqa: E402
import rig  # noqa: E402  it also makes ground/ known
from number import number  # noqa: E402
import beacon  # noqa: E402
import motion  # noqa: E402
import packets  # noqa: E402
import seal  # noqa: E402
from stats import HZ  # noqa: E402
from test_motion import Sensor  # noqa: E402
from test_probe import Chip  # noqa: E402
from test_satellite import Modem  # noqa: E402

for module in (beacon, motion, packets):
    module.crc16 = lambda data: binascii.crc_hqx(data, 0xFFFF)               # the same sum, but fast: a flight has 130,000 records

GOOD, DEAD, SLOW, CLOCK_HELD, DATA_HELD, CARD_OUT, CARD_REFUSES = range(7)   # as in board.cpp
NEVER = 2**64 - 1
SHORT = 0.1                                                                  # s without power that a part survives: assumed
folder = tempfile.TemporaryDirectory()
close = getattr(_ctypes, "dlclose", None) or _ctypes.FreeLibrary              # the second is for Windows, where nobody has tried this
WATCHED = os.name != "nt" and hasattr(C.CDLL(None), "__asan_init")            # by the address checker: check.py --addresses
copies = itertools.count()


class World(C.Structure):
    """As in board.cpp."""
    _fields_ = [*((n, C.c_uint64) for n in ("now", "wake", "dog", "boot", "busy_to", "byte_at")), ("bytes", C.c_char_p),
                *((n, C.c_uint32) for n in ("coming", "clock")), *((n, C.c_int32) for n in ("leave", "wires", "card", "jams")),
                *((n, C.c_uint32) for n in ("busy", "pause", "room", "files")), ("battery", C.c_int32), ("board", C.c_float),
                *((n, C.c_uint32) for n in ("flip", "reading", "longest", "waiting", "lost")), ("data", C.c_uint8 * 256),
                ("tick", C.CFUNCTYPE(None)), ("transfer", C.CFUNCTYPE(C.c_int, C.c_int, C.c_int, C.c_int)),
                ("pin", C.CFUNCTYPE(None, C.c_int, C.c_int)), ("said", C.CFUNCTYPE(None, C.c_int)),
                ("find", C.CFUNCTYPE(C.c_int, C.c_char_p)), ("save", C.CFUNCTYPE(None, C.c_char_p, C.c_void_p, C.c_int, C.c_int)),
                ("load", C.CFUNCTYPE(C.c_int, C.c_char_p))]


@functools.lru_cache
def program(satellite, without="", instead=""):
    """Compile the flight program. As build.sh and the Arduino builder do, this changes two lines and adds one. `without` is a piece
    of the program that is left out, for a test of what that piece is for. `instead` is what stands in its place then."""
    to = pathlib.Path(tempfile.mkdtemp(dir=folder.name))
    for name in ("Arduino", "SPI", "SdFat", "SparkFunBME280", "WDT", "Wire"):
        (to / f"{name}.h").write_text('#include "board.h"\n')
    text = (HERE.parent / "flight" / "flight.ino").read_text(encoding="utf-8")
    if without:
        assert text.count(without) == 1, without
        text = text.replace(without, instead)
    for old, new in (("SATELLITE 0", f"SATELLITE {satellite:d}"), ('PROGRAM "00000000"', f'PROGRAM "{number(satellite)}"')):
        assert f"\n#define {old}\n" in text
        text = text.replace(f"\n#define {old}\n", f"\n#define {new}\n")
    (to / "flight.cpp").write_text("#include <Arduino.h>\n" + text)
    # The board's compiler takes a plain char as unsigned.
    same = ["-O2", "-fPIC", "-funsigned-char", "-fvisibility=hidden", "-fsanitize=undefined", "-fsanitize-trap=undefined",
            f"-I{HERE.parent}"]
    parts = "supervisor", "beacon", "seal", "motion", "probe", "satellite"
    logic = [str(HERE.parent / f"{p}.c") for p in parts]
    subprocess.run(["cc", "-std=c99", "-Wall", "-Wextra", "-Werror", *same, "-c", *logic], check=True, cwd=to)
    subprocess.run(["c++", "-std=gnu++14", "-fno-exceptions", *same, f"-I{HERE}", "-I.", "-shared", "flight.cpp", str(HERE / "board.cpp"),
                    *(f"{p}.o" for p in parts), "-o", "flight.so"], check=True, cwd=to)
    return to / "flight.so"


# The flight, second by second. Positions are near 0 N 0 E: 300 and 900 units of 1e-7 degrees a second.

GROUND, START = 1800, calendar.timegm((2027, 3, 1, 12, 0, 0))


def heights():
    design = list(budget.design_cases())[-1]                                  # with full bays, so the fastest fall
    h = [0.0] * GROUND
    while h[-1] < design["burst"]:
        h.append(h[-1] + design["speed"])
    while h[-1] > 0:
        h.append(max(0.0, h[-1] - budget.landing(design["chute"], design["load"], h[-1])))
    return h + [0.0] * GROUND


def air(height):
    """Temperature in C and pressure in Pa in the standard atmosphere."""
    h = 6356766 * height / (6356766 + height)
    base, kelvin, lapse = [layer for layer in budget.LAYERS if layer[0] <= h][-1]
    kelvin += lapse * (h - base)
    return kelvin - 273.15, budget.air(height) * budget.R * kelvin / budget.M_AIR


HEIGHT = heights()
END = len(HEIGHT)
HEIGHT += [0.0] * 60                                                         # the last calls may take a little longer
OUTSIDE, PRESSURE = zip(*map(air, HEIGHT))
NEAR_VENT = [c + 3 for c in OUTSIDE]                                         # where the BME280 is. The 3 C are assumed
NO_PRESSURE = list(itertools.accumulate(p < 30000 for p in PRESSURE))        # seconds so far in which the beacon has none by design
MID = 2800.3                                                                 # 5 km high on the way up, and just after a GPS pulse


def reach(height):
    return next(t for t, h in enumerate(HEIGHT) if h >= height)


def board_temperature(drop=28):                                              # as invented in ground/simulate.py
    return [20 - drop * math.sin(math.pi * t / END) for t in range(len(HEIGHT))]


# The parts around the board

class Registers:
    """Puts one of the simulated sensors on the wires: first comes the number of a register, then data."""

    def __init__(self, part):
        self.part, self.reg = part, 0

    def write(self, data):
        self.reg = data[0]
        return self.part.write(*data) if len(data) == 2 else self.part.there

    def read(self, out, size):
        return self.part.read(self.reg, out, size)


class Gps:
    """u-blox MAX-M10S on I2C, by its integration manual UBX-20053088. The height limit is from that of the SAM-M10Q, UBX-22020019.
    Assumed: a first position 30 s after a start, and no pulse without a position."""

    def __init__(self, flight):
        self.flight, self.there, self.silent, self.noisy, self.blind = flight, True, False, False, False
        self.lasts = math.inf                                                # s from a start until it hangs

    def power_on(self):
        self.out, self.reg, self.read_at, self.since = bytearray(), 0xFF, self.flight.t, self.flight.t
        self.mode, self.ubx, self.text, self.reports, self.silent = 0, 1, 1, 0, False

    @property
    def airborne(self):
        return self.mode == 8

    def second(self, t):
        """A second begins. Returns whether there is a position."""
        fix = self.there and t - self.since >= 30 and not self.blind and (self.airborne or HEIGHT[t] <= 12000)
        self.silent |= t - self.since >= self.lasts
        if t - self.read_at > 1.5:                                           # nobody reads, so it adds nothing
            return fix
        if self.noisy:
            self.out += self.flight.random.randbytes(200)
            return fix
        if self.text:
            self.out += b"$GNTXT,01,01,02,the text messages that are on from the start*00\r\n" * 6
        if self.ubx and self.reports:
            self.out += rig.nav_pvt(time.gmtime(START + t)[:6], t * 300 / 1e7, t * 900 / 1e7, HEIGHT[t], 3 * fix, fix, 7 * fix)
        return fix

    def write(self, data):
        if len(data) == 1:
            self.reg = data[0]
        elif data[2:4] == b"\x06\x8a" and data == rig.ubx(6, 0x8A, data[6:-2]):
            new = dict(struct.iter_unpack("<IB", data[10:-2]))
            self.mode, self.ubx, self.text, self.reports = (new[k] for k in (0x20110021, 0x10720001, 0x10720002, 0x20910006))
            self.out += rig.ubx(5, 1, b"\x06\x8a")
        return self.there

    def read(self, out, size):
        if not self.there:
            return 0
        self.read_at = self.flight.t
        if self.silent:
            self.out.clear()
        waiting = len(self.out).to_bytes(2, "big") if self.reg == 0xFD else b""
        data = waiting + self.out[:size - len(waiting)]
        del self.out[:size - len(waiting)]
        self.reg = 0xFF
        out[:size] = data.ljust(size, b"\xff")
        return 1


class Bme:
    """BME280. T1, T2 and P1 are from the example in its data sheet. The other calibration words are 0 here. After a start its first
    result takes 8 ms. Until then, and while it sleeps, it gives the number 0x80000, which reads as the pressure near the ground."""

    def __init__(self):
        self.there, self.refuses, self.celsius, self.pascal, self.t = True, None, 0, 0, 0
        self.power_on()

    def power_on(self):
        self.ready_at = None                                                 # ms
        self.regs = {0xD0: 0x60, **dict(enumerate(struct.pack("<HHHH", 27504, 26435, 0, 36477), 0x88))}

    def write(self, reg, value):
        self.regs[reg] = value
        if (reg, value, self.ready_at) == (0xF4, 0x27, None):
            self.ready_at = self.t + 8
        return self.there

    def read(self, reg, out, size):
        data = bytes(self.regs.get(reg + i, 0) for i in range(size))
        if reg == self.refuses:
            self.refuses = None                                              # only once
            return 0
        if reg in (0xF7, 0xFA):
            raw = 0x80000
            if self.ready_at is not None and self.t >= self.ready_at:
                raw = 1048576 - self.pascal * 36477 / 6250 if reg == 0xF7 else (self.celsius * 5120 / 26435 + 27504 / 1024) * 16384
            data = (round(raw) << 4).to_bytes(3, "big")
        out[:size] = data[:size]
        return self.there


class Fpga:
    """firmware/timestamp/rtl/timestamp_core.v: a packet for each pulse, or one per 1.501 s without. Its clock is 4 ppm fast.
    Assumed: it stays on while the logger restarts, because its converter is on when nobody drives the enable pin."""

    def __init__(self, flight):
        self.flight, self.on, self.off_at, self.sent, self.starts = flight, False, -1, [], itertools.count()
        self.hung = self.broken = self.loose = False
        self.damage = 0

    def power(self, on):
        self.on = on
        if not on:
            self.off_at, self.flight.world.byte_at = self.flight.t, NEVER    # the rest of a packet does not come any more
        elif self.flight.t - self.off_at >= SHORT:
            self.seq, self.pulse_at, self.born, self.hung = 0, None, self.flight.t, False
            self.wait()

    def ticks(self):
        return round((self.flight.t - self.born) * HZ * (1 + 4e-6))

    def wait(self):
        self.waiting = this = next(self.starts)
        self.flight.at(self.flight.t + 1.501, lambda: this == self.waiting and self.send(packets.NO_PPS | packets.NO_INTERVAL, 0))

    def pulse(self):
        now, before, self.pulse_at = self.ticks(), self.pulse_at, self.ticks()
        gap = 0 if before is None else now - before
        self.send(packets.NO_INTERVAL if before is None else packets.SATURATED if gap >> 32 else 0, min(gap, 2**32 - 1))

    def send(self, flags, interval):
        if not self.on or self.hung:
            return
        record = packets.Record(flags, self.seq, self.ticks(), interval)
        self.seq += 1
        self.sent.append((self.flight.t, record))
        self.wait()
        if not self.broken and not self.loose:                               # that is, its data wire
            chance = self.flight.random
            self.flight.line(bytes(b ^ chance.randrange(1, 256) if chance.random() < self.damage else b for b in packets.encode(record)))


class Adapter:
    """SC16IS750 serial adapter: 64 bytes of room, 521 us a byte at 19200 baud. The satellite modem is behind it."""

    def __init__(self, flight):
        self.flight, self.there, self.no_sky, self.modem = flight, True, False, Modem()

    def power_on(self):
        self.modem.read(self.flight.world.now // 1000)                       # what it said while the adapter was off is lost
        self.regs, self.reg, self.room, self.coming, self.free_at = {}, 0, bytearray(), collections.deque(), 0

    def ready(self):
        return [self.regs.get(k) for k in ((0, 1), (1, 1), 3, 2)] == [48, 0, 3, 7]    # 14.7456 MHz / 16 / 19200, 8N1, buffers on

    def write(self, data):
        self.reg, value = data[0] >> 3, data[1:]
        if self.reg == 0 and self.ready():
            self.modem.outcomes = [32] * self.no_sky                         # 32: no satellite in sight
            self.modem.write(value, self.flight.world.now // 1000)
        elif value:                                                          # bit 7 of the line register swaps registers 0 and 1
            self.regs[(self.reg, 1) if self.reg < 2 and self.regs.get(3, 0) & 0x80 else self.reg] = value[0]
        return self.there

    def read(self, out, size):
        now = self.flight.world.now
        for byte in self.modem.read(now // 1000):
            self.free_at = max(self.free_at, now) + 521
            self.coming.append((self.free_at, byte))
        while self.coming and self.coming[0][0] <= now:
            byte = self.coming.popleft()[1]
            if self.ready() and len(self.room) < 64:
                self.room.append(byte)
        if self.reg == 0:
            out[:size] = bytes(self.room[:size]).ljust(size, b"\0")
            del self.room[:size]
        else:
            out[0] = len(self.room) if self.reg == 9 else self.regs.get(self.reg, 0)
        return self.there


class Flight:
    def __init__(self, satellite, without="", instead="", key=None):
        """key: what is in the card's file SEAL.KEY, if there is one."""
        self.satellite, self.program = satellite, str(program(satellite, without, instead))
        self.random, self.end, self.events, self.order = random.Random(1), END, [], itertools.count()
        self.world, self.error, self.why = World(byte_at=NEVER, busy=2000, room=10**6), None, None           # 2 ms a write: assumed
        for name in ("tick", "transfer", "pin", "said", "find", "save", "load"):
            setattr(self.world, name, dict(World._fields_)[name](self.guarded(getattr(self, name))))
        self.data = self.world.data
        self.gps, self.sensor, self.chip, self.bme = Gps(self), Sensor(), Chip(), Bme()
        self.fpga, self.adapter = Fpga(self), Adapter(self)
        self.parts = {0x42: self.gps, 0x69: Registers(self.sensor), 0x67: Registers(self.chip), 0x77: Registers(self.bme),
                      0x4D: self.adapter}
        self.truth = {"outside": OUTSIDE, "board": board_temperature(), "pressure": PRESSURE,
                      "battery": [12 - 2 * t / END for t in range(len(HEIGHT))]}                              # assumed
        self.wired, self.off_at, self.battery_wire, self.pulse_wire, self.in_the_box = False, -1, True, True, False
        self.grabs, self.held_again, self.stops = None, False, None
        self.raw, self.beacons, self.restarts = [], [], []
        self.fpga_cuts, self.wire_cuts = {}, {}                              # when the program cut their power: for how long
        self.card, self.unsaved, self.place, self.clock, self.saved, self.most = {}, {}, {}, {}, [], math.inf
        if key is not None:
            self.card["SEAL.KEY"], self.place["SEAL.KEY"], self.world.files = bytearray(key), 0, 1

    t = property(lambda self: self.world.now / 1e6)
    messages = property(lambda self: [(ms / 1000, data) for ms, data in self.adapter.modem.received])

    def guarded(self, function):
        """ctypes only prints an error in a function that C calls. This ends the flight and keeps the error."""
        def call(*a):
            try:
                return function(*a) or 0
            except BaseException as error:
                self.error, self.world.leave = self.error or error, 1
                return 0
        return call

    # Events

    def at(self, t, what, **values):
        """At that time call `what`, or give it these values."""
        action = (lambda: [setattr(what, *v) for v in values.items()]) if values else what
        heapq.heappush(self.events, (round(t * 1e6), next(self.order), action))
        self.world.wake = self.events[0][0]

    def during(self, what, seconds=600, start=MID, **values):
        self.at(start, what, **values)
        self.at(start + seconds, what, **{name: getattr(what, name) for name in values})

    def tick(self):
        while self.events[0][0] <= self.world.now:
            heapq.heappop(self.events)[2]()
        self.world.wake = self.events[0][0]

    def second(self):
        t = round(self.t)
        self.at(t + 1, self.second)
        self.world.board = self.truth["board"][t]
        self.world.battery = self.battery_wire * round(self.truth["battery"][t] / 11 / 2 * 16384)
        self.bme.celsius, self.bme.pascal = NEAR_VENT[t], PRESSURE[t]
        self.chip.air = self.truth["board" if self.in_the_box else "outside"][t]
        self.chip.regs[4] |= 0x40
        if self.wired and self.gps.second(t) and self.pulse_wire:
            self.fpga.pulse()
        if self.fpga.loose:
            self.line(self.random.randbytes(self.fpga.loose))                # this many in a second. The wire has room for 11,494

    def leave(self, why):
        self.why, self.world.leave = why, 1

    def restart(self):
        self.leave("restart")

    def power_cut(self):
        self.leave("power cut")

    # What the program does

    def transfer(self, address, sent, wanted):
        part, self.sensor.t, self.bme.t = self.parts.get(address), self.world.now // 1000, self.world.now // 1000
        if not self.wired or not part:
            return 0
        if not wanted:
            return part.write(C.string_at(self.data, sent))
        if self.grabs in (address, (address, part.reg)):                     # it takes the clock wire low and keeps it
            self.grabs, self.world.wires = None, CLOCK_HELD
        if self.stops == (address, part.reg):                                # It loses contact as it answers. Only the board confirms
            part.part.there, self.data[:wanted] = False, b"\xff" * wanted    # the bytes of an answer, so nobody sees an error.
            return 1
        return part.read(self.data, wanted)

    def pin(self, number, level):
        def note(cuts, off_at):
            if not level:
                cuts[self.t] = math.inf
            elif off_at in cuts:
                cuts[off_at] = self.t - off_at
        if number == 18 and level != self.wired:
            note(self.wire_cuts, self.off_at)
            self.wires_power(level)
        if number == 32 and level != self.fpga.on:
            note(self.fpga_cuts, self.fpga.off_at)
            self.fpga.power(level)

    def wires_power(self, on):
        self.wired = on
        if not on:
            self.off_at = self.t
        elif self.t - self.off_at >= SHORT:
            for part in (self.gps, self.sensor, self.bme, self.adapter):
                part.power_on()
            self.chip.regs = {4: 0, 5: 0, 6: 0}
            if self.world.wires in (CLOCK_HELD, DATA_HELD):                  # the part that held them has lost its power
                self.world.wires = CLOCK_HELD if self.held_again else GOOD

    def line(self, data):
        """Bytes begin to arrive on the FPGA's wire."""
        self.world.bytes, self.world.coming, self.world.byte_at = data, len(data), self.world.now + 87

    def said(self, size):
        raw = C.string_at(self.data, size)
        (b,), _ = beacon.decode(raw)
        self.raw.append((self.t, raw))
        self.beacons.append((self.t, b))

    def find(self, name):
        """Its place in the folder, or -1. A full folder refuses a new name as if it were taken."""
        return self.place.get(name.decode(), -1 if len(self.card) < self.most else 0)

    def save(self, name, data, size, synced):
        name = name.decode()
        if name not in self.card:
            self.card[name], self.place[name], self.clock[name] = bytearray(), len(self.card), self.world.boot // 1000 - self.world.clock
            self.world.files = len(self.card)
        self.unsaved.setdefault(name, bytearray()).extend(C.string_at(data, size))
        if synced:
            self.card[name] += self.unsaved.pop(name)
            self.saved.append(self.t)

    def load(self, name):
        """The first bytes of a file on the card, or -1 if there is no such file."""
        if name.decode() not in self.card:
            return -1
        data = bytes(self.card[name.decode()])[:256]
        C.memmove(self.data, data, len(data))
        return len(data)

    # The whole flight

    def run(self):
        self.at(0, self.second)
        self.at(self.end, lambda: self.leave("end"))
        self.fpga.power(1)
        while True:
            off = 2_000_000 if self.why == "power cut" else 0
            self.why, self.world.leave = None, 0
            # Each start has fresh variables, as the chip does. The address checker would keep the marks around those of a program that is
            # closed, and take them for those of whatever lies there next. So under it none is closed, and each start has a file of its own.
            name = shutil.copy(self.program, f"{self.program}.{next(copies)}") if WATCHED else self.program
            lib = C.CDLL(name)
            used = lib.fly(C.byref(self.world), off)
            if WATCHED:
                os.unlink(name)
            else:
                close(lib._handle)
            if self.error:
                raise self.error
            assert not used
            if self.why == "end":
                return
            self.unsaved.clear()
            self.restarts.append((self.t, self.why or "watchdog"))
            self.wires_power(0)
            if self.why == "power cut":                                      # then the FPGA is off too, for 2 s
                self.fpga.power(0)
                self.at(self.t + 2, lambda: self.fpga.power(1))

    # What was lost, against the truth

    def false(self, age=31):
        """(time, field) for each field that was not true at any moment of the last `age` seconds. The program keeps one for 30 s."""
        sent, out, before = collections.defaultdict(list), [], 0
        for t, r in self.fpga.sent:
            sent[r.flags, r.seq, r.interval].append(t)
        for t, b in self.beacons:
            seconds = range(int(t), max(-1, int(t - age) - 1), -1)
            start = max((s for s, _ in self.restarts if s <= t), default=0)

            def near(name, value, error):
                return any(abs(self.truth[name][s] - value) <= error for s in seconds)
            true = {
                beacon.FIX: any((b.time, b.lat_e7, b.lon_e7, round(HEIGHT[s] - b.alt_cm / 100, 1)) == (START + s, s * 300, s * 900, 0)
                                for s in seconds),
                beacon.OUTSIDE: near("outside", b.outside_cc / 100, 0.04),    # the probe has steps of 1/16 C
                beacon.BOARD: near("board", b.board_cc / 100, 0.01),
                beacon.PRESSURE: near("pressure", b.pressure_pa, 1),
                beacon.BATTERY: near("battery", b.battery_mv / 1000, 0.002),
                beacon.FPGA: any(t - age <= s <= t for s in sent[b.fpga_flags, b.fpga_seq, b.fpga_interval]),
                beacon.CARD: any(before <= s <= t for s in self.saved)}       # the card has taken the beacon before this one
            out += [(t, name) for name, bit in FIELDS.items() if b.valid & bit and not true[bit]]
            if b.fpga_resets != min(15, sum(start <= s <= t for s in self.fpga_cuts)):
                out.append((t, "resets"))
            before = t
        return out

    @functools.cached_property
    def lost(self):
        """The longest time in s without a beacon, without each field and without a message, and what WHAT says of the others. The
        first minute does not count, nor on the card the last 11 s: the program saves every 10 s."""
        nothing = [0] * len(HEIGHT)

        def gap(times, by_design=nothing):
            times = [60, *(t for t in times if t > 60), self.end]
            return round(max(b - a - (by_design[int(b)] - by_design[int(a)]) for a, b in zip(times, times[1:])), 1)
        lost = {"beacon": gap([t for t, _ in self.beacons])}
        for name, bit in FIELDS.items():
            lost[name] = gap([t for t, b in self.beacons if b.valid & bit], NO_PRESSURE if name == "pressure" else nothing)
        if self.satellite:
            lost["message"] = gap([t for t, _ in self.messages])
        kept = {kind: [(name, bytes(data)) for name, data in self.card.items() if name[0] == kind] for kind in "FM"}
        packed = collections.Counter(r for _, data in kept["F"] for r in packets.decode(data)[0])
        timed = collections.Counter(r for t, r in self.fpga.sent if 60 < t < self.end - 11 and not r.flags)
        moved = [((ms + self.clock[name]) & 0xFFFFFFFF) / 1000 for name, data in kept["M"] for ms, _, _ in motion.decode(data)[0]]
        moved = [5, *(t for t in moved if 5 < t < self.end - 11), self.end - 11]
        return {**lost, "restarts": len(self.restarts), "false": len({t for t, _ in self.false()}),
                "pulses": len(range(61, self.end - 11)) - (timed & packed).total(),
                "motion": round(sum(b - a - 0.1 for a, b in zip(moved, moved[1:]) if b - a > 0.15), 1)}


FIELDS = {"position": beacon.FIX, "outside": beacon.OUTSIDE, "board": beacon.BOARD, "pressure": beacon.PRESSURE,
          "battery": beacon.BATTERY, "fpga": beacon.FPGA, "card": beacon.CARD}


def fade(f):
    """From 12 V at the launch down to 5 V in an hour. A step-down converter to 5 V then stops, and with it all."""
    f.end = GROUND + 3600
    f.truth["battery"] = [12 - 7 * max(0, t - GROUND) / 3600 for t in range(f.end + 1)]


def restarts(every):
    return lambda f: [f.at(t + 0.3, f.restart) for t in range(300, END, every)]


def old_files(*sets, kinds=b"BFMP"):
    return lambda f: [f.save(b"%c%05d.BIN" % (kind, n), None, 0, 1) for n in sets for kind in kinds]


# name: (id in analysis/failure_modes.csv, what happens). It lasts 10 minutes or until the end unless it says something else.
FAULTS = {
    "none": ("", lambda f: None),
    "clock-wraps": ("", lambda f: f.at(0, f.world, clock=2**32 - 3_000_000)),
    "power-cut": ("P2", lambda f: f.at(MID, f.power_cut)),
    "restart": ("L1", lambda f: f.at(MID, f.restart)),
    "restart-every-minute": ("", lambda f: [f.at(MID + 60 * i, f.restart) for i in range(10)]),
    "restart-every-5-minutes": ("L4", restarts(300)),
    "restart-every-45-seconds": ("L4", restarts(45)),
    "board-cold": ("P3", lambda f: f.truth.update(board=board_temperature(70))),
    "battery-fades": ("", fade),
    "battery-wire": ("L5", lambda f: f.at(MID, f, battery_wire=False)),
    "card-out": ("L3", lambda f: f.during(f.world, card=CARD_OUT)),
    "card-never": ("", lambda f: f.at(0, f.world, card=CARD_OUT)),
    "card-refuses": ("", lambda f: f.at(MID, f.world, card=CARD_REFUSES)),
    "card-full": ("", lambda f: f.at(0, f.world, room=0)),
    "folder-full": ("", lambda f: setattr(f, "most", 3)),
    "card-slow": ("", lambda f: f.at(0, f.world, busy=250_000)),
    "card-pauses": ("", lambda f: f.at(MID, f.world, pause=400_000)),
    "5000-old-files": ("", old_files(*range(5000))),
    "old-files-with-gaps": ("", old_files(*(n for n in range(500) if n * n % 7 != 2))),
    "old-file-alone": ("", old_files(0, kinds=b"M")),
    "old-beacons-alone": ("", old_files(0, kinds=b"B")),
    "old-number-alone": ("", old_files(0, kinds=b"P")),
    "gps-hangs": ("", lambda f: f.at(reach(15000), f.gps, silent=True)),
    "gps-hangs-again": ("", lambda f: f.at(MID, f.gps, lasts=5)),
    "gps-stuck-15-minutes": ("", lambda f: (f.during(f.gps, 1000, there=False), f.at(MID + 1000, f.gps, silent=True))),
    "gps-dies": ("", lambda f: f.at(MID, f.gps, there=False)),
    "gps-unplugged": ("", lambda f: (f.during(f.gps, there=False), f.at(MID + 600, f.gps.power_on))),
    "gps-restarts": ("G1", lambda f: f.at(reach(20000), f.gps.power_on)),
    "gps-no-fix": ("G2", lambda f: f.during(f.gps, reach(25000) - reach(12000), reach(12000), blind=True)),
    "gps-noise": ("", lambda f: f.during(f.gps, noisy=True)),
    "wires-held": ("L2", lambda f: f.at(MID, f, grabs=0x42)),
    "wires-held-3-seconds": ("L2", lambda f: (f.at(MID, f, grabs=0x69), f.at(MID + 3, f.world, wires=GOOD))),
    # 0.4 s after the others. If it is just at MID, all parts are read right after the cut, and that throws the old bytes away too.
    "wires-jammed": ("L2", lambda f: (f.at(0, f.world, jams=1), f.at(MID + 0.4, f, grabs=0x69), f.at(MID + 3, f.world, wires=GOOD))),
    "wires-data-held": ("L2", lambda f: f.at(MID, f.world, wires=DATA_HELD)),
    "wires-held-again": ("", lambda f: (f.at(MID, f.world, wires=CLOCK_HELD), f.at(MID, f, held_again=True))),
    "wires-dead": ("L2", lambda f: f.during(f.world, start=reach(15000), wires=DEAD)),
    "wires-slow": ("", lambda f: f.during(f.world, start=MID + 5, wires=SLOW)),
    "wires-break": ("", lambda f: [f.at(MID, part, there=False) for part in (f.gps, f.sensor, f.bme, f.chip)]),
    "motion-silent": ("G5", lambda f: f.during(f.sensor, 120, there=False)),
    "pressure-gone": ("", lambda f: f.at(MID + 5, f.bme, there=False)),      # not at a beacon: after each it is set up again
    "pressure-restarts": ("", lambda f: f.at(MID + 5, f.bme.power_on)),
    "pressure-holds": ("L2", lambda f: f.at(MID + 5, f, grabs=(0x77, 0xF7))),
    "pressure-misread": ("", lambda f: f.at(MID, f.bme, refuses=0x8E)),
    "probe-missing": ("G4", lambda f: (f.at(0, f.chip, there=False), f.truth.update(outside=NEAR_VENT))),
    "probe-dies": ("", lambda f: f.at(MID, f.chip, there=False)),
    "probe-stops": ("", lambda f: f.at(MID, f, stops=(0x67, 0))),
    "probe-wire-broken": ("", lambda f: f.during(f.chip, fault=0x10)),
    "probe-wire-shorted": ("", lambda f: f.during(f.chip, fault=0x20)),
    "probe-in-the-box": ("G3", lambda f: f.at(reach(8000), f, in_the_box=True)),
    "fpga-hangs": ("F1", lambda f: f.at(MID, f.fpga, hung=True)),
    "fpga-wire-broken": ("F2", lambda f: f.at(0, f.fpga, broken=True)),
    "pulse-lost": ("F3", lambda f: f.during(f, 300, pulse_wire=False)),
    "fpga-wire-noisy": ("F4", lambda f: f.at(0, f.fpga, damage=0.001)),
    "fpga-wire-loose": ("", lambda f: f.during(f.fpga, loose=11000)),        # noise all the time but 4 %
    "adapter-missing": ("", lambda f: f.at(0, f.adapter, there=False)),
    "adapter-restarts": ("", lambda f: f.at(MID, f.adapter.power_on)),
    "modem-dead": ("R3", lambda f: f.at(0, f.adapter.modem, dead=True)),
    "no-sky-40-minutes": ("R2", lambda f: f.during(f.adapter, 2400, no_sky=True)),
    "no-sky-hour": ("", lambda f: f.during(f.adapter, 3600, no_sky=True))}
# These say something about messages, so they are flown with the program that sends them.
WITH_MODEM = {"power-cut", "restart-every-5-minutes", "restart-every-45-seconds", "wires-held", "wires-slow", "wires-break",
              "adapter-missing", "adapter-restarts", "modem-dead", "no-sky-40-minutes", "no-sky-hour"}


@functools.lru_cache(4)
def fly(fault="none", satellite=None):
    f = Flight(fault in WITH_MODEM if satellite is None else satellite)
    FAULTS[fault][1](f)
    f.run()
    return f


WHAT = {"beacon": "s at most from one beacon to the next", **{name: f"s at most until the next beacon with {name}" for name in FIELDS},
        "outside": "s at most until the next beacon with outside temperature",
        "board": "s at most until the next beacon with board temperature",
        "message": "s at most from one message to the next", "restarts": "restarts of the program", "false": "beacons with a false field",
        "pulses": "s for which the card has no measured GPS pulse", "motion": "s without motion records on the card"}


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--fault", choices=FAULTS, default="none", metavar="NAME", help="one of: " + ", ".join(FAULTS))
    a.add_argument("--satellite", action="store_true", help="the program that sends messages, as in all faults about them")
    a.add_argument("--card", type=pathlib.Path, metavar="FOLDER", help="save the memory card's files there")
    a.add_argument("--all", action="store_true", help="fly with each fault, and print what is not as in the flight without one")
    a = a.parse_args()
    if a.all:
        print("What each fault costs, as in the table for one flight. What a line does not name went on as without a fault.")
        for name, (id_, _) in FAULTS.items():
            f = fly(name)
            usual = fly("none", f.satellite).lost
            lost = ", ".join(f"{k} {v}" for k, v in f.lost.items() if v > usual[k] + 0.5)
            print(f"{name:24} {id_:3} {lost or 'nothing lost'}", flush=True)
        return
    f = fly(a.fault, a.satellite or None)
    print(f"{f.end / 60:.0f} minutes, up to {max(HEIGHT[:f.end]) / 1000:.1f} km, {len(f.beacons)} beacons, {len(f.messages)} messages")
    for name, value in f.lost.items():
        print(f"{value:10} {WHAT[name]}")
    print(f"{len(f.fpga_cuts):10} times the FPGA switched off, {len(f.wire_cuts)} times the Qwiic wires")
    print(f"{f.world.longest / 1000:10} ms at most without feeding the watchdog, {f.world.waiting} serial bytes waiting at most, "
          f"{f.world.lost} dropped")
    if a.card:
        a.card.mkdir(parents=True, exist_ok=True)
        for name, data in f.card.items():
            (a.card / name).write_bytes(data)
        print(f"{len(f.card):10} files saved")


if __name__ == "__main__":
    main()
