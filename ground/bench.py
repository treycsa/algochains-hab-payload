"""What a bench test showed: the logger's card against the ground station's log. Standard library only.

    python bench.py B00000.BIN [B00001.BIN ...] --heard NAME.bin

Give every beacon file that the test left on the card, oldest first: the logger starts a new one at each start. The share heard is
of all beacons on the card, so those sent before the first one heard or after the last one count as lost. Start the receiver first.
The battery is read once in 10 s here, so a short dip while a radio sends does not show. Use a meter for that.
"""
from __future__ import annotations

import argparse
import pathlib
from collections import Counter

import beacon


def compare(card: list[bytes], heard: bytes | None = None) -> dict:
    files = [beacon.decode(data) for data in card]
    sent = [b for beacons, _ in files for b in beacons]
    out = {"on_card": len(sent), "bad_bytes": sum(bad for _, bad in files), "starts": 0, "missing": 0,
           "heard": None, "heard_pct": None, "not_on_card": None, "fpga_resets": max((b.fpga_resets for b in sent), default=0)}
    for beacons, _ in files:
        last = None
        for b in beacons:
            if last is None or b.counter <= last:
                out["starts"] += 1
            else:
                out["missing"] += b.counter - last - 1
            last = b.counter
    if heard is not None:
        ours, theirs = Counter(sent), Counter(beacon.decode(heard)[0])
        both = (ours & theirs).total()
        out["heard"], out["not_on_card"] = both, theirs.total() - both
        out["heard_pct"] = 100 * both / len(sent) if sent else None
    for name, bit, field, scale in (("battery_v", beacon.BATTERY, "battery_mv", 1000), ("board_c", beacon.BOARD, "board_cc", 100),
                                    ("outside_c", beacon.OUTSIDE, "outside_cc", 100)):
        values = [getattr(b, field) / scale for b in sent if b.valid & bit]
        out[name] = (min(values), max(values)) if values else None
    for name, bit in (("fix_pct", beacon.FIX), ("fpga_pct", beacon.FPGA)):
        out[name] = 100 * sum(bool(b.valid & bit) for b in sent) / len(sent) if sent else None
    return out


def show(r: dict) -> str:
    text = lambda value, unit="": "no data" if value is None else f"{value:.1f}{unit}"
    span = lambda value, unit: "no data" if value is None else f"{value[0]:.2f} to {value[1]:.2f} {unit}"
    lines = [f"Beacons on the card      {r['on_card']}, about {r['on_card'] / 360:.1f} h at one every 10 s",
             f"Missing on the card      {r['missing']}, and {r['bad_bytes']} damaged bytes",
             f"Starts of the logger     {r['starts']} (1 means no restart)",
             f"FPGA resets, at most     {r['fpga_resets']}",
             f"With a GPS position      {text(r['fix_pct'], '%')}",
             f"With a fresh FPGA packet {text(r['fpga_pct'], '%')}",
             f"Battery                  {span(r['battery_v'], 'V')}",
             f"Logger chip              {span(r['board_c'], 'C')}",
             f"Outside probe            {span(r['outside_c'], 'C')}"]
    if r["heard"] is not None:
        lines += [f"Heard on the ground      {r['heard']}, {text(r['heard_pct'], '%')} of those on the card",
                  f"Heard, not on the card   {r['not_on_card']} (0 is right)"]
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("card", nargs="+", type=pathlib.Path)
    parser.add_argument("--heard", type=pathlib.Path)
    a = parser.parse_args()
    print(show(compare([p.read_bytes() for p in a.card], a.heard.read_bytes() if a.heard else None)))
