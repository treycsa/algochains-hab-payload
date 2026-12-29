# What could fail, and how we would catch it

Paper study, 2026-12-27. No flight hardware has been bought, built or tested. Every figure is **[estimated]** and comes from `python analysis/failure_modes.py` (the pulls in S11 from `train_loads.py` there), for the full 2.71 kg load with the heavier cut-downs and the reflector. Flight 1 is limited to 450 g in the bays, so its 2.26 kg train falls about 9% slower.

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

## Fixed on the day the table was written

The first version found these faults in the programs. They were changed the same day, tested on a computer and compiled. Nothing has run on a board.

- **L2:** the logger now switches the power of silent Qwiic wires off and on after 60 s. Before, one stuck wire took out GPS, satellite modem and every sensor for the rest of the flight.
- **C1 to C3:** the second cut-down saves its progress every 15 s instead of every minute, needs the pin in for 60 s before it clears, and has a watchdog.
- **F2 and L3:** the beacon now carries the FPGA reset count and whether the memory card works. An FPGA that never answers is left on after 10 resets.

## What to fix first

1. **P4: the heater has no thermostat or thermal cut-off yet.** It has four cells of its own since 2026-12-27, so stuck on it can no longer empty the main string. It would still leave the box without heat after about 1.4 h. `POWER_HEATING_BUDGET.md` section 11 shows a way to control it with a part already on the list.
2. **P3: nothing measures the cells' temperature**, so a heater that stays off shows up only as falling voltage.
3. **C1 and C2: two gaps remain in the second cut-down.** A board that restarts more often than every 15 s never cuts, and a pin wire that stays shorted for 60 s after a restart clears the timer.
4. **P7: hand warmers in the inner box** can overheat the cells before launch. They stay there for T2, which now starts with a ground hold that measures it.
5. **S9: nothing ends the flight of the balloon itself.** It needs a decision, not only a test.
6. **S10, S11 and S12: no cord, swivel, mount or rigging is chosen or measured.** The pull tests in T4 close S10 and most of S11, and T9 closes S12. The parachute's lines also need the maker's word. `DESIGN_BLUEPRINTS.md` section 1.3 has the loads.

## Two that can fail together

A spare helps only if the same cause does not take both.

| Pair | Shared cause | What we do |
|---|---|---|
| Both cut-downs | Cells of one bad batch | Different packs with different lot numbers |
| Both cut-downs | One wrong burst figure behind both settings (C6) | Work out each setting separately, and compare |
| Both cut-downs | The same person ties and sets them, with the same mistake | Two people, each checks the other's |
| Both cut-downs | Ice on the ring and the cord. T2 is dry cold and cannot show it | Nothing yet. OPEN |
| Main string and heater string | The same maker and pack | Both are measured in T2. Accepted |

## Single points of failure

| One failure | Takes out | Still working |
|---|---|---|
| Any cell or contact of the 8 in the string (P1) | Logger, FPGA, GPS, modem | Heater, SPOT Trace near the ground, AirTag, camera, both cut-downs |
| Logger (L1) | Card, beacons, satellite messages | SPOT Trace near the ground, AirTag, camera, both cut-downs |
| Qwiic wires, if switching them off and on does not help (L2) | GPS, modem, all sensors | FPGA log on the card, SPOT Trace near the ground, both cut-downs |
| Parachute (S1) | Safe landing | Nothing |
| The one line from the parachute to the box, with its swivel (S11) | Safe landing | Nothing |

With no long-range radio in the flight program yet (R1), each of the first three leaves **no contact at all at altitude**. SPOT Trace is rated only to 6,500 m and −30 °C, so it may not report until after landing, if it survives the cold.

## The table

The table comes from `analysis/failure_modes.csv`. That file also names the software tests behind each "software" entry, and a test checks that they exist. Edit the file, not the table.

<!-- table: python analysis/failure_modes.py --write -->

### Severity 4: could hurt someone

