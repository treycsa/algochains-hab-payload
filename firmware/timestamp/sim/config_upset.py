"""What one flipped bit in the configuration of the flight FPGA does to its packets. On a computer only.

    python config_upset.py [--flips 8000] [--seed 1] [--save FILE]

Needs a C compiler, icestorm's chip description and the files that firmware/boards/icebreaker/build.sh leaves in build/.
It looks at every bit of the file. Most cannot reach the output. Of those that change the logic in front of it, a random
sample is simulated from power-on. What the chip description cannot tell is counted as not known, never as harmless."""
import argparse
import collections
import concurrent.futures
import json
import os
import pathlib
import random
import re
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "ground"))
from packets import NO_PPS, decode
from stats import ppm
from upset import disagrees

BUILD = HERE.parents[1] / "boards/icebreaker/build"
START = (1 << 37) - 12_000_000 - 10_000   # the counter carries through 37 bits in the second period
FLOATS, LOW, HIGH, PULSE = -1, 0, 1, 2    # signals of config_upset.c
CONST = "constant"


def chip_file():
    """icestorm's description of the iCE40UP5K, as build.sh finds it."""
    if os.environ.get("CHIPDB"):
        return pathlib.Path(os.environ["CHIPDB"])
    tool = shutil.which("icetime")
    share = pathlib.Path(tool).parent.parent / "share" if tool else None
    return next(iter(sorted(share.glob("*/chipdb-5k.txt")) + sorted(share.glob("*/chipdb/chipdb-5k.txt"))), None) if tool else None


def blocks(path):
    head, body = None, []
    with open(path) as file:
        for line in file:
            if line.startswith("."):
                if head:
                    yield head, body
                head, body = line.split(), []
            elif line.strip() and head and not line.startswith("#"):
                body.append(line.split())
    yield head, body


class Chip:
    def __init__(self, path):
        self.net, self.muxes, self.functions, self.pins, self.fabric_clocks = {}, [], {}, {}, []
        self.at = collections.defaultdict(list)       # (x, y, bit) -> its muxes
        for head, body in blocks(path):
            kind = head[0][1:]
            if kind == "net":
                for x, y, name in body:
                    self.net[int(x), int(y), name] = int(head[1])
            elif kind in ("buffer", "routing"):
                x, y, to = map(int, head[1:4])
                bits = [tuple(map(int, re.findall(r"\d+", b))) for b in head[4:]]
                table = {value: int(source) for value, source in body}
                on = [i for i in range(len(bits)) if all(value[i] == "1" for value in table)]
                for b in bits:
                    self.at[x, y, b].append(len(self.muxes))
                self.muxes.append((x, y, to, bits, table, on))
            elif kind.endswith("_tile_bits"):
                self.functions[kind[:-5]] = {tuple(map(int, re.findall(r"\d+", b))): f for f, *bits in body for b in bits}
                if kind == "logic_tile_bits":
                    self.lc = {int(f[3:]): [tuple(map(int, re.findall(r"\d+", b))) for b in bits] for f, *bits in body if f.startswith("LC_")}
            elif kind == "pins" and head[1] == "sg48":
                self.pins = {int(p): (int(x), int(y), int(z)) for p, x, y, z in body}
            elif kind == "gbufin":
                self.fabric_clocks = [tuple(map(int, b)) for b in body]


def read_asc(path):
    """{(x, y): (kind of tile, rows of 0 and 1)}"""
    return {(int(h[1]), int(h[2])): (h[0][1:], [r[0] for r in body]) for h, body in blocks(path) if h[0].endswith("_tile")}


