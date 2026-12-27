# Mass, lift, climb, burst and landing budget

As of Dec 26, 2026. This is a calculation on paper. Nothing here has been weighed, filled or flown.
Reproduce it with `python analysis/flight_budget.py`, and check the model with `--check`.

Every mass, lift, climb, burst and landing number below is **[estimated]** unless another label is given. No part of this payload has been weighed. If a number is not known, the text says unknown.

## 1. Result

- **As written, the full payload does not lift off.** 98 cu ft of helium lifts 2.87 kg [estimated]. The balloon and full payload weigh 3.18 kg [estimated].
- **As written, it also lands too fast.** The 3 ft parachute gives 7.5 m/s with full bays and 5.5 m/s with empty ones [estimated]. The limit is 5 m/s [target].
- **Paper design now used by the parts list:** a 1500 g balloon, a 6 ft parachute, two independent cut-downs, and one 219 cu ft helium tank per flight. With full bays the payload climbs at 5 m/s, bursts near 32 km and lands at 4.2 to 4.5 m/s, **if the burst latex is cut away**.
- **Cutdown after burst is required.** If 1.5 kg of torn latex stays on the train, the full design lands at 5.7 m/s on a site 1,500 m up, over the 5 m/s limit. The 6 ft chute can carry only 0.58 kg of leftover latex and still land at 5 m/s on that site. How much latex actually stays attached is unknown.
- **One 219 cu ft tank covers one flight, not two.** The full-bay fill target is 180 cu ft [estimated]. Fill loss is unknown.

| Case | Balloon | Load kg | Helium cu ft | Neck lift kg | Climb m/s | Burst km | Chance of 30 km | Chute ft | Landing m/s, sea level / 1,500 m |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Plan as written, full bays, 98 cu ft | Totex 1200 | 1.98 | 98 | 1.67 | does not lift | - | 0% | 3 | 7.5 / 8.1 |
| Plan as written, empty bays, 98 cu ft | Totex 1200 | 1.08 | 98 | 1.67 | 4.0 | 34.0 | 94% | 3 | 5.5 / 6.0 |
| Design, empty bays | Totex 1500 | 1.48 | 142 | 2.66 | 5.0 | 33.3 | 91% | 6 | 3.3 / 3.5 |
| Design, 450 g in bays | Totex 1500 | 1.93 | 161 | 3.21 | 5.0 | 32.6 | 84% | 6 | 3.8 / 4.0 |
| Design, full bays | Totex 1500 | 2.38 | 180 | 3.76 | 5.0 | 31.9 | 77% | 6 | 4.2 / 4.5 |

"Load" is everything below the balloon neck: gondola, parachute, two cut-downs, cord and swivels. Design rows use the corrected gondola masses in section 2 and 95 g of train. The chance of reaching 30 km uses the scatter of past flights (section 3). It leaves out errors in our own masses and filling.

Neck lift is gross lift minus balloon mass. Free lift is neck lift minus load. For the full-bay design those three numbers are 5.26 kg gross, 3.76 kg neck lift and 1.38 kg free lift [estimated]. At filling, neck lift is the number to read on a scale. That scale reading is unknown until a fill.

| Design case | Free lift kg | Tank left cu ft | Landing if cut m/s at 1,500 m | Landing with 1.5 kg latex m/s at 1,500 m | Latex the chute can still carry kg | Lift | Land if cut | Land with 1.5 kg latex |
|---|---:|---:|---:|---:|---:|---|---|---|
| Empty bays | 1.18 | 77 | 3.5 | 5.0 | 1.48 | pass | pass | FAIL |
| 450 g in bays | 1.28 | 58 | 4.0 | 5.4 | 1.03 | pass | pass | FAIL |
| Full bays | 1.38 | 39 | 4.5 | 5.7 | 0.58 | pass | pass | FAIL |

The empty-bay remnant case is 5.01 m/s, which the table rounds to 5.0 and which still fails the 5 m/s limit.

## 2. Masses

The first comparison used the gondola masses in DESIGN_BLUEPRINTS section 2 (1,852 g full, 952 g empty), the maker's parachute mass, and 60 g for one cutdown and cord. The design rows add 266 g that the blueprint table leaves out or counts low, and a second cutdown:

| Item | Mass | Basis |
|---|---:|---|
| Printed parts added | 162 g | [estimated] The print list in section 6.2 adds up to 276 g of flight parts. The mass table counts 85 g |
| Two pairs of hand warmers added | 74 g | [measured by others] 29.7 g each in the student report cited in DESIGN_BLUEPRINTS section 8 item 8 |
| Electronics bag and drying agent | 30 g | [estimated] |
| 6 ft parachute | 170 g | [typical] maker, 6.0 oz |
| First cutdown, cord and swivels | 60 g | [estimated] |
| Second independent cutdown | 35 g | [estimated] same class as the first. A chosen part has not been picked, so its mass is unknown |

The design full gondola is 2,118 g (4.67 lb) [estimated]. That is under the 6 lb package limit. The design load under the neck is 2,383 g [estimated].

