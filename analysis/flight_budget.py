"""Mass, lift, climb, burst and landing budget. Standard library only.

python flight_budget.py            print the budget table
python flight_budget.py --check    compare the model with past flights
"""
import csv
import math
import pathlib
import statistics
import sys

G = 9.80665
R = 8.314462618
M_AIR, M_HELIUM, M_HYDROGEN = 0.0289644, 0.0040026, 0.00201588  # kg/mol
CU_FT = 0.028316846592  # m3
LB = 0.45359237
FT = 0.3048
P0 = 101325.0
# 1976 US Standard Atmosphere: geopotential base height (m), base temperature (K), lapse (K/m)
LAYERS = [(0, 288.15, -0.0065), (11000, 216.65, 0.0), (20000, 216.65, 0.001), (32000, 228.65, 0.0028), (47000, 270.65, 0.0)]

# Burst diameter (m) and launch drag coefficient, as used by the CUSF burst calculator.
BALLOONS = {
    "Totex 350": (4.12, 0.25), "Totex 800": (7.00, 0.30), "Totex 1000": (7.86, 0.30), "Totex 1200": (8.63, 0.25),
    "Kaymont 1200": (8.63, 0.25), "Totex 1500": (9.44, 0.25), "Totex 2000": (10.54, 0.25),
    "Hwoyee 300": (3.80, 0.25), "Hwoyee 500": (5.00, 0.25), "Hwoyee 800": (6.80, 0.30), "Hwoyee 1000": (7.50, 0.30),
    "Hwoyee 1200": (8.50, 0.25), "Hwoyee 1600": (10.50, 0.25), "Hwoyee 2000": (11.00, 0.25),
}
# Rocketman's rated load in lb at each descent speed in ft/s, and canopy mass in kg.
CHUTES = {
    3: ({15: 1.7, 17: 2.1, 20: 2.8, 25: 4.4}, 0.068),
    4: ({15: 3.0, 17: 3.7, 20: 5.0, 25: 7.6}, 0.099),
    5: ({15: 4.7, 17: 5.7, 20: 8.0, 25: 12.0}, 0.142),
    6: ({15: 6.5, 17: 8.0, 20: 11.5, 25: 17.0}, 0.170),
}


def air(height):
    """Density (kg/m3) at a geometric height in metres, up to 47 km."""
    h = 6356766.0 * height / (6356766.0 + height)
    p = P0
    for (base, temp, lapse), (top, _, _) in zip(LAYERS, LAYERS[1:]):
        dh = min(h, top) - base
        t = temp + lapse * dh
        p *= (t / temp) ** (-G * M_AIR / (R * lapse)) if lapse else math.exp(-G * M_AIR * dh / (R * temp))
        if h <= top:
            return p * M_AIR / (R * t)
    raise ValueError("above 47 km")


def height_at(density):
    low, high = 0.0, 47300.0
    if density < air(high):
        raise ValueError("above the model's 47 km ceiling")
    for _ in range(50):
        mid = (low + high) / 2
        low, high = (mid, high) if air(mid) > density else (low, mid)
    return low


def moles(gross_lift, gas=M_HELIUM):
    return gross_lift / (M_AIR - gas)


def lift_of_cylinder(cu_ft, gas=M_HELIUM):
    """kg lifted by gas sold as cubic feet at 1 atm and 70 F. It does not change with weather or altitude."""
    return P0 * cu_ft * CU_FT / (R * 294.26) * (M_AIR - gas)


def climb(balloon, balloon_kg, load_kg, gross_lift, gas=M_HELIUM, burst_scale=1.0, drag_scale=1.0):
    """Climb rate at launch (m/s) and burst height (m). Gas is taken to be at air temperature and pressure."""
    burst_diameter, drag = BALLOONS[balloon]
    free = gross_lift - balloon_kg - load_kg
    if free <= 0:
        return 0.0, 0.0
    rho = air(0)
    volume = moles(gross_lift, gas) * M_AIR / rho
    area = math.pi * (3 * volume / (4 * math.pi)) ** (2 / 3)
    speed = math.sqrt(2 * free * G / (rho * drag * drag_scale * area))
    burst_volume = math.pi / 6 * (burst_diameter * burst_scale) ** 3
    return speed, height_at(rho * volume / burst_volume)


def lift_for(balloon, balloon_kg, load_kg, target):
    """Gross lift (kg) that gives the target climb rate at launch."""
    low = balloon_kg + load_kg
    high = low + 20
    for _ in range(60):
        mid = (low + high) / 2
        low, high = (mid, high) if climb(balloon, balloon_kg, load_kg, mid)[0] < target else (low, mid)
    return high


