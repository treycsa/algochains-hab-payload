"""Fly the logger's flight program through random flights with two faults at once, on any spare computer, for hours.

    python fault_mix.py --out FOLDER [--hours 12] [--workers 2] [--first 0] [--many N] [--library FOLDER]
    python fault_mix.py --seed N                  one flight again, with all that it lost
    python fault_mix.py --read FOLDER [FOLDER]    what was found so far, on one computer or several

firmware/supervisor/sim/fly.py flies each fault alone, at one moment. Here two of them come together, each at a random moment. Every
seed is three flights: fault A alone, fault B alone, and both. A row is worth reading if the pair
  - ends the program, or trips the compiler's check for undefined behaviour ("died"),
  - sends a beacon with a field that was not true in the last AGE seconds, and neither fault alone causes that ("false"),
  - loses more than A and B lose together, and SPARE seconds more ("more").
A row is a lead and no verdict: a pair can lose more than its parts for a good reason, such as a restart in the middle of a wait.
Simulation only. What fly.py cannot show, this cannot show either.

It writes one line for each seed into FOLDER/rows-FIRST.jsonl and goes on where it stopped. A file named STOP in FOLDER ends it. It
runs at the lowest priority. --library names a folder with flight0 and flight1, the program compiled elsewhere, for a computer
without a compiler. Compare a few seeds with another computer before you believe one. Needs the standard library only.
"""
import argparse
import collections
import functools
import json
import multiprocessing
import os
import pathlib
import random
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "firmware" / "supervisor" / "sim"))
SPARE = 90                                                                   # s: a cut of the wires and the wait for a position after it
AGE = 35                                                                     # s: the program keeps a field for 30 s, and a try to start a missing card holds a beacon up for 4 s
COUNTS = "restarts", "false"                                                 # these are numbers and no seconds


def plan(seed):
    """(satellite, ((fault, moment), (fault, moment))). Only the seed decides, so any computer can fly it again."""
    import fly
    r = random.Random(seed)
    names = sorted(set(fly.FAULTS) - {"none"})
    return r.random() < 0.3, tuple((name, round(r.uniform(120, fly.END - 1500), 1)) for name in r.sample(names, 2))


def flown(satellite, faults):
    """{what: how much was lost} in one flight with these faults."""
    import fly
    f, usual = fly.Flight(satellite), fly.MID
    try:
        for name, moment in faults:
            fly.MID = moment                                                 # most faults begin at MID. The others keep their own moment
            fly.FAULTS[name][1](f)
    finally:
        fly.MID = usual
    f.run()
    return {**f.lost, "wrong": sorted({name for _, name in f.false(AGE)}), "unfed": round(f.world.longest / 1000)}


def judge(a, b, both):
    """{what: (alone, alone, together)} for what the two do together and neither explains."""
    out = {k: (a[k], b[k], both[k]) for k in both if k not in (*COUNTS, "wrong", "unfed") and both[k] > a[k] + b[k] + SPARE}
    if both["restarts"] > a["restarts"] + b["restarts"] + 1:
        out["restarts"] = a["restarts"], b["restarts"], both["restarts"]
    if set(both["wrong"]) - set(a["wrong"]) - set(b["wrong"]):
        out["false"] = a["wrong"], b["wrong"], both["wrong"]
    return out


def trial(seed):
    satellite, faults = plan(seed)
    a, b, both = flown(satellite, faults[:1]), flown(satellite, faults[1:]), flown(satellite, faults)
    return {"seed": seed, "satellite": satellite, "faults": faults, "together": both, "more": judge(a, b, both)}


def ready(library):
    """Load the simulator, with the program from that folder if there is one."""
    import fly
    if library:
        ending = ".dll" if os.name == "nt" else ".so"
        fly.program = functools.lru_cache(lambda satellite, *_: pathlib.Path(library).resolve() / f"flight{satellite:d}{ending}")


def gentle():
    if os.name == "nt":
        import ctypes
        kernel = ctypes.WinDLL("kernel32")
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetPriorityClass(ctypes.c_void_p(kernel.GetCurrentProcess()), 0x40)               # idle: only when nobody else wants the processor
    else:
        os.nice(19)


def work(library, todo, done):
    """One worker. It says which seed it begins, so that a seed that kills it is known."""
    gentle()
    ready(library)
    for seed in iter(todo.recv, None):
        done.send(trial(seed))


