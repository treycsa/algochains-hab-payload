# Bench test sheets

Written 2026-12-27. **None of these tests has been run, and nothing for them has been bought.** The tests are T1 to T10 of [MISSION_PLAN.md](MISSION_PLAN.md) section 8, plus the ones that [REQUIREMENTS_TRACE.md](REQUIREMENTS_TRACE.md) found missing. W is part of T4 in the plan, and A is part of T6.

**Limits marked "proposed" are not in the mission plan.** They wait for a decision. Everything else comes from the plan, as ruled on 2026-12-27. Calculated figures are [estimated].

## Rules for every test

1. Write the limit down before the test starts. Do not change it afterwards.
2. Use the flight program and the flight FPGA file. Note the commit and the FPGA file's SHA-256, which `python check.py` prints. At each start the logger writes the number of its program to a `P` file on the card. It must be the one that `python firmware/supervisor/number.py --satellite` prints for that commit. If not, the logger runs another program, and the test does not count.
3. Film the result, also when it fails.
4. A failed test is a result. Find the cause, fix it and start that test again from the beginning.
5. After any change to a board, wire or program, repeat one hour of T1. After work inside the box, repeat V as well. After a new FPGA file, repeat all of T1.
6. Start with an empty memory card, and copy its files before the next test.
7. Record: date, place, who, commit, part numbers, start and end time, result against each limit, and anything odd.

`python ground/bench.py B00000.BIN --heard NAME.bin` compares the card with what the ground station heard. It counts a beacon as lost if it is on the card and was not heard, also at the start and the end. The dashboard does not.

## Meters

**The project owns no multimeter and no power meter that we can count on** (2026-12-27). Three checks need one: B rows 9 and 10, and T2.

- **The two INA228 candidates can serve all three.** Each measures voltage as well as current and energy. Until they are here, those checks do not count as passed, and nobody guesses the result.
- **An INA228 has no display.** The ground station's Raspberry Pi reads both and writes the values down (`python ground/meter.py NAME`). It is never the flight logger, because that is part of what is tested. The Pi was missing from the parts list and is a candidate there now. The program has only seen simulated meters.

**Wiring for T2:**

- Pi pins 1, 3, 5 and 6 (3.3 V, SDA, SCL, ground) go to both meters. `receiver.py` can run at the same time, because the radio bonnet uses other pins. But the bonnet covers all of them, so a stacking header has to go between the two. It has no price yet.
- Main string: address 0x40, as delivered. Heater's string: bridge jumper A0 for 0x41. On both, bridge the VBUS jumper, so that the meter sees the pack's voltage.
- Each meter goes into the plus wire, right after the pack: pack to VIN+, payload to VIN−. The pack's minus also goes to the meter's ground, by a thin wire of its own that carries no load.
- **This joins the minus sides of the two strings, which flight wiring may not do.** So the stuck-heater runs are repeated once without the meters.
- Meters and Pi stay outside the cold box. Only the pack wires go in. Keep them short and thick: what they lose is counted as missing energy.
- Check each meter first against a load that is known, for example a resistor of known size on fresh cells for 10 minutes. Without that, its numbers are the maker's word.
- The count for a string ends when its voltage stays below 5.9 V (main) or 3.2 V (heater, 0.8 V a cell, proposed) for a second. A dip shorter than about 18 ms is smoothed and looks smaller than it is.
- **What needs no meter can go first:** W, and the other B rows with the logger on USB power. T1 uses the whole payload, so it waits for row 9. A run to empty with a clock shows how long a pack lasts, and it does not show the energy. It cannot pass T2.

## How our tests differ from the flight

What a test leaves out, it cannot find. Whoever signs gate G1 accepts what is left.

| Difference | What it could hide | What we do about it |
|---|---|---|
| T1 runs on a bench supply | Weak cells or a bad contact in the battery string | T2 runs on flight cells |
| T1 leaves the modem out | Its current pulls the 5 V rail down | T7, and T2 with the modem on |
| A cable in place of the antennas until a radio is approved | Radios disturb the GPS, the logger or a cut-down | A, before any flight |
| Cold and thin air never come together: T2 is cold, T3 is thin | A converter or heater that behaves differently in both at once | Nothing. This stays open |
| T2 is dry | Water on cold boards on the way down | A short run of its own, below T2 |
| No test has a real climb, burst or landing | The parachute's first seconds in thin air | T5 from rest. The thin air stays open |

