"""Satellite inbox: record the beacons that come down by satellite. Standard library only.

    python inbox.py --imei NUMBER --mail SERVER USER flight1
    python inbox.py --imei NUMBER --listen PORT flight1
    python dashboard.py --inbox flight1.csv

The maker of the RockBLOCK 9603 modem passes each message on by mail or to a web address. Both forms are taken
from the maker's pages, and no real message has been read yet:
https://docs.groundcontrol.com/iot/rockblock/web-services/integration            mail
https://docs.groundcontrol.com/iot/rockblock/web-services/receiving-mo-message   web
Nothing here checks who sent a message: whoever knows the mailbox and the IMEI, or the WORD of the web address,
can add a false one.

flight1.csv gets one row per message and route, flight1.bin each different good beacon once.
  received     unix seconds UTC at which the mail server took the mail, or at which the web request came in. That
               one is taken from the clock of this computer, so set it before the flight
  route        mail, web, or file for a saved mail
  momsn        the modem's message number, after 65535 comes 0
  transmitted  unix seconds UTC, from the maker
  result       good (exactly one valid beacon) or not_ours
  data         the message in hex
Both files keep the order of arrival. After an outage old messages come later than new ones. dashboard.py --inbox puts
them in order. With --beacons it shows an old beacon as the last one, and counts restarts that never happened.
"""
import argparse
import calendar
import collections
import email.policy
import email.utils
import getpass
import hmac
import html
import imaplib
import itertools
import os
import pathlib
import re
import socket
import ssl
import sys
import threading
import time
from contextlib import suppress
from http.server import BaseHTTPRequestHandler
from time import sleep
from urllib.parse import parse_qsl

import beacon
import dashboard

HEAD = b"received,route,momsn,transmitted,result,data\n"


def say(text):
    if text:      # in one piece, because two routes may speak at once
        print(text + "\n", end="", flush=True)


def clock(t):
    return time.strftime("%d %b %H:%M:%SZ", time.gmtime(t))


def utc(text, form):
    return calendar.timegm(time.strptime(text, form))


def single(data):
    """The beacon, if the message is exactly one valid beacon, with a seal or without. Nobody here has the key of the flight: a seal
    is kept as it came and is not judged."""
    found = beacon.one(data)
    return found[0] if found else None


def append(path, data):
    """On the disk, or OSError and nothing added. The drive of a Mac may still have it in its own memory for a moment."""
    with open(path, "ab", buffering=0) as f:
        end = f.tell()
        try:
            if f.write(data) < len(data):
                raise OSError("the disk is full")
            os.fsync(f.fileno())
        except OSError:
            f.truncate(end)
            raise


class Log:
    """The two files are the only memory, so a restart changes nothing."""

    def __init__(self, name, imei):
        self.csv, self.bin, self.imei = pathlib.Path(name + ".csv"), pathlib.Path(name + ".bin"), imei
        self.others, self.lock = 0, threading.Lock()
        rows, beacons = found = [p.read_bytes() if p.exists() else b"" for p in (self.csv, self.bin)]
        if not HEAD.startswith(rows[:len(HEAD)]) or beacons and not rows:
            sys.exit(f"{self.csv} or {self.bin} belongs to something else. Choose another name.")
        # a power failure can cut off the last row, or a beacon that has no row yet: that message comes again
        rows = rows[:rows.rfind(b"\n") + 1]
        while beacons and not any(single(beacons[-size:]) for size in beacon.SIZES.values()):
            beacons = beacons[:-1]
        for path, old, keep in zip((self.csv, self.bin), found, (rows, beacons)):
            with open(path, "ab") as f:
                if keep != old:                           # or every start would renew the file's time, which the dashboard shows
                    f.truncate(len(keep))
        self.newest = max((b.time for b in beacon.decode(beacons)[0]), default=0)
        if not rows:
            append(self.csv, HEAD)

    def take(self, received, route, imei, momsn, transmitted, data):
        """Record a message once and return a line for the crew. After an OSError it is not recorded."""
        with self.lock:
            if imei != self.imei:
                self.others += 1
                return f"{clock(received)} message of another modem ({imei[:15]!a}), not recorded, {self.others} so far"
            key = f",{route},{momsn},{transmitted},"
            if key.encode() in self.csv.read_bytes():
                return None
            b = single(data)
            if b and data not in self.bin.read_bytes():
                append(self.bin, data)                    # before the row, because the row says that all is done
            append(self.csv, f"{received:.3f}{key}{'good' if b else 'not_ours'},{data.hex()}\n".encode())
            text = f"{clock(received)} message {momsn} by {route}: "
            if not b:
                text += f"{len(data)} bytes, not one of our beacons"
            elif not b.valid & beacon.FIX:
                text += "beacon without a GPS fix"
            else:
                text += f"{b.alt_cm / 1e5:.2f} km, {received - b.time:.0f} s after its GPS time"
                text += ", older than the last one" * (b.time < self.newest)
                self.newest = max(self.newest, b.time)
            return text + ". It was sent later than that: check the clock of this computer" * (route == "web" and received < transmitted)


