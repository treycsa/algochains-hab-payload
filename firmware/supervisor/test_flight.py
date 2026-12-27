"""Fly the real flight program, flight/flight.ino, through whole simulated flights.   python test_flight.py

First a perfect flight, then one with each fault. sim/fly.py says what is simulated and what this cannot show. Each case lists
what it may lose. All that it does not list has to be as in the perfect flight, so it also shows what went on working. The ids,
such as P2, are those of analysis/failure_modes.csv. A case that the program fails stays here as an expected failure. When the
program is repaired, this file fails until the line above that case is deleted.
"""
import pathlib
import shutil
import sys
import unittest

MISSING = next((tool for tool in ("cc", "c++") if not shutil.which(tool)), None)
if not MISSING:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "sim"))
    import fly

# The longest time in seconds from one beacon to the next, and from one beacon with this field to the next with it. Then what was
# lost: restarts, beacons with a false field, GPS pulses and seconds of motion that are not on the card.
NORMAL = {**dict.fromkeys(("beacon", "position", "outside", "board", "pressure", "battery", "fpga", "card"), (9.9, 10.2)),
          **dict.fromkeys(("restarts", "false", "pulses", "motion"), 0)}
SENSORS = "outside", "board", "pressure", "battery", "fpga"
# The first beacon after a start has no readings yet, and the rhythm of 10 s begins again. While the chip starts, the Qwiic wires
# have no power, so the GPS receiver starts again too: 30 s without a position and without a pulse.
RESTARTED = dict(beacon=(9.9, 11), card=(9.9, 11), position=(40, 53), **dict.fromkeys(SENSORS, (19, 22)))
LATE = dict.fromkeys(("beacon", "position", *SENSORS), (9.9, 14))  # each try to start a card that is not there takes 3 to 4 s
ALL = 9000, 15000                                                # until the end, or the whole flight


