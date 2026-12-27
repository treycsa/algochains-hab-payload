# What could fail, and how we would catch it

Paper study, 2026-12-27. No flight hardware has been bought, built or tested. Every figure is **[estimated]** and comes from `python analysis/failure_modes.py`, for the full 2.67 kg load with the heavier cut-downs and the reflector.

## How to read it

- **Severity** is what happens if nothing else helps. A failure of one cut-down is rated as if the other had failed too.
- **There are no probabilities.** Nobody has measured any, and a guess would look like data. The evidence column does that job instead:

| Evidence | Meaning |
|---|---|
| none | Nothing guards against it today |
| software gap | Tested on a computer, and a case was found that still gets through |
| paper | The guard is only a plan |
| compiled | The program for it builds. It has not run on a board |
| software | The guard passed its tests on a computer. It has not run on a board |

No guard has been tested on hardware. Within each severity, the least protected come first.

## What to fix first

These cost nothing but program or drawing changes:

1. **L2: one stuck wire takes out five parts.** GPS, satellite modem, outside probe, pressure and motion sensors share the same two Qwiic wires. If they lock up, the logger keeps running and its watchdog never fires. Position and satellite messages are then gone together. The program should switch the Qwiic power off and on after 60 s of silence.
2. **C1 to C3: the second cut-down can miss its cut.** A board that restarts every 59 s never cuts, because only whole minutes are saved. A pin wire that shorts just as the board restarts clears the timer. The board also has no watchdog. The first two were reproduced with the simulated board from `firmware/cutter/test_cutter.py`.
3. **P4: the heater has no thermostat or cut-off.** Stuck on, it empties the batteries in about 3.5 h. `POWER_HEATING_BUDGET.md` section 11 shows a way to control it with a part already on the list.
4. **F2 and L3: two faults that nobody on the ground could see.** The beacon should carry the FPGA reset count and whether the memory card works.

## Single points of failure

| One failure | Takes out | Still working |
|---|---|---|
| Any cell or contact of the 8 in the string (P1) | Logger, FPGA, GPS, modem, heater | SPOT Trace near the ground, AirTag, camera, both cut-downs |
| Logger (L1) | Card, beacons, satellite messages | SPOT Trace near the ground, AirTag, camera, both cut-downs |
| Qwiic wires (L2) | GPS, modem, all sensors | FPGA log on the card, SPOT Trace near the ground, both cut-downs |
| Parachute (S1) | Safe landing | Nothing |

With no long-range radio in the flight program yet (R1), each of the first three leaves **no contact at all at altitude**. SPOT Trace is rated only to 6,500 m and −30 °C, so it may not report until after landing, if it survives the cold.

## The table

The table comes from `analysis/failure_modes.csv`. That file also names the software tests behind each "software" entry, and a test checks that they exist. Edit the file, not the table.

<!-- table: python analysis/failure_modes.py --write -->

### Severity 4: could hurt someone

| # | What fails | What happens | How we would see it | Guard today | Evidence | Next step |
|---|---|---|---|---|---|---|
| C3 | **Second cut-down:** The board hangs | It never cuts | Nothing in flight | None: it has no watchdog | none | Switch on the chip's watchdog |
| C1 | **Second cut-down:** Its board restarts more often than once a minute | It never cuts. Reproduced on a computer: restarts every 59 s for 10 h, no cut | No light on the ground; nothing in flight | A restart keeps whole minutes only | software gap | Change the program: count each start as time too, or save progress every 10 s |
| C2 | **Second cut-down:** The pin wire shorts just as the board restarts | The timer clears. Reproduced: it cuts 100 minutes late, or never if the short stays | Nothing in flight | A short alone is ignored | software gap | Route the pin wire so that it cannot chafe. In the program, ask for a longer hold before clearing |
| S1 | **Safety:** Parachute tangles or does not open | Falls at about 21 m/s at sea level instead of under 5 | Fast fall in GPS height | Hung open below the balloon; swivel; both cut-downs above it | paper | T5 with the full train, three drops. There is no second parachute: open ground under the whole descent is the only other guard |
| S2 | **Safety:** Burst latex stays attached | Lands at 5.9 m/s, over the 5 m/s limit; can also tangle the parachute | Fall rate from GPS | A cut-down fires after burst | paper | Set at least one cut-down to fire after burst; put it on the go/no-go list |
| S3 | **Safety:** Both cut-downs fail | As S2 after a burst. If the balloon floats, nothing ends the flight | No sudden change in climb at the cut time | Two units with separate cells, wires and triggers | paper | T2 cut at -78 C on flight cells, and T9. Never set both from one command |
| S5 | **Safety:** Underfilled balloon, or a leak | 1 kg short on lift climbs at 2.9 m/s and takes 185 minutes to burst instead of 105, so it drifts far longer | Climb rate in the first 10 minutes | Fill scale; drift limit; timed cut | paper | Buy the fill scale. Set the cut time so that a slow climb still ends inside the drift limit |
| S6 | **Safety:** Helium or line handling accident | Injury | Seen by the crew | Helper rule, ground anchor, wind limits | paper | T10 with a weight in place of the balloon's pull, three times |
| S7 | **Safety:** Aircraft do not know that it is there | Collision hazard | Not visible to us | Notice to the FAA and weather limits. The reflector is only a supplement | paper | File the notice; confirm on the day |
| C4 | **Second cut-down:** Cells or wire too cold to cut | No cut. Its cells are rated to -40 C and it has no heater | Nothing in flight | Six tries | paper | T2 at -78 C. Add foam round it, or a heater |
| S4 | **Safety:** A cut-down fires on the ground or during the fill | Balloon leaves without the payload; line whips | Seen by the crew | Pull pin on the home-made unit; 10 s delay | software | Pull the pin last, just before release. Putting it back after 10 s does not stop the timer: after a scrub, pin in, switch off, then on for 10 s |

