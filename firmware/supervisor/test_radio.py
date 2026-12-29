"""Test the radio beacon code against a simulated SX1262 chip.   python test_radio.py [cc|clang|gcc]

The simulated chip follows the datasheet, revision 1.2. It is not a real one, and nothing is transmitted.
"""
import ctypes as C
import pathlib
import random
import subprocess
import sys
import tempfile
import unittest

here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1] / "ground"))
sys.path.insert(0, str(here.parents[1] / "analysis"))
import beacon  # noqa: E402
import seal  # noqa: E402
import link_budget  # noqa: E402

CC = sys.argv.pop() if sys.argv[-1] in ("cc", "clang", "gcc") else "cc"
folder = tempfile.TemporaryDirectory()
lib_path = pathlib.Path(folder.name, "radio.so")
subprocess.run([CC, "-std=c99", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined", "-fsanitize-trap=undefined", "-shared", "-fPIC",
                str(here / "radio.c"), "-o", str(lib_path)], check=True)
lib = C.CDLL(str(lib_path))
RESET, TCXO_CODE, HZ = -1, 2, 915_000_000              # examples, not choices


class Config(C.Structure):
    _fields_ = [("hz", C.c_uint32), ("dbm", C.c_int8), ("tcxo", C.c_uint8)]


class Radio(C.Structure):
    _fields_ = [("config", Config), ("small", C.c_uint8 * 5), ("beacon", C.c_uint8 * 50),
                ("since", C.c_uint32), ("started", C.c_uint32), ("sent", C.c_uint32), ("failed", C.c_uint32)]


class Chip:
    """Refuses what the datasheet does not allow, and notes each packet with the settings it went out with."""

    SIZES = {0x80: 2, 0x97: 5, 0x07: 3, 0x89: 2, 0x98: 3, 0x9D: 2, 0x8A: 2, 0x86: 5, 0x95: 5, 0x8E: 3, 0x8B: 5, 0x8C: 7, 0x08: 9, 0x8F: 3,
             0x83: 4, 0x17: 4, 0x12: 4}

    def __init__(self):
        self.packets, self.resets, self.seen = [], [], set()
        self.dead = self.never_done = self.stuck_busy = False
        self.pll_fault = 0
        self.reset(0)
        self.resets.clear()

    def reset(self, t):
        self.resets.append(t)
        self.set, self.buffer, self.irq, self.result = {}, bytearray(256), 0, 0
        self.regs = {0x0889: 0x04, 0x08D8: 0xC8}
        self.mode, self.busy_to, self.done_at = 2, t + 4, None
        self.errors = 0x20                                             # the module's clock has no supply yet
        self.module_clock = self.module_switch = False

    def busy(self, t):
        self.step(t)
        return self.stuck_busy or t < self.busy_to

    def step(self, t):
        if self.done_at is not None and t >= self.done_at and not self.never_done:
            self.irq |= self.set[0x08][0] << 8 | self.set[0x08][1]
            self.irq &= 1 if self.done_at - self.sent_at < 1000 else 0x200
            self.done_at, self.mode, self.result = None, 2, 6

    def transfer(self, data, t):
        assert not self.busy(t), "command while busy"
        if self.dead:
            return bytes(len(data))
        status = self.mode << 4 | self.result << 1
        back, op, args = bytearray([0xAA] + [status] * (len(data) - 1)), data[0], bytes(data[1:])
        self.seen.add(op)
        self.busy_to, self.result = t + 1, 0
        if op == 0x0D and len(data) == 4:
            self.regs[args[0] << 8 | args[1]] = args[2]
        elif op == 0x1D and len(data) == 5:
            back[4] = self.regs[args[0] << 8 | args[1]]
        elif op == 0x0E:
            self.buffer[args[0]:args[0] + len(args) - 1] = args[1:]
        elif op == 0x1E:
            back[3:] = self.buffer[args[0]:args[0] + len(data) - 3]
        elif self.SIZES.get(op) != len(data):
            self.result = 4
        elif op == 0x07:
            self.errors = 0
        elif op == 0x89:
            self.busy_to = t + 9
            self.errors |= 0 if self.module_clock else 0x20
        elif op == 0x17:
            back[2:] = (self.errors | self.pll_fault).to_bytes(2, "big")
        elif op == 0x97:
            self.set[op] = args
            self.module_clock = 1 <= args[0] <= 7
        elif op == 0x9D:
            self.set[op] = args
            self.module_switch = args == b"\x01"
        elif op == 0x12:
            back[2:] = self.irq.to_bytes(2, "big")
        elif op == 0x83:
            self.send(args, t)
        elif op in (0x8B, 0x8C, 0x8E) and 0x8A not in self.set:
            self.result = 5                                            # the packet type comes first
        else:
            self.set[op] = args
        return bytes(back)

    def send(self, args, t):
        if not self.module_clock or not self.module_switch:
            self.result = 4
            return
        s = self.set
        sf, bw, cr, slow = s[0x8B]
        size = s[0x8C][3]
        air = link_budget.airtime(size, sf, {4: 125, 5: 250, 6: 500}[bw], cr, s[0x8C][0] << 8 | s[0x8C][1]) * 1000
        limit = int.from_bytes(args, "big") / 64
        self.packets.append(dict(t=t, sf=sf, bw=bw, slow=slow, air=air, power=C.c_int8(s[0x8E][0]).value, amplifier=s[0x95], tcxo=s[0x97],
                                 hz=int.from_bytes(s[0x86], "big") * 32e6 / 2**25, r889=self.regs[0x0889], r8d8=self.regs[0x08D8],
                                 image=s[0x98], switch=s.get(0x9D), header=s[0x8C][2], crc=s[0x8C][4], limit=limit,
                                 data=bytes(self.buffer[s[0x8F][0]:s[0x8F][0] + size])))
        self.mode, self.sent_at, self.done_at = 6, t, t + min(air, limit)