def drag_area(size):
    """Cd times area (m2): the mean over the maker's four ratings."""
    return statistics.mean(2 * lb * LB * G / (1.225 * (v * FT) ** 2) for v, lb in CHUTES[size][0].items())


def landing(size, kg, ground=0.0):
    return math.sqrt(2 * kg * G / (air(ground) * drag_area(size)))


def remnant_allowance(size, descent_kg, ground=1500.0, limit=5.0):
    """Kilograms of extra mass the chute can carry and still land at `limit`."""
    heaviest = (limit ** 2) * air(ground) * drag_area(size) / (2 * G)
    return heaviest - descent_kg


def past_flights():
    """Flights like ours: payload of 500 g or more, no float noted."""
    path = pathlib.Path(__file__).with_name("ukhas_flights.csv")
    for row in csv.DictReader(path.read_text().splitlines()):
        if int(row["payload_g"]) >= 500 and "float" not in row["note"]:
            yield row


def residuals():
    out = []
    for row in past_flights():
        balloon_kg = int(row["balloon"].split()[1]) / 1000
        gas = M_HYDROGEN if row["gas"] == "hydrogen" else M_HELIUM
        speed, burst = climb(row["balloon"], balloon_kg, int(row["payload_g"]) / 1000,
                             balloon_kg + int(row["neck_lift_g"]) / 1000, gas)
        out.append((row, speed, burst, float(row["ascent_m_s"]) - speed, float(row["burst_m"]) - burst))
    return out


# One cutdown, cord and swivels, as in the first budget. [estimated]
TRAIN_KG = 0.060
# 14 CFR 101.35 asks for two independent payload cut-downs. The second is the
# same 35 g class as the blueprint's first cutdown. Mass of a chosen part: unknown.
SECOND_CUTDOWN_KG = 0.035
DESIGN_TRAIN_KG = TRAIN_KG + SECOND_CUTDOWN_KG
# First comparison used the earlier blueprint table, which counted warmers at 45 g.
AS_WRITTEN = {"full bays": 1.852, "empty bays": 0.952}
# Current blueprint table counts two pairs of warmers at 119 g. See DESIGN_BLUEPRINTS section 2.
BLUEPRINT = {"full bays": 1.926, "empty bays": 1.026}
# Items the current blueprint table still leaves out. See docs/FLIGHT_BUDGET.md section 2.
CORRECTIONS = {"printed parts": 0.057, "electronics bag and drying agent": 0.030, "inner foam box": 0.059,
               "main cell holders": 0.012, "heater cells": 0.060, "heater holder, second pad and switch": 0.020}
GROUND = 1500.0  # m, landing site height used for the second landing speed
CLIMB = 5.0  # m/s at launch
LAND_LIMIT = 5.0  # m/s, mission-plan target
TANK_CU_FT = 219.0
DESIGN_BALLOON = "Totex 1500"
DESIGN_CHUTE = 6
# Torn latex that can stay on the train if the cutdown does not fire. [estimated]
REMNANT_KG = 1.5


def odds(burst, goal=30000.0):
    """Chance of passing the goal, from the scatter of past flights. It gives no credit for their mean gain."""
    spread = statistics.stdev(r[4] for r in residuals())
    return 1 - statistics.NormalDist(burst, spread).cdf(goal)


def _row(name, balloon, chute, gondola, gross, train):
    load = gondola + CHUTES[chute][1] + train
    balloon_kg = int(balloon.split()[1]) / 1000
    speed, burst = climb(balloon, balloon_kg, load, gross)
    remnant = load + REMNANT_KG
    return {"name": name, "balloon": balloon, "chute": chute, "load": load, "gross": gross,
            "neck": gross - balloon_kg, "speed": speed, "burst": burst, "odds": odds(burst) if burst else 0.0,
            "gas": TANK_CU_FT * gross / lift_of_cylinder(TANK_CU_FT),
            "sea": landing(chute, load), "high": landing(chute, load, GROUND),
            "remnant_sea": landing(chute, remnant), "remnant_high": landing(chute, remnant, GROUND),
            "allowance": remnant_allowance(chute, load), "train": train}


