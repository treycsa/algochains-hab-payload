"""The ground's side of the seal. firmware/supervisor/test_seal.py compares it with the payload's side and with published values."""
import contextlib
import hashlib
import io
import json
import os
import pathlib
import random
import re
import tempfile
import unittest
from dataclasses import replace
from unittest import mock

import beacon
import dashboard
import live
import logs
import packets
import score
import seal
import simulate_flight
from beacon import FIX, Beacon
from packets import crc16
from simulate_flight import LAST, T0, Flight

rng = random.Random(5)
KEYS = [bytes(rng.randrange(256) for _ in range(seal.KEY)) for _ in range(20)]        # made here, so that no file holds a key


def any_beacon():
    """A beacon with any value that fits in each field."""
    def number(bits, signed=False):
        return rng.randrange(1 << bits) - (1 << bits - 1) * signed
    return Beacon(number(7), number(32), number(32), number(32, True), number(32, True), number(32, True), number(16, True),
                  number(16, True), number(32), number(16), number(4), number(32), number(32), number(4))


def flips(data):
    """The bytes with each single bit flipped in turn."""
    for i in range(8 * len(data)):
        yield data[: i // 8] + bytes([data[i // 8] ^ 1 << i % 8]) + data[i // 8 + 1 :]


class Pages(unittest.TestCase):
    def test_the_pages_take_a_beacon_with_a_seal(self):
        """The crew's pages and the scorer read every row of a log through logs.one_beacon(), as this does. A beacon with a seal
        is one beacon to them, and says what it says without one. They do not look at the seal, so one made with another key reads
        the same. Two beacons in one packet, a beacon that lacks a byte and one with a byte more are none, with a seal or
        without. Before, a beacon with a seal was none: a flight that seals would have shown nothing."""
        for _ in range(20):
            b = any_beacon()
            plain, sealed, other = beacon.encode(b), seal.close(KEYS[0], b), seal.close(KEYS[1], b)
            self.assertEqual([logs.one_beacon(data) for data in (plain, sealed, other)], [b, b, b])
            for data in (plain + sealed, sealed + plain, sealed + sealed, sealed[:-1], sealed + b"\0", plain[:-1], plain + b"\0",
                         plain + sealed[43:48], b""):
                self.assertIsNone(logs.one_beacon(data), data.hex())

    def test_a_flight_that_seals_scores_and_shows_as_the_same_flight_without_a_seal(self):
        """The made-up flight, written twice: as it is, and with a seal on every beacon, on the card, in the receive log and in the
        satellite messages. The scorer's report is the same, and so is all that the pages show at six moments from the ground to
        the landing, but for one note: nobody gave the key, so nobody looked at the seals. Before, the scorer and the pages found
        no beacon in the logs of a flight that seals."""
        def with_a_seal(x):
            return seal.close(KEYS[0], x) if isinstance(x, Beacon) else packets.encode(x)

        def flight(folder, pack):
            with mock.patch.object(simulate_flight, "data", pack):
                f = simulate_flight.Flight()
                files = f.save(folder)
                sizes = {len(bytes.fromhex(row.split(",")[-1])) for path in (files["radio"][0], files["inbox"])
                         for row in path.read_text().splitlines()[1:] if ",good," in row}
                out = [score.Score(score.Flight(**files), True).report()]
                for until in (-300, 600, 3003, 6100, 7400, simulate_flight.LAST + 600):
                    files = f.save(folder, until)
                    out.append(live.look(simulate_flight.T0 + until, radio=files["radio"][0], inbox=files["inbox"],
                                         record=files["record"], station=files["stations"][0]))
                return sizes, out

        with tempfile.TemporaryDirectory() as folder:                   # one folder for both, so that no name in a result differs
            (plain, without), (sealed, with_one) = flight(folder, simulate_flight.data), flight(folder, with_a_seal)
        self.assertEqual((plain, sealed), ({45}, {50}))
        with_one[0], notes = re.subn(r"- Beacons by radio that carry a seal: 804\. No key was given \(--key\), .*\n", "", with_one[0])
        for page in with_one[1:]:
            page["notes"], said = [x for x in page["notes"] if "No key was given" not in x], len(page["notes"])
            notes += said - len(page["notes"])
        self.assertEqual(notes, 7)
        self.assertEqual(with_one, without)
        self.assertIn("# Flight score: ", without[0])
        self.assertEqual([x["phase"] for x in without[1:]], ["ground", "rising", "rising", "falling", "falling", "landed"])


def made(n, seconds=None, **changes):
    """The payload's beacon number n. It is made 10 s after the one before it, or at this second."""
    return Beacon(**{"valid": FIX, "counter": n, "time": T0 + (10 * n if seconds is None else seconds), "alt_cm": 1000 * n, **changes})


class Rule(unittest.TestCase):
    """logs.by_seal(): o is a beacon of ours, c a copy of one, s a stranger's, and u one of which nobody can tell."""

    def marks(self, heard, key=KEYS[0], wait=120, **more):
        """heard: [(second at which it is heard, beacon, the key that made its seal, or None)]."""
        rows = [(T0 + t, seal.close(k, b) if k else beacon.encode(b), b) for t, b, k in heard]
        return "".join(mark[0] for mark in logs.by_seal(key, rows, wait, **more))

    def told(self, ours, others, mark):
        """The others are told from ours, wherever they come between them."""
        heard = sorted([(*x, "o") for x in ours] + [(*x, mark) for x in others], key=lambda x: x[0])
        self.assertEqual(self.marks([x[:3] for x in heard]), "".join(x[3] for x in heard))

    def test_without_a_key_nobody_is_judged(self):
        heard = [(10 * n + 1, made(n), (None, KEYS[0], KEYS[1])[n % 3]) for n in range(30)] + [(302, made(3), KEYS[0])]
        self.assertEqual(self.marks(heard, None), "o" * 31)

    def test_a_beacon_without_our_seal_is_a_strangers_while_ours_are_heard(self):
        """Without a seal, or with one that another key made. Also if it says the same as one of ours."""
        ours = [(10 * n + 1, made(n), KEYS[0]) for n in range(10)]
        for key in (None, KEYS[1]):
            self.told(ours, [(10 * n + 4, made(n, lat_e7=500), key) for n in range(10)], "s")
            self.told(ours, [(10 * n + 4, made(n), key) for n in range(10)], "s")

    def test_how_long_a_beacon_of_ours_speaks_for_the_others(self):
        """To both sides: 120 s by radio and 900 s by satellite, and not a tenth of a second more."""
        self.assertEqual(logs.WAIT, (120, 900))
        for wait in logs.WAIT:
            for off, mark in ((1, "s"), (wait, "s"), (wait + 0.1, "u")):
                self.assertEqual(self.marks([(1000, made(5), KEYS[0]), (1000 + off, made(6), None)], wait=wait), "o" + mark)
                self.assertEqual(self.marks([(1000 - off, made(6), None), (1000, made(5), KEYS[0])], wait=wait), mark + "o")
        back = [(1000, made(1), KEYS[0]), (1010, made(2), KEYS[0]), (500, made(3), KEYS[0]), (505, made(4), None)]
        self.assertEqual(self.marks(back), "ooos")                              # somebody set the clock back
        self.assertEqual(self.marks(back[:2] + [(500 + 10 * k, made(3 + k), None) for k in range(60)]), "oo" + "u" * 60)
        self.assertEqual(self.marks([(1000, made(1), KEYS[0]), (999.9, made(2), None)]), "os")      # as clocks do that are kept right
        lost = [(1000, made(1), None), *((500 + 10 * k, made(2 + k), None) for k in range(49)), (990, made(51), KEYS[0])]
        self.assertEqual(self.marks(lost), "u" * 38 + "s" * 12 + "o")            # it has its key back long after the clock was set back

    def test_a_lost_key_and_a_wrong_key_file(self):
        """No beacon is proven: all count as before there were seals, and each is marked. If the payload loses its key in the flight,
        its beacons are left out for two minutes and then count again."""
        self.assertEqual(self.marks([(10 * n, made(n), None) for n in range(9)]), "u" * 9)
        self.assertEqual(self.marks([(10 * n, made(n), KEYS[1]) for n in range(9)]), "u" * 9)
        self.assertEqual(self.marks([(10 * n, made(n), KEYS[0] if n < 5 else None) for n in range(30)]), "o" * 5 + "s" * 12 + "u" * 13)

    def test_a_copy_does_not_stand_for_ours(self):
        """The payload has lost its key at second 50, and somebody sends one of its old beacons again and again, one with a GPS time or
        one without. The payload's own beacons are left out for two minutes, as they are without him."""
        for valid in (FIX, 0):
            ours = [(10 * n, made(n, valid=valid), KEYS[0] if n < 5 else None) for n in range(40)]
            heard = sorted(ours + [(10 * n + 5, made(3, valid=valid), KEYS[0]) for n in range(5, 40)], key=lambda x: x[0])
            marks = self.marks(heard)
            self.assertEqual("".join(m for m, x in zip(marks, heard) if x[0] % 10 == 0), "o" * 5 + "s" * 12 + "u" * 23)
            self.assertEqual("".join(m for m, x in zip(marks, heard) if x[0] % 10), "c" * 35)

    def test_the_card_vouches(self):
        """The payload made what its card has, with a seal or without."""
        heard = [(10 * n, made(n), None) for n in range(4)] + [(41, made(4, lat_e7=500), None)]
        self.assertEqual(self.marks(heard, known={made(n) for n in range(4)}), "oooos")

    def test_a_copy_of_ours_after_a_newer_one(self):
        """Somebody hears our beacons and sends them again, with their right seals: one of long ago, the newest one, one that the
        receiver had missed, and everything from the start on, two minutes late."""
        ours = [(10 * n + 1, made(n), KEYS[0]) for n in range(40)]
        self.told(ours, [(205, made(3), KEYS[0]), (392, made(39), KEYS[0]), (393, made(39), KEYS[0])], "c")
        self.told([x for x in ours if x[1].counter != 20], [(232, made(20), KEYS[0])], "c")
        self.told(ours, [(10 * n + 126, made(n), KEYS[0]) for n in range(40)], "c")
        slow = [(t - 100, b, k) for t, b, k in ours if b.counter != 20]         # our clock is behind, by less than two minutes
        self.told(slow, [(132, made(20), KEYS[0])], "c")

    def test_what_is_no_copy(self):
        """The payload's own ways. Its GPS falls silent, and the next counts carry its last date. Its logger starts again and counts from
        0, at first without a GPS time. Or its GPS first gives one or three dates that lie five hours ahead, or two that lie 19 years
        ahead, as one does that counts the weeks wrongly: if they stayed, all that comes after the new start would be a copy."""
        start = [(10 * n + 1, made(n), KEYS[0]) for n in range(100, 130)]
        silent = [(1301 + 10 * k, made(130 + k, 1290), KEYS[0]) for k in range(3)]
        ahead = [(1301 + 10 * k, made(130 + k, 1300 + 10 * k + 1024 * 7 * 86400), KEYS[0]) for k in range(2)]
        odd = [(1301, made(130, 1300 + 5 * 3600), KEYS[0])]
        again = [(1401 + 10 * n, made(n, 1400 + 10 * n) if n > 2 else made(n, -T0, valid=0), KEYS[0]) for n in range(20)]
        self.assertEqual(self.marks(start + silent + again), "o" * 53)
        self.assertEqual(self.marks(start + ahead + again), "o" * 52)
        self.assertEqual((self.marks(start + odd + again), self.marks(odd + again)), ("o" * 51, "o" * 21))
        hours = [(1301 + 10 * k, made(130 + k, 1300 + 10 * k + 5 * 3600), KEYS[0]) for k in range(3)]
        self.assertEqual(self.marks(start + hours + again), "o" * 53)
        self.told(start + again, [(1455, made(120), KEYS[0]), (1600, made(4, 1440), KEYS[0])], "c")      # one from each start

    def test_what_stays_open(self):
        """Held here, so that nobody takes the rule for more than it is. While ours are not heard, somebody can send one that we missed,
        as late as he likes. After a new start of the logger he can send those that we missed before it, but that lets no others
        through. One that we missed and that has no GPS time passes too. After a new start a beacon of ours is taken for a copy while
        its GPS says a time from before that. And if our clock is behind by more than two minutes, one that we missed passes."""
        ours = [(10 * n + 1, made(n), KEYS[0]) for n in range(20)]
        self.assertEqual(self.marks(ours + [(3000, made(25), KEYS[0])]), "o" * 21)
        again = [(401 + 10 * n, made(n, 400 + 10 * n), KEYS[0]) for n in range(10) if n != 5]
        missed = [(502, made(21), KEYS[0]), (503, made(22), KEYS[0]), (504, made(5, 450), KEYS[0])]
        self.assertEqual(self.marks(ours + again + missed), "o" * 31 + "c")
        self.assertEqual(self.marks([(10 * k, made(n, valid=0), KEYS[0]) for k, n in enumerate((7, 8, 5, 5, 7))]), "ooocc")
        behind = [(10 * k, made(n, 121 + 10 * n), KEYS[0]) for k, n in enumerate((0, 1, 3, 4, 2, 4))]
        self.assertEqual(self.marks(behind), "oooooc")
        self.assertEqual(self.marks(ours + [(211, made(0, 100), KEYS[0]), (221, made(1, 220), KEYS[0])]), "o" * 20 + "co")


class Judged(unittest.TestCase):
    """The logs, the scorer and the pages with the key of the flight."""
    key = KEYS[0]

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)

    def flight(self, sealed=lambda b: True):
        """The made-up flight, with a seal on the beacons that `sealed` picks."""
        def pack(x):
            if not isinstance(x, Beacon):
                return packets.encode(x)
            return seal.close(self.key, x) if sealed(x) else beacon.encode(x)
        f = Flight()
        save = f.save

        def saved(until=LAST + 600, folder=self.folder):
            with mock.patch.object(simulate_flight, "data", pack):
                return save(folder, until)
        f.save = saved
        return f

    def also(self, path, more):
        """Puts more rows into a receive log, each at its place in time: [(second at which it is heard, bytes)]."""
        head, *rows = path.read_text().splitlines()
        rows = [(float(row.split(",")[0]), row) for row in rows]
        rows += [(T0 + t, f"{T0 + t:.3f},good,{len(raw)},-60,9.5,2100,{raw.hex()}") for t, raw in more]
        path.write_text("\n".join([head, *(row for _, row in sorted(rows))]) + "\n")

    def look(self, files, second, key):
        return live.look(T0 + second, radio=files["radio"][0], inbox=files["inbox"], record=files["record"], station=files["stations"][0],
                         key=key)

    def shown(self, page):
        """All that the page shows but its notes and its warnings. The number of rows of the receive log is with it, but not shown."""
        return {k: v for k, v in page.items() if k not in ("notes", "warnings", "rows")}

    def test_the_receive_log(self):
        ours = [made(n) for n in range(30)]
        path = self.folder / "radio.csv"
        path.write_text("time,result,size,rssi_dbm,snr_db,offset_hz,data\n")
        self.also(path, [(10 * b.counter + 1, seal.close(self.key, b)) for b in ours]
                  + [(10 * n + 4, beacon.encode(made(n, lat_e7=5))) for n in range(7)]
                  + [(10 * n + 126, seal.close(self.key, ours[n])) for n in range(4)])
        log = logs.Log(path, key=self.key)
        self.assertEqual(([b for _, b in log.heard], log.left, log.unsure, log.wrong), (ours, {logs.STRANGE: 7, logs.LATE: 4}, set(), 0))
        self.assertEqual((sum(len(run.rows) for run in log.runs), log.sealed), (41, 34))             # they are heard all the same
        plain, other = logs.Log(path), logs.Log(path, key=KEYS[1])
        self.assertEqual([(len(list(x.heard)), x.left, len(x.unsure), x.sealed) for x in (plain, other)],
                         [(41, {}, 0, 34), (41, {}, 37, 34)])
        self.also(path, [(500, beacon.encode(ours[29]))])                       # what is ours by another row is not in doubt
        self.assertEqual(logs.Log(path, key=self.key).unsure, set())

    def test_the_satellite_log(self):
        """Ours of the seconds 0, 600 and 300, in that order: mail. The last one counts, but it does not stand for ours. So a stranger's
        900 s after the second one is left out, and one that comes a second later is in doubt."""
        ours = [made(0), made(60), made(30)]
        strangers = [made(150, lat_e7=5), made(151, lat_e7=5)]
        path = self.folder / "inbox.csv"
        rows = [(t, seal.close(self.key, b)) for t, b in zip((100, 700, 750), ours)]
        rows += [(t, beacon.encode(b)) for t, b in zip((1600, 1601), strangers)]
        path.write_text("received,route,momsn,transmitted,result,data\n"
                        + "".join(f"{T0 + t:.3f},mail,{n},{T0 + t - 20},good,{raw.hex()}\n" for n, (t, raw) in enumerate(rows)))
        messages, bad, _, strange, unsure = logs.read_inbox(path, key=self.key)
        self.assertEqual((set(messages), bad, strange, unsure), ({*ours, strangers[1]}, 0, 1, {strangers[1]}))
        messages, bad, _, strange, unsure = logs.read_inbox(path)
        self.assertEqual((set(messages), bad, strange, unsure), ({*ours, *strangers}, 0, 0, set()))
        with path.open("a") as f:
            f.write(f"{T0 + 2000:.3f},mail,9,{T0 + 1980},good,{beacon.encode(ours[2]).hex()}\n")
        self.assertEqual(logs.read_inbox(path, key=self.key)[4], {strangers[1]})    # what is ours by another row is not in doubt

    def test_a_message_that_somebody_else_mails(self):
        """He has heard no radio beacon of his own through our receiver, only his message is there. It is left out, with a word."""
        files = self.flight().save()
        clean, last = score.Flight(**files, key=self.key), files["inbox"].read_text().splitlines()[-1].split(",")
        with files["inbox"].open("a") as f:
            f.write(",".join([*last[:5], beacon.encode(made(700, lat_e7=5)).hex()]) + "\n")
        found = score.Flight(**files, key=self.key)
        self.assertEqual(found.messages, clean.messages)
        self.assertEqual([x[-68:] for x in found.notes if x not in clean.notes],
                         ["minutes: 0 by radio and 1 satellite messages. Somebody else sent them."[-68:]])
        self.assertEqual(len(score.Flight(**files).messages), len(clean.messages) + 1)

    def test_a_stranger_changes_nothing(self):
        """For 15 minutes of the climb somebody sends two beacons of his own after each of ours, 55 km further north, and everything of
        ours a second time, two minutes late. With the key the page and the marks are those of the flight without him. Without it
        they are not, and the scorer says that nobody looked at the seals."""
        f = self.flight()
        files = f.save(3003)
        page, none = self.look(files, 3003, self.key), self.look(files, 3003, None)
        self.assertEqual(self.shown(none), self.shown(page))                    # he is not there yet
        files = f.save()
        clean = score.Score(score.Flight(**files, key=self.key), True)
        his = [t for t in sorted(f.stations[0].heard) if 2100 <= t <= 2980]
        rows = [(t + 1.25 + 3 * k, beacon.encode(replace(f.beacon(t), time=T0 + t + 3 * k, lat_e7=f.beacon(t).lat_e7 + 5_000_000)))
                for t in his for k in (1, 2)] + [(t + 121.75, seal.close(self.key, f.beacon(t))) for t in his]
        self.also(files["radio"][0], rows)
        found = score.Score(score.Flight(**files, key=self.key), True)
        said, before = ("\n".join(x for x in y.report().splitlines() if not x.startswith(("- Left out", "- Copies of our")))
                        for y in (found, clean))
        rejected = f"not counted: {len(his)} copies of our own beacons, {2 * len(his)} without the seal of this flight."
        self.assertIn(rejected, said)
        self.assertEqual(said.replace(rejected, "not counted: none."), before)
        notes = "\n".join(set(found.flight.notes) - set(clean.flight.notes))
        self.assertIn(f"in the same minutes: {2 * len(his):,} by radio and 0 satellite messages", notes)
        self.assertIn(f"after newer ones, and are left out: {len(his):,}.", notes)
        self.assertIn("No key was given (--key)", "\n".join(score.Flight(**files).notes))
        files = f.save(3003)
        self.also(files["radio"][0], [x for x in rows if x[0] <= 3003])
        found, misled = self.look(files, 3003, self.key), self.look(files, 3003, None)
        self.assertEqual((self.shown(found), found["warnings"]), (self.shown(page), page["warnings"]))
        self.assertEqual([x[:8] for x in found["notes"] if x not in page["notes"]], ["Left out", "Copies o"])
        self.assertNotEqual(self.shown(misled), self.shown(none))

    def test_a_payload_that_loses_its_key(self):
        """Its beacons go out without a seal from second 2000 on. For two minutes nothing counts, because that is what a stranger's
        beacons look like. Then the page follows them, and says that nobody can tell whose they are. After the flight the card tells."""
        f = self.flight(lambda b: b.time < T0 + 2000)
        whole = self.look(self.flight().save(3003), 3003, self.key)
        blind, late = self.look(f.save(2100), 2100, self.key), self.look(f.save(3003), 3003, self.key)
        words = "do not carry the seal of this flight"
        self.assertFalse(any(words in x for x in [*blind["warnings"], *whole["warnings"]]))
        self.assertEqual(sum(words in x for x in late["warnings"]), 1)
        self.assertEqual([x for x in late["warnings"] if words not in x], whole["warnings"])
        self.assertEqual(late["phase"], "rising")
        files = f.save()
        with_card, notes = ("\n".join(score.Flight(**{**files, "card": card}, key=self.key).notes) for card in (files["card"], None))
        self.assertNotIn("do not carry the seal", with_card)
        self.assertIn("Beacons that count although they do not carry the seal of this flight: ", notes)
        self.assertNotIn("is --key the key of this flight?", notes)

    def test_the_warning_ends_15_minutes_after_the_last_one(self):
        """The payload has no key from second 2000 to 2400. The beacons of the seconds 2120 to 2280 are in doubt."""
        f = self.flight(lambda b: not T0 + 2000 <= b.time < T0 + 2400)
        said = ["do not carry the seal" in "\n".join(self.look(f.save(t), t, self.key)["warnings"]) for t in (2300, 3100, 3200)]
        self.assertEqual(said, [True, True, False])

    def test_the_wrong_key_file(self):
        """Everything counts as without a key, and the page and the scorer say that no beacon carries that seal."""
        files = self.flight().save(3003)
        wrong, none = self.look(files, 3003, KEYS[1]), self.look(files, 3003, None)
        self.assertEqual(self.shown(wrong), self.shown(none))
        self.assertIn("do not carry the seal of this flight", wrong["warnings"][0])
        self.assertIn("is --key the key of this flight?", "\n".join(score.Flight(**{**files, "card": None}, key=KEYS[1]).notes))

    def test_a_key_needs_something_to_judge(self):
        path = self.folder / "a.key"
        path.write_text(seal.line(self.key))
        for main, args, why in ((dashboard.main, ["--beacons", "x"], "--key is for the beacons of --radio and --inbox"),
                                (score.main, ["--demo", "--out", "x"], "--demo takes no --key")):
            with contextlib.redirect_stderr(io.StringIO()) as said, mock.patch("sys.argv", ["x", *args, "--key", str(path)]):
                with self.assertRaises(SystemExit) as stop:
                    main()
            self.assertEqual((stop.exception.code, why in said.getvalue()), (2, True), said.getvalue())

    def test_the_key_is_in_nothing_that_goes_out(self):
        """Not in what the pages get and not in the scorer's three files. The programs are started as on the day, with --key FILE."""
        files, path = self.flight().save(), self.folder / "a.key"
        path.write_text(seal.line(self.key))
        page = dashboard.Flight({k: files[k] if k != "radio" else files[k][0] for k in ("radio", "inbox", "record")}, files["stations"][0],
                                lambda: T0 + 3003, key=self.key).look()
        out = self.folder / "out"
        with contextlib.redirect_stdout(io.StringIO()) as said:
            with mock.patch("sys.argv", ["score.py", "--out", str(out), "--key", str(path), "--radio", str(files["radio"][0]), "0", "0",
                                         "300", "--inbox", str(files["inbox"]), "--card", str(files["card"])]):
                score.main()
        texts = [json.dumps(page), said.getvalue(), *(p.read_text(encoding="utf-8") for p in out.iterdir())]
        self.assertEqual(len(texts), 5)
        for text in texts:
            self.assertNotIn("No key was given", text)
        with mock.patch.object(dashboard, "make_server") as server, contextlib.redirect_stdout(io.StringIO()):
            with mock.patch("sys.argv", ["dashboard.py", "--radio", str(files["radio"][0]), "--key", str(path)]):
                dashboard.main()
        self.assertEqual(server.call_args.args[-1].key, self.key)
        for text in texts:
            for i in range(27):
                self.assertNotIn(self.key.hex()[i : i + 6], text.lower())


