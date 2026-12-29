"""Test the satellite message code against a simulated modem.   python test_satellite.py [cc|clang|gcc]

The simulated modem follows the maker's documents. It is not a real one.
"""
import copy
import ctypes as C
import pathlib
import random
import subprocess
import sys
import tempfile
import unittest

here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1] / "ground"))
import beacon  # noqa: E402
import seal  # noqa: E402

CC = sys.argv.pop() if sys.argv[-1] in ("cc", "clang", "gcc") else "cc"
folder = tempfile.TemporaryDirectory()
lib_path = pathlib.Path(folder.name, "sat.so")
subprocess.run([CC, "-std=c99", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined", "-fsanitize-trap=undefined", "-shared", "-fPIC",
                str(here / "satellite.c"), "-o", str(lib_path)], check=True)
lib = C.CDLL(str(lib_path))


class Modem:
    """Answers one command at a time. `outcomes` holds the status of each session, then 0 for ever."""

    def __init__(self, outcomes=(), echo=True, dead=False, session_s=25):
        self.outcomes, self.echo, self.dead, self.session_s = list(outcomes), echo, dead, session_s
        self.text, self.want, self.data, self.data_at = b"", 0, b"", 0
        self.stored, self.received, self.sessions, self.replies = None, [], [], []
        self.damage = None

    def write(self, data, t):
        if self.dead:
            return
        for x in data:
            if self.want:
                self.data += bytes([x])
                self.data_at = self.data_at or t
                if len(self.data) == self.want:
                    message, check = self.data[:-2], int.from_bytes(self.data[-2:], "big")
                    good = check == sum(message) & 0xFFFF and message != self.damage
                    if good:
                        self.stored = message
                    self.want, self.data = 0, b""
                    self.reply(t, b"\r\n0\r\n\r\nOK\r\n" if good else b"\r\n2\r\n\r\nOK\r\n")
            elif x == 13:
                command, self.text = self.text, b""
                if self.echo:
                    self.reply(t, command + b"\r")
                self.command(command, t)
            else:
                self.text += bytes([x])

    def command(self, c, t):
        if c in (b"AT&K0", b"AT+SBDMTA=0"):
            self.reply(t, b"\r\nOK\r\n")
        elif c.startswith(b"AT+SBDWB=") and c[9:].isdigit():
            self.want, self.data_at = int(c[9:]) + 2, t
            self.reply(t, b"READY\r\n")
        elif c == b"AT+SBDIX":
            status = self.outcomes.pop(0) if self.outcomes else 0
            self.sessions.append((t, status))
            if status is None:
                return                                    # never answers
            if status <= 4:
                self.received.append((t, self.stored))
            self.reply(t + self.session_s * 1000, b"\r\n+SBDIX: %d, %d, 0, 0, 0, 0\r\n\r\nOK\r\n" % (status, len(self.sessions)))
        else:
            self.reply(t, b"\r\nERROR\r\n")

    def reply(self, t, data):
        self.replies.append((t + 50, data))

    def read(self, t):
        if self.want and t - self.data_at > 60000:
            self.want, self.data = 0, b""
            self.reply(t, b"\r\n1\r\n")
        out = b"".join(d for at, d in self.replies if at <= t)
        self.replies = [r for r in self.replies if r[0] > t]
        return out


def packet(counter, alt_m=1000.0, fix=True, key=None):
    b = beacon.Beacon(valid=beacon.FIX if fix else 0, counter=counter, time=100, lat_e7=1, lon_e7=2, alt_cm=round(alt_m * 100))
    return seal.close(key, b) if key else beacon.encode(b)


