# How the long-range radio gets connected

Paper study, 2026-12-28. Nothing here has been bought, wired, loaded, measured or transmitted. No maker was asked anything. The study chose no part, no frequency and no setting. The way and the module have been ruled on since (next paragraph): they are the plan, and the module is neither bought nor cleared. The mode and the frequency are still for the program's coordinator and the Flight Director to rule on.

**Ruled after this study, on 2026-12-28, by the program's coordinator: way C is the plan.** A bridge on the Qwiic bus feeds the Wio-SX1262-1W module, and `radio.c` drives it as it is written. The reasons: the parts list, the blueprints and the link budget already name this module, 915.0 MHz lies inside its approval, and with `radio.c` the chip is reset before each beacon and its settings are read back. Way A is the fallback only, if the bridge fails on the bench: the public record of its approval shows neither 915.0 MHz nor our mode, and its module without a temperature-steady clock is rated down to -20 °C, while we design for -30 °C. Way B is put off. It comes back only if C has failed and A shows real gaps on the bench: nobody builds a second flight program in advance. Four conditions, none of them met so far:

1. Before a transmission is planned, somebody reads which spreading factors at 500 kHz the module's test report shows. If SF12 is not among them, the maker is asked, with questions like those of section 12.
2. On the bench, `radio.c` drives the module through the bridge without a change, with its reset and its read-back.
3. A test shows that a stuck bridge does not stop the GPS, the sensors or the satellite modem on the same bus (failure row L2). It joins the radio tests of T6.
4. Nothing is transmitted before a licensed operator is in place. Bench work goes into a dummy load.

The ruling clears no mode, and this page clears none either. What follows is the study as it was before the ruling.

Labels: **[typical]** is what a maker's page, a published source file or an FCC filing states. **[reading]** is our reading of a rule, a filing or published source code, not a ruling and not legal advice. **[estimated]** is our own arithmetic. **unknown** means no public page said it. Nothing on this page is **[measured]**.

Public pages were read on 2026-12-27 and 2026-12-28. Sources are in section 13. A second reader that did not write this page checked it against the same sources, and looked twice more at what was corrected: that led to the corrections of 2026-12-28. It was no outside party and it measured nothing. What it could not check is listed at the end of section 13.

## 1. The short of it

1. **This module's approval does not cover 915.0 MHz.** The module looked at here (RAK3172 on the RAK3272S board, FCC ID 2AF6B-RAK3172) is approved for 500 kHz-wide fixed channels whose centre frequencies run from 903.0 to 914.2 MHz [typical]. Our link budget is computed at 915.0 MHz, and our tests use that number as an example. A frequency inside the approved range changes the path loss by 0.01 to 0.11 dB, in our favour [estimated], so the budget does not change. With this module the number would have to. This is a second candidate: the module that the link budget, the parts list and the blueprints name is Seeed's Wio-SX1262-1W, whose approval lists 902 to 928 MHz [typical] ([LINK_BUDGET.md](LINK_BUDGET.md)), so there 915.0 MHz lies inside the listed range; its test report was not read for this page. That module needs SPI, which is way C in section 5.
2. **No setting of ours is shown by the filing.** The public test report names one data rate for the 500 kHz channels, the network mode's DR4 (SF8), and shows it at the module's highest power. Slower spreading factors at 500 kHz are not named in it at all, so it has no worst-case reasoning to give [typical]. The plan's SF12 at 17 dBm is not shown. SF10 at 22 dBm is not shown either. Whether the approval covers them is a question for the maker or its certification body, not for us [reading]. Section 3 says why it is not a formality.
3. **Only one pin of the logger board is free, and it can only send.** So SPI wires straight from the logger to the radio cannot be built. The blueprint had them as wire W5 until 2026-12-28 (changed in commit f6b4922). Three ways in are compared in section 5.
4. **The way that this study proposed for the bench, before the ruling,** is the cheapest: a radio board that takes text commands, on that one wire. The logger sends one line for each beacon and nothing else. Frequency, power and mode are set once on the bench and never travel on the wire in flight. What this way cannot do is in section 6: nothing restarts a radio board that has stopped listening, and the logger never learns whether it lives.
5. **One failure must be designed out, not just made unlikely.** A module that has lost its settings falls back to 868.0 MHz for raw LoRa, also on the board sold for 915 MHz [typical: the defaults in the published source; what the factory writes over them is unknown]. Put back into raw mode and told to send before its radio is set again, it would send there. That is outside the US band. The rule in section 6 makes lost settings end in silence as long as the fall-back is network mode. The published defaults say it is; what the factory writes over them is unknown, and section 11 reads it back before anything is sent.

## 2. The problem: one free pin

The SparkFun OpenLog Artemis brings out pins 32, 12 (TX), 13 (RX), 11, and its Qwiic plug. It has no SPI header.

