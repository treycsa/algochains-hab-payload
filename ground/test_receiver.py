"""Test the receiver against a simulated SX1276 chip.   python -m unittest test_receiver   (from this folder)

The simulated chip follows the datasheet, revision 7, and the errata note. It is not a real one, so these tests
show only that the settings agree on paper.
"""
import contextlib
import csv
import ctypes as C
import io
import os
import pathlib
import re
import shutil
import signal
import sys
import tempfile
import types
import unittest
from unittest import mock

import beacon
import logs
import receiver
import seal
from beacon import FIX, Beacon
from stats import summarise_beacons

SUPERVISOR = pathlib.Path(__file__).resolve().parents[1] / "firmware" / "supervisor"
HEADER = "time,result,size,rssi_dbm,snr_db,offset_hz,data"
HZ, TOLERANCE_HZ, NOON = 915_000_000, 60_000, 1_800_014_400          # errata 2.2: SF10 to SF12 at 500 kHz
FLIGHT = dict(sf=12, khz=500, coding=1, implicit=0, slow=0, inverted=0, sync=0x12, preamble=8)     # how radio.c sends
# One setting wrong in each: 250 kHz, coding 4/6, no header, SF11, preamble, low data rate, inverted, public network.
WRONG = (0x1D, 0x82), (0x1D, 0x94), (0x1D, 0x93), (0x1E, 0xB4), (0x21, 9), (0x26, 0x0C), (0x33, 0x67), (0x39, 0x34)


