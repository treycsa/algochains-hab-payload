# Which test shows that each requirement is met

Paper study, 2026-12-27. No flight hardware has been bought, built or tested, and none of the tests T1 to T10 has been run. Every figure is **[estimated]** unless it says otherwise.

This table takes every requirement in [MISSION_PLAN.md](MISSION_PLAN.md) and asks one question: if all planned tests pass, do we know that it is met? The proposed fixes are not decided. The mission plan is unchanged.

## Result

| | Requirements |
|---|---:|
| The planned test would show it | 18 |
| The test can pass and the requirement still fail | 9 |
| No test in the plan | 6 |
| At odds with the rest of the plan | 4 |
| **All** | **37** |

## Decide first

**1. Two radio targets clash with the satellite target.** Section 3.2 asks for 15 minutes with the radio ground station off. Section 3.1 asks for 90% of packets on the way up and no gap over 5 minutes above 25 km.

- The climb takes about 103 minutes. With 15 of them silent, even a perfect radio reaches only 85%.
- On the way down it could still fit: at most 90% of the whole flight, against a limit of 80%. But then the main link is off while the landing place is being tracked.
- **Proposal:** do the 15 minutes on the ground, in T7. It shows the same thing and costs nothing.

**2. Most flights cannot meet the 100 km radio target.** The balloon usually does not go that far.

- Of 600 simulated flights from May to September, 89 landed 100 km or more from the launch point (15%). In the other months it was 521 of 840 (62%). These are the flights in [DRIFT_STUDY.md](DRIFT_STUDY.md), all six areas together. The areas share the same weather, so they are fewer separate cases than they seem.
- This counts the landing place. A balloon that flies out and comes back can be further away on the way, so the real share can be higher. It also assumes that the ground station is at the launch point.
- As it stands, a perfect summer flight would probably miss "full success".
- **Proposal:** accept the greatest distance flown, if the measured signal there has enough to spare for 100 km. From 60 km that is 4.4 dB more, by free-space loss.

**3. Three tests need a number or a correction before anyone runs them.**

- **T5, parachute:** the air is thinner at a high landing place. A parachute that just passes at 5.0 m/s at sea level lands at 5.4 m/s at 1,500 m. Tested at sea level, the limit is 4.6 m/s.
- **T6, radio range:** it asks for "margin" at 10 km. To stand for 100 km that is at least 20 dB.
- **T2, cold:** it runs 2 hours at the coldest point, but the power budget is for 6 hours. Count the watt-hours until the pack is empty. The limit is 22.1 Wh, from [POWER_HEATING_BUDGET.md](POWER_HEATING_BUDGET.md).

**4. Six things that nobody tests.** Four are cheap to add: weigh everything against the legal limits, pull the cord until it parts, and put the camera and the backup tracker in the cold box during T2. The fifth is an hour outdoors with all radios on, which has to wait for an approved radio. The sixth, a command sent up to the balloon, can be left out of flight 1.

## A fault in how packets are counted

`ground/stats.py` works out losses from the counters of the packets that arrived. Packets sent before the first one heard, or after the last one, are not counted. In a check with 100 beacons of which the last 50 were never heard, it reported 100% received. The dashboard is fine as a live view, but the final figure has to use the card's counter.

## How to read the table

- **Shown by:** T1 to T10 are the tests in section 8 of the plan. "Flight" means that only the flight can show it. "Check" means that someone looks at it for a gate.
- **Evidence today** uses the words of [FAILURE_MODES.md](FAILURE_MODES.md): none, software gap, paper, compiled, software. "Software" means that the computer part passed its tests. It has not run on a board.
- **At odds with the rest of the plan** includes the 100 km target, which is at odds with how far the wind carries the balloon.

The table comes from `analysis/requirements.csv`, which also names the software tests behind each entry. Edit the file, not the table. A test checks that every section, planned test and software test named there exists, and that every planned test is used.

<!-- table: python analysis/requirements.py --write -->

### At odds with the rest of the plan (4)

