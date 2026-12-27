"""Ground dashboard: the flight, the links against the mission plan, and flight board against ground twin. Standard library only.

    python dashboard.py --radio station.csv --station LAT LON METRES --inbox satellite.csv --record flight.jsonl --twin twin.bin
    python dashboard.py --beacons beacons.bin --sky sky.bin      # raw beacons and packets, from the bench
    python dashboard.py --demo                                   # a made-up flight, 60 times as fast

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
import simulate
import simulate_flight
from stats import summarise, summarise_beacons, write_csv

HERE = pathlib.Path(__file__).parent


class Source:
    def __init__(self, path=None, data=b"", parse=summarise):
        self.path, self.data, self.parse = path, data, parse
        self.key = self.result = None

    def read(self):
        return self.path.read_bytes() if self.path and self.path.exists() else self.data

    def summary(self):
        stat = self.path.stat() if self.path and self.path.exists() else None
        key = (stat.st_size, stat.st_mtime_ns) if stat else ()
        if key != self.key:
            self.result, self.key = self.parse(self.read()), key
        silent = time.time() - stat.st_mtime if stat else None
        return {**self.result, "silent_s": silent}


class Flight:
    """The flight as far as its logs know it. A log that is not there yet is left out."""

    def __init__(self, files, station=None, clock=time.time):
        self.files, self.station, self.clock, self.lock, self.at, self.now = files, station, clock, threading.Lock(), None, {}

    def look(self):
        with self.lock:                # both pages ask, and one answer a second is enough
            now = self.clock()
            if self.at is None or not 0 <= now - self.at < 1:
                self.at = now
                try:
                    self.now = live.look(now, station=self.station, **{k: v for k, v in self.files.items() if v and v.exists()})
                except Exception as e:                     # the page has to go on in the flight: it keeps what it had, and says so
                    self.now = {**self.now, "error": f"{type(e).__name__}: {e}"}
            return self.now


class Demo(Flight):
    """A made-up flight from ten minutes before the release, 60 times as fast."""
    speed = 60

    def __init__(self, clock=None):
        start, self.folder, self.flight = time.time(), tempfile.TemporaryDirectory(), simulate_flight.demo()
        super().__init__({}, self.flight.stations[0].place,
                         clock or (lambda: simulate_flight.T0 + min(self.speed * (time.time() - start) - 600, self.flight.last + 60)))

    def look(self):
        with self.lock:
            files = self.flight.save(self.folder.name, self.clock() - simulate_flight.T0)
            self.files = {"radio": files["radio"][0], "inbox": files["inbox"], "record": files["record"]}
        return super().look()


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
    p.add_argument("--beacons", type=pathlib.Path, help="raw beacons")
    p.add_argument("--sky", type=pathlib.Path, help="flight board packets, wired or from its log")
    p.add_argument("--twin", type=pathlib.Path, help="ground twin packets")
    p.add_argument("--demo", action="store_true", help="made-up data, marked as simulated")
    p.add_argument("--port", type=int, default=8877)
    a = p.parse_args()
    files = {"radio": a.radio, "inbox": a.inbox, "record": a.record}
    if a.demo == bool(a.sky or a.twin or a.beacons or any(files.values())):
        p.error("give --demo, or at least one file")
    sky, twin = (Source(data=d) for d in simulate.demo()) if a.demo else (Source(a.sky), Source(a.twin))
    flight = Demo() if a.demo else Flight(files, a.station) if any(files.values()) else None
    server = make_server(sky, twin, a.demo, a.port, Source(a.beacons, parse=summarise_beacons), flight)
    print(f"http://127.0.0.1:{server.server_port}/ for the crew, http://127.0.0.1:{server.server_port}/video for the camera", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