class Chip:
    """Stops the test on anything that could transmit, and on what the datasheet forbids or leaves open."""

    now, busy = NOON, 0                                    # the test's clock, and when the last mode change or calibration was over
    RESET = {0x01: 0x09, 0x06: 0x6C, 0x07: 0x80, 0x0C: 0x20, 0x0E: 0x80, 0x1D: 0x72, 0x1E: 0x70, 0x1F: 0x64, 0x21: 0x08, 0x22: 0x01,
             0x23: 0xFF, 0x2F: 0x20, 0x31: 0xC3, 0x33: 0x26, 0x36: 0x20, 0x37: 0x0A, 0x39: 0x12, 0x3A: 0x20, 0x3B: 0x1D, 0x42: 0x12}

    def __init__(self, strict=False):
        self.strict, self.idle, self.at = strict, 0, {}
        self.power_on()

    def power_on(self):
        self.there, self.r, self.fifo, self.next, self.pointer = True, bytearray(0x80), bytearray(256), 0, 0
        self.tuned = self.calibrated = 434e6               # 2.1.3.8
        for a, x in self.RESET.items():
            self.r[a] = x

    def transfer(self, data):
        if not self.there:
            if self.idle is None:
                raise TimeoutError                         # the kernel's own error
            return bytes([self.idle] * len(data))
        assert self.now > self.busy, "too soon after a mode change or a calibration"
        a, back = data[0] & 0x7F, [0]
        for x in data[1:]:
            back.append(self.write(a, x) if data[0] & 0x80 else self.read(a))
            a += a > 0                                     # SPI Interface: a burst goes on to the next register, but stays at the FIFO
        return bytes(back)

    def read(self, a):
        if a in self.at:
            self.at.pop(a)()                               # something happens at this very moment
        if a == 0x00:
            assert self.r[0x01] & 7, "the FIFO is closed in sleep"
            assert self.pointer < 256, "the datasheet does not say what a burst does after address 255"
            self.pointer += 1
            return self.fifo[self.pointer - 1]
        if 0x0D <= a <= 0x3F and not self.r[0x01] & 0x80:
            return 0xFF                                    # registers of the other mode, whatever they hold
        return 0xC0 | self.r[a] & 0x1F if a == 0x0C else self.r[a]          # RegLna shows the gain that the AGC has chosen

    def write(self, a, x):
        mode = self.r[0x01] & 7
        assert a not in (0x00, 0x09, 0x0A, 0x0B, 0x4D), "the FIFO and the power amplifier are for sending"
        if a == 0x01:
            assert x & 7 not in (2, 3, 7), "2 and 3 are for sending, 7 looks for activity"
            if (x ^ self.r[a]) & 0x80 and mode:            # "ignored" outside sleep: the whole write, or only this bit
                x = self.r[a] if self.strict else x ^ 0x80
            if x & 7 == 5 and mode != 5:
                assert self.calibrated == self.tuned, "a calibration holds for one frequency (2.1.3.8)"
                self.next = self.r[0x0F]
            self.r[a], self.busy = x, self.now
        elif 0x0D <= a <= 0x3F and not self.r[0x01] & 0x80:            # goes to the other mode's registers
            assert a != 0x36 or x < 0x80, "starts the sequencer, which can send (2.1.8)"
            if a == 0x3B and x & 0xC0 == 0x40 and mode == 1:           # RegImageCal: now, and never by itself
                self.calibrated, self.busy = self.tuned, self.now + 0.01
        elif a == 0x3A and self.r[0x36] & 1:
            pass                                           # errata 2.1: with 0x36 at 3 the chip chooses this one itself
        elif a == 0x0D:
            self.pointer = x
        elif a == 0x12:
            self.r[a] &= ~x & 0xFF
        else:
            assert mode < 2, "settings may only change in sleep and standby"
            self.r[a] = x
            if a == 0x08:                                  # only now the chip takes over all three bytes (3.3.3)
                self.tuned = int.from_bytes(self.r[0x06:0x09], "big") * 32e6 / 2**19
        return 0

    def receive(self, data, hz=HZ, checksum=1, damaged=0, snr=20, rssi=40, fei=None, **sender):
        """A packet that was on the air for the last 494 ms. The chip takes it only if it has listened all that time and its own
        registers agree with the sender's settings."""
        r = self.r
        own = dict(sf=r[0x1E] >> 4, khz={7: 125, 8: 250, 9: 500}.get(r[0x1D] >> 4), coding=r[0x1D] >> 1 & 7, implicit=r[0x1D] & 1,
                   slow=r[0x26] >> 3 & 1, inverted=r[0x33] >> 6 & 1, sync=r[0x39], preamble=r[0x20] << 8 | r[0x21])
        if (r[0x01] != 0x85 or self.now - self.busy < 0.494 or own != {**FLIGHT, **sender} or abs(self.tuned - hz) > TOLERANCE_HZ
                or len(data) > r[0x23]):
            return
        fei = round((self.tuned - hz) * 32e6 / 2**24) if fei is None else fei
        r[0x28:0x2B] = (0xF00000 | fei & 0xFFFFF).to_bytes(3, "big")         # the top 4 bits are reserved
        r[0x10], r[0x13], r[0x19], r[0x1A], r[0x1C] = self.next, len(data), snr & 0xFF, rssi, checksum << 6
        r[0x12] |= (0x50 | (damaged and checksum) << 5) & ~r[0x11]              # no checksum, no error flag
        for x in data:
            self.fifo[self.next] = x
            self.next = (self.next + 1) % 256


class Transfer(C.Structure):                               # struct spi_ioc_transfer in linux/spi/spidev.h
    _fields_ = [("tx_buf", C.c_uint64), ("rx_buf", C.c_uint64), ("len", C.c_uint32), ("speed_hz", C.c_uint32),
                ("delay_usecs", C.c_uint16), ("bits_per_word", C.c_uint8), ("cs_change", C.c_uint8), ("tx_nbits", C.c_uint8),
                ("rx_nbits", C.c_uint8), ("word_delay_usecs", C.c_uint8), ("pad", C.c_uint8)]


def iow(number, size):                                     # _IOW('k', number, size) in asm-generic/ioctl.h
    return 1 << 30 | size << 16 | ord("k") << 8 | number


def packet(counter=7, **fields):
    return beacon.encode(Beacon(counter=counter, **fields))