class Worker:
    def __init__(self, library):
        self.library, self.seed = library, None
        self.start()

    def start(self):
        theirs, self.todo = multiprocessing.Pipe(False)
        self.done, answer = multiprocessing.Pipe(False)
        self.process = multiprocessing.Process(target=work, args=(self.library, theirs, answer), daemon=True)
        self.process.start()
        theirs.close(), answer.close()

    def give(self, seed):
        self.seed, self.since = seed, time.monotonic()
        self.todo.send(seed)

    def take(self):
        """The row of its seed, or None while it flies. A worker that died is started again."""
        try:
            if self.done.poll():
                row, self.seed = self.done.recv(), None
                return row
        except EOFError:
            pass
        if self.process.is_alive() and time.monotonic() - self.since < 1800:
            return None
        why = "no end after 30 minutes" if self.process.is_alive() else f"exit {self.process.exitcode}"
        self.process.kill()
        self.process.join()
        row, self.seed = {"seed": self.seed, "died": why}, None
        self.start()
        return row


def campaign(out, hours, workers, first, many, library):
    out.mkdir(parents=True, exist_ok=True)
    path, stop = out / f"rows-{first}.jsonl", out / "STOP"
    known = {row["seed"] for row in rows([out])}
    seeds = (s for s in range(first, first + many) if s not in known)
    end, crew = time.monotonic() + hours * 3600, [Worker(library) for _ in range(workers)]
    deaths = 0
    with open(path, "a", encoding="utf-8", newline="\n") as file:
        while True:
            over = stop.exists() or time.monotonic() > end or deaths >= 20
            for w in crew:
                if w.seed is not None and (row := w.take()):
                    deaths = deaths + 1 if "died" in row else 0              # 20 in a row: it is this computer and not the flights
                    file.write(json.dumps(row) + "\n")
                    file.flush()
                if w.seed is None and not over and (seed := next(seeds, None)) is not None:
                    w.give(seed)
            if all(w.seed is None for w in crew):
                break
            time.sleep(0.2)
    for w in crew:
        w.process.kill()
    return "STOP" if stop.exists() else "too many deaths" if deaths >= 20 else "done"


def rows(folders):
    """The rows of these folders. A line that was cut short by a power cut is left out, so its seed is flown again."""
    for folder in folders:
        for path in sorted(pathlib.Path(folder).glob("rows-*.jsonl")):
            for line in path.read_bytes().splitlines():
                try:
                    row = json.loads(line.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    continue
                if isinstance(row, dict) and "seed" in row:
                    yield row


def report(folders):
    all_, seen = list(rows(folders)), collections.defaultdict(list)
    for row in all_:
        if "died" in row:
            seen["died"].append(row)
        more = row.get("more")
        if isinstance(more, dict):
            for what in more:
                seen[what].append(row)
    unfed = (r["together"]["unfed"] for r in all_
             if isinstance(r.get("together"), dict) and isinstance(r["together"].get("unfed"), (int, float)))
    print(f"{len(all_)} seeds, {3 * len(all_)} flights. With a lead: {sum('died' in r or (isinstance(r.get('more'), dict) and bool(r['more'])) for r in all_)}")
    print(f"Longest time without feeding the watchdog: {max(unfed, default=0)} ms. It restarts the chip after 8000")
    for what, some in sorted(seen.items(), key=lambda x: -len(x[1])):
        faults = collections.Counter(
            item[0] for r in some for item in (r.get("faults") or ())
            if isinstance(item, (list, tuple)) and item
        )
        print(f"{what}: {len(some)} seeds, such as {[r['seed'] for r in some[:6]]}. Most often with {', '.join(f'{n} ({k})' for n, k in faults.most_common(4))}")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--out", type=pathlib.Path)
    a.add_argument("--hours", type=float, default=12)
    a.add_argument("--workers", type=int, default=2)
    a.add_argument("--first", type=int, default=0)
    a.add_argument("--many", type=int, default=10**6)
    a.add_argument("--library")
    a.add_argument("--seed", type=int)
    a.add_argument("--read", nargs="+")
    a = a.parse_args()
    if a.read:
        return report(a.read)
    if a.seed is not None:
        ready(a.library)
        return print(json.dumps(trial(a.seed), indent=1))
    if not a.out:
        sys.exit("--out FOLDER is missing")
    print(campaign(a.out, a.hours, a.workers, a.first, a.many, a.library), flush=True)
    report([a.out])


if __name__ == "__main__":
    main()