| # | Plan section | Requirement | Shown by | Evidence today | Gap | Proposed fix |
|---|---|---|---|---|---|---|
| RQ1 | 3.1 | At least 90% of radio packets received on the way up, and 80% over the whole flight | T1, Flight | none | RQ9 switches the ground radio off for 15 minutes. On the way up that caps this at 85%, even with a perfect radio. The dashboard gives one figure for the whole flight and does not count beacons sent after the last one heard. The flight program has no long-range radio yet | Move RQ9 to T7. Count from the card's beacon counter after the flight, climb and fall apart |
| RQ2 | 3.1 | A packet decoded at 100 km or more | T6, Flight | paper | Only 89 of 600 simulated May to September flights landed 100 km or more from the launch point, so most flights cannot meet this however good the radio is. T6 asks for margin at 10 km without a number. No program works out the distance to the ground station | Accept the greatest distance flown, if the measured signal has enough to spare for 100 km. Give T6 a number: at least 20 dB to spare at 10 km |
| RQ4 | 3.1 | No gap over 5 minutes in the radio packets above 25 km | Flight | none | RQ9 breaks this if its 15 minutes fall above 25 km. The dashboard's longest gap is for the whole flight, not for above 25 km | Move RQ9 to T7. Work out the gap above 25 km separately |
| RQ9 | 3.2 | Satellite messages keep coming with the radio ground station off for 15 minutes | T7, Flight | none | On the way up it breaks RQ1, and above 25 km also RQ4. On the way down it silences the main link just when the landing place is being tracked | Do it in T7, on the ground, for 15 minutes or more. The two paths share nothing on the ground |

### No test in the plan (6)

| # | Plan section | Requirement | Shown by | Evidence today | Gap | Proposed fix |
|---|---|---|---|---|---|---|
| RQ5 | 3.1 | Stretch: one command sent up and acknowledged | - | none | The flight program has no code that listens, and the ground receiver refuses to transmit on purpose | Leave it out of flight 1 |
| RQ22 | 4.1 | The camera films the flight | - | none | No test includes the camera. It is rated to -10 C, and its running time in the cold is unknown | Run it inside the box in T2, from full, and note when it stops. A normal flight is about 2.6 h, plus the time before launch |
| RQ23 | 4.1 | A backup tracker reports the landing place by itself | - | none | No test includes the tracker. Gate G1 only looks at it on the morning of the flight. It is rated to -30 C and 6 500 m | Leave it in the T2 box. Pass if it then reports its place outdoors, once upright and once on its side |
| RQ24 | 4.1 | GPS, both radio links and the tracker work at the same time | - | none | T1 is indoors without a view of the sky and T7 tests the modem alone. Nothing shows that one transmitter does not disturb the GPS or restart the logger | One hour outdoors with the full payload closed and everything on. Pass: GPS never lost, no restarts, 99% of beacons received |
| RQ28 | 6.1 | Package under 6 lb, all under 12 lb, and at most 3 oz per square inch | - | paper | Every mass is an estimate. Weighing is a build step, but no test or gate has a limit for it | Weigh the closed gondola and the whole train before T4. Write both down with the smallest face |
| RQ29 | 6.1 | The cord parts below 50 lb of pull | - | none | The cord is not chosen. If it is stronger, the balloon rules in Part 101 may apply to the whole flight | Pull three samples, with their knots, until they part. Pass if all part below 50 lb and above the load in flight |

### The test can pass and the requirement still fail (9)