class Design:
    """The flight file as logic cells and wires, with room for one flipped bit."""
    def __init__(self, chip, build=BUILD):
        self.chip, self.tiles = chip, read_asc(build / "flight.asc")
        self.flipped = None
        self.active = {}                              # mux -> its source
        self.into = collections.defaultdict(set)      # wire -> its active muxes
        for i, m in enumerate(chip.muxes):
            source = self.source(m)
            if isinstance(source, int):
                self.active[i] = source
                self.into[m[2]].add(i)
        self.owner = {}                               # wire -> what drives it
        for (x, y), (kind, _) in self.tiles.items():
            if kind == "logic_tile":
                for z in range(8):
                    for part, name in enumerate(("out", "lout", "cout")):
                        if (n := chip.net.get((x, y, f"lutff_{z}/{name}"))) is not None:
                            self.owner[n] = ("cell", (x, y, z), part)
        pins = {n: int(p) for n, p in (line.split()[-2:] for line in (build / "pins.pcf").read_text().splitlines() if line.startswith("set_io"))}
        x, y, z = chip.pins[pins["PPS"]]
        self.owner[chip.net[x, y, f"io_{z}/D_IN_0"]] = ("pulse",)
        x, y, z = chip.pins[pins["CLK"]]
        self.owner[chip.net[x, y, f"io_{z}/D_IN_0"]] = ("clock",)
        x, y, z = chip.pins[pins["DATA"]]
        self.data = chip.net[x, y, f"io_{z}/D_OUT_0"]
        for x, y, g in chip.fabric_clocks:            # a wire that enters one of the eight chip-wide nets
            self.owner[chip.net[x, y, f"glb_netwk_{g}"]] = ("same", chip.net[x, y, "fabout"])
        self.counters = self.names(build)
        self.used, self.wires, self.touched = self.cone()
        self.globals = {name for (_, _, name), n in chip.net.items() if name.startswith("glb_netwk_") and n in self.wires}

    def bit(self, x, y, b):
        value = self.tiles[x, y][1][b[0]][b[1]]
        return "10"[int(value)] if self.flipped == (x, y, b) else value

    def source(self, m):
        """The wire that a mux lets through, None if it is off, or "?" if the chip description has no such setting."""
        x, y, _, bits, table, on = m
        value = "".join(self.bit(x, y, b) for b in bits)
        if value in table:
            return table[value]
        return None if "1" not in value or any(value[i] == "0" for i in on) else "?"

    def names(self, build):
        """The cells that hold the bits of the counter and of the time without a pulse, from the names that the tools wrote down."""
        nets = next(m for name, m in json.loads((build / "top.json").read_text())["modules"].items() if name.startswith("top_"))["netnames"]
        wanted = {b: (name, i) for name in ("core.ticks", "core.quiet") for i, b in enumerate(nets[name]["bits"])}
        found = {}
        for line in (build / "top1.asc").read_text().splitlines():
            if line.startswith(".sym"):
                _, wire, name = line.split()
                m = re.fullmatch(r"(.*)\[(\d+)\]", name)
                full, index = (m[1], int(m[2])) if m and name not in nets else (name, 0)
                if full in nets and index < len(nets[full]["bits"]) and (key := wanted.get(nets[full]["bits"][index])):
                    driver = self.driver(int(wire))
                    if driver[0] == "cell" and driver[2] == 0:
                        found[key] = driver[1]
        return [found["core.ticks", i] for i in range(48)] + [found["core.quiet", i] for i in range(32)]

    def driver(self, wire, path=None):
        """What drives a wire: a cell, the clock, the pulse, or nothing. "clash" if two things do."""
        todo, seen, found = [wire], {wire}, []
        while todo:
            n = todo.pop()
            if path is not None:
                path.add(n)
            if n in self.owner:
                own = self.owner[n]
                if own[0] == "same":
                    ends = [own[1]]
                else:
                    found.append(own)
                    ends = []
            else:
                ends = []
            ends += [self.active[i] for i in self.into.get(n, ())]
            if len(self.into.get(n, ())) > 1:
                return ("clash",)
            for e in ends:
                if e not in seen:
                    seen.add(e)
                    todo.append(e)
        return found[0] if len(found) == 1 else ("nothing",) if not found else ("clash",)

    def lc(self, x, y, z):
        """The 20 bits of a logic cell as (table, carry, register, set, asynchronous)."""
        b = [self.bit(x, y, k) for k in self.chip.lc[z]]
        order = [4, 14, 15, 5, 6, 16, 17, 7, 3, 13, 12, 2, 1, 11, 10, 0]   # as in icebox.py
        return sum(int(b[i]) << n for n, i in enumerate(order)), *(int(b[i]) for i in (8, 9, 18, 19))

    def pins_of(self, x, y, z):
        name = lambda n: self.chip.net.get((x, y, n))
        return [name(f"lutff_{z}/in_{i}") for i in range(4)] + [name("lutff_global/cen"), name("lutff_global/s_r"), name("lutff_global/clk")]

    def cone(self):
        """Every cell and every wire that can reach the output, and the muxes on the way."""
        cells, wires, todo = set(), set(), [self.data]
        while todo:
            wire = todo.pop()
            d = self.driver(wire, wires)
            assert d[0] != "clash", wire
            if d[0] == "cell" and d[1] not in cells:
                x, y, z = d[1]
                cells.add(d[1])
                todo += self.pins_of(x, y, z)
                if z:
                    todo.append(self.chip.net[x, y, f"lutff_{z - 1}/cout"])
                else:
                    todo.append(self.chip.net[x, y, "carry_in_mux"])
        return cells, wires, {self.chip.muxes[i][2] for i in self.active if self.chip.muxes[i][2] in wires}

    # ==== What a bit is for
    def group(self, x, y, b):
        """"none": cannot reach the output. "logic": changes the logic in front of it. Everything else is not known, with the reason."""
        c, kind, out = self.chip, self.tiles[x, y][0], set()
        function = c.functions[kind].get(b)
        for i in c.at.get((x, y, b), ()):
            m = c.muxes[i]
            before = self.active.get(i)
            self.flipped = (x, y, b)
            after = self.source(m)
            self.flipped = None
            if after == before:
                out.add("none")
            elif m[2] not in self.wires:
                out.add("none")
            elif after == "?":
                out.add("a setting without a description")
            else:
                out.add("logic" if before is not None or self.driver(m[2]) == ("nothing",) else "two outputs on one wire")
        if function:
            if function.startswith("ColBufCtrl"):
                out.add("clock buffers" if function.split(".")[1] in self.globals else "none")
            elif kind == "logic_tile":
                if function.startswith("LC_"):
                    out.add("logic" if (x, y, int(function[3:])) in self.used else "none")
                elif function == "NegClk":
                    out.add("clock buffers" if any((x, y, z) in self.used for z in range(8)) else "none")
                else:
                    out.add("logic" if (x, y, 0) in self.used else "none")
            elif kind == "io_tile":
                out.add("pin and PLL settings")
            else:
                out.add("none")                       # memory and multiplier blocks: nothing in front of the output uses them
        if not out:
            return "no description of this bit"
        for worst in ("two outputs on one wire", "a setting without a description", "clock buffers", "pin and PLL settings", "logic"):
            if worst in out:
                return worst
        return "none"

    # ==== One flipped bit in the logic
    def netlist(self, flip=None):
        """The text for config_upset.c, or the reason why it cannot be written. Second value: whether a wire that matters has no driver."""
        changed = []
        if flip:
            self.flipped = flip
            for i in self.chip.at.get(flip, ()):
                before, after, m = self.active.get(i), self.source(self.chip.muxes[i]), self.chip.muxes[i]
                changed.append((i, before))
                self.active.pop(i, None)
                self.into[m[2]].discard(i)
                if isinstance(after, int):
                    self.active[i] = after
                    self.into[m[2]].add(i)
        try:
            return self._netlist()
        finally:
            self.flipped = None
            for i, before in changed:
                m = self.chip.muxes[i]
                self.active.pop(i, None)
                self.into[m[2]].discard(i)
                if before is not None:
                    self.active[i] = before
                    self.into[m[2]].add(i)

    def _netlist(self):
        number, lines, floating, memo = {}, [], False, {}
        for c in self.counters:
            number.setdefault(c, len(number))
        order = list(number)

        def signal(wire):
            nonlocal floating
            if wire not in memo:
                memo[wire] = self.driver(wire)
            d = memo[wire]
            if d[0] == "clash":
                raise ValueError("two outputs on one wire")
            if d[0] == "clock":
                raise ValueError("the clock used as data")
            if d[0] == "nothing":
                floating = True
                return FLOATS
            if d[0] == "pulse":
                return PULSE
            if d[1] not in number:
                number[d[1]] = len(number)
                order.append(d[1])
            return 3 + 3 * number[d[1]] + d[2]

        data = signal(self.data)
        for x, y, z in order:                         # grows while it runs
            table, carry, register, set_, asynchronous = self.lc(x, y, z)
            *inputs, cen, sr, clk = self.pins_of(x, y, z)

            def pin(w, idle):
                """A pin that the design leaves open has a fixed value. One that the flip opened does not."""
                return signal(w) if self.into.get(w) or w in self.touched else idle

            if register:
                d = self.driver(clk)
                if d[0] not in ("clock", "nothing"):
                    raise ValueError("another clock")
                runs = int(d[0] == "clock")
            else:
                runs = 0
            if z:
                below = self.lc(x, y, z - 1)[1]
                cin = signal(self.chip.net[x, y, f"lutff_{z - 1}/cout"]) if below else LOW
            else:
                mux = self.chip.net[x, y, "carry_in_mux"]
                carry_set = next(b for b, f in self.chip.functions["logic_tile"].items() if f == "CarryInSet")
                cin = signal(mux) if self.into.get(mux) else int(self.bit(x, y, carry_set))
            lines.append(" ".join(map(str, (table, *(pin(w, LOW) for w in inputs), carry, register, set_, asynchronous,
                                            pin(cen, HIGH) if register else HIGH, pin(sr, LOW) if register else LOW, runs, cin))))
        head = f"{len(lines)} {data} FLOATS {START}\n" + " ".join(str(number[c]) for c in self.counters)
        return head + "\n" + "\n".join(lines) + "\n", floating