## Stop at once

| When | Do |
|---|---|
| Smoke, a hot smell, a swollen or leaking cell | Move away. Cells go outdoors into a metal container, once it is safe. Never use them again |
| Dizziness, headache or fast breathing near dry ice | Everybody out into fresh air. Do not go back for the equipment |
| The balloon train or a hot wire does something unexpected | Pin in, power off, then look |

**Dry ice:** 1 kg becomes about 0.55 m³ of gas that pushes out the air you breathe and collects low down. Work outdoors or with doors and windows open, never in a cellar or a closed car. Use insulated gloves and eye protection. **Never close the box airtight: it can burst.**

## Order

What costs least and can stop the project comes first. A line needs all the lines named with it.

| Step | Test | Needs |
|---:|---|---|
| 1 | W, weighing and cord | Parts only |
| 2 | B, board faults | Logger board |
| 3 | T8, GPS and clock | GPS and FPGA |
| 4 | T9, cut-downs at room temperature | Cut-downs |
| 5 | T1, 24 hours on the bench | B, T8 |
| 6 | V, shaking by hand | T1 |
| 7 | T2, cold, with cut-downs, camera and tracker in the box | T1, T9, V |
| 8 | T3, thin air | T1 |
| 9 | T4, drop | T1, W |
| 10 | T5, parachute | W, T9 |
| 11 | T7, satellite messages | T1, a paid airtime plan |
| 12 | T6 and A, outdoors with all radios | T1, **an approved radio** |
| 13 | T10, dress rehearsal | All of them |

**Until a radio is approved, nothing sends from an antenna.** T1 to T4 can then run with a cable and attenuators between the radio and the receiver.

---

## W. Weighing and cord (first part of T4)

- **Need:** a kitchen scale, a luggage scale, a tape measure, 84 kg of water in cans, three samples of the weak link with the knots that will fly, dry ice for one of them. The weak link is the piece of cord between the balloon's neck and the upper cut-down.
- **Do:** weigh the closed gondola, then the whole train. Measure its smallest face. Pull each sample slowly until it parts, one of them straight out of the dry ice, with nobody in line with it. Then hang the water cans on one leg of the bridle, in the direction in which it will pull in flight, with its knots and its mount or sling on the box. Keep them just above the floor.

| Limit | Pass |
|---|---|
| Gondola | Under 6 lb (2,722 g). Expected 2,164 g with full bays |
| Whole train | Under 12 lb (5,443 g). Expected 2.26 kg with 450 g in the bays, 2.71 kg with full ones |
| Bays together, flight 1 | At most 450 g, until T5 says otherwise |
| Weight in ounces divided by the smallest face in square inches | At most 3. Expected 0.66 |
| Weak link, each of three samples | Holds 25 lb (proposed) and parts below 50 lb. Best is 35 to 40 lb |
| One bridle leg with its knots and its mount or sling (proposed) | Holds 186 lb (84 kg) for one minute, if the legs meet 600 mm above the lid. That is its share if two opposite legs carry the hardest opening of the parachute, 350 lb. Write down how deep the cord or its corner angle has pressed into the foam |
| The same leg, wanted (proposed) | Holds 280 lb (127 kg) for one minute: 1.5 times its share. If it does not, write down that the leg has no margin |
| One swivel and one bridle leg, both straight out of the dry ice (proposed) | Hold 84 kg, put on slowly. No crack, no bend. What was tested never flies, so buy two more swivels |
| Swivel and parachute lines (proposed) | The maker's rating, written down: at least 350 lb for the swivel and for all lines together. About 690 lb is wanted (DESIGN_BLUEPRINTS section 1.3) |
| Hangs crooked, lifted by the bridle, for each way the bays may be loaded | At most 5°, ruled 2026-12-27. The paper figures are in DESIGN_BLUEPRINTS section 1.2 |

**Hanging weights can kill.** Keep the cans a hand's breadth above the floor, stand to the side, and keep feet and faces away from the cord.