| # | What fails | What happens | How we would see it | Guard today | Evidence | Next step |
|---|---|---|---|---|---|---|
| S9 | **Safety:** Nothing ends the flight of the balloon itself | Cut free from the payload it climbs until it bursts. If it floats, nobody can bring it down | Not visible to us: every tracker is on the payload | None. OPEN: 14 CFR 101.35(a)(2) asks for two independent ways, and no pair is chosen | none | Choose a pair. Until then the countdown's question about section 6 of the plan has to be answered no |
| S10 | **Safety:** The weak link does not part below 50 lb | An aircraft that catches the train is pulled harder than the rule allows, and the flight falls under Part 101, 14 CFR 101.1(a)(4)(iv) | Only in a test | None: no cord is chosen or measured | none | T4, before gate G1: three samples, one of them cold, each holds 25 lb and parts below 50 lb. It belongs above the parachute and above both cut-downs |
| S11 | **Safety:** The parachute opens late and tears its lines, the swivel, the bridle or a mount | As S1: the box falls at about 21 m/s. A late opening pulls with 47 to 75 lb at 1,500 m, and with up to 350 lb high up. Inside the box every part feels about 60 times its weight | Fast fall in GPS height | None: no strength is known for the parachute's lines or the mounts | none | Parts rated for 350 lb at the least, 690 lb wanted. A cold swivel is pulled in W. T4: one bridle leg with its knots and its mount, or a sling that runs under the box. Never put the weak link below the parachute |
| C6 | **Cut-downs:** Both are set from one wrong burst figure | Both cut too late, or both during the climb. As S3 if the balloon floats | Not visible before the cut time | None | none | Work out the two settings separately, from the fill that was measured on the day, and compare them |
| C7 | **Cut-downs:** A radio sets one off or restarts its timer | On the ground as S4. In the climb as C5 | Seen by the crew in test A | None: nobody has tried them beside live antennas | none | Test A with both cut-downs switched on, a lamp or resistor in place of each hot wire |
| C1 | **Second cut-down:** Its board restarts more often than every 15 s | It never cuts. Slower restarts only delay it: one every 59 s moves a 150-minute cut to about 196 minutes | No light on the ground; nothing in flight | Progress is saved every 15 s | software gap | T2 on flight cells at -78 C, with the restarts counted. Allow for a late cut when setting the time |
| C2 | **Second cut-down:** The pin wire shorts as the board restarts, and stays shorted for 60 s | The timer clears. It cuts late if the short goes away, or never if it stays | Nothing in flight | A shorter short, or one with no restart, is ignored | software gap | Route the pin wire so that it cannot chafe or be crushed. Check it at T4 |
| S1 | **Safety:** Parachute tangles or does not open | Falls at about 21 m/s at sea level instead of under 5 | Fast fall in GPS height | Hung open below the balloon; swivel. The cut-downs and their cords above it can catch it, so their lines stay clear of the canopy and no wire passes it | paper | T5 with the full train from rest, both cut-downs on their lines, three drops and one with a strip of latex. There is no second parachute: open ground under the whole descent is the only other guard |
| S2 | **Safety:** Burst latex stays attached | Lands at 6.0 m/s, over the 5 m/s limit; can also tangle the parachute | Fall rate from GPS | A cut-down fires after burst | paper | Set at least one cut-down to fire after burst; put it on the go/no-go list |
| S3 | **Safety:** Both cut-downs fail | As S2 after a burst. If the balloon floats, nothing ends the flight | No sudden change in climb at the cut time | Two units with separate cells, wires and triggers | paper | T2 cut at -78 C on flight cells, and T9. Never set both from one command |
| S5 | **Safety:** Underfilled balloon, or a leak | 1 kg short on lift climbs at 3.0 m/s and takes 184 minutes to burst instead of 105, so it drifts far longer | Climb rate in the first 10 minutes | Fill scale; drift limit; timed cut | paper | Buy the fill scale. Set the cut time so that a slow climb still ends inside the drift limit |
| S6 | **Safety:** Helium or line handling accident | Injury | Seen by the crew | Helper rule, ground anchor, wind limits | paper | T10 with a weight in place of the balloon's pull, three times |
| S7 | **Safety:** Aircraft do not know that it is there | Collision hazard | Not visible to us | Notice to the FAA and weather limits. The reflector is only a supplement | paper | File the notice; confirm on the day |
| S8 | **Safety:** One shared piece of rigging holds after either cut-down has cut | As S3: the cut is made, but the balloon or its latex stays on | No sudden change in climb or fall at the cut time | Each unit cuts its own end of the cord. The ring that both share could still hold it | paper | T9 in the rigging that will fly: each unit alone, also with only a light weight on the ring and once cold. If the end catches even once, the rigging is rejected. Gate G1 asks for this |
| S12 | **Safety:** A cut-down stays on the balloon when the other one cuts | After the burst a unit of about 85 g falls without a parachute, with torn latex on it | Not visible to us | Both units hang from the parachute on a line of their own (proposed). A plain chain of two units must not fly | paper | T9: both units stay on the payload's side of every cut. How each one is tied is in CUTDOWN_PART101_STUDY.md section 3.6 |
| C4 | **Second cut-down:** Cells or wire too cold to cut | No cut. Its cells are rated to -40 C and it has no heater | Nothing in flight | Six tries | paper | T9: one cut of each unit at -78 C. Add foam round it, or a heater |
| V1 | **Recovery:** Lands in a tree, in water or where nobody may go | The place is known, but the box is out of reach. The danger is to whoever tries to get it | Last position on the map | Landing area chosen before the launch | paper | A throw line in the recovery kit. Nobody climbs, and nobody throws near a power line. A lost box is accepted |
| C3 | **Second cut-down:** The board hangs | It never cuts | Nothing in flight | Watchdog starts the program again after 8 s | compiled | Force a hang on the real board and see it recover |
| S4 | **Safety:** A cut-down fires on the ground or during the fill | Balloon leaves without the payload; line whips | Seen by the crew | Pull pin on the home-made unit; 10 s delay | software | Pull the pin last, just before release. Putting it back after 10 s does not stop the timer. After a scrub: pin in, switch off, switch on, wait 60 s for single blinks |

