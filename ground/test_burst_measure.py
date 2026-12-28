"""A measurement, not for merge. Two questions about the inbox's web server, each with 5 connections that may wait to be taken
(Python's own number) and with 128:
1. Nobody serves. How many connections get in, one after the other, and what happens to the next one?
2. As in test_inbox.Web.test_the_same_message_at_the_same_moment: a server that was just started, 16 deliveries at one moment,
   8 of them the same message, and a disk that takes 10 ms longer for each write. How often is one not answered with 200, and
   how often does one take a second or more?
It fails on purpose, so that the check prints the figures."""
import collections
import http.client
import os
import platform
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

import inbox
import test_inbox
from test_inbox import IMEI, WORD, form, packet

BURSTS = int(os.environ.get("BURSTS", 300))


class Measure(test_inbox.Case):
    def server(self, queue, name):
        with mock.patch.object(inbox.Server, "request_queue_size", queue):
            return inbox.web_server(inbox.Log(str(self.dir / name), IMEI), 0, WORD)

    def waiting(self, queue):
        server, held = self.server(queue, f"w{queue}"), []
        try:
            for n in range(200):                                                 # a Mac allows 256 open files
                try:
                    held.append(socket.create_connection(("127.0.0.1", server.server_port), timeout=3))
                except OSError as e:
                    return f"{n} got in, then {type(e).__name__} {e}"
            return "200 got in, and no more were tried"
        finally:
            for s in held:
                s.close()
            server.server_close()

    def post(self, port, body):
        start = time.monotonic()
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            c.request("POST", "/" + WORD, body, {"Content-Type": "application/x-www-form-urlencoded"})
            result = c.getresponse().status
        except Exception as e:
            result = f"{type(e).__name__} {e}"
        finally:
            c.close()
        return result, time.monotonic() - start

    def burst(self, queue, k):
        server = self.server(queue, f"b{queue}_{k}")
        threading.Thread(target=server.serve_forever, args=[0.02], daemon=True).start()
        try:
            bodies = [form(packet())] * 8 + [form(packet(n), n=n) for n in range(20, 28)]
            with ThreadPoolExecutor(16) as pool:
                return list(pool.map(self.post, [server.server_port] * 16, bodies))
        finally:
            server.shutdown()
            server.server_close()

    def test_measure(self):
        lines = [f"{platform.platform()}, Python {platform.python_version()}, {os.cpu_count()} processors"]
        lines += [f"nobody serves, {queue} may wait: {self.waiting(queue)}" for queue in (5, 128)]
        seen, flush, start = {5: [], 128: []}, os.fsync, time.monotonic()
        with mock.patch("os.fsync", lambda f: (time.sleep(0.01), flush(f))):
            for k in range(BURSTS):
                for queue in seen:                                               # in turns, so that both meet the same computer
                    seen[queue].append(self.burst(queue, k))
        for queue, bursts in seen.items():
            posts = [p for b in bursts for p in b]
            bad, slow = (sum(any(test(p) for p in b) for b in bursts) for test in (lambda p: p[0] != 200, lambda p: p[1] >= 0.9))
            lines += [f"{len(bursts)} bursts of 16, {queue} may wait: {bad} with an answer that is not 200, {slow} with a delivery "
                      f"that took 0.9 s or more, the slowest {max(p[1] for p in posts):.2f} s",
                      f"    all answers: {dict(collections.Counter(p[0] for p in posts))}",
                      f"    deliveries of 0.9 s or more: {sum(p[1] >= 0.9 for p in posts)} of {len(posts)}"]
        self.fail("\n" + "\n".join(lines + [f"the bursts took {time.monotonic() - start:.0f} s"]))