The scale must read past 50 lb. If the weak link does not part by then, it fails: stop pulling. The rule (14 CFR 101.1(a)(4)(iv)) speaks of an impact, and a slow pull only stands in for it.

## B. Faults to look for on the real logger board (proposed)

Lines 1 to 5 are mistakes that the simulated board found in the flight program. Line 0 was found by reading, and repaired on 2026-12-28. The five were repaired on 2026-12-27. **None of it has been seen on a real board.** Run every line with the repaired program. For lines 1 to 5, the program before the repair (commit bbc9943) shows whether the mistake was real.

| # | Do this | Pass |
|---:|---|---|
| 0 | **First of all:** wire only the logger and the FPGA. Run the program of commit 332483c for 6 minutes, then the repaired one | Before: no FPGA packet on the card, ten resets. After: packets on the card and the FPGA part in each beacon. Only this shows that the pin and its setting are right |
| 1 | Let the logger switch the sensor wires off and on: unplug all sensors for 70 s, then plug them in | It keeps running, and all readings are back within 2 minutes |
| 2 | Take the power from the pressure sensor alone for 5 s and give it back | No old or wrong pressure is marked as fresh |
| 3 | Hold the sensor data wire to ground through 100 ohm for 2 minutes | The logger notices after 60 s and switches the wires off and on |
| 4 | With the satellite program and no airtime plan: restart the serial adapter alone | The logger sets it up again and talks to the modem |
| 5 | Start with 500 old sets of files on the card, and once with an empty card. Note both times | It runs within 30 s (proposed). The difference shows how long this card needs to search a full folder. Nobody has measured that |
| 6 | Pull the card out for 2 minutes and put it back | Beacons go on, the card flag goes off and comes back |
| 7 | Take the FPGA's data wire off | Ten resets at most, then the FPGA stays on |
| 8 | Time the FPGA from power-on to its first packet | Well under 30 s |
| 9 | Measure the voltage on pins that the 12 V side could reach, before connecting the logger. Without a meter, the logger is not connected to the 12 V side | At most 3.3 V |
| 10 | Measure the 3.3 V supply of the sensor wires during the 2 s that the logger switches it off, all parts connected | Below 0.3 V (proposed). The two data lines keep their pull-ups while the supply is off and may feed the parts, which then do not restart. The simulator cannot show this |
| 11 | Hold the sensor clock wire to ground through 100 ohm, first for 3 s, then for 70 s | After 3 s: all readings are back at once. After 70 s: they are back once the logger has switched the wires off and on. No restart of the logger in either |
| 12 | Time the GPS from power-on to its first report and to its first position, cold and warm, under open sky | First report in less than 60 s. If it takes longer, the logger cuts its power too early and the program has to wait longer. The time to a position is written down |
| 13 | Record for an hour on the memory card that will fly, and note the longest gap in the motion records | Written down. A card that pauses for long costs motion records |
| 14 | Take the FPGA's data wire off. Feed that input random bytes without a pause for 5 minutes, at the speed of the wire, from a 3.3 V serial adapter | A beacon still comes every 10 seconds, no restart. The logger may switch the FPGA off and on meanwhile. With the FPGA back on its wire, its packets are on the card again |
| 15 | Let the logger switch the FPGA off and on ten times, with its data wire and the GPS pulse wire connected. An FPGA file that stops sending one minute after its start makes the logger do that. Measure the FPGA board's 3.3 V and 1.2 V during the half second. Repeat without the data wire, without the pulse wire, and once cold | Both below 0.3 V before the power returns (proposed), and the packet count begins at 0 every time. Those two wires may feed the FPGA while it is off, by up to 0.25 mA through the data wire on paper, and it may then not load its file again. If it fails, the program drops the data wire's pull-up during the cut |

## T8. GPS and clock

- **Need:** GPS with a view of the sky, FPGA, logger, 1 hour or more.
- **Do:** check the maker's document for balloon mode and its height limit. Run for an hour. Then take the GPS power for 2 minutes and give it back.

| Limit | Pass |
|---|---|
| GPS inside the closed boxes, lying over the cells as in flight, against the same hour in the open | Signal at most 3 dB weaker, ruled 2026-12-27. If it fails, the GPS gets another place. No satellite dropouts (proposed) |
| Height limit in the maker's document, in balloon mode | Above 18 km. Note the page |
| Clock records in one hour | None dropped |
| After the power loss (proposed) | Balloon mode is confirmed again, and the pulse is back |

