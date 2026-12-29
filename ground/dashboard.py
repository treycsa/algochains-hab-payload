"""Ground dashboard: the flight, the links against the mission plan, and flight board against ground twin. Standard library only.

    python dashboard.py --radio station.csv --station LAT LON METRES --inbox satellite.csv --record flight.jsonl --twin twin.bin
    python dashboard.py --beacons beacons.bin --sky sky.bin      # raw beacons and packets, from the bench
    python dashboard.py --demo                                   # a made-up flight, 60 times as fast

With --key FILE, the key of the flight, the pages go by the seals on the beacons: logs.by_seal() has the rule. Never show that file.

/ is for the crew. /video is for the camera: it never gets a position. But its map shows how far and in which direction the
payload is from the station, so do not show where the station is until the payload is back.
Reads files that something else appends to. It listens on this computer only, never transmits and never writes to them.
"""
import argparse
import io
import json
import pathlib
import socket
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import live
import seal
import simulate
import simulate_flight
from stats import summarise, summarise_beacons, write_csv

HERE = pathlib.Path(__file__).parent
LOGS = {"radio": "receive log", "inbox": "satellite log", "record": "flight record"}


class Source:
    """A file of raw packets or beacons. While it cannot be read, the figures stay as they were, with an `error`."""

    def __init__(self, path=None, data=b"", parse=summarise):
        self.path, self.data, self.parse = path, data, parse
        self.key, self.result, self.grew = None, parse(data), None

    def read(self):
        return self.path.read_bytes() if self.path and self.path.exists() else self.data

    def summary(self):
        error = {}
        try:
            if self.path and not self.path.exists():
                error["error"] = f"There is no file {self.path}. Is its name right?"
            elif self.path:
                stat = self.path.stat()
                key = stat.st_size, stat.st_mtime_ns
                if key != self.key:
                    self.result, self.key, self.grew = self.parse(self.path.read_bytes()), key, stat.st_mtime
        except Exception as e:
            error["error"] = f"{type(e).__name__}: {e}"
        return {**self.result, "silent_s": self.grew and time.time() - self.grew, **error}


def steady():
    """Seconds by a clock that nobody can set, and that goes on while the computer sleeps."""
    which = getattr(time, "CLOCK_BOOTTIME", getattr(time, "CLOCK_MONOTONIC", None))            # on Linux, on a Mac, and Windows has neither
    return time.monotonic() if which is None else time.clock_gettime(which)


class Flight:
    """The flight as far as its logs know it. A log that is not there yet is left out, and the crew is told. One that was there and is gone
    is like one that cannot be read: the figures stay, and get older."""

    def __init__(self, files, station=None, clock=None, ticks=None, key=None):
        self.files, self.station, self.lock, self.key = files, station, threading.Lock(), key
        self.clock, self.ticks = clock or time.time, ticks or clock or steady
        self.at, self.now, self.good, self.since = None, {}, {}, 0     # `good`: the newest answer from logs that could be read
        self.seen, self.lead, self.ahead = set(), None, None
        self.behind, self.lines, self.jumps = 0, 0, []
        self.rows, self.sets, self.told = 0, [], 0                     # told: so much of what the clock was set by is in `sets`

    def newest(self, ticks):
        """The receive log shows how far the clock of this computer is ahead. If somebody sets it, that is no longer true. So the time from
        before goes on until the log shows a change like that: after two more beacons, because it goes by the middle one of the last three.
        If none ever came by radio, the new time counts at once, and what was typed before is moved by the same.

        This program sees itself that somebody set the clock: its other clock, which nobody can set, goes on. So it tells the reader
        of the receive log by how much, and how many rows that log had at the look before (`sets`). Then the first beacon after
        that is dated right, and no other beacon can take that back."""
        lead = self.clock() - ticks
        self.lead = lead if self.lead is None else self.lead
        moved = lead - self.lead
        if abs(moved - self.told) > 2:
            self.sets.append((self.rows, moved - self.told))
            self.told = moved
        x = self.read(ticks + self.lead)
        shown = None if None in (x["ahead"], self.ahead) else x["ahead"] - self.ahead
        if abs(moved) > 2 and (shown is None or abs(shown - moved) < abs(shown)):
            if shown is None:
                self.jumps.append((self.lines, moved))
            self.behind, moved = 0, 0
            x = self.read(ticks + lead)
        if abs(moved) <= 2:
            self.lead, self.ahead, self.told = lead, x["ahead"], 0
        self.behind, self.lines, self.rows = x["behind"], x["lines"], x["rows"]
        return x

    def read(self, now):
        there = {k: path for k, path in self.files.items() if path and path.exists()}
        for k in self.seen - set(there):
            raise FileNotFoundError(f"the {LOGS[k]} is gone: {self.files[k]}. Bring it back, or start this program again without it")
        self.seen |= set(there)
        x = live.look(now, station=self.station, behind=self.behind, jumps=self.jumps, sets=self.sets, key=self.key, **there)
        x["cautions"] += [f"There is no {LOGS[k]} at {path}. Is its name right?" for k, path in self.files.items()
                          if path and k not in there]
        return x

    def look(self):
        with self.lock:                                                # both pages ask, and one answer a second is enough
            ticks = self.ticks()
            if self.at is None or ticks - self.at >= 1:
                self.at = ticks
                try:
                    self.now = self.good = self.newest(ticks)
                    self.since = ticks
                except Exception as e:                                 # the pages have to go on in the flight, and say so
                    old = live.later(self.good, ticks - self.since) if self.good else {}
                    self.now = {**old, "error": f"{type(e).__name__}: {e}"}
            return self.now