def read_mail(raw):
    """(imei, momsn, transmitted, data) of a mail from the maker. Any other mail is an error."""
    m = email.message_from_bytes(raw, policy=email.policy.default)
    subject = re.fullmatch(r"Message ([0-9]+) from RockBLOCK ([0-9]+)", str(m["Subject"]).strip())
    if not subject:
        raise ValueError(f"the subject is {m['Subject']}"[:100])
    text, found = "", []
    for part in m.walk():
        if (part.get_filename() or "").endswith(".bin"):
            found.append(part.get_payload(decode=True))
        elif part.get_content_maintype() == "text":
            body = part.get_content()
            if part.get_content_subtype() == "html":
                body = html.unescape(re.sub("<[^<>]*>", "\n", body))
            text += body + "\n"

    def field(name, form):
        # the first one, because the mail ends with the message itself as text. All patterns here are done in one pass:
        # nothing else in the program runs meanwhile, and a stranger can send a long mail
        if not (hit := re.search(rf"{name}\s*:\s*({form})", text)):
            raise ValueError(f"no {name}")
        return hit[1]

    if (field("MOMSN", "[0-9]+"), field("IMEI", "[0-9]+")) != subject.groups():
        raise ValueError("subject and text do not agree")
    found.append(bytes.fromhex(field("Data", "(?:[0-9a-fA-F]{2} *)*")))   # a line that is cut off can end in half a byte
    data = max(found, key=lambda d: single(d) is not None)                # the file, or the line if only that is a beacon
    return subject[2], int(subject[1]), utc(field("Time", r"\S{19}Z"), "%Y-%m-%dT%H:%M:%SZ"), data


def try_mail(raw, name):
    """A stranger can write any mail, and the next one may be ours. So may this one, if a filter has changed its subject."""
    try:
        return read_mail(raw)
    except Exception as e:
        say(f"{name} is not recorded. Look at it by hand: {e!a}")


def read_files(log, folder):
    mails = []
    for path in (p for p in pathlib.Path(folder).iterdir() if p.suffix.lower() == ".eml"):
        raw = path.read_bytes()
        if message := try_mail(raw, path.name):
            line = email.message_from_bytes(raw, policy=email.policy.default)["Received"] or ""     # the top one is the newest
            if stamp := email.utils.parsedate_tz(line.rpartition(";")[2]):
                mails.append((email.utils.mktime_tz(stamp), message))
            else:
                say(f"{path.name} does not say when it was received. Left out")
    for received, message in sorted(mails):
        say(log.take(received, "file", *message))
    say(f"{len(mails)} satellite messages in {folder}")


def log_in(box, user, password):
    """False if the password is refused. The server's own words are not shown: it may repeat the whole command."""
    try:
        box.login(user, password)
        return True
    except imaplib.IMAP4.error as e:                      # RFC 5530 names the refusals that go away by themselves
        if isinstance(e, imaplib.IMAP4.abort) or re.search(r"\[(UNAVAILABLE|SERVERBUG|INUSE|LIMIT)\]", str(e)):
            raise OSError("the server takes no login at the moment") from None
        return False


