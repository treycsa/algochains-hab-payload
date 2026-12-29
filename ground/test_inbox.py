"""python -m unittest test_inbox   (from this folder)

The mail server and the web deliveries here are made up from the maker's pages. No real modem, mailbox or
message was used. Positions are near 0 N 0 E, the IMEI is the maker's own example.
"""
import contextlib
import csv
import email
import email.policy
import functools
import html
import http.client
import imaplib
import io
import json
import os
import pathlib
import random
import re
import secrets
import shutil
import socket
import socketserver
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
from unittest import mock

import beacon
import inbox
import logs
import seal
from dashboard import Source, make_server
from stats import summarise_beacons

IMEI, OTHER = "300434065264590", "123456789012345"
T = 1_800_000_000                                  # 15 January 2027, 08:00:00 UTC
WORD, LEFT, RIGHT = ("w" + secrets.token_hex(12) for _ in range(3))
PASSWORD = LEFT + '"\\ ' + RIGHT                   # with characters that IMAP has to quote
if hasattr(time, "tzset"):                         # local time taken for UTC must also show on a computer that runs on UTC
    os.environ["TZ"] = "IST-5:30"
    time.tzset()


def packet(n=1, valid=beacon.FIX):
    """Beacon n, sent at T + 10 n seconds from n km up."""
    return beacon.encode(beacon.Beacon(valid, n, T + 10 * n, 300 * n, 900 * n, 100_000 * n))


def mail(data, n=507, sent=T, imei=IMEI, subject=None, kind="plain", encoding="8bit", attach=True, digits=None, received=()):
    lines = [("IMEI", imei), ("MOMSN", n), ("Transmit Time", time.strftime("%Y-%m-%dT%H:%M:%SZ UTC", time.gmtime(sent))),
             ("Iridium Latitude", "0.0012"), ("Iridium Longitude", "0.0034"), ("Iridium CEP", "3.0"),
             ("Data", data.hex() if digits is None else digits)]
    junk = data.decode("latin-1")                  # the maker's last line is the message itself as text
    plain = "\n".join(f"{k}: {v}" for k, v in lines)
    texts = {"plain": f"{plain}\n\n{junk}\n",
             "html": "<html><body><p>" + "<br>\n".join(f"<b>{k}:</b>&nbsp;{v}" for k, v in lines) + f"</p>\n<p>{junk}</p></body></html>",
             "bold": "<br>".join(f"<b>{k}</b> :\u00a0{v}" for k, v in lines) + f"<br>{junk}",
             "folded": plain.replace(" ", "\n") + f"<br>{junk}",
             "pre": f"<div>Hello</div><pre>{plain}\n\n{html.escape(junk)}</pre>",
             "table": "<table>" + "".join(f"<tr><td>{k}:</td>\n<td>{v}</td></tr>" for k, v in lines) + f"</table>{html.escape(junk)}"}
    charset = "latin-1" if encoding == "8bit" else "utf-8"
    m = EmailMessage()
    for when in received:                          # every server puts its own line on top
        m["Received"] = f"from a.invalid by b.invalid; {when}"
    m["Subject"] = subject or f"Message {n} from RockBLOCK {imei}"
    first, *second = kind.split("+")
    m.set_content(texts[first], subtype="plain" if first == "plain" else "html", charset=charset, cte=encoding)
    for other in second:
        m.add_alternative(texts[other], subtype="html", charset=charset, cte=encoding)
    if attach:
        m.add_attachment(data, maintype="application", subtype="octet-stream", filename=f"{imei}-{n}.bin")
    return m.as_bytes(policy=email.policy.SMTP)


def form(message, n=507, sent=T, imei=IMEI, **change):
    """A web delivery like the example on the maker's page, with spaces in the hex."""
    digits = message.hex()
    return urllib.parse.urlencode({
        "imei": imei, "serial": "12345", "momsn": n, "transmit_time": time.strftime("%y-%m-%d %H:%M:%S", time.gmtime(sent)),
        "iridium_latitude": "0.0012", "iridium_longitude": "0.0034", "iridium_cep": "3",
        "data": " ".join(digits[i:i + 16] for i in range(0, len(digits), 16)), **change})