**Weight-to-size check, 14 CFR 101.1(a)(4)(i).** The rule applies to packages over 4 lb. It divides weight in ounces by the area of the smallest face in square inches, and the limit is 3. Ours is 74.7 oz / 116.25 sq in = **0.64** [estimated], so it passes on paper. This assumes the 300 x 250 mm face is the smallest surface and leaves out the boom plate. Someone must confirm this against the current rule, and that the cord to the balloon parts below the rule's 50 lb force.

## 3. Does the model match real flights?

The [UKHAS flight table](https://ukhas.org.uk/doku.php?id=general%3Aflight_data) lists real flights with their payload, neck lift, climb rate and burst height. `analysis/ukhas_flights.csv` holds 36 of its rows, copied by an automated reader and not proofread by a person. The check uses the 23 with a payload of 500 g or more and no float.

| Flown minus model | Mean | Spread (1 standard deviation) |
|---|---:|---:|
| Climb rate, 23 flights | -0.05 m/s | 0.61 m/s |
| Burst height, 23 flights | +2.6 km | 2.5 km |
| Burst height, the 4 Totex or Kaymont flights | -1.0 km | 1.8 km |

Those flown values are [measured by others]. Most of those flights used Hwoyee balloons, which beat the model. Ours are Totex, and the four Totex-type flights averaged 1.0 km below it. The chances in section 1 therefore take no credit for the average gain. If the 1.0 km shortfall is real, they are too high.

The shop page for the 1500 g balloon gives a burst range of 105,000–115,000 ft with a 4 lb payload [typical, retailer page, read 2026-12-26]. That range is not this model's burst height, and our full load is heavier than 4 lb.

## 4. Method

- **Air:** 1976 US Standard Atmosphere. [typical]
- **Lift:** the mass of air displaced minus the mass of helium. Tank volume is taken at 1 atm and 70 F. Pure gas, no leaks and no gas left in the tank, so order extra. Fill loss is unknown.
- **Climb:** drag coefficient 0.25 for these balloons, at launch conditions. [typical, CUSF burst calculator]
- **Burst:** gas at the same temperature and pressure as the air, until the balloon reaches its rated diameter (9.44 m for 1500 g). Drag coefficients and diameters are those in the [CUSF burst calculator](https://github.com/adamgreig/cusf-burst-calc), which credits the maker's data. [typical]
- **Landing:** drag area averaged over the [maker's ratings](https://the-rocketman.com/recovery-html/) at four speeds. It matches each rating within 7%. [typical]
- **Neck lift:** gross lift minus the 1.50 kg balloon. The fill crew still has to measure it. [estimated until that weighing]
- **Altitude in flight:** GPS. The BME280 is specified only down to 300 hPa, about 9 km, so it cannot measure pressure at balloon altitude. See DESIGN_BLUEPRINTS section 8 item 5.

## 5. Parts now on the shopping list

Tyler accepted this paper change on 2026-12-26. Purchases remain zero until the funding gate.

| Change | Why | Cost against the 2026-12-25 parts list |
|---|---|---|
| 1200 g balloon to 1500 g | 77% chance of 30 km with full bays, against 60% on a 1200 g balloon | +$5 each ($115 sale price at Scientific Sales, read 2026-12-26, against $110) |
| 3 ft parachute to 6 ft | The 5 ft chute lands the full design at 5.3 m/s on a site 1,500 m up, over the limit | +$20 ($65.50 against $45.50) |
| One 219 cu ft tank per flight | See section 1 | +$297 for the second flight, using the same published rental example |
| Second independent cutdown | 14 CFR 101.35 asks for two payload cut-downs that operate independently. The burst also has to drop the latex | Price unknown. No part has been chosen |

The three priced lines are +$327 before tax and shipping, or about $360 with the parts list's 10% allowance. The revised priced total is in `PARTS_LIST.md`. Cutdown hardware is not in that total.

A 2000 g balloon still reaches about 90% with full bays, but uses 199 cu ft of the 219 and needs a wider filler. It is not the design.

## 6. Still open

- Weigh every part. The masses are the weakest input.
- **Cut the burst balloon away.** After burst, at least one cutdown must fire. Remnant mass after a real burst is unknown. With full bays, more than 0.58 kg of latex left on the train fails the 5 m/s landing check at 1,500 m.
- Choose two independent cut-downs. Their mass, price and cold behaviour are unknown.
- Measure the landing speed in test T5 and the neck lift with a scale at filling.
- Ask the balloon maker for its lift and burst data. The shop pages give only ranges.
- Fill loss from a 219 cu ft tank is unknown. The paper leftover is 39 cu ft on the full-bay design.
- GPS altitude error at 30 km is unknown until the receiver is tested. It is still the primary altitude.
- Power, heating and the 200–400 km radio link are paper studies in `POWER_HEATING_BUDGET.md` and `RADIO_LINK_BUDGET.md`. None of those numbers is a hardware measurement.
