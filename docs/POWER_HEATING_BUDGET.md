# Power and heating budget

Paper study, 2026-12-26. Nothing on this payload has been powered, cooled or measured. Reproduce the arithmetic with `python analysis/power_budget.py`, and sections 5 to 8 with `python analysis/heat_model.py`.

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
| LoRa module average | 0.07 W | [estimated]: 0.25 A at 5 V, read off the planned module's data sheet, for 5.35% of the time. The radio has not transmitted |
| RockBLOCK 9603 average | 0.15 W | [estimated] |
| **Core total** | **0.57 W** | [estimated] sum. It was 0.52 W until 2026-12-28, with a guess for another radio |

Flight duration design point: 6 h [estimated] — about 1 h ground ops, 1.7 h ascent to 30 km at 5 m/s, 0.81 h descent to a site at 1,500 m (0.91 h to sea level), and at least 2 h recovery beaconing. Core energy is 3.42 Wh [estimated]. Two experiment bays add at most 3.0 Wh [estimated] under the blueprint bay rule.

GoPro, SPOT Trace and AirTag run on their own cells. Their flight endurance is unknown until those cells are load-tested cold.

## 2. Battery energy

| Quantity | Value | Label |
|---|---:|---|
| Cells | 8 × Energizer L91, all in series | decided 2026-12-27, section 7 |
| Typical capacity | about 3.5 Ah per cell at 21 °C | [typical] Energizer L91 datasheet L91GL1222 |
| Nominal voltage | 1.5 V | [typical] |
| Nameplate | 42.0 Wh | [typical] 8 × 3.5 Ah × 1.5 V |
| Operating temperature | −40 °C to 60 °C | [typical] same datasheet |
| Usable after a 55% derate | 23.1 Wh | [estimated] blueprint section 3.3, deliberately harsh |
| Cold delivered capacity of this pack | unknown | datasheet charts are not a measurement of our sled |
| Core + bay energy | 6.42 Wh | [estimated] |

On paper, typical room-temperature nameplate is several times the core energy. That is not a pass. Capacity of these cells in this box, at the flight temperature, is unknown. The 5 V rail was tight with four cells in series, so all eight now go in one string (section 7). The step-down converter must accept about 15 V. It has not been chosen, and its price is unknown.

## 3. Heating

Design cold case: −80 °C outside [estimated design case]. The two SondeHub flights cited in the blueprints measured −77 and −76 °C [measured by others]. Battery floor: −40 °C [typical L91 operating limit]. That is a 40 K difference [estimated].

| Quantity | Value | Label |
|---|---:|---|
| Box | 300 × 300 × 250 mm, 20 mm walls | [estimated] blueprint |
| Outer area | 0.48 m² | [estimated] |
| EPS conductivity | 0.035 W/m·K | [typical] white EPS, about 0.033 to 0.040 |
| Conduction loss at 40 K | 33.6 W | [estimated] (k / thickness) × area × ΔT |
| Electronics heat | 0.52 W | [estimated], and it sits on the upper deck. The heat study keeps this older figure, because less heat is the careful side |
| Hand-warmer heat output | unknown | not measured on the packs in the parts list |
| Warmer output at 30 km | unknown | warmers need oxygen; at 30 km oxygen is about 1% of the sea-level amount [typical] |

A 2023 student flight kept its box at −19 °C or above while it was −40 °C outside, with two warmers and foam walls [measured by others]. That flight is not our box, and it did not see −80 °C.

The paper conduction estimate is tens of watts. Electronics heat is half a watt. Warmer output is unknown. **The heating budget does not close on paper.** Test T2 at −78 °C is the check. Until that measurement, interior temperature in flight is unknown.

**Correction 2026-12-30 (public design review, Bruce Heuss):** the flight thermal budget does not credit chemical hand warmers at float. They are air-activated, and at 100,000 ft there is about 1% of sea-level pressure, so they fade. Their honest role is ground handling and the cold part of the climb while air remains. The altitude heat case is the electric one: two resistive pads on the heater's own four-cell string, each with its own switch and a thermostat in series, an insulated inner core, plus cell discharge heat. Test T2 proves the pads-only case against the −30 °C design floor.

