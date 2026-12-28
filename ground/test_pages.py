"""What people read on the two web pages. It runs the script of each page with Node.js and without a browser, so it sees the words and
the places in the drawings, but not colours, sizes or overlaps. The numbers are worked out by hand from the round flight in
simulate_flight.py."""
import html
import html.parser
import json
import pathlib
import re
import shutil
import subprocess
import threading
import unittest
import urllib.request

import dashboard
import live
import simulate
import simulate_flight
from simulate_flight import LANDING, LAST, T0, WINDOW
from test_dashboard import MOMENTS, Case

HERE = pathlib.Path(__file__).parent
NODE = shutil.which("node")
CREW, CAMERA = "dashboard.html", "video.html"
TYPED = '<img src=x onerror="alert(1)">'               # what the crew types may look like HTML
SILENT = "The dashboard program does not answer. Start it again."
MISTAKE = "This page has a mistake"


def words(text):
    return " ".join(html.unescape(re.sub("<[^>]*>", " ", text)).split())


class Tags(html.parser.HTMLParser):
    """Which tags are open, which classes are used, and what does not fit."""

    def __init__(self, text):
        super().__init__()
        self.open, self.wrong, self.classes = [], [], set()
        self.feed(text)
        self.close()
        self.wrong += [f"<{tag}> has no end" for tag in self.open]

    def handle_starttag(self, tag, attrs):
        self.classes |= set((dict(attrs).get("class") or "").split())
        self.open += [tag] if tag not in ("meta", "br") else []

    def handle_startendtag(self, tag, attrs):
        self.classes |= set((dict(attrs).get("class") or "").split())

    def handle_endtag(self, tag):
        if self.open[-1:] == [tag]:
            self.open.pop()
        else:
            self.wrong.append(f"</{tag}> after {self.open[-3:]}")


