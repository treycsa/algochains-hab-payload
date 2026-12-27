"""Ground dashboard: flight board against ground twin. Standard library only.

    python dashboard.py --sky sky.bin --twin twin.bin
    python dashboard.py --demo

Reads capture files that something else appends to. It listens on this computer
only, never transmits and never writes to the captures.
"""
import argparse
import io
import json
import pathlib
import socket
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import simulate
from stats import summarise, write_csv

PAGE = pathlib.Path(__file__).with_name("dashboard.html")


class Source:
    def __init__(self, path=None, data=b""):
        self.path, self.data, self.key, self.result = path, data, None, None

    def read(self):
        return self.path.read_bytes() if self.path and self.path.exists() else self.data

    def summary(self):
        stat = self.path.stat() if self.path and self.path.exists() else None
        key = (stat.st_size, stat.st_mtime_ns) if stat else ()
        if key != self.key:
            self.result, self.key = summarise(self.read()), key
        silent = time.time() - stat.st_mtime if stat else None
        return {**self.result, "silent_s": silent}


class Server(ThreadingHTTPServer):
    allow_reuse_address = False  # on Windows, reuse lets two programs share a port

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def make_server(sky, twin, demo, port):
    sources = {"sky": sky, "twin": twin}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/":
                body, kind = PAGE.read_bytes(), "text/html; charset=utf-8"
            elif self.path == "/data":
                body = json.dumps({"demo": demo, **{k: s.summary() for k, s in sources.items()}}).encode()
                kind = "application/json"
            elif self.path in ("/sky.csv", "/twin.csv"):
                text = io.StringIO()
                if demo:
                    text.write("# SIMULATED DATA\n")
                write_csv(sources[self.path[1:-4]].read(), text)
                body, kind = text.getvalue().encode(), "text/csv"
            else:
                return self.send_error(404)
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
    p.add_argument("--sky", type=pathlib.Path)
    p.add_argument("--twin", type=pathlib.Path)
    p.add_argument("--demo", action="store_true", help="made-up data, marked as simulated")
    p.add_argument("--port", type=int, default=8877)
    a = p.parse_args()
    if a.demo == bool(a.sky or a.twin):
        p.error("give --demo, or --sky and/or --twin")
    sky, twin = (Source(data=d) for d in simulate.demo()) if a.demo else (Source(a.sky), Source(a.twin))
    server = make_server(sky, twin, a.demo, a.port)
    print(f"http://127.0.0.1:{server.server_port}/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
