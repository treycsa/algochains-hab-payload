# AlgoChains high-altitude balloon payload

Payload and ground station code for an FPGA balloon flight to about 100,000 ft. The flight FPGA timestamps the GPS pulse-per-second signal with its own clock, so the flight can show how that clock drifts in the cold.

- Flight board: iCEBreaker (Lattice iCE40UP5K)
- Ground twin: Digilent Nexys A7-100T. It never flies.

**Status, December 2026:** design and simulation only. Nothing has been bought, built or flown. Spend stays at zero until the funding gate.

## What is here

| Folder | Contents |
|---|---|
| `docs/` | Mission plan, design blueprints, priced parts list, flight budget, power and heating paper study, radio paper study, cut-down and Part 101 paper study, link budget, wind drift study, failure modes table, requirements matched to tests, bench test sheets, rated limits of the parts, iCEBreaker and UPduino port notes |
| `firmware/timestamp/` | Timestamp and packet core, with its simulation and its proof |
| `firmware/boards/` | Top level and pins for each board. The flight board is the iCEBreaker, and the UPduino v3.1 is its fallback |
| `firmware/supervisor/` | The logger board's flight program, its logic and radio beacon in C, and a simulator that flies the program on a computer |
| `analysis/` | Mass, lift, climb, burst and landing budget, power and radio paper arithmetic, radio link budget, and a wind drift study, with their tests. Also a check of the landing estimate on real flights |
| `ground/` | Packet and beacon decoders, serial recorder, radio receiver, satellite inbox, statistics, live screen for the crew and the camera, launch-day countdown with its flight record, landing estimate, flight scorer |

All three boards run the same core with the same parameters at a nominal 12 MHz. Their tick counts will still differ, because each has its own crystal and start time. Compare clock error in parts per million, not raw packets.

Packets begin less than 1.51 s apart, with or without a GPS pulse. That also covers the 10 s heartbeat that the supervisor expects.

## Try it

```
python check.py                 # run every test that can run on this computer
cd ground
python dashboard.py --demo      # a made-up flight, marked as simulated
```

`check.py` lists each test file and names what could not run and why. It builds the flight FPGA's file if the tools for it are installed. It also searches everything that would be published for keys, positions, addresses and other private things. `python check.py ground` runs one folder. Run it before you push. GitHub runs it for each pull request and each change of `main`, but by then everything is public.

- `ground/dashboard.py --radio NAME.csv --station LAT LON METRES` shows the flight live from the receiver's log. Add `--inbox NAME.csv` for the log of the satellite inbox and `--record NAME.jsonl` for the flight record. The first page is for the crew: map, antenna direction, where the payload should land, both links against section 3 of the mission plan, and warnings. The page `/video` is for the camera and never gets a position.
- `ground/receiver.py --hz FREQUENCY NAME` listens for beacons on a Raspberry Pi with an Adafruit LoRa Radio Bonnet (RFM95W, 900 MHz). It adds every packet heard to `NAME.csv` and the good beacons to `NAME.bin`. It ends when its terminal closes, so over ssh start it with `nohup` and stop it with `kill -INT`. One of its tests needs a C compiler.
- `ground/inbox.py --imei NUMBER --mail SERVER USER NAME` records the satellite messages that the modem's maker sends to a mailbox. With `--listen PORT` it takes the maker's web deliveries. It writes `NAME.bin` and `NAME.csv` like the receiver, so give it another NAME. Git ignores what both programs record, because it holds real positions.
- `ground/countdown.py NAME --radio LOG --inbox LOG --site-height METRES --battery-min VOLTS` asks the launch-day list and polls go or no-go. Run it on the computer that writes the receive log. `--paper` prints the list for the helpers. `--check NAME.jsonl [SEAL]` checks a flight record.
- `ground/predict.py NAME.bin SATELLITE.bin --burst METRES --land M_S` estimates where the payload will land, from the beacons heard so far. It needs no internet. It says why when it has no estimate.
- `ground/bench.py B00000.BIN --heard NAME.bin` compares the logger's card with what the ground station heard, for the bench tests.
- `ground/score.py --out FOLDER --card CARD --radio LOG LAT LON METRES --inbox LOG --record RECORD` compares a flight with section 3 of the mission plan. It writes a report, the clock measurements as a table and a chart. No position is in them. `--demo` scores a made-up flight.
- `firmware/boards/icebreaker/build.sh` builds the flight board's bitstream and proves that it has the same logic as the source. It needs yosys, nextpnr-ice40 and icestorm. `firmware/boards/upduino/build.sh` does the same for the fallback board.
- `python3 firmware/timestamp/formal/prove.py` proves what the timestamp core does. It needs yosys and takes about two minutes.
- `firmware/timestamp/sim/run_sim.ps1` runs the simulations. It needs Windows and AMD Vivado.
- `firmware/supervisor/build.sh` compiles the logger board's program. It needs arduino-cli.
- `python firmware/supervisor/sim/fly.py` flies that program through a made-up flight of 3.7 hours in a few seconds and prints what was lost. `--fault NAME` adds one of 55 faults, `--all` tries each of them, and `--card FOLDER` saves the memory card's files for the programs in `ground/`. It needs a C and a C++ compiler.
- `firmware/cutter/build.sh MINUTES` compiles the second cut-down's timer. It needs arduino-cli with the arduino:avr boards.
- The tests in `firmware/` call the C code from Python. They need a C compiler, and `test_flight.py` also a C++ compiler.

