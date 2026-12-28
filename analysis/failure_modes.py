"""The failure modes table, and the figures quoted in it. Standard library only.

python failure_modes.py          print the figures
python failure_modes.py --write  put the table from failure_modes.csv into docs/FAILURE_MODES.md
"""
import csv
import math
import pathlib
import sys

import flight_budget as f
import heat_model as h

HERE = pathlib.Path(__file__).resolve().parent
DOC = HERE.parent / "docs" / "FAILURE_MODES.md"
START, END = "<!-- table: python analysis/failure_modes.py --write -->", "<!-- end of table -->"
STATES = ("none", "software gap", "paper", "compiled", "software")  # least to most evidence
HEATER_W, USABLE_WH = 6.0, 23.1  # POWER_HEATING_BUDGET.md sections 2 and 5 [estimated]
STUCK_W = 8.0  # two pads at about 5 to 6 V, section 11 [estimated]
HEATER_USABLE_WH = 11.5  # four cells at the 55% guess, section 11 [estimated]
WIND_MPH = 10  # MISSION_PLAN.md section 4.3 [estimated]
CUTDOWNS_KG, REFLECTOR_KG = 0.115, 0.170  # heavier cut-downs and the reflector, CUTDOWN_PART101_STUDY.md [estimated]
BOX_M2, BOX_DRAG = 0.30 * 0.30, 1.05  # box falling flat, cube drag coefficient [typical]


def rows():
    with open(HERE / "failure_modes.csv", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def table():
    out = []
    for severity, title in ((4, "4: could hurt someone"), (3, "3: lose the payload or all contact"),
                            (2, "2: lose a main result"), (1, "1: minor")):
        out += [f"### Severity {title}", "", "| # | What fails | What happens | How we would see it | Guard today | Evidence | Next step |",
                "|---|---|---|---|---|---|---|"]
        group = [r for r in rows() if int(r["severity"]) == severity]
        for r in sorted(group, key=lambda r: STATES.index(r["state"])):
            out.append(f"| {r['id']} | **{r['area']}:** {r['failure']} | {r['effect']} | {r['seen_by']} | {r['guard']} "
                       f"| {r['state']} | {r['next'] or '-'} |")
        out.append("")
    out += ["### Cases for the software rehearsal", "", "| # | Put this into the simulated flight |", "|---|---|"]
    out += [f"| {r['id']} | {r['rehearse']} |" for r in rows() if r["rehearse"]]
    return "\n".join(out)


def load():
    return list(f.design_cases())[-1]["load"] + CUTDOWNS_KG + REFLECTOR_KG


def no_parachute(kg, ground=0.0):
    return math.sqrt(2 * kg * f.G / (f.air(ground) * BOX_DRAG * BOX_M2))


def fill(short_kg):
    """Climb rate (m/s), burst height (m) and minutes to burst with this much lift missing."""
    gross = f.lift_for(f.DESIGN_BALLOON, 1.5, load(), f.CLIMB) - short_kg
    speed, burst = f.climb(f.DESIGN_BALLOON, 1.5, load(), gross)
    return speed, burst, burst / speed / 60


def cold_minutes(case):
    """Minutes after launch when unheated cells in the inner box pass -40 C, and minutes spent below it."""
    below = [t[0] for t in h.run(case, nested="core")["trace"] if t[3] < -40]
    return below[0] - h.GROUND_MIN, len(below) / 2


def heater_stuck_hours():
    """Hours until the heater's own four cells are empty, stuck on from switch-on."""
    return HEATER_USABLE_WH / STUCK_W


def drag_on_ground(mph=WIND_MPH):
    """Pull (N) of an open 6 ft canopy in this wind at sea level."""
    speed = mph * 0.44704
    return f.air(0) * speed ** 2 / 2 * f.drag_area(f.DESIGN_CHUTE)


def heater_stuck_minutes(case):
    """Minutes after launch when inner-box cells pass -40 C after a stuck heater empties, and minutes spent below it."""
    r = h.run(case, nested="core", force_heater=True, heater_max=STUCK_W, heater_wh=HEATER_USABLE_WH)
    below = [t[0] for t in r["trace"] if t[3] < -40]
    return below[0] - h.GROUND_MIN, len(below) / 2, r


def warmers(watts, **options):
    """Hottest and coldest cells (C) in the inner box, cold case, warmers fading with oxygen."""
    cells = [t[3] for t in h.run("cold", nested="core", warmer_w=watts, **options)["trace"]]
    return max(cells), min(cells)


def report():
    print(f"No parachute: {no_parachute(load()):.0f} m/s. Latex kept: {f.landing(6, load() + f.REMNANT_KG, f.GROUND):.1f} m/s")
    for short in (0.0, 0.6, 1.0):
        print("Lift short by {:.1f} kg: {:.1f} m/s, burst {:.0f} m, {:.0f} min".format(short, *fill(short)))
    for case in h.CASES:
        print("Heater off, {}: passes -40 C {:.0f} min after launch, below it for {:.0f} min".format(case, *cold_minutes(case)))
    print(f"Heater stuck on: usable energy gone in {heater_stuck_hours():.1f} h")
    for hold in (-20, -30, -40):
        print(f"Hold {hold} C: heater {h.run('cold', nested='core', hold=hold, heater_max=HEATER_W)['wh']:.1f} / "
              f"{h.run('middle', nested='core', hold=hold, heater_max=HEATER_W)['wh']:.1f} Wh")
    for each in (1, 2, 3, 5):
        print("4 warmers at {} W each: cells hottest {:.0f} C, coldest {:.0f} C".format(each, *warmers(4 * each)))


def write():
    text = DOC.read_text(encoding="utf-8")
    before, rest = text.split(START)
    DOC.write_text(f"{before}{START}\n\n{table()}\n\n{END}{rest.split(END)[1]}", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    write() if "--write" in sys.argv else report()
