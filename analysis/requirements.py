"""Every mission requirement matched to the test that shows it, and the figures quoted there. Standard library only.

python requirements.py          print the figures
python requirements.py --write  put the table from requirements.csv into docs/REQUIREMENTS_TRACE.md
"""
import csv
import math
import pathlib
import sys

import failure_modes
import flight_budget as f

HERE = pathlib.Path(__file__).resolve().parent
DOC = HERE.parent / "docs" / "REQUIREMENTS_TRACE.md"
START, END = "<!-- table: python analysis/requirements.py --write -->", "<!-- end of table -->"
COVER = {"conflict": "At odds with the rest of the plan", "no test": "No test in the plan", "weak test": "The test can pass and the requirement still fail",
         "covered": "The planned test would show it"}
EVIDENCE = ("none", "software gap", "paper", "compiled", "software")  # as in failure_modes.py
SITE, BURST, CLIMB, LANDING = 1000.0, 32000.0, 5.0, 4.5  # the normal flight in DRIFT_STUDY.md [estimated]
HIGH = 25000.0  # m, MISSION_PLAN.md section 3.1
WINDOW = 15 * 60.0  # s with the radio ground station off, section 3.2
LIMIT = 5.0  # m/s at landing, section 6.5
BAYS_KG, BAY_LIMIT_KG = 0.9, 0.45  # full bays, and the interim limit for flight 1, section 4.1
HEATER_CELLS_KG = 0.060  # four L91 for the heater, ruled 2026-12-27, POWER_HEATING_BUDGET.md section 11 [estimated], without holder and second pad
LAND_AT = 1500.0  # m, the high landing place in FLIGHT_BUDGET.md


def rows():
    with open(HERE / "requirements.csv", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def table():
    out = []
    for cover, title in COVER.items():
        group = [r for r in rows() if r["cover"] == cover]
        if not group:
            continue
        out += [f"### {title} ({len(group)})", "", "| # | Plan section | Requirement | Shown by | Evidence today | Gap | Proposed fix |", "|---|---|---|---|---|---|---|"]
        for r in group:
            out.append(f"| {r['id']} | {r['source']} | {r['requirement']} | {r['proof'].replace(';', ', ') or '-'} | {r['evidence']} "
                       f"| {r['gap'] or '-'} | {r['fix'] or '-'} |")
        out.append("")
    return "\n".join(out).rstrip()


def fall_seconds(top, bottom, steps=1000):
    """Time under the parachute, which falls faster in thin air."""
    thick = (top - bottom) / steps
    return sum(thick * math.sqrt(f.air(bottom + (i + 0.5) * thick) / f.air(LAND_AT)) / LANDING for i in range(steps))


def climb_seconds(top, bottom=SITE):
    return (top - bottom) / CLIMB


def flight_seconds():
    return climb_seconds(BURST) + fall_seconds(BURST, SITE)


def high_seconds():
    return climb_seconds(BURST, HIGH) + fall_seconds(BURST, HIGH)


def satellite_tries(low_s=315.0, high_s=135.0):
    """Tries at the middle of the pauses that test_satellite.py allows: 300 to 330 s, and 120 to 150 s above 25 km."""
    return (flight_seconds() - high_seconds()) / low_s + high_seconds() / high_s


def same_parachute(speed, tested_at, lands_at):
    """Landing speed at one height for a parachute that fell at this speed at another."""
    return speed * math.sqrt(f.air(tested_at) / f.air(lands_at))


def thinner(celsius, height=LAND_AT):
    """How much faster things fall on a warm day than in the standard atmosphere, at the same pressure."""
    return math.sqrt((celsius + 273.15) / (288.15 - 0.0065 * height))


def load(bays=BAYS_KG):
    """Train under the parachute, kg."""
    return failure_modes.load() + HEATER_CELLS_KG - BAYS_KG + bays


def expected(height, bays=BAYS_KG):
    """Fall under the 6 ft parachute in standard air (m/s), with this much in the bays (kg)."""
    return f.landing(6, load(bays), height)


def full_bays_again(height, bays=BAY_LIMIT_KG):
    """Fall in T5, tested with this much in the bays, that shows 10% to spare for full bays on a 35 C day."""
    return 0.9 * same_parachute(LIMIT, LAND_AT, height) / thinner(35) * math.sqrt(load(bays) / load())


def drop_height(speed):
    return speed**2 / (2 * f.G)


def spare_db(from_km, to_km):
    """Extra signal needed to go from one distance to a longer one, in free space."""
    return 20 * math.log10(to_km / from_km)


def report():
    for cover, title in COVER.items():
        print(f"{sum(r['cover'] == cover for r in rows()):3} {title}")
    print(f"Normal flight {flight_seconds() / 60:.0f} min: climb {climb_seconds(BURST) / 60:.0f}, above 25 km {high_seconds() / 60:.0f}")
    print(f"15 min of silence: at most {1 - WINDOW / climb_seconds(BURST):.0%} of the climb, {1 - WINDOW / flight_seconds():.0%} of the flight")
    print(f"Satellite tries: {satellite_tries():.0f}")
    print(f"5.0 m/s at sea level is {same_parachute(LIMIT, 0, LAND_AT):.2f} at 1,500 m; to land there at 5.0, fall at {same_parachute(LIMIT, LAND_AT, 0):.2f} at sea level")
    for height in (0, 500, 1000, 1500):
        limit = same_parachute(LIMIT, LAND_AT, height)
        print(f"T5 at {height} m: limit for a 35 C landing {limit / thinner(35):.2f}, expected with 450 g {expected(height, BAY_LIMIT_KG):.2f}, "
              f"full bays again at {full_bays_again(height):.2f} m/s")
    for bays in (BAY_LIMIT_KG, BAYS_KG):
        print(f"Landing at 1,500 m on a 35 C day with {bays * 1000:.0f} g in the bays: {expected(LAND_AT, bays) * thinner(35):.2f} m/s")
    print(f"Fall below 25 km: {fall_seconds(HIGH, SITE) / 60:.0f} min")
    print(f"Fall from 3 m: {math.sqrt(2 * f.G * 3):.1f} m/s. For 5 m/s: {drop_height(LIMIT):.2f} m")
    print(f"From 10 to 100 km: {spare_db(10, 100):.0f} dB. From 60 to 100 km: {spare_db(60, 100):.1f} dB")


def write():
    text = DOC.read_text(encoding="utf-8")
    before, rest = text.split(START)
    DOC.write_text(f"{before}{START}\n\n{table()}\n\n{END}{rest.split(END)[1]}", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    write() if "--write" in sys.argv else report()