### Severity 3: lose the payload or all contact

| # | What fails | What happens | How we would see it | Guard today | Evidence | Next step |
|---|---|---|---|---|---|---|
| P7 | **Power:** Hand warmers overheat the inner box before launch | If a pack gives 3 W or more, the model passes the cells' 60 C limit on the ground | No sensor sits on the cells | None | none | Do not seal warmers in the inner box until their heat is measured. See POWER_HEATING_BUDGET.md section 11 |
| P1 | **Power:** One cell or contact in the 8-cell string opens | Logger, FPGA, GPS, modem and heater all stop. SPOT Trace, camera and cut-downs carry on | All messages stop at once | None in flight: it is a single point of failure | none | Spring-loaded or welded contacts, shake test, cold load test of the full string (T2) |
| P3 | **Power:** Heater stays off | Cells pass -40 C about 67 minutes after launch and stay below for 101 minutes (cold case) | Battery voltage only. No thermometer is on the cells | None | none | Send the inner-box temperature in the beacon; T2 run with no heat |
| P4 | **Power:** Heater stays on | 6 W empties the usable energy in about 3.5 h. The electronics stop near landing, when recovery needs them | Battery voltage falls early | None: no thermostat and no cut-off is chosen | none | Use the spare alarm output of the probe board (section 11), and add an independent cut-off |
| P6 | **Power:** Converter enable pin carries battery voltage | Damages the logger's 3.3 V pin 32 | Meter on the bench | None | none | Measure the enable pin before it is ever connected to the logger |
| L2 | **Logger:** The shared Qwiic wires lock up | GPS, satellite modem, outside probe, pressure and motion are lost together. The logger keeps running, so its watchdog does not help | Every reading goes stale at once and satellite messages stop | None. The program never switches the Qwiic power off and on | none | Change the program: if nothing on the wires answers for 60 s, switch pin 18 off and on, then set everything up again |
| R1 | **Long-range radio:** The flight program has no radio in it | The main link to the ground does not exist yet | Known now | Study code only; no module cleared | none | Choose and clear a module; find it a connection, since only pin 12 is free |
| R4 | **Backup tracker:** SPOT Trace does not wake after the cold | If the main power also failed, the payload is lost | No SPOT position after landing | Own cells. Rated only to -30 C and 6,500 m; its deck may reach -57 to -70 C | none | T2 with SPOT Trace on board: it must report after warming up. Give it its own foam pocket |
| P2 | **Power:** Cells give too little when cold | Voltage falls and the electronics restart or stop | Battery voltage in the beacon | Inner box and heater; 8 in series | paper | Cold load test against the limits in POWER_HEATING_BUDGET.md section 11 |
| P5 | **Power:** 5 V converter fails or resets | As P1, or only its half if two converters stay separate | Messages stop | Two converters planned | paper | Load test each at -30 C |
| R5 | **Antennas:** Lands upside down or in brush | Satellite, GPS and SPOT antennas face the ground | Messages stop at landing | Last messages before landing | paper | T4: note which way up it comes to rest. Send messages more often below 5 km |
| L1 | **Logger:** The logger stops for good | Card, beacons and satellite messages all stop | All messages stop at once | Watchdog restarts it after 8 s; new files at each start | compiled | Pull its power 20 times on the bench and count the files |
| G1 | **GPS:** Loses balloon mode after a power dip | Can stop reporting at altitude | Position goes stale | Setup is sent again until confirmed, and after silence | software | T8 on the real receiver |
| G2 | **GPS:** No fix, or a bad one | No position. Satellite messages also slow to one per 5 minutes, because the height is unknown | Fix missing from the beacon | Bad fixes refused; old ones expire after 30 s | software | SPOT Trace is not rated above 6,500 m, so nothing backs this up at altitude |
| R3 | **Satellite modem:** Modem dead | With no long-range radio, no contact until SPOT Trace reports near the ground | Inbox silent | The logger carries on | software | T2 inside the inner box: it is rated to -40 C |

