# Fallback flight board: UPduino v3.1

Written 2026-12-27. The flight board stays the iCEBreaker. This is the way out if none can be bought in time ([PART_LIMITS.md](PART_LIMITS.md)). **No board has been bought, and nothing here has run on one.**

## What is ready

| Item | State |
|---|---|
| Files | `firmware/boards/upduino/top.v`, `upduino.pcf`, `build.sh` |
| FPGA | The same iCE40UP5K as the iCEBreaker, at the same 12 MHz, with the same timestamp core and settings. The packets do not change, so neither the logger's program nor the ground programs do |
| Build | 705 of 5,280 logic cells. Estimated top speed 26 to 27 MHz over three placement seeds; it needs 12 MHz |
| Proof | The finished file is taken apart again and has the same logic as the source, as for the iCEBreaker |
| Both boards alike | The two sources were also proved to send the same bits for every pulse input, once, by hand |
| Simulation | On one shared pulse it sends the same four packets as the iCEBreaker, once from the source and once from the synthesised netlist. Run by hand with Icarus Verilog, not part of `check.py` |

## Wiring

The FPGA's pin numbers and the header's positions are different numbers. Both come from the maker's [table](https://upduino.readthedocs.io/en/latest/features/specs.html).

| Signal | FPGA pin | Header position | To |
|---|---:|---:|---|
| TX | 18 | 36 | Logger, RX pin |
| PPS | 19 | 37 | GPS, pulse output |
| Clock | 20 | 44, leave free | The board's own oscillator |
| 5 V in | - | 8 | Its 5 V converter |
| Ground | - | 1, 10 or 42 | Common ground |

## Before it could fly

1. **Close the OSC jumper with solder.** The oscillator reaches the FPGA only through it: the maker calls it [R16, marked OSC](https://upduino.readthedocs.io/en/latest/tutorials/oscillator.html). The v3.0 [drawing](https://pages.hmc.edu/brake/class/e155/fa23/assets/doc/UPduino_v3.0.pdf) says to install it to enable the clock, so expect it open on a new board. Left open, the FPGA sends nothing at all.
2. **Check ground and clock at positions 41 and 42 with a meter.** On v3.0 the printed labels are swapped. The maker says that [v3.1 corrects them](https://www.tindie.com/products/tinyvision_ai/upduino-v31-low-cost-lattice-ice40-fpga-board/).
3. **Get the v3.1 drawing.** The v3.0 one was read as text, and the v3.01 board file was traced: it agrees with the wiring table above, and its clock jumper is open. Whether v3.01 is the board sold as v3.1 is not confirmed. Pins 18 and 19 should be in the bank fixed at 3.3 V, which is also what the logger and the GPS use. Measure TX before connecting the logger.
4. **Never connect USB while the 5 V converter feeds the board.** In the maker's [v3.01 board file](https://github.com/tinyvision-ai-inc/UPduino-v3.0/tree/master/Board/v3.01), USB and the header's 5 V are one supply, with only a small filter part between them.
5. **Measure its current.** Its USB chip is on the same supply, and no figure for it was found.
6. **Put it through T1 and T2** like the first board.

**Differences:** no light blinks with the packets, because this board's lights hang on special pins. Its oscillator, by the v3.0 drawing an Epson SG-210STF, is [rated −40 to 85 °C and ±50 ppm](https://www.futureelectronics.com/p/electromechanical--timing-devices--oscillators/sg-210stf-12-0000ml3-epson-electronics-america-1115586). The iCEBreaker's is most likely a silicon clock of another kind ([PART_LIMITS.md](PART_LIMITS.md)). The clock result belongs to the board that flies, so do not mix results of the two.

## Found on the way: the iCEBreaker's data pin

The iCEBreaker file sent its packets only on pin 9, which reaches no connector. Fixed on 2026-12-27: they also leave on Pmod connector 1A, pin 2 ([ICEBREAKER_PORT.md](ICEBREAKER_PORT.md)). The UPduino's TX is on its header, so it needs no second output.