def options():
    extra = sum(CORRECTIONS.values())
    written_full, written_empty = AS_WRITTEN["full bays"], AS_WRITTEN["empty bays"]
    full, empty = BLUEPRINT["full bays"], BLUEPRINT["empty bays"]
    rows = [("Plan as written, full bays, 98 cu ft", "Totex 1200", 3, written_full, lift_of_cylinder(98), TRAIN_KG),
            ("Plan as written, empty bays, 98 cu ft", "Totex 1200", 3, written_empty, lift_of_cylinder(98), TRAIN_KG)]
    for name, balloon, chute, gondola in [
            ("Corrected, empty bays", "Totex 1200", 6, empty + extra),
            ("Corrected, 450 g in bays", "Totex 1200", 6, empty + extra + 0.45),
            ("Corrected, full bays", "Totex 1200", 6, full + extra),
            ("Corrected, empty bays", "Totex 1500", 6, empty + extra),
            ("Corrected, 450 g in bays", "Totex 1500", 6, empty + extra + 0.45),
            ("Corrected, full bays", "Totex 1500", 6, full + extra),
            ("Corrected, full bays", "Totex 2000", 6, full + extra)]:
        load = gondola + CHUTES[chute][1] + TRAIN_KG
        balloon_kg = int(balloon.split()[1]) / 1000
        rows.append((name, balloon, chute, gondola, lift_for(balloon, balloon_kg, load, CLIMB), TRAIN_KG))
    for name, balloon, chute, gondola, gross, train in rows:
        yield _row(name, balloon, chute, gondola, gross, train)


def design_cases():
    """Proposed paper design: 1500 g balloon, 6 ft chute, two cutdowns, 5 m/s climb."""
    extra = sum(CORRECTIONS.values())
    empty = BLUEPRINT["empty bays"] + extra
    full = BLUEPRINT["full bays"] + extra
    balloon_kg = 1.5
    for name, gondola in [("Design, empty bays", empty),
                          ("Design, 450 g in bays", empty + 0.45),
                          ("Design, full bays", full)]:
        load = gondola + CHUTES[DESIGN_CHUTE][1] + DESIGN_TRAIN_KG
        gross = lift_for(DESIGN_BALLOON, balloon_kg, load, CLIMB)
        yield _row(name, DESIGN_BALLOON, DESIGN_CHUTE, gondola, gross, DESIGN_TRAIN_KG)


def _print_table(rows):
    print("| Case | Balloon | Load kg | Helium cu ft | Neck lift kg | Climb m/s | Burst km | Chance of 30 km | Chute ft | Landing m/s, sea level / 1,500 m |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for o in rows:
        flies = (f"{o['speed']:.1f} | {o['burst'] / 1000:.1f} | {o['odds']:.0%}") if o["speed"] else "does not lift | - | 0%"
        print(f"| {o['name']} | {o['balloon']} | {o['load']:.2f} | {o['gas']:.0f} | {o['neck']:.2f} | {flies} | {o['chute']} | {o['sea']:.1f} / {o['high']:.1f} |")


def report():
    print("Comparison cases, one cutdown, train 60 g")
    _print_table(options())
    print()
    print("Design cases, two cutdowns, train 95 g, 1500 g balloon, 6 ft chute")
    _print_table(design_cases())
    print()
    print("| Design case | Neck lift kg | Free lift kg | Fill target cu ft | Tank left cu ft | Remnant landing m/s, sea / 1,500 m | Remnant allowance kg | Lift | Land cut | Land with 1.5 kg latex |")
    print("|---|---:|---:|---:|---:|---:|---:|---|---|---|")
    balloon_kg = 1.5
    for o in design_cases():
        free = o["gross"] - balloon_kg - o["load"]
        lifts = "conditional" if o["speed"] else "FAIL"
        lands = "paper if latex cut away" if o["high"] <= LAND_LIMIT else "FAIL"
        remnant = "FAIL" if o["remnant_high"] > LAND_LIMIT else "paper"
        print(f"| {o['name']} | {o['neck']:.2f} | {free:.2f} | {o['gas']:.0f} | {TANK_CU_FT - o['gas']:.0f} | "
              f"{o['remnant_sea']:.1f} / {o['remnant_high']:.1f} | {o['allowance']:.2f} | {lifts} | {lands} | {remnant} |")


def check():
    rows = residuals()
    print("mission, balloon, climb model/flown m/s, burst model/flown km")
    for row, speed, burst, _, _ in rows:
        print(f"{row['mission']:20} {row['balloon']:13} {speed:4.1f} {float(row['ascent_m_s']):4.1f}   "
              f"{burst / 1000:4.1f} {float(row['burst_m']) / 1000:4.1f}")
    for label, group in [("all", rows), ("Totex and Kaymont", [r for r in rows if r[0]["balloon"][0] in "TK"])]:
        for what, i in [("climb m/s", 3), ("burst m", 4)]:
            errors = [r[i] for r in group]
            print(f"{label}, {len(errors)} flights, flown minus model, {what}: mean {statistics.mean(errors):.2f}, spread {statistics.stdev(errors):.2f}")


if __name__ == "__main__":
    check() if "--check" in sys.argv else report()