def styles(page):
    """[(selector, {property: value})] in the order of the page. Rules for narrow or dark screens are among them."""
    text = re.sub(r"/\*.*?\*/", "", (HERE / page).read_text(encoding="utf-8").split("<style>")[1].split("</style>")[0], flags=re.S)
    return [(one.strip(), dict(d.split(":", 1) for d in body.split(";") if d.strip()))
            for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", text) for one in selectors.split(",")]


def contrast(a, b):
    """Of two colours like #fff, from 1 to 21. Text needs 4.5 (WCAG 2.2, 1.4.3)."""
    def light(c):
        c = c.lstrip("#")
        v = [int(x, 16) / 255 for x in re.findall("..", "".join(2 * x for x in c) if len(c) == 3 else c)]
        r, g, b = (x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05
    low, high = sorted((light(a), light(b)))
    return high / low


@unittest.skipUnless(NODE, "needs Node.js")
class Page(Case):
    def answers(self, t, *without, **other):
        """What the server sends to the page of the crew and to the filmed one at second t, without the logs that are named."""
        files = self.files(t)
        station = {**files, **other}.get("station")
        logs = {k: v for k, v in files.items() if k not in (*without, "station")}
        return self.serve(flight=dashboard.Flight(logs, station, lambda: T0 + t))

    def serve(self, *sources, **other):
        server = dashboard.make_server(*(sources or (dashboard.Source(), dashboard.Source())), False, 0, **other)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        address = f"http://127.0.0.1:{server.server_port}/"
        try:
            return [json.load(urllib.request.urlopen(address + name)) for name in ("data", "video.json")]
        finally:
            server.shutdown()
            server.server_close()

    def play(self, page, *steps, wide=1200, mistake=False):
        """The HTML in each part of the page, or None if it is hidden, after each step of (what the server answers, seconds)."""
        top, script = (HERE / page).read_text(encoding="utf-8").split("<script>")
        ids = {m[1]: " hidden" in m[0] for m in re.finditer(r'<[^>]*\bid="(\w+)"[^>]*>', top)}
        job = {"script": script.split("</script>")[0], "ids": ids, "wide": wide, "steps": steps,
               "address": {CREW: "/data", CAMERA: "/video.json"}[page]}
        p = subprocess.run([NODE, str(HERE / "page_player.js")], input=json.dumps(job).encode(), capture_output=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr.decode("utf-8", "replace"))
        seen = json.loads(p.stdout)
        self.assertEqual(MISTAKE in json.dumps(seen), mistake, seen[-1].get("error"))
        return seen

    def read(self, page, answer):
        """The words in each part of the page that is not hidden."""
        return {k: words(v) for k, v in self.play(page, (answer, 1))[0].items() if v is not None}


class InTheFlight(Page):
    def test_in_the_climb(self):
        crew, camera = self.answers(3000)
        x = self.read(CAMERA, camera)
        self.assertEqual((x["clock"], x["state"], "stale" in x), ("T+0:50:00", "since the release", False))
        self.assertEqual(x["links"], "Radio: heard 9 s ago Satellite: message 4 min ago 49.0 km from the ground station")
        self.assertTrue(x["chart"].endswith(" 15.3 km 50,000 ft rising at 5.0 m/s −57 °C outside"), x["chart"])
        self.assertNotIn("burst", x["chart"])
        self.assertEqual(x["map"], "20 km 40 km ground station N")
        x = self.read(CREW, crew)
        self.assertEqual((x["when"], x["warnings"], "error" in x), ("T+0:50:00 since the release", "", False))
        self.assertEqual(x["facts"], (
            "Point the antenna 90° E, 18° up From true north. Position 8.8 s old. "
            "Radio-off window In 55 min Stop the receiver at T+1:45:00 for 16 min, if it has fallen below 25 km. "
            "Altitude 15.25 km Rising at 5.0 m/s. On average 5.0, planned 5.0. Position 8.8 s old. "
            "Heard 8.8 s ago Signal to noise −5.3 dB. The limit is about −20 dB. Satellite 4.1 min ago."))
        self.assertEqual(x["away"], "49.0 km from the station, in a straight line. Dotted where nothing was heard.")
        self.assertIn("Position 0.00000, 0.41860 Outside temperature −56.5 °C", x["last"])
        self.assertTrue(x["land"].startswith("No landing estimate yet. It is still rising at 15.2 km"), x["land"])
        self.assertIn("flight", x)
        self.assertFalse({"boards", "tiles", "altbox"} & set(x))                 # these are for files from the bench

    def test_the_drawings_are_to_scale(self):
        """At 2990 s it is at 15.25 km. Its place follows from the lines of the kilometres and from the times below."""
        crew, camera = self.answers(3000)
        chart = self.play(CAMERA, (camera, 1))[0]["chart"]
        km = [float(y) for y in re.findall(r'<path d="M[\d.]+ ([\d.]+)H', chart)]                           # one for every 5 km
        times = {t: float(x) for x, t in re.findall(r'<text class="halo" x="([\d.]+)"[^>]*>T\+(\d:\d\d)</text>', chart)}
        across, down = times["1:00"] - times["0:30"], km[4] - km[3]
        self.assertTrue(across > 0 > down)
        there = times["0:30"] + across * (2990 - 1800) / 1800, km[3] + down * 0.05
        x, y, wide, high = (float(v) for v in re.search(r"M([\d.]+) ([\d.]+)h([\d.]+)v([\d.]+)h-", chart).groups())
        line = re.findall(r'<path d="M[^"]*L([\d.]+) ([\d.]+)" fill="none" stroke="#fff" stroke-width', chart)[-1]
        for place in (x + wide / 2, y + high / 2), (float(v) for v in line):     # the payload, and the end of its line
            for a, b in zip(place, there):
                self.assertAlmostEqual(a, b, delta=0.2)
        way = self.play(CREW, (crew, 1))[0]["way"]
        km = {int(v): float(y) - 4 for y, v in re.findall(r'y="([\d.]+)" text-anchor="end">(\d+)</text>', way)}
        times = {t: float(x) for x, t in re.findall(r'<text x="([\d.]+)"[^>]*>(\d:\d\d:\d\d)</text>', way)}
        x, y = (float(v) for v in re.search(r'L([\d.]+) ([\d.]+)" fill="none" stroke="var\(--sky\)"', way).groups())
        self.assertGreater(km[15], km[20])
        self.assertAlmostEqual(y, km[15] + (km[20] - km[15]) * 0.05, delta=0.2)
        self.assertAlmostEqual(x, times["0:30:00"] + (times["1:00:00"] - times["0:30:00"]) * (2990 - 1800) / 1800, delta=0.2)

    def test_from_the_countdown_to_the_landing(self):
        crew, camera = self.answers(-300)
        self.assertEqual(self.read(CREW, crew)["when"], "No release and no planned release yet")
        self.assertEqual([self.read(CAMERA, camera)[k] for k in ("clock", "state")], ["Waiting", "for the countdown"])
        self.flight.entries.insert(2, (-7000, "t0", {"at": T0}))
        crew, camera = self.answers(-300)
        self.assertEqual(self.read(CREW, crew)["when"], "T−0:05:00 to the planned release")
        x = self.read(CAMERA, camera)
        self.assertEqual((x["clock"], x["state"]), ("T−0:05:00", "to the planned release"))
        self.assertTrue(x["chart"].endswith("+2:00"), x["chart"])                # no height, no "level" and no kilometres beside it yet
        self.assertIn("No data yet", x["marks"])
        crew, camera = self.answers(6100)
        self.assertIn(" 25 km, T+1:22:21 burst, T+1:39:51 25.3 km 82,800 ft falling at 50 m/s −", self.read(CAMERA, camera)["chart"])
        self.assertIn("Falling at 50.0 m/s.", self.read(CREW, crew)["facts"])
        crew, camera = self.answers(LANDING + 200)
        self.assertIn(" 0.25 km 800 ft landed at T+2:09:51 ", self.read(CAMERA, camera)["chart"])
        x = self.read(CREW, crew)
        self.assertTrue(x["facts"].startswith("Where it lies 0.00000, 1.09060 North, east. Position 8.8 s old. Radio-off window Over "))
        self.assertIn("Altitude 0.25 km Not rising or falling.", x["facts"])
        self.assertEqual(x["land"], "")

    def test_the_landing_estimate(self):
        """At 6500 s the page of the crew says 16 minutes. The camera gets the time only if real flights show how good it is."""
        crew, camera = self.answers(6500)
        self.assertRegex(self.read(CREW, crew)["land"],
                         r"^It should land near 0\.0000, 1\.0\d{3} in about 16 min, at \d\d:\d\d\. That is 116 km E of the station\. ")
        self.assertIn("should land here", self.read(CREW, crew)["map"])
        self.assertNotIn("should land here", self.read(CAMERA, camera)["map"])
        self.assertNotIn("lands_s", camera)
        for seconds, text in ((3000, "50 min"), (1290, "20 min"), (960, "16 min"), (91, "2 min"), (59, None), (None, None)):
            state = self.read(CAMERA, {**camera, "lands_s": seconds})["state"]
            self.assertEqual(state, "since the release" + (f" It should land in about {text}" if text else ""), seconds)
        later = self.play(CAMERA, ({**camera, "lands_s": 960}, 0.5), ("none", 600), ("none", 600))              # it counts down by itself
        self.assertEqual([re.findall(r"in about (\d+) min", x["state"]) for x in later], [["16"], ["6"], []])
        spot = crew["flight"]["landing"]
        crew["flight"]["landing"] = {**spot, "in_s": -5, "km": 3.2}
        text = self.read(CREW, crew)["land"]
        self.assertRegex(text, r"^It should land near [\d., ]+ by now\. The time was \d\d:\d\d\. ")
        self.assertTrue(text.endswith(" km E of the station. " + spot["text"]), text)

    def test_a_finger_on_a_drawing(self):
        """It touches the middle of the altitude chart, and the page says what was measured at that time."""
        crew, _ = self.answers(3000)
        before, touched, after = self.play(CREW, (crew, 1), ("touch", 0), ("leave", 0))
        self.assertNotIn("wayt", before)
        h, m, s, km = (float(v) for v in re.match(r"^(\d):(\d\d):(\d\d): ([\d.]+) km$", touched["wayt"]).groups())
        self.assertAlmostEqual(km, 0.3 + 0.005 * (3600 * h + 60 * m + s), delta=0.01)
        self.assertGreater(m, 40)                                                # the plan goes on, so it is right of the newest height
        self.assertEqual(after["wayt"], "")

    def test_the_window_gets_narrower(self):
        for page, answer, drawing in zip((CREW, CAMERA), self.answers(3000), ("way", "chart")):
            wide, narrow = self.play(page, (answer, 1), ("wide", 0))
            self.assertNotEqual(wide[drawing], narrow[drawing])
            self.assertEqual(words(wide[drawing])[:20], words(narrow[drawing])[:20])

    def test_a_place_that_nobody_knows(self):
        """Nothing was heard since the end of the fall, so nobody says that it has landed."""
        self.heard((-600, 7700), sent=())
        x = self.read(CAMERA, self.answers(LANDING + 300)[1])
        self.assertNotIn("landed at", x["chart"])
        self.assertRegex(x["links"], r"^Radio: heard 6 min ago No satellite message yet ")                       # 389 s
        camera = self.answers(LANDING + 300)[1]
        for phase, speed, metres, text in ("falling", 0, 1500, "probably landed"), ("falling", 0, 13_500, "level"), (
                "landed", 0, 1500, "landed"), ("rising", 0.1, 1500, "level"):    # in calm air it can hang still at any height
            chart = self.read(CAMERA, {**camera, "phase": phase, "rate_m_s": speed, "height_m": metres, "events": []})["chart"]
            self.assertRegex(chart, rf" ft {text} ")
            self.assertNotIn("landed at", chart)

    def test_no_direction(self):
        crew, _ = self.answers(3000, station=None)
        x = self.read(CREW, crew)
        self.assertIn("Point the antenna – Start this program with --station to see where to.", x["facts"])
        self.assertEqual(x["away"], "")
        x = self.read(CREW, self.answers(-300)[0])
        self.assertIn("The payload is beside the station.", x["facts"])
        self.assertIn("mapbox", x)
        x = self.read(CREW, self.answers(3000, "radio", "inbox")[0])
        self.assertIn("Point the antenna – No position yet. Radio-off window No receive log This page cannot tell", x["facts"])
        self.assertNotIn("mapbox", x)
        crew, _ = self.answers(3000)
        crew["flight"]["aim"] = {"bearing": 225.4, "point": "SW", "up": -0.6}   # behind the horizon
        self.assertIn("Point the antenna 225° SW, 0° up", self.read(CREW, crew)["facts"])

    def test_nobody_typed_the_release(self):
        self.flight.entries = [e for e in self.flight.entries if e[1] != "release"]
        self.heard((3000, LAST))
        crew, camera = self.answers(5500)
        x = self.read(CAMERA, camera)
        self.assertEqual((x["clock"], x["state"]), ("In flight", ""))
        self.assertNotIn("T+", x["chart"])                                       # its times count from the first position
        self.assertEqual(self.read(CREW, crew)["when"], "In flight. Nobody typed the release, so T+ is not known")
        crew, camera = self.answers(LANDING + 200)
        self.assertEqual(self.read(CAMERA, camera)["clock"], "Landed")
        self.assertEqual(self.read(CREW, crew)["when"], "Landed. Nobody typed the release, so T+ is not known")

    def test_the_radio_off_window(self):
        """It ends at 7260 s. The camera sees why nothing is heard, and no longer than that, even if no answer comes."""
        self.parachute()
        _, camera = self.answers(6500)
        text = "Radio off on purpose until T+2:01:00, to show that the satellite link works alone"
        seen = self.play(CAMERA, (camera, 1), ("none", 7200 - 6501), ("none", 120))
        self.assertEqual([words(x["links"]).startswith(text) for x in seen], [True, True, False])
        self.assertEqual(WINDOW[1], 7260)
        self.assertRegex(words(seen[2]["links"]), r"^Radio: heard 17 min ago ")  # since 6290 s


class Marks(Page):
    ROWS = (["first", "met", "91.0%", "at least 90%"], ["second", "missed", "12.0%", "at least 80%"],
            ["third", "open", "3", "at least 10"], ["fourth", None, "", "none"])

    def test_each_state_has_its_own_sign_and_words(self):
        crew, camera = self.answers(3000)
        for answer in crew["flight"], camera:
            answer["marks"] = {"Radio link": self.ROWS[:3], "Satellite link": self.ROWS[3:]}
        rows = re.findall(r"<tr><td>.*?</tr>", self.play(CREW, (crew, 1))[0]["marks"])
        self.assertEqual([words(r) for r in rows], ["first 91.0% at least 90% ✓ Met", "second 12.0% at least 80% ✕ Missed",
                                                    "third 3 at least 10 ○ Not yet", "fourth No data none –"])
        shown = self.play(CAMERA, (camera, 1))[0]["marks"]
        self.assertEqual(re.findall(r'<li class="(\w*)"><i role="img" aria-label="([\w ]+)">(.)</i>', shown),
                         [("met", "met", "✓"), ("missed", "missed", "✕"), ("open", "not yet met", "○"), ("", "no data yet", "–")])
        self.assertIn("Satellite link so far – fourth No data yet needed: none", words(shown))
        for phase, text in ("ground", "what we need"), ("landed", "whole flight"):
            self.assertIn(f"Radio link {text}", self.read(CAMERA, {**camera, "phase": phase})["marks"])


class WhatTheCrewTypesAndIsTold(Page):
    def test_warnings_come_first_and_look_different(self):
        crew, _ = self.answers(3000)
        crew["flight"].update(warnings=["Act now: 1 < 2.", "This too."], cautions=["Not right."])
        self.assertEqual(self.play(CREW, (crew, 1))[0]["warnings"],
                         '<p>Act now: 1 &#60; 2.</p><p>This too.</p><p class="calm">Not right.</p>')

    def test_an_urgent_tile_is_marked(self):
        """What the crew has to do now looks different from what is only old, and says it in words too."""
        crew, _ = self.answers(3000)
        for what, urgent, start in ("Not yet", False, '<div class="card"><p>Radio-off window</p>'), \
                ("Stop the receiver", True, '<div class="card do"><p>Radio-off window. <b>Do this now</b></p>'), \
                ("In 40 s", True, '<div class="card do"><p>Radio-off window. <b>Get ready</b></p>'):
            crew["flight"]["receiver"] = [what, "Why.", urgent]
            facts = self.play(CREW, (crew, 1))[0]["facts"]
            self.assertIn(f'{start}<div class="v">{what}</div><p>Why.</p></div>', facts)
        for seconds, quiet, phase, old in (120, None, "rising", False), (121, None, "rising", True), (121, 7260, "falling", False), \
                (121, None, "landed", False):
            crew["flight"].update(height_s=seconds, quiet=quiet, phase=phase, place=None)
            facts = self.play(CREW, (crew, 1))[0]["facts"]
            self.assertIn(f'<div class="card{" old" * old}"><p>Point the antenna</p>', facts, (seconds, quiet, phase))

    def test_the_card_takes_no_data(self):
        self.assertIn("Memory card Working ", self.read(CREW, self.answers(3000)[0])["last"])
        self.flight.change(range(2900, LAST, 10), valid=simulate_flight.ALL & ~live.beacon.CARD)
        x = self.read(CREW, self.answers(3000)[0])
        self.assertIn("Memory card Not working ", x["last"])
        self.assertEqual(x["warnings"], "The memory card takes no data. What we hear is the only record.")

    def test_nothing_that_is_typed_becomes_part_of_the_page(self):
        self.flight.entries.append((-200, "hold", {"reason": TYPED}))
        crew, camera = self.answers(-100)
        seen = self.play(CREW, (crew, 1))[0]
        self.assertEqual(words(seen["when"]), f"Hold: {TYPED}")
        self.assertNotIn("<img", json.dumps(seen))
        x = self.read(CAMERA, camera)
        self.assertEqual((x["clock"], x["state"]), ("Hold", "The countdown is stopped"))
        self.assertNotIn("alert", json.dumps(x))
        crew, _ = self.answers(6500)
        x = crew["flight"]
        x.update(warnings=[TYPED], cautions=[TYPED], notes=[TYPED], error=TYPED)
        for landing in {**x["landing"], "text": TYPED}, {"why": TYPED}:
            x["landing"] = landing
            seen = self.play(CREW, (crew, 1))[0]
            self.assertNotIn("<img", json.dumps(seen))
            for part in "warnings", "notes", "error", "land":
                self.assertIn(TYPED, words(seen[part]), part)


class NoAnswer(Page):
    def test_all_ages_go_on(self):
        """The newest answer was right at 3000 s. After that the ground station's computer is gone."""
        crew, camera = self.answers(3000)
        for how in "none", "hangs", "stops":
            first, short, long, back = self.play(CAMERA, (camera, 1), (how, 3), (how, 60), (camera, 10))
            self.assertIsNone(first["stale"], how)
            self.assertIsNone(short["stale"], how)                               # a short gap is no reason to say anything
            self.assertRegex(long["stale"], r"^Our ground computer has had no new data for 6[34] s\. The clock goes on\.$", how)
            self.assertRegex(long["clock"], r"^T\+0:51:0[34]$", how)             # these two are new every moment, the rest every 6 s
            self.assertRegex(words(long["links"]), r"^Radio: heard (6[7-9]|7[0-3]) s ago Satellite: message 5 min ago ", how)
            self.assertEqual((back["stale"], back["clock"][:8]), (None, "T+0:50:0"), how)
            first, long, back = self.play(CREW, (crew, 101), (how, 60), (crew, 10))
            self.assertIsNone(first["error"], how)
            self.assertRegex(long["error"], rf"^{SILENT} Everything on this page is (5[4-9]|6[01])\.\d s old\.$", how)
            self.assertRegex(long["when"], r"^Nothing new for (5[4-9]|6[01])\.\d s$", how)
            self.assertEqual((back["error"], back["when"]), (None, "T+0:50:00 since the release"), how)

    def test_a_height_that_is_old_says_so(self):
        _, camera = self.answers(3000)
        for seconds, old in (60, False), (100, True):
            chart = words(self.play(CAMERA, (camera, 1), ("none", seconds))[1]["chart"])
            self.assertEqual(bool(re.search(r"outside \d+ s ago$", chart)), old, chart[-60:])

    def test_the_program_never_answered(self):
        """Then nothing is shown that could be taken for a flight."""
        x = {k: v and words(v) for k, v in self.play(CAMERA, ("none", 20))[0].items()}
        self.assertEqual((x["clock"], x["state"]), ("Waiting", "for the ground station"))
        self.assertEqual((x["stale"], x["chart"], x["links"]), ("Our ground computer has had no new data for 20 s.", "", ""))
        x = self.play(CREW, ("none", 20))[0]
        self.assertEqual((x["error"], x["facts"]), (SILENT, ""))
        x = self.read(CAMERA, self.serve()[1])                                   # it answers, but it was not told of a flight
        self.assertEqual((x["clock"], x["state"]), ("Waiting", "for the ground station"))

    def test_the_logs_cannot_be_read(self):
        crew, camera = self.answers(3000)
        camera.update(old_s=600)
        crew["flight"].update(old_s=600, error="PermissionError: inbox.csv")
        self.assertEqual(self.read(CAMERA, camera)["stale"], "Our ground computer has had no new data for 10 min. The clock goes on.")
        text = "The logs cannot be read (PermissionError: inbox.csv)."
        self.assertEqual(self.read(CREW, crew)["error"], f"{text} The figures are 10.0 min old, and only their ages and T+ go on.")
        crew["flight"] = {"error": "PermissionError: inbox.csv"}                 # they never could
        self.assertEqual(self.read(CREW, crew)["error"], text)
        crew["sky"]["error"] = crew["radio"]["error"] = "gone"
        old = "cannot be read (gone). Its figures are from before."
        self.assertEqual(self.read(CREW, crew)["error"], f"{text} The flight board's file {old} The file of raw beacons {old}")

    def test_a_made_up_flight_runs_faster(self):
        """60 times as fast, so ten seconds without an answer are ten minutes of the flight, and nothing is late yet after four."""
        crew, camera = self.answers(3000)
        for answer in crew, camera:
            answer.update(demo=True, speed=60)
        seen = self.play(CAMERA, (camera, 1), ("none", 3), ("none", 7))
        self.assertTrue(all(x["demo"] is not None for x in seen))
        self.assertEqual([x["stale"] is None for x in seen], [True, True, False])
        self.assertRegex(seen[2]["clock"], r"^T\+1:0[01]:\d\d$")
        self.assertIn("demo", self.read(CREW, crew))


class Always(Page):
    def test_no_moment_and_no_missing_log_breaks_a_page(self):
        """Each page draws all of it one after the other. It says so if its script has a mistake, and that ends the test. All that it draws
        is whole, and every class in it has a style."""
        crew, camera = zip(*(self.answers(t, *without) for t in MOMENTS for without in ((), ("radio",), ("inbox",), ("record",))))
        for page, answers in (CREW, crew), (CAMERA, camera):
            tags = Tags((HERE / page).read_text(encoding="utf-8"))
            self.assertEqual(tags.wrong, [], page)
            used = tags.classes
            for wide in 1200, 390:                                               # a phone
                steps = [step for a in answers for step in ((a, 2), ("touch", 0), ("leave", 0), ("wide", 0))]
                for x in self.play(page, *steps, wide=wide):
                    self.assertNotRegex(" ".join(v for v in x.values() if v), r"NaN|undefined|null|Infinity|\[object")
                    for name, text in x.items():
                        tags = Tags(text or "")
                        self.assertEqual(tags.wrong, [], (page, name))
                        used |= tags.classes
            named = {c for selector, _ in styles(page) for c in re.findall(r"\.([a-z]+)", selector)}
            self.assertEqual(used - named, {"km"} if page == CREW else {"open"})                    # these two look like the rest

    def test_a_mistake_in_a_page_is_shown(self):
        """An answer that it cannot draw. It must not look like a page that works, and the next good answer heals it."""
        crew, camera = self.answers(3000)
        broken = {**crew, "flight": {**crew["flight"], "receiver": None}}
        seen = self.play(CREW, (crew, 1), (broken, 2), (crew, 2), mistake=True)
        self.assertEqual([bool(x["error"]) for x in seen], [False, True, False])
        self.assertRegex(seen[1]["error"], rf"^{MISTAKE} \(.+\), so do not trust it\.$")
        seen = self.play(CAMERA, (camera, 1), ({**camera, "events": None}, 1), (camera, 1), mistake=True)
        self.assertEqual([x["stale"] for x in seen], [None, f"{MISTAKE}, so do not trust it.", None])

    def test_no_style_hides_what_the_crew_has_to_see(self):
        """Red lines, the line about old data and the mark of made-up data: nothing hides them, and their letters stand out."""
        for page, parts in (CREW, ("#error", "#warnings p", "#demo")), (CAMERA, ("#stale", "#demo")):
            rules = styles(page)
            self.assertIn(("[hidden]", {"display": "none!important"}), rules, page)
            for part in parts:
                own = {}
                for selector, style in rules:
                    if part.split()[0] in selector:
                        self.assertFalse({"display", "visibility", "opacity", "height", "clip-path", "transform"} & set(style), selector)
                    if selector == part:
                        own.update(style)
                self.assertGreater(contrast(own["color"], own["background"]), 4.5, (page, part))
        rules = dict(styles(CREW))
        self.assertRegex(rules[".do"]["border"], r"^[4-9]px solid var\(--ink\)$")               # the colour of the words
        self.assertRegex(rules[".old"]["border"], r"^2px solid var\(--twin\)$")
        self.assertNotIn("background:none", rules["#warnings p"])

    def test_the_crew_page_with_raw_files_alone(self):
        sky, twin = (dashboard.Source(data=d) for d in simulate.demo())
        x = self.read(CREW, self.serve(sky, twin)[0])
        self.assertNotIn("flight", x)
        self.assertRegex(x["when"], r"^[\d.]+ (min|h) of flight board data")
        self.assertRegex(x["tiles"], r"^Packets received [\d.]+% ✓ Meets target .* Longest silence .* GPS pulse coverage ")
        x = self.read(CREW, self.serve()[0])
        self.assertEqual((x["when"], "error" in x), ("Waiting for the first packet", False))
        self.assertIn("No data", x["tiles"])


if __name__ == "__main__":
    unittest.main()
