# How far the wind would carry this flight

As of Dec 26, 2026. This is a simulation with past winds. Our payload has not flown.

The question was whether the no-launch limit in Gate G1 should stay at 400 km forecast drift or drop to 200 km.
**Decided 2026-12-27:** 200 km from May to September, no extra limit from October to April, and 400 km as the absolute limit all year.

- None of the 1,440 flights in the normal case went past 400 km, in any month. The longest went 313 km. A 400 km limit would have stopped none of them.
- From May to September, 3 of 600 went past 200 km. In the other months, 77 of 840 did.
- From the best area, A, no May to September flight went past 200 km in the normal case. The longest went 180 km.
- Tested on 107 real flights, the simulation did not come out short. On average it put the landing slightly too far away.
- A forecast from the evening before launch put the landing within 10 km on 9 of 10 summer days, and the 200 km rule would have stopped every flight that went past 200 km.

## Results

"Normal" is the reviewed two-cut-down design: burst at 32 km and land at 4.5 m/s at 1,500 m [estimated], about 2.6 hours in all. "High and slow" bursts at 33.5 km and lands at 3.5 m/s, about 2.9 hours.
Distances are straight lines from launch to landing, in km. The table was recomputed at 4.5 m/s; the first run at 4.4 m/s gave drifts up to 3 km longer.

| Area | Months | Flights | Normal: median | Normal: 90th percentile | Normal: longest | Normal: over 200 km | High and slow: 90th percentile | High and slow: longest | High and slow: over 200 km |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A | May to Sept | 100 | 59 | 104 | 180 | 0 | 115 | 201 | 1 |
| B | May to Sept | 100 | 56 | 128 | 211 | 1 | 141 | 235 | 1 |
| C | May to Sept | 100 | 61 | 117 | 181 | 0 | 131 | 203 | 1 |
| D | May to Sept | 100 | 66 | 120 | 191 | 0 | 136 | 213 | 1 |
| E | May to Sept | 100 | 65 | 124 | 218 | 1 | 139 | 243 | 1 |
| F | May to Sept | 100 | 63 | 105 | 215 | 1 | 118 | 240 | 1 |
| A | Other | 140 | 123 | 195 | 299 | 14 | 218 | 336 | 24 |
| B | Other | 140 | 109 | 182 | 300 | 9 | 207 | 336 | 20 |
| C | Other | 140 | 122 | 200 | 293 | 14 | 227 | 335 | 25 |
| D | Other | 140 | 122 | 197 | 308 | 14 | 224 | 351 | 23 |
| E | Other | 140 | 116 | 192 | 313 | 12 | 215 | 358 | 21 |
| F | Other | 140 | 110 | 199 | 304 | 14 | 224 | 348 | 20 |

The six areas are not named, because this repository is public. The project owner and the flight planners hold the list.

## What the percentile means

The 90th percentile here is taken over launch days: on 9 of 10 of the days tested, the flight landed closer than this.
It is **not** the 90th percentile wind that Gate G1 asks for. That one describes how unsure the forecast is for a single day, and has to come from the spread between the runs of an ensemble forecast. It is measured under "How uncertain one day's forecast is" below.

## Method