## 4. Still open

- Measure every current on the built payload.
- Load-test the L91 sled at −40 °C and colder.
- Measure warmer heat, including after a low-pressure soak.
- Choose the 5 V supply. Do not buy it before funding.
- GPS altitude is primary. BME280 pressure is not an altitude measurement above about 9 km.

## 5. Independent check of section 3

Section 3 is arithmetically right, but it answers a harder question than the flight asks. It heats the whole box forever, with the outside of the foam held at −80 °C. A flight is short, thin air carries less heat away, and only the batteries and flight electronics must be kept warm.

`analysis/heat_model.py` steps through a flight every 5 seconds: 60 minutes outdoors, a climb at 5 m/s to 32 km, a parachute descent and 2 hours on the ground. Bays are empty, which cools fastest. Outside air follows one of the real balloon flights in DESIGN_BLUEPRINTS section 8 item 11, shifted 6 °C colder so it bottoms out at −80 °C.

Each cell shows the **cold case / middle case**. The cold case has no sunlight, weak infrared from the ground and no camera heat. The middle case has some of each. All results are **[estimated]**.

| Option | Coldest batteries, C | Coldest avionics deck, C | Heater energy, Wh |
|---|---:|---:|---:|
| As drawn, no heat | -73 / -58 | -72 / -56 | 0.0 / 0.0 |
| As drawn, 4 warmers that fade with oxygen | -72 / -57 | -72 / -56 | 0.0 / 0.0 |
| As drawn, 4 warmers that never fade | -55 / -40 | -69 / -53 | 0.0 / 0.0 |
| Inner box, no heat | -62 / -49 | -73 / -59 | 0.0 / 0.0 |
| Inner box, 4 warmers that fade | -59 / -44 | -72 / -58 | 0.0 / 0.0 |
| Inner box, electric heat, -20 C | -20 / -20 | -69 / -56 | 10.8 / 6.9 |
| Inner box, electric heat, -30 C | -30 / -30 | -70 / -57 | 7.5 / 3.9 |
| Inner box, electric heat, -30 C, and 4 warmers that fade | -30 / -30 | -70 / -57 | 5.8 / 2.5 |

"Inner box" is a 20 mm foam box, 180 × 130 × 70 mm inside, that holds the batteries and the flight electronics. "4 warmers" assumes 1 W each at sea level, which is a guess.

**What this says**
- **As drawn, the batteries fall below their −40 °C limit** in both cases. Even with warmers that fade, they cross it 45 to 53 minutes after launch and stay below it for about an hour and a half or more.
- **Hand warmers alone do not fix it if they fade with oxygen.** Even warmers that never faded would leave the cold case at −55 °C.
- **An inner box with an electric heater does fix it on paper.** Holding −30 °C takes 7.5 Wh in the cold case and 3.9 Wh in the middle one. A 6 W heater is enough. Holding −20 °C takes 10.8 Wh in the cold case and 6.9 Wh in the middle one, on the model's 10 W heater (section 11).
- **The flight design case is the electric-only row** (inner box, electric heat, −30 °C: 7.5 / 3.9 Wh). The warmer rows show sensitivity only; chemical warmers are not credited at float (corrected 2026-12-30: air-activated, about 1% oxygen at 30 km).
- **The avionics deck still gets to about −57 to −70 °C.** Anything left outside the inner box must survive that.

## 6. Energy with the heater

| Use, cold case | Energy | Basis |
|---|---:|---|
| Flight electronics, 0.57 W for 6 h, through a converter | 4.0 Wh | [estimated] 85% efficient |
| Experiment bays | 3.5 Wh | [estimated] 3.0 Wh through the same converter |
| Heater, straight from the batteries | 7.5 Wh | [estimated] section 5 |
| **Total** | **15.1 Wh** | |
| Usable, from section 2 | 23.1 Wh | [estimated] |

That is 53% more than needed, against a target of 50%. It is thin, and it rests on the 55% figure, which nobody has measured. Energizer's [handbook](https://data.energizer.com/pdfs/lithiuml91l92_appman.pdf) says these cells give about full capacity at −40 °C at 25 mA. Ours would supply about 70 mA on average, and about 0.6 A with the heater on. A cold load test must settle it.

