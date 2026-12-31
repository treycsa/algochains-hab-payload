# Mass, lift, climb, burst and landing budget

As of Dec 27, 2026, with the inner box and the heater's own cells. This is a calculation on paper. Nothing here has been weighed, filled or flown.
Reproduce it with `python analysis/flight_budget.py`, and check the model with `--check`.

Every mass, lift, climb, burst and landing number below is **[estimated]** unless another label is given. No part of this payload has been weighed. If a number is not known, the text says unknown.

The 1500 g balloon, 6 ft parachute, and one-tank-per-flight rewrite is a proposal on this pull request. Owner acceptance is not recorded on the public pull request. Blueprint section 8 records the 2026-12-27 balloon, parachute, and helium decisions.

## 1. Result

- **As written, the full payload does not lift off.** 98 cu ft of helium lifts 2.87 kg [estimated]. The balloon and full payload weigh 3.18 kg [estimated].
- **As written, it also lands too fast.** The 3 ft parachute gives 7.5 m/s with full bays and 5.5 m/s with empty ones [estimated]. The limit is 5 m/s [estimated mission target].
- **Proposed paper design:** a 1500 g balloon, a 6 ft parachute, two independent cut-downs, and one 219 cu ft helium tank per flight. With full bays the model climbs at 5.0 m/s [estimated] by construction of the fill, bursts near 31.8 km [estimated], and lands at 4.2 m/s at sea level and 4.5 m/s at 1,500 m [estimated], **only if the burst latex is cut away**. That is in standard air and without the heavier cut-downs and the reflector. Section 2 has the figures that decide. Those landing speeds are paper results on unweighed masses.
- **Lift is not a closed pass.** The full-bay fill target is 182 cu ft [estimated]. Paper leftover from one 219 cu ft tank is 37 cu ft [estimated], about 21% of that fill. Fill loss is unknown. The climb figure holds only if fill loss stays inside that leftover and the fill actually reaches the target. If fill loss is larger than the leftover, the tank cannot supply the modelled fill.
- **Cutdown after burst is required.** If 1.5 kg of torn latex stays on the train, the full design lands at 5.8 m/s on a site 1,500 m up [estimated], over the 5 m/s limit. The 6 ft chute can carry only 0.54 kg of leftover latex and still land at 5 m/s on that site [estimated]. How much latex actually stays attached is unknown.
- **One 219 cu ft tank covers one flight, not two.** The full-bay fill target is 182 cu ft [estimated]. Fill loss is unknown.

| Case | Balloon | Load kg | Helium cu ft | Neck lift kg | Climb m/s | Burst km | Chance of 30 km | Chute ft | Landing m/s, sea level / 1,500 m |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Plan as written, full bays, 98 cu ft | Totex 1200 | 1.98 | 98 | 1.67 | does not lift | - | 0% | 3 | 7.5 / 8.1 |
| Plan as written, empty bays, 98 cu ft | Totex 1200 | 1.08 | 98 | 1.67 | 4.0 | 34.0 | 94% | 3 | 5.5 / 6.0 |
| Design, empty bays | Totex 1500 | 1.53 | 144 | 2.72 | 5.0 | 33.3 | 90% | 6 | 3.3 / 3.6 |
| Design, 450 g in bays | Totex 1500 | 1.98 | 163 | 3.27 | 5.0 | 32.5 | 84% | 6 | 3.8 / 4.1 |
| Design, full bays | Totex 1500 | 2.43 | 182 | 3.82 | 5.0 | 31.8 | 76% | 6 | 4.2 / 4.5 |

Every number in the table is [estimated]. "Load" is everything below the balloon neck: gondola, parachute, two cut-downs, cord and swivels. Design rows use the corrected gondola masses in section 2 and 95 g of train [estimated]. The chance of reaching 30 km uses the scatter of past flights (section 3) and is [estimated]. It leaves out errors in our own masses and filling.

Neck lift is gross lift minus balloon mass. Free lift is neck lift minus load. For the full-bay design those three numbers are 5.32 kg gross, 3.82 kg neck lift and 1.39 kg free lift [estimated]. At filling, neck lift is the number to read on a scale. That scale reading is unknown until a fill.

