# Power and heating budget

Paper study, 2026-12-26. Nothing on this payload has been powered, cooled or measured. Reproduce the arithmetic with `python analysis/power_budget.py`.

Labels: **[typical]** is a published characteristic. **[estimated]** is a planning figure. **unknown** means it has not been measured or chosen. No row is **[measured]** on this hardware.

## 1. Electrical loads

Currents in DESIGN_BLUEPRINTS section 3.2 are [estimated] from component class. The iCEBreaker stays the flight board. It has not been powered on the bench in this project.

| Load | Average power | Label |
|---|---:|---|
| iCEBreaker | 0.20 W | [estimated] |
| OpenLog Artemis | 0.10 W | [estimated] |
| GPS MAX-M10S | 0.03 W | [estimated]; tracking under 25 mW is the parts-list published figure [typical] |
| BME280 | 0.01 W | [estimated] |
| ICM-20948 | 0.01 W | [estimated] |
| LoRa RFM95W average | 0.02 W | [estimated]; the radio has not transmitted |
| RockBLOCK 9603 average | 0.15 W | [estimated] |
| **Core total** | **0.52 W** | [estimated] sum. The blueprint rounded the same set to 0.51 W |

Flight duration design point: 6 h [estimated] — about 1 h ground ops, 1.7 h ascent, 0.75 h descent, and at least 2 h recovery beaconing. Core energy is 3.12 Wh [estimated]. Two experiment bays add at most 3.0 Wh [estimated] under the blueprint bay rule.

GoPro, SPOT Trace and AirTag run on their own cells. Their flight endurance is unknown until those cells are load-tested cold.

## 2. Battery energy

| Quantity | Value | Label |
|---|---:|---|
| Cells | 8 × Energizer L91, 4S2P | parts list |
| Typical capacity | about 3.5 Ah per cell at 21 °C | [typical] Energizer L91 datasheet L91GL1222 |
| Nominal voltage | 1.5 V | [typical] |
| Nameplate | 42.0 Wh | [typical] 8 × 3.5 Ah × 1.5 V |
| Operating temperature | −40 °C to 60 °C | [typical] same datasheet |
| Usable after a 55% derate | 23.1 Wh | [estimated] blueprint section 3.3, deliberately harsh |
| Cold delivered capacity of this pack | unknown | datasheet charts are not a measurement of our sled |
| Core + bay energy | 6.12 Wh | [estimated] |

On paper, typical room-temperature nameplate is several times the core energy. That is not a pass. Capacity of these cells in this box, at the flight temperature, is unknown. The 5 V rail is still tight: a buck converter needs an input above 5 V, and four L91 cells in series can sit near that once the diode and a transmit burst are counted. See DESIGN_BLUEPRINTS section 8 item 9. A converter that can also step up has not been chosen. Its price is unknown.

## 3. Heating

Design cold case: −80 °C outside [estimated design case]. The two SondeHub flights cited in the blueprints measured −77 and −76 °C [measured by others]. Battery floor: −40 °C [typical L91 operating limit]. That is a 40 K difference [estimated].

| Quantity | Value | Label |
|---|---:|---|
| Box | 300 × 300 × 250 mm, 20 mm walls | [estimated] blueprint |
| Outer area | 0.48 m² | [estimated] |
| EPS conductivity | 0.035 W/m·K | [typical] white EPS, about 0.033 to 0.040 |
| Conduction loss at 40 K | 33.6 W | [estimated] (k / thickness) × area × ΔT |
| Electronics heat | 0.52 W | [estimated], and it sits on the upper deck |
| Hand-warmer heat output | unknown | not measured on the packs in the parts list |
| Warmer output at 30 km | unknown | warmers need oxygen; at 30 km oxygen is about 1% of the sea-level amount [typical] |

A 2023 student flight kept its box at −19 °C or above while it was −40 °C outside, with two warmers and foam walls [measured by others]. That flight is not our box, and it did not see −80 °C.

The paper conduction estimate is tens of watts. Electronics heat is half a watt. Warmer output is unknown. **The heating budget does not close on paper.** Test T2 at −78 °C is the check. Until that measurement, interior temperature in flight is unknown.

## 4. Still open

- Measure every current on the built payload.
- Load-test the L91 sled at −40 °C and colder.
- Measure warmer heat, including after a low-pressure soak.
- Choose the 5 V supply. Do not buy it before funding.
- GPS altitude is primary. BME280 pressure is not an altitude measurement above about 9 km.
