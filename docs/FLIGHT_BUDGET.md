# Mass, lift, climb, burst and landing budget

As of Dec 26, 2026. This is a calculation on paper. Nothing here has been weighed, filled or flown.
Reproduce it with `python analysis/flight_budget.py`, and check the model with `--check`.

## 1. Result

- **As written, the full payload does not lift off.** 98 cu ft of helium lifts 2.87 kg. The balloon and full payload weigh 3.18 kg.
- **As written, it also lands too fast.** The 3 ft parachute gives 7.5 m/s with full bays and 5.5 m/s with empty ones. The limit is 5 m/s.
- **Proposed change:** a 1500 g balloon, a 6 ft parachute and about 160 to 180 cu ft of helium per flight. The full payload then climbs at 5 m/s, bursts near 32 km and lands at 4.1 to 4.4 m/s.
- **One 219 cu ft tank covers one flight, not two.** This holds for every corrected case below.

| Case | Balloon | Load kg | Helium cu ft | Neck lift kg | Climb m/s | Burst km | Chance of 30 km | Chute ft | Landing m/s, sea level / 1,500 m |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Plan as written, full bays, 98 cu ft | Totex 1200 | 1.98 | 98 | 1.67 | does not lift | - | 0% | 3 | 7.5 / 8.1 |
| Plan as written, empty bays, 98 cu ft | Totex 1200 | 1.08 | 98 | 1.67 | 4.0 | 34.0 | 94% | 3 | 5.5 / 6.0 |
| Corrected, empty bays | Totex 1200 | 1.45 | 128 | 2.55 | 5.0 | 32.3 | 82% | 6 | 3.2 / 3.5 |
| Corrected, 450 g in bays | Totex 1200 | 1.90 | 147 | 3.10 | 5.0 | 31.4 | 71% | 6 | 3.7 / 4.0 |
| Corrected, full bays | Totex 1200 | 2.35 | 166 | 3.65 | 5.0 | 30.6 | 60% | 6 | 4.1 / 4.4 |
| Corrected, empty bays | Totex 1500 | 1.45 | 141 | 2.62 | 5.0 | 33.4 | 91% | 6 | 3.2 / 3.5 |
| Corrected, 450 g in bays | Totex 1500 | 1.90 | 160 | 3.17 | 5.0 | 32.6 | 85% | 6 | 3.7 / 4.0 |
| Corrected, full bays | Totex 1500 | 2.35 | 178 | 3.72 | 5.0 | 31.9 | 77% | 6 | 4.1 / 4.4 |
| Corrected, full bays | Totex 2000 | 2.35 | 199 | 3.82 | 5.0 | 33.3 | 90% | 6 | 4.1 / 4.4 |

Every number in the table is **[estimated]**. "Load" is everything below the balloon neck. "Corrected" adds the masses in section 2.
The chance of reaching 30 km uses the scatter of past flights (section 3). It leaves out errors in our own masses and filling.

## 2. Masses

The first two rows use the gondola masses in DESIGN_BLUEPRINTS section 2 (1,852 g full, 952 g empty), the maker's parachute mass, and 60 g for the cutdown and cord. The corrected rows add 266 g that the blueprint table leaves out or counts low:

| Item | Added | Basis |
|---|---:|---|
| Printed parts | 162 g | [estimated] The print list in section 6.2 adds up to 276 g of flight parts. The mass table counts 85 g, about 15 g for the battery sled and about 14 g for the camera frame |
| Two pairs of hand warmers | 74 g | [measured by others] 29.7 g each in the student report cited in section 8 item 8, so 119 g for four. The table has 45 g |
| Electronics bag and drying agent | 30 g | [estimated] Added by section 8 item 8, with no mass yet |

The corrected full gondola is 2,118 g (4.67 lb). That is under the 6 lb package limit.

**Weight-to-size check, 14 CFR 101.1(a)(4)(i).** The rule applies to packages over 4 lb. It divides weight in ounces by the area of the smallest face in square inches, and the limit is 3. Ours is 74.7 oz / 116.25 sq in = **0.64**, so it passes. This assumes the 300 x 250 mm face is the smallest surface and leaves out the boom plate. Someone must confirm this against the current rule, and that the cord to the balloon parts below the rule's 50 lb force.

## 3. Does the model match real flights?

The [UKHAS flight table](https://ukhas.org.uk/doku.php?id=general%3Aflight_data) lists real flights with their payload, neck lift, climb rate and burst height. `analysis/ukhas_flights.csv` holds 36 of its rows, copied by an automated reader and not proofread by a person. The check uses the 23 with a payload of 500 g or more and no float.

| Flown minus model | Mean | Spread (1 standard deviation) |
|---|---:|---:|
| Climb rate, 23 flights | -0.05 m/s | 0.61 m/s |
| Burst height, 23 flights | +2.6 km | 2.5 km |
| Burst height, the 4 Totex or Kaymont flights | -1.0 km | 1.8 km |

Most of those flights used Hwoyee balloons, which beat the model. Ours are Totex, and the four Totex-type flights averaged 1.0 km below it. The chances in section 1 therefore take no credit for the average gain. If the 1.0 km shortfall is real, they are too high.

## 4. Method

- **Air:** 1976 US Standard Atmosphere.
- **Lift:** the mass of air displaced minus the mass of helium. Tank volume is taken at 1 atm and 70 F. Pure gas, no leaks and no gas left in the tank, so order extra.
- **Climb:** drag coefficient 0.25 for these balloons, at launch conditions.
- **Burst:** gas at the same temperature and pressure as the air, until the balloon reaches its rated diameter (8.63 m for 1200 g, 9.44 m for 1500 g, 10.54 m for 2000 g). Drag coefficients and diameters are those in the [CUSF burst calculator](https://github.com/adamgreig/cusf-burst-calc), which credits the maker's data.
- **Landing:** drag area averaged over the [maker's ratings](https://the-rocketman.com/recovery-html/) at four speeds. It matches each rating within 7%.

## 5. Proposed changes, for approval before any order

| Change | Why | Cost against the parts list |
|---|---|---|
| 1200 g balloon to 1500 g | 77% chance of 30 km with full bays, against 60% | About +$15 each ([$125](https://weatherscientific.com/products/kaymont-hab-1500-balloons) against $110) |
| 3 ft parachute to 6 ft | The 5 ft one lands the corrected full gondola at 5.2 m/s on a site 1,500 m up, over the limit | +$20 ($65.50 against $45.50) |
| One 219 cu ft tank per flight | See section 1 | Up to +$297 for the second flight |

That is up to $347 before tax and shipping, or about $382 with the parts list's 10% allowance. The parts list shows $868 of headroom.

Limiting the bays to 450 g in total instead of 900 g raises the chance of 30 km to about 85%. A 2000 g balloon reaches about 90% with full bays, but uses 199 cu ft of the 219 and needs a wider filler.

## 6. Still open

- Weigh every part. The masses are the weakest input.
- **Cut the burst balloon away.** If 1.5 kg of torn latex stays attached, the full payload lands at about 5.7 m/s on a site 1,500 m up even under the 6 ft parachute. The cutdown must also fire after burst.
- Measure the landing speed in test T5 and the neck lift with a scale at filling.
- Ask the balloon maker for its lift and burst data. The shop pages give only ranges.
