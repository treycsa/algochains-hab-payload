"""Inside temperatures through a flight, minute by minute, and the supply voltage. Standard library only.

python heat_model.py

Nothing here has been measured on this payload. docs/POWER_HEATING_BUDGET.md gives the basis of each input.
"""
import math

from flight_budget import air
import power_budget as p

SIGMA = 5.670e-8
EMISSIVITY = 0.9
# Outside air (C) every 4 minutes of the climb of SondeHub flight Y3333425, 26 Dec 2026. Burst near 33 km. [measured by others]
SONDE_C = [2.2, -2, -9.8, -19.8, -25.8, -33.5, -40.3, -44.4, -47.7, -51.9, -55.4, -58.8, -60.8, -60.8, -63.6, -64.4,
           -65.8, -66.7, -69.5, -72.5, -69.3, -72.5, -73.8, -73.9, -73.2, -70.6, -63.5, -70.6]
SHIFT = -80 - min(SONDE_C)  # moves the coldest point to the -80 C design case
TOP = 32000.0
CLIMB, LANDING = 5.0, 4.5
GROUND_MIN, AFTER_MIN = 60, 120  # waiting outdoors before launch, beaconing after landing
CP = 900.0  # J/kg.K, mixed electronics, cells and plastic [estimated]
UPPER_KG, LOWER_KG, CELLS_KG = 0.55, 0.19, 0.15  # avionics deck, power deck without cells, cells and sled; bays empty
CORE_KG = 0.20  # flight computer, logger, GPS, radio, modem and wiring, if they move in with the cells

CASES = {  # foam conductivity, upward infrared W/m2, sunlight absorbed per outer m2, camera heat W
    "cold": {"k": 0.037, "infrared": 180.0, "sun": 0.0, "camera": 0.0},
    "middle": {"k": 0.035, "infrared": 220.0, "sun": 50.0, "camera": 3.2},
}


def outside(height):
    x = min(max(height, 0) / TOP * (len(SONDE_C) - 1), len(SONDE_C) - 1.000001)
    i = int(x)
    return SONDE_C[i] + (x - i) * (SONDE_C[i + 1] - SONDE_C[i]) + SHIFT


def film(density, kelvin, speed, size=0.3):
    """Forced convection, W/m2.K: Churchill and Bernstein's correlation for a cylinder in cross flow."""
    viscosity = 1.458e-6 * kelvin ** 1.5 / (kelvin + 110.4)
    conductivity = 0.0241 * (kelvin / 273.15) ** 0.9
    re = density * speed * size / viscosity
    nu = 0.3 + 0.62 * re ** 0.5 * 0.71 ** (1 / 3) / (1 + (0.4 / 0.71) ** (2 / 3)) ** 0.25 * (1 + (re / 282000) ** 0.625) ** 0.8
    return nu * conductivity / size


def wall_flow(inside, air_k, h, conductance, area, absorbed):
    """Heat (W) leaving through a wall whose outer face trades heat with air, sky, ground and sun."""
    low, high = 100.0, 400.0
    for _ in range(40):
        face = (low + high) / 2
        gain = conductance * (inside - face) + area * (absorbed - EMISSIVITY * SIGMA * face ** 4 - h * (face - air_k))
        low, high = (face, high) if gain > 0 else (low, face)
    return conductance * (inside - low)


def flight():
    """(minute, height, speed) every 30 seconds."""
    t, z = 0.0, 0.0
    while t < GROUND_MIN:
        yield t, 0.0, 2.0
        t += 0.5
    while z < TOP:
        yield t, z, CLIMB
        z += CLIMB * 30
        t += 0.5
    while z > 0:
        v = LANDING * math.sqrt(air(0) / air(z))
        yield t, z, v
        z -= v * 30
        t += 0.5
    end = t + AFTER_MIN
    while t < end:
        yield t, 0.0, 2.0
        t += 0.5