# ==== What comes out
def compile_simulator(folder):
    program = pathlib.Path(folder) / "config_upset"
    subprocess.run(["cc", "-O2", "-o", str(program), str(HERE / "config_upset.c")], check=True)
    return program


def simulate(program, text, floats):
    p = subprocess.run([str(program)], input=text.replace("FLOATS", str(floats)), capture_output=True, text=True, check=True)
    return None if "SWINGS" in p.stdout else decode(bytes.fromhex(p.stdout.strip()))[0]


KINDS = "the same packets", "no packets at all: the logger cuts its power", "fewer packets, no wrong number", "wrong numbers, never a wrong clock reading", \
        "wrong clock readings that check 1 finds", "wrong clock readings that check 1 misses"


def judge(good, got):
    if got == good:
        return KINDS[0]
    if not got:
        return KINDS[1]
    if all(r in good for r in got):
        return KINDS[2]
    true = {ppm(r) for r in good} - {None}
    if not any(ppm(r) is not None and ppm(r) not in true for r in got if r not in good):
        return KINDS[3]
    return KINDS[4] if disagrees(got) else KINDS[5]


def outcome(design, program, good, flip):
    try:
        text, floating = design.netlist(flip)
    except ValueError as e:
        return f"not known: {e}"
    return finish(program, good, text, floating)


