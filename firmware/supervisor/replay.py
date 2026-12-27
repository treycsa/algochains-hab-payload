"""Run a real weather balloon's flight through the supervisor logic.

    curl -L --compressed -o flight.json https://api.v2.sondehub.org/sonde/<serial>
    python replay.py flight.json beacons.bin [cc|clang|gcc]

Then: python ../../ground/dashboard.py --beacons beacons.bin
The data comes from SondeHub, whose volunteers receive the balloons' radio signals.
"""
import ctypes as C
import datetime
import json
import math
import sys

from rig import Rig, beacon, lib, nav_pvt, ubx


def load(path):
    """One reading a second: {second: (time, lat, lon, altitude m, outside C or None, pressure hPa or None)}."""
    rows = {}
    for r in json.load(open(path)):
        at = datetime.datetime.fromisoformat(r["datetime"].replace("Z", "+00:00")).replace(microsecond=0)
        temp = r.get("temp")
        rows.setdefault(at, (at, r["lat"], r["lon"], r["alt"], temp if temp and temp > -150 else None, r.get("pressure")))
    start = min(rows)
    return {int((t - start).total_seconds()): v for t, v in sorted(rows.items())}


def fly(rows):
    r, ready, out = Rig(), False, []
    for t in range(max(rows) + 1):
        r.t = 1000 * t
        if t in rows:
            at, lat, lon, alt, temp, pressure = rows[t]
            if ready:
                r.bytes("gps", nav_pvt(at.timetuple()[:6], lat, lon, alt))
            if temp is not None:
                r.set("outside", temp)
            if pressure:
                r.set("pressure", 100 * pressure)
        todo = lib.supervisor_poll(r.s, C.c_uint32(r.t), r.out)
        if todo & 1:
            out.append((t, beacon.decode(r.out.raw)[0][0]))
        if todo & 4:
            ready = True
            r.bytes("gps", ubx(5, 1, b"\x06\x8a"))
    return out


def speed(rows, low, high, falling):
    """Mean climb or fall speed in m/s between two heights."""
    top = max(rows, key=lambda t: rows[t][3])
    part = [t for t in rows if (t > top) == falling and low <= rows[t][3] <= high]
    if len(part) < 2:
        return math.nan
    return abs(rows[part[-1]][3] - rows[part[0]][3]) / (part[-1] - part[0])


def main():
    rows = load(sys.argv[1])
    out = fly(rows)
    with open(sys.argv[2], "wb") as f:
        f.write(b"".join(beacon.encode(b) for _, b in out))
    top = max(rows, key=lambda t: rows[t][3])
    first, last = rows[min(rows)], rows[max(rows)]
    temps = {t: v[4] for t, v in rows.items() if v[4] is not None}
    coldest = min(temps, key=temps.get)
    print(f"flight: {max(rows) / 60:.0f} min, {len(rows)} readings, top {rows[top][3]:.0f} m after {top / 60:.0f} min")
    print(f"climb {speed(rows, 1000, 30000, False):.1f} m/s; fall {speed(rows, 25000, 30000, True):.0f} m/s at 25-30 km, "
          f"{speed(rows, 10000, 15000, True):.0f} at 10-15 km, {speed(rows, 0, 2000, True):.1f} below 2 km")
    print(f"outside: coldest {temps[coldest]:.1f} C at {rows[coldest][3]:.0f} m; "
          f"{sum(v < -40 for v in temps.values()) / 60:.0f} min below -40 C, {sum(v < -60 for v in temps.values()) / 60:.0f} min below -60 C")
    north = 111.2 * (last[1] - first[1])
    east = 111.2 * (last[2] - first[2]) * math.cos(math.radians(first[1]))
    print(f"drift: {math.hypot(north, east):.0f} km from the first reading to the last")
    checked = [(b.alt_cm / 100 - rows[t][3], t) for t, b in out if b.valid & beacon.FIX and t in rows]
    print(f"beacons: {len(out)}, with position {sum(bool(b.valid & beacon.FIX) for _, b in out)}, "
          f"with outside temperature {sum(bool(b.valid & beacon.OUTSIDE) for _, b in out)}, "
          f"with pressure {sum(bool(b.valid & beacon.PRESSURE) for _, b in out)}; "
          f"worst altitude difference {max(abs(e) for e, _ in checked):.2f} m")


if __name__ == "__main__":
    main()