| Pin | Used for |
|---|---|
| 13 (RX) | the FPGA's packets come in here, at 115200 baud |
| 32 | switches the FPGA's power |
| 11 | reads the battery voltage through a divider |
| Qwiic | GPS, pressure sensor, temperature probe, and the adapter for the satellite modem |
| 12 (TX) | **free.** It belongs to the same serial port as pin 13, so it sends at 115200 baud and cannot listen |

The radio code in this repository (`firmware/supervisor/radio.c`) drives an SX1262 chip over SPI and reads its BUSY line. That needs seven wires. One is there. Failure row R1 says the same: the flight program has no radio in it, and only pin 12 is free.

Pin 12 has a catch of its own. The flight program is built for a board definition whose second serial port sits on other pads, so opening the port does nothing to pin 12. The program has to give the pad to the port itself, the way SparkFun's own program for this board does. From reset until then the pad is not driven at all [typical: chip datasheet, reset values of pad 12]. Neither boot loader touches it [reading: SparkFun's loader uses pads 48 and 49 only, by its source; the chip maker's loader was judged from SparkFun's notes on its settings and one outside write-up, not from source].

## 3. What this module's approval covers

Read from the grant and the public test report of FCC ID 2AF6B-RAK3172. All of this is [typical] unless marked.

| Point | What the filing says |
|---|---|
| Wide fixed channels (class DTS) | centre frequencies 903.0 to 914.2 MHz: eight channels 1.6 MHz apart in the report. 0.2559 W conducted, a peak reading. Original grant October 19, 2021 |
| Hopping (class DSS) | 902.3 to 914.9 MHz, 0.1153 W. Not our case: we do not hop |
| What was tested at 500 kHz | SF8 only ("DR4"), at 903.0, 907.8 and 914.2 MHz, at the module's highest power: 24.04 / 24.08 / 24.05 dBm peak |
| Power in any 3 kHz | 4.90 / 4.71 / 4.79 dBm, measured with a peak detector. The limit is 8 dBm |
| Why SF8 | The report lists SF8 ("DR4") as the only data rate of the 500 kHz mode: the eight uplink channels of the network mode. Other spreading factors at 500 kHz, and raw mode, are not named in it. It gives no worst-case reasoning |
| Antenna | a dipole with 2.3 dBi. An antenna of the same type with equal or lower gain may be used; another type needs the maker [reading of FCC guidance KDB 353028]. The blueprints call the flight antenna a whip: whether it counts as the approved type is part of question 3 |
| People | 20 cm between the antenna and all persons |
| Other transmitters | Not next to, and not working together with, any other antenna or transmitter, except by the FCC's multi-transmitter procedures "as documented in this filing". The gondola also carries the satellite modem, the tracker and a Bluetooth finder, so this condition has to be met or cleared with the maker [reading]. The grant of way C's module words its condition differently: other transmitters placed with it that operate at the same time "are required to be evaluated using the FCC multi-transmitter procedure" [typical: the grant's notes, read 2026-12-28]. What that leaves to settle for this gondola is in [LINK_BUDGET.md](LINK_BUDGET.md), section 2, under "To settle before it is chosen". Who does such an evaluation is question 8 in section 12 |
| The integrator's part | The grant tells the host integrator to follow the maker's integration instructions and to make sure, by a technical assessment or evaluation to the FCC rules and KDB 996369, that the finished product complies. The filing's manual asks for "Contains FCC ID: 2AF6B-RAK3172" on the outside of the host when the module's own label cannot be seen |
| Antenna socket | The report's antenna was joined through an IPEX connector on the module (model 501-0132-X1). The RAK3272S board has an RP-SMA socket [typical: shop page]. Whether the board's antenna path is inside the module's approval is a question for the maker [reading] |
| A later change | January 23, 2025: the module in one of the maker's own products with another antenna. Its description names no new mode; its test report was not read |

**915.0 MHz.** A fixed centre frequency has to lie from 903.0 to 914.2 MHz to be inside the wide-channel line: by FCC guidance that line gives the centres of the lowest and the highest channel tested [reading of FCC guidance KDB 634817]. The report names eight centres in that range, and whether one between them counts belongs to question 1 in section 12. FCC guidance says that nobody but the holder of the approval may add frequencies or kinds of modulation by software, and that a rise in the listed power takes a new approval even for the holder [reading of FCC guidance KDB 178919 and KDB 594280]. The module's own program accepts any frequency from 600 to 960 MHz and locks nothing [typical], so staying inside the approval is entirely up to us. `ground/receiver.py` and `radio.h` accept 903 to 927 MHz today. With this module that range would be narrowed to the approval's.

**The spreading factor.** No FCC text that we could find says in so many words whether a spreading factor that a report does not show is covered. The texts point both ways [reading]:

- A module used within its grant and the maker's instructions needs no further approval (KDB 996369).
- Every mode a transmitter can be put into has to meet the limits, and a report that tests fewer has to say why (KDB 558074, section 4). This report names SF8 as the 500 kHz mode's only data rate and so gives no such reasoning; the module's program can still be set to any spreading factor up to 12.
- The limit of 8 dBm in any 3 kHz has to be shown by the same method as the power (47 CFR 15.247(e)). This filing used a peak detector for both.
- Another maker filed a formal change to its approval, granted on December 11, 2026, to add modes by a new program; the same change lowered two antenna gains and added a model name. Its report says every test was run again.

**Why it is not a formality [estimated].** A slower sweep stays longer inside a 3 kHz filter, so a peak detector reads more of it. Each step of the spreading factor halves the sweep rate and adds about 3 dB to the peak reading. The first column below is a formula alone. The second moves the formula so that it passes through the one published measurement (SF8: 4.90 dBm in 3 kHz against a peak power reading of 24.08 dBm, 19.2 dB apart). That power reading is 2 dB above the 22 dBm that the chip maker gives as this amplifier's most [typical], and the report allows 2.5 dB either way on its power readings. Measured against 22 dBm the same point lies 17.1 dB down, 0.3 dB from the formula. So the first figure of each pair is the more cautious of the two; neither is a bound. One measured point is carried over four steps of the spreading factor here, and a reading that holds the highest value can catch two sweeps close together and read higher than the formula. All powers here are powers at the antenna socket, which need not be the number typed into the module.

| At 500 kHz | Peak reading below the total power, dB | Most power that keeps the peak reading at 8 dBm in 3 kHz |
|---|---|---|
| SF8 | 16.8 / 19.2 | 24.8 / 27.2 dBm: more than the module can send |
| SF9 | 13.8 / 16.2 | 21.8 / 24.2 dBm |
| SF10 | 10.8 / 13.2 | 18.8 / 21.2 dBm |
| SF11 | 7.8 / 10.2 | 15.8 / 18.2 dBm |
| SF12 | 5.0 / 7.4 | 13.0 / 15.4 dBm |

So by the method this filing used, SF12 at 17 dBm would read about 9.6 to 12 dBm in 3 kHz, over the limit. SF10 at 22 dBm comes to 8.8 to 11.2 dBm: over on the formula, and on the moved figure within the report's own uncertainty of the limit. By the averaging method the same signal reads about 19 to 22 dB below its total power at any spreading factor (22.2 dB if its spectrum were flat; the one such filing we read measured 19.3 to 19.5 dB): about minus 2 to minus 5 dBm at 17 dBm, far inside the limit. That filing (FCC ID LDKLPWA900, another maker) names SF7 to SF12 at 500 kHz, tests SF12, and says in writing why SF12 is its worst case. Which method a filing uses is its holder's choice, and only the holder can add a mode to it. This is our arithmetic, not a measurement, and published reports of other modules scatter by several dB around it.

**What the public record shows as tested [reading]:** SF8 at 500 kHz (the network mode's data rate DR4), at the module's highest power, on 903.0, 907.8 and 914.2 MHz out of eight declared channels 1.6 MHz apart (903.0, 904.6, 906.2, 907.8, 909.4, 911.0, 912.6 and 914.2 MHz), with a 2.3 dBi dipole. Whether raw mode with the same radio settings on one of those channels counts as that mode, and whether a centre between two of them does, belongs to question 1 in section 12. Nothing on this page clears a mode.

## 4. What that does to the link budget

Margins and shares of beacons heard, from `analysis/link_budget.py` (payload at 30 km, ground left out, expected / cautious case). The times on this page are for a beacon of 45 bytes. With its seal it has 50 and takes 8 % longer, 0.535 s at SF12; the margins stay as they are. The page [LINK_BUDGET.md](LINK_BUDGET.md) owns the method and its limits. Powers are out of the module; the 45-byte beacon. All [estimated].

| Mode | 100 km | 200 km | 300 km | 400 km | On the air |
|---|---|---|---|---|---|
| SF12, 17 dBm: the plan. Not shown by the filing | 15.7 dB, 100 / 98 % | 10.4 dB, 98 / 85 % | 7.0 dB, 92 / 64 % | 4.5 dB, 82 / 44 % | 0.494 s |
| SF12, 15.4 dBm | 14.1 dB, 100 / 96 % | 8.8 dB, 96 / 76 % | 5.4 dB, 86 / 51 % | 2.9 dB, 72 / 32 % | 0.494 s |
| SF12, 13.0 dBm | 11.7 dB, 99 / 90 % | 6.4 dB, 90 / 59 % | 3.0 dB, 72 / 32 % | 0.5 dB, 54 / 17 % | 0.494 s |
| SF10, 22 dBm. Not shown by the filing | 15.7 dB, 100 / 98 % | 10.4 dB, 98 / 85 % | 7.0 dB, 92 / 64 % | 4.5 dB, 82 / 44 % | 0.144 s |
| SF10, 21.2 dBm | 14.9 dB, 100 / 97 % | 9.6 dB, 97 / 81 % | 6.2 dB, 89 / 57 % | 3.7 dB, 77 / 38 % | 0.144 s |
| SF10, 18.8 dBm | 12.5 dB, 99 / 93 % | 7.2 dB, 92 / 65 % | 3.8 dB, 78 / 38 % | 1.3 dB, 60 / 22 % | 0.144 s |
| SF9, 22 dBm | 12.7 dB, 99 / 93 % | 7.4 dB, 93 / 66 % | 4.0 dB, 79 / 40 % | 1.5 dB, 62 / 23 % | 0.077 s |
| SF8 at the highest setting (22 dBm by the chip maker's table; the lab read 24 dBm peak): the tested data rate | 9.7 dB, 97 / 81 % | 4.4 dB, 81 / 43 % | 1.0 dB, 58 / 20 % | -1.5 dB, 38 / 9 % | 0.041 s |

The rows with odd powers are the two estimates of section 3 for the most power a peak reading allows. The higher of each pair (15.4 and 21.2 dBm) holds only if the lab's power reading is right. Every row above 17 dBm (18.8, 21.2 and 22 dBm) is beyond the plan's power: the blueprints (section 8, point 13) and `radio.h` hold the plan at 17 dBm, and that limit would have to be decided again for this module. Held to 17 dBm, SF11 lies 2.0 dB below the plan, SF10 5.0 dB and the tested SF8 11.0 dB.

What the table says:

- If the approval turns out to hold only what passes by its own method, the plan loses about 1 to 3 dB, not 6: SF10 at the power the peak reading allows comes within 0.8 to 3.2 dB of the plan. SF11 gives the same margins with 3 dB less power and nearly twice the time on the air. SF12 is then the worst choice of the slow modes, because its last step gains 2 dB of sensitivity and costs 3 dB of power. This takes 18.8 to 21.2 dBm. Held to 17 dBm the loss is 1.6 to 3.2 dB (SF12 at 15.4 dBm or SF11 at 15.8 dBm), and SF12 is then not the worst choice.
- The tested mode alone loses 6 dB at the module's highest power and 11 dB at 17 dBm. At 400 km and the highest power it hears 38 % in the expected case, where the plan hears 82 %. The mission plan asks for 80 % of packets across the whole flight, so that goal would be in question, and a change of a goal goes to the coordinator as such.
- A short beacon can be sent more than once. The link budget takes fading as changing from packet to packet. If that holds for copies a few seconds apart, at least one of three SF8 copies at 22 dBm arrives in 99 / 82 % of the 10-second periods at 200 km, 92 / 48 % at 300 km and 77 / 24 % at 400 km, with 0.12 s on the air instead of 0.49 s. Three SF9 copies at 22 dBm, 0.23 s on the air: 100 / 96 %, 99 / 78 % and 95 / 54 %. Nobody has measured how our gondola's fades hang together in time, so this is a reason to measure and not a result. Copies also need the ground programs to count a beacon once, which they are not written for today.

At 22 dBm this module sends with 120 mA [typical], before the board's own draw. The average falls, because the beacon is shorter: see section 8.

## 5. Three ways in

| | A: text commands on one wire | B: a small program of ours on the radio board | C: a bridge from the Qwiic bus to an SPI radio |
|---|---|---|---|
| What flies | A radio board with a processor, running the maker's own program. The logger writes one text line for each beacon on pin 12 | The same board. Our program on it takes a beacon as bytes, checks its checksum, and sends it | An I2C-to-SPI bridge chip and an SX1262 module. `radio.c` runs in the logger as it is |
| Wires | 1 data wire, power, ground | the same | I2C in, then 4 SPI wires and 3 control wires to the module |
| An error on the wire | A wrong digit in the beacon: the ground drops it. Frequency and power are never on the wire | The beacon is dropped before it is sent | `radio.c` reads back what it wrote and gives up on a difference |
| Frequency and power | Stored in the module on the bench, and by the published source set into the radio chip again from the module's held copy before every packet. Any serial command could change them: nothing locks them | Fixed in our program. The command port can be closed | Set before every beacon by `radio.c` |
| A radio that hangs | Nothing restarts a board that has stopped reading commands | A watchdog of its own, if the maker's library offers one: unknown | `radio.c` resets the chip before every beacon |
| The logger dies | The radio is silent | The radio could send the last beacon again, unchanged | The radio is silent |
| New code to trust | About 15 lines in the flight program, tested in the flight simulator | A second flight program, on a library we cannot read in full, plus a tool chain to install | A bridge driver in the flight program |
| Parts | $15.00 with an antenna [typical] | the same, and a USB serial adapter to load it | The bridge chip looked at first (NXP SC18IS602B) is no longer made [typical]; the test board of a newer one from the same maker (SC18IS606) is $22.22 (the price of the chip alone was not looked up); the module $9.90 |
| What else it risks | Section 6 | Whether our program on the maker's library stays inside the approval is one more question for the maker | One more part that can hold the Qwiic wires down (failure row L2). Its module is the one the other pages name as the candidate: its wide-channel line reads 902 to 928 MHz at up to 0.68 W (FCC ID Z4T-WIO-SX1262-1W, granted November 9, 2026; see [LINK_BUDGET.md](LINK_BUDGET.md)), so 915.0 MHz lies inside it. Which spreading factors its report shows was not read for this page |

Ways A and B use the same board and the same wire. So, before the ruling, the proposal was to try the board with way A first, and to move it to way B without touching the hardware if the bench shows that way A's gaps matter. The ruling puts way C first.

**The power of way C's module has two numbers.** The setting goes to the chip, and an amplifier behind the chip adds about 17 to 18 dB. The graphs of the [module's data sheet](https://files.seeedstudio.com/products/100013283/src/Wio-SX1262-1W%20Wireless%20Module%20Datasheet.pdf), read off by eye (its pages 7 and 8):

- A setting of -2 gives about 16.5 dBm out of the module, -1 about 17.4, and 12 about 28.8. So the budget's 17 dBm is a setting of about -1.
- At 16.5 to 17.4 dBm out it draws 0.23 to 0.25 A at 5 V, or 0.34 to 0.37 A at 3.3 V.

The sheet recommends a setting of 12 at most, and says that above 15 the risk of damage is extremely high [typical]. `radio.c` refuses more than 12. It does not read the setting back from the chip, so a bit that flips on the wires can still raise it for one beacon. Sending at high power without an antenna can break the module too [typical]. So whoever connects it puts an antenna or a dummy load on it first. No program checks that: neither the driver nor the chip can tell. The chip's own current limit protects the chip, not that amplifier [reading]. The chip's pin DIO3 feeds the module's clock and switches its amplifier on, and DIO2 selects sending [typical]. The sheet gives 1.7 to 3.3 V for the clock and no single value, so the bench has to find it.

Also looked at, and not followed: a second serial adapter on the Qwiic bus so that the logger could read the radio's answers (one more part on the bus; it would buy a check of the settings before each beacon and a reset wire); moving the battery reading to free pin 11 (two pins are still not SPI, and whether pin 11 can be a receive pin of that port was not checked); another logger board (decided against on 2026-12-27).

## 6. Way A in detail

The board looked at for ways A and B is RAK's RAK3272S with the RAK3172 module. It is a second candidate: the link budget, the parts list and the blueprints name Seeed's Wio-SX1262-1W, which is the module of way C. What follows is [typical], read from the maker's command manual and its published source code. The program on a real board was not compared with that source.

**The commands.** `AT+NWM=0` puts the module into raw LoRa mode and restarts it. `AT+P2P=<frequency in Hz>:<spreading factor>:<bandwidth>:<coding rate>:<preamble>:<power in dBm>` sets the radio; 500 kHz is written `2` (the manual's code: 0 is 125 kHz, 1 is 250, 2 is 500). The older spelling `500` is still taken and stored as `2`, so the setting reads back as `2` either way. `AT+PSEND=<hex digits>` sends one packet. Every setting is written to the module's flash memory and is there after a loss of power. A setting that is sent again unchanged is compared first and not written again, in the one published variant of that file, so repeating it does not wear the memory. Commands arrive on the board's second serial port at 115200 baud, 8 data bits, no parity, which is what pin 12 sends.

**The rules proposed.**

1. **On the bench, once,** with the logger's wire off the module and a dummy load on the antenna socket, and with a computer that reads the answers: set the mode, set the radio, read both back together with the settings of section 11, point 8, switch the power off and on, read them all back again. Between the mode command and the radio command the module is in raw mode on its default frequency (868.0 MHz by the published defaults), so nothing may send a beacon line in that gap. Write down the program's version.
2. **In flight the logger sends only this,** once for each beacon: a line end, then `AT+PSEND=` with the beacon as 90 hex digits (100 for a sealed beacon), then a line end. That is 103 bytes (113 sealed), 9 ms on the wire (10 ms sealed).
3. **The mode command is never sent in flight.** See the first row of the table in section 7.
4. **No frequency, power or spreading factor is ever sent in flight.** One flipped bit in a digit of the frequency would be another valid frequency, and the module would store it. A setting that never travels cannot be damaged on the way.
5. **A pull-up resistor at the module's input.** The logger's pin is not driven from reset until the program has set it up. The module has a pull-up of its own, but only once its program runs.
6. **The first line end of each burst** hands in whatever the module has collected, so that the beacon line starts clean. Stray bytes that are no command get an error answer and change nothing. A cut beacon line can be the exception: see section 7.
7. **Before launch** the countdown's radio check shows that the mode, the frequency, the bandwidth, the spreading factor and the sync word are right: the ground receiver hears nothing else, and the frequency error it prints is read too. It does not show the power. Only the bench read-back of rule 1 covers that.

**What this way cannot do.**

- The logger cannot read an answer. It never learns whether the radio lives. The ground does: it hears beacons or it does not.
- Nothing restarts a module that has stopped reading commands. The maker's change log lists three such faults as repaired, the last in version 4.3.0 of September 2026, and a radio stuck busy for good as repaired in 4.2.3. A reset by command (`ATZ`) before each beacon should cure a radio that is stuck busy, and cannot cure a module that reads nothing [reading]. Whether to send it is for the bench to decide: the time from a restart to the first command that is taken is unknown.
- There is no checksum on the wire. With rule 4 the worst a wire error can do is one lost beacon.
- A corrupted line that happens to be another valid command would run, and some are lasting: a new baud rate, the mode, a reset to the defaults, a lock of the port. That takes several wrong characters in the right places. One flipped bit cannot turn `AT+PSEND` into any of them.

None of this is written. It would come as its own change of about 15 lines, with pin 12's set-up tested in the flight simulator the way pin 13's is, and it would still be unproven until a board has run it.

## 7. What can go wrong, and what then happens

| What | What the module does [reading of the published source] | What the ground sees | What holds it |
|---|---|---|---|
| The module loses its settings (memory fault, a firmware load) | It falls back to network mode and sends nothing by itself. Raw-mode commands are refused. **If it is then put into raw mode before the radio is set, it sends on 868.0 MHz, SF7, 125 kHz, 14 dBm, also on the board for 915 MHz** | Silence | Rule 3: the logger never sends the mode command, so the fall-back stays silent. The bench list checks the fall-back by reading the settings back, never by sending. This holds only if the fall-back reads as network mode on the real board (section 11, point 2). A board whose factory defaults hold raw mode would send at the first beacon line |
| One bit flips on the wire | The beacon goes out with a wrong byte, or the line is refused | One beacon missing | The beacon's own checksum; rule 4 |
| The logger restarts in the middle of a line | The cut line waits in the module until the first line end of the next burst hands it in. Mostly it is refused, and the beacon behind it is taken. If the cut fell exactly between two bytes after an even number of digits, it is a valid short packet and is sent, on the right frequency and power; the full beacon behind it is then refused as busy | One beacon missing, two in the second case, and then perhaps a short packet that the ground files as not ours by its length | Rule 6 for the first case. For the second only the ground's check of length and checksum |
| The module restarts by itself | It comes back with the stored settings and sends its start-up text, which goes nowhere | Perhaps one beacon missing | The settings are in its flash memory |
| The module stops reading commands | Nothing | Silence for the rest of the flight | Nothing in way A. The satellite modem and the tracker still report the position |
| The radio sticks in its busy state | Every later beacon is refused as busy. The published source hands the radio a time-out of about 4.7 hours for a sending (if that number counts milliseconds), and the change log lists a module stuck busy for good as repaired in version 4.2.3 | Silence for the rest of the flight | Nothing in way A unless the reset by command is sent (section 6). A program version of 4.3.0 or later |
| A beacon comes while the last is still on the air | The new one is dropped with a busy answer | One beacon missing | Does not happen in normal running at one beacon each 10 s: the longest takes 0.53 s. It does happen right after a logger restart that cut a line, with copies sent closer together than their time on the air, and for good if the radio sticks busy (the rows above) |
| The radio is sending while the logger is dead | Nothing: it sends only when told | Silence | The ground programs already treat silence as silence |
| The settings in memory are changed by radiation | It sends on what it holds | A wrong frequency until the module restarts, or for good if the stored copy is the one that was hit | Not covered in flight. The stored frequency is 4 bytes, and the power, the spreading factor, the bandwidth, the mode, the sync word and the polarity are stored beside it; the flight is a few hours. A changed mode byte can mean raw FSK in place of LoRa, because the send command is refused in network mode only, by the published source. At start the stored copy is checked by a marker and a version number only, as far as the published start-up code shows, so a partly damaged copy is used as it is. The published source sets the radio chip again from the module's held copy before every packet, so only that copy and the stored one matter. Way B would set them from our own program before every beacon |

The program on a real board was not compared with the published source, so every cell of the second column is a prediction until the bench has shown it.

## 8. Current, energy, weight, size, cold

| Item | Figure | Label |
|---|---|---|
| Supply | 2.0 to 3.6 V, typical 3.3 V | [typical] |
| Sending, 20 dBm | 87 mA | [typical] the maker, at 868 MHz |
| Sending, 22 / 20 / 17 / 14 dBm | 120 / 107.5 / 98 / 92 mA with the amplifier matched for 22 dBm; 92.5 / 58 / 45.5 mA at 20 / 17 / 14 dBm with a matching of its own | [typical] the chip maker's table at 3.3 V. Which of the two this module has is unknown. The maker gives no figure for 22 dBm |
| Receiving | 5.22 mA | [typical] |
| Asleep | 1.69 µA | [typical] |
| Awake and idle | unknown | to measure |
| One beacon, SF12 at 17 dBm | 0.494 s at 58 to 98 mA: 0.09 to 0.16 J. Over 10 s that is 2.9 to 4.8 mA on average | [estimated] |
| One beacon, SF10 at 22 dBm | 0.144 s at 120 mA: 0.057 J, 1.7 mA on average | [estimated] |
| One beacon, SF8 at 22 dBm | 0.041 s at 120 mA: 0.016 J, 0.5 mA on average. Three copies: 1.5 mA | [estimated] |
| Board | 25.4 mm x 32.3 mm | [typical] |
| Weight of the board | 6 g | a distributor's figure for the 868 MHz board. The maker states none |
| Antenna in the kit | unknown type, gain and weight | the approval's antenna is a 2.3 dBi dipole |
| Temperature | minus 20 to 85 °C in the maker's documents, minus 40 to 85 °C on its shop page | the documents give minus 20 °C for the module without a temperature-compensated clock, which is the one the board seems to carry |
| Price | $15.00 with antenna and wires | [typical], stock not read |

The design blueprints' power table is for the module of way C now: 250 mA peak and 13 mA on average at 5 V, about 0.07 W. The module of this page's ways A and B needs less to send: 120 mA at most, and 2.9 to 4.8 mA on average at 3.3 V in the plan's mode, about 0.01 to 0.02 W [estimated]. Neither figure holds anything for a module that stays awake between two beacons, and that current is unknown for both.

## 9. What the ground receiver needs

The maker's raw mode sends with the private sync word, 8 preamble symbols, a header, a checksum, coding rate 4/5 and normal polarity [typical]. `ground/receiver.py` already listens for exactly that, at SF12 and 500 kHz. Two things are open:

- **The low-data-rate setting** at SF12 and 500 kHz. Our receiver has it off. What the module's program sets was not found. The chip maker's reference driver, whose call names the published source uses, turns it on only for 125 and 250 kHz as far as we know; that was not read again for this page. If the two differ, nothing is heard.
- **Whether the packet is the beacon and nothing else.** The source hands the bytes to the radio unchanged [reading]. Nobody has captured one.

Another spreading factor is one number in the receiver.

## 10. The questions that came up, and the answers so far

| Question | Answer |
|---|---|
| Weight | The board is about 6 g. The mass tables already carry a radio line with its antenna, so the antenna decides whether anything is added. Unknown until the kit's antenna is weighed |
| Size | 25.4 mm x 32.3 mm, height unknown. The space for small boards in the inner box is nearly full: to be checked in the 3D model |
| Power | Section 8. A processor that never sleeps counts against the main battery: its idle current is the number to measure |
| Pin 12 is one-way: how does the logger learn that the radio lives, and what restarts it? | It does not learn it, and in way A nothing restarts it. The countdown hears it before launch. Way B has an answer; way A has only the reset by command |
| Sending the last beacon again when the logger is dead | Not in way A. In way B it could only be the same beacon again, unchanged: a sealed beacon cannot be altered by a board that does not hold the key. The ground then sees the same count again |
| What is on pin 12 at start | Nothing: the pad is not driven. Hence the pull-up and the leading line end. Whether switching the pad to the serial port makes a short pulse was not found |
| Would a stuck bridge take the whole Qwiic bus down? | Any part on that bus can. Way C adds one, ways A and B add none |

## 11. What has to be found out before anything flies

On a bench, after the funding gate, and into a dummy load in place of an antenna until section 3's questions are answered:

1. Does the board come with a program version of 4.3.0 or later, and what do its mode and radio settings read as it comes? Older boards came with another program, which talks at 9600 baud.
2. Do the settings survive the power being switched off and on? After a reset to the defaults (`ATR`), what do mode and frequency read? Read only: no packet is sent in that state.
3. Time from power-on to the first command that is taken. Idle current. Sending current at the chosen power.
4. Does `ground/receiver.py` hear the packet, with the checksum right, at the planned spreading factor? This settles the low-data-rate setting.
5. Does the logger's line arrive? The flight program's pin 12 set-up has, like pin 13's, never run on a board.
6. A long run of beacons with the box cold, counting missing ones, to see whether the module ever stops listening.
7. Stray bytes: does anything the logger's pin does at start reach the module as a command?
8. Read back everything else that changes what is sent or heard, not only the mode and the radio line: encryption, sync word, polarity, fixed length, listen-before-send and low-power mode. Whether low-power mode can lose the first bytes of a line, and whether a lock of the port outlasts a restart, were not read.

## 12. Questions for the maker (a draft: not sent)

To be sent by the Flight Director or the coordinator, if they choose.

1. In raw LoRa mode at 500 kHz on one fixed frequency from 903.0 to 914.2 MHz: which spreading factors, at which power settings, does the modular approval 2AF6B-RAK3172 cover? The public test report shows SF8 at the highest power. It names only DR4 (SF8) on eight network channels for 500 kHz, and does not name raw mode. Is raw mode at SF8 on those channels covered as it stands, and is a centre frequency between two of them? Are SF9 to SF12 covered, and up to which power?
2. If they are: is there a statement from your certification body, or a worst-case reasoning, that an integrator can keep on file?
3. Which antenna comes with the RAK3272S kit for the US band, and is it of the type and gain the approval lists? Is the antenna path of the RAK3272S (RP-SMA socket) inside the modular approval, which was tested through the module's IPEX connector? Does a whip count as the approved type?
4. Which module variant is on the RAK3272S, with or without a temperature-compensated clock, and which lowest temperature holds for the board? The documents say minus 20 °C and the shop page minus 40 °C.
5. Which program version do boards ship with today, and what do the factory defaults hold for the work mode and the raw-mode frequency on the US board? The manual shows 868000000.
6. Can frequency and power be fixed so that no serial command changes them, short of a program of our own?
7. Sending current at 22, 17 and 14 dBm at 3.3 V; idle current when awake; time from power-on to the first command taken; weight of the board.
8. The gondola carries other transmitters with antennas of their own: a satellite modem, a satellite tracker and a Bluetooth finder. The logger starts each of the modem's sessions but not the bursts inside one, for which the flight program allows up to two minutes, and it has no hand in the other two. So sending at the same time as the beacon is not ruled out. The grant bars the module from being placed next to, or working together with, any other antenna or transmitter, except by the FCC's multi-transmitter procedures "as documented in this filing". Does the filing cover such a host? If it does not, who does that evaluation: you, your certification body or the integrator, and what does the integrator keep on file? The same question goes to the maker of way C's module, whose grant asks for that procedure for other transmitters that operate at the same time.

## 13. Sources

- Grant and filing: https://fccid.io/2AF6B-RAK3172 ; test report CN21MROF 001 (TUV Rheinland, October 18, 2021) and its appendix, linked there
- Maker's command manual: https://docs.rakwireless.com/product-categories/software-apis-and-libraries/rui3/at-command-manual/
- Maker's published source: https://github.com/RAKWireless/RAK-STM32-RUI ; change log: https://downloads.rakwireless.com/RUI/RUI3/Image/CHANGELOG.md
- Board: https://docs.rakwireless.com/product-categories/wisduo/rak3272s-breakout-board/datasheet/ ; https://store.rakwireless.com/products/wisduo-breakout-board-rak3272s
- Chip maker's current table: STM32WLE5 datasheet DS13105, table 29, https://www.st.com/resource/en/datasheet/stm32wle5cc.pdf
- Rules: 47 CFR 15.247 and 2.1043 at https://www.ecfr.gov ; FCC guidance KDB 558074 D01, 178919 D01, 594280 D01, 634817 D01, 996369 D02 and D04, 353028 D01 at https://apps.fcc.gov/kdb
- The other maker's change of December 2026: https://fccid.io/Z4T-WIO-SX1262 ; the module of way C: https://fccid.io/Z4T-WIO-SX1262-1W ; the filing with the averaging method: https://fccid.io/LDKLPWA900 ; the bridge chips: https://www.nxp.com/products/SC18IS602B and https://www.nxp.com/products/SC18IS606
- Logger board: https://learn.sparkfun.com/tutorials/openlog-artemis-hookup-guide/all ; its program: https://github.com/sparkfun/OpenLog_Artemis ; chip datasheet: https://ambiq.com/wp-content/uploads/2020/10/Apollo3-Blue-SoC-Datasheet.pdf
- Not opened: Semtech's note AN1200.26 on measuring LoRa for these rules. Every route to its text failed. It would settle the two estimates of section 3 better than our arithmetic.
- Not checked by the second reader either: the analyzer settings on the report's plots (they are pictures, so "peak" rests on the table titles); the test report of the 2025 change; the program on a real board and what the factory writes into its default area; the normal builds of the two source files that hold the settings (only one variant is published); the low-data-rate setting in the module's radio driver; the whole start-up path in raw mode (that nothing is sent at start); the chip maker's boot loader of the logger; which module variant the board carries; the $22.22; the texts of KDB 996369 and 353028 and of 47 CFR 2.1043 (not opened again); the test report of the Wio-SX1262-1W; the last part of the command manual; the source of SparkFun's boot loader (the second reader opened neither loader); the reset value of pad 12's output-enable bit (it saw the pads beside it only); how far off in frequency a sender is still heard (rule 7 of section 6 takes that from memory).
