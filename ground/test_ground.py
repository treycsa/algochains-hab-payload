"""python -m unittest test_ground   (from this folder)"""
import io
import json
import os
import pathlib
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

import beacon
from beacon import Beacon
from dashboard import Source, make_server
from packets import DROPPED, NO_INTERVAL, NO_PPS, Record, decode, encode
from simulate import capture, demo
from record import open_port, record
from stats import HZ, joined, summarise, summarise_beacons, write_csv


def stream(*records):
    return b"".join(encode(Record(*r)) for r in records)


class Ground(unittest.TestCase):
    def test_known_drift_comes_back(self):
        for ppm in (-20, 0, 3):
            s = summarise(capture(60, lambda t: ppm))
            self.assertAlmostEqual(s["ppm_now"], ppm, delta=0.1)
            self.assertEqual((s["received"], s["lost"], s["delivery_pct"], round(s["pps_pct"], 2)), (60, 0, 100, 100))

    def test_missed_pulses_are_averaged_not_misread(self):
        s = summarise(stream((0, 0, HZ, HZ), (0, 1, 4 * HZ + 36, 3 * HZ + 36)))
        self.assertAlmostEqual(s["ppm_now"], 1.0, places=3)

    def test_loss_gap_and_restart(self):
        s = summarise(stream((0, 5, 5 * HZ, HZ), (0, 9, 9 * HZ, HZ), (NO_INTERVAL, 0, 50, 0), (0, 1, 50 + HZ, HZ)))
        self.assertEqual((s["lost"], s["longest_gap_s"], s["restarts"], s["received"]), (3, 4.0, 1, 4))
        self.assertAlmostEqual(s["delivery_pct"], 400 / 7)

    def test_no_pps_is_not_a_clock_reading(self):
        s = summarise(stream((NO_PPS | NO_INTERVAL, 0, HZ, 0), (NO_PPS | NO_INTERVAL, 1, 2 * HZ, 0)))
        self.assertEqual((s["pps"], s["pps_pct"], s["ppm_now"], s["series"]), (0, 0, None, []))

    def test_noise_pulse_is_counted_not_plotted(self):
        s = summarise(stream((0, 0, HZ, HZ), (0, 1, HZ + 9_000_000, 9_000_000)))
        self.assertEqual((s["odd_intervals"], len(s["series"])), (1, 1))

    def test_a_count_that_does_not_fit_its_interval(self):
        """High up, radiation can flip one bit in the FPGA, and the packet still has a right checksum (docs/RADIATION.md). Some of
        these wrong intervals pass for a clock reading. The count beside them tells: from one record to the next it goes on by the
        interval. Where it does not, neither reading is used, and both count with the odd intervals."""
        good, tick = [(0, k, (k + 1) * HZ, HZ) for k in range(6)], round(1e6 / HZ, 4)
        for name, change, odd, errors in (("the interval, by one tick", (0, 3, 4 * HZ, HZ + 1), 2, {0}),
                                          ("the interval, by 341 ppm", (0, 3, 4 * HZ, HZ + 4096), 2, {0}),
                                          ("the count in the packet", (0, 3, 4 * HZ + 1024, HZ), 3, {0}),
                                          ("the first one's interval: nothing stands before it", (0, 0, HZ, HZ + 1), 0, {0, tick}),
                                          ("nothing", good[3], 0, {0})):
            s = summarise(stream(*(change if r[1] == change[1] else r for r in good)))
            self.assertEqual((s["odd_intervals"], len(s["series"]), {error for _, error in s["series"]}, s["received"], s["lost"],
                              s["restarts"]), (odd, 6 - odd, errors, 6, 0, 0), name)
        self.assertEqual(summarise(stream(*good[:3], (0, 3, 4 * HZ, HZ + 1)))["ppm_now"], 0)      # not the doubted one at the end
        # What looks the same and is in order: a packet is missing between them, or the one before is a heartbeat or the one after.
        for name, rows, readings in (("a packet between them is lost", [(0, 0, HZ, HZ), (0, 2, 3 * HZ, HZ)], 2),
                                     ("a heartbeat before it", [(0, 0, HZ, HZ), (NO_PPS | NO_INTERVAL, 1, 2 * HZ + HZ // 2, 0),
                                                                (0, 2, 4 * HZ, 3 * HZ)], 2),
                                     ("a heartbeat after it", [(0, 0, HZ, HZ), (0, 1, 2 * HZ, HZ),
                                                               (NO_PPS | NO_INTERVAL, 2, 3 * HZ + HZ // 2, 0)], 2)):
            s = summarise(stream(*rows))
            self.assertEqual((s["odd_intervals"], len(s["series"])), (0, readings), name)

    def test_joined_stops_at_the_heartbeat_limit(self):
        earlier = Record(0, 0, 0, 0)
        self.assertTrue(joined(earlier, Record(0, 1, 18_000_000 - 1, 18_000_000 - 1)))
        self.assertFalse(joined(earlier, Record(0, 1, 18_000_000, 18_000_000)))

    def test_a_dropped_earlier_pulse_is_still_compared(self):
        summary = summarise(stream((DROPPED, 0, HZ, HZ), (0, 1, 2 * HZ, HZ + 12)))
        self.assertEqual((summary["odd_intervals"], summary["series"]), (2, []))

    def test_a_flipped_bit_in_the_number_of_a_record(self):
        """The FPGA numbers its records. One flipped bit in that number looked like a million lost packets, or like a restart
        (docs/RADIATION.md). The count shows that one second went by and no pulse was missed. A real loss still counts."""
        for bit in 3, 20:
            for sign in 1, -1:
                first = 0 if sign > 0 else 1 << bit                      # so that the bit can rise, or fall
                rows = [(0, first + k + sign * (k > 2) * (1 << bit), (k + 1) * HZ, HZ) for k in range(6)]
                s = summarise(stream(*rows))
                self.assertEqual((s["lost"], s["restarts"], s["received"], s["delivery_pct"], s["elapsed_s"], s["longest_gap_s"]),
                                 (0, 0, 6, 100, 5.0, 1.0), (bit, sign))
        for name, rows, lost in (("two pulses are missed, and the heartbeat between is lost", [(0, 0, HZ, HZ), (0, 2, 4 * HZ, 3 * HZ)], 1),
                                 ("a pulse too many between them is lost", [(0, 0, HZ, HZ), (0, 2, 2 * HZ, HZ * 3 // 5)], 1),
                                 ("a pulse after 1.4 s, and its number jumped", [(0, 0, HZ, HZ), (0, 9, HZ * 24 // 10, HZ * 14 // 10)], 0),
                                 ("a pulse after 1.6 s: the heartbeat before it is lost",
                                  [(0, 0, HZ, HZ), (0, 2, HZ * 26 // 10, HZ * 16 // 10)], 1),
                                 ("the FPGA says that it dropped one before it", [(0, 0, HZ, HZ), (DROPPED, 2, 2 * HZ, HZ)], 1),
                                 ("a record between two heartbeats is lost", [(NO_PPS | NO_INTERVAL, 0, HZ, 0),
                                                                              (NO_PPS | NO_INTERVAL, 2, 4 * HZ, 0)], 1)):
            self.assertEqual(summarise(stream(*rows))["lost"], lost, name)

    def test_the_table_of_records_leaves_a_doubted_reading_empty(self):
        """12 ticks too many are 1 ppm, which any crystal can be off. The table would give it to whoever works with the readings."""
        out = io.StringIO()
        write_csv(stream((0, 0, HZ, HZ), (0, 1, 2 * HZ, HZ), (0, 2, 3 * HZ, HZ + 12), (0, 3, 4 * HZ, HZ)), out)
        self.assertEqual([line.split(",")[-1] for line in out.getvalue().splitlines()], ["ppm", "0.0000", "", "", "0.0000"])

    def test_partial_packet_is_not_an_error_but_junk_is(self):
        one = encode(Record(0, 0, HZ, HZ))
        for cut in range(1, 20):
            self.assertEqual(decode(one + one[:cut]), ([Record(0, 0, HZ, HZ)], 0))
        self.assertEqual(decode(b"\x00\x01" + one)[1], 2)

    def test_empty(self):
        self.assertIsNone(summarise(b"")["delivery_pct"])

    def test_beacon_survives_the_trip_and_one_flipped_bit_does_not(self):
        b = Beacon(63, 9, 1_800_000_000, -1, -(2**31), 3_200_000, -5650, -800, 1200, 6100, 0, 77, HZ)
        raw = beacon.encode(b)
        self.assertEqual((len(raw), beacon.decode(b"zz" + raw + raw[:20])), (beacon.SIZE, ([b], 2)))
        for i in range(8 * len(raw)):
            bad = bytearray(raw)
            bad[i // 8] ^= 1 << i % 8
            self.assertEqual(beacon.decode(bytes(bad))[0], [])

    def test_beacon_figures(self):
        both = beacon.FPGA | beacon.BOARD
        raw = b"".join(map(beacon.encode, (
            Beacon(beacon.FIX | both, 0, 100, alt_cm=5000, board_cc=-1250, fpga_interval=HZ + 24),
            Beacon(beacon.FIX, 3, 130, alt_cm=9000), Beacon(0, 4), Beacon(beacon.FIX, 0, 150, alt_cm=7000))))
        s = summarise_beacons(raw)
        self.assertEqual((s["lost"], s["restarts"], s["longest_gap_s"], s["peak_m"]), (2, 1, 30, 90))
        self.assertEqual(s["drift"], [[-12.5, 2.0]])
        self.assertAlmostEqual(s["delivery_pct"], 400 / 6)
        self.assertEqual(set(s["last"]), {"position", "altitude_m", "card_ok", "fpga_resets"})   # nothing invented
        self.assertFalse(s["last"]["card_ok"])
        half = summarise_beacons(b"".join(beacon.encode(Beacon(0, n)) for n in range(50)))      # numbers 50 to 99 were never heard
        self.assertEqual((half["received"], half["lost"], half["delivery_pct"]), (50, 0, 100))  # so the page says what this counts

    @unittest.skipIf(os.name == "nt", "needs a pseudo-terminal")
    def test_record_from_a_serial_line(self):
        import pty
        master, slave = pty.openpty()
        read = open_port(os.ttyname(slave))
        want = capture(200, lambda t: 1)            # holds every byte value a terminal could mangle
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d, "x.bin")
            threading.Thread(target=record, args=(read, path), daemon=True).start()
            for i in range(0, len(want), 256):
                os.write(master, want[i : i + 256])
            for _ in range(100):
                if path.exists() and path.stat().st_size >= len(want):
                    break
                threading.Event().wait(0.05)
            self.assertEqual(path.read_bytes(), want)

    def test_port_in_use_is_refused(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), None) as other:
            with self.assertRaises(OSError):
                make_server(Source(), Source(), False, other.server_port)

    def test_server_follows_a_growing_file_and_marks_demo(self):
        def get(server, path):
            with urllib.request.urlopen(f"http://127.0.0.1:{server.server_port}{path}") as r:
                return r.read()

        with tempfile.TemporaryDirectory() as d:
            sky = pathlib.Path(d, "sky.bin")
            server = make_server(Source(sky), Source(None), False, 0)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.assertEqual(json.loads(get(server, "/data"))["sky"]["received"], 0)
            for n in (3, 7):
                sky.write_bytes(capture(n, lambda t: 0))
                got = json.loads(get(server, "/data"))
                self.assertEqual((got["sky"]["received"], got["demo"]), (n, False))
            self.assertEqual(len(get(server, "/sky.csv").splitlines()), 8)
            server.shutdown(), server.server_close()
        a, b = demo(60)
        server = make_server(Source(data=a), Source(data=b), True, 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.assertTrue(json.loads(get(server, "/data"))["demo"])
        self.assertTrue(get(server, "/sky.csv").startswith(b"# SIMULATED"))
        server.shutdown(), server.server_close()


if __name__ == "__main__":
    unittest.main()
