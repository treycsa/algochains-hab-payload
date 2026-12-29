"""Every flight part's rated limits against the flight. Standard library only.

python part_limits.py          print the figures
python part_limits.py --write  put the table from part_limits.csv into docs/PART_LIMITS.md
"""
import csv
import pathlib
import sys

import heat_model as h

HERE = pathlib.Path(__file__).resolve().parent
DOC = HERE.parent / "docs" / "PART_LIMITS.md"
START, END = "<!-- table: python analysis/part_limits.py --write -->", "<!-- end of table -->"
# Coldest place in the cold case. The first is a ruling that T2 must prove, the second the heat model, the third the design case.
COLDEST_C = {"inner": -30.0, "deck": -70.0, "outside": -80.0}
PLACES = {"inner": "Inner box", "deck": "Avionics deck", "outside": "Outside", "not stated": "Not stated"}
BURST_M = 32000.0

CONVERTER_A = 1.2  # each, [typical] Adafruit 4739
# Peaks at 5 V, A. The boards' 3.3 V regulators are linear, so they draw the same current at 5 V. DESIGN_BLUEPRINTS.md section 3.2 [estimated],
# except the modem: https://docs.groundcontrol.com/iot/rockblock/electrical/power-supply [typical, the maker's maximum]
SHARED_A = {"satellite modem": 0.470, "logger": 0.060, "GPS": 0.025, "box and motion sensors": 0.007, "radio": 0.250}  # radio: 17 dBm out, read off its data sheet
BAY_A = 0.5  # the cap in the bay terms
RADIO_FULL_A = 1.1  # Wio-SX1262-1W at 30 dBm on 5 V, [typical]


def rows():
    with open(HERE / "part_limits.csv", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def verdict(row):
    """What the rating says about the place. A chip's rating does not cover the board around it."""
    if not row["low_c"]:
        return "unknown"
    low = float(row["low_c"])
    if row["place"] == "not stated":
        return "only in the inner box" if COLDEST_C["deck"] < low <= COLDEST_C["inner"] else "short"
    short = low - COLDEST_C[row["place"]]
    if short > 0:
        return f"short by {short:.0f} °C"
    return f"covered, {-short:.0f} °C to spare" if short else "covered, nothing to spare"


def table():
    out = ["| # | Part | Rated | Rating is for | Place | Coldest there | Result |", "|---|---|---|---|---|---:|---|"]
    for r in rows():
        rated = "not found" if not r["low_c"] else f"{r['low_c']} to {r['high_c']} °C" if r["high_c"] else f"from {r['low_c']} °C"
        rated = rated.replace("-", "−")
        source = r["source"]
        rated = f"[{rated}]({source})" if source.startswith("http") else f"{rated} ({source})"
        coldest = f"−{-COLDEST_C[r['place']]:.0f} °C" if r["place"] in COLDEST_C else "?"
        out.append(f"| {r['id']} | {r['part']} | {rated} | {r['rating_of']} | {PLACES[r['place']]} | {coldest} | {verdict(r)} |")
    return "\n".join(out)


def shared_amps(bays=0, radio=None):
    """Peak on the converter that feeds everything but the FPGA, if all peaks meet."""
    loads = dict(SHARED_A, **({} if radio is None else {"radio": radio}))
    return sum(loads.values()) + bays * BAY_A


def minutes_below(limit, case):
    trace = h.run(case, nested="core", hold=COLDEST_C["inner"])["trace"]
    return 0.5 * sum(cells < limit for _, _, _, cells, _ in trace)


def report():
    for r in rows():
        print(f"{r['id']:3} {r['part']:45} {verdict(r)}")
    print(f"\nShared converter, limit {CONVERTER_A} A: {shared_amps():.2f} A, one bay {shared_amps(1):.2f} A, two bays {shared_amps(2):.2f} A, "
          f"radio at full power and no bays {shared_amps(radio=RADIO_FULL_A):.2f} A")
    print(f"Inner box below -25 C: {minutes_below(-25, 'cold'):.0f} min cold case, {minutes_below(-25, 'middle'):.0f} min middle case")
    for hold in (-30.0, -25.0):
        print(f"Heater set to {hold:.0f} C, cold case: {h.run('cold', nested='core', hold=hold)['wh']:.1f} Wh")


if __name__ == "__main__":
    if "--write" in sys.argv:
        text = DOC.read_text(encoding="utf-8")
        head, rest = text.split(START)
        DOC.write_text(head + START + "\n\n" + table() + "\n\n" + END + rest.split(END)[1], encoding="utf-8", newline="\n")
    else:
        report()
