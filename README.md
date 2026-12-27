# AlgoChains high-altitude balloon payload

Payload and ground station code for an FPGA balloon flight to about 100,000 ft. The flight FPGA timestamps the GPS pulse-per-second signal with its own clock, so the flight can show how that clock drifts in the cold.

- Flight board: iCEBreaker (Lattice iCE40UP5K)
- Ground twin: Digilent Nexys A7-100T. It never flies.

**Status, December 2026:** design and simulation only. Nothing has been bought, built or flown.

## What is here

| Folder | Contents |
|---|---|
| `docs/` | Mission plan, design blueprints and priced parts list |
| `firmware/timestamp/` | Timestamp and packet core, with its simulation |
| `firmware/boards/` | Top level and pins for each board |
| `ground/` | Packet decoder, link and clock statistics, dashboard |

Both boards run the same core with the same parameters at a nominal 12 MHz. Their tick counts will still differ, because each has its own crystal and start time. Compare clock error in parts per million, not raw packets.

A packet leaves at least every 1.5 s, with or without a GPS pulse. That also covers the 10 s heartbeat that the supervisor expects.

## Try it

```
cd ground
python dashboard.py --demo      # made-up data, marked as simulated
python -m unittest test_ground
```

`firmware/timestamp/sim/run_sim.ps1` runs the simulations. It needs Windows and AMD Vivado.

## Tested so far, in simulation

- Core: 12 of 12 packets match an independent model. The cases are drift, dropped records, a lost GPS signal and an interval too long for its field.
- Both board tops on one shared pulse: same sequence and flags, intervals within 2 ticks of the true value.

## Not done

- Neither board's design has been synthesised, so there are no timing or size results.
- No test has used a real board, GPS receiver or radio.
- Temperature, position, altitude and battery data are not in the packets yet. The plan's drift-versus-temperature chart and live map need them.
- The dashboard reads capture files. The program that records a serial port or radio to those files is not written.