class Seal(unittest.TestCase):
    def test_it_is_the_start_of_an_hmac(self):
        """Worked out here from the two hashes of RFC 2104, without the library's own function for it."""
        for key in KEYS:
            data = bytes(rng.randrange(256) for _ in range(45))
            padded = key + bytes(64 - len(key))
            inner = hashlib.sha256(bytes(x ^ 0x36 for x in padded) + data).digest()
            whole = hashlib.sha256(bytes(x ^ 0x5C for x in padded) + inner).digest()
            self.assertEqual(seal.make(key, data), whole[:5])
        self.assertEqual((seal.SIZE, seal.KEY), (5, 16))

    def test_one_changed_bit_anywhere_breaks_it(self):
        """In the beacon, in the seal or in the key: 360, 40 and 128 bits, each in turn."""
        key, data = KEYS[0], bytes(rng.randrange(256) for _ in range(45))
        good = seal.make(key, data)
        self.assertTrue(seal.right(key, data, good))
        self.assertTrue(seal.right(key, data, bytearray(good)))
        for other in flips(data):
            self.assertFalse(seal.right(key, other, good))
        for other in flips(good):
            self.assertFalse(seal.right(key, data, other))
        for other in flips(key):
            self.assertFalse(seal.right(other, data, good))
        self.assertFalse(seal.right(key, data, good[:4]))
        self.assertFalse(seal.right(key, data, good + b"\0"))
        self.assertFalse(seal.right(key, data, b""))

    def test_a_key_has_16_bytes(self):
        for size in (0, 15, 17, 32):
            for use in (lambda key: seal.make(key, b"x"), lambda key: seal.right(key, b"x", bytes(5)), seal.line):
                with self.assertRaises(ValueError):
                    use(bytes(size))