## T9. Cut-downs

- **Need:** both units, flight cells, flight cord, a weight equal to the load below it. Keep hands and faces away from the wire.
- **Do:** test each unit with the other one switched off.

| Limit | Pass |
|---|---|
| Each unit | 3 cuts out of 3 |
| Of those three | At least one with a slack cord, as after a burst, and at least one in T2 at −78 °C, on cells at that temperature |
| Rigging | As in flight: both units, ring, knots and tape in place. The cut end runs out through the ring each time, and both units stay below. Each unit also with only a light weight on the ring, as after the burst, and at least one of these cold. If the end catches even once, the rigging is rejected. Look at the melted end after each cut, and measure it if it is wider than the cord. Gate G1 asks for this |
| Timer, home-made unit (proposed) | Cuts within 5% of the time set |
| Settings, bought unit (proposed) | The copy in its log is the file that was meant, and the log has no error |
| Arming, bought unit (proposed) | With the flight file, and minutes short enough to run out, it does not cut on the ground |
| Cut after the burst, bought unit (proposed) | In the chamber of T3, with the flight file and a lamp or resistor in place of its wires: nothing while the air is pumped out, and it fires while the air comes back in at more than 5 Pa per second |

**The bought unit's clock starts at its first GPS fix.** Indoors it may never start. So let it get its fix outdoors, wait for the tune that means "GPS fix, ready", and only then put it into the cold box. The cuts here need a test file without the arming pressure. Afterwards put the flight file back and check it in the log again. It has no off switch: take a cell out.

## T1. 24 hours on the bench

- **Need:** full payload, ground station, and a bench supply so that the flight cells stay fresh.
- **Do:** start the receiver first, then the payload. Leave them for 24 hours. Then run `bench.py`, and `python analysis/bench_clock.py FOLDER` on the folder with the card's files.
- **Watch the bill:** with the satellite program and airtime on, 24 hours sends about 130 paid messages. Leave the modem out and test it in T7.

| Limit | Pass |
|---|---|
| Beacons heard | At least 99%. That is at most 86 lost of 8,640 |
| Damaged beacons accepted | None |
| Restarts | None: `bench.py` shows 1 start |
| Heard, but not on the card (proposed) | None. `bench.py` compares every field, not only the number |
| Clock packets on the card | `bench_clock.py` says PASS, ruled 2026-12-28: no number missing, one start of the FPGA, and the newest packet that each beacon names is on the card. "NO FPGA DATA" is a fault of its own: check the wire and the version of the logger's program |

## V. Shaking by hand (proposed)

- **Do:** close the payload, running on cells. One person holds it firmly and shakes it for one minute in each of three directions: up and down, left and right, forward and back.

| Limit | Pass |
|---|---|
| Restarts | None |
| Beacons and packets on the card | Without a break |
| Afterwards, box open | No plug, cell or board has moved |

This finds loose plugs and cells. It proves no level of vibration: NASA's [standard](https://standards.nasa.gov/standard/GSFC/GSFC-STD-7000) asks for a shaker table and defined levels. After a small repair one direction is enough.

## T2. Cold

- **Need:** foam box with dry ice, the closed payload, thermometers rated for −80 °C on the cells, on the FPGA's crystal and in the outer box. A watt-hour meter in the battery wire: the logger measures no current. **No meter, no result.** The main string (about 9 to 15 V) and the heater's string (about 3 to 7 V) each get a meter, in the same run. The candidates are two INA228 boards (`PARTS_LIST.md`). Nothing is ordered before funding.
- **Cells:** 8 for the main string and 4 for the heater, all new and of the flight type. The stuck-heater run takes 4 more. That is 16, two packs.
- **First, the ground hold:** hand warmers active in the closed inner box at room temperature, for the whole wait before launch (1 hour in the plan). Measure the hottest cell and the hottest air in the box, with the electronics running. Stop at 60 °C. Afterwards look for water on the boards: warmers give it off, and it has shorted electronics on another flight.
- **Do:** cool in steps to −78 °C. Stay there for at least 2 hours. Then go on until both strings are empty, with the heater working from its own flight cells, wired as in flight.
- **Same box:** both cut-downs (T9), the camera and the backup tracker.
- **Hand warmers and heater:** one run with each, because this test decides which one leads.

