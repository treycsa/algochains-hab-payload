"""How hard the foam hits in a landing, and how much area a sling corner needs. Standard library only.

python foam_crush.py          print the figures

Yield of the foam is 25 psi (172 kPa) at yield or 10% strain, page 1 of Owens Corning's
FOAMULAR 250 sheet (ASTM D1621 / ASTM C578 Type IV):
https://cdn.shopify.com/s/files/1/0211/4276/5617/files/Foamular_250_XPS_Data_Sheet.pdf
The same 172 kPa is already in DESIGN_BLUEPRINTS.md section 1.1. A landing that just
reaches that pressure is the hardest instant on the bays. Energy of the drop then sets
how far the feet crush. crush_m keeps 25 psi through the whole stroke, so 13 mm at
5 m/s and 30 mm of 40 mm from 3 m are upper bounds: 10% strain is 4 mm of these feet,
and past the plateau XPS densifies. Paper estimate: nothing has been dropped.

times_weight is F / (m g): four feet yield 1,712 N, 98 times the 1.774 kg gondola
after the untabled +60 g, which is 98 g. Without those grams it was 102 times
1.714 kg. DESIGN_BLUEPRINTS.md section 1.2 still writes "about 100 ... for about
10 g". Treating the dimensionless 100 as 100 m/s² / g gives 10.2 g; that sentence is
owned and this file does not change it. A 10 g landing would need about 1,010 cm² of
25 psi foam.

Sling corner: 186 lb turned 90° is 1,170 N. Area at 25 psi is 68 cm² (27 g of 1.5 mm
plywood). At 100 kPa [assumed] 117 cm² (46 g). At 15 psi 113 cm² (44 g), matching
main's DESIGN_BLUEPRINTS.md and FLIGHT_BUDGET.md.
"""
import math
import sys

import box_layout as b
import drop_height as drop
import flight_budget as f
import train_loads as t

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
# Foam posts, strips, feet, rod ply, fuse, converter plate, sling corners, shorter walls.
# FLIGHT_BUDGET.md section 2, "Changes that no table above holds yet".
UNTABLED_KG = 0.060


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
    """Crush (m) of foam that yields at a constant force, from this hit speed.

    Upper bound: the sheet's 25 psi is ASTM D1621 at yield or 10% strain
    (4 mm of these 40 mm feet). Past that XPS densifies and the force rises.
    """
    return (0.5 * kg * speed ** 2) / yield_n(area, psi)


def gondola_kg():
    """Flight 1 closed box after the untabled +60 g. FLIGHT_BUDGET.md section 2."""
    return f.BLUEPRINT["empty bays"] + sum(f.CORRECTIONS.values()) + BAY_KG + UNTABLED_KG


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
    out += ["", "| Drop | Hit speed | Crush of 40 mm feet (upper bound) |", "|---|---:|---:|",
            f"| 5 m/s landing | 5.0 m/s | {crush_m(5.0, feet_area(), gondola) * 1000:.0f} mm |",
            f"| Dummy from 3 m | {drop.speed_from(drop.DUMMY_M):.1f} m/s | "
            f"{crush_m(drop.speed_from(drop.DUMMY_M), feet_area(), gondola) * 1000:.0f} mm of 40 mm |",
            "", "| Sling corner | Force into the foam | Area | Plywood, four 1.5 mm |",
            "|---|---:|---:|---:|",
            f"| 186 lb leg turns 90°, 25 psi | {corner_n():,.0f} N | {area_for(corner_n()) * 1e4:.0f} cm² | "
            f"{ply_g(area_for(corner_n())):.0f} g |",
            f"| same, 100 kPa [assumed] | {corner_n():,.0f} N | {area_for(corner_n(), LIGHT_PA) * 1e4:.0f} cm² | "
            f"{ply_g(area_for(corner_n(), LIGHT_PA)):.0f} g |",
            f"| same, 15 psi | {corner_n():,.0f} N | {area_for(corner_n(), foam_pa(15)) * 1e4:.0f} cm² | "
            f"{ply_g(area_for(corner_n(), foam_pa(15))):.0f} g |"]
    return "\n".join(out)


def report():
    gondola = gondola_kg()
    feet = feet_area()
    print(f"25 psi = {foam_pa() / 1000:.0f} kPa, FOAMULAR 250 page 1. Flight 1 gondola {gondola:.3f} kg. "
          f"Inner box {inner_kg() * 1000:.0f} g.")
    print(table())
    print(f"Four feet: {times_weight(feet, gondola):.0f}× the gondola is {times_weight(feet, gondola):.0f} g, "
          f"not 10 g. crush_m keeps 25 psi past 10% strain, so {crush_m(5.0, feet, gondola) * 1000:.0f} mm "
          f"at 5 m/s and {crush_m(drop.speed_from(drop.DUMMY_M), feet, gondola) * 1000:.0f} mm of 40 mm "
          f"from 3 m are upper bounds.")
    print(f"Four 1.5 mm plywood angles: {ply_g(area_for(corner_n())):.0f} g at 25 psi, "
          f"{ply_g(area_for(corner_n(), LIGHT_PA)):.0f} g at 100 kPa [typical density], "
          f"{ply_g(area_for(corner_n(), foam_pa(15))):.0f} g at 15 psi.")


if __name__ == "__main__":
    report()
    if "--write" in sys.argv:
        sys.exit("foam_crush.py no longer writes the bench sheet; print the table here")
