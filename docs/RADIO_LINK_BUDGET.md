# Radio link budget, 200–400 km

This note is not the current 200–400 km result. The current paper is [LINK_BUDGET.md](LINK_BUDGET.md). No radio on this project has transmitted.

## Current result

[LINK_BUDGET.md](LINK_BUDGET.md) uses SF12, 500 kHz and 17 dBm.

- **200 km works on paper.** With the planned parts and the payload at 30 km, about 98% of beacons should arrive, or 85% in the cautious case [estimated].
- **400 km is not proven.** Leaving the ground out, about 82% of beacons arrive, or 44% in the cautious case [estimated]. Over flat ground the planned 3 m mast sits in a dead spot, and that falls to 26%, or 5% [estimated]. The mission plan asks for 80% over the flight.
- At 400 km the payload drops behind the horizon while still about 9 km up [estimated]. After landing, LoRa will not find a payload that far away. Iridium and SPOT have to cover the landing.

Nothing of ours has been measured. Do not treat this note as a 400 km pass.

## Older paper, not current

An earlier paper on this pull request used +20 dBm, SF12, 125 kHz, −136 dBm and a 19.3 dB free-space margin at 400 km. That setting is not the current result.

[LINK_BUDGET.md](LINK_BUDGET.md) and blueprint item 13 say the SX1276 cannot use +20 dBm at this beacon rate. The limit is +17 dBm. A one-channel 125 kHz setting breaks the US hop rule. A budget at SF12 / 125 kHz / +20 dBm shows about 9 dB more than the later study.

`python analysis/radio_budget.py` prints the current LINK_BUDGET summary. It does not print the older +20 dBm / 125 kHz margin as the result.
