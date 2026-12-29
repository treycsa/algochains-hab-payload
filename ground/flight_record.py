"""The flight record: what was decided before the flight, and when. Standard library only.

One JSON object per line, appended and never changed:
  {"time": 1800000000.123, "kind": "hold", "reason": "gusts", "prev": "<64 hex digits>"}
  time   unix seconds UTC from the ground computer's clock
  prev   SHA-256 of the line before it, without its line end; 64 zeros in the first line
  kind   check    item, state (go or no-go), value, limit, note: one answered or measured item
         plan     climb_m_s, burst_m, land_m_s, ground_m: the planned flight that the window was worked out from
         t0       at: the planned release time, unix seconds
         window   start_s, end_s (seconds after release), from_m, to_m (heights in the fall): the radio station is off on purpose
         poll     name (fill or release), state (go or no-go), open (the items that are not go)
         hold     reason: written at once as "not given", and once more when it is typed
         release  the balloon was let go, and T+ counts from its time. A second one says that the first was typed too early
         note     text
The seal is the SHA-256 of the newest line. It covers that line too, which the chain alone does not. WHY says what it proves.
"""
import datetime
import hashlib
import json
import os
import pathlib
import re

FIRST = "0" * 64
WHY = """The chain shows damage, and an edit by someone who does not rebuild it, but
anybody can rebuild it, and it shows neither a change in the newest line nor
lines that are cut off at the end. Only a seal that left this computer before
the release proves that nothing was changed later."""
DIGITS = 32         # of the 64. With 16, a crew could prepare two records with the same seal in a quarter of an hour
SIMPLE = str, int, float, bool, type(None)


def seal(line):
    return hashlib.sha256(line).hexdigest()


def show(seal):
    return " ".join(seal[i : i + 4] for i in range(0, DIGITS, 4))


def flat(entry):
    """Is every value in it a word, a number, or a list of those? Nothing else is written here. A value with 100,000 lists inside each
    other is read by the json of Python 3.15, and then stops the program that prints, compares or copies it."""
    return isinstance(entry, dict) and all(isinstance(v, SIMPLE) or isinstance(v, list) and all(isinstance(x, SIMPLE) for x in v)
                                           for v in entry.values())


def read(data):
    """(entry, seal, what is wrong) for each line. The entry is None if it cannot be read, and "" means that nothing is wrong."""
    out, prev = [], FIRST
    for line in data.removesuffix(b"\n").split(b"\n"):
        try:
            entry = json.loads(line)
            if not flat(entry):
                raise ValueError(line[:40])
            wrong = "" if entry["prev"] == prev else "does not follow from the line before it: one was changed, removed or moved"
        except (ValueError, LookupError, TypeError, RecursionError):        # the last one: thousands of brackets inside each other
            entry, wrong = None, "cannot be read"
        prev = seal(line)
        out.append((entry, prev, wrong))
    return out


class Record:
    """Carries on with the record at `path`, or starts it."""

    def __init__(self, path, now):
        self.path = pathlib.Path(path)
        self.path.touch()
        data = self.load()
        lines, cut = read(data), b""
        if lines[-1][0] is None and not data.endswith(b"\n"):       # a new record, or the computer stopped while it wrote this line
            cut = data[data.rfind(b"\n") + 1 :]
            lines.pop()
        for n, (_, _, wrong) in enumerate(lines, 1):
            if wrong:
                raise SystemExit(f"{path}: line {n} {wrong}. Leave this record as it is and start with a new NAME.")
        if cut:
            os.truncate(self.path, len(data) - len(cut))
            self.add(now, "note", text="the last line was cut off and is removed: " + cut.decode("ascii", "replace"))

    def load(self):
        data = self.path.read_bytes()
        lines = read(data) if data else []
        self.entries, self.seal = [e for e, _, _ in lines if e], lines[-1][1] if lines else FIRST
        return data

    def add(self, now, kind, **fields):
        """Append after whatever stands in the file now: if another program wrote to it, that must not keep a release out."""
        end = b"\n" if self.load()[-1:] not in (b"", b"\n") else b""
        line = json.dumps({"time": round(now, 3), "kind": kind, **fields, "prev": self.seal}).encode()
        with open(self.path, "ab") as f:
            f.write(end + line + b"\n")
            f.flush()
            os.fsync(f.fileno())
        self.entries.append(json.loads(line))
        self.seal = seal(line)


def utc(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


WORDS = {
    "check": lambda e: f"{e['item']}: {e['state'].upper()}, {e['value']} ({e['limit']}) {e['note']}",
    "plan": lambda e: f"planned flight: climb {e['climb_m_s']} m/s, burst {e['burst_m']} m, landing {e['land_m_s']} m/s, "
                      f"ground {e['ground_m']} m",
    "t0": lambda e: f"planned release {utc(e['at'])}",
    "window": lambda e: f"radio station off on purpose from {e['start_s'] / 60:.1f} to {e['end_s'] / 60:.1f} min after release, "
                        f"in the fall from {e['from_m']} to {e['to_m']} m",
    "poll": lambda e: f"{e['name']} poll: {e['state'].upper()}" + (f". Not go: {', '.join(e['open'])}" if e["open"] else ""),
    "hold": lambda e: f"HOLD: {e['reason']}",
    "release": lambda e: "RELEASE: the balloon was let go. T+ counts from here",
    "note": lambda e: f"note: {e['text']}",
}


def plain(text):
    """The text for a terminal. What is typed into a record may hold characters that clear the screen, move the cursor or turn the
    direction of writing, so every character that is not printed as a sign of its own is written as its number."""
    return "".join(c if c.isprintable() else repr(c)[1:-1] for c in text)


def check(path, given=""):
    """Print a record in plain words. Returns 0 if its chain holds and the given seal belongs to one of its lines, else 1."""
    lines = read(pathlib.Path(path).read_bytes())
    digits = re.sub(r"[\W_]", "", given).lower()
    whole = re.fullmatch(f"[0-9a-f]{{{DIGITS},64}}", digits)
    broken = sealed = 0
    print("Times are UTC.")
    for n, (entry, mark, wrong) in enumerate(lines, 1):
        if wrong and not broken:
            broken = n
            print(f"---- BROKEN: line {n} {wrong}")
        try:
            print(plain(f"{n:4} {utc(entry['time'])} {WORDS[entry['kind']](entry)}".rstrip()))
        except Exception:                       # a changed byte can do anything to a line
            print(f"{n:4} cannot be read")
        if whole and mark.startswith(digits):
            sealed = n
    print(f"CHAIN: broken at line {broken}." if broken else
          f"CHAIN: holds, {len(lines)} lines. Newest record seal: {show(lines[-1][1])}")
    if given:
        but = " But the chain is broken before it." if 0 < broken <= sealed else ""
        print(f"RECORD SEAL: its {len(digits)} digits match line {sealed}.{but}" if sealed else
              "RECORD SEAL: belongs to no line of this record." if whole else
              f"RECORD SEAL: that is no seal. One has {DIGITS} digits, 0-9 and a-f.")
    print(WHY)
    return int(bool(broken or given and not sealed))