class Sealed(unittest.TestCase):
    """A beacon with its seal, as a radio packet, a satellite message or a part of a file: 50 bytes, version 02."""

    def test_what_is_closed_can_be_read(self):
        for key in KEYS:
            b = any_beacon()
            plain, raw = beacon.encode(b), seal.close(key, b)
            self.assertEqual((len(raw), raw[:2], raw[2], raw[3:43]), (50, plain[:2], 2, plain[3:43]))
            self.assertEqual((raw[43:48], raw[48:]), (seal.make(key, raw[:43]), crc16(raw[:48]).to_bytes(2, "big")))
            self.assertEqual((beacon.read(raw), beacon.one(raw), beacon.decode(raw)),
                             (([(b, raw, raw[43:48])], 0), (b, raw, raw[43:48]), ([b], 0)))
            self.assertEqual((beacon.read(plain), beacon.one(plain), beacon.decode(plain)),
                             (([(b, plain, None)], 0), (b, plain, None), ([b], 0)))
            others = plain, raw[:45], raw[:48], raw[:49], raw + bytes(1), plain + raw[43:48], raw[:43] + raw[45:] + raw[43:45]
            self.assertEqual((seal.proven(key, raw), [seal.proven(key, other) for other in others]), (True, [False] * 7))
        self.assertEqual((beacon.SIZE, beacon.SEAL, beacon.VERSION, beacon.SEALED, beacon.SIZES), (45, seal.SIZE, 1, 2, {1: 45, 2: 50}))

    def test_a_sealed_beacon_costs_one_satellite_credit(self):
        """One credit pays for 50 bytes of a satellite message (docs/PARTS_LIST.md), and a byte more costs a second credit for every
        message of the flight. So a sealed beacon has no room left: whoever adds a byte to it has to take one away."""
        self.assertLessEqual(max(beacon.SIZES.values()), 50)
        self.assertLessEqual(len(seal.close(KEYS[0], any_beacon())), 50)

    def test_a_flipped_bit_is_damage_and_a_new_checksum_makes_no_right_seal(self):
        """Each of the 400 bits in turn, in what the beacon says, in its seal and in its checksum. As it is, the beacon is not read
        at all: that is damage, and nobody is taken for a stranger. With the checksum worked out anew, which anybody can do, it is
        read and proves nothing. Neither does the key of another flight."""
        key, b = KEYS[1], any_beacon()
        raw, read = seal.close(key, b), 0
        for other in flips(raw):
            self.assertEqual(beacon.read(other)[0], [])
        for other in flips(raw[:48]):
            for _, data, _ in beacon.read(other + crc16(other).to_bytes(2, "big"))[0]:
                read += 1
                self.assertFalse(seal.proven(key, data))
        self.assertEqual(read, 360)             # all but the 24 bits that say that this is a beacon, and of which kind
        self.assertEqual((seal.proven(key, raw), seal.proven(KEYS[2], raw)), (True, False))
        self.assertEqual([seal.right(key, raw[:43], x) for x in (raw[43:48], raw[43:47], raw[43:49], b"", None)], [True] + [False] * 4)

    def test_both_kinds_in_one_file(self):
        """As on the card or in the receiver's file: rubbish first, then beacons with and without a seal. The file ends in the
        middle of a sealed one."""
        key, (a, b, c, d) = KEYS[5], [any_beacon() for _ in range(4)]
        stream = b"\x00\xa5\x7f" + beacon.encode(a) + seal.close(key, b) + beacon.encode(c) + seal.close(key, d)[:47]
        found, skipped = beacon.read(stream)
        self.assertEqual(([x for x, _, _ in found], [mark for _, _, mark in found], skipped),
                         ([a, b, c], [None, seal.close(key, b)[43:48], None], 3))
        self.assertEqual([seal.proven(key, data) for _, data, _ in found], [False, True, False])
        self.assertEqual(beacon.decode(stream), ([a, b, c], 3))

    def test_a_file_that_ends_in_the_middle_of_a_beacon(self):
        """Somebody is still writing it. Nothing of the unfinished beacon counts as skipped, whatever its kind and at every length."""
        key, b = KEYS[6], any_beacon()
        for whole in (beacon.encode(b), seal.close(key, b)):
            for cut in range(1, len(whole)):
                self.assertEqual(beacon.read(whole + whole[:cut]), (beacon.read(whole)[0], 0), cut)
                self.assertEqual((beacon.read(whole[:cut]), beacon.one(whole[:cut])), (([], 0), None), cut)
            # and what begins like a beacon inside the unfinished one does not move the place from where nothing is counted
            self.assertEqual(beacon.read(b"zz" + whole[:20] + b"\xa5" + whole[:3]), ([], 2))

    def test_rubbish_that_begins_like_a_beacon_hides_no_whole_one(self):
        """Bytes like the start of a beacon, and then a whole beacon ends the file. Where the rubbish begins, fewer bytes are left
        than a sealed beacon has: it could be one that somebody is still writing. The whole one after it shows that it is not."""
        key, b = KEYS[8], any_beacon()
        for whole in (beacon.encode(b), seal.close(key, b)):
            for rubbish in (b"\xa5\x5b\x02", b"\xa5\x5b\x02\x00", b"\xa5\x5b", b"\xa5", b"\xa5\x5b\x01", b"\xa5\x5b\x02" * 3,
                            seal.close(key, b)[:47], beacon.encode(b)[:44]):
                found, skipped = beacon.read(rubbish + whole)
                self.assertEqual(([x for x, _, _ in found], skipped), ([b], len(rubbish)), rubbish)

    def test_exactly_one(self):
        """What a radio packet or a satellite message has to be: one whole beacon and nothing else."""
        key, b = KEYS[7], any_beacon()
        plain, sealed, third = beacon.encode(b), seal.close(key, b), beacon.body(b, 3)

        def summed(data):
            return data + crc16(data).to_bytes(2, "big")

        for data, good in ((plain, True), (sealed, True), (sealed[:45], False), (sealed[:49], False), (plain + bytes(5), False),
                           (plain + plain, False), (sealed + sealed, False), (plain + sealed, False), (b"\0" + plain, False),
                           (sealed + b"\0", False), (plain[:44], False), (b"", False), (summed(third), False),
                           (summed(third + bytes(5)), False), (summed(sealed[:43]), False), (summed(plain[:43] + sealed[43:48]), False)):
            self.assertEqual(beacon.one(data) is not None, good, data.hex())


