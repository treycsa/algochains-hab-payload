# Which test shows that each requirement is met

Paper study, 2026-12-27. No flight hardware has been bought, built or tested, and none of the tests T1 to T10 has been run. Every figure is **[estimated]** unless it says otherwise.

This table takes every requirement in [MISSION_PLAN.md](MISSION_PLAN.md) and asks one question: if all planned tests pass, do we know that it is met? The big gaps were decided on 2026-12-27 and are now in the mission plan. The "Proposed fix" column holds what is still open.

## Result

| | Requirements |
|---|---:|
| The planned test would show it | 31 |
| The test can pass and the requirement still fail | 6 |
| No test in the plan | 1 |
| At odds with the rest of the plan | 0 |
| **All** | **38** |

The sheets for running the tests, with the proposed limits, are in [BENCH_TESTS.md](BENCH_TESTS.md).

**Settled since the first version:** the 15 minutes with the radio station off clashed with the radio targets on the way up and above 25 km. The mission plan now puts them in the fall below 25 km. That fits: at most 90% of all packets can then arrive, against a limit of 80%. The cost is that the main link is off for a third of that fall, while the landing place is being tracked.

## Decided on 2026-12-27

| Point | Decision |
|---|---|
| 100 km radio target | Replaced by the greatest distance flown, if the signal there has enough to spare for 100 km. From 60 km that is 4.4 dB, by free-space loss. Of 600 simulated flights from May to September only 89 landed 100 km or more away (15%), in the other months 521 of 840 (62%). See [DRIFT_STUDY.md](DRIFT_STUDY.md). The six areas share the same weather, so they are fewer separate cases than they seem |
| 90% of packets in the climb, 80% in the whole flight | Unchanged |
| Load of flight 1 | At most 450 g in the bays, until T5 has measured the parachute |
| T5, parachute | The limit is for a landing at 1,500 m on a 35 °C day. That is 4.42 m/s at sea level |
| T6, radio range | At least 20 dB to spare at 10 km. Then an hour outdoors with all radios on, once a radio is approved |
| T2, cold | Energy measured for each string: main at least 10.8 Wh, heater at least 11.3 Wh, with the cells never below −30 °C. Camera and backup tracker in the same box. Hand warmers stay in the inner box, and a ground hold measures how hot they make the cells |
| T9, cut-downs | Three cuts for each unit, one at −78 °C and one with a slack cord |
| Weighing and cord | Added to T4 |
| A command sent up | Not on flight 1 |

**Still missing:** a watt-hour meter for T2. The logger measures no current.

## A fault in how packets are counted

`ground/stats.py` works out losses from the counters of the packets that arrived. Packets sent before the first one heard, or after the last one, are not counted. In a check with 100 beacons of which the last 50 were never heard, it reported 100% received. The dashboard is fine as a live view, but the final figure has to use the card's counter. `ground/bench.py` does that for the bench tests, and `ground/score.py` for the flight.

## How to read the table

- **Shown by:** T1 to T10 are the tests in section 8 of the plan. "Flight" means that only the flight can show it. "Check" means that someone looks at it for a gate.
- **Evidence today** uses the words of [FAILURE_MODES.md](FAILURE_MODES.md): none, software gap, paper, compiled, software. "Software" means that the computer part passed its tests. It has not run on a board.

The table comes from `analysis/requirements.csv`, which also names the software tests behind each entry. Edit the file, not the table. A test checks that every section, planned test and software test named there exists, and that every planned test is used.

<!-- table: python analysis/requirements.py --write -->

### No test in the plan (1)

| # | Plan section | Requirement | Shown by | Evidence today | Gap | Proposed fix |
|---|---|---|---|---|---|---|
| RQ5 | 3.1 | Stretch: one command sent up and acknowledged | - | none | Ruled out of flight 1. The flight program has no code that listens, and the ground receiver refuses to transmit on purpose | Decide again for a later flight |

