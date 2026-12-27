"""Paper radio note for 200-400 km. Standard library only.

python radio_budget.py     print the current link-budget summary

The current study is docs/LINK_BUDGET.md: SF12, 500 kHz, 17 dBm.
200 km works on paper. 400 km is not proven. No radio on this project
has transmitted or been measured.
"""
import link_budget as k

# Current settings from LINK_BUDGET.md. The older +20 dBm / SF12 125 kHz
# paper is not the current result.
SF = 12
BW_KHZ = 500
TX_DBM = k.TX_DBM  # 17 dBm
SENS_DBM = k.SENSITIVITY[BW_KHZ][SF]  # -130 dBm


def current_margin(ground_km, height_km=30.0, mast_m=None):
    return k.margin(ground_km, height_km, sf=SF, bw_khz=BW_KHZ, mast_m=mast_m)


def report():
    print("Current radio paper: docs/LINK_BUDGET.md")
    print(f"Settings: SF{SF}, {BW_KHZ} kHz, {TX_DBM:.0f} dBm")
    print(f"Sensitivity {SENS_DBM:.0f} dBm [typical SX1276 SF12 / 500 kHz]")
    print("200 km works on paper. 400 km is not proven.")
    print("The older +20 dBm / SF12 125 kHz / 19.3 dB free-space margin is not the current result.")
    print("No packet has been transmitted or received.")
    print()
    print("Payload at 30 km. Margin dB, then chance of one beacon, expected / cautious.")
    print("  km   no ground        3 m mast         lost below km")
    for km in (200.0, 300.0, 400.0):
        free = current_margin(km)
        mast = current_margin(km, mast_m=3.0)
        print(
            f"  {km:.0f}  {free:5.1f} {k.heard(free):4.0%}/{k.heard(free + k.CAUTIOUS):4.0%}"
            f"   {mast:5.1f} {k.heard(mast):4.0%}/{k.heard(mast + k.CAUTIOUS):4.0%}"
            f"   {k.lost_below(km, 3.0):6.1f}"
        )
    print()
    print("Verdict: 400 km is unproven. The planned 3 m mast sits in a dead spot there.")
    print("At 400 km the payload drops behind the horizon while still about 9 km up.")


if __name__ == "__main__":
    report()
