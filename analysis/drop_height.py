"""Height of a drop that hits as fast as a landing. Standard library only.

A body falling from rest with no drag reaches speed v after height v² / (2g).
Drag is left out: over about 1 m the box is far below its 21 m/s fall without a
parachute, so drag is a few percent of its weight [assumed]. Reproduce with
`python analysis/drop_height.py`. Put the table into docs/BENCH_TESTS.md with
`--write`.
"""
import math
import pathlib
import sys

import flight_budget as f
import requirements as r

HERE = pathlib.Path(__file__).resolve().parent
DOC = HERE.parent / "docs" / "BENCH_TESTS.md"
START, END = "<!-- table: python analysis/drop_height.py --write -->", "<!-- end of table -->"
DUMMY_M = 3.0  # the dummy drop already in the plan
# Foam posts, strips, feet, rod ply, fuse, converter plate, sling corners, shorter walls.
# FLIGHT_BUDGET.md section 2, "Changes that no table above holds yet".
UNTABLED_KG = 0.060


def height(speed):
    """Drop height (m) from rest that hits at this speed (m/s). No drag [assumed]."""
    return speed ** 2 / (2 * f.G)


def speed_from(metres):
    """Hit speed (m/s) after a drop of this height from rest. No drag [assumed]."""
    return math.sqrt(2 * f.G * metres)


def flight1_speed():
    """Flight 1 on a 35 C day at 1,500 m after the untabled +60 g. FLIGHT_BUDGET.md section 2."""
    kg = r.load(r.BAY_LIMIT_KG)
    warm = r.expected(r.LAND_AT, r.BAY_LIMIT_KG) * r.thinner(35)
    return warm * math.sqrt((kg + UNTABLED_KG) / kg)


def cases():
    """Landing speeds named in FLIGHT_BUDGET.md, and the 5 m/s limit. Each speed is rounded as that document writes it."""
    full = list(f.design_cases())[-1]
    return [
        ("Design, full bays, sea level", round(full["sea"], 1), 1),
        ("Design, full bays, 1,500 m", round(full["high"], 1), 1),
        ("Flight 1, 35 °C at 1,500 m", round(flight1_speed(), 2), 2),
        ("5 m/s limit", f.LAND_LIMIT, 1),
    ]


def proposed():
    """Drop height for the real electronics in T4: the 5 m/s limit, rounded up. The landing on paper is softer, but it is an estimate."""
    return math.ceil(height(f.LAND_LIMIT) * 10) / 10


def table():
    out = ["| Case | Landing speed | Drop from rest |", "|---|---|---:|"]
    for name, speed, places in cases():
        out.append(f"| {name} | {speed:.{places}f} m/s | {height(speed):.2f} m |")
    return "\n".join(out)


def report():
    print(f"g = {f.G} m/s². Dummy from {DUMMY_M:.0f} m hits at {speed_from(DUMMY_M):.1f} m/s.")
    print(f"Proposed T4 height for the real set: {proposed():.1f} m.")
    print(table())


def write(path=None):
    """Put the table between the markers in the bench sheet. path is for tests."""
    doc = pathlib.Path(path) if path is not None else DOC
    try:
        text = doc.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"{doc.name}: not UTF-8") from error
    except OSError as error:
        raise ValueError(f"{doc.name}: {error.strerror}") from error
    if text.count(START) != 1 or text.count(END) != 1:
        raise ValueError(f"{doc.name}: need one start marker and one end marker")
    before, rest = text.split(START, 1)
    if END not in rest:
        raise ValueError(f"{doc.name}: end marker is before the start marker")
    after = rest.split(END, 1)[1]
    with open(doc, "w", encoding="utf-8", newline="\n") as file:
        file.write(f"{before}{START}\n\n{table()}\n\n{END}{after}")


if __name__ == "__main__":
    try:
        write() if "--write" in sys.argv else report()
    except ValueError as error:
        sys.exit(str(error))