### The test can pass and the requirement still fail (6)

| # | Plan section | Requirement | Shown by | Evidence today | Gap | Proposed fix |
|---|---|---|---|---|---|---|
| RQ11 | 3.3 | Each clock reading has a temperature with it | T2, Flight | compiled | The temperature is that of the logger's own chip, not of the FPGA's clock part, and it is only a rough reading. T2 now compares the two, with a proposed limit | Rule on the limit of 2 C from the line. The mark on the clock part does not show its grade, so T2 has to show that it runs at -30 C |
| RQ21 | 4.1 | The card holds everything sent and every clock packet | T1, T2 | compiled | T1 and T2 now count the packets on the card, with proposed limits. Packets lost just before a new start of the FPGA do not show | Rule on the proposed rows of T1 and T2 |
| RQ25 | 4.2 | The live screen shows the link against its limits | T10 | software | It has only seen made-up flights. The plan does not ask anyone to check its figures in T10. The bench sheet proposes it | Accept the proposed limit: the figures on the screen agree with a count by hand |
| RQ35 | 8 | Works in thin air | T3 | paper | T3 only asks that it works afterwards. Without a chamber it becomes a review on paper. Thin air carries less heat away. On paper our own parts stay cool, but the converter of the bays overheats at full load without a small metal plate (THIN_AIR.md) | Keep it running during T3 and read its beacons through the glass or from the card. Load both bays to their cap and record the converter's temperature |
| RQ36 | 8 | Survives the landing | T4 | none | The dummy falls 3 m, which is 7.7 m/s and enough. The real electronics fall from a "reduced height" that has no number | Drop the real set from at least 1.3 m. That is 5 m/s |
| RQ38 | 4.1 | Everything from the parachute down to the box holds one that opens late | T4 | paper | T4 pulls one bridle leg with its knots and its mount or sling. The swivel and the parachute's lines rest on a maker's rating, and none is known for the lines | Ask the maker for the strength of the parachute's lines before buying it |

### The planned test would show it (31)

