"""How hot small parts get in thin air. Standard library only. Calculated, not measured: test T3 is the check.

python thin_air.py     print the figures of docs/THIN_AIR.md

A part that loses heat all the time warms up until radiation, the air and its wires carry away as much as it makes. Thin air
still conducts, but it hardly rises, so the share carried by moving air shrinks. The time a part needs to get there is left out,
which errs on the hot side for anything that runs in bursts.
"""
import math

SIGMA = 5.670e-8
SEA, HIGH = 101325.0, 1200.0            # Pa. The second is about 30 km, and near the 1 kPa of test T3
EMISSIVITY = 0.9                        # [estimated] solder mask and plastic. Bare metal has about 0.1
FOAM_K = 0.035                          # W/m.K [typical], as in heat_model.py
STILL = 3.19                            # conduction from a thin plate into still air or foam, with the length sqrt(area of both sides)
BODY = 0.9                              # [estimated] shape and position in the correlation for rising air; it runs from about 0.8 to 1.1
WIRE = {"copper_m2": 0.326e-6, "outside_m": 1.3e-3, "k": 390.0}     # 22 AWG with insulation, W/m.K [typical]

FOAM_LIMIT_C = 74.0                     # [typical] the highest service temperature of 25 psi XPS
CELL_LIMIT_C = 60.0                     # [typical] L91
OFF_C = 150.0                           # [typical] the converter's chip switches itself off, and on again at about 130
CONVERTER_MM = (10.16, 17.145)          # board outline in the maker's file for Adafruit 4739
EFFICIENCY = 0.85                       # [estimated], as in heat_model.py. The seller says 90 to 95%


def rising(kelvin, ambient, pressure, length):
    """Conductivity of the air and its Rayleigh number."""
    mean = (kelvin + ambient) / 2
    viscosity = 1.458e-6 * mean ** 1.5 / (mean + 110.4)
    density = pressure / (287.05 * mean)
    rayleigh = 9.81 / mean * abs(kelvin - ambient) * length ** 3 * (density / viscosity) ** 2 * 0.71
    return 0.0241 * (mean / 273.15) ** 0.9, rayleigh


def radiation(kelvin, ambient):
    return EMISSIVITY * SIGMA * (kelvin + ambient) * (kelvin ** 2 + ambient ** 2)


def wire(kelvin, ambient, pressure):
    """W/K that one long wire carries off as a cooling fin (Churchill and Chu for a thin cylinder)."""
    size = WIRE["outside_m"]
    k, rayleigh = rising(kelvin, ambient, pressure, size)
    film = (0.60 + 0.387 * rayleigh ** (1 / 6) / (1 + (0.559 / 0.71) ** (9 / 16)) ** (8 / 27)) ** 2 * k / size
    return math.sqrt((film + radiation(kelvin, ambient)) * math.pi * size * WIRE["k"] * WIRE["copper_m2"])


def conductance(mm, kelvin, ambient, pressure, wires=0, in_foam=False):
    """W/K from a flat part, both sides free or both against thick foam. Its wires count only in free air."""
    area = 2e-6 * mm[0] * mm[1]
    length = math.sqrt(area)
    if in_foam:
        return FOAM_K * STILL * length
    k, rayleigh = rising(kelvin, ambient, pressure, length)
    air = (STILL + 0.513 * BODY * rayleigh ** 0.25) * k / length            # 0.513 is for air (Yovanovich's form)
    return area * (air + radiation(kelvin, ambient)) + wires * wire(kelvin, ambient, pressure)


def rise(watts, mm, ambient_c, pressure, **how):
    """How much warmer than its surroundings the part ends up, K."""
    ambient, low, high = ambient_c + 273.15, 0.0, 5000.0
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if middle * conductance(mm, ambient + middle, ambient, pressure, **how) < watts else (low, middle)
    return low


def most_watts(mm, ambient_c, pressure, limit_c=FOAM_LIMIT_C, **how):
    """The heat a part may lose all the time without passing the limit."""
    return max(0.0, limit_c - ambient_c) * conductance(mm, limit_c + 273.15, ambient_c + 273.15, pressure, **how)


def shown(celsius):
    return f"{celsius:.0f}".replace("-", "−") if celsius < OFF_C else "switches off"


def lost(output_w):
    return output_w / EFFICIENCY - output_w


PLACES = [("Ground, air at 35 °C", 35.0, SEA), ("30 km, surroundings at 20 °C", 20.0, HIGH), ("30 km, surroundings at −30 °C", -30.0, HIGH)]
WAYS = [("bare board", {}), ("with four wires", {"wires": 4}), ("buried in foam", {"in_foam": True})]
CASES = [("Our own parts, 0.52 W", lost(0.52)), ("One bay at its cap, 2.5 W", lost(2.5)), ("Two bays at their cap, 5 W", lost(5.0))]
SIZES = [CONVERTER_MM, (20, 20), (30, 30), (40, 40), (60, 60)]


def report():
    print(f"The converter, {CONVERTER_MM[0]:.0f} x {CONVERTER_MM[1]:.0f} mm, final temperature in °C\n")
    print("| Load on it | Heat | How it sits | " + " | ".join(name for name, _, _ in PLACES) + " |")
    print("|---|---:|---|" + "---:|" * len(PLACES))
    for load, watts in CASES:
        for way, how in WAYS:
            print(f"| {load} | {watts:.2f} W | {way} | " + " | ".join(shown(t + rise(watts, CONVERTER_MM, t, p, **how)) for _, t, p in PLACES) + " |")
    print(f"\nThe most heat, in W, that a flat part may make all the time and stay below {FOAM_LIMIT_C:.0f} °C, without help from its wires\n")
    print("| Size | " + " | ".join(name for name, _, _ in PLACES) + " | Ground, buried in foam |")
    print("|---|" + "---:|" * (len(PLACES) + 1))
    for mm in SIZES:
        print(f"| {mm[0]:.0f} × {mm[1]:.0f} mm | " + " | ".join(f"{most_watts(mm, t, p):.2f}" for _, t, p in PLACES)
              + f" | {most_watts(mm, 35, SEA, in_foam=True):.2f} |")
    plate = lost(5.0)
    print("\nBoth bays at their cap, converter on a painted 40 x 40 mm plate: "
          + ", ".join(f"{t + rise(plate, (40, 40), t, p):.0f} °C" for _, t, p in PLACES))
    for air in (50, 55, 60):
        print(f"Air of {air} °C in the inner box, ground: converter with our own parts {air + rise(CASES[0][1], CONVERTER_MM, air, SEA):.0f} °C")
    print(f"Thin air against sea level, same surroundings of 20 °C, one bay, bare board: "
          f"{rise(lost(2.5), CONVERTER_MM, 20, HIGH) / rise(lost(2.5), CONVERTER_MM, 20, SEA):.2f} times the rise")


if __name__ == "__main__":
    report()