def sealed(n=1):
    """Beacon n as packet() has it, with a seal. The key is made up here: no flight has it."""
    return seal.close(bytes(range(16)), beacon.Beacon(beacon.FIX, n, T + 10 * n, 300 * n, 900 * n, 100_000 * n))


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(self.look_for_secrets)                     # runs after all programs and servers have ended
        self.dir = pathlib.Path(folder.name)
        self.name = str(self.dir / "flight1")
        self.csv, self.bin = pathlib.Path(self.name + ".csv"), pathlib.Path(self.name + ".bin")
        self.screen = io.StringIO()
        for stream in ("stdout", "stderr"):
            self.use(mock.patch.object(sys, stream, self.screen))

    def use(self, patch):
        self.addCleanup(patch.stop)
        return patch.start()

    def look_for_secrets(self):
        written = self.screen.getvalue().encode() + b"".join(p.read_bytes() for p in self.dir.rglob("*") if p.is_file())
        for unwanted in (WORD, LEFT, RIGHT, "Traceback"):
            self.assertNotIn(unwanted.encode(), written)

    def rows(self):
        with open(self.csv, newline="") as f:
            return [tuple(r.values()) for r in csv.DictReader(f)]

    def numbers(self):
        return [int(r[2]) for r in self.rows()]

    def files(self):
        return self.csv.read_bytes(), self.bin.read_bytes() if self.bin.exists() else b""

    def serve(self, server):
        threading.Thread(target=server.serve_forever, args=[0.02], daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def post(self, body):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("POST", "/" + WORD, body, {"Content-Type": "application/x-www-form-urlencoded"})
            return c.getresponse().status
        finally:
            c.close()

    def shown(self, text, times=1):
        """The line for the crew comes after the answer."""
        for _ in range(100):
            if self.screen.getvalue().count(text) >= times:
                break
            time.sleep(0.02)
        self.assertEqual(self.screen.getvalue().count(text), times, text)

    def raw(self, data):
        """Send exactly these bytes to the web route and return the connection."""
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        self.addCleanup(s.close)
        s.sendall(data)
        return s


class Reading(Case):
    def test_every_form_of_the_makers_mail(self):
        for kind in ("plain", "html", "bold", "folded", "pre", "table", "plain+html"):
            for encoding in ("8bit", "quoted-printable", "base64"):
                for attach in (True, False):
                    with self.subTest(kind=kind, encoding=encoding, attach=attach):
                        self.assertEqual(inbox.read_mail(mail(packet(), kind=kind, encoding=encoding, attach=attach)),
                                         (IMEI, 507, T, packet()))

    def test_the_junk_at_the_end_of_the_mail_changes_nothing(self):
        rng = random.Random(1)
        for data in (b"\nIMEI: 1\nMOMSN: 2\nTransmit Time: 3\nData: 04\n", *(rng.randbytes(45) for _ in range(300))):
            for kind in ("plain", "bold"):
                self.assertEqual(inbox.read_mail(mail(data, kind=kind, attach=False))[3], data)

    def test_data_line_cut_off(self):
        for digits in (89, 88, 37, 1, 0):
            cut = packet().hex()[:digits]
            self.assertEqual(inbox.read_mail(mail(packet(), digits=cut))[3], packet())            # the attachment is whole
            self.assertEqual(inbox.read_mail(mail(packet(), digits=cut, attach=False))[3], packet()[:digits // 2])
        self.assertEqual(inbox.read_mail(mail(b"Hello World RockBLOCK", digits="48656c6c6f"))[3], b"Hello World RockBLOCK")
        self.assertEqual(inbox.read_mail(mail(packet(), digits=packet().hex(" ").upper(), attach=False))[3], packet())

    def test_attachment_spoiled_on_the_way(self):
        note = b"This file was removed by a virus scanner. Ask your system manager."
        self.assertEqual(inbox.read_mail(mail(note, digits=packet().hex()))[3], packet())

    def test_other_mail_is_not_a_message(self):
        ours = f"Message 507 from RockBLOCK {IMEI}"
        self.assertEqual(inbox.read_mail(mail(packet(), subject=ours + " "))[1], 507)
        for subject in ("Re: " + ours, "[EXTERNAL] " + ours, ours + " could not be delivered", ours + "1 is new", "Message from RockBLOCK",
                        f"message 507 from the RockBLOCK {IMEI}", f"Message 507 from RockBLOCK {IMEI}, 508 from RockBLOCK {IMEI}",
                        f"Message 507 from RockBLOCK {OTHER}", f"Message 508 from RockBLOCK {IMEI}"):      # the text says something else
            with self.assertRaises(ValueError, msg=subject):
                inbox.read_mail(mail(packet(), subject=subject))

    def test_a_time_that_is_not_utc(self):
        with self.assertRaisesRegex(ValueError, "Time"):
            inbox.read_mail(mail(packet()).replace(b"Z UTC", b"+01:00"))

    def test_a_long_mail_takes_no_longer_than_it_is_long(self):
        for kind, text in (("plain", "\n" * 100_000), ("plain", "IMEI" + " " * 100_000), ("html", "<" * 100_000), ("html", "<b " * 33_000)):
            raw = f"Subject: Message 1 from RockBLOCK 1\r\nContent-Type: text/{kind}\r\n\r\n{text}".encode()
            start = time.perf_counter()
            with self.assertRaises(ValueError):
                inbox.read_mail(raw)
            self.assertLess(time.perf_counter() - start, 0.5, text[:9])


class Files(Case):
    """The log itself."""

    def test_exact_format(self):
        log = inbox.Log(self.name, IMEI)
        text = log.take(T + 51.5, "mail", IMEI, 507, T + 12, packet())
        log.take(T + 60, "web", IMEI, 508, T + 40, b"Hello World RockBLOCK")
        self.assertEqual(self.csv.read_bytes(), (
            "received,route,momsn,transmitted,result,data\n"
            f"1800000051.500,mail,507,1800000012,good,{packet().hex()}\n"
            "1800000060.000,web,508,1800000040,not_ours,48656c6c6f20576f726c6420526f636b424c4f434b\n").encode())
        self.assertEqual(self.bin.read_bytes(), packet())
        self.assertEqual(text, "15 Jan 08:00:51Z message 507 by mail: 1.00 km, 42 s after its GPS time")        # which is T + 10

    def test_good_is_exactly_one_valid_beacon(self):
        log, damaged = inbox.Log(self.name, IMEI), bytearray(packet())
        damaged[20] ^= 1
        for n, data in enumerate((packet(), bytes(damaged), packet() * 2, packet()[:-1], packet() + b"\0", b"")):
            log.take(T, "web", IMEI, n, T, data)
        self.assertEqual([r[4] for r in self.rows()], ["good"] + ["not_ours"] * 5)
        self.assertEqual(self.bin.read_bytes(), packet())

    def test_one_row_per_message_and_route_and_one_beacon(self):
        log, second = (inbox.Log(self.name, IMEI) for _ in range(2))         # also if somebody starts the program twice
        for route in ("mail", "web", "mail", "file", "web"):
            log.take(T + 50, route, IMEI, 507, T, packet())
            second.take(T + 60, route, IMEI, 507, T, packet())
        self.assertEqual([r[1] for r in self.rows()], ["mail", "web", "file"])
        log.take(T + 90, "mail", IMEI, 508, T + 60, packet())      # the modem sent the same beacon again
        self.assertEqual((len(self.rows()), self.bin.read_bytes()), (4, packet()))

    def test_message_number_wraps_and_comes_back(self):
        log = inbox.Log(self.name, IMEI)
        for n, sent in ((65534, T), (65535, T + 300), (0, T + 600), (1, T + 900), (0, T + 600), (1, T + 20_000_000)):
            log.take(sent + 30, "mail", IMEI, n, sent, packet(n % 7))
        self.assertEqual([(r[2], int(r[3]) - T) for r in self.rows()],
                         [("65534", 0), ("65535", 300), ("0", 600), ("1", 900), ("1", 20_000_000)])

    def test_another_modem_is_counted_not_recorded(self):
        log = inbox.Log(self.name, IMEI)
        for n in range(1, 4):
            self.assertIn(f"{n} so far", log.take(T, "mail", OTHER, 507, T, packet()))
        self.assertTrue(log.take(T, "web", "\x1b[2J" + OTHER, 507, T, packet()).isprintable())
        self.assertEqual((self.rows(), self.bin.read_bytes()), ([], b""))

    def test_old_messages_and_a_wrong_clock_are_marked(self):
        log = inbox.Log(self.name, IMEI)
        for n, old in ((1, False), (4, False), (2, True), (3, True), (5, False)):
            self.assertEqual("older" in log.take(T + 100, "web", IMEI, n, T, packet(n)), old)
        log = inbox.Log(self.name, IMEI)
        self.assertIn("older", log.take(T + 100, "mail", IMEI, 4, T, packet(4)))
        for n, (received, route) in enumerate(((T - 1, "web"), (T - 1, "mail"), (T, "web")), 6):
            self.assertEqual("clock" in log.take(received, route, IMEI, n, T, packet(n)), n == 6)

    def test_a_beacon_without_a_fix_has_no_altitude_or_delay(self):
        text = inbox.Log(self.name, IMEI).take(T, "mail", IMEI, 507, T, packet(valid=0))
        self.assertNotRegex(text, r"km| \d+ s")

    def test_cut_off_by_a_power_failure_at_every_byte(self):
        def fill():
            log = inbox.Log(self.name, IMEI)
            for n in (1, 2):
                log.take(T + n, "mail", IMEI, n, T, packet(n))

        fill()
        rows, beacons = self.files()
        head = rows.index(b"\n") + 1
        for cut in range(len(rows)):
            for junk in (b"", b"\0" * 7):                          # some disks leave zeros behind
                if cut < head and junk:
                    continue
                self.csv.write_bytes(rows[:cut] + junk)
                # the beacon goes to the disk before its row, so it is whole here, or cut off with no row yet
                self.bin.unlink() if cut < head else self.bin.write_bytes(beacons[:90 if cut % 2 else 45 + cut % 45] + junk)
                fill()
                self.assertEqual(self.files(), (rows, beacons), cut)

    def test_a_beacon_with_a_seal_is_recorded_whole(self):
        """50 bytes, which one credit pays for. The seal stays on it in both files. Nobody here has the key of the flight, so nobody
        judges it. A sealed beacon that lacks a byte, has one more or has one flipped bit in its seal is not ours, and neither is
        a beacon without a seal that five bytes follow. The crew's pages and the scorer read both sealed messages from the log."""
        log, one, two = inbox.Log(self.name, IMEI), sealed(1), sealed(2)
        text = log.take(T + 51.5, "mail", IMEI, 507, T + 12, one)
        others = one[:45], one[:49], one + b"\0", packet(3) + one[43:48], one[:47] + bytes([one[47] ^ 1]) + one[48:]
        for n, data in enumerate((*others, two)):
            log.take(T + 60, "web", IMEI, n, T + 40, data)
        self.assertEqual([(r[4], r[5]) for r in self.rows()],
                         [("good", one.hex()), *(("not_ours", data.hex()) for data in others), ("good", two.hex())])
        self.assertEqual(self.bin.read_bytes(), one + two)
        self.assertEqual(text, "15 Jan 08:00:51Z message 507 by mail: 1.00 km, 42 s after its GPS time")
        self.assertEqual(inbox.Log(self.name, IMEI).newest, T + 20)
        s = summarise_beacons(self.bin.read_bytes())
        self.assertEqual((s["received"], s["lost"], s["bad_bytes"]), (2, 0, 0))
        messages, bad, *_ = logs.read_inbox(self.csv)
        self.assertEqual((sorted(b.counter for b in messages), bad), ([1, 2], 0))

    def test_cut_off_with_sealed_beacons_at_every_byte(self):
        """Both kinds in the file of beacons, cut at every byte, with and without the zeros that some disks leave behind. A start
        keeps the whole beacons before the cut, and the messages that come again fill the rest. The checksum of a sealed beacon
        covers its seal, so zeros in the place of a seal pass for nothing."""
        kinds = [packet(1), sealed(2), sealed(3), packet(4)]

        def fill():
            log = inbox.Log(self.name, IMEI)
            for n, data in enumerate(kinds, 1):
                log.take(T + n, "mail", IMEI, n, T, data)

        fill()
        rows, beacons = self.files()
        self.assertEqual(beacons, b"".join(kinds))
        lines, ends = rows.splitlines(keepends=True), [0, 45, 95, 145, 190]
        for cut in range(len(beacons)):
            whole = max(n for n in range(5) if ends[n] <= cut)
            for junk in (b"", b"\0" * 7):
                for recorded in {whole, max(whole - 1, 0)}:                # the row of the last whole one may not be there yet
                    self.csv.write_bytes(b"".join(lines[:1 + recorded]))
                    self.bin.write_bytes(beacons[:cut] + junk)
                    fill()
                    self.assertEqual(self.files(), (rows, beacons), (cut, junk, recorded))

    def test_a_start_deletes_only_what_is_cut_off(self):
        log, really_open = inbox.Log(self.name, IMEI), open

        def meanwhile(path, mode, **more):
            if not more:                                           # somebody starts the program twice, and the first one goes on
                log.take(T, "mail", IMEI, len(self.rows()), T, packet(len(self.rows())))
            return really_open(path, mode, **more)

        with mock.patch("inbox.open", meanwhile, create=True):
            inbox.Log(self.name, IMEI)
        self.assertEqual((self.numbers(), self.bin.read_bytes()), ([0, 1], packet(0) + packet(1)))
        for path in (self.csv, self.bin):
            os.utime(path, (T, T))
        inbox.Log(self.name, IMEI)
        self.assertEqual([p.stat().st_mtime for p in (self.csv, self.bin)], [T, T])      # the dashboard shows how old they are

    def test_files_of_another_program_are_left_alone(self):
        for name, content in ((self.csv, b"time,rssi\n1,-90\n"), (self.bin, packet())):
            name.write_bytes(content)
            with self.assertRaises(SystemExit):
                inbox.Log(self.name, IMEI)
            self.assertEqual([(p, p.read_bytes()) for p in self.dir.iterdir()], [(name, content)])
            name.unlink()

    def test_saved_mails(self):
        def save(name, *args, **more):
            (self.dir / name).write_bytes(mail(*args, **more))

        old, new = "Fri, 15 Jan 2027 08:00:05 +0000", "Fri, 15 Jan 2027 01:00:41 -0700 (MST)"
        save("b.eml", packet(1), n=9, received=(new, old))
        save("a.eml", packet(2), n=10, sent=T + 60, received=("Fri, 15 Jan 2027 08:01:50 -0000", new))
        save("c.eml", packet(3), n=11)                             # never went through a mail server
        save("d.eml", packet(4), n=12, subject="Lunch?", received=(new,))
        save("e.txt", packet(5), n=13, received=(new,))
        save("f.EML", packet(6), n=14, sent=T + 120, received=("Fri, 15 Jan 2027 08:02:50 +0000",))
        for _ in range(2):
            inbox.read_files(inbox.Log(self.name, IMEI), self.dir)
        self.assertEqual([r[:4] for r in self.rows()],
                         [("1800000041.000", "file", "9", str(T)), ("1800000110.000", "file", "10", str(T + 60)),
                          ("1800000170.000", "file", "14", str(T + 120))])
        for text in ("c.eml does not say", "d.eml is not recorded", "3 satellite messages in"):
            self.shown(text, 2)
        self.assertEqual(self.bin.read_bytes(), packet(1) + packet(2) + packet(6))

    def test_statistics_and_dashboard_follow_the_beacons(self):
        log = inbox.Log(self.name, IMEI)
        page = self.serve(make_server(Source(), Source(), False, 0, Source(self.bin, parse=summarise_beacons)))
        for n in (3, 33, 63):                                      # one of thirty beacons goes by satellite
            log.take(T + 10 * n + 40, "mail", IMEI, n, T, packet(n))
            with urllib.request.urlopen(f"http://127.0.0.1:{page.server_port}/data") as r:
                radio = json.load(r)["radio"]
            self.assertEqual((radio["last"]["position"], radio["last"]["altitude_m"]), ([300 * n / 1e7, 900 * n / 1e7], 1000 * n))
        s = summarise_beacons(self.bin.read_bytes())
        self.assertEqual((s["received"], s["bad_bytes"], s["restarts"], s["peak_m"], s["elapsed_s"]), (3, 0, 0, 63000, 600))


class Session(socketserver.StreamRequestHandler):
    """One connection to the made-up mail server: enough IMAP for the real imaplib."""

    def handle(self):
        box = self.server
        self.wfile.write(b"* OK made-up mail server\r\n")
        for line in self.rfile:
            tag, command = line.decode().rstrip("\r\n").split(" ", 1)
            if box.drop and box.drop[0] in command:                # hang up now, half way through a mail
                box.drop.pop(0)
                self.wfile.write(b'* 1 FETCH (UID 1 BODY[] {5000}\r\nSubject: half a' if "FETCH" in command else b"")
                return
            lines, status = box.answer(command)
            self.wfile.write(b"".join(x + b"\r\n" for x in lines) + f"{tag} {status}\r\n".encode())


class Mailbox(socketserver.ThreadingTCPServer):
    """Every command that would change the mailbox ends up in `changes`."""
    daemon_threads = True

    def __init__(self, tls=None):
        super().__init__(("127.0.0.1", 0), Session)
        self.tls, self.validity, self.logins = tls, 7, 0
        self.mails, self.changes, self.refuse, self.drop, self.busy, self.sick = {}, [], [], [], [], []

    def get_request(self):
        sock, address = super().get_request()
        return (self.tls.wrap_socket(sock, server_side=True) if self.tls else sock), address

    def handle_error(self, *args):
        pass

    def connect(self, host, *, ssl_context, timeout):
        """Stands in for IMAP4_SSL: asks for the same checks, but the line is not encrypted."""
        assert ssl_context.verify_mode == ssl.CERT_REQUIRED and ssl_context.check_hostname, "certificate not checked"
        assert 0 < timeout <= 60, "a dead line would hold the program for ever"
        return imaplib.IMAP4("127.0.0.1", self.server_address[1], timeout)

    def put(self, raw, received):
        self.mails[max(self.mails, default=0) + 1] = received, raw

    def answer(self, command):
        if command == "CAPABILITY":
            return [b"* CAPABILITY IMAP4rev1"], "OK done"
        if command.startswith("LOGIN "):
            self.logins += 1
            user, password = re.fullmatch(r'LOGIN (\S+) "((?:[^"\\]|\\.)*)"', command).groups()
            if self.refuse:
                return [], self.refuse.pop(0) + " " + command      # a rude server: it repeats what it was sent
            return [], "OK in" if (user, re.sub(r"\\(.)", r"\1", password)) == ("crew", PASSWORD) else "NO wrong password in the test"
        if command == "EXAMINE INBOX":
            return [b"* %d EXISTS" % len(self.mails), b"* OK [UIDVALIDITY %d] ok" % self.validity], "OK [READ-ONLY] open"
        if command == "NOOP":
            return [b"* 1 FETCH (FLAGS (\\Seen))"], "OK done"       # somebody has read a mail on a phone
        if m := re.fullmatch(r"UID SEARCH SUBJECT (\w+)", command):
            if self.busy:
                return [], self.busy.pop()
            subjects = {uid: email.message_from_bytes(raw[:999])["Subject"] for uid, (_, raw) in self.mails.items()}
            hits = [str(uid) for uid, s in subjects.items() if m[1].lower() in s.lower()]
            return [("* SEARCH " + " ".join(reversed(hits))).encode()] if hits else [], "OK done"
        if m := re.fullmatch(r"UID FETCH (\d+) \(INTERNALDATE BODY\.PEEK\[\]<0\.(\d{5,6})>\)", command):       # enough for one of ours
            uid = int(m[1])
            if uid in self.sick:
                self.sick.remove(uid)
                return [], "NO [SERVERBUG] cannot read this mail"
            received, raw = self.mails[uid][0], self.mails[uid][1][:int(m[2])]
            date = time.strftime('INTERNALDATE "%d-%b-%Y %H:%M:%S -0700"', time.gmtime(received - 7 * 3600)).encode()
            before, after = (date + b" ", b"") if uid % 2 else (b"", b" " + date)      # servers may use any order
            return [b"* 1 FETCH (UID %d %sBODY[]<0> {%d}\r\n%s%s)" % (uid, before, len(raw), raw, after)], "OK done"
        self.changes.append(command)
        return [], "OK done"


class Mail(Case):
    def setUp(self):
        super().setUp()
        self.box = self.serve(Mailbox())
        self.log = inbox.Log(self.name, IMEI)
        self.use(mock.patch("imaplib.IMAP4_SSL", self.box.connect))
        self.addCleanup(lambda: self.assertEqual(self.box.changes, []))

    def watch(self, *steps):
        """Run the mail route. After each look into the mailbox comes the next step, then the end."""
        steps, self.pauses = iter(steps), []

        def pause(seconds):
            self.pauses.append(seconds)
            step = next(steps, None)
            if step is None:
                raise KeyboardInterrupt
            step()

        with mock.patch("inbox.sleep", pause):
            try:
                return inbox.watch_mail(self.log, "mail.invalid", "crew", PASSWORD)
            except KeyboardInterrupt:
                return "still running"

    def put(self, n):
        self.box.put(mail(packet(n), n=n, sent=T + 10 * n), T + 10 * n + 41)

    def nothing(self):
        pass

    def test_records_what_is_there_and_what_comes(self):
        self.put(1), self.put(2)
        self.box.put(mail(packet(8), n=8, subject="Re: Message 8 from RockBLOCK " + IMEI), T)
        self.box.put(mail(packet(9), n=9, imei=OTHER), T)
        self.watch(lambda: self.put(3), self.nothing, lambda: self.put(4))
        self.assertEqual([r[:4] for r in self.rows()],
                         [(f"{T + 10 * n + 41}.000", "mail", str(n), str(T + 10 * n)) for n in (1, 2, 3, 4)])
        self.assertEqual(self.bin.read_bytes(), b"".join(map(packet, (1, 2, 3, 4))))
        for text in (OTHER, "message 3 ", "Re: Message 8 "):       # the last one may be ours, so the crew has to know
            self.shown(text)
        self.assertEqual(self.pauses, [20] * 4)

    def test_connection_drops_everywhere(self):
        for command in ("CAPABILITY", "LOGIN", "EXAMINE", "NOOP", "SEARCH", "FETCH", "NOOP", "FETCH", "SEARCH"):
            self.box.drop.append(command)
        for n in range(1, 6):
            self.put(n)
        self.assertEqual(self.watch(*[self.nothing] * 12, lambda: self.put(6)), "still running")
        self.assertEqual((self.box.drop, self.numbers()), ([], [1, 2, 3, 4, 5, 6]))

    def test_no_network_is_said_once_and_tried_again(self):
        self.put(1)
        with mock.patch("imaplib.IMAP4_SSL", side_effect=[OSError("no route \u2192 host")] * 4 + [mock.DEFAULT], wraps=self.box.connect):
            self.watch(*[self.nothing] * 5)
        self.assertEqual((self.numbers(), self.screen.getvalue().count("no route")), ([1], 1))
        self.assertTrue(self.screen.getvalue().isascii())          # a console that cannot show a letter would end the loop

    def test_refused_password_stops_after_one_try(self):
        self.box.refuse.append("NO [AUTHENTICATIONFAILED] Invalid credentials")
        self.assertNotEqual(self.watch(self.nothing), "still running")
        self.assertEqual(self.box.logins, 1)
        self.assertIn("refuses the login", self.screen.getvalue())

    def test_login_trouble_of_the_server_is_not_a_wrong_password(self):
        self.put(1)
        self.box.refuse += [f"NO [{code}] not now" for code in ("UNAVAILABLE", "SERVERBUG", "INUSE", "LIMIT")]
        self.assertEqual(self.watch(*[self.nothing] * 4), "still running")
        self.assertEqual((self.box.logins, self.numbers(), self.pauses), (5, [1], [20] * 5))

    def test_a_password_that_worked_before_is_not_wrong(self):
        def trouble():
            self.box.drop, self.box.refuse = ["NOOP"], ["NO [AUTHENTICATIONFAILED] Invalid credentials"] * 3
            self.put(1)

        self.assertEqual(self.watch(trouble, *[self.nothing] * 4), "still running")
        self.assertEqual((self.box.logins, self.numbers()), (5, [1]))
        self.assertEqual(self.pauses, [20, 20, 40, 80, 160, 20])      # many wrong logins can lock a mailbox
        self.assertIn("Was it changed?", self.screen.getvalue())

    def test_a_server_that_cannot_search_now(self):
        self.put(1)
        self.box.busy = ["NO "]
        self.watch(self.nothing)
        self.assertEqual(self.numbers(), [1])
        self.assertIn("Cannot read the mailbox", self.screen.getvalue())

    def test_nothing_ends_the_loop(self):
        self.put(1)
        with (mock.patch("imaplib.Internaldate2tuple", side_effect=[None, time.gmtime(T)]),        # a server that sends no date
              mock.patch("imaplib.IMAP4.shutdown", side_effect=OSError(9, "Bad file descriptor"))):
            self.assertEqual(self.watch(self.nothing), "still running")
        self.assertEqual(self.numbers(), [1])

    def test_says_what_is_wrong(self):
        self.put(1)
        self.watch(lambda: self.box.drop.append("NOOP"), self.nothing)
        self.assertEqual(re.findall(r"Z (?!message)(.{23})", self.screen.getvalue()),
                         ["Reading the mailbox eve", "Cannot read the mailbox", "Reading the mailbox eve"])

    def test_restart_records_nothing_twice(self):
        self.put(1), self.put(2)
        self.watch()
        before = self.files()
        self.log = inbox.Log(self.name, IMEI)
        self.watch(self.nothing)
        self.assertEqual(self.files(), before)
        self.watch(lambda: self.put(3))
        self.assertEqual(self.numbers(), [1, 2, 3])

    def test_mailbox_that_starts_its_numbers_again(self):
        def renumber():
            self.box.validity, self.box.mails, self.box.drop = 8, {}, ["NOOP"]
            self.put(2)                                            # gets the number that message 1 had

        self.put(1)
        self.watch(renumber, self.nothing, self.nothing)
        self.assertEqual(self.numbers(), [1, 2])

    def test_one_bad_mail_does_not_hold_up_the_next(self):
        self.box.put(b"Subject: Message 1 from RockBLOCK %s\r\n\r\nsomething else\r\n" % IMEI.encode(), T)
        for n in (2, 3):
            self.put(n)
        self.box.sick = [2, 2]
        self.watch(self.nothing, self.nothing)
        self.assertEqual(self.numbers(), [3, 2])                   # 2 comes once the server can read it again
        for text in ("by hand", "does not hand over every mail"):
            self.shown(text)

    def test_a_mail_that_always_fails_does_not_hold_up_the_others(self):
        for n in (1, 2, 3):
            self.put(n)
        self.box.drop = ["FETCH 1 "] * 9                           # the server hangs up each time
        self.watch(*[self.nothing] * 4)
        self.assertEqual(self.numbers(), [2, 3])

    def test_a_long_mail_of_a_stranger_holds_nothing_up(self):
        self.box.put(b"Subject: Message 1 from RockBLOCK 1\r\n\r\n" + b"\n" * 5_000_000, T)
        self.put(2)
        start = time.time()
        self.watch()
        self.assertLess(time.time() - start, 5)
        self.assertEqual(self.numbers(), [2])

    def test_a_full_disk_loses_no_mail(self):
        self.put(1)
        with mock.patch("os.fsync", side_effect=[OSError(28, "No space left on device")] * 2 + [None] * 9):
            self.assertEqual(self.watch(self.nothing, self.nothing), "still running")
        self.assertEqual(self.numbers(), [1])
        self.assertRegex(self.screen.getvalue(), "Cannot write the log.*No space left")


class Certificate(Case):
    @unittest.skipUnless(shutil.which("openssl"), "needs openssl to make a certificate")
    def test_real_encryption_and_a_certificate_that_nobody_vouches_for(self):
        key, cert, conf = self.dir / "key.pem", self.dir / "cert.pem", self.dir / "openssl.cnf"
        conf.write_text("[req]\ndistinguished_name=dn\n[dn]\n")       # some have none of their own
        subprocess.run(["openssl", "req", "-config", conf, "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", cert,
                        "-days", "2", "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"], check=True, capture_output=True)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, key)
        box = self.serve(Mailbox(tls))
        box.put(mail(packet()), T + 41)
        self.use(mock.patch("imaplib.IMAP4_SSL", functools.partial(imaplib.IMAP4_SSL, port=box.server_address[1])))
        self.use(mock.patch("inbox.sleep", side_effect=KeyboardInterrupt))
        log = inbox.Log(self.name, IMEI)
        for trusted, host, logins in ((False, "localhost", 0), (True, "127.0.0.1", 0), (True, "localhost", 1)):
            with mock.patch.dict(os.environ, {"SSL_CERT_FILE": str(cert)} if trusted else {}), self.assertRaises(KeyboardInterrupt):
                inbox.watch_mail(log, host, "crew", PASSWORD)
            self.assertEqual((box.logins, len(self.rows()), box.changes), (logins, logins, []), (trusted, host))
        self.assertIn("certificate", self.screen.getvalue())


class Web(Case):
    def setUp(self):
        super().setUp()
        self.server = self.serve(inbox.web_server(inbox.Log(self.name, IMEI), 0, WORD))
        self.port = self.server.server_port

    def test_good_and_the_same_again(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        start = time.time()
        self.assertEqual(self.post(form(packet())), 200)
        end = time.time()
        self.assertEqual(self.post(form(packet())), 200)
        [(received, *rest)] = self.rows()
        self.assertTrue(start - 0.001 <= float(received) <= end + 0.001)
        self.assertEqual(rest, ["web", "507", str(T), "good", packet().hex()])
        self.assertEqual(self.bin.read_bytes(), packet())
        self.shown("message 507 by web: 1.00 km")
        self.assertEqual(self.post(form(packet(2), n=508, token="x" * 1000)), 200)       # the maker's page mentions a signed token

    def test_the_example_on_the_makers_page(self):
        body = ("imei=" + IMEI + "&serial=12345&momsn=12345&transmit_time=21-10-31+10%3A41%3A50&iridium_latitude=0.0012"
                "&iridium_longitude=0.0034&iridium_cep=8&data=48656c6c6f20576f+726c6420526f636b+424c4f434b")
        self.assertEqual(self.post(body), 200)
        self.assertEqual(self.rows()[0][1:], ("web", "12345", "1635676910", "not_ours", b"Hello World RockBLOCK".hex()))

    def test_wrong_word(self):
        for word in ("", WORD[:-1], WORD + "x", WORD.upper(), "x" * len(WORD), WORD + "?a=1", WORD + "/", "\u00fc"):
            s = self.raw(f"POST /{word} HTTP/1.0\r\nContent-Length: 9\r\n\r\n".encode("latin-1"))
            self.assertEqual(s.recv(12), b"HTTP/1.0 404", word)
        self.shown("wrong WORD", 4)                                # at 1, 2, 4 and 8, so that nobody can fill the screen

    def test_the_word_is_compared_in_constant_time(self):
        with mock.patch("hmac.compare_digest", return_value=False) as compare:
            self.assertEqual(self.post(form(packet())), 404)
        self.assertEqual(compare.call_count, 1)

    def test_another_modem_is_accepted_but_not_recorded(self):
        self.assertEqual([self.post(form(packet(), imei=OTHER)) for _ in range(2)], [200, 200])
        self.assertEqual(self.rows(), [])

    def test_unreadable_stays_in_the_queue(self):
        for body in (form(packet(), data="a5 5b zz"), form(packet(), data="a55"), form(packet(), momsn="x"),
                     form(packet(), transmit_time="now"), json.dumps({"imei": IMEI, "momsn": 507}), "", b"\xff\xfe"):
            self.assertEqual(self.post(body), 500, body)
        self.shown("Cannot record a web delivery", 7)
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.post(form(packet())), 200)

    def test_not_a_beacon(self):
        for n, data in enumerate((b"hello", b"", packet() * 2)):
            self.assertEqual(self.post(form(data, n=n)), 200)
        self.assertEqual([r[4:] for r in self.rows()], [("not_ours", d.hex()) for d in (b"hello", b"", packet() * 2)])

    def test_too_large_is_refused_before_it_is_read(self):
        for length in ("10000", "9" * 5000, "-1", None):           # None: what brings it here has dropped the length
            s = self.raw(f"POST /{WORD} HTTP/1.0\r\n{f'Content-Length: {length}' if length else 'X: y'}\r\n\r\n".encode())
            self.assertEqual(s.recv(12), b"HTTP/1.0 500")
            self.shown(f"Content-Length {length}")

    def test_silent_clients_hold_nothing_up(self):
        silent = [self.raw(b"") for _ in range(60)] + [self.raw(b"POST /" + WORD.encode()) for _ in range(50)]
        start = time.time()
        self.assertEqual(self.post(form(packet())), 200)
        self.assertEqual([s.recv(1) for s in silent[:10]], [b""] * 10)       # a Mac allows 256 open files, so the oldest had to go
        self.assertLess(time.time() - start, 2)
        for s in silent:
            self.assertEqual(s.recv(1), b"")                       # the others after 3 s of silence, or a timeout after 10 s
        self.assertEqual(self.post(form(packet(2), n=508)), 200)   # those that have ended are no trouble

    def test_a_slow_message(self):
        body = form(packet()).encode()
        s = self.raw(b"POST /%s HTTP/1.0\r\nContent-Length: %d\r\n\r\n%s" % (WORD.encode(), len(body), body[:99]))
        time.sleep(0.5)
        rest = time.time()
        s.sendall(body[99:])
        self.assertEqual(s.recv(12), b"HTTP/1.0 200")
        self.assertLess(float(self.rows()[0][0]), rest - 0.1)      # when it came in, not when it was complete

    def test_a_console_that_stands_still_does_not_delay_the_answer(self):
        go = threading.Event()
        self.addCleanup(go.set)
        with mock.patch("inbox.say", lambda text: go.wait(20)):
            self.assertEqual(self.post(form(packet())), 200)       # or a timeout after 10 s

    def test_half_a_message_is_not_a_message(self):
        body = form(packet()).encode()
        for cut in (1, 2, 4, 200):
            s = self.raw(b"POST /%s HTTP/1.0\r\nContent-Length: %d\r\n\r\n%s" % (WORD.encode(), len(body), body[:-cut]))
            s.shutdown(socket.SHUT_WR)
            self.assertEqual(s.recv(12), b"HTTP/1.0 500")
        self.shown("cut off", 4)
        self.assertEqual(self.rows(), [])
        self.assertEqual((self.post(body), self.rows()[0][4]), (200, "good"))

    def test_a_client_that_hangs_up_is_no_news(self):
        ended, end = threading.Event(), self.server.shutdown_request
        with mock.patch.object(self.server, "shutdown_request", lambda request: (end(request), ended.set())):
            s = self.raw(b"POST /")
            s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh" if os.name == "nt" else "ii", 1, 0))     # rudely
            s.close()
            self.assertTrue(ended.wait(10))
        self.assertEqual(self.screen.getvalue(), "")

    def test_the_same_message_at_the_same_moment(self):
        bodies = [form(packet())] * 8 + [form(packet(n), n=n) for n in range(20, 28)]
        flush = os.fsync
        with mock.patch("os.fsync", lambda f: (time.sleep(0.01), flush(f))), ThreadPoolExecutor(16) as pool:
            self.assertEqual(list(pool.map(self.post, bodies)), [200] * 16)
        self.assertEqual(sorted(self.numbers()), [*range(20, 28), 507])
        self.assertEqual(sorted(b.counter for b in beacon.decode(self.bin.read_bytes())[0]), [1, *range(20, 28)])

    def test_a_burst_waits_in_line(self):
        """Forty deliveries come while nobody takes a connection, as when more come at one moment than are taken in it. All of them
        wait, and each is answered and recorded once when connections are taken again. Python 3.12 to 3.14 give a server a line of
        5, in which the sixth did not get in on a Mac and the seventh not on Linux: with those, on a Mac, this case ended in a
        connection that timed out."""
        self.server.shutdown()                                     # from here on nobody takes a connection
        bodies = [form(packet(n), n=n).encode() for n in range(100, 140)]
        waiting = [self.raw(b"POST /%s HTTP/1.0\r\nContent-Length: %d\r\n\r\n%s" % (WORD.encode(), len(b), b)) for b in bodies]
        self.serve(self.server)
        self.assertEqual([s.recv(12) for s in waiting], [b"HTTP/1.0 200"] * 40)
        self.assertEqual(sorted(self.numbers()), [*range(100, 140)])

    def test_the_answer_waits_for_the_disk(self):
        writing, go, flush = threading.Event(), threading.Event(), os.fsync
        with mock.patch("os.fsync", lambda f: (writing.set(), go.wait(5), flush(f))), ThreadPoolExecutor(2) as pool:
            first, repeat = pool.submit(self.post, form(packet())), pool.submit(self.post, form(packet()))
            writing.wait(5)
            time.sleep(0.2)
            self.assertFalse(first.done() or repeat.done())
            released = time.time()
            go.set()
            self.assertEqual((first.result(), repeat.result()), (200, 200))
        [(received, *_)] = self.rows()
        self.assertLess(float(received), released - 0.1)           # when it came in, not when it was written

    def test_a_disk_that_refuses(self):
        class Full(io.FileIO):
            def write(self, data):
                return super().write(data[:len(data) // 2])        # a full disk takes a part

        full = OSError(28, "No space left on device")
        self.post(form(packet(1), n=1))
        before = self.files()
        for trouble in (mock.patch("os.fsync", side_effect=full),
                        mock.patch("inbox.open", lambda path, mode, buffering: Full(path, mode), create=True)):
            with trouble:
                self.assertEqual(self.post(form(packet(2), n=2)), 500)
            self.assertEqual(self.files(), before)
        with mock.patch("os.fsync", side_effect=[None, full]):     # the beacon was written, its row was not
            self.assertEqual(self.post(form(packet(2), n=2)), 500)
        self.assertEqual(self.csv.read_bytes(), before[0])
        self.assertEqual(self.post(form(packet(2), n=2)), 200)
        self.assertEqual((self.numbers(), self.bin.read_bytes()), ([1, 2], packet(1) + packet(2)))
        self.shown("No space left", 2)


class Program(Case):
    """The command itself, in a process of its own or with a script for its pauses."""

    def start(self, port=0):
        p = subprocess.Popen([sys.executable, inbox.__file__, "--imei", IMEI, "--listen", str(port), self.name],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             env={**os.environ, "INBOX_KEY": WORD, "PYTHONUNBUFFERED": ""})        # its lines come at once without that
        reader = threading.Thread(target=lambda: self.screen.write(p.stdout.read()))
        for last in p.stdout.close, reader.join, p.wait, p.kill:   # the last one first
            self.addCleanup(last)
        line = p.stdout.readline()
        reader.start()
        self.port = int(re.search(r"127\.0\.0\.1:(\d+)", line)[1])
        return p

    def test_killed_in_the_middle_of_every_message(self):
        rng, program = random.Random(2), self.start()
        for n in range(15):
            body = form(packet(n), n=n)
            s = self.raw(f"POST /{WORD} HTTP/1.0\r\nContent-Length: {len(body)}\r\n\r\n{body}".encode())
            time.sleep(rng.random() * 0.004)
            program.kill()
            program.wait(5)
            answer = b""
            with contextlib.suppress(ConnectionError):
                answer = s.recv(12)
            program = self.start(self.port)
            if answer != b"HTTP/1.0 200":                          # then the maker sends it again
                self.assertEqual(self.post(body), 200)
        self.assertEqual(self.numbers(), list(range(15)))
        self.assertEqual([b.counter for b in beacon.decode(self.bin.read_bytes())[0]], list(range(15)))

    def run_main(self, *args, pause=KeyboardInterrupt, **environment):
        ask = {"INBOX_PASSWORD": PASSWORD, "INBOX_KEY": WORD, **environment}
        with (mock.patch.dict(os.environ, ask), mock.patch.object(sys, "argv", ["inbox.py", *args]),
              mock.patch("inbox.sleep", side_effect=pause)):
            inbox.main()

    def test_both_routes_and_a_refused_password(self):
        box = self.serve(Mailbox())
        self.use(mock.patch("imaplib.IMAP4_SSL", box.connect))
        box.put(mail(packet()), T + 41)

        def pause(seconds):
            self.port = int(re.findall(r"127\.0\.0\.1:(\d+)", self.screen.getvalue())[-1])
            self.assertEqual(self.post(form(packet())), 200)
            raise KeyboardInterrupt

        both = "--imei", IMEI, "--mail", "mail.invalid", "crew", "--listen", "0", self.name
        self.run_main(*both, pause=pause)
        self.assertEqual([r[1] for r in self.rows()], ["mail", "web"])
        self.assertEqual(self.bin.read_bytes(), packet())
        self.name += "b"
        self.csv = pathlib.Path(self.name + ".csv")
        box.refuse = ["NO [AUTHENTICATIONFAILED]"] * 2
        self.run_main(*both[:-1], self.name, pause=pause)          # the web route goes on without the mail
        self.assertEqual([r[1] for r in self.rows()], ["web"])
        with self.assertRaises(SystemExit) as end:
            self.run_main(*both[:5], self.name)
        self.assertEqual((end.exception.code, box.logins, box.changes), (1, 3, []))

    def test_secrets_can_be_typed(self):
        box = self.serve(Mailbox())
        self.use(mock.patch("imaplib.IMAP4_SSL", box.connect))
        with mock.patch("getpass.getpass", side_effect=[PASSWORD, WORD]) as ask:
            self.run_main("--imei", IMEI, "--mail", "mail.invalid", "crew", "--listen", "0", self.name, INBOX_PASSWORD="", INBOX_KEY="")
        self.assertEqual((ask.call_count, box.logins), (2, 1))

    def test_refuses_to_start(self):
        web, box, ours = ("--listen", "0"), ("--mail", "mail.invalid", "crew"), ("--imei", IMEI)
        for args, environment in ((web, {}), ((*web, "--imei", "12345"), {}), (ours, {}), ((*ours, *web), {"INBOX_KEY": WORD[:15]}),
                                  ((*ours, *web), {"INBOX_KEY": WORD + "/"}), ((*ours, *box), {"INBOX_PASSWORD": PASSWORD + "\u00e4"})):
            with self.assertRaises(SystemExit) as end:
                self.run_main(*args, self.name, **environment)
            self.assertNotEqual(end.exception.code or 0, 0)
            print(end.exception.code)                              # as Python does at the end of a program
        self.assertFalse(self.csv.exists())

    def test_a_mistake_at_the_start_takes_one_sentence(self):
        taken = self.serve(Mailbox()).server_address[1]
        for more in (("--listen", str(taken), self.name), ("--listen", "99999", self.name), ("--files", str(self.dir / "no"), self.name),
                     ("--files", str(self.dir), str(self.dir / "no" / "flight1"))):
            with self.assertRaisesRegex(SystemExit, "^Cannot start: .+"):
                self.run_main("--imei", IMEI, *more)

    def test_saved_mails_from_the_command_line(self):
        (self.dir / "a.eml").write_bytes(mail(packet(), received=("Fri, 15 Jan 2027 08:00:41 +0000",)))
        self.run_main("--imei", IMEI, "--files", str(self.dir), self.name)
        self.assertEqual(self.rows()[0][:3], ("1800000041.000", "file", "507"))

    def test_help_says_what_the_owner_must_add(self):
        with self.assertRaises(SystemExit):
            self.run_main("--help")
        for words in ("HTTPS", "HTTP_POST", "INBOX_PASSWORD", "INBOX_KEY", "INBOX ", "junk", "select text"):
            self.assertIn(words, self.screen.getvalue())


if __name__ == "__main__":
    unittest.main()