class KeyFile(unittest.TestCase):
    def test_what_is_written_can_be_read(self):
        for key in KEYS:
            text = seal.line(key)
            self.assertEqual((len(text), text[-1], text[32]), (38, "\n", " "))
            for form in (text, text[:-1], text[:-1] + "\r\n", text.upper(), text + "\n\r\n"):
                self.assertEqual(seal.read(form), key)

    def test_a_damaged_file_is_refused(self):
        """Each character in turn made into another hex digit, into a letter that is none, or left out. And more or less than a key."""
        text = seal.line(KEYS[1])[:-1]
        for i in range(len(text)):
            for other in ("0" if text[i] != "0" else "1", "g", ""):
                with self.assertRaises(ValueError, msg=(i, other)):
                    seal.read(text[:i] + other + text[i + 1 :])
        for other in ("", "\n", text + " ", " " + text, text + "0", text + "\n" + text, text + "\nx", text.replace(" ", "  "),
                      text.replace(" ", "\t"), "\ufeff" + text, text[:32], text[:32] + " ", text[33:]):
            with self.assertRaises(ValueError, msg=other):
                seal.read(other)

    def test_one_flipped_bit_in_a_key_or_its_check_is_always_seen(self):
        """That is why the check is a CRC and not the start of a hash: for 16 bytes it misses no single bit, whatever the key."""
        for key in KEYS:
            check = crc16(key)
            self.assertTrue(all(crc16(other) != check for other in flips(key)))

    def test_keys_in_other_text(self):
        """As check.py looks for them. A run of hex digits that is longer is not a key, nor is one whose check does not fit."""
        a, b = seal.line(KEYS[2])[:-1], seal.line(KEYS[3])[:-1]
        text = f"the key: {a}\nand\t{b.upper()}."
        self.assertEqual(seal.found(text), [(9, KEYS[2]), (text.index("\t") + 1, KEYS[3])])
        wrong = a[:-1] + ("0" if a[-1] != "0" else "1")
        for other in ("", "f" + a, a + "0", wrong, a.replace(" ", "\n"), "0123456789abcdef" * 4, "f6e1c1f2 " * 9):
            self.assertEqual(seal.found(other), [], other)


