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


TRAIN_KG = 0.060  # cutdown, cord and swivels
AS_WRITTEN = {"full bays": 1.852, "empty bays": 0.952}
# Items the blueprint table leaves out or counts low. See docs/FLIGHT_BUDGET.md section 2.
CORRECTIONS = {"printed parts": 0.162, "two pairs of hand warmers": 0.074, "electronics bag and drying agent": 0.030}
GROUND = 1500.0  # m, landing site height used for the second landing speed
CLIMB = 5.0  # m/s at launch


def odds(burst, goal=30000.0):
    """Chance of passing the goal, from the scatter of past flights. It gives no credit for their mean gain."""
    spread = statistics.stdev(r[4] for r in residuals())
    return 1 - statistics.NormalDist(burst, spread).cdf(goal)


def options():
    extra = sum(CORRECTIONS.values())
    full, empty = AS_WRITTEN["full bays"], AS_WRITTEN["empty bays"]
    rows = [("Plan as written, full bays, 98 cu ft", "Totex 1200", 3, full, lift_of_cylinder(98)),
            ("Plan as written, empty bays, 98 cu ft", "Totex 1200", 3, empty, lift_of_cylinder(98))]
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
        rows.append((name, balloon, chute, gondola, lift_for(balloon, balloon_kg, load, CLIMB)))
    for name, balloon, chute, gondola, gross in rows:
        load = gondola + CHUTES[chute][1] + TRAIN_KG
        balloon_kg = int(balloon.split()[1]) / 1000
        speed, burst = climb(balloon, balloon_kg, load, gross)
        yield {"name": name, "balloon": balloon, "chute": chute, "load": load, "gross": gross,
               "neck": gross - balloon_kg, "speed": speed, "burst": burst, "odds": odds(burst) if burst else 0.0,
               "gas": 219 * gross / lift_of_cylinder(219), "sea": landing(chute, load), "high": landing(chute, load, GROUND)}


def report():
    print("| Case | Balloon | Load kg | Helium cu ft | Neck lift kg | Climb m/s | Burst km | Chance of 30 km | Chute ft | Landing m/s, sea level / 1,500 m |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for o in options():
        flies = (f"{o['speed']:.1f} | {o['burst'] / 1000:.1f} | {o['odds']:.0%}") if o["speed"] else "does not lift | - | 0%"
        print(f"| {o['name']} | {o['balloon']} | {o['load']:.2f} | {o['gas']:.0f} | {o['neck']:.2f} | {flies} | {o['chute']} | {o['sea']:.1f} / {o['high']:.1f} |")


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