### Severity 3: lose the payload or all contact

| # | What fails | What happens | How we would see it | Guard today | Evidence | Next step |
|---|---|---|---|---|---|---|
| P7 | **Power:** Hand warmers overheat the inner box before launch | If a pack gives 3 W or more, the model passes the cells' 60 C limit on the ground | No sensor sits on the cells | None | none | Ruled: warmers stay in the inner box for T2. First a ground hold there: closed box, room temperature, the whole pre-launch wait, hottest cell measured. See POWER_HEATING_BUDGET.md section 11 |
| P1 | **Power:** One cell or contact in the 8-cell string opens | Logger, FPGA, GPS and modem all stop. SPOT Trace, camera and cut-downs carry on | All messages stop at once | None in flight: it is a single point of failure | none | Spring-loaded or welded contacts, shaking by hand (V), cold load test of the full string (T2) |
| P3 | **Power:** Heater stays off | Cells pass -40 C about 67 minutes after launch and stay below for 101 minutes (cold case) | Battery voltage only. No thermometer is on the cells | None | none | Send the inner-box temperature in the beacon; T2 run with no heat |
| P6 | **Power:** Converter enable pin carries battery voltage | Damages the logger's 3.3 V pin 32 | Meter on the bench | None | none | Measure the enable pin before it is ever connected to the logger |
| G6 | **GPS:** Somebody sends false GPS signals | Wrong place, height and time in every message, and they look good. The landing estimate follows them | Nothing yet. The backup tracker uses GPS too, so it can be wrong in the same way | The bought cut-down is to decide by pressure and its own clock, not by GPS | none | Compare the GPS height with the pressure sensor below 9 km, and refuse jumps that no balloon can make |
| R1 | **Long-range radio:** The flight program has no radio in it | The main link to the ground does not exist yet | Known now | Study code only. The plan is a Wio-SX1262-1W behind a bridge on the Qwiic wires; it is not cleared | none | Read which settings its test report shows, write the bridge's driver, and pass the bridge tests in T6 |
| R4 | **Backup tracker:** SPOT Trace does not wake after the cold | If the main power also failed, the payload is lost | No SPOT position after landing | Own cells. Rated only to -30 C and 6,500 m; its deck may reach -57 to -70 C | none | T2 with SPOT Trace on board: it must report after warming up. Give it its own foam pocket |
| V2 | **Recovery:** It is received but cannot be seen | Time is lost, and the box may stay there | Position known, nothing in sight | None | none | Bright box, bright parachute. T10 measures from how far they can be seen |
| V3 | **Recovery:** A stranger finds it first | It is taken away, opened or reported as something dangerous | The place moves, or the messages stop | None: no label is on the plan's parts list by itself | none | A weatherproof label on three sides of the box, on the parachute and on each cut-down: harmless, do not open, do not touch the wires, a name, AlgoChains and an email address. No phone number |
| V5 | **Recovery:** The live picture shows strangers where the box comes down | Somebody may get there first, or crowd the crew | Not visible to the crew | The rule for the public is to stay away, and the label asks the finder to call | none | Show the public stream with a delay, or without the map during the descent. That choice is open |
| P2 | **Power:** Cells give too little when cold | Voltage falls and the electronics restart or stop | Battery voltage in the beacon | Inner box and heater; 8 in series | paper | Cold load test against the limits in POWER_HEATING_BUDGET.md section 11 |
| P4 | **Power:** Heater stays on | Its own four cells are empty after about 1.4 h, and then the box has no heat. The main cells pass -40 C and stay below for 37 to 79 minutes. The main string, cut-downs and SPOT Trace keep their energy | Box temperature high at first and then falling. The main battery voltage shows nothing | Four cells of its own bound the energy (ruled). The thermal cut-off has no part yet | paper | Find a thermal cut-off with a DC rating. OPEN until both limits are seen to act in T2, heater forced on (POWER_HEATING_BUDGET.md section 11) |
| P5 | **Power:** 5 V converter fails or resets | As P1, or only its half if two converters stay separate | Messages stop | Two converters planned | paper | Load test each at -30 C |
| R5 | **Antennas:** Lands upside down or in brush | Satellite, GPS and SPOT antennas face the ground | Messages stop at landing | Last messages before landing | paper | T4: note which way up it comes to rest. Send messages more often below 5 km |
| C5 | **Cut-downs:** One fires too early in the climb | The flight ends low, and the box lands under its parachute at a place that nobody forecast | Fall in GPS height long before the planned burst | Timers only, no command. The pin holds the home-made one until the release | paper | T9 checks the timers. The landing estimate has to start again from the real height |
| C8 | **Cut-downs:** The bought unit's minutes run out early because the wait on the ground was longer than planned | As C5: it cuts in the climb, once it has armed | Its start time against the clock | It arms only high up, so it does not cut on the ground | paper | Its clock starts at the first GPS fix. Write that time down. If the wait gets longer than planned, take a cell out and start it again before the release |
| L1 | **Logger:** The logger stops for good | Card, beacons and satellite messages all stop | All messages stop at once | Watchdog restarts it after 8 s; new files at each start | compiled | Pull its power 20 times on the bench and count the files |
| L2 | **Logger:** The shared Qwiic wires lock up | GPS, satellite modem, outside probe, pressure and motion are lost together. The logger keeps running, so its watchdog does not help | Every reading goes stale at once and satellite messages stop | After 60 s with no answer, the logger switches the Qwiic power off for 2 s, restarts its own side of the wires and sets everything up again | software | Still a single point: a part that stays shorted keeps them all down. Short the wires on the bench and see them recover |
| F7 | **FPGA:** Noise on its data wire that never pauses | Without a limit the logger reads until its watchdog restarts it, over and over, and no beacon comes. In simulation that was 68 restarts and 610 s without a beacon | FPGA part of the beacon goes stale after 30 s | One pass of the program reads 512 bytes at most. In simulation there is then no restart, at most 10.1 s between beacons, and about 1 s of motion records is lost | software | Bench test 14 on the real board: nobody has measured how long it takes to read a byte |
| G1 | **GPS:** Loses balloon mode after a power dip, or hangs | Can stop reporting at altitude | Position goes stale | Setup is sent again until confirmed, and after silence. After 60 s without a report, the logger switches the Qwiic power off for 2 s, then again after 2 and 4 min and every 8 min until there is a position | software | T8 on the real receiver |
| G2 | **GPS:** No fix, or a bad one | No position. Satellite messages also slow to one per 5 minutes, because the height is unknown | Fix missing from the beacon | Bad fixes refused; old ones expire after 30 s | software | SPOT Trace is not rated above 6,500 m, so nothing backs this up at altitude |
| R3 | **Satellite modem:** Modem dead | With no long-range radio, no contact until SPOT Trace reports near the ground | Inbox silent | The logger carries on | software | T2 inside the inner box: it is rated to -40 C |
| R6 | **Long-range radio:** The chip in the module is set to a power that its amplifier cannot take | The radio breaks. The data sheet calls the risk extremely high above setting 15 and recommends 12 at most | No beacon, or a weak one | The radio code refuses every setting above 12. The setting is the power out of the chip and not out of the module. By the module's block diagram the amplifier has a supply of its own, so the chip's current limit does not protect it | software | T6 finds the setting that gives 17 dBm out of the module |
| E3 | **Ground station:** Somebody else's beacons are taken for ours on the live page | A false place, height or time on the page, and recovery may be sent the wrong way | With the flight's key, the page leaves out what does not carry our seal while ours are heard, and says so | A seal on each beacon, made with a key for that flight. Open: a beacon of ours that we missed can be sent again later, and whoever has the key makes beacons that count. Seals stop neither jamming nor false GPS | software | On the real board and radio: a sealed beacon is heard and counts, and one without the seal does not |
| E5 | **Ground station:** A false satellite mail | A false place on the live page, or wrong dates in the score after the flight | With the key, the page leaves out a message without our seal while ours arrive. Its place may not fit the radio or SPOT | The seal is checked in the satellite inbox too. A mail dated later than the mail server's own time is left out and counted. The sender of a mail is not checked | software | T7: a real message through the satellite network keeps its seal |