| # | Plan section | Requirement | Shown by | Evidence today | Gap | Proposed fix |
|---|---|---|---|---|---|---|
| RQ1 | 3.1 | At least 90% of radio packets received on the way up, and 80% over the whole flight | T1, Flight | none | The flight program has no long-range radio yet. The 15 silent minutes of RQ9 leave at most 90% of the whole flight, so the rest has to reach 89% | - |
| RQ2 | 3.1 | Greatest distance with a decoded packet, with enough signal there for 100 km | T6, Flight | paper | Only 89 of 600 simulated May to September flights landed 100 km or more from the launch point, so the distance itself is no longer the target. The signal to spare is the receiver chip's own estimate, and nobody has checked it | In T6 compare the chip's figure with the attenuators that are put in |
| RQ3 | 3.1 | Every accepted packet passes its checksum | T1, Flight | software | - | - |
| RQ4 | 3.1 | No gap over 5 minutes in the radio packets above 25 km | Flight | none | The flight program has no long-range radio yet | - |
| RQ6 | 3.2 | At least 10 satellite messages, one of them from above 25 km | T7, Flight | software | T7 sends from the ground only. The schedule gives about 36 tries in a normal flight, so 10 leaves room for failures | - |
| RQ7 | 3.2 | Half of the satellite messages arrive within 5 minutes | T7, Flight | software | - | - |
| RQ8 | 3.4 | After the flight, the card and ground logs are compared with every limit in section 3 | Flight | software | The flight scorer has only seen made-up flights | Score the logs of T10 with it |
| RQ9 | 3.2 | Satellite messages keep coming with the radio ground station off for 15 minutes | T7, Flight | software | The window now lies in the fall below 25 km, which lasts about 48 minutes. The main link is then off while the landing place is being tracked | Do it in T7 too, so that a flight that has to skip it still has a result |
| RQ10 | 3.3 | Clock compared with GPS time for at least 90% of the flight | T8, Flight | software | - | - |
| RQ12 | 3.4 | Reach 30 km | Flight | paper | The model gives 76% with full bays, 84% with 450 g and 90% with empty ones, before the heavier cut-downs and the reflector. A full success is not certain even if everything works | Flight 1 carries at most 450 g in the bays |
| RQ13 | 3.4 | Payload recovered with its log intact | T4, T5, T10, Flight | compiled | - | - |
| RQ14 | 2.1 | Flight board and ground twin run the same logic and packet format | Check | software | Built with free tools and proved the same as the source, on paper. No file has been loaded on its board, and the maker's tool has not confirmed the timing | Run build.tcl in Vivado, then load that file for T1 |
| RQ15 | 2 | The Nexys board never flies | Check | paper | - | - |
| RQ16 | 2 | Nothing is bought before the full amount is raised | Check | paper | - | - |
| RQ17 | 4.1 | GPS keeps reporting above 18 km | T8 | software | T8 accepts the maker's documents, so the first real proof is the flight | - |
| RQ18 | 4.1 | Two independent cut-downs, and either one can end the flight | T9 | software | - | - |
| RQ19 | 4.1 | A cut-down releases the torn balloon after burst | T9 | paper | - | - |
| RQ20 | 4.1 | Batteries last the flight with at least 50% to spare | T2 | paper | The logger measures no current. T2 needs a meter on the main string and on the heater string, and none is owned or bought. ground/meter.py records both, tested against simulated meters only. On paper the heater string has 54% to spare | Fund the two INA228 candidates and a Raspberry Pi to read them |
| RQ22 | 4.1 | The camera films the flight | T2 | none | Ruled: part of flight 1 is filmed. The camera is rated to -10 C, and its battery lasts 1 to 1.7 hours when warm. The burst comes after about 1.8 | Measure in T2 how long it films, then finish the filming plan |
| RQ23 | 4.1 | A backup tracker reports the landing place by itself | T2 | none | It is rated to -30 C and 6 500 m | - |
| RQ24 | 4.1 | GPS, both radio links and the tracker work at the same time | T6 | none | Waits for an approved long-range radio | - |
| RQ26 | 4.3 | Flight Director and a helper on site, inside the wind limits | T10 | paper | - | - |
| RQ27 | 5 | The forecast landing is inside the distance limit | Check | software | - | - |
| RQ28 | 6.1 | Package under 6 lb, all under 12 lb, and at most 3 oz per square inch | T4 | paper | Every mass is still an estimate | - |
| RQ29 | 6.1 | The weak link parts below 50 lb of pull | T4 | none | It is not chosen. If it is stronger, the balloon rules in Part 101 may apply to the whole flight | - |
| RQ30 | 6.1 | Notice to the FAA, airspace and land checks done | Check | paper | - | - |
| RQ31 | 6.2 | Every transmitter is approved, also for use next to the others | Check | none | No long-range radio is cleared, so T1, T2, T6 and the outdoor test cannot use the antenna yet | Until then run T1 with a cable and attenuators in place of the antennas |
| RQ32 | 6.5 | Lands at 5 m/s or less | T5 | paper | With full bays the expected landing on a 35 C day at 1 500 m is 5.03 m/s and misses the limit. With the 450 g limit of flight 1 it is 4.60 m/s | - |
| RQ33 | 6.5 | Lithium cells handled and carried safely | T10 | paper | - | - |
| RQ34 | 8 | Works in the cold of the flight | T2 | paper | The heater has its own cells on paper but still no thermostat and no cut-off (P3 and P4 in the failure table). The alarm output of the MCP9601 may be tried as thermostat on the bench only | It has to hold -30 C in T2 to earn the job |
| RQ37 | 11 | Every test and every claim is on video with its data | T10 | paper | - | - |

<!-- end of table -->
