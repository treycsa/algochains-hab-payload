# iCEBreaker flight-board note

Paper note, 2026-12-26. The flight board in the plan stays the iCEBreaker (Lattice iCE40UP5K). No board has been bought. This note records the port that is already in the repo. It is not a purchase request.

## What already exists

| Item | State |
|---|---|
| Flight top | `firmware/boards/icebreaker/top.v` |
| Pins | `firmware/boards/icebreaker/icebreaker.pcf`: CLK 35 at 12 MHz, LED 37, PPS 4 on PMOD1A pin 1. The packets leave twice: DATA 2 on PMOD1A pin 2 for the logger, and TX 9 for the board's own USB chip. Added 2026-12-27: in the maker's [v1.0c board file](https://github.com/icebreaker-fpga/icebreaker/tree/master/hardware/v1.0c), pin 9 goes only to that chip, through a small jumper, and to no connector |
| Core | same `timestamp_core` as the ground twin, 104 clocks per UART bit, 18,012,000 tick timeout (1.501 s). It is not 1.5 s, because the pulse that returns after a 3 s GPS outage could then meet a timeout packet and be lost |
| Ground twin | Nexys A7-100T, `firmware/boards/nexys/top.v`. It never flies. The Nexys design is built with free tools only, see [TWIN_BUILD.md](TWIN_BUILD.md). It has not run on the board |
| Build | `firmware/boards/icebreaker/build.sh`. README reports 697 of 5,280 logic cells and 26 to 28 MHz over three seeds. That build has not been repeated for this note |

The mission plan asked for a port of the timestamp logic onto a small flight FPGA. That port is the iCEBreaker top above. A Tang Nano 9K was a bench spare on the parts list until 2026-12-27.

## What this note does not claim

- The bitstream has not been run on a real iCEBreaker in this project.
- PPS has not been taken from a real MAX-M10S into that board.
- The logger pin map still has the open modem-adapter item in DESIGN_BLUEPRINTS section 8 item 10.
- Power for the iCEBreaker is the 0.20 W [estimated] row in `POWER_HEATING_BUDGET.md`. It has not been measured.

## Keep

Do not change the flight board in this paper fix. Do not start a purchase.