## Tested so far

- **Core, proved:** a solver shows that the core's output line is right at every clock, for every possible pulse input and for ever. "Right" is a second description of the core in `firmware/timestamp/formal/properties.v`. A pulse is reported only if the input really went from low to high. Records that are lost because the line is busy are marked, unless the FPGA restarts in between. From any state of its registers, for example after a bit flipped by radiation, the core sends whole packets again within 1.51 s, but the numbers in them can be wrong. A flipped bit in the FPGA's configuration can do anything. We planted 36 errors, one at a time, and each one was caught. By calculation, the pulse that returns after a GPS outage of up to 10 minutes is not lost, if it comes a whole number of seconds after the last one, the clock is right to 100 ppm and the FPGA has not restarted. The proof does not cover a pulse that arrives just as the clock ticks, the crystal, the wiring or the top-level file of each board.
- **Core, in simulation:** 12 of 12 packets match an independent model. The cases are an input that is high at the start, drift, dropped records, a lost GPS signal and an interval too long for its field.
- **Both boards on one shared pulse, in simulation:** same sequence and flags, intervals within 2 ticks of the true value. This also passes with the flight board's synthesised netlist.
- **Flight board build:** 697 of 5,280 logic cells (13%). The tools estimate a top speed of 26 to 28 MHz over three placement seeds. It needs 12 MHz. The build takes the finished file apart again and proves that its logic does the same as the source. It does not check the pin numbers, the settings of the pins or the clock buffers. No board has been loaded with it.
- **Beacon:** the C and Python encoders give identical bytes for 2,002 test beacons.
- **Flight supervisor logic:** reads the GPS and FPGA data, builds a beacon every 10 seconds and asks for an FPGA reset after 30 seconds of silence. After ten resets without an answer it leaves the FPGA on, because a broken data wire is then more likely. If nothing on the shared Qwiic wires answers for 60 seconds, it asks for their power to be switched off and on. If only the GPS receiver is silent, it asks for the same after 1 minute, then after 2 and 4, and then every 8 minutes until there is a position. The beacon reports the number of FPGA resets and whether the memory card is taking data. Tested on a computer with damaged, missing, stale and out-of-range data, and through a simulated three-hour flight with a GPS power loss and a hung FPGA.
- **Real balloon flights:** `firmware/supervisor/replay.py` runs a public weather balloon record through the flight logic. In two flights to 31 and 33 km, every beacon after the first carried the right position and altitude. Data from [SondeHub](https://sondehub.org).
- **Satellite messages:** `firmware/supervisor/satellite.c` sends beacons through a RockBLOCK 9603, waits after failures and stops after 150 paid messages. The first message of each start waits up to 30 seconds longer for a position. A restart starts the count again: in a simulated flight that restarted every 45 seconds, about 290 went out. Tested only against a simulated modem written from the maker's documents.
- **Radio beacon code (study):** `firmware/supervisor/radio.c` drives an SX1262 LoRa chip at the link budget's settings (SF12, 500 kHz). Tested only against a simulated chip written from the datasheet. The flight program does not include it, and no frequency is set. It checks the beacon inside the chip before sending, but it does not read back the frequency or power. An amplified module sends more power than the chip's setting.
- **Ground radio receiver:** `ground/receiver.py` listens with the settings that `radio.c` sends with, and refuses every chip mode that could transmit. If the radio chip loses its settings, it sets the chip up again. Tested only against a simulated SX1276 chip written from the datasheet, with beacons from the real `radio.c`. That shows only that the settings of the two sides agree on paper.
- **Satellite inbox:** `ground/inbox.py` records each message once, also when it is stopped in the middle of one and started again. It cannot tell who sent a message. Tested only against a made-up mail server and made-up messages in the form that the maker's pages describe. No real message has been read.
- **Live screen:** `ground/dashboard.py` applies the marks of section 3 of the mission plan to the flight so far. It warns of a slow climb, a cut-down that did not work, a fall that is too fast, too much drift, a battery that runs down, a missing position, a memory card that takes no data, and silence. Tested with a made-up flight, with damaged logs, and with the satellite log alone. It has not been used in a real flight.
- **Launch-day countdown:** `ground/countdown.py` asks 26 items one at a time, measures 9 more from the receive logs, and polls go or no-go before the fill and before the release. Nothing overrides a no-go. Tested only with made-up logs, a made-up clock and typed scripts, never at a launch.
- **Radio-off window:** the countdown proposes 15 minutes in the fall below 25 km. It is no guarantee: with the errors of 23 past flights by other groups, 9 would have missed it [calculated for a climb of 5 m/s, a burst at 32 km and ground at 1,000 m].
- **Flight scorer:** `ground/score.py` applies the marks of section 3 to the memory card, the receive log, the satellite log and the flight record. What is missing is NOT MEASURED, never a pass. It has seen made-up flights only: some with one thing wrong each, and 8,360 random ones that a second program, which is not in this folder, judged by what really happened in them. The two verdicts agreed on 8,300. On 58 the scorer's was harsher, and on 2 it was kinder, each by less than a thousandth of the mark.
- **Flight record:** each line carries the hash of the line before it. That shows damage, and an edit by someone who does not rebuild the chain. It does not show a change in the newest line, or lines that are cut off at the end. Only a seal that left the computer before the release proves that nothing was changed later.
- **Landing estimate:** `ground/predict.py` uses the wind that the balloon met on its way up. It was played back on real flights of one Colorado group. On the 23 days that were played only after it was first built, half of the 29 flights landed within 3.2 km of its first estimate after the burst, and nine in ten within 9.8 km. From 5 km up it was 1.2 and 3.9 km. Our flight is planned higher than most of these. For the 11 that burst above 31 km, it was 7.0 and 17.8 km just after the burst. Those flights had that group's parachutes, not ours. The program shows such figures only while a flight is like them. See `docs/DRIFT_STUDY.md`.
- **Logger board program:** compiles for the OpenLog Artemis and uses about 16% of its storage. It reads the GPS, BME280, ICM-20948 motion sensor and MCP9601 outside air probe, the temperature of its own chip and the battery voltage. It saves beacons, FPGA packets and motion readings to the card, and restarts itself or the FPGA if either hangs. If the sensor wires, or the GPS receiver alone, say nothing for a minute, it switches the power of all parts on those wires off for 2 seconds and restarts its own side of the wires. A computer also flies it, unchanged, against an imitation of the board, its libraries and the parts around it (`firmware/supervisor/sim/`). Without a fault nothing is lost. These flights and a review showed fifteen mistakes, which are repaired: six in how it dealt with stuck sensor wires, five with false pressure, and one each with a probe that stops in the middle of an answer, a serial adapter that restarts alone, 500 old sets of files on the card, and beacons with readings some seconds older than allowed. That shows only how the program deals with what the imitation was told to do. It has not run on a board.
- **Motion sensor code:** takes 10 readings a second and sets the sensor up again after a power loss. `ground/motion.py` turns the file into a table. Tested only against a simulated sensor written from the register list in SparkFun's library.
- **Outside air probe code:** `firmware/supervisor/probe.c` reads a type K wire through an MCP9601 amplifier once a second. It leaves out a reading when the chip reports a broken or shorted wire, when the chip has nothing new, or when the number is outside -120 to 60 °C. Until the chip has answered once, the BME280 stands in, down to -40 °C. Tested only against a simulated chip written from the register list in Adafruit's library, and compiled into the logger board program. Not checked: a real chip, its accuracy in the cold, and Microchip's published fault notice that some chips can miss a broken wire.
- **Second cut-down timer:** counts the minutes after a pull pin comes out, then switches the hot wire on six times. Tested on a computer with restarts in flight, a wire that resets the board, a pin that slips out briefly, a pin wire that shorts as the board restarts and a clock that wraps. It compiles for an Arduino Pro Mini, with a watchdog that has not been tried on a board. A restart loses up to 15 seconds, so a board that restarts more often than that would never cut. A pin wire that shorts as the board restarts, and stays shorted for a minute, would still clear the timer. No hot wire has been tested.
- **Serial recorder:** tested on macOS with a pseudo-terminal, not with a real port. The Windows path is untested.
- **Flight budget:** the climb and burst model was compared with 23 past flights by other groups. The paper design is a 1500 g balloon, a 6 ft parachute and one helium tank per flight. See `docs/FLIGHT_BUDGET.md`.
- **Altitude:** GPS is the primary altitude. The BME280 cannot measure pressure at balloon altitude.
- **Radio link budget:** calculated out to 400 km. The loss over distance was compared with a 2019 flight by another team. The chance of each beacon arriving is not confirmed by any flight. See `docs/LINK_BUDGET.md`.
- **Wind drift:** 1,440 simulated flights in past winds. Simulated the same way, 107 real Colorado flights landed a median of 4.6 km from the real spot when their real heights were used, and 13.6 km when only planned numbers were used. See `docs/DRIFT_STUDY.md`.

## Not done

- The Nexys design has not been synthesised.
- No test has used a real board, GPS receiver or radio.
- The satellite messages are left out of the logger board program unless it is built with `--satellite`. The serial adapter it needs has not been chosen. The LoRa code is not in the flight program, because no radio module has been chosen or cleared.
- The battery reading needs two resistors (100 kohm and 10 kohm) that are not on the parts list, and the chip temperature is only a rough stand-in for a board temperature probe. Neither has been checked on a board.
- What could fail, how we would see it and what guards against it today: `docs/FAILURE_MODES.md`.
- The form for what is really built, weighed, loaded and tested: `docs/AS_BUILT.md`. It is empty, because nothing has been built.
- Which test shows that each mission requirement is met, and which requirements have none: `docs/REQUIREMENTS_TRACE.md`.
- None of the tests T1 to T10 has been run. How to run each one, and what counts as a pass: `docs/BENCH_TESTS.md`.
- The ground radio receiver has never run on a Raspberry Pi or with a real radio, and its signal strength readings have not been checked against a known signal.
- The design still has open problems: BME280 pressure range, cut-downs chosen on paper only, a light radar reflector that exists only on paper, burst latex mass unknown, battery heating that does not close on paper, the 5 V supply, too few pins on the logger board, colder air than assumed, long drift in winter, and a 400 km radio link that is unproven. See section 8 of the design blueprints, `docs/POWER_HEATING_BUDGET.md`, `docs/LINK_BUDGET.md`, `docs/DRIFT_STUDY.md` and `docs/CUTDOWN_PART101_STUDY.md`. `docs/RADIO_LINK_BUDGET.md` points at the current link budget.
