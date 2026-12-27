# How far the wind would carry this flight

As of Dec 26, 2026. This is a simulation with past winds. Nothing here has flown.

The question is whether the no-launch limit in Gate G1 should stay at 400 km forecast drift or drop to 200 km.
**The earlier 4.4 m/s distance run supports 200 km for a flight between May and September.** That support is not a 4.5 m/s result. The limit itself is not changed here.

The distances in the bullets and in the table below are the earlier run at 4.4 m/s landing at 1,500 m. The script now uses 4.5 m/s, which matches the reviewed two-cut-down paper landing. The launch list is not in this public repository, and the wind cache is not here, so those distances were not recomputed at 4.5 m/s. Do not read them as a 4.5 m/s result.

- Earlier 4.4 m/s run: none of the 1,440 flights in the normal case went past 400 km, in any month. The longest went 315 km. A 400 km limit would have stopped none of them.
- Earlier 4.4 m/s run: from May to September, 3 of 600 went past 200 km. In the other months, 83 of 840 did.
- Earlier 4.4 m/s run: from the best area, A, no May to September flight went past 200 km in the normal case. The longest went 182 km.

## Results

"Normal" is the reviewed two-cut-down design: burst at 32 km and land at 4.5 m/s at 1,500 m [estimated], about 2.6 hours in all. "High and slow" bursts at 33.5 km and lands at 3.5 m/s, about 2.9 hours.
Distances are straight lines from launch to landing, in km. **The published table below is the earlier run at 4.4 m/s, which matched the one-cut-down full-bay row. It is not a 4.5 m/s result.** The launch list is not in this public repository, and the wind cache is not here, so the distances were not recomputed at 4.5 m/s. A faster landing shortens the fall by about 1 minute.

| Area | Months | Flights | Normal: median | Normal: 90th percentile | Normal: longest | Normal: over 200 km | High and slow: 90th percentile | High and slow: longest | High and slow: over 200 km |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A | May to Sept | 100 | 60 | 105 | 182 | 0 | 115 | 201 | 1 |
| B | May to Sept | 100 | 56 | 129 | 213 | 1 | 141 | 235 | 1 |
| C | May to Sept | 100 | 61 | 118 | 183 | 0 | 131 | 203 | 1 |
| D | May to Sept | 100 | 66 | 121 | 192 | 0 | 136 | 213 | 1 |
| E | May to Sept | 100 | 65 | 125 | 220 | 1 | 139 | 243 | 1 |
| F | May to Sept | 100 | 64 | 106 | 217 | 1 | 118 | 240 | 1 |
| A | Other | 140 | 124 | 197 | 302 | 14 | 218 | 336 | 24 |
| B | Other | 140 | 110 | 183 | 303 | 10 | 207 | 336 | 20 |
| C | Other | 140 | 123 | 201 | 296 | 18 | 227 | 335 | 25 |
| D | Other | 140 | 123 | 199 | 310 | 14 | 224 | 351 | 23 |
| E | Other | 140 | 117 | 194 | 315 | 12 | 215 | 358 | 21 |
| F | Other | 140 | 111 | 201 | 306 | 15 | 224 | 348 | 20 |

The six areas are not named, because this repository is public. The project owner and the flight planners hold the list.

## What the percentile means

The 90th percentile here is taken over launch days: on 9 of 10 of the days tested, the flight landed closer than this.
It is **not** the 90th percentile wind that Gate G1 asks for. That one describes how unsure the forecast is for a single day, and this study does not measure it.
On launch day it has to come from the forecast itself, for example from the spread between the runs of an ensemble forecast.

## Method

- **Winds:** ERA5, the European weather centre's record of past weather, on a 0.25 degree grid, from [Google's public copy](https://github.com/google-research/arco-era5). 24 pressure levels from 1000 to 5 hPa.
- **Days:** the 3rd, 10th, 17th and 24th of every month from 2021 to 2025, at 17:00 UTC. That is 240 days for each area.
- **Flight:** 5 m/s climb. The fall is faster in thin air and slows to the landing speed, which is given for 1,500 m. The normal case is the corrected full payload in [FLIGHT_BUDGET.md](FLIGHT_BUDGET.md).
- **Ground:** launch and landing at 1,000 m.
- **Path:** 250 m height steps. The wind is read at the balloon's position at each step.

Reproduce it with `python analysis/drift_study.py sites.csv`, and test it with `python -m unittest test_drift_study` in `analysis/`. The tests check the path against a steady wind worked out by hand.

## Limits

- **Not compared with real flights.** One real balloon in [DESIGN_BLUEPRINTS.md](DESIGN_BLUEPRINTS.md) section 8 item 12 came down 411 km away after a very slow fall. That was over northern Germany in December. A failed parachute release or a balloon that floats is not modelled here.
- Winds stay fixed during each flight.
- Heights come from the standard atmosphere, not from the day's real pressure.
- The nearby days in one season are not fully independent, so rare strong winds may be missing.
- Distance alone does not make a landing area safe or legal. Gate G1 still needs a recovery plan for the forecast landing area.
