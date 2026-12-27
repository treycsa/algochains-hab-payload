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
- 44 of the 107 records end shortly before the landing, less than 2 km above their first position. Here their last position stands for the landing.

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

## Where it will land, estimated during the flight

`ground/predict.py` needs no forecast and no internet. The balloon drifts with the wind, so its climb measures the wind at every height, and the parachute then falls through the same heights. How fast it falls is measured on the way down.

It was tested on the 107 real flights above. The records of 63 of them, on 48 days, go down to the landing. The other 44 end in the air, so nobody can say how far off an estimate was, and they are left out.
Each flight was played back as our station would hear it: at most one position in every 10 s (the records hold one about every 18 s), 5% of them lost. The records begin in the air, so 15 minutes on the ground were put before them. Only the first estimate at each height counts. Every flight had the same plan: burst at 28.8 km, landing at 5.0 m/s.

The days were dealt out in turn. The numbers in the program were chosen on 25 of them (34 flights). The other 23 days (29 flights) were played after that. All distances are rounded up.

| First estimate | Flights | Half landed within | Nine in ten within | Largest miss | From the newest position to the landing, half within | On the days it was built with, half and nine in ten |
|---|---:|---:|---:|---:|---:|---:|
| Climbing, at 20 km | 28 | 12.0 km | 28.5 km | 30.1 km | 36.6 km | 11.4 and 28.3 km |
| Climbing, at 25 km | 26 | 5.1 km | 14.6 km | 20.0 km | 33.4 km | 6.1 and 21.6 km |
| After the burst | 29 | 3.2 km | 9.8 km | 21.7 km | 30.6 km | 2.8 and 9.9 km |
| Falling, 20 km above the ground | 28 | 1.9 km | 4.7 km | 5.1 km | 29.4 km | 2.1 and 3.6 km |
| 15 km | 28 | 2.1 km | 5.0 km | 6.2 km | 25.6 km | 2.4 and 4.1 km |
| 10 km | 28 | 1.7 km | 3.6 km | 4.5 km | 18.6 km | 1.7 and 3.2 km |
| 5 km | 28 | 1.2 km | 3.9 km | 7.5 km | 6.7 km | 1.6 and 2.6 km |
| 3 km | 28 | 0.9 km | 2.0 km | 6.1 km | 2.6 km | 1.2 and 2.2 km |
| 2 km | 28 | 0.7 km | 1.8 km | 4.2 km | 1.8 km | 0.8 and 1.9 km |
| 1 km | 28 | 0.4 km | 2.4 km | 4.0 km | 1.0 km | 0.7 and 1.4 km |

For each height the program shows the larger figure of the two groups.
With satellite messages alone, one position every 5 minutes or every 2 minutes from 25 km on, it was about as good. These larger figures are then 2.9 and 8.8 km after the burst, 1.4 and 3.5 km from 5 km up.

**Higher bursts:** ours is planned higher than most of these. Only 11 of them burst above 31 km, 9 of which are in the group that the program was built with. They were farther off until their fall was measured, and as good as the others from then on. For a flight that is or will be so high, the program shows their figures:

| First estimate, half and nine in ten | Burst above 31 km | The larger figure of all |
|---|---:|---:|
| Climbing, at 20 km | 15.1 and 30.5 km | 12.0 and 28.5 km |
| Climbing, at 25 km | 12.9 and 21.7 km | 6.1 and 21.6 km |
| After the burst | 7.0 and 17.8 km | 3.2 and 9.9 km |

**Failed parachutes:** two of the 63 did not hold and landed at 14 and 16 m/s. Just after the burst the program can only use the planned speed. It was 21.6 and 17.8 km off. By radio it said after one minute that they fall too fast, and showed no figures from then on. When their fall was measured, 2 and 2.5 minutes after the burst, it was 5.5 and 2.9 km off. By satellite it said so 4.5 and 6.5 minutes after the burst. Until then it still showed figures for the second one, and was 17.6 km off. This is why the rows below "After the burst" have fewer flights.

**What changed after the first look:** a reviewer then flew made-up flights with other troubles, such as a balloon that leaks or floats, a parachute that opens late or tears, or a single wrong height or date. The program showed figures for some of them although it was far off. It got rules for these. A second look found that it could hide the newest position after a long silence, take a place where the balloon hung in the air for the launch site, and believe a wrong date. A third look found that a slow clock in the computer then hid the newest positions. All flights were played again after each look. The rules moved one of 1,103 figures, by less than 0.1 km, and took one away: the first estimate by satellite for one of the failed parachutes. The wait on the ground was new as well, and it moved others by up to 0.3 km. No number was chosen to make the figures of the 23 days better.

What this does not show:

- All flights are by one group, in one area, with that group's parachutes. Ours is planned to burst higher and to land a little slower, so it stays in the wind for longer.
- With 26 to 29 flights, "nine in ten" is a rough figure. One flight more or less moves it by kilometres.
- The flights whose records end in the air may be the harder ones.
- A balloon that leaks, floats or stays attached is not in these flights. The program can only notice it by the speed: not before it happens, and not if the balloon still holds the payload and lets it down like something that lands at 3 to 9 m/s. In made-up flights of that kind in strong wind it was up to 44 km off, with "nine in ten within 17.8 km" next to it. That was in the first three minutes after the burst, and now and then for longer if it came down like something that lands at about 3 m/s. It now says when the fall is much slower than planned.

`analysis/predict_check.csv` holds the misses for each flight, without positions. Summarise it with `python analysis/predict_check.py`. With `--rebuild` it is made again from the source. A test plays three made-up flights, so nobody can change a rule and forget to make the table again.

## Limits

- **Partly open: comparison with real flights.** The check above covers Colorado, drifts up to 208 km and bursts mostly below ours. It has not been done for our launch area, or for the 411 km flight in [DESIGN_BLUEPRINTS.md](DESIGN_BLUEPRINTS.md) section 8 item 12, which was over northern Germany in December and fell very slowly.
- A failed parachute release or a balloon that floats is not modelled here.
- Winds stay fixed during each flight.
- Heights come from the standard atmosphere, not from the day's real pressure.
- The nearby days in one season are not fully independent, so rare strong winds may be missing.
- Distance alone does not make a landing area safe or legal. Gate G1 still needs a recovery plan for the forecast landing area.
