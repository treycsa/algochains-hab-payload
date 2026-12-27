"""Size a home-made radar reflector: mass, radar echo and effect on landing.

Three square foam sheets faced with kitchen foil cross at right angles, which
makes eight corner reflectors. Paper estimate: nothing has been built or measured.
See docs/CUTDOWN_PART101_STUDY.md section 5. Run: python3 reflector.py
"""
import math

import flight_budget as fb

LIGHT = 299792458.0
INCH = 0.0254
# Peeled Adams Readi-board: a 5 x 50 cm strip weighs 3.65 g (flitetest.com, adams-vs-ross). [typical]
FOAM = 3.65 / (0.05 * 0.50)  # g/m2
# Standard kitchen foil, 0.00062 in (webstaurantstore.com foil guide), aluminium 2700 kg/m3. [typical]
FOIL = 0.00062 * INCH * 2700 * 1000  # g/m2 for one face
EXTRAS = 25.0  # g, glue, tape and cord. [estimated] guess, to be weighed
# Heavier cut-downs than the budget, from the cut-down study. [estimated]
CUTDOWN_EXTRA_KG = 0.115


def mass(side_in):
    """Grams for three squares, foil on both faces."""
    area = 3 * (side_in * INCH) ** 2
    return area * (FOAM + 2 * FOIL) + EXTRAS


def _clip(poly, n, limit):
    """Keep the part of the polygon where n.p <= limit."""
    out = []
    for p, q in zip(poly, poly[1:] + poly[:1]):
        a, b = (n[0] * p[0] + n[1] * p[1] - limit), (n[0] * q[0] + n[1] * q[1] - limit)
        if a <= 0:
            out.append(p)
        if a * b < 0:
            t = a / (a - b)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def corner_area(direction, edge):
    """Area (m2), seen from `direction`, whose rays bounce off all three plates and go back.

    Unfolding the bounces turns each path into a straight line. It must cross
    each plate's plane within `edge` of the corner in both other axes.
    """
    size = math.sqrt(sum(c * c for c in direction))
    d = [max(abs(c) / size, 1e-9) for c in direction]
    helper = (1, 0, 0) if d[0] < 0.7 else (0, 1, 0)
    dot = sum(h * c for h, c in zip(helper, d))
    u = [h - dot * c for h, c in zip(helper, d)]
    norm = math.sqrt(sum(c * c for c in u))
    u = [c / norm for c in u]
    v = [d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]]
    r = 2 * edge
    poly = [(-r, -r), (r, -r), (r, r), (-r, r)]
    for i in range(3):
        for j in range(3):
            if i != j:
                n = (u[j] - u[i] * d[j] / d[i], v[j] - v[i] * d[j] / d[i])
                poly = _clip(poly, n, edge)
                poly = _clip(poly, (-n[0], -n[1]), edge)
    return abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(poly, poly[1:] + poly[:1]))) / 2


def echo(direction, side_in, hertz):
    """Radar cross section (m2). Large-plate formula: poor when a plate is about a wavelength or less."""
    return 4 * math.pi * corner_area(direction, side_in * INCH / 2) ** 2 * (hertz / LIGHT) ** 2


def all_ways(n=4000):
    """Evenly spread directions (Fibonacci sphere)."""
    for k in range(n):
        z = 1 - (2 * k + 1) / n
        a = k * math.pi * (3 - math.sqrt(5))
        yield math.sqrt(1 - z * z) * math.cos(a), math.sqrt(1 - z * z) * math.sin(a), z


def spread(side_in, hertz):
    """Peak, median and the value beaten in 9 of 10 directions."""
    values = sorted(echo(d, side_in, hertz) for d in all_ways())
    return echo((1, 1, 1), side_in, hertz), values[len(values) // 2], values[len(values) // 10]


def landing(extra_g):
    """Landing speed (m/s) at 1,500 m with full bays, the heavier cut-downs and extra grams."""
    full = list(fb.design_cases())[-1]
    return fb.landing(fb.DESIGN_CHUTE, full["load"] + CUTDOWN_EXTRA_KG + extra_g / 1000, fb.GROUND)


def report():
    print("| Square side | Mass g | Landing m/s | Echo at 2.7 GHz: peak / median / 9 in 10 m2 | Echo at 1.3 GHz: same |")
    print("|---:|---:|---:|---:|---:|")
    for side in (12, 16, 18, 20):
        cells = [" / ".join(f"{x:.2f}" for x in spread(side, f)) for f in (2.7e9, 1.3e9)]
        print(f"| {side} in | {mass(side):.0f} | {landing(mass(side)):.2f} | {cells[0]} | {cells[1]} |")
    for f in (2.7e9, 1.3e9, 200e6):
        print(f"18 in: plate edge is {9 * INCH * f / LIGHT:.2f} wavelengths at {f / 1e6:.0f} MHz")
    print(f"18 in, median echo at 2.7 GHz: {60 * spread(18, 2.7e9)[1] ** 0.25:.0f} nautical miles, "
          "if a radar sees 1 m2 at 60")


if __name__ == "__main__":
    report()
