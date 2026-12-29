"""How hard each S1 rod loads the south-wall foam. Standard library only.

python rod_load.py          print the figures

DESIGN_BLUEPRINTS.md section 1.2 says 20 mm of foam alone cannot hold the rods of
the camera plate: even hanging still, each rod loads the foam to about its limit
(0.066 N m against 0.060). A 40 × 60 mm piece of 1.5 mm plywood on each face of
the wall around each rod holds about 2.4 N m and passes panel K1 with 4 mm to
spare.

The 0.060 N m is a rigid 6 mm pin tilting in a 20 mm wall until the foam yields
at 100 kPa [assumed, typical of light foam, ours is not known]: two plastic
blocks, M = P × d × t² / 4. The 0.067 N m (written about 0.066) is 55 g on two
250 mm arms from the outer face. box_layout.py places the plate 270 mm south of
the inside wall (20 mm foam plus 250 mm), which is 0.073 N m. At 25 psi the
plastic pin is 0.103 N m and holds both hanging figures; at 100 kPa it does not.

The plywood 2.4 N m is hanging still only (about 36×). A 350 lb late opening is
58.5× the full gondola, 3.94 N m at 250 mm and 4.26 N m at 270 mm. 25 psi
plywood is 4.14 N m. Paper estimate: nothing has been hung. 100 kPa is [assumed].
"""
import sys

import box_layout as b
import flight_budget as f
import train_loads as t

LIGHT_PA = 100e3                    # Pa, "near 100 kPa" in DESIGN_BLUEPRINTS.md [assumed]
PSI = 6894.757                      # Pa in one pound per square inch
FOAM_PSI = 25.0                     # page 1 of the FOAMULAR 250 sheet [typical]
ROD_M = 0.006                       # m, "6 mm wooden rods" in section 1.2
WALL_M = b.FOAM / 1000              # m, 20 mm foam wall
ARM_M = 0.250                       # m, from the outer face, "250 mm arms" in section 1.2
PLY_M = (0.040, 0.060)              # m, 40 mm across the south face, 60 mm up the wall
PLY_T = 0.0015                      # m, 1.5 mm plywood [assumed]
PLY_KG_M3 = 650.0                   # [typical] birch plywood, about 600 to 700
INCH = 0.0254
K1_M = (6 * INCH, 4 * INCH)         # m, K1 ≤ 4 × 6 in, long side level, section 1.2
ROD_FROM_MID_M = 0.100              # m, "100 mm either side of the middle"
N_RODS = 2
FULL_KG = 2.714                     # full bays, flight_budget / train_loads tests


def foam_pa(psi=FOAM_PSI):
    """Yield pressure (Pa) of the foam at this rating in psi."""
    return psi * PSI


def pin_n_m(pressure=LIGHT_PA, plastic=True):
    """Moment (N m) at which a 6 mm pin yields 20 mm of foam at this pressure.

    The pin tilts in the hole. Plastic: two yield blocks, M = P d t² / 4.
    Elastic: triangular, zero at mid-wall, M = P d t² / 6.
    """
    return pressure * ROD_M * WALL_M ** 2 / (4 if plastic else 6)


def arm_inner_m():
    """Arm (m) from the inside of the south wall to the plate, box_layout BOOM_AT."""
    return abs(b.BOOM_AT[1]) / 1000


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


def opening_times(kg=FULL_KG):
    """How many times hanging still a 350 lb late opening is, for this gondola mass."""
    return t.DESIGN_LB * t.POUND / (kg * f.G)


def table():
    inner = arm_inner_m()
    psi = foam_pa()
    hang, hang_in = hanging_n_m(), hanging_n_m(arm=inner)
    return "\n".join((
        "| Case | Moment |",
        "|---|---:|",
        f"| Hanging still, 55 g on two 250 mm arms (outer face) | {hang:.3f} N m |",
        f"| Hanging still, 270 mm from the inside wall | {hang_in:.3f} N m |",
        f"| Foam around a 6 mm rod, 100 kPa [assumed] plastic | {pin_n_m():.3f} N m |",
        f"| Foam around a 6 mm rod, 25 psi plastic | {pin_n_m(psi):.3f} N m |",
        f"| Foam around a 6 mm rod, 25 psi elastic | {pin_n_m(psi, plastic=False):.3f} N m |",
        f"| 40 × 60 mm plywood both faces, 100 kPa [assumed] | {ply_n_m():.1f} N m |",
        f"| 40 × 60 mm plywood both faces, 25 psi | {ply_n_m(psi):.2f} N m |",
        f"| Late opening 58.5×, 250 mm arm | {opening_times() * hang:.2f} N m |",
        f"| Late opening 58.5×, 270 mm arm | {opening_times() * hang_in:.2f} N m |",
        "",
        "| Fit on the south face | |",
        "|---|---:|",
        f"| K1, 6 in wide, long side level | {K1_M[0] * 1000:.0f} mm |",
        f"| Spare each side of a 40 mm patch | {k1_spare_m() * 1000:.0f} mm |",
    ))


def report():
    inner, psi = arm_inner_m(), foam_pa()
    hang, hang_in = hanging_n_m(), hanging_n_m(arm=inner)
    print(f"Hanging still is {hang:.3f} N m from the outer face (250 mm) and "
          f"{hang_in:.3f} N m from the inside wall ({inner * 1000:.0f} mm). "
          f"Foam at 100 kPa [assumed] holds {pin_n_m():.3f} N m plastic. "
          f"25 psi plastic holds {pin_n_m(psi):.3f} N m. "
          f"Plywood is {ply_n_m():.1f} N m at 100 kPa (hanging still only) and "
          f"{ply_n_m(psi):.2f} N m at 25 psi. Late opening "
          f"{opening_times():.1f}× is {opening_times() * hang:.2f} N m at 250 mm "
          f"and {opening_times() * hang_in:.2f} N m at 270 mm. "
          f"K1 spare {k1_spare_m() * 1000:.0f} mm. Four patches {ply_g():.0f} g "
          f"at 650 kg/m³ [typical].")
    print(table())


if __name__ == "__main__":
    report()
    if "--write" in sys.argv:
        sys.exit("rod_load.py no longer writes the bench sheet; print the table here")