- **Winds:** ERA5, the European weather centre's record of past weather, on a 0.25 degree grid, from [Google's public copy](https://github.com/google-research/arco-era5). 24 pressure levels from 1000 to 5 hPa.
- **Days:** the 3rd, 10th, 17th and 24th of every month from 2021 to 2025, at 17:00 UTC. That is 240 days for each area.
- **Flight:** 5 m/s climb. The fall is faster in thin air and slows to the landing speed, which is given for 1,500 m. The normal case is the corrected full payload in [FLIGHT_BUDGET.md](FLIGHT_BUDGET.md).
- **Ground:** launch and landing at 1,000 m.
- **Path:** 250 m height steps. The wind is read at the balloon's position at each step.

Reproduce it with `python analysis/drift_study.py sites.csv`, and test it with `python -m unittest test_drift_study` in `analysis/`. The tests check the path against a steady wind worked out by hand.

## Checked against real flights

[Edge of Space Sciences](https://github.com/edgeofspace/historicaldata), a Colorado balloon group, publishes the tracks of its flights. 107 of them, on 71 days from 2019 to 2026, were simulated with the winds of their own hour and place. The real drifts were 12 to 208 km.

"Miss" is the distance between the simulated and the real landing. "Too far" is how much longer the simulated drift was than the real one on average, with its 95% range.

| Simulated with | Flights | Median miss | 90th percentile miss | Largest miss | Too far by |
|---|---:|---:|---:|---:|---:|
| The balloon's real height all the way (tests the winds) | 107 | 4.6 km | 10.6 km | 21.2 km | 1.9 km (1.0 to 2.9) |
| Its own burst height, climb rate and fall time | 107 | 7.2 km | 14.9 km | 22.9 km | 5.0 km (3.8 to 6.2) |
| The same planned numbers for every flight | 107 | 13.6 km | 29.3 km | 50.1 km | 6.1 km (3.0 to 9.6) |
| Same planned numbers, May to September only | 32 | 8.5 km | 20.4 km | 26.3 km | -0.2 km (-3.4 to 3.5) |
| Same planned numbers, real drift over 100 km | 38 | 17.4 km | 33.5 km | 50.1 km | 5.5 km (-1.6 to 13.3) |

So the simulation does not come out short on these flights, including the longer ones. The last three rows show what not knowing the burst height, climb and fall in advance costs: it roughly triples the miss.

What this does not show:

- The planned numbers are the middle values of these same flights (burst 28.7 km, climb 6.0 m/s, landing 4.9 m/s), so a real plan would do a little worse. Ours is higher and slower: 32 km, 5 m/s and 4.5 m/s.
- Weather balloons go up near Denver every day and feed the wind record. Winds may be less well known where stations are further apart.
- These winds are the record, not a forecast. The next section covers forecasts.

Eight more flights in the source were left out: two outside the wind grid, two with gaps over 10 minutes, three without a recorded launch or landing, and one that never reached 15 km.
`analysis/drift_check.csv` holds the result for each flight. Rebuild it with `python analysis/drift_check.py FLIGHTS`, where FLIGHTS is `output/csv` in a clone of the source.

## How uncertain one day's forecast is

[NOAA's ensemble forecast](https://registry.opendata.aws/noaa-gefs/) (GEFS) is run 30 times for the same hour with slightly different starts. The normal flight was flown through all 30 runs from each of the six areas, for the same 240 days as above, and compared with the flight through the wind record.
"Miss" is the distance between the middle of the 30 landings and the landing in the wind record.

| Forecast made | Months | Flights | Median miss | 90th percentile miss | Largest miss | Went past the forecast's 90th percentile |
|---|---|---:|---:|---:|---:|---:|
| 18 hours ahead | May to Sept | 600 | 5 km | 10 km | 21 km | 12% |
| 18 hours ahead | Other | 840 | 6 km | 12 km | 26 km | 17% |
| 66 hours ahead | May to Sept | 600 | 11 km | 23 km | 65 km | 11% |

- **The 200 km rule works on a forecast.** From May to September, 3 of 600 flights went past 200 km. The rule would have stopped all 3, and no others, with the 18-hour forecast. With the 66-hour one it would have stopped the same 3 and 1 more.
- **The 90th percentile is honest in summer.** It should be passed about 10% of the time, and was passed 11 to 12% of the time. In the other months it is a little too narrow.
- **Decide on the evening before.** Use the 66-hour forecast only to decide whether to prepare and travel.
- **The balloon is less certain than the wind.** Not knowing the burst height, climb and fall in advance cost a median of 13.6 km on the real flights above, against 5 km for the forecast. So the launch-day forecast must also be run with a late burst and slow fall, not only with the 30 wind runs.

The six areas share the same weather, so 600 flights are 100 separate days. Only 3 of them test the 200 km rule itself.
Only the summary is published, because daily drifts could be matched to a place. Rebuild it with `python analysis/forecast_check.py sites.csv`; it downloads about 100 GB.

## Limits

- **Partly open: comparison with real flights.** The check above covers Colorado, drifts up to 208 km and bursts mostly below ours. It has not been done for our launch area, or for the 411 km flight in [DESIGN_BLUEPRINTS.md](DESIGN_BLUEPRINTS.md) section 8 item 12, which was over northern Germany in December and fell very slowly.
- A failed parachute release or a balloon that floats is not modelled here.
- Winds stay fixed during each flight.
- Heights come from the standard atmosphere, not from the day's real pressure.
- The nearby days in one season are not fully independent, so rare strong winds may be missing.
- Distance alone does not make a landing area safe or legal. Gate G1 still needs a recovery plan for the forecast landing area.
