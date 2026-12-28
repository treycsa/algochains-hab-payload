# The ground twin's file, built with free tools

Written 2026-12-28. The ground twin is a Digilent Nexys A7-100T. It never flies. Its design is now built into a file for its board for the first time (RQ14 in [REQUIREMENTS_TRACE.md](REQUIREMENTS_TRACE.md)).

**This is still paper. No file has been loaded on a board, and the maker's own tool, Vivado, has not confirmed the timing.**

## Result

| Step | Result |
|---|---|
| Logic | yosys: 361 registers, about 330 look-up tables, of 126,800 and 63,400 on the chip |
| Placing and wiring | nextpnr-xilinx: done with three placement seeds |
| Speed | 112 to 127 MHz over the three seeds, it needs 12 MHz **[estimated by the tool]** |
| Finished file | 3.8 MB, made from seed 1 |
| Same logic as the source | **Proved** for every input, by taking the finished file apart again. The two are compared from the second clock on |
| Clock settings | In the finished file: 100 MHz × 9 / 75 = 12 MHz |
| Pins | The five pins are those of [Digilent's own pin list](https://github.com/Digilent/digilent-xdc/blob/master/Nexys-A7-100T-Master.xdc) |
| Packets | On one shared pulse, simulated: the flight board and the twin send the same four packets, with the twin as source, as synthesised, and as read back from the finished file |

## What had to change

1. **The clock part.** The design used the chip's MMCM. This version of nextpnr-xilinx cannot place one: it stops with "no Bels remaining of type MMCME2_ADV". The chip's PLL makes the same 12 MHz with the same two numbers, 9 and 75, and the tool can place it. Its inner 900 MHz is within the maker's [800 to 1,600 MHz](https://cdn.sparkfun.com/assets/0/f/b/6/2/Artix_7_Data_Sheet.pdf) for this speed grade. `top.v` now uses the PLL.
2. **The pull-up on the pulse input.** The pin file said `PULLUP true`. The free tool ignores that without a word, and the finished file had no pull-up: an unplugged input could have made false pulses. The maker calls that form [deprecated](https://docs.amd.com/r/en-US/ug912-vivado-properties/PULLUP) and asks for `PULLTYPE`. With `PULLTYPE PULLUP` it is in the file, and the build now stops if it is missing.

## Do it again

    sh firmware/boards/nexys/free_build.sh TOOLS_FOLDER

It needs Linux and a folder with 6 GB free outside the repo. The first run downloads 0.6 GB in fixed versions and took 6 minutes. It is **not** part of `check.py`, because of its size. `check.py` runs `test_twin.py`: the sources and the synthesised twin against the flight board, and a twin with a wrong clock, which must be found.

The finished file holds the date, so its checksum changes. Compare `build/top.frames`, from which it is made: with yosys 0.33 its SHA-256 is `1a8b1714219d961c95b8e9aa37e5663212d79832f5032b4eb6c152d605aab926`, the same in two runs. Another version of yosys gives another file, and the proof runs again on it.

**Does the proof notice a fault?** Four changes were tried. The source with 103 clocks a bit instead of 104 was not proved the same. Neither were two of three files with one flipped bit in a look-up table; the third flipped bit was proved harmless.

## What this does not show

- **The timing is an estimate** from measurements by the open-source project, not from the maker. How long signals must stay still after a clock edge (hold time) is not checked. The free tool also ignores the two `set_false_path` lines.
- The proof does not see delays, the real PLL, or what happens between two clock edges, such as the reset arriving at any moment.
- The free tools and their description of the chip are from 2022 and 2024 and are not the maker's. An error in the description would be in the writing and in the reading of the file alike.

## Before T1

1. Run `vivado -mode batch -source build.tcl` in `firmware/boards/nexys` and write down WNS and WHS, the two timing margins. Both must be above zero.
2. Done on 2026-12-28: `run_sim.ps1` again, because the clock part has changed. With Vivado's own model of the PLL, both boards send the same four packets, intervals within one tick.
3. Load Vivado's file for T1. The free one is the second opinion.
