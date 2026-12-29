"""How many pounds a 45 mm corner angle holds in the sling. Standard library only.

python corner_angle.py          print the figures
python corner_angle.py --write  put the table into docs/BENCH_TESTS.md

DESIGN_BLUEPRINTS.md section 1.3 says angles with 45 mm sides, as first drawn in
the 3D model, would hold only about 16 lb in each leg. That figure is a right
triangle of 45 mm sides bearing on the foam at a lower corner. Foam that gives
way near 100 kPa [typical of light foam, ours is not known] yields at 101 N into
the foam. The sling turns 90°, so the leg load is that force over √2: 16 lb.
The 186 lb share needs about 120 cm² at the same pressure. Paper estimate:
nothing has been pulled. 100 kPa is [assumed].
"""
import math
import pathlib
import sys

import train_loads as t

HERE = pathlib.Path(__file__).resolve().parent
DOC = HERE.parent / "docs" / "BENCH_TESTS.md"
START, END = "<!-- table: python analysis/corner_angle.py --write -->", "<!-- end of table -->"
SIDE_M = 0.045                      # m, "45 mm sides" in DESIGN_BLUEPRINTS.md section 1.3
LIGHT_PA = 100e3                    # Pa, "near 100 kPa" in that paragraph [assumed]


def triangle_m2(side=SIDE_M):
    """Bearing area (m2) of a right triangle with these two sides."""
    return 0.5 * side * side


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
    area = triangle_m2()
    need = area_for(corner_n())
    return "\n".join((
        "| Piece | Bearing on the foam | Holds in the leg at 100 kPa [assumed] |",
        "|---|---:|---:|",
        f"| 45 mm sides, right triangle | {area * 1e4:.1f} cm² | {leg_lb(area):.0f} lb |",
        f"| Area the 186 lb share needs | {need * 1e4:.0f} cm² | {share_lb():.0f} lb |",
    ))


def report():
    area = triangle_m2()
    print(f"45 mm right triangle is {area * 1e4:.1f} cm². At 100 kPa [assumed] with a 90° turn "
          f"that holds {leg_lb(area):.1f} lb in the leg. The {share_lb():.0f} lb share needs "
          f"{area_for(corner_n()) * 1e4:.0f} cm².")
    print(table())


def write():
    text = DOC.read_text(encoding="utf-8")
    before, rest = text.split(START, 1)
    DOC.write_text(f"{before}{START}\n\n{table()}\n\n{END}{rest.split(END, 1)[1]}", encoding="utf-8")


if __name__ == "__main__":
    write() if "--write" in sys.argv else report()