## 7. The 5 V supply can be fixed by rewiring

| Wiring of the same 8 cells | Volts each cell must hold for a 5 V output |
|---|---:|
| 4 in series, 2 strings (the earlier design) | 1.48 V |
| 8 in series, 1 string | 0.74 V |

This allows 0.4 V for the diode and 0.5 V for a step-down converter [estimated]. A cell holds about 1.4 to 1.5 V at a light load and 1.2 to 1.35 V at 1 A (DESIGN_BLUEPRINTS section 8 item 9), so four in series fall short and eight have room to spare. The load on each cell stays about the same.

- **Cost:** no extra cells. The converter must accept about 15 V, because fresh cells sit above 1.5 V.
- **Trade-off:** one failed cell or contact stops the whole pack, where two strings might have carried on. SPOT Trace has its own cells.
- **Modem:** the RockBLOCK 9603 accepts [3.0 to 5.4 V](https://docs.groundcontrol.com/iot/rockblock/electrical/power-supply), so it does not itself need 5 V. The experiment bays do.

## 8. Rated limits against these temperatures

| Part | Rated down to | Problem |
|---|---:|---|
| L91 batteries | −40 °C | Needs the inner box and heater |
| RockBLOCK 9603 | [−40 °C](https://www.groundcontrol.com/wp-content/uploads/2026/07/RockBLOCK-9603-Data-Sheet.pdf) | Needs the inner box |
| SPOT Trace | [−30 °C](https://www.manualslib.com/manual/866245/Spot-Trace.html?page=8) | Too cold on the avionics deck. Its manual also limits it to **6,500 m**, so it must not be counted on for tracking at altitude, only near the ground |
| GoPro HERO | [−10 °C](https://cliftoncameras.co.uk/uploads/downloads/Product%20Specifications/GoPro/GoPro%20Hero%20Full%20Spec.pdf) | Too cold in every case here. It needs its own foam pocket and a cold test |
| Other boards | see [PART_LIMITS.md](PART_LIMITS.md) | The logger's memory card is probably rated to −25 °C only |

## 9. How far to trust the heat model

- **It has not been validated.** The one flight with published inside temperatures is the student payload in section 3, which stayed about 21 °C warmer than the outside air. As drawn, our middle case ends up about 22 °C warmer than the coldest air. That agrees, but their box, warmers and outside air were different.
- **A freezer result could not test it.** The same students reported −3.8 °C inside after 20 minutes in a −80 °C freezer. Their box size and contents are not published, and reasonable guesses give anything from −62 to +9 °C.
- **The weight inside matters most.** Halving every mass the model carries raises the cold-case heater energy to 8.6 Wh, and doubling those masses lowers it to 4.5 Wh. The model has 0.35 kg in the inner box. The layout of 2026-12-27 puts 546 g there with the heater's cells and four hand warmers, and then the cold case takes 6.3 Wh, or 7.0 Wh without the warmers. The figures and pass marks in this file stay on 7.5 Wh, which is the safer side.
- **Warmers fading in step with oxygen is an assumption.** Real ones may do better or worse.
- Air leaking through the vent is left out, and so is heat stored in the foam.

## 10. Proposals and rulings

Ruled on 2026-12-27. Nothing may be ordered yet.

| Proposal below | Ruling |
|---|---|
| 1. Inner foam box | **Yes** |
| 2. Electric heating first | **Yes, the flight heat case (corrected 2026-12-30).** T2 carries the inner box and the electric pads on their own four-cell string, each pad with its own switch and a thermostat in series, set to −30 °C; it proves the pads-only case holds the −30 °C floor. Hand warmers are not credited at float (air-activated, about 1% oxygen at 30 km); their role is ground handling and the cold part of the climb while air remains. The heater's energy stays in the budget |
| 3. Eight cells in series | **Yes**, on condition that a cold load test of the full string replaces the 55% capacity guess before flight. The heater has left this string, see 9 |
| 4. Logging thermometers in T2 | Not ruled on |
| 5. Guarantee −30 °C for the coldest cell (section 11) | **Yes**, as a design requirement that T2 proves on the full string. If the design cannot hold it, the design changes, not the number |
| 6. Keep hand warmers out of the inner box (section 11) | **No.** The heat model is not validated, and warmers have worked on a real flight up to about 26 km. T2 gets a ground hold instead: warmers in the closed inner box at room temperature for the whole wait, hottest cell measured. **Corrected 2026-12-30:** warmers are for ground handling and the cold part of the climb while air remains, not for float credit; the ground hold stays |
| 7. Probe board's alarm as thermostat (section 11) | **Bench trial only.** It must sense the pack, its idle state is measured first, a separate cut-off is still required, and it has to hold −30 °C in T2. Otherwise a thermostat goes on the overage list |
| 8. Pass mark for the pack | Was 22.1 Wh for one shared string. **Now per string, measured** at −30 °C on flight cells: section 11, "Pass marks" |
| 9. The heater gets four cells of its own, two pads and two switches (section 11) | **Yes.** It replaces the earlier demand for a voltage floor or an energy count. An independent thermal cut-off in the heater circuit is still required: **open**, a candidate is in section 11 |
| 10. Cells that T2 empties | **Yes**, as an open candidate over the budget: up to two more packs, $34.98 |
| 11. Converters, heater switches, serial adapter, box sensor and motion sensor | **All in the inner box.** The layout and the weight split have to be checked again, and T2 records the hottest air in the closed box |
| 12. A converter of its own for the experiment bays | **Yes**, as an open candidate, $6.95. The 500 mA for each bay stays |

1. Put the batteries and flight electronics in an inner foam box. The foam list leaves about 0.26 m² of its one sheet, against roughly 0.16 m² for the box. Check that it fits beside the experiment bays, and that GPS and Iridium still see the sky.
2. Make electric heating the first choice, set to −30 °C, with a cut-off so it can never drain the flight electronics. The 2026-12-27 decision had warmers first and left this budget to settle it.
3. Wire the cells 8 in series.
4. Run test T2 with logging thermometers on the batteries, both decks and the camera. Log one run with no heat at all, because that is what will prove or correct this model.

## 11. Follow-up on the four open points, 2026-12-27

All figures are **[estimated]** with `heat_model.py` unless marked. Pairs are cold case / middle case.

### Warmer heat against heat loss

No maker or lab figure in watts was found for these packs, so their heat is still unknown. The model shows why it matters, with four warmers in the inner box that fade with oxygen, and no heater:

| Heat of each pack at sea level | Hottest cells, before launch | Coldest cells, in flight |
|---:|---:|---:|
| 1 W (the guess used so far) | 22 °C | −59 °C |
| 2 W | 44 °C | −55 °C |
| 3 W | 70 °C | −52 °C |
| 5 W | 121 °C | −45 °C |

**No strength works in both places.** A pack weak enough to be safe on the ground is too weak at altitude, and none of these holds −40 °C in the cold case. The cells are rated to 60 °C. Air-activated packs are reported to reach [74 °C](https://en.wikipedia.org/wiki/Hand_warmer). The model lets the packs use all the oxygen they want, which a closed box would not, so the hot figures are upper limits.

The proposal to keep warmers out of the inner box was turned down (section 10). The ground hold in T2 now measures how hot they make the cells.

**Correction 2026-12-30:** the flight thermal budget does not credit chemical warmers at float (air-activated, about 1% oxygen at 30 km). Their honest role is ground handling and the cold part of the climb while air remains. The altitude heat case is the electric pads off their own battery string, own switches, thermostat in series, insulated core, plus cell discharge heat; the pads-only cold chamber test must prove the −30 °C design floor.

### Lowest cell temperature to guarantee

| Heater set to | Heater energy | Margin above the cells' and modem's −40 °C limit |
|---:|---:|---|
| −20 °C | 10.8 / 6.9 Wh | 20 °C |
| **−30 °C** | **7.5 / 3.9 Wh** | **10 °C** |
| −40 °C | 4.5 / 1.4 Wh | none |

The model's heater is 10 W, and that is what holds these set points. At −20 °C it uses 10.8 Wh in the cold case and 6.9 Wh in the middle one. A 6 W heater, enough for the −30 °C row, prints 10.4 Wh in the cold case only because the cells fall to about −24 °C. The 20 °C margin is the 10 W hold.

**Decided: guarantee −30 °C.** Holding −40 °C saves 3 Wh of heat, but the cells then deliver about half as much (next heading), and nothing is left for a wrong model, a cold corner or a thermostat that is a few degrees off.

### Battery count and the 5 V supply

These are read from the charts in Energizer's [handbook](https://data.energizer.com/pdfs/lithiuml91l92_appman.pdf), figures 2 and 3, by measuring the picture. They are good to a few percent at best, and are **[typical]** for a fresh cell, not guaranteed.

| One cell at −30 °C (figure 2) | 50 mA | 250 mA | 500 mA | 1,000 mA |
|---|---:|---:|---:|---:|
| Capacity, mAh | 3,350 | 2,900 | 2,490 | 1,990 |

| All 8 cells | Energy | Share of the 42.0 Wh nameplate |
|---|---:|---:|
| −30 °C, 250 mA, down to 0.8 V a cell (figure 3) | 28 Wh | 67% |
| −30 °C, about 500 mA | 24 Wh at the most [estimated]: the handbook has no voltage curve there | 57% |
| −40 °C, 250 mA (figure 3) | 14.8 Wh | 35% |

**Eight cells are enough on paper at −30 °C, and not at −40 °C.** At −40 °C they would fall just short of the 15.1 Wh of section 6, although a −40 °C setting would also need 3 Wh less heat. That was with the heater on this string. It now has its own cells, which takes 7.5 Wh and about 0.6 A off the eight.

**Pass marks.** The cold load test decides, for each string by itself, on flight cells held at −30 °C:

| String | Need, cold case | With the plan's 50% margin | Label | Usable at the 55% guess |
|---|---:|---:|---:|---:|
| Main, 8 cells: electronics 4.0 Wh and bays 3.5 Wh | 7.6 Wh | 11.4 Wh | 42.0 Wh | 23.1 Wh |
| Heater, 4 cells | 7.5 Wh | 11.3 Wh | 21.0 Wh | 11.5 Wh |

- **The figure with 50% margin is the pass mark for each string**, ruled 2026-12-27. Paper figures of batteries are upper limits, and the margin is there for that. If T2 measures less, the design changes, not the mark. Below its need, a string cannot fly at all.
- The heater string barely reaches its mark on paper, so expect to have to improve the foam or the heater's control.
- Both strings are measured in the same run, each with a meter of its own, because the heater also warms the box around the main string.
- The main string must stay above 5.9 V, 0.74 V a cell (section 7), during a transmit burst.

### Parts that change

| Change | Part | Cost |
|---|---|---|
| Inner box, 20 mm foam, about 0.16 m² | Offcut of the foam sheet already listed | none |
| Two heater pads, two switches, four cells and a holder | One pad and one switch are on the parts list. **The pad cannot run from the 12 V string.** See below | $29.39 more, plus $2.95 for the holder |
| Heater thermostat | None on the list. See below | none, if it works |
| Cut-off against a heater stuck on | Candidate below, with two more switch boards | $18.85 |

**A thermostat may already be on the list.** The outside-probe board, an MCP9601, has four alarm outputs of its own. Its [datasheet](https://www.microchip.com/content/dam/mchp/documents/OTH/ProductDocuments/DataSheets/MCP960X-Data-Sheet-20005426.pdf) says an alarm can follow the chip's own temperature instead of the wire's, trip on falling temperature, and use a set hysteresis (register 5-11). The [board](https://learn.adafruit.com/adafruit-mcp9601?view=all) brings them out as pins A1 to A4, and the listed heater switch accepts a 2.5 to 20 V signal. The board sits in the inner box, so one alarm could switch the heater at −30 °C without using a logger pin.

Check these before relying on it:

- The logger has to set the alarm at each start, over the same Qwiic wires that can lock up (`FAILURE_MODES.md` L2).
- What the pin does before it is set is not stated. If it idles high, the heater is on. Measure it, and add a resistor to ground at the switch.
- It senses the chip, not the cells. Mount the board against them.
- The chip is rated to −40 °C, so if the box ever gets colder, the thermostat is outside its rating too.
- It is no protection against a switch that fails on. That still needs its own cut-off.

**The listed pad does not fit the 12 V string.** The maker's [table](https://cdn-shop.adafruit.com/datasheets/HEATING%20TEXTILE.PDF) for this kind of fabric, 5 cm wide and about 10 cm long, heated in the open:

| Volts | Amps | Watts | Fabric temperature |
|---:|---:|---:|---:|
| 5 | 0.74 to 0.80 | about 4 | 40 to 46 °C |
| 7.4 | about 1.0 | about 7.5 | 75 to 84 °C |
| 12 | 1.3 to 1.4 | about 16 | 110 to 123 °C |

Its polyester softens at 70 °C. The table is for the fabric, not for our exact pad, so measure the pad's resistance when it arrives. Stuck on at 16 W, it would empty the 23.1 Wh in under 1.5 hours.

**Ruled on 2026-12-27: the heater gets its own four cells and two pads.** Nothing is bought. The pad must never go back on the 12 V string.

- The four cells sit in the inner box and share no wire with the main string. A heater that sticks on, for any reason, can only empty its own cells. The logger, GPS, modem and FPGA keep theirs. No program has to work for that to hold.
- Four cells give about 5 to 6 V. Two pads side by side then give about 8 W, and by the table stay near 45 °C, warmer with fresh cells. One pad gives about 4.4 W, and the model's cold case falls to −36 °C, which misses the −30 °C rule. Each pad gets its own switch, because both together draw about 1.6 A and one switch is rated for 1.5 A.
- Energy: four cells hold 21 Wh on the label, 11.5 Wh at the 55% guess. The cold case needs 7.5 Wh. That is 54% more than needed.
- The main string then needs 7.6 Wh of its 23.1 Wh.
- **What it does not fix:** with the heater stuck on from switch-on, the model empties the four cells in about 1.4 hours, warms the box to 46 to 49 °C on the ground, and then leaves it without heat. The main cells pass −40 °C 1.5 to 2 hours after launch and stay below it for 79 minutes in the cold case (down to −58 °C) and 37 minutes in the middle case (−45 °C). They still hold their energy, but they are outside their rating for that time, the same as with a heater that never starts (P3).
- Weight: about 60 g of cells, counted in the landing figures (`FLIGHT_BUDGET.md` section 2). The holder and the second pad come on top. The [holder](https://www.adafruit.com/product/3859) is 13.4 g and the [pad](https://www.adafruit.com/product/1481) is 2.53 g, both from the maker's Technical Details, read 2026-12-29. Together that is 15.93 g. The flight budget's 20 g line also counts the second switch.
- **The thermal cut-off stays**, in the heater's own circuit. A switch that opens at 40 to 45 °C stops overheating. **Candidate, OPEN, accepted 2026-12-27:** Sensata Airpax 67L045. T2 still runs the stuck-heater case with the cut-offs watched.
  - It is closed when cold and [opens at 45 °C, give or take 5](https://www.sensata.com/sites/default/files/media/documents/ourproducts_6700_TO220_Subminiture_Thermostat_datasheet.pdf). It closes again by itself, at 20 °C or above. That is under the cells' 60 °C and the fabric's 70 °C.
  - Its DC rating is **0.5 A** at 48 V. One pad draws about 0.8 A, so **it must not carry the heater's current.** It has to work the signal of a switch.
  - The switch that it works must be a second one in series with the first, for each pad. In the signal of the first switch it would do nothing if that switch itself fails on. That takes two more switch boards ($3.95 each).
  - Put it on the cells, not on the pads: the pads reach 40 to 46 °C in normal use.
  - Price: [$10.95](https://www.digikey.com/en/products/detail/sensata-airpax/67L045/5082091), 190 in stock on a page stored in October 2026. The 40 °C version is [$11.34](https://www.mouser.com/ProductDetail/AIRPAX/67L040?qs=FESYatJ8odItLdhCp8BqiQ%3D%3D), but could open at 35 °C.
  - **Not known:** its maker states no rating below 40 °C, so T2 must show that it stays closed at −30 °C. Check also that the switch board turns off when its signal wire is open.

All of this is **[estimated]**. T2 decides.