@unittest.skipIf(MISSING, f"no {MISSING}")
class TestFlight(unittest.TestCase):
    maxDiff = None

    def fly(self, fault, satellite=None, repaired=False, **lost):
        """Fly one mission. What it loses is given as a number or as (least, most)."""
        f = fly.fly(fault, satellite, repaired)
        normal = {**NORMAL, "message": (300, 330)} if f.satellite else NORMAL
        limits = {k: v if isinstance(v, tuple) else (v, v) for k, v in {**normal, **lost}.items()}
        self.assertEqual({k: (v, limits[k]) for k, v in f.lost.items() if not limits[k][0] <= v <= limits[k][1]}, {})
        return f

    def late(self, f):
        """Fields that are not right for their moment. By design the last pressure above 30,000 Pa stays for 30 s on the way up."""
        return [(t, name) for t, name in f.false(2.5) if name != "pressure" or f.truth[name][int(t)] >= 30000]

    # The perfect flight

    def perfect(self, satellite):
        f = self.fly("none", satellite)
        self.assertEqual(self.late(f), [])
        self.assertEqual([b.counter for _, b in f.beacons], list(range(len(f.beacons))))
        self.assertEqual((f.fpga_cuts, f.wire_cuts, f.world.lost), ([], [], 0))
        self.assertLess(f.world.longest, 250_000)                                # us in one pass: the watchdog waits for 8 s
        self.assertLess(f.world.dog, fly.NEVER)                                  # and it does run
        self.assertLess(f.world.waiting, 64)                                     # bytes: the serial buffer holds 256
        self.assertEqual(sorted(f.card), ["B00000.BIN", "F00000.BIN", "M00000.BIN"])
        sent = b"".join(raw for _, raw in f.raw)
        self.assertEqual(f.card["B00000.BIN"], sent)
        kept, made = fly.packets.decode(f.card["F00000.BIN"])[0], [r for t, r in f.fpga.sent if t < f.end - 11]
        self.assertEqual(kept[:len(made)], made)
        rows, skipped = fly.motion.decode(f.card["M00000.BIN"])
        self.assertEqual((skipped, {b[0] - a[0] for a, b in zip(rows, rows[1:])} - set(range(90, 111))), (0, set()))
        start = f.clock["M00000.BIN"] - 2                                        # what the sensor said just then, to 2 ms
        self.assertTrue(all((round(turn[2] * 16.4) - ms - start) % 1000 <= 4 for ms, _, turn in rows))
        return f

    def test_perfect(self):
        """Half an hour on the ground, climb, fall, half an hour on the ground: nothing is lost and nothing is switched off."""
        f = self.perfect(False)
        self.assertGreater(max(b.alt_cm for _, b in f.beacons), 3_000_000)

    def test_perfect_with_satellite(self):
        """The same, and a message every 5 minutes, or every 2 above 25 km (plan section 3.2). Each is a beacon that was just sent."""
        f = self.perfect(True)
        for (t, data), (after, _) in zip(f.messages, f.messages[1:]):
            self.assertTrue(any(data == raw and t - 11 < at <= t for at, raw in f.raw), t)
            every = 120 if fly.HEIGHT[int(t) + 25] >= 25000 else 300             # the wait begins when the session has ended
            self.assertTrue(every <= after - t <= every + 30, (t, after))
        self.assertGreater(len(f.messages), 40)

    def test_clock_wraps(self):
        """The millisecond clock starts again from 0 in mid-air: nothing at all is to be seen of it."""
        self.assertEqual(self.late(self.fly("clock-wraps")), [])

    # Power and restarts

    def test_power_cut(self):
        """P2. The voltage sags for 2 s and all parts start again. Lost: up to 10 s of data that was not on the card yet, the
        position until the GPS receiver has a fix again, and for one more beacon the sensors."""
        f = self.fly("power-cut", restarts=1, beacon=(11, 13), card=(11, 13), position=(40, 53), pulses=(38, 46), motion=(10, 13),
                     **dict.fromkeys(SENSORS, (20, 23)), message=(300, 660))
        self.assertTrue(f.gps.airborne)

    def test_restart(self):
        """L1. The FPGA keeps running, but all parts on the Qwiic wires start again with the logger. Lost: up to 10 s of data, the
        position and the pulse for 30 s, and one beacon has no readings."""
        f = self.fly("restart", restarts=1, pulses=(38, 44), motion=(8, 11), **RESTARTED)
        self.assertTrue(f.gps.airborne)

    def test_restart_every_minute(self):
        """Ten restarts, a minute apart: ten times the loss of one, and no more."""
        self.fly("restart-every-minute", restarts=10, pulses=(380, 440), motion=(80, 110), **RESTARTED)

    def test_restart_every_5_minutes(self):
        """L4. The first message comes 30 s after a start and the next one 5 minutes later, so at this rhythm the whole flight costs
        hardly more messages than without restarts."""
        f = self.fly("restart-every-5-minutes", restarts=(35, 50), pulses=(1500, 2100), motion=(300, 550), **RESTARTED)
        self.assertLess(len(f.messages), 65)

    @unittest.expectedFailure  # each start counts its messages from 0 again
    def test_restart_every_45_seconds(self):
        """L4. The limit of 150 paid messages is meant for the whole flight."""
        self.assertLessEqual(len(fly.fly("restart-every-45-seconds").messages), 150)

    def test_board_cold(self):
        """P3. Below -40 C the board's temperature drops out of the beacon, and comes back. Nothing else changes."""
        f = self.fly("board-cold", board=(3000, 6000))
        cold = sum(c < -40 for c in f.truth["board"])
        self.assertTrue(cold - 40 <= f.lost["board"] <= cold + 11, cold)

    def test_battery_fades(self):
        """P4. The beacons show the fall to the end. All but the last 10 s is on the card when the supply gives up. The program
        does nothing to save power."""
        f = self.fly("battery-fades")
        self.assertLess(f.beacons[-1][1].battery_mv, 6000)

    def test_battery_wire(self):
        """L5. The wire to the battery comes off: only that field goes, after 30 s."""
        self.fly("battery-wire", battery=ALL)

    # The memory card

    def test_card_out(self):
        """L3. Out for 10 minutes, then back. Lost: that time, up to 10 s before and up to a minute until the next try."""
        f = self.fly("card-out", card=(600, 680), pulses=(600, 680), motion=(600, 680), **LATE)
        self.assertEqual(len(f.card), 6)

    def test_card_never(self):
        """No card at all, and each try to start it takes 3 s. All goes on by radio, some beacons up to 3 s late."""
        self.fly("card-never", card=ALL, pulses=ALL, motion=ALL, **LATE)

    def test_card_refuses(self):
        """Read-only from mid-air on. What was written before is safe, the beacon says that the card is off."""
        self.fly("card-refuses", card=ALL, pulses=(8000, 12000), motion=(8000, 12000))

    def test_card_full(self):
        """No free space from the start: the beacon says that the card takes no data, the rest goes on."""
        late = dict.fromkeys(("beacon", "position", *SENSORS), (9.9, 16))
        self.fly("card-full", card=ALL, pulses=ALL, motion=ALL, **late)

    def test_card_slow(self):
        """Busy for 250 ms after each write, the longest that the SD standard allows an SDHC card. SdFat has one sector in memory for
        all three files, so a packet between motion records costs two writes a second. Half of the motion records are missed in that
        time. All packets are kept."""
        self.fly("card-slow", motion=(5000, 8000), card=(9.9, 14), **LATE)

    def test_card_pauses(self):
        """One pause of 400 ms. An SDXC card may take 500 ms, SdFat gives up after 300. Lost: one record, and new files begin."""
        f = self.fly("card-pauses", pulses=(0, 1), motion=(0, 1), card=(9.9, 21))
        self.assertEqual(len(f.card), 6)

    def test_card_with_300_old_files(self):
        """300 sets of files from earlier starts. The search for a free name takes some 10 s, and the watchdog is fed on the way."""
        self.fly("300-old-files", motion=(0, 15))

    @unittest.expectedFailure  # the search reads the folder from its start for each name: the watchdog ends it, again and again
    def test_card_with_500_old_files(self):
        """500 sets: the program still has to start, even if the search takes half a minute."""
        self.fly("500-old-files", pulses=(0, 20), motion=(0, 40))

    # The GPS receiver. Two rules of gps_read() have no case here: 0xFFFF is not a length, and a pass reads at most 512 bytes.

    def test_gps_silent(self):
        """It answers, but has nothing to say for 10 minutes. The last position is kept for 30 s."""
        self.fly("gps-silent", position=(570, 610))

    def test_gps_hangs(self):
        """It has nothing more to say until its power is cut. The program cuts the power only when all parts on the wires are silent,
        so there is no position for the rest of the flight. The plan has no rule for this."""
        f = self.fly("gps-hangs", position=ALL)
        self.assertEqual(f.wire_cuts, [])

    def test_gps_unplugged(self):
        """Gone for 10 minutes, then back with a cold start. The FPGA goes on without pulses and is not reset."""
        f = self.fly("gps-unplugged", position=(600, 650), pulses=(600, 650))
        self.assertTrue(f.gps.airborne)

    def test_gps_restarts(self):
        """G1. Restarts at 20 km and has forgotten that it flies: it has to be told again, or there is no position above 12 km."""
        f = self.fly("gps-restarts", position=(9.9, 31), pulses=(29, 45))
        self.assertTrue(f.gps.airborne)

    def test_gps_no_fix(self):
        """G2. No fix from 12 km to 25 km: no position there, and back within a beacon."""
        self.fly("gps-no-fix", position=(2550, 2620), pulses=(2550, 2620))

    def test_gps_noise(self):
        """Random bytes for 10 minutes: no position, and above all no false one."""
        self.fly("gps-noise", position=(570, 610))

    # The shared Qwiic wires. An outage of 60 s is by design: only then is their power switched off and on. Until then and 30 s more
    # an old pressure stays in the beacon as if it were new. That mistake is tested in test_pressure_gone and allowed here.
    # When the power is back, the program crashes, and the restart hides what it does next. So these cases are also flown without
    # that crash: `repaired` in fly.py.

    WIRES = dict(position=(60, 120), outside=(40, 90), pressure=(9.9, 90), false=(0, 8))
    LONG = dict.fromkeys(("position", "outside", "motion", "pulses"), (530, 690))
    CRASH = dict(beacon=(9.9, 19), card=(9.9, 19), **dict.fromkeys(("board", "battery", "fpga"), (9.9, 31)))

    def test_wires_held(self):
        """L2. The GPS receiver takes the clock wire low in the middle of its answer and holds it until its power is cut: the power
        switch cures it. The restart is allowed here and tested below. A pass that the watchdog ends counts as one of 8 s."""
        f = self.fly("wires-held", **self.WIRES, **self.CRASH, restarts=(0, 1), pulses=(31, 60), motion=(60, 90), message=(300, 760))
        self.assertEqual((len(f.wire_cuts), f.world.longest >= 8_000_000), (1, bool(f.restarts)))

    def test_wires_held_repaired(self):
        """L2. Without the crash: all parts are set up again, and a beacon is late by no more than the wait for a stuck read."""
        f = self.fly("wires-held", repaired=True, **self.WIRES, pulses=(31, 36), motion=(60, 70), message=(300, 760),
                     **dict.fromkeys(("beacon", "card", "board", "battery", "fpga"), (9.9, 12.5)))
        self.assertEqual((len(f.wire_cuts), f.gps.airborne), (1, True))

    @unittest.expectedFailure  # the end of the stuck answer stays in the driver's buffer, so each later read gets older bytes first
    def test_wires_held_3_seconds(self):
        """L2. The motion sensor holds the clock wire in the middle of its answer, and lets go after 3 s: then all is back at once."""
        self.fly("wires-held-3-seconds", motion=(3, 15), card=(9.9, 14), **LATE)

    @unittest.expectedFailure  # motion_init() is given the time before the pause of 100 ms, so the set-up comes too early and fails
    def test_wires_held_motion(self):
        """L2. Without the crash: the motion sensor is back at once, not only at the next try 5 s later."""
        self.assertLess(fly.fly("wires-held", None, True).lost["motion"], 64)

    @unittest.expectedFailure  # qwiic.end() frees the bus driver for good: the next transfer crashes and the watchdog has to restart
    def test_wires_held_without_a_restart(self):
        """L2. The cure is the power switch, not a crash that also loses data, the FPGA's reset count and the message count."""
        self.assertEqual(fly.fly("wires-held").restarts, [])

    @unittest.expectedFailure  # a data wire that is held low reads as zeros, and any answer counts as life: the power is never cut
    def test_wires_held_low_data(self):
        """L2. A part holds the data wire low until its power is cut: the power switch has to cure that too."""
        self.fly("wires-data-held", **self.WIRES, **self.CRASH, restarts=(0, 1), pulses=(31, 60), motion=(60, 90))

    def test_wires_held_again(self):
        """It does so again at once, for the rest of the flight. What is not on these wires goes on."""
        f = self.fly("wires-held-again", restarts=(0, 200), position=ALL, outside=ALL, pressure=(2000, 4500), motion=ALL,
                     pulses=(5000, 11000), false=(0, 8), **self.CRASH)
        self.assertGreater(len(f.wire_cuts), 100)

    def test_wires_dead(self):
        """L2. No part on them answers for 10 minutes, from 15 km on. They are switched off and on every minute, then all is back."""
        f = self.fly("wires-dead", restarts=(0, 10), **self.LONG, **self.CRASH)
        self.assertTrue(f.gps.airborne)

    def test_wires_dead_repaired(self):
        f = self.fly("wires-dead", repaired=True, **self.LONG)
        self.assertEqual((len(f.wire_cuts), f.gps.airborne), (10, True))

    def test_wires_slow(self):
        """Every transfer is held up for as long as the driver waits and then refused, for 10 minutes."""
        self.fly("wires-slow", **{**self.LONG, "pulses": (30, 690)}, pressure=(490, 690), restarts=(0, 12), message=(300, 1400),
                 false=(0, 8), beacon=(9.9, 28), card=(9.9, 28), **dict.fromkeys(("board", "battery", "fpga"), (9.9, 40)))

    @unittest.expectedFailure  # the 2 s are counted from the start of a pass that took longer than that: the power is off for 1 to 15 ms
    def test_wires_slow_power(self):
        """Without the crash: each time the parts really lose their power, so the GPS receiver has no pulse for the next 30 s."""
        f = fly.fly("wires-slow", None, True)
        self.assertGreater(f.lost["pulses"], 30 * len(f.wire_cuts))

    @unittest.expectedFailure  # a pass with 7 stuck writes and 2 stuck reads takes 9.2 s, and the watchdog is fed only once in it
    def test_wires_slow_without_a_restart(self):
        """Without the crash: slow wires alone are no reason for a restart."""
        self.assertEqual(fly.fly("wires-slow", None, True).restarts, [])

    # Single sensors

    def test_motion_silent(self):
        """G5. The motion sensor is silent for 2 minutes. It is set up again within 5 s."""
        self.fly("motion-silent", motion=(119, 127))

    @unittest.expectedFailure  # the BME280 library hides a failed reading, and nothing checks that the sensor still answers
    def test_pressure_gone(self):
        """The pressure sensor disappears: its field leaves the beacon, and no false one takes its place."""
        self.fly("pressure-gone", pressure=(2000, 4500))

    @unittest.expectedFailure  # it wakes up asleep, with one constant value, and is set up only once
    def test_pressure_restarts(self):
        """The pressure sensor alone loses its power for a moment: it is set up again."""
        self.fly("pressure-restarts", pressure=(9.9, 60))

    def test_pressure_sensor_gives_what_is_asked(self):
        """After a refused write the library goes on and reads one byte from the register that was named last."""
        one = bytearray(1)
        fly.Bme().read(0xF7, one, 1)
        self.assertEqual(len(one), 1)

    def test_probe_missing(self):
        """G4. No outside probe from the start: the BME280 near the vent stands in, down to -40 C. That it is 3 C too warm there, as
        fly.py assumes, does not count as false here."""
        f = self.fly("probe-missing", outside=(4000, 9000))
        cold = sum(c < -40 for c in f.truth["outside"])
        self.assertTrue(cold - 40 <= f.lost["outside"] <= cold + 11, cold)

    def test_probe_dies(self):
        """In mid-air: the field goes for good. By design the BME280 does not stand in for a probe that has answered before."""
        self.fly("probe-dies", outside=ALL)

    @unittest.expectedFailure  # two bytes that nobody sent read as 0xFFFF, and probe.c takes that for -0.06 C
    def test_probe_stops(self):
        """The same, but in the middle of an answer. The board cannot see it: in a read only itself confirms the bytes."""
        self.fly("probe-stops", outside=ALL)

    def test_probe_wire_broken(self):
        """For 10 minutes. The chip reports it, and the field is left out."""
        self.fly("probe-wire-broken", outside=(570, 610))

    def test_probe_wire_shorted(self):
        self.fly("probe-wire-shorted", outside=(570, 610))

    def test_probe_in_the_box(self):
        """G3. It measures the box from 8 km on. The program cannot know: the ground has to compare it with the usual air."""
        f = self.fly("probe-in-the-box", false=(500, 1200))
        self.assertEqual({field for _, field in f.false()}, {"outside"})

    # The FPGA

    def test_fpga_hangs(self):
        """F1. Silent, and back after one reset, 30 s later. The beacon counts it."""
        f = self.fly("fpga-hangs", fpga=(9.9, 31), pulses=(30, 34))
        self.assertEqual((len(f.fpga_cuts), f.beacons[-1][1].fpga_resets), (1, 1))

    def test_fpga_wire_broken(self):
        """F2. Its data wire is broken for the whole flight: ten resets in vain, then it is left on."""
        f = self.fly("fpga-wire-broken", fpga=ALL, pulses=ALL)
        self.assertEqual((len(f.fpga_cuts), f.beacons[-1][1].fpga_resets, f.fpga.on), (10, 10, True))

    def test_pulse_lost(self):
        """F3. No GPS pulse for 5 minutes: packets keep coming, so nothing is reset, and the beacon says that there is no pulse."""
        f = self.fly("pulse-lost", pulses=(300, 302))
        self.assertEqual(f.fpga_cuts, [])
        self.assertTrue(all(b.fpga_flags & fly.packets.NO_PPS for t, b in f.beacons if fly.MID + 5 < t < fly.MID + 300))

    def test_fpga_wire_noisy(self):
        """F4. One byte in 1,000 is damaged: about 2 packets in 100 are lost, and none of them reaches a beacon."""
        f = self.fly("fpga-wire-noisy", pulses=(150, 400))
        self.assertEqual(f.fpga_cuts, [])

    def test_fpga_wire_loose(self):
        """A loose wire gives noise at full speed for 10 minutes. The FPGA is reset in vain, the rest goes on."""
        f = self.fly("fpga-wire-loose", fpga=(570, 620), pulses=(590, 640))
        self.assertEqual(len(f.fpga_cuts), 10)

    # Satellite messages

    def test_adapter_missing(self):
        """No message at all, and nothing else is lost."""
        self.fly("adapter-missing", message=ALL)

    @unittest.expectedFailure  # it answers but is no longer set up, and the program sets it up again only when it does not answer
    def test_adapter_restarts(self):
        """The serial adapter alone loses its power for a moment: messages go on."""
        self.fly("adapter-restarts", message=(300, 1000))

    def test_modem_dead(self):
        """R3. No message for the whole flight, and nothing else is lost."""
        self.fly("modem-dead", message=ALL)

    def test_no_sky_for_40_minutes(self):
        """R2. Tried every 5 to 6 minutes, so the first message comes within that time after it is over."""
        self.fly("no-sky-40-minutes", message=(2400, 3100))

    def test_no_sky_for_an_hour(self):
        self.fly("no-sky-hour", message=(3600, 4300))


if __name__ == "__main__":
    unittest.main()