| # | Plan section | Requirement | Shown by | Evidence today | Gap | Proposed fix |
|---|---|---|---|---|---|---|
| RQ11 | 3.3 | Each clock reading has a temperature with it | T2, Flight | compiled | The temperature is that of the logger's own chip, not of the FPGA's crystal, and it is only a rough reading. T2 does not compare the two | In T2 tape a thermometer to the FPGA's crystal and record the difference |
| RQ18 | 4.1 | Two independent cut-downs, and either one can end the flight | T9 | software | T9 asks for 3 cuts, without saying of which unit, and on the bench at room temperature. The units have to cut in the cold | Three cuts for each unit, at least one each at -78 C on flight cells, with the other unit switched off |
| RQ19 | 4.1 | A cut-down releases the torn balloon after burst | T9 | paper | T9 cuts a cord under a steady load. After a burst the cord is slack, and nothing pulls it apart | Do one of the T9 cuts for each unit with a slack cord |
| RQ20 | 4.1 | Batteries last the flight with at least 50% to spare | T2 | paper | T2 runs 2 hours at the coldest point, and the power budget is for 6 hours. The battery cold load test in the week plan has no number and no pass limit | Count watt-hours in T2, with the heater on, until the pack is empty. Pass at 22.1 Wh or more |
| RQ21 | 4.1 | The card holds everything sent and every clock packet | T1, T2 | compiled | T1 passes on what the ground receives. Nobody has to open the card | Add to T1: every beacon received is on the card with the same bytes |
| RQ25 | 4.2 | The live screen shows the link against its limits | T10 | software gap | The screen has the 80% and 5 minute limits, but not the 90% limit for the climb, the gap above 25 km alone, or the distance. T10 does not ask anyone to check its figures | Use the made-up flight in T10 and check the figures on the screen by hand |
| RQ32 | 6.5 | Lands at 5 m/s or less | T5 | paper | The air is thinner at a high landing place. A parachute that just passes at 5.0 m/s at sea level lands at 5.4 m/s at 1 500 m | Correct for the height of the test place. At sea level the limit is 4.6 m/s, for a landing at 1 500 m |
| RQ35 | 8 | Works in thin air | T3 | none | T3 only asks that it works afterwards. Without a chamber it becomes a review on paper. Thin air carries less heat away, so a converter can overheat | Keep it running during T3 and read its beacons through the glass or from the card. Record the converter's temperature |
| RQ36 | 8 | Survives the landing | T4 | none | The dummy falls 3 m, which is 7.7 m/s and enough. The real electronics fall from a "reduced height" that has no number | Drop the real set from at least 1.3 m. That is 5 m/s |

### The planned test would show it (18)

| # | Plan section | Requirement | Shown by | Evidence today | Gap | Proposed fix |
|---|---|---|---|---|---|---|
| RQ3 | 3.1 | Every accepted packet passes its checksum | T1, Flight | software | - | - |
| RQ6 | 3.2 | At least 10 satellite messages, one of them from above 25 km | T7, Flight | software | T7 sends from the ground only. The schedule gives about 36 tries in a normal flight, so 10 leaves room for failures | - |
| RQ7 | 3.2 | Half of the satellite messages arrive within 5 minutes | T7, Flight | software | - | - |
| RQ8 | 3.4 | After the flight, the card and ground logs are compared with every limit in section 3 | Flight | none | No program on main does this yet | The flight scorer that another session has should take its limits from this table |
| RQ10 | 3.3 | Clock compared with GPS time for at least 90% of the flight | T8, Flight | software | - | - |
| RQ12 | 3.4 | Reach 30 km | Flight | paper | The model gives 77% with full bays and 91% with empty ones, so a full success is not certain even if everything works | Decide how much to carry with this in mind |
| RQ13 | 3.4 | Payload recovered with its log intact | T4, T5, T10, Flight | compiled | - | - |
| RQ14 | 2.1 | Flight board and ground twin run the same logic and packet format | Check | software | The ground twin's design has never been built into a file for its board | Build it before T1 |
| RQ15 | 2 | The Nexys board never flies | Check | paper | - | - |
| RQ16 | 2 | Nothing is bought before the full amount is raised | Check | paper | - | - |
| RQ17 | 4.1 | GPS keeps reporting above 18 km | T8 | software | T8 accepts the maker's documents, so the first real proof is the flight | - |
| RQ26 | 4.3 | Flight Director and a helper on site, inside the wind limits | T10 | paper | - | - |
| RQ27 | 5 | The forecast landing is inside the distance limit | Check | software | - | - |
| RQ30 | 6.1 | Notice to the FAA, airspace and land checks done | Check | paper | - | - |
| RQ31 | 6.2 | Every transmitter is approved, also for use next to the others | Check | none | No long-range radio is cleared, so T1, T2, T6 and the outdoor test cannot use the antenna yet | Until then run T1 with a cable and attenuators in place of the antennas |
| RQ33 | 6.5 | Lithium cells handled and carried safely | T10 | paper | - | - |
| RQ34 | 8 | Works in the cold of the flight | T2 | paper | The heater still has no thermostat and no cut-off (P3 and P4 in the failure table) | - |
| RQ37 | 11 | Every test and every claim is on video with its data | T10 | paper | - | - |

<!-- end of table -->