def watch_mail(log, server, user, password):
    """Look into the mailbox every 20 s and change nothing in it. Returns only if the password is wrong."""
    box, worked, wait, done, tries, last = None, False, 20, set(), collections.Counter(), ""
    while True:
        try:
            if not box:
                step = "reach the mail server"
                box = imaplib.IMAP4_SSL(server, ssl_context=ssl.create_default_context(), timeout=30)     # or a dead line holds it
                step = "log in"
                if not log_in(box, user, password):
                    if not worked:
                        say(f"{clock(time.time())} The mail server refuses the login. Not trying again, because that can lock the mailbox. "
                            "Check user and password (some mailboxes need a separate app password), or start again later")
                        return
                    wait *= 2                             # the same reason, but a flight has to go on
                    raise OSError("the password that worked before is refused. Was it changed?")
                worked, wait, step = True, 20, "read the mailbox"
                box.select("INBOX", readonly=True)
                numbering = box.response("UIDVALIDITY")[1][0]
            box.noop()                                    # lets the server show new mail
            status, found = box.uid("SEARCH", "SUBJECT", "RockBLOCK")
            if status != "OK":
                raise OSError(found)
            news = "Reading the mailbox every 20 s"
            uids = map(int, b" ".join(filter(None, found)).split())
            for uid in sorted(uids, key=lambda uid: (tries[uid] > 2, uid)):       # one that fails every time lets the others pass
                if (numbering, uid) in done:
                    continue
                tries[uid] += 1
                # PEEK leaves it unread. A beacon makes a mail of about 2 kB, and a stranger's long one must not hold up the rest
                _, answer = box.uid("FETCH", str(uid), "(INTERNALDATE BODY.PEEK[]<0.100000>)")
                mails = [part[1] for part in answer if isinstance(part, tuple)]
                if not mails:
                    news = "The mail server does not hand over every mail. Trying again every 20 s"
                    continue
                dates = b" ".join(part[0] if isinstance(part, tuple) else part for part in answer)
                received = time.mktime(imaplib.Internaldate2tuple(dates))
                if message := try_mail(mails[-1], f"The mail of {clock(received)}"):
                    step = "write the log"
                    say(log.take(received, "mail", *message))
                    step = "read the mailbox"
                done.add((numbering, uid))
        except Exception as e:                            # whatever it is, a flight has to go on
            news = f"Cannot {step}: {e!a}. Trying again in {wait} s"
            if box:
                with suppress(OSError):
                    box.shutdown()                        # not close(), which can delete mail
            box = None
        if news != last:
            say(f"{clock(time.time())} {news}")
        last = news
        sleep(wait)                                       # delays only the screen, the log has the server's time


class Server(dashboard.Server):
    """The web route's server. 128 connections may wait to be taken, as Python 3.15 gives a server itself: 3.12 to 3.14 give 5.
    With 5, the sixth that came while nobody took one did not get in on a Mac, and the seventh not on Linux. Measured with 300
    bursts of 16 deliveries at one moment: on Linux 245 of the 4,800 then waited about a second for a second try, and with 128
    none did."""
    allow_reuse_address = os.name != "nt"                 # elsewhere a restart would wait for the old connections
    request_queue_size = 128

    def __init__(self, *args):
        super().__init__(*args)
        self.held = collections.deque(maxlen=100)

    def process_request(self, request, address):
        """With 100 connections the oldest has to go, or a silent stranger uses up the 256 open files that a Mac allows."""
        if len(self.held) == self.held.maxlen:
            with suppress(OSError):                       # most have ended long ago
                self.held[0].shutdown(socket.SHUT_RDWR)
        self.held.append(request)
        super().process_request(request, address)

    def handle_error(self, *args):                        # a client that hangs up is no news
        pass