def packet(counter, key=None):
    b = beacon.Beacon(valid=beacon.FIX, counter=counter, time=100, lat_e7=1, lon_e7=2, alt_cm=100000, outside_cc=0,
                      board_cc=0, pressure_pa=0, battery_mv=0, fpga_flags=0, fpga_seq=0, fpga_interval=0)
    return seal.close(key, b) if key else beacon.encode(b)


def run(chip, seconds, config=None, start=0, every=10000, damage=lambda out, back: (out, back), before=None, key=lambda counter: None):
    r, out = Radio(), C.create_string_buffer(53)
    r.usable_config = lib.radio_init(C.byref(r), C.byref(config or Config(HZ, -1, TCXO_CODE)))
    for ms in range(int(seconds * 1000)):
        now = C.c_uint32((start + ms) & 0xFFFFFFFF)
        if before:
            before(ms)
        newest = packet(ms // every, key(ms // every)) if every else None
        n = lib.radio_poll(C.byref(r), newest, C.c_int(chip.busy(ms)), now, out)
        if n == RESET:
            chip.reset(ms)
        elif n:
            sent, back = damage(out.raw[:n], None)
            back = damage(None, chip.transfer(sent, ms))[1]
            lib.radio_reply(C.byref(r), back, C.c_int(len(back)), now)
    return r


class TestRadio(unittest.TestCase):
    def test_sends_each_beacon_once_with_the_right_settings(self):
        chip = Chip()
        r = run(chip, 100)
        self.assertEqual([beacon.decode(p["data"])[0][0].counter for p in chip.packets], list(range(10)))
        self.assertEqual((r.sent, r.failed), (10, 0))
        for p in chip.packets:
            self.assertEqual((p["sf"], p["bw"], p["slow"], p["power"], p["crc"], p["header"]), (12, 6, 0, -1, 1, 0))
            self.assertAlmostEqual(p["hz"], HZ, delta=1)
            self.assertEqual(p["r889"] & 4, 0)
            self.assertEqual(p["r8d8"] & 0x1E, 0x1E)
            self.assertEqual((p["image"], p["amplifier"], p["tcxo"], p["switch"]),
                             (b"\xe1\xe9", b"\x04\x07\x00\x01", bytes((TCXO_CODE, 0, 1, 0x40)), b"\x01"))
            self.assertAlmostEqual(p["air"], 494, delta=1)
            self.assertEqual(p["limit"], 1000)

    def test_sends_a_beacon_with_its_seal(self):
        """50 bytes, and 535 ms in the air instead of 494. A payload that loses its key goes on with 45. When it has it back, with 50."""
        chip, key = Chip(), bytes(range(16))
        r = run(chip, 90, key=lambda counter: key if counter // 3 % 2 == 0 else None)
        self.assertEqual((r.sent, r.failed), (9, 0))
        self.assertEqual([p["data"] for p in chip.packets], [packet(n, key if n // 3 % 2 == 0 else None) for n in range(9)])
        self.assertEqual([(len(p["data"]), round(p["air"])) for p in chip.packets], [(50, 535)] * 3 + [(45, 494)] * 3 + [(50, 535)] * 3)

    def test_a_seal_that_the_chip_did_not_keep(self):
        """One flipped bit in the seal, in the chip's memory. The driver reads all back before it sends, and that beacon stays."""
        class Bad(Chip):
            def transfer(self, data, t):
                back = super().transfer(data, t)
                if data[0] == 0x0E and self.packets:                    # each time after the first packet
                    self.buffer[data[1] + 46] ^= 1
                return back
        chip = Bad()
        r = run(chip, 40, key=lambda counter: bytes(16))
        self.assertGreater(r.failed, 0)
        self.assertEqual([p["data"] for p in chip.packets], [packet(0, bytes(16))])

    def test_without_its_clock_or_its_switch_the_module_sends_nothing(self):
        """One command is lost on the wires, and the chip does not say so. Then the simulated chip alone, on which the first part rests."""
        class Deaf(Chip):
            def transfer(self, data, t):
                return bytes([0xAA] + [0x22] * (len(data) - 1)) if data[0] == lost else super().transfer(data, t)

        for lost, clock, switch in (0x97, False, True), (0x9D, True, False):
            chip = Deaf()
            r = run(chip, 30)
            self.assertEqual((chip.packets, r.sent, r.failed), ([], 0, 3), lost)
            chip = Chip()
            chip.module_clock, chip.module_switch = clock, switch
            chip.send(bytes(3), 0)
            self.assertEqual((chip.packets, chip.result), ([], 4), lost)

    def test_refuses_settings_outside_the_limits(self):
        """13 is more than the module's maker recommends. 17 is what the link budget wants out of the module: as a setting it can break it.
        Voltage code 0 is less than the module's clock needs."""
        good = dict(hz=HZ, dbm=-1, tcxo=TCXO_CODE)
        for bad in (dict(hz=0), dict(hz=902_000_000), dict(hz=927_000_001), dict(hz=868_000_000), dict(dbm=-10), dict(dbm=13), dict(dbm=17),
                    dict(tcxo=0), dict(tcxo=8), dict(tcxo=255)):
            chip = Chip()
            r = run(chip, 11, Config(**{**good, **bad}))
            self.assertEqual((r.usable_config, chip.packets, chip.resets), (0, [], []), bad)
        for fine in (dict(hz=903_000_000), dict(hz=927_000_000), dict(dbm=-9), dict(dbm=12), dict(tcxo=1), dict(tcxo=7)):
            self.assertEqual(run(Chip(), 1, Config(**{**good, **fine})).sent, 1, fine)

    def test_never_more_often_than_9_seconds(self):
        chip = Chip()
        run(chip, 60, every=500)
        times = [p["t"] for p in chip.packets]
        self.assertGreater(len(times), 5)
        self.assertTrue(all(b - a >= 9000 for a, b in zip(times, times[1:])))

    def test_no_beacon_no_radio(self):
        chip = Chip()
        run(chip, 30, every=0)
        self.assertEqual(chip.resets, [])

    def test_broken_chips(self):
        for fault in ("dead", "stuck_busy", "never_done"):
            chip = Chip()

            def before(ms):
                setattr(chip, fault, ms < 25000)
            r = run(chip, 60, before=before)
            self.assertEqual((r.sent, r.failed), (3, 3), fault)
        chip = Chip()
        chip.pll_fault = 0x40
        r = run(chip, 30)
        self.assertEqual((chip.packets, r.failed), ([], 3))

    def test_chip_that_restarts_during_a_packet(self):
        chip = Chip()

        def before(ms):
            if ms == 10300:
                chip.reset(ms)
        r = run(chip, 40, before=before)
        self.assertEqual((r.sent, r.failed), (3, 1))

    def test_damaged_bytes_never_change_the_beacon_unnoticed(self):
        rng = random.Random(1)

        def damage(out, back):
            noisy = lambda d: d and bytes(x ^ (1 << rng.randrange(8) if rng.random() < 0.0005 else 0) for x in d)
            return noisy(out), noisy(back)

        class Loose(Chip):
            def transfer(self, data, t):
                try:
                    return super().transfer(data, t)
                except (KeyError, IndexError):                         # an address or setting that does not exist
                    self.result = 5
                    return bytes([0xAA] + [0x2A] * (len(data) - 1))

        chip = Loose()
        r = run(chip, 1500, damage=damage)
        self.assertGreater(r.sent, 100)
        self.assertGreater(r.failed, 3)
        wrong = [p for p in chip.packets if len(beacon.decode(p["data"])[0]) != 1]
        self.assertEqual(wrong, [])
        off = [p for p in chip.packets if abs(p["hz"] - HZ) > 1 or p["power"] != -1]
        print(f"\n{r.sent} sent, {r.failed} failed, {len(off)} with a damaged frequency or power", file=sys.stderr)

    def test_clock_wraps(self):
        self.assertEqual(run(Chip(), 60, start=2**32 - 25000).sent, 6)


if __name__ == "__main__":
    unittest.main()
