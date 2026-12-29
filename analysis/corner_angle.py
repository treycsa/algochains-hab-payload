"""How many pounds a 45 mm corner angle holds in the sling. Standard library only.

python corner_angle.py          print the figures

DESIGN_BLUEPRINTS.md section 1.3 says angles with 45 mm sides, as first drawn in
the 3D model, would hold only about 16 lb in each leg. That figure is a right
triangle of 45 mm sides bearing on the foam at a lower corner. Foam that gives
way near 100 kPa [typical of light foam, ours is not known] yields at 101 N into
the foam. The sling turns 90°, so the leg load is that force over √2: 16 lb.

At 25 psi (172 kPa, FOAMULAR 250 page 1, ASTM D1621) the same triangle holds
27.7 lb. The 186 lb share then needs 68 cm². A two-face L of 45 mm squares is
40.5 cm²: 64 lb at 100 kPa, 111 lb at 25 psi. One 45 mm triangle stays 16 lb at
100 kPa; do not take 16 lb as the two-face number. Paper estimate: nothing has
been pulled. 100 kPa is [assumed].
"""
import math
import sys

import train_loads as t

PSI = 6894.757                      # Pa in one pound per square inch
FOAM_PSI = 25.0                     # page 1 of the FOAMULAR 250 sheet [typical]
SIDE_M = 0.045                      # m, "45 mm sides" in DESIGN_BLUEPRINTS.md section 1.3
LIGHT_PA = 100e3                    # Pa, "near 100 kPa" in that paragraph [assumed]


def foam_pa(psi=FOAM_PSI):
    """Yield pressure (Pa) of the foam at this rating in psi."""
    return psi * PSI


def triangle_m2(side=SIDE_M):
    """Bearing area (m2) of a right triangle with these two sides."""
    return 0.5 * side * side


def l_m2(side=SIDE_M):
    """Bearing area (m2) of two square faces of an L of this side."""
    return 2 * side * side


def foam_n(area, pressure=LIGHT_PA):
    """Force (N) into the foam when this area yields at this pressure."""
    return area * pressure


def leg_n(area, pressure=LIGHT_PA):
    """Leg load (N) that yields this area, with the sling turning 90°."""
    return foam_n(area, pressure) / math.sqrt(2)


def leg_lb(area, pressure=LIGHT_PA):
    """The same load in pounds."""
    return leg_n(area, pressure) / t.POUND


def share_lb():
    """Pounds in one sling leg if two opposite legs carry the 350 lb opening."""
    return round(t.leg(600) * t.DESIGN_LB)


def corner_n():
    """Force (N) into the foam at a lower corner, where that share turns 90°."""
    return share_lb() * t.POUND * math.sqrt(2)


def area_for(newtons, pressure=LIGHT_PA):
    """Area (m2) that spreads this force to this pressure."""
    return newtons / pressure


def table():
    tri, ell = triangle_m2(), l_m2()
    psi = foam_pa()
    return "\n".join((
        "| Piece | Bearing on the foam | 100 kPa [assumed] | 25 psi |",
        "|---|---:|---:|---:|",
        f"| 45 mm sides, right triangle | {tri * 1e4:.1f} cm² | {leg_lb(tri):.0f} lb | {leg_lb(tri, psi):.1f} lb |",
        f"| Two-face L, 45 mm squares | {ell * 1e4:.1f} cm² | {leg_lb(ell):.0f} lb | {leg_lb(ell, psi):.0f} lb |",
        f"| Area the 186 lb share needs |  | {area_for(corner_n()) * 1e4:.0f} cm² | "
        f"{area_for(corner_n(), psi) * 1e4:.0f} cm² |",
    ))


def report():
    tri, ell, psi = triangle_m2(), l_m2(), foam_pa()
    print(f"45 mm right triangle is {tri * 1e4:.1f} cm². At 100 kPa [assumed] with a 90° turn "
          f"that holds {leg_lb(tri):.1f} lb in the leg; at 25 psi, {leg_lb(tri, psi):.1f} lb. "
          f"The {share_lb():.0f} lb share needs {area_for(corner_n()) * 1e4:.0f} cm² at 100 kPa "
          f"and {area_for(corner_n(), psi) * 1e4:.0f} cm² at 25 psi.")
    print(f"Two-face L is {ell * 1e4:.1f} cm²: {leg_lb(ell):.0f} lb at 100 kPa, "
          f"{leg_lb(ell, psi):.0f} lb at 25 psi. One 45 mm triangle stays "
          f"{leg_lb(tri):.0f} lb at 100 kPa.")
    print(table())


if __name__ == "__main__":
    report()
    if "--write" in sys.argv:
        sys.exit("corner_angle.py no longer writes the bench sheet; print the table here")