def web_server(log, port, word):
    strangers = itertools.count(1)

    class Handler(BaseHTTPRequestHandler):
        timeout = 3                                       # s of silence. The maker's page says that it waits 3 s for the answer

        def do_POST(self):
            status, text = self.deliver(time.time())
            try:
                self.send_response(status)
                self.send_header("Content-Length", "0")
                self.end_headers()
            finally:
                say(text)                                 # after the answer, because a console can hold up a print

        def deliver(self, received):
            """The answer to a web delivery and a line for the crew. All but 200 keep it in the maker's queue."""
            if not hmac.compare_digest(self.path.encode("latin-1"), b"/" + word.encode()):
                n = next(strangers)                       # says 1, 2, 4, 8, ... so that nobody can fill the screen
                return 404, n.bit_count() == 1 and f"{clock(received)} Web requests with a wrong WORD, refused: {n} so far"
            try:
                size = self.headers["Content-Length"]
                if not re.fullmatch("[0-9]{1,4}", size or ""):       # a beacon makes about 250 bytes, a signed token some more
                    raise ValueError(f"Content-Length {size}")
                body = self.rfile.read(int(size))
                if len(body) < int(size):
                    raise ValueError("cut off")
                f = dict(parse_qsl(body.decode("latin-1"), keep_blank_values=True))
                sent = utc(f["transmit_time"], "%y-%m-%d %H:%M:%S")
                return 200, log.take(received, "web", f["imei"], int(f["momsn"]), sent, bytes.fromhex(f["data"]))
            except Exception as e:
                return 500, f"{clock(received)} Cannot record a web delivery, it stays in the maker's queue: {e!a}"

        def log_message(self, *args):                     # would print the word
            pass

    return Server(("127.0.0.1", port), Handler)


def secret(name, form, rule):
    """Never from the command line, which other programs can read and the shell keeps."""
    value = os.environ.get(name) or getpass.getpass(name + ": ")
    if not re.fullmatch(form, value):
        sys.exit(f"{name} must be {rule}")
    return value


def main():
    p = argparse.ArgumentParser(
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Record the satellite messages in NAME.csv and their beacons in NAME.bin.",
        epilog="The mailbox password and the WORD come from INBOX_PASSWORD and INBOX_KEY in the\nenvironment, or are asked for. "
               'Make a new WORD with\n  python -c "import secrets; print(secrets.token_urlsafe())"\n'
               "Do not select text in this window during a flight: some consoles hold up the program meanwhile.")
    p.add_argument("name", metavar="NAME", help="must not be the name of a radio capture")
    p.add_argument("--imei", metavar="NUMBER", required=True, help="number of our modem, 15 digits")
    p.add_argument("--mail", nargs=2, metavar=("SERVER", "USER"),
                   help="read the INBOX of this mailbox over IMAP with TLS and change nothing in it. Empty it before each flight, because "
                        "every satellite message in it goes into the log, and look into the junk folder, which is not read")
    p.add_argument("--listen", type=int, metavar="PORT",
                   help="take web deliveries, but only on 127.0.0.1. Something else, which you choose, has to receive them over HTTPS at "
                        "https://YOUR-ADDRESS/WORD and pass them on to this port. In the maker's account choose the format HTTP_POST")
    p.add_argument("--files", metavar="FOLDER", help="read saved mails (.eml), after the flight")
    a = p.parse_args()
    if not re.fullmatch("[0-9]{15}", a.imei):
        p.error("an IMEI has 15 digits")
    if not a.mail and a.listen is None and not a.files:
        p.error("give --mail, --listen or --files")
    password = a.mail and secret("INBOX_PASSWORD", "[ -~]+", "plain ASCII text")
    # 16 random ones are 96 bits, more than anybody can try out
    word = a.listen is not None and secret("INBOX_KEY", "[A-Za-z0-9_-]{16,}", "at least 16 letters, digits, - or _")
    try:
        log = Log(a.name, a.imei)
        if a.files:
            read_files(log, a.files)
        if a.listen is not None:
            server = web_server(log, a.listen, word)
            say(f"Taking web deliveries on 127.0.0.1:{server.server_port}")
            threading.Thread(target=server.serve_forever, daemon=True).start()
    except (OSError, OverflowError) as e:                 # no such folder, no such port, or the port is taken
        sys.exit(f"Cannot start: {e}")
    with suppress(KeyboardInterrupt):
        if a.mail:
            watch_mail(log, *a.mail, password)
        while a.listen is not None:                       # goes on without the mailbox
            sleep(60)
        if a.mail:
            sys.exit(1)


if __name__ == "__main__":
    main()