| Design case | Free lift kg | Tank left cu ft | Landing if cut m/s at 1,500 m | Landing with 1.5 kg latex m/s at 1,500 m | Latex the chute can still carry kg | Lift | Land if cut | Land with 1.5 kg latex |
|---|---:|---:|---:|---:|---:|---|---|---|
| Empty bays | 1.19 | 75 | 3.6 | 5.1 | 1.44 | conditional | paper if latex cut away | FAIL |
| 450 g in bays | 1.29 | 56 | 4.1 | 5.4 | 0.99 | conditional | paper if latex cut away | FAIL |
| Full bays | 1.39 | 37 | 4.5 | 5.8 | 0.54 | conditional | paper if latex cut away | FAIL |

Every number in that table is [estimated]. Lift is conditional: fill loss is unknown, and the full-bay leftover is 37 cu ft [estimated]. Landing if cut is a paper result on unweighed masses, and only if the burst latex is cut away.

## 2. Masses

The first comparison used the earlier blueprint table (1,852 g full, 952 g empty), which counted warmers at 45 g, the maker's parachute mass, and 60 g for one cutdown and cord. The current blueprint table counts two pairs of warmers at 119 g, so it is 1,926 g full and 1,026 g empty. The design rows then add the items that table still leaves out, and a second cutdown:

| Item | Mass | Basis |
|---|---:|---|
| Printed parts added | 57 g | [estimated] Was 162 g. The inner box makes both printed decks and the battery sled unnecessary, and a small board plate replaces them: 105 g less |
| Inner foam box | 59 g | [estimated] 0.12 m² at the outer box's 478 g for each square metre |
| Heater's four cells | 60 g | [estimated] ruled 2026-12-27 |
| Heater's cell holder, second pad and second switch | 20 g | [estimated] A [holder](https://www.adafruit.com/products/3859) for four is 13 g |
| Main cell holders | 12 g | [estimated] Two bought ones weigh 27 g, and the mass table counts 15 g for a sled |
| Two pairs of hand warmers | 119 g in the blueprint table | [measured by others] 29.7 g each in the student report cited in DESIGN_BLUEPRINTS section 8 item 8. The earlier table counted 45 g, so the correction is 74 g |
| Electronics bag and drying agent | 30 g | [estimated] |
| 6 ft parachute | 170 g | [typical] maker, 6.0 oz |
| First cutdown, cord and swivels | 60 g | [estimated] |
| Second independent cutdown | 35 g | [estimated] same class as the first. A chosen part has not been picked, so its mass is unknown |

**The landing that decides** is on a 35 °C day at 1,500 m, with the heavier cut-downs and the reflector on the train (`python analysis/requirements.py`):

| Case | Train | Landing | With a parachute 7% worse |
|---|---:|---:|---:|
| Flight 1, 450 g in the bays | 2.26 kg | 4.60 m/s | 4.92 m/s |
| Full bays, 900 g | 2.71 kg | **5.03 m/s** | 5.38 m/s |
| Flight 1, if the printed decks and the sled stayed | 2.37 kg | 4.70 m/s | **5.03 m/s** |

- **The 450 g limit of flight 1 holds.** Full bays miss 5 m/s on paper.
- **Until 2026-12-27 no table counted the inner box's foam.** Taking out the printed decks makes up for it. That is why they have to go: with them, flight 1 has no room left for a poor parachute.

**Changes that no table above holds yet [estimated].** They wait until the real foam is weighed, so that the tables change only once.

| Change | Weight |
|---|---:|
| Foam posts under the camera and the backup tracker | +19 g |
| Strips under the inner box, 130 mm long | +15 g |
| Four foam feet under the base | +10 g |
| Plywood for the rods of the camera's plate | +9 g |
| Fuse for the heater's cells | +5 g |
| Aluminium plate for the converter that feeds the bays, with its holder (`THIN_AIR.md`) | +4 g |
| Four corner angles for the sling, in foam of 25 psi (44 g in foam of 15 psi) | +27 g |
| Outer box: walls 210 mm high instead of 250, window cut out | −23 g |
| Printed bay rails out, foam stops in | −6 g |
| **Together** | **+60 g** |