class Demo(Flight):
    """A made-up flight from ten minutes before the release, 60 times as fast."""
    speed = 60

    def __init__(self, clock=None):
        start, self.folder, self.flight = time.time(), tempfile.TemporaryDirectory(), simulate_flight.demo()
        super().__init__({}, self.flight.stations[0].place,
                         clock or (lambda: simulate_flight.T0 + min(self.speed * (time.time() - start) - 600, self.flight.last + 60)))

    def read(self, now):
        files = self.flight.save(self.folder.name, now - simulate_flight.T0)
        self.files = {"radio": files["radio"][0], "inbox": files["inbox"], "record": files["record"]}
        return super().read(now)


class Server(ThreadingHTTPServer):
    allow_reuse_address = False  # on Windows, reuse lets two programs share a port

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def make_server(sky, twin, demo, port, radio=None, flight=None):
    sources = {"sky": sky, "twin": twin, "radio": radio or Source(parse=summarise_beacons)}
    pages = {"/": "dashboard.html", "/video": "video.html"}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Host", "").rsplit(":", 1)[0] not in ("127.0.0.1", "localhost"):
                return self.send_error(403)                            # the page of a stranger can give its own name to this address
            if self.path in pages:
                body, kind = (HERE / pages[self.path]).read_bytes(), "text/html; charset=utf-8"
            elif self.path == "/data":
                x = flight.look() if flight else {}
                body, kind = {"demo": demo or x.get("made_up", False), "flight": x or None,
                              **{k: s.summary() for k, s in sources.items()}}, "json"
            elif self.path == "/video.json":
                x = live.public(flight.look() if flight else {})
                body, kind = {"demo": demo or x.get("made_up", False), "speed": Demo.speed if demo else 1, **x}, "json"
            elif self.path in ("/sky.csv", "/twin.csv"):
                text = io.StringIO()
                if demo:
                    text.write("# SIMULATED DATA\n")
                write_csv(sources[self.path[1:-4]].read(), text)
                body, kind = text.getvalue().encode(), "text/csv"
            else:
                return self.send_error(404)
            if kind == "json":
                body, kind = json.dumps(body).encode(), "application/json"
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    return Server(("127.0.0.1", port), Handler)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--radio", type=pathlib.Path, help="receive log")
    p.add_argument("--station", nargs=3, type=float, metavar=("LAT", "LON", "METRES"), help="where the receiver stands")
    p.add_argument("--inbox", type=pathlib.Path, help="satellite log")
    p.add_argument("--record", type=pathlib.Path, help="flight record")
    p.add_argument("--key", type=seal.load, metavar="FILE", help="the key of the flight: go by the seals on the beacons")
    p.add_argument("--beacons", type=pathlib.Path, help="raw beacons")
    p.add_argument("--sky", type=pathlib.Path, help="flight board packets, wired or from its log")
    p.add_argument("--twin", type=pathlib.Path, help="ground twin packets")
    p.add_argument("--demo", action="store_true", help="made-up data, marked as simulated")
    p.add_argument("--port", type=int, default=8877)
    a = p.parse_args()
    files = {"radio": a.radio, "inbox": a.inbox, "record": a.record}
    if a.demo == bool(a.sky or a.twin or a.beacons or any(files.values())):
        p.error("give --demo, or at least one file")
    if a.key and not (a.radio or a.inbox):
        p.error("--key is for the beacons of --radio and --inbox")
    sky, twin = (Source(data=d) for d in simulate.demo()) if a.demo else (Source(a.sky), Source(a.twin))
    flight = Demo() if a.demo else Flight(files, a.station, key=a.key) if any(files.values()) else None
    server = make_server(sky, twin, a.demo, a.port, Source(a.beacons, parse=summarise_beacons), flight)
    print(f"http://127.0.0.1:{server.server_port}/ for the crew, http://127.0.0.1:{server.server_port}/video for the camera", flush=True)
    if a.station:
        print("The camera's map shows how far and in which direction the payload is from the station. "
              "Do not show or say where the station is until the payload is back.", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
