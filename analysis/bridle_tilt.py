"""Tilt from a bridle leg that is 5 mm too long. Standard library only.

python bridle_tilt.py          print the figures

DESIGN_BLUEPRINTS.md section 1.2 says the bridle's legs meet 600 mm above the lid
and that holds only if all four are equally long: a leg that is 5 mm too long can
add about 0.7°. The hang limit is 5°, ruled 2026-12-27.

The 0.7° is a 2D check of two opposite legs, taken to pull at the lid corners
(CORNER_MM in train_loads.py). Equal length is hypot(600, 212.13) = 636.4 mm.
Lengthening one by 5 mm, with the lid still level, shifts the meeting point
7.50 mm off the middle. atan(7.50/600) = 0.72°, written about 0.7°. A second
method, a rigid bar with the centre of mass under the meeting point, gives the
same 0.72°. Four legs over-constrain a rigid box; this 2D pair is the check
[assumed]. Paper estimate: nothing has been hung.
"""
import math
import sys

import box_layout as b
import train_loads as t

EXTRA_MM = 5.0                      # mm, "a leg that is 5 mm too long" in section 1.2


def hang_mm():
    """Height (mm) of the meeting point above the lid."""
    return float(b.HANG_MM)


def corner_mm():
    """Distance (mm) from the middle of the lid to a corner."""
    return float(t.CORNER_MM)


def equal_mm(hang=None, corner=None):
    """Equal leg length (mm) when the meeting point is centred."""
    h = hang_mm() if hang is None else hang
    a = corner_mm() if corner is None else corner
    return math.hypot(h, a)


def apex_shift_mm(extra=EXTRA_MM, hang=None, corner=None):
    """How far (mm) a level lid's meeting point moves when one opposite leg is longer."""
    h = hang_mm() if hang is None else hang
    a = corner_mm() if corner is None else corner
    if extra == 0:
        return 0.0
    s = 0.0
    for _ in range(20):
        far = math.hypot(h, a + s)
        near = math.hypot(h, a - s)
        err = far - near - extra
        slope = (a + s) / far + (a - s) / near
        s -= err / slope
    return s


def extra_deg(extra=EXTRA_MM, hang=None, corner=None):
    """Hang (degrees) added by that length error, lid still level."""
    h = hang_mm() if hang is None else hang
    return math.degrees(math.atan(apex_shift_mm(extra, hang, corner) / h))


def rigid_deg(extra=EXTRA_MM, hang=None, corner=None):
    """Lid tilt (degrees) of a rigid bar hanging from legs of L and L+extra.

    The centre of mass sits under the meeting point. Same 2D opposite-leg
    geometry as extra_deg; the lid is free to tilt.
    """
    h0 = hang_mm() if hang is None else hang
    a = corner_mm() if corner is None else corner
    if extra == 0:
        return 0.0
    equal = math.hypot(h0, a)
    height = math.sqrt((equal ** 2 + (equal + extra) ** 2) / 2 - a ** 2)
    drop = (2 * equal * extra + extra ** 2) / (4 * height)
    return math.degrees(math.asin(drop / a))


def table():
    return "\n".join((
        "| Case | Figure |",
        "|---|---:|",
        f"| Equal legs, {hang_mm():.0f} mm above the lid | {equal_mm():.1f} mm |",
        f"| One opposite leg {EXTRA_MM:.0f} mm longer, meeting point off the middle | "
        f"{apex_shift_mm():.2f} mm |",
        f"| Hang added, lid still level | {extra_deg():.2f}° |",
        f"| Same, rigid bar, centre of mass under the meeting point | {rigid_deg():.2f}° |",
        f"| Hang limit, ruled 2026-12-27 | {b.TILT_LIMIT:.0f}° |",
    ))


def report():
    print(f"Equal legs are {equal_mm():.1f} mm. One {EXTRA_MM:.0f} mm longer shifts the "
          f"meeting point {apex_shift_mm():.2f} mm, which is {extra_deg():.2f}°, written "
          f"about 0.7°. A rigid bar gives {rigid_deg():.2f}°. The limit is "
          f"{b.TILT_LIMIT:.0f}°.")
    print(table())


if __name__ == "__main__":
    report()
    if "--write" in sys.argv:
        sys.exit("bridle_tilt.py no longer writes the bench sheet; print the table here")