- **Flight 1 then lands at about 4.66 m/s, and at 4.98 with a parachute 7% worse.** The limit is 5, and about 14 g are left. In foam of 15 psi it is 5.00, and nothing is left.
- **Whoever adds a part from now on takes the same weight out.**
- **The next place to save is T2.** The box carries both hand warmers (119 g) and a heater (about 80 g). If one of them alone keeps the cells above their limit in the cold test, the other stays home. After that the load in the bays goes down.

The design full gondola is 2,164 g (4.77 lb) [estimated]. That is over the 4 lb weight-to-size trigger and under the 6 lb package limit. The design load under the neck is 2,429 g [estimated].

**Weight-to-size check, 14 CFR 101.1(a)(4)(i).** The rule applies to packages over 4 lb. It divides weight in ounces by the area of the smallest face in square inches, and the limit is 3. Ours is 76.3 oz / 116.25 sq in = **0.66** [estimated]. That figure is unconfirmed. This assumes the 300 x 250 mm face is the smallest surface and leaves out the boom plate. Someone must confirm this against the current rule, and that the cord to the balloon parts below the rule's 50 lb force. This is not a closed pass.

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

## 5. Parts proposed for the shopping list

This rewrite is a proposal on this pull request. Owner acceptance is not recorded on the public pull request. Blueprint section 8 records the 2026-12-27 balloon, parachute, and helium decisions. Purchases remain zero until the funding gate.

| Change | Why | Cost against the 2026-12-25 parts list |
|---|---|---|
| 1200 g balloon to 1500 g | 76% chance of 30 km with full bays [estimated], against 59% on a 1200 g balloon [estimated] | +$5 each ($115 sale price at Scientific Sales, read 2026-12-26, against $110) |
| 3 ft parachute to 6 ft | The 5 ft chute lands the full design at 5.3 m/s on a site 1,500 m up [estimated], over the limit | +$20 ($65.50 against $45.50). 6 ft stock is unknown |
| One 219 cu ft tank per flight | See section 1 | +$237 for the second flight (gas $207 + rental $30). The $60 filler stays on the first tank, because the shop says you own it |
| Second independent cutdown | 14 CFR 101.35 asks for two payload cut-downs that operate independently. The burst also has to drop the latex | Price unknown. No part has been chosen |

The three priced lines are +$267 before tax and shipping, or about $294 with the parts list's 10% allowance. The revised priced total is in `PARTS_LIST.md`. Cutdown hardware is not in that total.

A 2000 g balloon still reaches about 90% with full bays [estimated], but uses 201 cu ft of the 219 and needs a wider filler. It is not the design.

## 6. Still open

- Weigh every part. The masses are the weakest input.
- **Cut the burst balloon away.** After burst, at least one cutdown must fire. Remnant mass after a real burst is unknown. With full bays, more than 0.54 kg of latex left on the train [estimated] fails the 5 m/s landing check at 1,500 m.
- Choose two independent cut-downs. Their mass, price and cold behaviour are unknown. Public candidate pages are recorded in `CUTDOWN_PART101_STUDY.md`. That study does not choose a part, and it does not change the 35 g estimate.
- Measure the landing speed in test T5 and the neck lift with a scale at filling.
- Ask the balloon maker for its lift and burst data. The shop pages give only ranges.
- Fill loss from a 219 cu ft tank is unknown. The paper leftover is 37 cu ft on the full-bay design [estimated]. Lift stays conditional on fill loss staying inside that leftover.
- GPS altitude error at 30 km is unknown until the receiver is tested. It is still the primary altitude.
- Power and heating are paper studies in `POWER_HEATING_BUDGET.md`. The current 200–400 km radio result is `LINK_BUDGET.md`: 200 km works on paper, 400 km is not proven. `RADIO_LINK_BUDGET.md` points at that study. None of those numbers is a hardware measurement.
- The 6 ft chute stock is unknown. Scientific Sales showed both backordered and in-stock banners on the same page.
- Envelope termination and the radar reflector under 14 CFR 101.35 are still open. See `CUTDOWN_PART101_STUDY.md`. The design load does not include a reflector.