| Limit | Pass |
|---|---|
| Time at the coldest point | At least 2 hours, beacons and clock records without a break |
| Clock packets on the card | `bench_clock.py` says PASS, as in T1 |
| Restarts | None |
| Coldest cell | Never below −30 °C. If the design cannot hold that, the design changes, not the number |
| Hottest cell | Never above 60 °C, the maker's limit, also in the ground hold |
| Energy until empty, main string of 8 cells at −30 °C | At least 11.4 Wh, measured. Below 7.6 Wh it cannot fly |
| Energy until empty, heater string of 4 cells at −30 °C | At least 11.3 Wh, measured. Below 7.5 Wh it cannot fly |
| Hottest air in the closed inner box, ground hold | Written down. Proposed limit: 55 °C (`THIN_AIR.md`) |
| Lowest pack voltage while a radio sends (proposed) | At least 5.9 V, on the meter. The logger misses short dips |
| Logger's temperature against the crystal's | No reading more than 2 °C from the line, from at least 10 readings over at least 30 °C. Ruled 2026-12-28, see below |
| Camera | Runs at 1080p from a full battery until it stops by itself. Write down for how long. At least 60 minutes without a gap (proposed). The filming plan is written from this figure (`PART_LIMITS.md`, point 5) |
| Backup tracker | Reports its place outdoors afterwards, once upright and once on its side |

**Heater control on trial:** the alarm output of the outside-probe board may switch the heater here, if its idle state has been measured first and a separate cut-off is fitted. The board senses its own temperature, so it has to sit against the pack while its wire still measures the outside air. It gets the job only if the cells stay at −30 °C or above.

**Heater stuck on, a run of its own:** bridge the heater's switches so that nothing can turn it off. Start warm, with the box closed. The thermal cut-off must open before the hottest cell reaches 60 °C, and someone must see it open. That is the first of the two limits. The second is the heater's own cells: bridge the cut-off too and repeat in the cold. The heater must stop once its four cells are empty, and the main string must keep the logger and the modem running after that. Watch both happen. Stay with it, and stop at 60 °C on any cell or 70 °C on a pad.

**Damp air, a short run of its own (proposed), after the energy has been measured:** cool the running box, then carry it into warm, damp air for 30 minutes, for example a bathroom after a hot shower. The dry ice stays outside. Pass: no restart, no break in the beacons. Then open it and photograph any water on the boards.

**The logger's temperature against the crystal's.** The clock result is drawn over a temperature, and in flight only the logger's own chip gives one. So tape a thermometer to the part that makes the FPGA's clock. On the iCEBreaker that is U7, the five-legged part marked 12 MHz in the drawing. These sheets call it the crystal. Read it every 5 minutes while it gets colder and also, if the payload still runs, while it warms up again. Write each reading down as minutes since the payload was switched on, and degrees, in a file with the first line `minutes,celsius`. Then run `python analysis/bench_clock.py FOLDER --crystal READINGS.csv`.

- It lays a straight line through crystal against logger. A steady difference is no fault, because the line takes it out. A crystal that lags behind the logger, or jumps, is one.
- **Why 2 °C (ruled 2026-12-28, the reason is [estimated]).** U7 is most likely a silicon clock of ±25 ppm from −40 to 85 °C ([PART_LIMITS.md](PART_LIMITS.md)). If its error ran evenly from one end to the other, 2 °C would be 0.8 ppm. It can be steeper in places, and its maker does not say how much. For the quartz crystal of the UPduino, our fallback, 2 °C are up to 3.4 ppm at −40 °C. The ruling asks for the limit to be worked out again if the part's real rating is not ±50 ppm. Worked out for ±25 ppm: 2 °C are then worth less than for the quartz crystal it was ruled for, so the limit stays.
- **So let T2 measure it.** With the GPS pulse in the same run, the program prints how fast the clock changed for each degree and what 2 °C are worth. If that is more than 3.4 ppm, the 2 °C are too loose.
- If it fails, the drift chart may not be drawn over the logger's temperature. The FPGA's crystal then needs a sensor of its own, or the chart says how far off its temperatures can be.
- The FPGA must not start again during the run. The program uses only the readings from before that.

