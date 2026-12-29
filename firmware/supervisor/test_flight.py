"""Fly the real flight program, flight/flight.ino, through whole simulated flights.   python test_flight.py

First a perfect flight, then one with each fault. sim/fly.py says what is simulated and what this cannot show. Each case lists
what it may lose. All that it does not list has to be as in the perfect flight, so it also shows what went on working. The ids,
such as P2, are those of analysis/failure_modes.csv.
"""
import pathlib
import shutil
import sys
import unittest
from unittest import mock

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
# The GPS receiver says nothing for 60 s, so all parts on the Qwiic wires lose their power for 2 s. It has a position again 30 s later.
CUT = dict(position=(60, 110), pulses=(30, 110), motion=(2, 4), **dict.fromkeys(("outside", "pressure"), (9.9, 14)))
ALL = 9000, 15000                                                # until the end, or the whole flight


@unittest.skipIf(MISSING, f"no {MISSING}")
class TestFlight(unittest.TestCase):
    maxDiff = None

    def fly(self, fault, satellite=None, **lost):
        """Fly one mission. What it loses is given as a number or as (least, most)."""
        f = fly.fly(fault, satellite)
        normal = {**NORMAL, "message": (300, 330)} if f.satellite else NORMAL
        limits = {k: v if isinstance(v, tuple) else (v, v) for k, v in {**normal, **lost}.items()}
        self.assertEqual({k: (v, limits[k]) for k, v in f.lost.items() if not limits[k][0] <= v <= limits[k][1]}, {})
        return f

    def late(self, f):
        """Fields that are not right for their moment. By design the last pressure above 30,000 Pa stays for 30 s on the way up."""
        return [(t, name) for t, name in f.false(2.5) if name != "pressure" or f.truth[name][int(t)] >= 30000]

    def placed(self, f):
        """The times of the satellite messages that have a position."""
        return [t for t, data in f.messages if fly.beacon.decode(data)[0][0].valid & fly.beacon.FIX]

    def stamped(self, f):
        """Each motion record has the time at which it was read, to 2 ms. The simulated sensor says that time too."""
        start = f.clock["M00000.BIN"] - 2
        rows = fly.motion.decode(f.card["M00000.BIN"])[0]
        self.assertEqual([ms for ms, _, turn in rows if (round(turn[2] * 16.4) - ms - start) % 1000 > 4], [])

    # The perfect flight

    def perfect(self, satellite):
        f = self.fly("none", satellite)
        self.assertEqual(self.late(f), [])
        self.assertEqual([b.counter for _, b in f.beacons], list(range(len(f.beacons))))
        self.assertEqual((f.fpga_cuts, f.wire_cuts, f.world.lost), ({}, {}, 0))
        self.assertLess(f.world.longest, 500_000)                                # us without feeding the watchdog, which waits for 8 s
        self.assertLess(f.world.dog, fly.NEVER)                                  # and it does run
        self.assertLess(f.world.waiting, 64)                                     # bytes: the serial buffer holds 256
        self.assertEqual(sorted(f.card), ["B00000.BIN", "F00000.BIN", "M00000.BIN", "P00000.BIN"])
        self.assertEqual(f.card["P00000.BIN"].decode(), fly.number(satellite))
        sent = b"".join(raw for _, raw in f.raw)
        self.assertEqual(f.card["B00000.BIN"], sent)
        kept, made = fly.packets.decode(f.card["F00000.BIN"])[0], [r for t, r in f.fpga.sent if t < f.end - 11]
        self.assertEqual(kept[:len(made)], made)
        rows, skipped = fly.motion.decode(f.card["M00000.BIN"])
        self.assertEqual((skipped, {b[0] - a[0] for a, b in zip(rows, rows[1:])} - set(range(90, 111))), (0, set()))
        self.stamped(f)
        return f

    def test_perfect(self):
        """Half an hour on the ground, climb, fall, half an hour on the ground: nothing is lost and nothing is switched off."""
        f = self.perfect(False)
        self.assertGreater(max(b.alt_cm for _, b in f.beacons), 3_000_000)

    def test_perfect_with_satellite(self):
        """The same, and a message every 5 minutes, or every 2 above 25 km (plan section 3.2). Each is a beacon that was just sent,
        and has a position."""
        f = self.perfect(True)
        for (t, data), (after, _) in zip(f.messages, f.messages[1:]):
            self.assertTrue(any(data == raw and t - 11 < at <= t for at, raw in f.raw), t)
            every = 120 if fly.HEIGHT[int(t) + 25] >= 25000 else 300             # the wait begins when the session has ended
            self.assertTrue(every <= after - t <= every + 30, (t, after))
        self.assertGreater(len(f.messages), 40)
        self.assertEqual(self.placed(f), [t for t, _ in f.messages])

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
        """L4. After each start the first message waits for the position, so none is sent, and paid, without one."""
        f = self.fly("restart-every-5-minutes", restarts=(35, 50), pulses=(1500, 2100), motion=(300, 550), message=(290, 330), **RESTARTED)
        self.assertEqual(self.placed(f), [t for t, _ in f.messages])
        self.assertTrue(45 < len(f.messages) < 55, len(f.messages))              # two or three for a start above 25 km

    def test_restart_every_45_seconds(self):
        """L4. Each start counts its messages from 0 again, so the limit of 150 does not hold for a flight like this. The position comes
        just in time for each message."""
        f = fly.fly("restart-every-45-seconds")
        self.assertTrue(250 < len(f.messages) < 310, len(f.messages))
        self.assertEqual(self.placed(f), [t for t, _ in f.messages])

    def test_board_cold(self):
        """P3. Below -40 C the board's temperature drops out of the beacon, and comes back. Nothing else changes."""
        f = self.fly("board-cold", board=(3000, 6000))
        cold = sum(c < -40 for c in f.truth["board"])
        self.assertTrue(cold - 40 <= f.lost["board"] <= cold + 11, cold)

    def test_battery_fades(self):
        """The beacons show the fall to the end. All but the last 10 s is on the card when the supply gives up. The program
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
        self.assertEqual(len(f.card), 8)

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

    def test_folder_full(self):
        """An old kind of format (FAT16) ends the main folder at 512 names. With three left, the program's number is the first thing that
        fails. The beacon says from the start that the card takes no data, so nobody lets it fly like that."""
        self.fly("folder-full", card=ALL, pulses=ALL, motion=ALL, **LATE)

    def test_card_slow(self):
        """Busy for 250 ms after each write, the longest that the SD standard allows an SDHC card. SdFat has one sector in memory for
        all three files, so a packet between motion records costs two writes a second. Half of the motion records are missed in that
        time. All packets are kept."""
        self.stamped(self.fly("card-slow", motion=(5000, 8000), card=(9.9, 14), **LATE))

    def test_card_rather_slow(self):
        """Busy for 100 ms after each write. A packet is written in one go, also when its last bytes come while the first are
        written. Read in two parts, it cost two more writes, and twice as many motion records were missed."""
        f = fly.Flight(False)
        f.end = 900
        f.at(0, f.world, busy=100_000)
        f.run()
        self.assertLess(f.lost["motion"], 160)

    def test_card_pauses(self):
        """One pause of 400 ms. An SDXC card may take 500 ms, SdFat gives up after 300. Lost: one record, and new files begin."""
        f = self.fly("card-pauses", pulses=(0, 1), motion=(0, 1), card=(9.9, 21))
        self.assertEqual(len(f.card), 8)

    def test_card_with_5000_old_files(self):
        """5000 sets of files from earlier starts, more than there will ever be. The search for a free name takes longer than the watchdog
        waits, so it is fed on the way."""
        f = self.fly("5000-old-files", pulses=(0, 35), motion=(0, 35))
        self.assertLess(f.world.longest, 2_000_000)                     # microseconds, for one look at 20,000 names. It waits for 8 s

    def test_card_with_gaps_in_its_numbers(self):
        """Somebody has deleted some of the old sets. A new one never takes the name of an old one, which would end its flight here."""
        f = self.fly("old-files-with-gaps")
        self.assertEqual([len(data) for name, data in f.card.items() if data and name[0] == "B"], [45 * len(f.beacons)])

    def test_card_with_an_old_file_alone(self):
        """Somebody has deleted the first set but for one file. With its beacons or its program number the set counts as there, and
        nothing is lost. With its motion file the first try fails, and the next one comes after a minute. What is old is never beside the
        new data."""
        minute = dict(card=(9.9, 21), pulses=(0, 10), motion=(50, 60))
        for fault, lost in ("old-beacons-alone", {}), ("old-number-alone", {}), ("old-file-alone", minute):
            f = self.fly(fault, **lost)
            self.assertEqual(sorted(name for name, data in f.card.items() if data), [f"{kind}00001.BIN" for kind in "BFMP"])

    # The seal on each beacon

    KEY = bytes(range(1, 17))

    def sealed(self, end=190, satellite=False, file=None, without="", instead="", **card):
        """A short flight with a key file on the card: (the flight, for each beacon whether it has the right seal)."""
        f = fly.Flight(satellite, without, instead, key=fly.seal.line(self.KEY).encode() if file is None else file)
        f.end = end
        if card:
            f.at(100.3, f.world, **card)
        f.run()
        self.assertEqual((f.restarts, f.false()), ([], []))
        self.assertLess(f.lost["beacon"], 14 if card else 10.3)
        return f, [fly.seal.proven(self.KEY, raw) for _, raw in f.raw]

    def test_each_beacon_has_the_seal_of_the_key_on_the_card(self):
        """From the first one on. The wire, the card and the satellite get the same bytes. The key's file stays as it was."""
        f, right = self.sealed(700, satellite=True)
        self.assertEqual((len(right), set(right), {len(raw) for _, raw in f.raw}), (70, {True}, {50}))
        kept = f.card["B00000.BIN"]
        self.assertGreaterEqual(len(kept), 68 * 50)
        self.assertTrue(b"".join(raw for _, raw in f.raw).startswith(kept))
        self.assertGreaterEqual(len(f.messages), 2)
        self.assertLessEqual({data for _, data in f.messages}, {raw for _, raw in f.raw})
        self.assertEqual(len({data for _, data in f.messages}), len(f.messages))                # none is sent twice
        self.assertEqual(f.card["SEAL.KEY"], fly.seal.line(self.KEY).encode())

    def test_without_a_whole_key_the_beacons_go_out_as_before(self):
        """No file, an empty one, a damaged one, and one with something after the key."""
        line = fly.seal.line(self.KEY).encode()
        for file in (None, b"", b"1" + line[1:], line[:-3], line + b"x"):
            f = fly.Flight(False, key=file)
            f.end = 60
            f.run()
            self.assertEqual({(len(raw), raw[2]) for _, raw in f.raw}, {(45, 1)}, file)
            self.assertEqual((len(f.raw), f.restarts), (6, []), file)

    def test_a_bit_that_flips_in_the_key(self):
        """It is read again before the next beacon, so none goes out without a seal. If that was less than a minute after the last time,
        some do. With a card that is gone by then all do from there on, and nothing else changes."""
        line = "  supervisor_card(&sup, sd_ok);\n"
        hit = "  static int hits; if (millis() > (hits ? 105000 : 95000) && hits < %d) { hits++; key.key[3] ^= 4; }\n" + line
        self.assertEqual(self.sealed(without=line, instead=hit % 1)[1], [True] * 19)
        right = self.sealed(without=line, instead=hit % 2)[1]
        self.assertEqual((right[:10], right[-2:], 4 <= right.count(False) <= 6), ([True] * 10, [True] * 2, True), right)
        gone = self.sealed(without=line, instead=hit.replace("95000", "115000") % 1, card=fly.CARD_OUT)[1]
        self.assertEqual((gone[:11], set(gone[12:])), ([True] * 11, {False}))

    def test_a_card_that_goes_while_the_key_is_read_again(self):
        """It is busy for 0.2 s at that moment, and gone before it answers. So no key comes from it."""
        class Flight(fly.Flight):
            def load(self, name):
                if name == b"SEAL.KEY" and self.t > 90:
                    self.world.busy_to = self.world.now + 200_000
                    self.at(self.t + 0.1, self.world, card=fly.CARD_OUT)
                return super().load(name)

        line = "  supervisor_card(&sup, sd_ok);\n"
        hit = "  static bool hit; if (millis() > 95000 && !hit) { hit = true; key.key[3] ^= 4; }\n" + line
        with mock.patch.object(fly, "Flight", Flight):
            right = self.sealed(without=line, instead=hit, card=fly.GOOD)[1]        # good until then
        self.assertEqual((set(right[:10]), set(right[10:])), ({True}, {False}), right)

    def test_a_card_that_fails_does_not_end_the_seals(self):
        """The key is in the logger's memory by then."""
        for fails in fly.CARD_OUT, fly.CARD_REFUSES:
            self.assertEqual(set(self.sealed(card=fails)[1]), {True}, fails)

    # The GPS receiver. Two rules of gps_read() have no case here: 0xFFFF is not a length, and a pass reads at most 512 bytes.

    def test_gps_hangs(self):
        """At 15 km. It answers, but has nothing to say until its power is cut. That happens after 60 s, for all parts on the wires.
        The pressure sensor starts again too, and must not report the pressure near the ground."""
        f = self.fly("gps-hangs", **CUT)
        self.assertEqual((len(f.wire_cuts), f.gps.airborne), (1, True))

    def test_gps_unplugged(self):
        """Gone for 10 minutes, then back with a cold start. The FPGA goes on without pulses and is not reset. The power of all parts
        on the wires is cut after 1, 3 and 7 minutes, in case that helps."""
        f = self.fly("gps-unplugged", position=(600, 650), pulses=(600, 650), motion=(6, 10))
        self.assertEqual((len(f.wire_cuts), f.gps.airborne), (3, True))

    def rare(self, f, more=0):
        """After 1, 2, 4 and then every 8 minutes the power of all parts is cut, which costs each of the others 2 s. All waits but the
        first one are `more` seconds longer."""
        waits = [b - a for a, b in zip([fly.MID, *f.wire_cuts], f.wire_cuts)]
        waits[1:] = [s - more for s in waits[1:]]
        self.assertTrue(len(waits) > 10 and all(abs(s - 60 * m) < 1 for m, s in zip([1, 2, 4, *[8] * 99], waits)), waits)

    def test_gps_dies(self):
        """Gone for good. The other parts lose little by the cuts that are to bring it back."""
        self.rare(self.fly("gps-dies", position=ALL, pulses=ALL, motion=(20, 60)))

    def test_gps_hangs_again(self):
        """It reports for 5 s after each start, too short for a position, and hangs. That is no reason to cut the power more often."""
        self.rare(self.fly("gps-hangs-again", position=ALL, pulses=(600, 900), motion=(20, 60)), more=7)

    def test_gps_stuck_for_15_minutes(self):
        """Frozen, for example. No cut helps for that long, but the next one does."""
        f = self.fly("gps-stuck-15-minutes", position=(1380, 1440), pulses=(1030, 1050), motion=(8, 14))
        self.assertEqual((len(f.wire_cuts), f.gps.airborne), (5, True))

    def test_gps_restarts(self):
        """G1. Restarts at 20 km and has forgotten that it flies: it has to be told again, or there is no position above 12 km."""
        f = self.fly("gps-restarts", position=(9.9, 31), pulses=(29, 45))
        self.assertTrue(f.gps.airborne)

    def test_gps_no_fix(self):
        """G2. No fix from 12 km to 25 km: no position there, and back within a beacon."""
        self.fly("gps-no-fix", position=(2550, 2620), pulses=(2550, 2620))

    def test_gps_noise(self):
        """Random bytes for 10 minutes: no position, and above all no false one."""
        self.fly("gps-noise", position=(570, 650), pulses=(90, 650), motion=(6, 10))

    # The shared Qwiic wires. An outage of 60 s is by design: only then is their power switched off and on. A beacon is late by no more
    # than the wait for a stuck transfer.

    WIRES = dict(position=(60, 120), outside=(40, 90), pressure=(9.9, 90), pulses=(31, 36), motion=(60, 70),
                 **dict.fromkeys(("beacon", "card", "board", "battery", "fpga"), (9.9, 12.5)))
    LONG = dict.fromkeys(("position", "outside", "motion", "pulses"), (530, 690))

    def cut(self, f, times):
        """The program has cut the power of the wires so often, each time for 2 s, and the GPS receiver is in airborne mode again."""
        self.assertEqual((len(f.wire_cuts), f.gps.airborne), (times, True))
        self.assertTrue(all(1.99 < s < 2.2 for s in f.wire_cuts.values()), f.wire_cuts)

    def test_wires_held(self):
        """L2. The GPS receiver takes the clock wire low in the middle of its answer and holds it until its power is cut. The power
        switch cures it, and all parts are set up again at once."""
        self.cut(self.fly("wires-held", **{**self.WIRES, "motion": (60, 64)}, message=(300, 760)), 1)

    def test_wires_held_3_seconds(self):
        """L2. The motion sensor holds the clock wire in the middle of its answer, and lets go after 3 s: then all is back at once."""
        self.fly("wires-held-3-seconds", motion=(3, 15), card=(9.9, 14), **LATE)

    def test_wires_jammed(self):
        """L2. The same, but the chip's side of the wires does not get over it. It is switched off and on together with the parts, and
        only then are the old bytes in the driver thrown away: they would cost the motion sensor 5 s more."""
        for satellite in (False, True):
            self.cut(self.fly("wires-jammed", satellite, **{**self.WIRES, "motion": (60, 64)}, message=(300, 760)), 1)

    def test_wires_held_low_data(self):
        """L2. A part holds the data wire low until its power is cut. All readings are zeros then, and that is not a sign of life."""
        for satellite in (False, True):
            self.cut(self.fly("wires-data-held", satellite, **self.WIRES, message=(300, 760)), 1)

    def test_wires_held_low_data_without_gps(self):
        """The same, but the GPS receiver died long ago, so that its cuts have become rare. The other parts still get theirs in time."""
        f = fly.Flight(False)
        f.at(0, f.gps, there=False)
        f.at(2900, f.world, wires=fly.DATA_HELD)                                 # for the receiver's sake they are cut at 2820 and 3300 s
        f.run()
        self.assertEqual(len([t for t in f.wire_cuts if 2900 < t < 2975]), 1, f.wire_cuts)
        self.assertTrue(40 <= f.lost["outside"] <= 90, f.lost)

    def test_wires_held_again(self):
        """It does so again at once, for the rest of the flight. What is not on these wires goes on."""
        f = self.fly("wires-held-again", **{**self.WIRES, **dict.fromkeys(("position", "outside", "motion"), ALL),
                                            "pressure": (2000, 4500), "pulses": (5000, 11000)})
        self.assertGreater(len(f.wire_cuts), 100)

    def test_wires_dead(self):
        """L2. No part on them answers for 10 minutes, from 15 km on. They are switched off and on every minute, then all is back."""
        self.cut(self.fly("wires-dead", **self.LONG), 10)

    def test_wires_slow(self):
        """Every transfer is held up for as long as the driver waits and then refused, for 10 minutes. The GPS receiver has a pulse again
        30 s after each cut."""
        self.cut(self.fly("wires-slow", **{**self.LONG, "pulses": (250, 330)}, pressure=(490, 690), message=(300, 1400),
                          **dict.fromkeys(("beacon", "card", "board", "battery", "fpga"), (9.9, 28))), 9)

    def test_wires_slow_without_a_card(self):
        """The slowest pass of all: each try to start a card that is not there takes 4 s more. The watchdog waits for 8 s."""
        f = fly.Flight(True)
        fly.FAULTS["wires-slow"][1](f)
        f.during(f.world, card=fly.CARD_OUT)
        f.run()
        self.assertEqual((f.restarts, f.world.longest < 6_500_000), ([], True), f.world.longest)

    def test_wires_break(self):
        """They break behind the satellite adapter, so all sensors are gone for good. Its answers are a sign of life: only for the sake of
        the GPS receiver the power is still cut, more and more rarely, and the messages go on."""
        self.rare(self.fly("wires-break", **dict.fromkeys(("position", "outside", "motion", "pulses"), ALL), pressure=(2000, 4500),
                           message=(300, 1000)))

    # Single sensors

    def test_motion_silent(self):
        """G5. The motion sensor is silent for 2 minutes. It is set up again within 5 s."""
        self.fly("motion-silent", motion=(119, 127))

    def test_pressure_gone(self):
        """The pressure sensor disappears between two beacons: its field leaves them, and no false one takes its place."""
        self.fly("pressure-gone", pressure=(2000, 4500))

    def test_pressure_restarts(self):
        """The pressure sensor alone loses its power for a moment: it is set up again before the next beacon."""
        self.fly("pressure-restarts")

    def test_pressure_holds_the_wires(self):
        """L2. It takes the clock wire low in the middle of its answer. What its library gives then can be anything, and is not used."""
        self.cut(self.fly("pressure-holds", **{**self.WIRES, "motion": (60, 72)}), 1)
        f = fly.Flight(False)                                                    # the same with its temperature, in place of a probe
        f.at(0, f.chip, there=False)
        f.truth.update(outside=fly.NEAR_VENT)
        f.at(fly.MID + 5, f, grabs=(0x77, 0xFA))
        f.run()
        self.assertEqual((f.false(), len(f.wire_cuts)), ([], 1))

    def test_pressure_misread(self):
        """One byte of its calibration is refused as it is set up, which its library does not tell. That spoils one beacon and no more,
        because it is set up again after each."""
        f = self.fly("pressure-misread", false=1)
        self.assertEqual([field for _, field in f.false()], ["pressure"])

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

    def test_fpga_is_reset_in_a_slow_pass(self):
        """It hangs while the wires are slow, so that its reset falls into the pass that also cuts the power of the wires. Each time
        its own power is really off for half a second."""
        f = fly.Flight(False)
        fly.FAULTS["wires-slow"][1](f)
        f.at(min(fly.fly("wires-slow", False).wire_cuts) - 38, f.fpga, hung=True)    # a pass takes 6 s, and it asks for 30 s of silence
        f.run()
        self.assertTrue(f.fpga_cuts and all(0.49 < s < 11 for s in f.fpga_cuts.values()), f.fpga_cuts)

    def test_fpga_wire_broken(self):
        """F2. Its data wire is broken for the whole flight: ten resets in vain, then it is left on."""
        f = self.fly("fpga-wire-broken", fpga=ALL, pulses=ALL)
        self.assertEqual((len(f.fpga_cuts), f.beacons[-1][1].fpga_resets, f.fpga.on), (10, 10, True))

    def test_fpga_pin(self):
        """The program is built for a board that has its second serial port on pins 24 and 25. On this board the FPGA's wire comes to
        pin 13. A program that does not give pin 13 to the port hears no byte for the whole flight, on a board without any fault:
        ten resets in vain, as with a broken wire. So was the program until it was read beside SparkFun's own program for this
        board. One that gives it the pin and leaves out which part of the chip the pin serves hears as little. No flight here
        could show it, because the imitation of the board had no pins for its serial ports. Whether pin 13 and its setting are
        right, only a real board can show. The whole program, on the same board, hears the FPGA in every beacon after the first
        half minute. A program that gives pin 13 to the port and then uses it as a plain pin, with pinMode(), digitalWrite() or
        analogRead(), hears nothing again: by the library's source each of them gives the pin another function. Read there, and
        not seen on a board."""
        opened = "  Serial1.begin(115200);\n"
        plain = [(opened, opened + f"  {call};\n") for call in (
            "pinMode(PIN_FPGA_DATA, OUTPUT)", "digitalWrite(PIN_FPGA_DATA, HIGH)", "analogRead(PIN_FPGA_DATA)")]
        for without, instead in ("  fpga_wire();\n", ""), ("  rx.uFuncSel = AM_HAL_PIN_13_UART1RX;\n", ""), *plain, ("", ""):
            f = fly.Flight(False, without=without, instead=instead)
            f.end = 1000
            f.run()
            heard = [t for t, b in f.beacons if b.valid & fly.beacon.FPGA], [n for n, data in f.card.items() if n[0] == "F" and data]
            if without:
                self.assertEqual((heard, len(f.fpga_cuts), f.fpga.on, len(f.restarts)), (([], []), 10, True, 0), (without, instead))
            else:
                late = [t in heard[0] for t, _ in f.beacons if t > 30]
                self.assertEqual((all(late), len(f.fpga_cuts), len(f.restarts), bool(heard[1]), f.fpga.on), (True, 0, 0, True, True))
                self.assertGreater(len(late), 90)
            self.assertGreater(len(f.fpga.sent), 900, without)                   # it went on sending, a packet every second

    def test_pulse_lost(self):
        """F3. No GPS pulse for 5 minutes: packets keep coming, so nothing is reset, and the beacon says that there is no pulse."""
        f = self.fly("pulse-lost", pulses=(300, 302))
        self.assertFalse(f.fpga_cuts)
        self.assertTrue(all(b.fpga_flags & fly.packets.NO_PPS for t, b in f.beacons if fly.MID + 5 < t < fly.MID + 300))

    def test_fpga_wire_noisy(self):
        """F4. One byte in 1,000 is damaged: about 2 packets in 100 are lost, and none of them reaches a beacon."""
        f = self.fly("fpga-wire-noisy", pulses=(150, 400))
        self.assertFalse(f.fpga_cuts)

    def test_fpga_wire_loose(self):
        """A loose wire gives noise at full speed for 10 minutes. The FPGA is reset in vain, the rest goes on."""
        f = self.fly("fpga-wire-loose", fpga=(570, 620), pulses=(590, 640))
        self.assertEqual(len(f.fpga_cuts), 10)

    def test_fpga_wire_never_pauses(self):
        """Noise without any pause for 10 minutes, and a board that takes 100 us to read a byte, while the wire brings one every 87 us.
        A pass of loop() reads 512 bytes at most, so the beacons go on. Without that limit it reads until the watchdog starts the
        logger again, over and over, and no beacon comes. Nobody has measured how long the real board takes for a byte. It is
        probably much faster, so the limit is a precaution. Bench test 14 does this with the real board. What the reading costs here
        is a second or two of motion records: if it cost nothing, this test would show nothing."""
        f = fly.Flight(False)
        f.end = 1000
        f.at(0, f.world, reading=100)
        f.during(f.fpga, 600, 300, loose=11600)
        f.run()
        self.assertEqual(len(f.restarts), 0)
        self.assertLess(max(f.lost["beacon"], f.lost["position"]), 10.2)
        self.assertTrue(0.5 < f.lost["motion"] < 5, f.lost["motion"])

    def test_a_flipped_bit_in_the_count_of_its_bytes(self):
        """The serial library counts the bytes that wait on its wire. Each of the upper 24 bits of that count in turn is wrong once, as
        radiation could do it. With one of the highest eleven the program reads until the watchdog starts the logger again. After a
        minute the packets are on the card and in the beacons as before."""
        for bit in range(8, 32):
            f = self.flipped(bit)
            self.assertEqual(len(f.restarts), bit > 20, bit)
            made = {r for t, r in f.fpga.sent if 160 < t < f.end - 11}
            self.assertEqual((len(made) > 60, made - self.on_card(f)), (True, set()), bit)
            self.assertEqual({b.valid & fly.beacon.FPGA for t, b in f.beacons if t > 160}, {fly.beacon.FPGA}, bit)

    def test_a_flipped_low_bit_in_that_count(self):
        """One of its lowest eight bits does lasting harm. The library also keeps where it reads and where it writes, and these no longer
        fit the count, so it hands over every byte late: by 256 bytes less the value of the bit. With bits 0 to 3 the bytes of a new
        packet overwrite some that are not read yet. No packet is whole again, the beacons say that the FPGA's data is missing, and its
        power is cut in vain. With bit 4 it is the same, but a packet comes through now and then: 17 bytes must wait at once to spoil
        one. With bits 5, 6 and 7 every packet arrives, 12, 10 and 7 s late. Only a restart of the logger ends this, and nothing
        here causes one. All else goes on: every beacon comes, with its position."""
        for bit in range(8):
            f = self.flipped(bit)
            late = [(t, b) for t, b in f.beacons if t > 160]
            self.assertEqual((len(f.restarts), len(late), {b.valid & fly.beacon.FIX for _, b in late}), (0, 8, {fly.beacon.FIX}), bit)
            made = [(t, r) for t, r in f.fpga.sent if 160 < t < f.end - 11]
            kept, with_data = self.on_card(f), [(t, b) for t, b in late if b.valid & fly.beacon.FPGA]
            if bit == 4:                 # 17 bytes must wait at once to spoil a packet, and now and then fewer do
                self.assertTrue(f.fpga_cuts and sum(r in kept for _, r in made) < 3)
                continue
            if bit < 4:
                self.assertEqual((len(made) > 60, [r for _, r in made if r in kept], with_data, len(f.fpga_cuts)), (True, [], [], 4), bit)
                continue
            sent = {r.seq: t for t, r in f.fpga.sent}
            age = max(t - sent[b.fpga_seq] for t, b in with_data)
            self.assertEqual((len(with_data), len(f.fpga_cuts)), (8, 0), bit)
            self.assertAlmostEqual(age, {5: 12.7, 6: 10.7, 7: 7.7}[bit], delta=0.3, msg=bit)
            self.assertEqual([r for t, r in made if t < f.end - 11 - age and r not in kept], [], bit)

    def flipped(self, bit):
        f = fly.Flight(False)
        f.end = 240
        f.at(100.3, f.world, flip=1 << bit)
        f.run()
        return f

    def on_card(self, f):
        return {r for name, data in f.card.items() if name[0] == "F" for r in fly.packets.decode(data)[0]}

    # Satellite messages

    def test_cut_during_a_message(self):
        """The wires lose their power for the sake of the GPS receiver just as the modem reports a message as sent. The logger misses
        that and sends another one, so this flight can cost one message more."""
        usual = fly.fly("none", True)
        sent = usual.messages[5][0]
        answer = sent + fly.Modem().session_s                                                # when the modem answers
        f = fly.Flight(True)
        f.at(answer - 1 - 60, f.gps, silent=True)
        f.run()
        (cut, off), = f.wire_cuts.items()
        self.assertAlmostEqual(f.messages[5][0], sent, delta=0.1)
        self.assertTrue(cut < answer < cut + off, (answer - cut, off))
        self.assertTrue(120 < f.messages[6][0] - sent < 200, f.messages[6][0] - sent)
        self.assertTrue(len(usual.messages) <= len(f.messages) <= len(usual.messages) + 1, len(f.messages))

    def test_adapter_missing(self):
        """No message at all, and nothing else is lost."""
        self.fly("adapter-missing", message=ALL)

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