def fly(modem, minutes, altitude=lambda s: 1000.0, start=0, have_beacon=True, first_fix=0, key=lambda ms: None):
    """key(ms): the key with which the beacon of that moment is sealed, or None."""
    s, out = C.create_string_buffer(256), C.create_string_buffer(52)
    lib.satellite_init(s, C.c_uint32(start))
    newest = None
    for ms in range(0, int(minutes * 60000), 100):
        now = C.c_uint32((start + ms) & 0xFFFFFFFF)
        if have_beacon and ms % 10000 == 0:
            newest = packet(ms // 10000, altitude(ms / 1000), ms / 1000 >= first_fix, key(ms))
        for x in modem.read(ms):
            lib.satellite_byte(s, C.c_uint8(x), now)
        n = lib.satellite_poll(s, newest, now, out)
        modem.write(out.raw[:n], ms)
    return modem


def run(s, modem, newest, t, end):
    """The same for a memory that is already in use, with fewer looks at it in a pause. Its state comes first in it, and 0 is a pause."""
    out = C.create_string_buffer(52)
    while t < end:
        for x in modem.read(t):
            lib.satellite_byte(s, C.c_uint8(x), C.c_uint32(t))
        n = lib.satellite_poll(s, newest, C.c_uint32(t), out)
        modem.write(out.raw[:n], t)
        t += 1000 if s.raw[0] else 10_000
    return t


def gaps(times):
    return [round((b - a) / 1000) for a, b in zip(times, times[1:])]


class Satellite(unittest.TestCase):
    def test_sends_the_newest_beacon_whole(self):
        for echo in (True, False):
            m = fly(Modem(echo=echo), 60)
            self.assertGreaterEqual(len(m.received), 10)
            for t, data in m.received:
                (b,), skipped = beacon.decode(data)
                self.assertEqual(skipped, 0)
                self.assertLessEqual(t / 10000 - b.counter, 1.1)
            self.assertTrue(all(300 <= g <= 330 for g in gaps([t for t, _ in m.received])))

    def test_sends_a_beacon_with_its_seal(self):
        """All 50 bytes: the modem is told how many come. One message still costs one credit, which pays for 50."""
        key = bytes(range(16))
        m = fly(Modem(), 60, key=lambda ms: key)
        self.assertGreaterEqual(len(m.received), 10)
        for t, data in m.received:
            self.assertEqual((len(data), seal.proven(key, data)), (50, True))
            self.assertLessEqual(t / 10000 - beacon.decode(data)[0][0].counter, 1.1)
        self.assertTrue(all(300 <= g <= 330 for g in gaps([t for t, _ in m.received])))

    def test_seals_that_come_or_go_between_two_steps(self):
        """The payload loses its key, or has it back, or has no beacon, after the modem was told how many bytes come. Then it gets none of
        them, and what it waits for is over when the next try has failed. Each message is whole, and the first is late by 3 minutes
        at most."""
        key, late, silent = bytes(range(16)), set(), set()
        for change in range(29_500, 31_500, 100):
            for before, after in (key, None), (None, key), (key, 0):
                s, out, m = C.create_string_buffer(256), C.create_string_buffer(52), Modem()
                lib.satellite_init(s, C.c_uint32(0))
                for ms in range(0, 360_000 if after != 0 else 60_000, 100):
                    for x in m.read(ms):
                        lib.satellite_byte(s, C.c_uint8(x), C.c_uint32(ms))
                    now = before if ms < change else after
                    n = lib.satellite_poll(s, packet(0, key=now) if now != 0 else None, C.c_uint32(ms), out)
                    if n > 40:                                          # no command is so long
                        self.assertEqual(n, m.want)
                    m.write(out.raw[:n], ms)
                self.assertEqual([len(beacon.decode(data)[0]) for _, data in m.received if len(data) in (45, 50)], [1] * len(m.received))
                if after == 0:
                    silent.add(bool(m.received))
                else:
                    late.add(m.received[0][0] > 40_000)
                    self.assertLess(m.received[0][0], 240_000)
        self.assertEqual((late, silent), ({False, True}, {False, True}))

    def test_sends_more_often_above_25_km(self):
        m = fly(Modem(), 60, altitude=lambda s: 26000.0)
        self.assertTrue(all(120 <= g <= 150 for g in gaps([t for t, _ in m.received])))

    def test_the_first_message_waits_for_a_position(self):
        """For half a minute at most. If there is still none, a second message follows soon, but only once."""
        for first_fix, first, placed in (0, 30, True), (40, 40, True), (60, 60, True), (70, 60, False), (10**6, 60, False):
            with self.subTest(first_fix):
                m = fly(Modem(), 30, first_fix=first_fix)
                self.assertTrue(first <= m.received[0][0] / 1000 <= first + 5, m.received[0])
                self.assertEqual([bool(beacon.decode(data)[0][0].valid & beacon.FIX) for _, data in m.received],
                                 [placed] + [first_fix < 1000] * (len(m.received) - 1))
                g = gaps([t for t, _ in m.received])
                self.assertTrue((300 <= g[0] <= 330 if placed else 80 <= g[0] <= 90) and all(300 <= x <= 330 for x in g[1:]), g)

    def test_waits_after_failures(self):
        m = fly(Modem([32, 18, 13, 17, 32, 32]), 60)
        g = gaps([t for t, _ in m.sessions])
        self.assertTrue(all(30 <= x <= 90 for x in g[:4]), g)
        self.assertTrue(all(300 <= x <= 360 for x in g[4:6]), g)
        self.assertGreater(len(m.received), 3)

    def test_waits_three_minutes_when_told(self):
        m = fly(Modem([36]), 10)
        self.assertGreaterEqual(gaps([t for t, _ in m.sessions])[0], 180)

    def test_session_that_never_answers(self):
        m = fly(Modem([None, None]), 20)
        self.assertGreater(len(m.received), 1)

    def test_statuses(self):
        for status in range(0, 66):
            m = fly(Modem([status]), 4)
            again = [t for t, _ in m.sessions[1:]]
            self.assertEqual(bool(again), status > 4 and status != 36, status)

    def test_dead_modem_and_no_beacon(self):
        m = Modem(dead=True)
        fly(m, 30)
        self.assertEqual(m.sessions, [])
        self.assertEqual(fly(Modem(), 10, have_beacon=False).sessions, [])

    def test_modem_left_waiting_for_data(self):
        m = Modem()
        m.want = 47                                       # as after a restart in the middle of a message
        self.assertGreater(len(fly(m, 20).received), 1)

    def test_lost_and_damaged_bytes_never_send_a_wrong_message(self):
        rng = random.Random(1)

        class Noisy(Modem):
            def write(self, data, t):
                super().write(bytes(x ^ (rng.randrange(1, 256) if rng.random() < 0.005 else 0) for x in data if rng.random() > 0.005), t)

            def read(self, t):
                return bytes(x for x in super().read(t) if rng.random() > 0.01)

        m = fly(Noisy(), 600)
        self.assertGreater(len(m.received), 40)
        wrong = [d for _, d in m.received if d is None or len(beacon.decode(d)[0]) != 1]
        self.assertEqual(wrong, [])

    def test_limit_on_paid_messages(self):
        m = fly(Modem(session_s=1), 60 * 34, altitude=lambda s: 26000.0)
        self.assertEqual(len(m.received), 150)
        self.assertTrue(all(g >= 1800 for g in gaps([t for t, _ in m.received])[100:]))

    def test_a_flipped_bit_does_not_end_the_messages(self):
        """Each bit of this code's memory in turn is wrong at three moments: between the first messages, in the middle of one, and after
        two hours. In the next 65 minutes at least eight messages arrive, and hardly more than usual."""
        s, newest, fill, modem = C.create_string_buffer(b"\xaa" * 512, 512), packet(1), b"\xaa" * 512, Modem()
        lib.satellite_init(s, C.c_uint32(0))
        size = s.raw.index(b"\xaa" * 16)                    # it clears all of its own memory
        for until in 400_000, 720_000, 7_060_000:
            t = run(s, modem, newest, 0 if until == 400_000 else t, until)
            self.assertEqual(s.raw[0] == 0, until != 720_000)
            before, usual = int.from_bytes(s.raw[:size], "little"), len(modem.received)
            for bit in range(8 * size):
                C.memmove(s, (before ^ 1 << bit).to_bytes(size, "little") + fill, 512)
                m = copy.deepcopy(modem)
                run(s, m, newest, t, t + 65 * 60_000)
                self.assertEqual(s.raw[size:], fill[size:], f"byte {bit // 8}, bit {bit % 8}")
                self.assertTrue(8 <= len(m.received) - usual <= 15, (f"byte {bit // 8}, bit {bit % 8}", len(m.received) - usual, until))
            C.memmove(s, before.to_bytes(size, "little") + fill, 512)

    def test_a_flipped_bit_costs_at_most_128_messages_more(self):
        """After the last of the 150 paid ones, each bit in turn is wrong. A lower count brings messages back, and a wrong state one."""
        s, newest, modem = C.create_string_buffer(256), packet(1, 26000.0), Modem(session_s=1)
        lib.satellite_init(s, C.c_uint32(0))
        t = run(s, modem, newest, 0, 34 * 3_600_000)
        before, more = s.raw, []
        self.assertEqual(len(modem.received), 150)
        for bit in range(8 * len(before)):
            C.memmove(s, (int.from_bytes(before, "little") ^ 1 << bit).to_bytes(len(before), "little"), len(before))
            m = copy.deepcopy(modem)
            now = run(s, m, newest, t, t + 35 * 60_000)
            if len(m.received) > 150:
                run(s, m, newest, now, now + 34 * 3_600_000)
            more.append(len(m.received) - 150)
        # 150 = 128 + 16 + 4 + 2, and it is kept twice. Three bits make another state out of the pause
        self.assertEqual(sorted(n for n in more if n), [1, 1, 1, 2, 2, 4, 4, 16, 16, 128, 128])

    def test_clock_wraps(self):
        self.assertGreaterEqual(len(fly(Modem(), 30, start=2**32 - 600000).received), 5)


if __name__ == "__main__":
    unittest.main()