## T3. Thin air

- **Need:** a vacuum chamber that is made for this, at a makerspace or college. Never use a glass jar that is not rated for vacuum: it can burst inwards.
- **Do:** pump down to about 1 kPa with the payload running. Stay 30 minutes (proposed). Let the air back in slowly.
- **Load both bays to their cap** with a 10 ohm, 5 W resistor each, for the whole 30 minutes (proposed). Without that, the hottest part of the box is never tested. Tape a thermometer to the converter that feeds them, and one to a converter in the inner box. Keep the resistors off the foam: each makes 2.5 W.

| Limit | Pass |
|---|---|
| Parts | None failed or damaged |
| Afterwards | GPS and radio still work |
| During it (proposed) | Beacons on the card without a break |
| Voltage converters (proposed) | Board at 74 °C or below, the limit of the foam near it. Write down the highest. Calculated for a room at 20 °C: about 53 °C with the plate of `THIN_AIR.md`, far too hot without plate and long wires |

No chamber: write down that the test was not done. A paper review is not a pass, and the gate needs a written waiver.

## T4. Drop

- **Do:** drop the gondola with dummy weights from 3 m onto hard ground, three times: flat, on an edge, on a corner. Put 225 g of dummy weight in each bay. That hits at 7.7 m/s. Then drop the real electronics once, with the backup tracker in its place. One more drop with dummy weights straight out of the dry ice (proposed), on the day of T2: a crack there is a reason to look again, not a fail.

| Limit | Pass |
|---|---|
| Structure and batteries | Intact, nothing has moved. After the flat drop look at the floor under the bays |
| Camera's plate and its rods, on the box in every drop (proposed) | They may break, but the wall behind them stays whole and no piece comes loose |
| Height for the real electronics (proposed) | At least 1.3 m, which hits at 5 m/s |
| Afterwards | One hour of T1 passes, and the cut-down's pin wire is whole |
| Backup tracker (proposed) | Reports its place outdoors afterwards, with the box as it fell, on each side and upside down |

**Where the 0.066 N m comes from.** Each rod of plate S1 goes through 20 mm of foam (`DESIGN_BLUEPRINTS.md` section 1.2). A rigid 6 mm pin that tilts in that wall yields the foam at M = P × d × t² / 4. At 100 kPa [assumed, typical of light foam] that is 0.060 N m. The 55 g plate on two 250 mm arms hangs at 0.067 N m on each rod, written about 0.066, already above that limit, so foam alone cannot hold it. Half of a 40 × 60 mm plywood face at the same pressure, as a couple across the wall, holds 2.4 N m. The 40 mm side runs across the south face so that panel K1 (6 in, long side level) still has 4 mm to spare. 25 psi foam (172 kPa, FOAMULAR 250 page 1) is 0.069 N m elastic, still about the hanging load. Paper estimate: nothing has been hung. Reproduce with `python analysis/rod_load.py`.

<!-- table: python analysis/rod_load.py --write -->

| Case | Moment |
|---|---:|
| Hanging still, 55 g on two 250 mm arms | 0.067 N m |
| Foam around a 6 mm rod, 100 kPa [assumed] | 0.060 N m |
| Foam around a 6 mm rod, 25 psi elastic | 0.069 N m |
| 40 × 60 mm plywood both faces, 100 kPa [assumed] | 2.4 N m |

| Fit on the south face | |
|---|---:|
| K1, 6 in wide, long side level | 152 mm |
| Spare each side of a 40 mm patch | 4 mm |

<!-- end of table -->

**Where the height comes from.** A drop from rest with no drag [assumed] hits at √(2gh), so the height is v² / (2g). g is 9.80665 m/s² (`analysis/flight_budget.py`). The height is that of 5 m/s, the landing *limit* of section 6.5: 1.27 m, rounded up to 1.3 m. The landing on paper is softer. This drop puts 450 g in the bays, as flight 1 does. The paper landing of that case on a 35 °C day at 1,500 m, with the heavier cut-downs and the reflector, is 4.60 m/s [estimated, FLIGHT_BUDGET.md section 2, the landing that decides]. That is 1.08 m. Drag over a metre is left out: the box without a parachute falls at about 21 m/s [estimated], so at 4.6 m/s drag is a few percent of its weight [assumed]. Reproduce with `python analysis/drop_height.py`.