def run(case, nested=None, warmer_w=0.0, warmers_fade=True, hold=None, heater_max=10.0, wall=p.WALL_M, start=15.0,
        force_heater=False, heater_wh=None):
    """Coldest cell and avionics temperature (C), heater energy (Wh) and heater peak (W).

    nested "cells" gives the cells their own 20 mm foam box, 120 x 75 x 45 mm inside. nested "core" is a
    180 x 130 x 70 mm one that also holds the flight electronics. hold is a thermostat on that box.
    force_heater leaves the pads on until heater_wh is gone, for the stuck-on case in POWER_HEATING_BUDGET.md section 11.
    """
    c = CASES[case]
    k = c["k"]
    inner = [0.26 * 0.26 + 4 * 0.26 * 0.12, 0.26 * 0.26 + 4 * 0.26 * 0.09]  # upper and lower deck wall area, m2
    outer = [0.30 * 0.30 + 4 * 0.30 * 0.14, 0.30 * 0.30 + 4 * 0.30 * 0.11]
    walls = [k / wall * math.sqrt(a * b) for a, b in zip(inner, outer)]
    decks = 0.0676 * (0.022 / 0.09 + 4 * SIGMA * 0.5 * 230 ** 3)  # still air and radiation between decks
    inside_area, outside_area = {"cells": (0.0356, 0.0836), "core": (0.0902, 0.1598)}.get(nested, (0, 0))
    box = k / 0.020 * math.sqrt(inside_area * outside_area) if nested else 0.6  # cells to their deck, W/K
    moved = CORE_KG if nested == "core" else 0.0
    upper = lower = cells = start + 273.15
    coldest = [999.0, 999.0]
    joules = peak = 0.0
    trace = []
    for minute, z, speed in flight():
        air_k = outside(z) + 273.15
        rho = air(z)
        h = film(rho, air_k, speed)
        share = min(z / 12000.0, 1.0)
        absorbed = EMISSIVITY * 0.5 * (c["infrared"] + (1 - share) * SIGMA * air_k ** 4) + share * c["sun"]
        warm = warmer_w * (min(rho * air_k / (air(0) * 288.15), 1.0) if warmers_fade else 1.0)
        camera = c["camera"] if GROUND_MIN <= minute < GROUND_MIN + 90 else 0.0
        for _ in range(6):  # 5 s steps
            q_up = wall_flow(upper, air_k, h, walls[0], outer[0], absorbed)
            q_low = wall_flow(lower, air_k, h, walls[1], outer[1], absorbed)
            between = decks * (upper - lower)
            to_deck = box * (cells - lower)
            remaining = None if heater_wh is None else max(heater_wh * 3600 - joules, 0.0)
            allowed = heater_max if remaining is None else min(heater_max, remaining / 5)
            heater = allowed if force_heater or (hold is not None and cells < hold + 273.15) else 0.0
            upper += 5 * ((0 if moved else p.ELECTRONICS_W) + camera - q_up - between) / ((UPPER_KG - moved) * CP)
            lower += 5 * (between + to_deck - q_low) / (LOWER_KG * CP)
            cells += 5 * (warm + heater + (p.ELECTRONICS_W if moved else 0) - to_deck) / ((CELLS_KG + moved) * CP)
            joules += 5 * heater
        coldest = [min(coldest[0], cells - 273.15), min(coldest[1], upper - 273.15)]
        trace.append((minute, z, air_k - 273.15, cells - 273.15, upper - 273.15))
    return {"cells": coldest[0], "avionics": coldest[1], "wh": joules / 3600, "trace": trace}


DIODE_V, DROPOUT_V, EFFICIENCY = 0.4, 0.5, 0.85  # [estimated]


def needed_cell_voltage(series, rail=5.0):
    """Volts each cell must hold for a step-down converter to keep its rail."""
    return (rail + DROPOUT_V + DIODE_V) / series


def cell_current(watts, series, cells=p.CELLS, volts=1.3):
    return watts / EFFICIENCY / (series * volts - DIODE_V) / (cells / series)


OPTIONS = [
    ("As drawn, no heat", {}),
    ("As drawn, 4 warmers that fade with oxygen", {"warmer_w": 4.0}),
    ("As drawn, 4 warmers that never fade", {"warmer_w": 4.0, "warmers_fade": False}),
    ("Inner box, no heat", {"nested": "core"}),
    ("Inner box, 4 warmers that fade", {"nested": "core", "warmer_w": 4.0}),
    ("Inner box, electric heat, -20 C", {"nested": "core", "hold": -20.0}),
    ("Inner box, electric heat, -30 C", {"nested": "core", "hold": -30.0}),
    ("Inner box, electric heat, -30 C, and 4 warmers that fade", {"nested": "core", "hold": -30.0, "warmer_w": 4.0}),
]


def student_box(minutes, outside_c, start_c, warmer_w, side=0.20, wall=0.023, kg=0.5, density=1.2, speed=0.5, fade=1.0):
    """One-lump copy of the student payload. Its size and contents are not published, so both are guesses."""
    inner, outer = 6 * (side - 2 * wall) ** 2, 6 * side ** 2
    air_k, inside = outside_c + 273.15, start_c + 273.15
    h = film(density, air_k, speed, side)
    for _ in range(int(minutes * 12)):
        out = wall_flow(inside, air_k, h, 0.035 / wall * math.sqrt(inner * outer), outer, EMISSIVITY * SIGMA * air_k ** 4)
        inside += 5 * (warmer_w * fade - out) / (kg * CP)
    return inside - 273.15


def report():
    print("| Option | Coldest batteries, C | Coldest avionics deck, C | Heater energy, Wh |")
    print("|---|---:|---:|---:|")
    for name, options in OPTIONS:
        a, b = run("cold", **options), run("middle", **options)
        print(f"| {name} | {a['cells']:.0f} / {b['cells']:.0f} | {a['avionics']:.0f} / {b['avionics']:.0f} | {a['wh']:.1f} / {b['wh']:.1f} |")
    print()
    for series in (4, 8):
        print(f"{series} in series: each cell must hold {needed_cell_voltage(series):.2f} V for a 5 V rail")
    print(f"Cell current: {1000 * cell_current(p.CORE_W, 8):.0f} mA average, {1000 * cell_current(3.75, 8):.0f} mA in a 3.75 W burst")
    print(f"Student box, 20 min in a -80 C freezer: model {student_box(20, -80, 20, 2):.0f} C, measured -3.8 C")


if __name__ == "__main__":
    report()