### Severity 2: lose a main result

| # | What fails | What happens | How we would see it | Guard today | Evidence | Next step |
|---|---|---|---|---|---|---|
| V4 | **Recovery:** The parachute drags the box after the landing | At 10 mph an open 6 ft canopy pulls with about 27 N, as much as the full box weighs | The place moves slowly after the landing | None | none | Look at the wind forecast for the landing place too. When the box is found, look for smoke and leaks from a few steps away, make both cut-downs safe, and only then take hold of the parachute (AFTER_FLIGHT.md section 3). No release device: it could open in the air |
| F6 | **FPGA:** Radiation flips a bit in its configuration | In simulation 88% of such flips do nothing, 1.6% give wrong numbers with a good checksum, 0.6% stop or thin out the packets, and 10% are not known. It stays until the FPGA is loaded again | Only silence is seen | After 30 s of silence the logger switches the power off and on, and the FPGA loads a fresh copy. Nothing guards against wrong numbers | software gap | The ground checks find some of the wrong numbers. For orbit: load the FPGA again at a fixed interval |
| E2 | **Camera:** Stops in the cold | No video from then on. Even warm it does not last until the burst | After recovery | Foam pocket planned. Rated to -10 C | paper | T2 with the camera running |
| L3 | **Logger:** Memory card fails or fills | No full-rate log; beacons still go out | Card flag in the beacon goes off | Tries the card again every 60 s | compiled | Pull the card out on the bench and put it back |
| L4 | **Logger:** Restarts over and over | Each start counts from 0 again and allows another 150 paid satellite messages: about 290 in a simulated flight that restarted every 45 s | Beacon counter falls back to 0 | Limit per start only | software | Keep the count on the card, or accept it and watch the bill |
| F1 | **FPGA:** FPGA hangs | Timestamps stop | FPGA part of the beacon goes stale after 30 s, and the reset count goes up | Logger switches its power off and on, up to 10 times in a row | software | Time from power-on to first packet must be well under 30 s: measure it |
| F2 | **FPGA:** Its data wire breaks while it still works | Ten needless power cuts, then the FPGA is left on. Its packets never reach the card | Reset count in the beacon climbs to 10 | Resets stop after 10 without an answer | software | Pull-check the wire at T10 |
| F3 | **FPGA:** Time pulse from the GPS stops | No clock measurement; the packets say so | Flag in every packet | Marked, never shown as a clock reading | software | - |
| F8 | **FPGA:** The logger listens for the FPGA on other pins than those of its serial header | No clock data on the card or in any beacon, and ten needless power cuts, as if the wire were broken | No FPGA part in any beacon from the first minute on | The program now gives the header's pin to the serial port itself. Found by reading the maker's files, not on a board | software | Bench line 0 of section B, before any other test with both boards |
| G3 | **Outside probe:** Its wire breaks and the chip misses it | A wrong temperature looks valid | Outside air reads close to the box temperature | The chip's own fault flag, which its maker says some chips miss | software | Compare it with the board temperature and flag the two when they agree within 5 C above 5 km |
| R2 | **Satellite modem:** No sky view, or the network refuses | Messages are late or lost | Gap in the inbox | Waits, then tries again | software | T7 |
| E1 | **Ground station:** Laptop or program stops | Live view lost; the messages wait in the satellite inbox | Seen by the crew | Damaged and partial files are handled | software | Second laptop or phone that can read the inbox |
| E4 | **Ground station:** Somebody else's beacon is heard at the launch site | Checks of the countdown read no-go without a fault, or one of them reads better than it is | The countdown says that a beacon of another run was heard | The countdown does not start without the key, and goes by the seal | software | - |