<!-- table: python analysis/drop_height.py --write -->

| Case | Landing speed | Drop from rest |
|---|---|---:|
| Design, full bays, sea level | 4.2 m/s | 0.90 m |
| Design, full bays, 1,500 m | 4.5 m/s | 1.03 m |
| Flight 1, 35 °C at 1,500 m | 4.60 m/s | 1.08 m |
| 5 m/s limit | 5.0 m/s | 1.27 m |

<!-- end of table -->

Every speed in that table is [estimated] except the 5 m/s limit, which is the mission target. The first two rows are FLIGHT_BUDGET.md section 1, rounded as that table is. The third is the landing that decides on paper. The real electronics fall from the last row's height and not from the third's: every mass and the parachute's drag are still estimates, and the wind adds to the speed. A set that only survives the landing we expect has nothing to spare.

**The flat drop may be the hardest one (proposed, [estimated]).** The base is large and stiff for so light a box. Without feet the foam would hardly give way, and the bays on that floor could feel up to about 920 times their weight for an instant. So the box has four foam feet (`DESIGN_BLUEPRINTS.md` section 1.2). By calculation they bring it down to about 100 times at 5 m/s. From 3 m they may be crushed flat, so use new feet for each drop from that height and measure how far the old ones were crushed. Look at the inner box too: it stands on two short strips and must still be level. Look also at the slit in the south strip that holds the converter's plate.

Check the cells for dents before touching anything else.

## T5. Parachute

- **Need:** the train as it will fly, with 450 g in the bays (2.26 kg [estimated]; use the weight from W), a legal high place with nobody below, two marks 10 m apart near the ground, a phone on a tripod at 60 frames a second or more. No wind.
- **Hang it as it will fly:** both cut-downs, or dummies of the same size and weight, on their lines above the parachute, with the cords that stay on after a cut.
- **Start from rest:** let the whole train hang still from its top, then cut it loose above the parachute. Film the first seconds from below as well. In flight the stretched lines spring back, and the box falls a little before the parachute fills.
- **Do:** drop it three times from high enough that it falls steadily well before the first mark. Time it between the marks in the film.

| Test place | Pass: fall at most | Expected | Full bays again at |
|---:|---:|---:|---:|
| Sea level | 4.42 m/s | 4.06 m/s | 3.63 m/s |
| 500 m | 4.52 m/s | 4.16 m/s | 3.72 m/s |
| 1,000 m | 4.64 m/s | 4.26 m/s | 3.81 m/s |
| 1,500 m | 4.75 m/s | 4.37 m/s | 3.91 m/s |

**Where the limit comes from.** The landing limit is 5 m/s at 1,500 m on a 35 °C day. Air at that height is thinner, and warm air is thinner still: 5 ÷ 1.052 = 4.75 m/s there in standard air (6 °C), and 4.75 × √(1.058 ÷ 1.225) = 4.42 m/s at sea level. An earlier proposal of 4.6 m/s at sea level left out the heat. The table assumes standard air at the test place.

**Why 450 g.** With full bays (2.71 kg) the paper landing in that hot case is 5.03 m/s, which misses the limit, and the maker's ratings scatter by up to 7%. With 450 g it is 4.60 m/s, or 4.92 m/s if the parachute is 7% worse.

**The last column** decides about full bays. If all three drops are at or below it, the full train would land with at least 10% to spare, and the 450 g limit ends without a new decision. On paper the parachute does not get there, so plan with 450 g.

Pass: 3 out of 3 at or below the limit, steady, no tangled lines. No line loops over the canopy, and no cut-down or cord touches it. Then once more with a strip of old latex tied on above the cut-downs, as after a burst (proposed). If something catches, make those lines shorter and start again. Each film frame is worth about 1% of the speed, so a result within 2% of the limit does not count as a pass.

## T7. Satellite messages

