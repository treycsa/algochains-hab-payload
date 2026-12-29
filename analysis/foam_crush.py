"""How hard the foam hits in a landing, and how much area a sling corner needs. Standard library only.

python foam_crush.py          print the figures
python foam_crush.py --write  put the table into docs/BENCH_TESTS.md

Yield of the foam is 25 psi (172 kPa) at yield or 10% strain, page 1 of Owens Corning's
FOAMULAR 250 sheet (ASTM D1621 / ASTM C578 Type IV):
https://cdn.shopify.com/s/files/1/0211/4276/5617/files/Foamular_250_XPS_Data_Sheet.pdf
The same 172 kPa is already in DESIGN_BLUEPRINTS.md section 1.1. A landing that just
reaches that pressure is the hardest instant on the bays. Energy of the drop then sets
how far the feet crush. Paper estimate: nothing has been dropped.
"""
import math
import pathlib
import sys

import box_layout as b
import drop_height as drop
import flight_budget as f
import train_loads as t

HERE = pathlib.Path(__file__).resolve().parent
DOC = HERE.parent / "docs" / "BENCH_TESTS.md"
START, END = "<!-- table: python analysis/foam_crush.py --write -->", "<!-- end of table -->"
PSI = 6894.757                      # Pa in one pound per square inch
FOAM_PSI = 25.0                     # page 1 of the FOAMULAR 250 sheet [typical]
LIGHT_PA = 100e3                    # Pa, "near 100 kPa" in DESIGN_BLUEPRINTS.md [assumed]
BASE_M = 0.30                       # outside of the base, DESIGN_BLUEPRINTS.md section 1.1
FEET_M = ((0.050, 0.050), (0.050, 0.050), (0.050, 0.050), (0.064, 0.038))  # section 1.2
FOOT_H = 0.040                      # m, height of those feet
STRIP_M = (0.130, 0.020)            # m, each of the two inner-box strips, section 1.2
LONG_STRIP_M = (0.220, 0.020)       # m, the 220 mm strips that would be too hard
PLY_M = 0.0015                      # m, 1.5 mm plywood [assumed]
PLY_KG_M3 = 650.0                   # [typical] birch plywood, about 600 to 700
BAY_KG = 0.45                       # flight 1, FLIGHT_BUDGET.md section 2


def foam_pa(psi=FOAM_PSI):
    """Yield pressure (Pa) of the foam at this rating in psi."""
    return psi * PSI


def yield_n(area, psi=FOAM_PSI):
    """Force (N) at which this area of foam gives way."""
    return foam_pa(psi) * area


def times_weight(area, kg, psi=FOAM_PSI):
    """How many times its own weight a mass feels when this area of foam yields."""
    return yield_n(area, psi) / (kg * f.G)


def crush_m(speed, area, kg, psi=FOAM_PSI):
    """Crush (m) of foam that yields at a constant force, from this hit speed."""
    return (0.5 * kg * speed ** 2) / yield_n(area, psi)


def gondola_kg():
    """Flight 1 closed box: empty blueprint plus the listed corrections plus 450 g in the bays."""
    return f.BLUEPRINT["empty bays"] + sum(f.CORRECTIONS.values()) + BAY_KG


def inner_kg():
    """Inner box foam plus everything that sits in it. The strips carry this, not the outer box."""
    return (sum(g for _, _, g in b.INSIDE.values()) + b.inner_foam_g()) / 1000


def base_area():
    return BASE_M ** 2


def feet_area():
    return sum(width * depth for width, depth in FEET_M)


def strip_area(size=STRIP_M, n=2):
    return n * size[0] * size[1]


def corner_n():
    """Force (N) into the foam at a lower corner, where a 186 lb sling leg turns 90 degrees."""
    return round(t.leg(600) * t.DESIGN_LB) * t.POUND * math.sqrt(2)


def area_for(newtons, pressure=None):
    """Area (m2) that spreads this force to this pressure. Default is the 25 psi foam."""
    return newtons / (foam_pa() if pressure is None else pressure)


def ply_g(area, n=4):
    """Grams of n pieces of 1.5 mm plywood with this face area each."""
    return n * area * PLY_M * PLY_KG_M3 * 1000


def table():
    gondola, inner = gondola_kg(), inner_kg()
    rows = [
        ("Bare 300 × 300 mm base, flight 1 gondola", base_area(), gondola),
        ("Four foam feet", feet_area(), gondola),
        ("Inner-box strips, 130 × 20 mm × 2", strip_area(), inner),
        ("Inner-box strips, 220 × 20 mm × 2", strip_area(LONG_STRIP_M), inner),
    ]
    out = ["| Case | Area | Yield at 25 psi | Times the weight |", "|---|---:|---:|---:|"]
    for name, area, kg in rows:
        out.append(f"| {name} | {area * 1e4:.0f} cm² | {yield_n(area):,.0f} N | {times_weight(area, kg):.0f} |")
    out += ["", "| Drop | Hit speed | Crush of 40 mm feet |", "|---|---:|---:|",
            f"| 5 m/s landing | 5.0 m/s | {crush_m(5.0, feet_area(), gondola) * 1000:.0f} mm |",
            f"| Dummy from 3 m | {drop.speed_from(drop.DUMMY_M):.1f} m/s | "
            f"{crush_m(drop.speed_from(drop.DUMMY_M), feet_area(), gondola) * 1000:.0f} mm |",
            "", "| Sling corner | Force into the foam | Area at 25 psi | Area at 100 kPa [assumed] |",
            "|---|---:|---:|---:|",
            f"| 186 lb leg turns 90° | {corner_n():,.0f} N | {area_for(corner_n()) * 1e4:.0f} cm² | "
            f"{area_for(corner_n(), LIGHT_PA) * 1e4:.0f} cm² |"]
    return "\n".join(out)


def report():
    print(f"25 psi = {foam_pa() / 1000:.0f} kPa, FOAMULAR 250 page 1. Flight 1 gondola {gondola_kg():.3f} kg. "
          f"Inner box {inner_kg() * 1000:.0f} g.")
    print(table())
    print(f"Four 1.5 mm plywood angles: {ply_g(area_for(corner_n())):.0f} g at 25 psi, "
          f"{ply_g(area_for(corner_n(), LIGHT_PA)):.0f} g at 100 kPa [typical density].")


def write():
    text = DOC.read_text(encoding="utf-8")
    before, rest = text.split(START)
    DOC.write_text(f"{before}{START}\n\n{table()}\n\n{END}{rest.split(END)[1]}", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    write() if "--write" in sys.argv else report()