### Severity 1: minor

| # | What fails | What happens | How we would see it | Guard today | Evidence | Next step |
|---|---|---|---|---|---|---|
| F5 | **FPGA:** Radiation flips a bit in the core's registers | At most one clock reading is wrong, and it can look real. The packet numbers or the count can stay wrong until the next reset | Nothing sees every case. The checksum is good, because it is worked out while the packet is sent | The core goes on by itself. The ground programs refuse readings that are more than 500 ppm off, and two readings whose count and interval disagree. A jump in the numbers alone is no loss. The live page's drift chart does not compare them | software gap | The last ground check in RADIATION.md section 4: each reading against its neighbours. Its limit waits for T2 |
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
| S5 | Climb at 3.0 m/s: warn within 10 minutes |
| P1 | Main power lost at 20 km: only the backup tracker is left |
| P2 | Voltage sags to a restart, then recovers |
| P3 | Board temperature falls below -40 C and drops out of the beacon |
| P4 | Heater forced on from launch: the main battery stays normal and the box cools after about 1.4 h |
| L1 | Restart in flight: up to 10 s not yet saved is lost, and position and pulse for 30 s or more while the GPS starts again (simulated, not seen on a board) |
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
| R6 | Whole flight with satellite messages only |
| E1 | Dashboard restarted in mid-flight |

<!-- end of table -->

## Not covered

Ground tests, transport, launch-site choice and the rocket phase are left out. So are failures that need two unrelated faults, except the two cut-downs. Of the HAB Bounder's own failures only those are known that it reports itself when it is switched on: a problem with its card, its settings, a hot wire or a sensor. Then it beeps fast and must not fly.
