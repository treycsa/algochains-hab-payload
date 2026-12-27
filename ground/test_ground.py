"""python -m unittest test_ground   (from this folder)"""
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
from packets import NO_INTERVAL, NO_PPS, Record, decode, encode
from simulate import capture, demo
from record import open_port, record
from stats import HZ, summarise, summarise_beacons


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