def sealed(counter=7, **fields):
    """The same beacon with a seal. The key is made up here: no flight has it."""
    return seal.close(bytes(range(16)), Beacon(counter=counter, **fields))


def results(rows):
    return [row["result"] for row in rows]


def nothing():
    pass


class Receiver(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(signal.signal, signal.SIGINT, signal.getsignal(signal.SIGINT))
        self.name, self.chip = os.path.join(folder.name, "flight"), Chip()

    def hear(self, *args, **sent):
        return lambda: self.chip.receive(*args, **sent)

    def file(self, end):
        with open(self.name + end, "rb") as f:
            return f.read()

    def sizes(self):
        return {path: os.path.getsize(path) for path in (self.name + ".bin", self.name + ".csv") if os.path.exists(path)}

    def run_program(self, *events, hz=HZ, every=4):
        """Run the whole program on the simulated chip through a stand-in for the kernel. The events come 4 s apart, so that the
        settings are checked between them, and Ctrl-C comes after the last. Returns the rows of the log."""
        events = iter([*events, lambda: signal.raise_signal(signal.SIGINT)])
        self.ioctls, self.times, synced, said, due = [], [], self.sizes(), io.StringIO(), self.chip.now + every

        def ioctl(fd, request, data):
            self.ioctls.append((request, bytes(data)))
            if len(self.ioctls) == 1:
                return self.assertEqual((fd, request, bytes(data)), (99, iow(1, 1), b"\0"))         # SPI_IOC_WR_MODE, mode 0
            t = Transfer.from_buffer_copy(data)
            self.assertEqual((fd, request, t.bits_per_word, t.cs_change), (99, iow(0, 32), 8, 0))   # SPI_IOC_MESSAGE(1)
            C.memmove(t.rx_buf, self.chip.transfer(C.string_at(t.tx_buf, t.len)), t.len)

        def fsync(fd):
            synced.update((path, os.fstat(fd).st_size) for path in self.sizes() if os.path.samestat(os.fstat(fd), os.stat(path)))

        def sleep(seconds):
            nonlocal due
            for path, size in self.sizes().items():
                self.assertEqual(synced.get(path, 0), size, "waits while bytes are not on the disk")
            self.chip.now += seconds
            if self.chip.now >= due:
                due += every
                self.times.append(f"{self.chip.now:.3f}")
                next(events)()

        with (mock.patch.dict(sys.modules, fcntl=types.SimpleNamespace(ioctl=ioctl)), mock.patch("os.open", return_value=99) as opened,
              mock.patch("time.sleep", sleep), mock.patch("time.time", lambda: self.chip.now), mock.patch("os.fsync", fsync),
              mock.patch("sys.argv", ["receiver.py", "--hz", str(hz), self.name]), contextlib.redirect_stdout(said)):
            receiver.main()
        opened.assert_called_once_with("/dev/spidev0.1", os.O_RDWR)
        self.assertFalse(self.chip.there and self.chip.r[0x01] & 7, "the chip is not asleep")
        self.said = said.getvalue().splitlines()
        return list(csv.DictReader(io.StringIO(self.file(".csv").decode())))

    def test_beacons_are_logged_printed_and_shown_by_the_dashboard(self):
        first, second = packet(7, valid=FIX, alt_cm=3_001_249), packet(10)
        start, one, two, stop = (row["time"] for row in self.run_program(self.hear(first), self.hear(second, snr=-81, fei=-1000)))
        self.assertEqual([one, two], self.times[:2])
        self.assertEqual(self.file(".csv").decode(), f"{HEADER}\n{start},start,,,,,\n{one},good,45,-117,5,0,{first.hex()}\n"
                                                     f"{two},good,45,-137.25,-20.25,-524,{second.hex()}\n{stop},stop,,,,,\n")
        self.assertEqual(self.said, ["12:00:00 UTC  start  the radio chip is set up",
                                     "12:00:04 UTC  beacon 7  30012 m  -117 dBm  SNR 5 dB  offset 0 Hz  missed 0",
                                     "12:00:08 UTC  beacon 10  no fix  -137.25 dBm  SNR -20.25 dB  offset -524 Hz  missed 2",
                                     "12:00:12 UTC  stop"])
        s = summarise_beacons(self.file(".bin"))
        self.assertEqual((s["received"], s["lost"], s["bad_bytes"], self.file(".bin")), (2, 2, 0, first + second))

    def test_only_a_whole_beacon_with_a_good_checksum_is_accepted(self):
        good = packet()
        for case, result, data, sent in (("good", "good", good, {}), ("bad checksum", "bad_crc", good, dict(damaged=1)),
                                         ("no checksum", "no_crc", good, dict(checksum=0)),
                                         ("no checksum, damaged", "no_crc", good[:-1], dict(checksum=0, damaged=1)),
                                         ("not a beacon", "not_ours", b"hello", {}), ("nothing in it", "not_ours", b"", {}),
                                         ("the longest", "not_ours", bytes(range(255)), {}),
                                         ("wrong inside", "not_ours", good[:9] + b"\1" + good[10:], {}),
                                         ("extra bytes", "not_ours", good + b"\xa5", {}), ("two beacons", "not_ours", good * 2, {})):
            with self.subTest(case):
                self.setUp()
                rows = self.run_program(self.hear(data, **sent), self.hear(packet(8)))
                self.assertEqual(results(rows), ["start", result, "good", "stop"])         # and nothing of the first sticks to the second
                self.assertEqual((rows[1]["size"], rows[1]["data"], rows[1]["rssi_dbm"]), (str(len(data)), data.hex(), "-117"))
                self.assertEqual(self.file(".bin"), (good if result == "good" else b"") + packet(8))
                self.assertIn("beacon 7" if result == "good" else result, self.said[1])

    def test_a_beacon_with_a_seal_is_taken_whole(self):
        """50 bytes: version 02, the seal after what the beacon says, the checksum of both. Nobody here has the key of the flight, so
        the seal is kept and not judged. With a byte missing, a byte more or one flipped bit in the seal it is not ours, and
        neither is a beacon without a seal that five bytes follow. The crew's pages read the log with both kinds as three beacons."""
        good = sealed()
        for case, result, data in (("sealed", "good", good), ("no checksum", "not_ours", good[:48]), ("two", "not_ours", good * 2),
                                   ("a byte short", "not_ours", good[:49]), ("a byte more", "not_ours", good + b"\0"),
                                   ("a flipped bit in the seal", "not_ours", good[:45] + bytes([good[45] ^ 8]) + good[46:]),
                                   ("five bytes after a beacon without a seal", "not_ours", packet() + good[43:48])):
            with self.subTest(case):
                self.setUp()
                rows = self.run_program(self.hear(data), self.hear(packet(8)))
                self.assertEqual(results(rows), ["start", result, "good", "stop"])
                self.assertEqual((rows[1]["size"], rows[1]["data"]), (str(len(data)), data.hex()))
                self.assertEqual(self.file(".bin"), (data if result == "good" else b"") + packet(8))
                self.assertIn("beacon 7" if result == "good" else result, self.said[1])
        self.setUp()
        self.run_program(self.hear(good), self.hear(packet(8)), self.hear(sealed(9)))
        s = summarise_beacons(self.file(".bin"))
        self.assertEqual((s["received"], s["lost"], s["bad_bytes"], self.file(".bin")), (3, 0, 0, good + packet(8) + sealed(9)))
        log = logs.Log(self.name + ".csv")
        self.assertEqual((log.wrong, log.broken, [b.counter for _, b in log.runs[0].rows if b]), (0, 0, [7, 8, 9]))

    def test_packets_quickly_after_each_other(self):
        def half():
            self.chip.r[0x12] |= 0x10                      # ValidHeader: a packet is on its way, not here yet

        def two():                                         # one ends in the middle of the next status read, one while that is fetched
            self.chip.at[0x12] = self.hear(packet(2))
            self.chip.at[0x00] = self.hear(packet(3))
        self.assertEqual(results(self.run_program(half, self.hear(packet(1)), two)), ["start", "good", "good", "good", "stop"])
        self.assertEqual(self.file(".bin"), packet(1) + packet(2) + packet(3))

    def test_packet_that_runs_past_the_end_of_the_buffer(self):
        def arrive(at):
            self.chip.next = at
            self.chip.receive(packet(at))
        self.run_program(*[lambda at=at: arrive(at) for at in range(256)], every=0.7)
        self.assertEqual(self.file(".bin"), b"".join(map(packet, range(256))))

    def test_strength_snr_and_offset(self):
        for sent, dbm, db, hz in ((dict(rssi=40, snr=40), -117, 10, 0), (dict(rssi=40, snr=0), -117, 0, 0),           # 3.5.5
                                  (dict(rssi=40, snr=-1), -117.25, -0.25, 0), (dict(rssi=17, snr=-88), -162, -22, 0),
                                  (dict(fei=1), -117, 5, 1), (dict(fei=-1), -117, 5, -1), (dict(fei=100_000), -117, 5, 52_429),    # 4.1.5
                                  (dict(fei=-100_000), -117, 5, -52_429), (dict(fei=2**19 - 1), -117, 5, 274_877),
                                  (dict(fei=-(2**19)), -117, 5, -274_878)):
            with self.subTest(sent):
                self.setUp()
                row = self.run_program(self.hear(packet(), **sent))[1]
                self.assertEqual((float(row["rssi_dbm"]), float(row["snr_db"]), row["offset_hz"]), (dbm, db, str(hz)))

    def test_power_dip_or_any_changed_setting_while_listening(self):
        def flip(a):
            self.chip.r[a] ^= 1
        events = [self.chip.power_on] + [lambda a=a: flip(a) for a in (0x01, 0x06, 0x07, 0x08, *receiver.SETTINGS)]
        rows = self.run_program(*[e for event in events for e in (event, self.hear(packet()))])
        self.assertEqual(results(rows), ["start"] + ["restart", "good"] * len(events) + ["stop"])

    def test_chip_that_does_not_answer_is_reported_once_and_tried_again(self):
        def answers(yes):
            return lambda: setattr(self.chip, "there", yes)
        for idle in (0x00, 0xFF, None):
            with self.subTest(idle):
                self.setUp()
                self.chip.idle, self.chip.there = idle, False
                rows = self.run_program(nothing, nothing, self.chip.power_on, self.hear(packet()), answers(False), nothing, answers(True),
                                        self.hear(packet()))
                self.assertEqual(results(rows), ["start", "restart", "good", "restart", "good", "stop"])
                self.assertEqual(sum("does not answer" in line for line in self.said), 2)
        with mock.patch.dict(Chip.RESET, {0x42: 0x22}):    # another chip of the family
            self.setUp()
            self.assertEqual(results(self.run_program(nothing, nothing)), ["start", "stop"])
        self.assertEqual(sum("does not answer" in line for line in self.said), 1)

    def test_setting_that_never_takes_is_reported_and_costs_no_beacons(self):
        def lose_another():
            self.chip.r[0x39] = 0x34
        def cure():
            self.chip.write = write
            self.chip.power_on()
        write, beacons = self.chip.write, [self.hear(packet(n)) for n in range(20)]
        self.chip.write = lambda a, x: a != 0x3A and write(a, x)
        rows = self.run_program(*beacons, lose_another, nothing, nothing, *beacons, cure, *[nothing] * 6, every=1.3)
        self.assertEqual(results(rows), ["start", *["good"] * 2, "restart", *["good"] * 18, "restart", *["good"] * 20, "restart", "stop"])
        self.assertEqual(sum("0x3a" in line for line in self.said), 3)

    def test_setting_that_is_lost_is_written_until_a_beacon_is_heard(self):
        write, self.chip.r[0x39] = self.chip.write, 0x34   # another program's sync word, so that others' packets do come in
        self.chip.write = lambda a, x: a != 0x39 and write(a, x)
        rows = self.run_program(self.hear(b"hello", sync=0x34), lambda: setattr(self.chip, "write", write), self.hear(packet()))
        self.assertEqual(results(rows), ["start", "restart", "not_ours", "restart", "restart", "good", "stop"])

    def test_works_whatever_another_program_left_in_the_chip(self):
        for strict in (False, True):
            for mode in (0x09, 0x0D, 0x08, 0x80, 0x81, 0x85):
                with self.subTest(mode=mode, strict=strict):
                    self.setUp()
                    self.chip = Chip(strict)
                    self.chip.r[0x02:0x40] = b"\x55" * 0x3E
                    self.chip.r[0x01] = mode
                    self.assertEqual(results(self.run_program(self.hear(packet()))), ["start", "good", "stop"])
                    # What the simulated chip does not use, or not every bit of: gain, buffer, hopping, clock correction, the errata.
                    wanted = {0x0C: 0x23, 0x0F: 0, 0x11: 0, 0x1E: 0xC4, 0x23: 0xFF, 0x24: 0, 0x26: 0x04, 0x27: 0, 0x31: 0xC3, 0x33: 0x27,
                              0x36: 0x02, 0x37: 0x0A, 0x3A: 0x64, 0x3B: 0x1D}
                    self.assertEqual({a: self.chip.r[a] for a in wanted}, wanted)

    def check_that_every_setting_counts(self, tuned, **sent):
        cases = [(0, {}, 1), (-59_900, {}, 1), (59_900, {}, 1), (-60_100, {}, 0), (60_100, {}, 0)] + [(0, {a: x}, 0) for a, x in WRONG]
        for off, change, heard in cases:
            with self.subTest(off=off, change=change), mock.patch.dict(receiver.SETTINGS, change):
                self.setUp()
                self.assertEqual(results(self.run_program(self.hear(**sent), hz=tuned + off)), ["start"] + ["good"] * heard + ["stop"])

    def test_one_wrong_setting_and_nothing_is_heard(self):
        self.check_that_every_setting_counts(HZ, data=packet())

    @unittest.skipUnless(shutil.which("cc"), "no C compiler here to build the flight code with")
    def test_beacons_from_the_real_flight_code(self):
        with mock.patch.object(sys, "path", [str(SUPERVISOR), *sys.path]):
            import test_radio as flight
        sender, hz = flight.Chip(), 921_300_000
        flight.run(sender, 75, flight.Config(hz, 17, flight.NO_TCXO, 0))
        high, low, _, _, _, inverted = sender.set[0x8C]
        sync = {(0x14, 0x24): 0x12, (0x34, 0x44): 0x34}[sender.regs.get(0x0740, 0x14), sender.regs.get(0x0741, 0x24)]     # private, public
        air = [dict(data=p["data"], hz=p["hz"], checksum=p["crc"], sf=p["sf"], khz={4: 125, 5: 250, 6: 500}[p["bw"]],
                    coding=sender.set[0x8B][2], implicit=p["header"], slow=p["slow"], inverted=inverted, sync=sync,
                    preamble=high << 8 | low) for p in sender.packets]
        self.assertLessEqual(FLIGHT.items(), air[0].items())                       # so the other tests send as the flight code does
        rows = self.run_program(*[self.hear(**p) for p in air], hz=hz)
        self.assertEqual(results(rows), ["start"] + ["good"] * 8 + ["stop"])
        self.assertEqual(self.file(".bin"), b"".join(map(flight.packet, range(8))))
        self.assertLess(max(abs(int(row["offset_hz"])) for row in rows[1:-1]), 32)  # half of this chip's tuning step
        self.check_that_every_setting_counts(hz, **air[0])

    def test_starting_again_appends_and_drops_half_a_row(self):
        self.run_program(self.hear(packet(1)))
        with open(self.name + ".csv", "ab") as f:
            f.write(b"1800014400.700,good,45,-11")          # the power went in the middle of a row
        self.assertEqual(results(self.run_program(self.hear(packet(2)))), ["start", "good", "stop"] * 2)
        self.assertEqual((self.file(".csv").count(b"time"), self.file(".bin")), (1, packet(1) + packet(2)))

    def test_each_packet_is_in_the_files_before_the_next_is_awaited(self):
        def check(n):
            self.assertEqual((len(self.file(".bin")), self.file(".csv").count(b"\n")), (45 * n, 2 + n))
            self.chip.receive(packet(n))
        self.run_program(*[lambda n=n: check(n) for n in range(4)])

    def test_ctrl_c_in_the_middle_of_a_packet(self):
        def press():
            self.chip.receive(packet())
            self.chip.at[0x00] = lambda: signal.raise_signal(signal.SIGINT)
        self.assertEqual(results(self.run_program(press)), ["start", "good", "stop"])
        self.assertEqual(self.file(".bin"), packet())

    def test_spidev_structure_and_numbers(self):
        self.run_program(self.hear(packet()))
        self.assertEqual((C.sizeof(Transfer), iow(1, 1), iow(0, 32)), (32, 0x40016B01, 0x40206B00))
        for _, data in self.ioctls[1:]:
            t = Transfer.from_buffer_copy(data)
            self.assertTrue(t.tx_buf and t.rx_buf and t.len and 0 < t.speed_hz <= 10_000_000)        # table 11
            self.assertFalse(t.delay_usecs or t.tx_nbits or t.rx_nbits or t.word_delay_usecs or t.pad)
        with mock.patch.dict(sys.modules, fcntl=None), self.assertRaises(ImportError):
            receiver.open_spi()                            # needed only here, so the file itself imports on any computer

    def test_no_register_write_can_make_the_chip_send(self):
        sent = []
        radio = receiver.Radio(lambda data: sent.append(data) or data, HZ)
        for register in (0x01, 0x81, 0x36, 0xB6):          # the mode, and the sequencer that can change it. Bit 7 only marks a write
            for value in range(256):
                fine = value & 7 in (0, 1, 5) if register & 1 else value < 0x80
                with contextlib.nullcontext() if fine else self.assertRaises(ValueError):
                    radio.write(register, value)
        self.assertEqual(len(sent), 2 * 96 + 2 * 128)

    def test_frequency_is_required_and_kept_to_the_flight_codes_limits(self):
        low, high = (int(re.search(rf"RADIO_{end}_HZ +(\d+)u", (SUPERVISOR / "radio.h").read_text())[1]) for end in ("LOW", "HIGH"))
        for hz in (low, high):
            self.assertIn("start", results(self.run_program(hz=hz)))
        for args, code, words in (([self.name], 2, "--hz"), (["--hz", str(low - 1), self.name], 2, "903000000"),
                                  (["--hz", str(high + 1), self.name], 2, "927000000"), (["--help"], 0, "none has been chosen")):
            said = io.StringIO()
            with (self.subTest(args=args[:2]), mock.patch("sys.argv", ["receiver.py", *args]), contextlib.redirect_stdout(said),
                  contextlib.redirect_stderr(said), self.assertRaises(SystemExit) as end):
                receiver.main()
            self.assertEqual((end.exception.code, words in " ".join(said.getvalue().split())), (code, True))

    def test_spi_switched_off(self):
        error = FileNotFoundError(2, "No such file or directory", "/dev/spidev0.1")
        with (mock.patch.dict(sys.modules, fcntl=types.SimpleNamespace()), mock.patch("os.open", side_effect=error),
              mock.patch("sys.argv", ["receiver.py", "--hz", str(HZ), self.name]),
              self.assertRaisesRegex(SystemExit, "SPI switched on.*group spi")):
            receiver.main()


if __name__ == "__main__":
    unittest.main()