### Severity 2: lose a main result

| # | What fails | What happens | How we would see it | Guard today | Evidence | Next step |
|---|---|---|---|---|---|---|
| F2 | **FPGA:** Its data wire breaks while it still works | The logger switches a healthy FPGA off every 30 s for the rest of the flight | Reset count climbs. It is not in the beacon | None | none | Send the reset count; stop after about 10 resets in a row |
| E2 | **Camera:** Stops in the cold | No video | After recovery | Foam pocket planned. Rated to -10 C | paper | T2 with the camera running |
| L3 | **Logger:** Memory card fails or fills | No full-rate log; beacons still go out | Not in the beacon | Tries the card again every 60 s | compiled | Put a card-working flag in the beacon |
| L4 | **Logger:** Restarts over and over | Each start allows another 150 paid satellite messages | Beacon counter falls back to 0 | Limit per start only | software | Keep the count on the card, or accept it and watch the bill |
| F1 | **FPGA:** FPGA hangs | Timestamps stop | FPGA part of the beacon goes stale after 30 s | Logger switches its power off and on every 30 s | software | Time from power-on to first packet must be well under 30 s: measure it |
| F3 | **FPGA:** Time pulse from the GPS stops | No clock measurement; the packets say so | Flag in every packet | Marked, never shown as a clock reading | software | - |
| G3 | **Outside probe:** Its wire breaks and the chip misses it | A wrong temperature looks valid | Outside air reads close to the box temperature | The chip's own fault flag, which its maker says some chips miss | software | Compare it with the board temperature and flag the two when they agree within 5 C above 5 km |
| R2 | **Satellite modem:** No sky view, or the network refuses | Messages are late or lost | Gap in the inbox | Waits, then tries again | software | T7 |
| E1 | **Ground station:** Laptop or program stops | Live view lost; the messages wait in the satellite inbox | Seen by the crew | Damaged and partial files are handled | software | Second laptop or phone that can read the inbox |

### Severity 1: minor

| # | What fails | What happens | How we would see it | Guard today | Evidence | Next step |
|---|---|---|---|---|---|---|
| L5 | **Logger:** Battery-voltage wire breaks | Low or missing battery reading | Battery missing from the beacon | Readings under 2 V are dropped | compiled | - |
| F4 | **FPGA:** Bits flip on the data wire | Damaged packet | Checksum | Every single-bit error refused | software | - |
| G4 | **Outside probe:** It never answers | The BME280 stands in, down to -40 C only, and reads air near the vent | Outside reading missing below -40 C | Out-of-range readings left out | software | The beacon does not say which sensor it was: note it on the ground |
| G5 | **Motion sensor:** Stops or restarts | Gap in the motion log | Gap in the file | Set up again by itself | software | - |

### Cases for the software rehearsal

| # | Put this into the simulated flight |
|---|---|
| S1 | Fall at 21 m/s after burst: the landing estimate must follow it |
| S2 | Latex kept: fall rate 25% higher |
| S3 | Neither cut fires: drift must be flagged past the limit |
| S5 | Climb at 2.9 m/s: warn within 10 minutes |
| P1 | Main power lost at 20 km: only the backup tracker is left |
| P2 | Voltage sags to a restart, then recovers |
| P3 | Board temperature falls below -40 C and drops out of the beacon |
| P4 | Battery falls fast from launch |
| L1 | Restart in flight: no data lost but the gap |
| L2 | All Qwiic parts silent from 15 km |
| L3 | Card lost for 10 minutes, then back |
| L4 | Restart every 5 minutes |
| L5 | Battery reading stops |
| F1 | Silent FPGA, back after one reset |
| F2 | FPGA silent for the whole flight |
| F3 | Pulse lost for 5 minutes |
| F4 | One byte in 1,000 damaged |
| G1 | GPS restarts at 20 km |
| G2 | No fix from 12 km to 25 km |
| G3 | Probe reads box temperature from 8 km |
| G4 | No probe from power-on |
| G5 | Sensor silent for 2 minutes |
| R1 | Whole flight with satellite messages only |
| R2 | No messages for 40 minutes |
| R3 | No message for the whole flight |
| R4 | SPOT silent, satellite position stops at 3 km |
| R5 | Last message at 3 km height: estimate the landing from it |
| E1 | Dashboard restarted in mid-flight |

<!-- end of table -->

## Not covered

Ground tests, transport, launch-site choice and the rocket phase are left out. So are failures that need two unrelated faults, except the two cut-downs. The HAB Bounder's own failures are unknown, because its maker's guide does not list them.
