"""200-400 km LoRa link paper budget. Standard library only.

python radio_budget.py     print the paper table

This is geometry and free-space arithmetic. No radio on this project has
transmitted or been measured. Firmware in this repo still has no radio code.
"""
import math

FREQ_MHZ = 915.0  # [typical] US 902-928 MHz ISM, parts-list radio
ALT_M = 30000.0  # [estimated] design burst near 32 km; budget uses 30 km
GROUND_MAST_M = 3.0  # [estimated] blueprint mast height
TX_DBM = 20.0  # [typical] Adafruit RFM95W capability, +20 dBm
TX_GAIN_DBI = 0.0  # whip gain unknown; 0 dBi is a pessimistic stand-in [estimated]
RX_GAIN_DBI = 9.0  # [typical] parts-list Yagi, 9 dBi
CABLE_DB = 2.0  # [estimated] 16 ft RG58 class feed; not measured
SENS_DBM = -136.0  # [typical] SX1276, SF12, 125 kHz, HF port, 25 C
RANGES_KM = (200.0, 300.0, 400.0)


def fspl_db(distance_km, freq_mhz=FREQ_MHZ):
    return 20 * math.log10(distance_km) + 20 * math.log10(freq_mhz) + 32.44


def slant_km(ground_km, alt_m=ALT_M):
    return math.sqrt(ground_km ** 2 + (alt_m / 1000) ** 2)


def radio_horizon_km(height_m, mast_m=GROUND_MAST_M):
    """4/3-earth radio horizon, km. [typical] geometric approximation."""
    return 4.12 * (math.sqrt(height_m) + math.sqrt(mast_m))


def received_dbm(ground_km):
    return TX_DBM + TX_GAIN_DBI + RX_GAIN_DBI - fspl_db(slant_km(ground_km)) - CABLE_DB


def report():
    print("LoRa paper link budget. No packet has been transmitted or received.")
    print(f"Frequency {FREQ_MHZ:.0f} MHz [typical]")
    print(f"TX power {TX_DBM:.0f} dBm [typical module capability; flight setting not chosen]")
    print(f"TX antenna gain {TX_GAIN_DBI:.1f} dBi [estimated stand-in; whip gain unknown]")
    print(f"RX antenna {RX_GAIN_DBI:.0f} dBi [typical parts-list figure]")
    print(f"Feed loss {CABLE_DB:.1f} dB [estimated]")
    print(f"Sensitivity {SENS_DBM:.0f} dBm [typical SX1276 SF12/125 kHz; flight SF/BW not chosen]")
    print(f"Radio horizon from {ALT_M / 1000:.0f} km: {radio_horizon_km(ALT_M):.0f} km [estimated]")
    print(f"Radio horizon after landing at 1,500 m: {radio_horizon_km(1500):.0f} km [estimated]")
    print()
    print("| Ground range km | Slant km | FSPL dB | RX dBm | Margin dB vs -136 dBm | Horizon at 30 km |")
    print("|---:|---:|---:|---:|---:|---|")
    horizon = radio_horizon_km(ALT_M)
    for ground in RANGES_KM:
        slant = slant_km(ground)
        rx = received_dbm(ground)
        los = "inside" if ground <= horizon else "beyond"
        print(f"| {ground:.0f} | {slant:.1f} | {fspl_db(slant):.1f} | {rx:.1f} | {rx - SENS_DBM:.1f} | {los} |")
    print()
    print("Polarisation, gondola swing, pointing error and implementation loss: unknown")
    print("Measured RSSI or packet rate at any range: unknown")
    print("Iridium and SPOT are satellite paths; their in-flight delivery is unmeasured here")
    print("Verdict: free-space paper margin is positive at 200-400 km while the payload is high.")
    print("That is not a hardware claim. After landing, 200-400 km is beyond the radio horizon.")


if __name__ == "__main__":
    report()
