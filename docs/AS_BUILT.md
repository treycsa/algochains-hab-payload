# As-built record

Written 2026-12-27. **Empty: nothing has been built.** This form holds what the payload really consists of. The design documents say what it should be. Without this record, a passed test says little, because nobody can show that the tested payload is the one that flies.

## How to use it

1. Copy this file for each payload and each flight, for example `as_built_flight1.md`. Fill the copy in with what is seen and weighed, never with what was planned.
2. **The filled copy is not published as it is.** The modem's and the tracker's numbers, account data and people's names stay out of the public folder. Weights, versions and test results may be published.
3. A change after a test gets a line in section 6. Rule 5 of [BENCH_TESTS.md](BENCH_TESTS.md) says what has to be tested again.
4. **An empty line counts as not done.** Gate G1 needs every line filled in, or waived in writing with the reason.
5. The person who checks a connector is not the one who made it, if two people are there. If one person does both, write that down.

| Payload | Flight | Record begun | Closed on | Closed by |
|---|---|---|---|---|
| | | | | |

## 1. Parts

Weigh each part alone. "Planned" is from the mass table in [DESIGN_BLUEPRINTS.md](DESIGN_BLUEPRINTS.md) section 2 and the layout in section 1.2, all [estimated].

| Part | Maker, exact type and revision | Serial or lot number | Planned g | Weighed g | Photo |
|---|---|---|---:|---:|---|
| Outer box with lid and tape | | - | 220 | | |
| Inner box with lid | | - | 59 | | |
| Flight FPGA board: iCEBreaker or UPduino | | | 30 | | |
| Logger, with memory card | | | 20 | | |
| Logger's memory card | | | in the logger | | |
| GPS | | | 12 | | |
| Pressure sensor | | | 5 | | |
| Motion sensor | | | 12 | | |
| Outside probe: board and wire | | | none | | |
| Serial adapter for the modem | | | none | | |
| Flight radio, with antenna | | | 27 | | |
| Satellite modem | | | 40 | | |
| Camera, with frame and card | | | 100 | | |
| Backup tracker, with its cells | | | 90 | | |
| Finder tag | | | 11 | | |
| Main cells, 8, with holders | | | 147 | | |
| Heater cells, 4 | | | 60 | | |
| Heater: holder, two pads, all switches, cut-off | | | see note | | |
| Converters, fuse, wiring, connectors | | - | 60 | | |
| Hand warmers, 4 | | | 119 | | |
| Bay A, as handed over | | | up to 225 | | |
| Bay B, as handed over | | | up to 225 | | |
| Bridle, swivel, hooks | | | 60 | | |
| Labels for a finder, on three sides of the box, the parachute and each cut-down | | - | none | | |

"None" means that no planned weight was written down for that part alone. The heater's holder, second pad and second switch are planned at 20 g together. The first pad and switch, the cut-off and its two switches have no weight of their own in the plan.

**Outside the box:**

| Part | Maker and type | Serial or lot number | Weighed g |
|---|---|---|---:|
| Balloon | | | |
| Parachute | | | |
| Cut-down 1 | | | |
| Cut-down 2 | | | |
| Reflector, if it flies | | | |
| Cord, each piece with its length | | | |

## 2. Whole weights

| What | Limit or plan | Measured |
|---|---|---:|
| Both bays together, flight 1 | At most 450 g | |
| Closed box, ready to fly | About 1.71 kg with 450 g in the bays [estimated] | |
| Whole train without the balloon | Under 12 lb. About 2.26 kg with 450 g [estimated] | |
| Smallest face of the box | 116 square inches [estimated] | |
| Hangs crooked | At most 5° | |

If the closed box differs from the sum of its parts by more than 20 g (proposed), find out why.

## 3. Programs and files

| What | How to read it | Value |
|---|---|---|
| Commit of this folder | `git rev-parse HEAD`, and `git status` shows no changes | |
| FPGA file | SHA-256 that `python check.py` prints | |
| FPGA board really holds that file | Read back from the board and compared, or loaded and tested in the same hour | |
| Logger program | The 8 digits in the `P` file with the highest number on its card. They must be the ones that `python firmware/supervisor/number.py --satellite` prints for the commit above | |
| Logger's board package and libraries | Named at the top of `firmware/supervisor/build.sh`, which stops if it finds other versions | |
| Cutter program, home-made cut-down | Commit, date loaded, time set | |
| Bought cut-down | Its settings, with a photo | |
| Camera | Its own software version, resolution, card type | |
| GPS and modem | Their software versions, if they show them | |

## 4. Wires and connectors

The run numbers are those of DESIGN_BLUEPRINTS section 3.4. For each one: pull gently on every wire, look for bare metal, then put a line of paint or tape across the closed connector. Before the real wires, crimp three samples of each wire and contact and pull them until they part. Compare with the contact maker's figure and write it down. Never dip a wire end in solder before crimping.

| Run | From → to | Made by | Checked by | Pull test | Marked | Photo |
|---|---|---|---|---|---|---|
| W1 | Main cells → switch and fuse → board | | | | | |
| W2 | Board → FPGA | | | | | |
| W3 | GPS → logger, and pulse → FPGA | | | | | |
| W4 | FPGA data → logger | | | | | |
| W5 | Logger → radio | | | | | |
| W6 | 5 V → satellite modem | | | | | |
| W7a | Bay A | | | | | |
| W7b | Bay B | | | | | |
| W8 | Sensors, probe board and serial adapter → logger | | | | | |
| W9 | Radio → antenna | | | | | |
| W10 | USB for the ground | | | | | |
| W11 | Heater cells → switches → pads, with the cut-off | | | | | |
| W12 | Outside probe wire | | | | | |
| - | Bought cut-down: its cells, wire and cord | | | | | |
| - | Home-made cut-down: its cells, timer, wire, pin and cord | | | | | |

| Check, with a meter | Must be | Measured |
|---|---|---:|
| Logger pins that the 12 V side could reach, before the logger is connected (B row 9) | At most 3.3 V | |
| Main string, fresh cells, switch off | About 14 V [estimated] | |
| Heater string, fresh cells, switch off | About 7 V [estimated] | |
| Any connection between the main string and the heater's plus wire | None | |
| Plus and minus swapped at any connector | None | |

## 5. Tests this payload has passed

Only tests of this very payload count.

| Test | Date | Commit | Result file or film | Passed | Waived by, and why |
|---|---|---|---|---|---|
| W, weighing and cord | | | | | |
| B, board faults | | | | | |
| T8, GPS and clock | | | | | |
| T9, cut-downs | | | | | |
| T1, 24 hours | | | | | |
| T2, cold | | | | | |
| T3 to T7 and A, one line each | | | | | |
| T10, rehearsal | | | | | |

## 6. Changes after the first test

| Date | What was changed, and why | By | Tests repeated | Result |
|---|---|---|---|---|
| | | | | |

## 7. On the day

The two cut-downs get cells from different packs with different lot numbers. If two people are there, each ties and sets one unit and then checks the other's.

| | Main cells | Heater cells | Tracker cells | Bought cut-down | Home-made cut-down |
|---|---|---|---|---|---|
| Fresh from the pack, lot number | | | | | |
| Put in at | | | | | |

| Closed at | Weight closed | Bays sealed by | Photo of the inside before closing |
|---|---:|---|---|
| | | | |
