"""Where everything sits in the box, whether it fits, and how straight it hangs. Standard library only.

python box_layout.py     print the layout, the balance and the weights

Millimetres and grams. Every weight and place is an estimate until the parts are here and weighed.
x runs west to east, y south to north, z up, from the inside south-west floor corner of the outer box.
"""
import math

OUTER = (260, 260, 210)          # inside of the outer box, DESIGN_BLUEPRINTS.md section 1.1
FOAM = 20
SHELL_G, SHELL_M2 = 220, 0.46    # 478 g/m2 of foam with tape, set when the walls were listed 250 mm high. With 210 mm
                                 # walls the box has 0.415 m2 and may be 20 g lighter. The 220 g stays until it is weighed
INNER = (180, 130, 70)           # inside of the inner box, as in heat_model.py
INNER_AT = (20, 35, 100)         # its outside corner. Its lid touches the outer lid, so the antennas face the sky
HANG_MM = 600                    # the bridle's legs meet this far above the outer lid
TILT_LIMIT = 5.0                 # degrees, ruled 2026-12-27

# name: (corner, size, grams), measured from the inside corner of the inner box
INSIDE = {
    "Hand warmer 1": ((1, 37, 0), (89, 55, 7), 29.7),
    "Hand warmer 2": ((90, 37, 0), (89, 55, 7), 29.7),
    "Hand warmer 3": ((1, 0, 0), (89, 7, 55), 29.7),
    "Hand warmer 4": ((90, 123, 0), (89, 7, 55), 29.7),
    "Main cells 1 to 4": ((27, 36, 7), (63, 57, 16), 73.4),
    "Main cells 5 to 8": ((90, 36, 7), (63, 57, 16), 73.4),
    "Heater cells": ((58, 36, 23), (63, 57, 16), 73.4),
    "Flight board": ((55, 56, 44), (70, 65, 15), 30),
    "Satellite modem": ((0, 74, 44), (45, 45, 16), 40),
    "GPS": ((140, 79, 44), (40, 40, 10), 12),
    "Logger": ((149, 44, 44), (31, 31, 10), 20),
    "Radio": ((0, 40, 44), (30, 30, 10), 15),
    "Small boards and wiring": ((35, 8, 44), (110, 46, 20), 90),   # converters, switches, adapter, probe, box and motion sensor
}
# measured from the inside corner of the outer box
OUTSIDE = {
    "Camera": ((102, 0, 135), (57, 30, 48), 100),
    "Backup tracker": ((96, 207, 188), (69, 52, 22), 90),
    "Bay A": ((25, 80, 0), (100, 100, 50), 0),
    "Bay B": ((135, 80, 0), (100, 100, 50), 0),
    "Finder tag": ((5, 5, 0), (32, 32, 8), 11),
}
KEEPSAKES = {"K1, south face": (130, -FOAM, 72), "K2, east face": (260 + FOAM, 130, 105),   # centres
             "K3, west pocket": (30, 215, 25), "K4, east pocket": (230, 215, 25)}
SPREAD_G = {"Outer box": SHELL_G, "Printed parts": 87, "Bridle and swivel": 60, "Dry bag": 30}  # taken as centred
BOOM_AT, BOOM_G = (130, -FOAM - 250, 100), 55    # the camera's foam plate, its arms counted as if they were out there too
LOADS = {  # grams in bay A, bay B, K1 to K4
    "All empty": (0, 0, 0, 0, 0, 0),
    "Flight 1, 225 g in each bay": (225, 225, 0, 0, 0, 0),
    "Flight 1, 250 g in one bay": (250, 0, 0, 0, 0, 0),
    "Flight 1, 250 g in bay B and both outside panels": (0, 250, 100, 100, 0, 0),
    "All full, 900 g": (250, 250, 100, 100, 100, 100),
}


def inner_outside():
    return tuple(s + 2 * FOAM for s in INNER)


def inner_foam_g():
    """Foam of the inner box, cut like the outer one, at the outer box's weight for each square metre."""
    a, b, _ = (s / 1000 for s in inner_outside())
    _, y, z = (s / 1000 for s in INNER)
    return SHELL_G / SHELL_M2 * 2 * (a * b + a * z + y * z)


def boxes():
    """Everything in the outer box as name: (corner, size, grams), without the inner box itself."""
    out = {name: (tuple(p + q + FOAM for p, q in zip(at, INNER_AT)), size, g) for name, (at, size, g) in INSIDE.items()}
    return {**out, **OUTSIDE}


def overlap(a, b):
    return all(p < q + t and q < p + s for p, s, q, t in zip(a[0], a[1], b[0], b[1]))


def clashes():
    """Pairs that need the same place, and parts that stick out."""
    out = []
    for group, room in ((INSIDE, INNER), ({**OUTSIDE, "Inner box": (INNER_AT, inner_outside(), 0)}, OUTER)):
        names = list(group)
        out += [(a, b) for i, a in enumerate(names) for b in names[i + 1:] if overlap(group[a], group[b])]
        out += [(n, "wall") for n in names if any(p < 0 or p + s > r for p, s, r in zip(group[n][0], group[n][1], room))]
    return out


def apart(a, b):
    """Distance between the middles of two parts, seen from above."""
    (p, s, _), (q, t, _) = boxes()[a], boxes()[b]
    return math.dist([p[i] + s[i] / 2 for i in (0, 1)], [q[i] + t[i] / 2 for i in (0, 1)])


def balance(load):
    """Weight, centre of mass and tilt in degrees. load is one of LOADS."""
    grams = dict(zip(("Bay A", "Bay B"), load))
    things = [([p + s / 2 for p, s in zip(at, size)], grams.get(name, g)) for name, (at, size, g) in boxes().items()]
    things += [([p + s / 2 for p, s in zip(INNER_AT, inner_outside())], inner_foam_g())]
    things += [(at, g) for at, g in zip(KEEPSAKES.values(), load[2:])]
    things += [([s / 2 for s in OUTER], g) for g in SPREAD_G.values()]
    things += [(BOOM_AT, BOOM_G)]
    total = sum(g for _, g in things)
    x, y, z = (sum(at[i] * g for at, g in things) / total for i in range(3))
    off = math.hypot(x - OUTER[0] / 2, y - OUTER[1] / 2)
    return total, (x, y, z), off, math.degrees(math.atan(off / (OUTER[2] + FOAM + HANG_MM - z)))


def report():
    print("| Part | Corner x, y, z mm | Size mm | Weight g |")
    print("|---|---|---|---:|")
    for name, (at, size, g) in {**INSIDE, **OUTSIDE}.items():
        print(f"| {name} | {', '.join(map(str, at))} | {' × '.join(map(str, size))} | {g or 'load'} |")
    print("\n| Load | Box g | Centre of mass off the middle, mm | Hangs crooked by |")
    print("|---|---:|---:|---:|")
    for name, load in LOADS.items():
        total, _, off, tilt = balance(load)
        print(f"| {name} | {total:,.0f} | {off:.0f} | {tilt:.1f}° |")
    print(f"\nInner box foam {inner_foam_g():.0f} g. Clashes: {clashes() or 'none'}. "
          f"GPS to modem {apart('GPS', 'Satellite modem'):.0f} mm")


if __name__ == "__main__":
    report()
