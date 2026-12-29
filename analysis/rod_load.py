"""How hard each S1 rod loads the south-wall foam. Standard library only.

python rod_load.py          print the figures
python rod_load.py --write  put the table into docs/BENCH_TESTS.md

DESIGN_BLUEPRINTS.md section 1.2 says 20 mm of foam alone cannot hold the rods of
the camera plate: even hanging still, each rod loads the foam to about its limit
(0.066 N m against 0.060). A 40 × 60 mm piece of 1.5 mm plywood on each face of
the wall around each rod holds about 2.4 N m and passes panel K1 with 4 mm to
spare.

The 0.060 N m is a rigid 6 mm pin tilting in a 20 mm wall until the foam yields
at 100 kPa [assumed, typical of light foam, ours is not known]: two plastic
blocks, M = P × d × t² / 4. The 0.066 N m is 55 g on two 250 mm arms, counted
as in box_layout.py. The plywood couple is half of each 40 × 60 mm face at the
same 100 kPa, across the 20 mm wall. Paper estimate: nothing has been hung.
100 kPa is [assumed].
"""
import pathlib
import sys

import box_layout as b
import flight_budget as f

HERE = pathlib.Path(__file__).resolve().parent
DOC = HERE.parent / "docs" / "BENCH_TESTS.md"
START, END = "<!-- table: python analysis/rod_load.py --write -->", "<!-- end of table -->"
LIGHT_PA = 100e3                    # Pa, "near 100 kPa" in DESIGN_BLUEPRINTS.md [assumed]
PSI = 6894.757                      # Pa in one pound per square inch
FOAM_PSI = 25.0                     # page 1 of the FOAMULAR 250 sheet [typical]
ROD_M = 0.006                       # m, "6 mm wooden rods" in section 1.2
WALL_M = b.FOAM / 1000              # m, 20 mm foam wall
ARM_M = 0.250                       # m, "250 mm arms" / "front 250 mm from the wall"
PLY_M = (0.040, 0.060)              # m, 40 mm across the south face, 60 mm up the wall
PLY_T = 0.0015                      # m, 1.5 mm plywood [assumed]
PLY_KG_M3 = 650.0                   # [typical] birch plywood, about 600 to 700
INCH = 0.0254
K1_M = (6 * INCH, 4 * INCH)         # m, K1 ≤ 4 × 6 in, long side level, section 1.2
ROD_FROM_MID_M = 0.100              # m, "100 mm either side of the middle"
N_RODS = 2


def foam_pa(psi=FOAM_PSI):
    """Yield pressure (Pa) of the foam at this rating in psi."""
    return psi * PSI


def pin_n_m(pressure=LIGHT_PA, plastic=True):
    """Moment (N m) at which a 6 mm pin yields 20 mm of foam at this pressure.

    The pin tilts in the hole. Plastic: two yield blocks, M = P d t² / 4.
    Elastic: triangular, zero at mid-wall, M = P d t² / 6.
    """
    return pressure * ROD_M * WALL_M ** 2 / (4 if plastic else 6)


def hanging_n_m(grams=None, arm=ARM_M):
    """Moment (N m) on each rod from the plate hanging still on two arms."""
    kg = (b.BOOM_G if grams is None else grams) / 1000
    return kg * f.G * arm / N_RODS


def ply_n_m(pressure=LIGHT_PA):
    """Moment (N m) of 40 × 60 mm plywood on both faces, half of each in crush."""
    force = 0.5 * PLY_M[0] * PLY_M[1] * pressure
    return force * WALL_M


def k1_spare_m(ply_across=None):
    """Clearance (m) each side between K1 and a plywood patch centred on the rod."""
    across = PLY_M[0] if ply_across is None else ply_across
    return ROD_FROM_MID_M - across / 2 - K1_M[0] / 2


def ply_g(n=4):
    """Grams of n pieces of 1.5 mm plywood, 40 × 60 mm each."""
    return n * PLY_M[0] * PLY_M[1] * PLY_T * PLY_KG_M3 * 1000


def table():
    return "\n".join((
        "| Case | Moment |",
        "|---|---:|",
        f"| Hanging still, 55 g on two 250 mm arms | {hanging_n_m():.3f} N m |",
        f"| Foam around a 6 mm rod, 100 kPa [assumed] | {pin_n_m():.3f} N m |",
        f"| Foam around a 6 mm rod, 25 psi elastic | {pin_n_m(foam_pa(), plastic=False):.3f} N m |",
        f"| 40 × 60 mm plywood both faces, 100 kPa [assumed] | {ply_n_m():.1f} N m |",
        "",
        "| Fit on the south face | |",
        "|---|---:|",
        f"| K1, 6 in wide, long side level | {K1_M[0] * 1000:.0f} mm |",
        f"| Spare each side of a 40 mm patch | {k1_spare_m() * 1000:.0f} mm |",
    ))


def report():
    print(f"Hanging still is {hanging_n_m():.3f} N m on each rod. Foam at 100 kPa [assumed] "
          f"holds {pin_n_m():.3f} N m. Plywood holds {ply_n_m():.1f} N m. "
          f"K1 spare {k1_spare_m() * 1000:.0f} mm. Four patches {ply_g():.0f} g "
          f"at 650 kg/m³ [typical].")
    print(table())


def write():
    text = DOC.read_text(encoding="utf-8")
    before, rest = text.split(START, 1)
    DOC.write_text(f"{before}{START}\n\n{table()}\n\n{END}{rest.split(END, 1)[1]}", encoding="utf-8")


if __name__ == "__main__":
    write() if "--write" in sys.argv else report()
