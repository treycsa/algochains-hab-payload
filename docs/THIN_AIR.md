# Do small parts overheat in thin air?

Written 2026-12-27. **Calculated, not measured. No part has been bought or tested.** Test T3 is the check. All figures are **[estimated]** and come from `python analysis/thin_air.py`.

At 30 km the air has about 1% of its pressure at sea level. It still conducts heat, but it hardly rises, so a warm part is cooled less. The box has no openings that would move air either.

## Result

1. **Our own electronics are fine**, as long as their converters have air around them. They lose only about 0.09 W.
2. **The converter for the experiment bays can overheat, on the ground too.** Its board is only 10 × 17 mm. With one bay at its cap and nothing but the board to cool it, it passes the 74 °C that the foam beside it can take. With both at their cap it comes near or passes the 150 °C at which its chip switches itself off. Long, thick wires help a lot, and nobody has measured how much.
3. **Foam is worse than thin air.** A converter pressed into foam gets hotter than a free one at 30 km. This is the easiest mistake to make when the box is packed.

## The 5 V converter

Final temperature of its board in °C, if the load never stops:

| Load on it | Heat | How it sits | Ground, air at 35 °C | 30 km, surroundings at 20 °C | 30 km, surroundings at −30 °C |
|---|---:|---|---:|---:|---:|
| Our own parts, 0.52 W | 0.09 W | bare board | 50 | 44 | 2 |
| Our own parts, 0.52 W | 0.09 W | with four wires | 40 | 26 | −22 |
| Our own parts, 0.52 W | 0.09 W | buried in foam | 79 | 64 | 14 |
| One bay at its cap, 2.5 W | 0.44 W | bare board | 94 | 110 | 82 |
| One bay at its cap, 2.5 W | 0.44 W | with four wires | 56 | 49 | 4 |
| One bay at its cap, 2.5 W | 0.44 W | buried in foam | switches off | switches off | switches off |
| Two bays at their cap, 5 W | 0.88 W | bare board | 137 | switches off | 148 |
| Two bays at their cap, 5 W | 0.88 W | with four wires | 74 | 74 | 33 |
| Two bays at their cap, 5 W | 0.88 W | buried in foam | switches off | switches off | switches off |

- **The bays really can load it that long.** Each may use 1.5 Wh, which is 36 minutes at its cap. The board weighs a few grams and is hot within minutes.
- The bays and their converter stand outside the inner box, where it can get as cold as −70 °C. At 30 km they then stay cooler than in the last column. The hard cases are the ground, the warm first part of the climb, and test T3 in a warm room.
- "Four wires" means 22 AWG, at least 100 mm long, in free air. The chip itself is hotter than its board.
- Heat lost is 15% of the input, the figure used in our power budget. The [seller](https://www.adafruit.com/product/4739) says 5 to 10%, which would be better.

## Any other part

The converters and the radio are not chosen for good, so here is the limit for a flat part of any size. It is the most heat, in W, that it may make all the time and stay below 74 °C, without help from its wires:

| Size | Ground, air at 35 °C | 30 km, surroundings at 20 °C | 30 km, surroundings at −30 °C | Ground, buried in foam |
|---|---:|---:|---:|---:|
| 10 × 17 mm | 0.27 | 0.23 | 0.40 | 0.08 |
| 20 × 20 mm | 0.55 | 0.46 | 0.78 | 0.12 |
| 30 × 30 mm | 1.11 | 0.93 | 1.55 | 0.18 |
| 40 × 40 mm | 1.85 | 1.56 | 2.57 | 0.25 |
| 60 × 60 mm | 3.84 | 3.28 | 5.36 | 0.37 |

- **Radio candidate** (16 × 25 mm module): at full power it takes 5.5 W and sends 1 W, so 4.5 W become heat, but only for 0.49 s in every 10 s. That is 0.22 W on average, which fits. A radio stuck in transmit would not.
- For a part that touches foam, the last column counts.

## Proposed

| What | Weight |
|---|---:|
| Nothing that makes heat is packed in foam. Leave about 10 mm of air on both sides | none |
| A converter that feeds the bays sits on an aluminium plate, 40 × 40 × 0.5 mm, insulated from it and covered with dull tape or paint, because bare metal radiates little. At full load it then stays at about 56 °C on the ground and 53 °C in thin air | about 2 g |
| Its four wires are 22 AWG or thicker and run at least 100 mm through free air | in the wiring |
| T2: the air in the closed inner box stays at 55 °C or below in the ground hold. The converters there then reach about 69 °C, and the cells keep 5 °C to their limit | none |
| T3: both bays loaded to their cap with resistors, and a thermometer on the converter | none |

The plate and its holder are in the list of [FLIGHT_BUDGET.md](FLIGHT_BUDGET.md) section 2 with 4 g. With them about 14 g are left on flight 1.

**Where they go (proposed).** The 3D model has the room.

- **One converter feeds both bays, on one plate.** It lies flat about 75 mm above the floor, over the gap between the two bays. That leaves more than 20 mm of air above and below. It is held from the south strip under the inner box and not from a bay, so that a bay can be taken out. No strap touches it. The 3D model has it 110 to 150 mm east and 86 to 126 mm north, 75 mm up. Its holder is a piece of 1.5 mm birch plywood, 47 mm long, 40 mm wide in the foam and 20 mm under the plate. It lies in a slit right through the strip, 73 mm up. T4 has to show that the foam holds it.
- **Our own converters** are mounted low on the slotted plate in the inner box, 63 to 91 mm north, with nothing stacked on them. On top of the boards they would be only 6 mm from the foam lid. Further north the heater's cells or a hand warmer lie under the plate.

If the bays get a converter each after all, each needs its plate.

## How it was calculated

- A flat part loses heat by radiation (emissivity 0.9), by conduction into still air, and by air that rises. The last two use the form of Yovanovich's correlation for flat bodies, which has been [compared with a heated cube from 0.0001 to 10 atmospheres](https://www.slideshare.net/MayankMaroliya2/isothermalcuboidspdf). The page's equations could not be read, so the constants are from general knowledge and were checked against a textbook rule at sea level only.
- A wire counts as a long cooling fin. Foam counts as endless, which is a little too hot for a 20 mm wall.
- The whole board counts as equally warm, and the plate as in perfect contact. Both are too kind, so measure.
- The box's own warming by the lost heat is left out here. `heat_model.py` counts only our own parts, not the bays.

**Sources:** converter outline 10.16 × 17.145 mm from the [maker's board file](https://github.com/adafruit/Adafruit-MPM3610-PCB); chip limits 125 °C in use and 150 °C switch-off from its [datasheet](https://docs.rs-online.com/aeab/A700000013718000.pdf); foam limit 74 °C (165 °F) from a [maker of 25 psi XPS](https://cdn.shopify.com/s/files/1/0211/4276/5617/files/Foamular_250_XPS_Data_Sheet.pdf); radio from its [datasheet](https://files.seeedstudio.com/products/100013283/src/Wio-SX1262-1W%20Wireless%20Module%20Datasheet.pdf).