- **Need:** an airtime plan, a view of the sky, `ground/inbox.py` running.
- **Do:** send for at least one hour, about 12 messages. Switch the radio ground station off for 15 minutes in the middle.

| Limit | Pass |
|---|---|
| Messages | Every one that the modem reports as sent is in the inbox |
| Delay | Half of them within 5 minutes |
| With the radio station off (proposed, in addition to the flight) | Messages keep coming |

## T6. Radio range

- **Needs an approved radio first.**
- **Do:** payload on a high place, ground station 1, 3 and 10 km away with a clear view. Record signal strength and SNR at each. Then add attenuators in the receiver's cable until packets are lost: that measures what was left over.

| Limit | Pass |
|---|---|
| At 10 km | Packets are decoded |
| Left over at 10 km | At least 20 dB, which is the step from 10 to 100 km. Expected about 37 dB without the ground's effect |

**The radio's bridge, first, on the bench and without an antenna.** The plan since 2026-12-28 is a Wio-SX1262-1W module behind an I2C-to-SPI bridge on the Qwiic wires ([RADIO_CONNECTION.md](RADIO_CONNECTION.md)). Whatever sends goes into a dummy load, by the rules for bench work.

| Limit | Pass |
|---|---|
| The radio code through the bridge | `radio.c`, unchanged, resets the chip before every beacon, and reads back what it wrote |
| A bridge that hangs, with each data wire held down in turn | GPS, sensors and satellite modem answer again once the logger has switched the Qwiic power off and on (failure row L2). A bridge that stays shorted keeps them all down: write that down |
| The bridge's supply while the logger has the Qwiic power off, with the radio module connected and on its own supply (proposed) | Below 0.3 V. If the module feeds the bridge through the SPI or control wires, a hung bridge never restarts |
| The voltage that chip pin DIO3 gives the module's clock, before the power row below | The data sheet allows 1.7 to 3.3 V and names no single value. The same pin switches the amplifier on, so write down a voltage at which both work, warm and at the box's coldest |
| The module's power, into a dummy load that takes 1 W, starting at chip setting -2 and going up one step at a time | Write down the setting that gives 17 dBm out of the module, and its current. The [data sheet](https://files.seeedstudio.com/products/100013283/src/Wio-SX1262-1W%20Wireless%20Module%20Datasheet.pdf) (figures 6 and 7) shows 16.5 dBm at -2 and about 17.4 at -1, with about 0.23 to 0.25 A at 5 V. Never above 12, and never without a load: both can break the module |

## A. All radios on, outdoors (second part of T6)

- **Needs approval for transmitters side by side.**
- **Do:** close the payload as for flight. Everything on for one hour under open sky: GPS, radio, satellite modem, backup tracker, camera.
- **With both cut-downs beside it (proposed):** switched on, their timers running and set for much later. In place of each hot wire sits a resistor or a lamp, so that nothing can burn.

| Limit | Pass |
|---|---|
| GPS position | In every beacon after the first fix |
| Restarts | None |
| Beacons heard | At least 99% |
| Satellite modem and tracker | Both report |
| Cut-downs (proposed) | Neither one fires, restarts or loses its time |

## T10. Dress rehearsal

- **Do:** the whole launch day with the real crew and `ground/countdown.py`, without releasing a balloon. Then drive to a made-up landing place.

| Limit | Pass |
|---|---|
| Checklist | No open red items |
| Fill and release steps | Three times by the helpers who will do it, with a weight in place of the balloon's pull |
| Stop call (proposed) | One helper calls STOP once, at a moment that nobody else knows. Everybody stops, and the steps of the stop list in `MISSION_PLAN.md` section 4.3 are done |
| A wait that gets too long (proposed) | The bought cut-down is switched off by taking a cell out, and started again |
| Contact at home | Reached |
| Every link | Checked |
| How far the box can be seen (proposed) | Lay box and parachute on ground like that of the landing area. Walk away until they are lost from sight, on several sides, and write the distances down |
| One full-length run, before the practice day (proposed) | About 3.7 hours with the real boards, card, receiver and satellite modem. `ground/score.py` then judges the flight from the files of that run, and nobody corrects a file by hand |
| Figures on the screen (proposed) | Packets received and longest gap agree with a count by hand |
