"""Pull on the cords between the balloon and the box. Standard library only. Paper estimate: nothing has been built or pulled.

python train_loads.py          print the table
python train_loads.py --write  put it into docs/DESIGN_BLUEPRINTS.md

The parachute hangs open below the balloon, so after a normal burst it fills as the fall begins. The hard case is one that was tangled
and comes free when the box already falls fast. T. W. Knacke's design manual (NWC TP 6575, 1991) says how long a flat round canopy takes
to fill and by how much its pull overshoots. Meanwhile the box slows down. Coming out of thin air it is faster than the steady speed of the
height that it passes, so the fall is worked out from the burst on.
"""
import math
import pathlib
import sys

import failure_modes as m
import flight_budget as f

DOC = pathlib.Path(__file__).resolve().parent.parent / "docs" / "DESIGN_BLUEPRINTS.md"
START, END = "<!-- table: python analysis/train_loads.py --write -->", "<!-- end of table -->"
POUND = f.LB * f.G                  # N
OVERSHOOT = 1.8                     # greatest pull over the steady drag at the same speed [typical]
NORMAL, AIRTIGHT = 4.0, 2.5         # filling constant by the canopy's cloth, for feet and feet per second [typical]
GUST = 10 * 0.44704                 # m/s, the strongest that MISSION_PLAN.md section 4.3 allows
BALL = 0.47                         # drag coefficient of a round balloon in the wind [typical]
FLAT, SIDE = m.BOX_M2, 0.30 * 0.25  # m2, the box as it falls flat, and on its smallest side
PLANNED, HIGH = 32000, 36000        # m, heights of the burst
DESIGN_LB = 350                     # what everything from the parachute down to the box has to hold. Ours
CORNER_MM = math.hypot(150, 150)    # from the middle of the lid to a corner, where the legs are taken to be fixed


def filling(kg, density, speed, seconds, area, box=0.0, weight=f.G, steps=2000):
    """Greatest drag (N) while a canopy fills: its drag area (m2) grows with the square of the time, and the load slows down."""
    best = 0.0
    for i in range(1, steps + 1):
        press, now = density * speed ** 2 / 2, area * (i / steps) ** 2
        best = max(best, press * now)
        speed += (weight - press * (now + box) / kg) * seconds / steps
    return best


def openings(cloth=NORMAL, box=FLAT, burst=PLANNED, step=0.02):
    """{height in m: greatest pull in N} every 500 m, if a canopy that was shut comes free there."""
    kg, height, speed, out = m.load(), burst, 0.0, {}
    while height > 500:
        speed += (f.G - f.air(height) * speed ** 2 / 2 * m.BOX_DRAG * box / kg) * step
        mark, height = height // 500 * 500, height - speed * step
        if height < mark:
            seconds = cloth * f.DESIGN_CHUTE / (speed / f.FT) ** 0.85
            out[mark] = OVERSHOOT * filling(kg, f.air(mark), speed, seconds, f.drag_area(f.DESIGN_CHUTE), m.BOX_DRAG * box)
    return out


def after_burst(height=32000, step=0.002):
    """Greatest pull (N) of a canopy that hangs open when the balloon bursts. It fills while the fall begins."""
    kg, density, speed, full, best = m.load(), f.air(height), 0.0, 0.0, 0.0
    for _ in range(int(60 / step)):
        full = min(1.0, full + step * (speed / f.FT) ** 0.85 / (NORMAL * f.DESIGN_CHUTE))
        drag = density * speed ** 2 / 2 * f.drag_area(f.DESIGN_CHUTE) * full ** 2
        best, speed = max(best, OVERSHOOT * drag), speed + (f.G - drag / kg) * step
    return best


def tied_down(wind=GUST):
    """Pull (N) of the filled balloon when the train holds it down in the wind."""
    lift = f.lift_for(f.DESIGN_BALLOON, 1.5, m.load(), f.CLIMB)
    disc = math.pi / 4 * (6 * f.moles(lift) * f.M_AIR / f.air(0) / math.pi) ** (2 / 3)
    return math.hypot((lift - 1.5) * f.G, BALL * f.air(0) * wind ** 2 / 2 * disc)


def leg(above_mm):
    """Share of the pull in one leg of the bridle, if the legs meet this far above the lid. Legs that differ a little in length do not
    share it evenly: two opposite ones can carry everything."""
    return math.hypot(above_mm, CORNER_MM) / above_mm / 2


def table():
    pounds = lambda *newtons: " to ".join(f"{n / POUND:.0f}" for n in newtons)
    least, most = openings(), openings(AIRTIGHT, SIDE)
    out = ["| Case | Pull, lb |", "|---|---:|"]
    out += [f"| {case} | {pull} |" for case, pull in (
        ("Climb: the weight below the link", pounds(m.load() * f.G)),
        ("Before the release: the filled balloon in a gust of 10 mph", pounds(tied_down())),
        ("Normal burst: the parachute hangs open", "at most " + pounds(after_burst())),
        ("Tangled parachute opens late, 1,500 m up", pounds(least[1500], most[1500])),
        ("The same, 10 km up", pounds(least[10000], most[10000])),
        ("The same, 20 km up", pounds(least[20000], most[20000])),
        ("The same at the worst height, 26 to 27 km up", pounds(max(least.values()), max(most.values()))),
        ("The same after a burst at 36 km, 28 to 29 km up",
         pounds(*(max(openings(*case, HIGH).values()) for case in ((NORMAL, FLAT), (AIRTIGHT, SIDE))))))]
    return "\n".join(out)


if __name__ == "__main__":
    if "--write" in sys.argv:
        before, rest = DOC.read_text(encoding="utf-8").split(START)
        DOC.write_text(f"{before}{START}\n\n{table()}\n\n{END}{rest.split(END)[1]}", encoding="utf-8", newline="\n")
    else:
        print(table())
        print(f"Bridle legs that meet 150 / 600 mm above the lid: {leg(150):.2f} / {leg(600):.2f} of the pull in one, "
              f"{leg(150) * DESIGN_LB:.0f} / {leg(600) * DESIGN_LB:.0f} lb")
