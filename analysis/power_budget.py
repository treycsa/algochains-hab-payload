"""Power and heating paper budget. Standard library only.

python power_budget.py     print the paper tables

Nothing here has been measured on this payload. Currents, masses and heat
flows are copied from the design notes or from published typical figures,
and each printed row names its label.
"""
# Blueprint section 3.2 average powers, watts. [estimated]
LOADS_W = {
    "iCEBreaker": 0.20,
    "OpenLog Artemis": 0.10,
    "GPS MAX-M10S": 0.03,
    "BME280": 0.01,
    "ICM-20948": 0.01,
    "LoRa module average": 0.07,  # 0.25 A at 5 V for 5.35% of the time, read off the module's data sheet
    "RockBLOCK 9603 average": 0.15,
}
CORE_W = sum(LOADS_W.values())  # 0.57 W
HOURS = 6.0  # [estimated] ground ops + ascent + descent + recovery beaconing
BAY_WH = 3.0  # [estimated] two bays at 1.5 Wh each

# Energizer L91. Capacity and temperature range are typical datasheet figures
# at 21 C. Cold delivered energy on this pack is unknown.
CELLS = 8
CELL_AH = 3.5  # [typical] about 3500 mAh, L91GL1222, 21 C
CELL_V = 1.5  # [typical] nominal
NAMEPLATE_WH = CELLS * CELL_AH * CELL_V
COLD_DERATE = 0.55  # [estimated] blueprint section 3.3, deliberately harsh
USABLE_WH = NAMEPLATE_WH * COLD_DERATE

# Gondola box from the blueprint. [estimated] dimensions, [typical] EPS k.
BOX_M = (0.300, 0.300, 0.250)
WALL_M = 0.020
EPS_K = 0.035  # [typical] white EPS, about 0.033 to 0.040 W/m.K
OUTSIDE_C = -80.0  # design cold case
BATTERY_MIN_C = -40.0  # [typical] L91 operating limit
WARMER_W = None  # unknown until a pack is measured
ELECTRONICS_W = 0.52  # what the heat study counts as warmth: the figure from before the radio module was known. Less is the careful side in the cold


def box_area():
    w, d, h = BOX_M
    return 2 * (w * d + w * h + d * h)


def heat_loss_w(delta_k, k=EPS_K, wall=WALL_M):
    return (k / wall) * box_area() * delta_k


def report():
    core_wh = CORE_W * HOURS
    print("Power, paper only. Nothing on this payload has been measured.")
    print(f"Core average load: {CORE_W:.2f} W [estimated from blueprint currents]")
    print(f"Core energy for {HOURS:.0f} h: {core_wh:.2f} Wh [estimated]")
    print(f"Bay allowance: {BAY_WH:.1f} Wh [estimated]")
    print(f"Nameplate, 8 x L91: {NAMEPLATE_WH:.1f} Wh [typical 3.5 Ah at 21 C, 1.5 V nominal]")
    print(f"Usable after {COLD_DERATE:.0%} derate: {USABLE_WH:.1f} Wh [estimated]")
    print(f"Cold delivered capacity of this pack: unknown")
    print(f"5 V rail from a 4S string: still open, see DESIGN_BLUEPRINTS section 8 item 9")
    print()
    delta = BATTERY_MIN_C - OUTSIDE_C
    loss = heat_loss_w(delta)
    print("Heating, paper only.")
    print(f"Box area: {box_area():.2f} m2 [estimated from 300 x 300 x 250 mm]")
    print(f"Wall: {WALL_M * 1000:.0f} mm [estimated]")
    print(f"EPS conductivity: {EPS_K:.3f} W/m.K [typical]")
    print(f"Hold batteries at {BATTERY_MIN_C:.0f} C while outside is {OUTSIDE_C:.0f} C: delta {delta:.0f} K")
    print(f"Conduction loss: {loss:.1f} W [estimated]")
    print(f"Electronics heat: {ELECTRONICS_W:.2f} W [estimated], and it sits on the upper deck")
    print("Hand-warmer heat output: unknown")
    print("Warmer output at 30 km, where oxygen is about 1% of sea level: unknown")
    print("Heating verdict: does not close on paper. Test T2 at -78 C is the check.")


if __name__ == "__main__":
    report()