def finish(program, good, text, floating):
    """A wire that nothing drives is tried as 0 and as 1. If that makes a difference, the result is not known."""
    results = {(lambda got: "swings" if got is None else judge(good, got))(simulate(program, text, f)) for f in ((0, 1) if floating else (0,))}
    if "swings" in results:
        return "not known: the logic never settles"
    return results.pop() if len(results) == 1 else "not known: depends on a wire that nothing drives"


def range95(k, n):
    """Wilson's range for a share."""
    if not n:
        return 0, 1
    p, z = k / n, 1.96
    mid, half, d = p + z * z / 2 / n, z * ((p * (1 - p) + z * z / 4 / n) / n) ** 0.5, 1 + z * z / n
    return (mid - half) / d, (mid + half) / d


def every_bit(design):
    """{group: [bits]}"""
    out = collections.defaultdict(list)
    for (x, y), (kind, rows) in design.tiles.items():
        for r, row in enumerate(rows):
            for c in range(len(row)):
                out[design.group(x, y, (r, c))].append((x, y, (r, c)))
    return out


def study(design, program, flips):
    """[(bit, result)]"""
    text, floating = design.netlist()
    assert not floating
    good, out = simulate(program, text, 0), []
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
        for flip in flips:
            try:
                out.append((flip, pool.submit(finish, program, good, *design.netlist(flip))))
            except ValueError as e:
                out.append((flip, f"not known: {e}"))
        return [(flip, result if isinstance(result, str) else result.result()) for flip, result in out]


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--flips", type=int, default=8000)
    a.add_argument("--seed", type=int, default=1)
    a.add_argument("--save", help="write each flip and its result to this file")
    a = a.parse_args()
    design = Design(Chip(chip_file()))
    groups = every_bit(design)
    total = sum(map(len, groups.values()))
    print(f"{total} bits in the tiles of the file, {len(design.used)} logic cells in front of the output")
    for name, bits in sorted(groups.items(), key=lambda g: -len(g[1])):
        print(f"  {len(bits):7} {100 * len(bits) / total:6.2f}%  {name}")
    logic = sorted(groups["logic"])
    flips = random.Random(a.seed).sample(logic, min(a.flips, len(logic)))
    with tempfile.TemporaryDirectory() as t:
        results = study(design, compile_simulator(t), flips)
    if a.save:
        pathlib.Path(a.save).write_text("".join(f"{x} {y} {row} {column} {result}\n" for (x, y, (row, column)), result in results))
    count = collections.Counter(result for _, result in results)
    print(f"{len(flips)} random flips of the {len(logic)} that change the logic:")
    print("     flips  share of these (95% range)   share of all bits")
    for name, k in sorted(count.items(), key=lambda c: -c[1]):
        low, high = range95(k, len(flips))
        print(f"  {k:7} {100 * k / len(flips):6.1f}% ({100 * low:.1f} to {100 * high:.1f}) {100 * k / len(flips) * len(logic) / total:12.3f}%  {name}")


if __name__ == "__main__":
    main()