class Command(unittest.TestCase):
    def run_it(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                seal.main(list(args))
                code = 0
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue() + (code if isinstance(code, str) else "")

    def hidden(self, key, said):
        """No six digits of the key in a row, in small letters or capitals."""
        for i in range(2 * seal.KEY - 5):
            self.assertNotIn(key.hex()[i : i + 6], said.lower())

    def test_new_makes_a_key_once_and_never_shows_it(self):
        """The key is what the system's source of random bytes gives. The name of its file has to end in .key: git ignores such a file."""
        with tempfile.TemporaryDirectory() as folder:
            path, key = pathlib.Path(folder, "flight 1.key"), KEYS[3]
            with mock.patch("secrets.token_bytes", lambda n: key[:n]):
                code, said = self.run_it("new", str(path))
            raw = path.read_bytes()
            self.assertEqual((code, raw), (0, seal.line(key).encode()))
            self.assertIn(f"check digits {crc16(key):04x}", said)
            self.hidden(key, said)
            code, _ = self.run_it("new", str(path))                     # a second key for the same flight would not fit the payload's
            self.assertTrue(isinstance(code, str) and "there already" in code)
            self.assertEqual(path.read_bytes(), raw)
            code, said = self.run_it("check", str(path))
            self.assertEqual(code, 0)
            self.hidden(key, said)
            if os.name != "nt":
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)        # nobody else on this computer reads it
            made = [pathlib.Path(folder, name) for name in ("b.key", "C.KEY")]
            for room in ({"side_effect": OSError(28, "No space left on device")}, {"return_value": 10}):        # for nothing, for a part
                with mock.patch("os.write", **room):
                    code, _ = self.run_it("new", str(made[0]))
                self.assertIn("No space left on device", str(code))
                self.assertFalse(made[0].exists())                      # what is left would stand in the way of the next try
            self.assertEqual([self.run_it("new", str(p))[0] for p in made], [0, 0])
            self.assertEqual(len({raw, *(p.read_bytes() for p in made)}), 3)
            for name, why in (("key.txt", "has to end in .key"), ("key", "has to end in .key"), ("no/a.key", ""), ("", "")):
                code, said = self.run_it("new", str(pathlib.Path(folder, name)))
                self.assertTrue(isinstance(code, str) and why in code, (name, code))
            self.assertEqual(sorted(p.name for p in pathlib.Path(folder).iterdir()), ["C.KEY", "b.key", "flight 1.key"])

    def test_load_ends_the_program_without_a_whole_key(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder, "a.key")
            short = seal.line(KEYS[4])[1:].encode()
            for raw, why in ((None, "a.key"), (b"", "not a key file"), (b"\xff" * 38, ""), (short, "not a key file")):
                if raw is not None:
                    path.write_bytes(raw)
                with self.assertRaises(SystemExit) as stop:
                    seal.load(path)
                self.assertTrue(str(path) in stop.exception.code and why in stop.exception.code, stop.exception.code)
                self.hidden(KEYS[4], stop.exception.code)
            path.write_text(seal.line(KEYS[4]))
            self.assertEqual(seal.load(path), KEYS[4])

    def test_check_refuses_what_is_no_key(self):
        with tempfile.TemporaryDirectory() as folder:
            path, text = pathlib.Path(folder, "key.txt"), seal.line(KEYS[4])
            other = text[:-2] + ("0" if text[-2] != "0" else "1") + "\n"          # its last check digit is another one
            for raw, why in ((b"hello\n", "not a key file"), (text.replace(" ", "  ").encode(), "not a key file"),
                             (other.encode(), "do not fit"), (b"\xff\xfe" + text.encode("utf-16-le"), "")):
                path.write_bytes(raw)
                code, said = self.run_it("check", str(path))
                self.assertTrue(isinstance(code, str) and why in code, (raw, code))
                self.hidden(KEYS[4], said)                              # a damaged file is a key with one digit wrong
            code, said = self.run_it("check", str(pathlib.Path(folder, "none.txt")))
            self.assertTrue(isinstance(code, str))
        for args in ((), ("new",), ("make", "x"), ("check", "a", "b")):
            code, said = self.run_it(*args)
            self.assertTrue(isinstance(code, str) and "seal.py new FILE" in code, args)


if __name__ == "__main__":
    unittest.main()
