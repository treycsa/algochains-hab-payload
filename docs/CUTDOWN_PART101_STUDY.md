# Cut-down, envelope termination, and radar reflector

Paper study, 2026-12-26. Nothing here has been bought, weighed, cooled, cut, or flown. No vendor was contacted. Nothing transmitted.

This study sits on the paper design from pull request 2, now on main with pull request 5. It does not choose parts, and it does not authorize a later buy. Purchases stay ZERO until funded.

Labels: **[measured]** is a reading on this hardware. **[typical]** is a published characteristic. **[estimated]** is a planning figure. **unknown** means the public page did not state it, or it has not been chosen or measured. No row is **[measured]** on this hardware.

Public pages were read on 2026-12-26 PT. Prices and stock can move. Recheck before any later buy.

## 1. What the rule text asks

This is a reading of the published rule text, not a legal opinion. Mission plan section 6.1 already says the same: verify the current text before flight.

14 CFR 101.1(a)(4) applies Part 101 to an unmanned free balloon that carries a payload package over 4 lb and over 3 oz per square inch on any surface, or a package over 6 lb, or two or more packages totaling over 12 lb, or a suspension that needs more than 50 lb impact force to separate. The design gondola is 2,164 g, about 4.77 lb [estimated]. The weight-to-size figure 0.66 [estimated] is unconfirmed. Whether Part 101 applies to this flight is therefore unconfirmed. This study still treats 14 CFR 101.35 as the equipment list to close, because the gondola is over the 4 lb trigger.

14 CFR 101.35(a), read from the eCFR on 2026-12-26, says no person may operate an unmanned free balloon unless:

1. It is equipped with at least two payload cut-down systems or devices that operate independently of each other.
2. At least two methods, systems, devices, or combinations of them, that function independently of each other, are employed for terminating the flight of the balloon envelope.
3. The balloon envelope is equipped with a radar reflective device or material that will present an echo to surface radar operating from 200 MHz to 2700 MHz.

The same paragraph says the operator shall activate the devices in (a)(1) and (a)(2) when weather is below the prescribed limits, or if a malfunction or any other reason makes further operation hazardous to other air traffic or to persons and property on the surface.

Payload cut-down and envelope termination are separate items. Cutting the payload away does not, by itself, end the flight of the envelope. A released latex balloon can keep climbing until it bursts. The HAB Bounder user guide, revision 8, says that after the line is cut the balloon rapidly ascends until it bursts. [typical maker statement]

The design cold case on the paper design from pull request 2, now on main, is −80 °C. That figure is the paper cold case, not a measured box temperature.

## 2. Current paper bookkeeping

| Item | Figure | Label |
|---|---:|---|
| First cut-down, cord and swivels | 60 g | [estimated] |
| Second independent cut-down | 35 g | [estimated]. A chosen part has not been picked, so its mass is unknown |
| Train used in the design rows | 95 g | [estimated] sum of those two lines |
| Design load under the neck | 2.429 kg | [estimated]. No radar reflector is in this load |
| Design gondola | 2,164 g | [estimated] |

The 35 g line is bookkeeping. It is not the mass of a published cut-down. Several published units below are heavier than 35 g.

## 3. Payload cut-down candidates

No part is chosen. The tables record what public pages stated.

### 3.1 HAB Bounder

Sources: product page https://loonatec.com/product/balloon-cut-down-system/, shop page https://loonatec.com/shop/, user guide revision 8, October 2023, https://loonatec.com/blog/wp-content/uploads/2023/10/HAB_Bounder_User_Guide_rev8.pdf.

| Item | Figure | Label |
|---|---|---|
| Price, Bounder only | $315.00 | public product page. Variation data on the same page |
| Price, Bounder accessory kit | $355.00 | public product page. Variation data on the same page |
| Switching off | only by taking a cell out. The button switches on (hold it for 3 s) and never off | user guide |
| Its clock | counts from the first GPS fix, on the ground, and not from the release | user guide |
| Price of batteries | unknown | product page says batteries are not included |
| Price of rigging line | unknown | product page says rigging line is not included |
| Mass, no enclosure or batteries | 28 g min, 30 g typical, 32 g max | [typical] user guide |
| Mass, Bounder only | 30 g | [typical] product page |
| Mass, with enclosure and batteries | 66 g min, 68 g typical, 70 g max | [typical] user guide |
| Mass, with 2× L91 batteries | 70 g | [typical] product page |
| Mass, with 2× L91 batteries and foam enclosure | 85 g | [typical] product page |
| Operating temperature | −80 °C to 60 °C | [typical] user guide. Not a measurement of a unit we hold |
| Heater set-point, L91 recommendation | recommend −20 °C with L91 batteries | [typical] user guide |
| Heater set-point, operating-spec table | −10 °C typical (−60 °C min, 60 °C max) | [typical] user guide operating-spec table. Distinct from the L91 recommendation of −20 °C |
| Time at cold with heater active | 6 h min, 10 h typical, 18 h max | [typical] user guide |
| Suspended payload mass | 0 to 5.5 kg | [typical] user guide |
| Stock | page variation data marked both options in stock | as shown on the product page. Not a warehouse count |

The product-page mass of 85 g with batteries and foam is 15 g above the user-guide maximum of 70 g with enclosure and batteries. The two public sources disagree. Which shipping configuration the 85 g figure includes is not stated beyond the product-page line. Treat the flown mass as unknown until a unit is weighed.

The user guide says two HAB Bounders can provide redundant termination: a shared swivel lets either cut release the balloon. That is a maker rigging note. Whether a shared swivel and a tape wrap still leave two systems that operate independently is unconfirmed. Each unit would still need its own batteries and its own trigger. A single flight-computer command that fires both units is a shared failure unless each unit can also cut on its own timer, pressure, or other onboard trigger. The Bounder can be programmed for onboard triggers. [typical] That independence has not been tested here.

The published operating floor of −80 °C matches the design cold case only as a published typical figure. Heater runtime at −80 °C on this flight is unknown. The design flight is about 6 h [estimated] in the power study. The published cold-heater time starts at 6 h. Whether that covers this flight is unconfirmed.

Design load 2.429 kg [estimated] is under the published 5.5 kg suspended-payload limit. That comparison is not a mechanical test. A radar reflector is not yet in the 2.429 kg load.

### 3.2 HAB Cutter

Sources: product page https://loonatec.com/product/hab-cutter/, shop page https://loonatec.com/shop/, user guide revision 5, June 2026, https://loonatec.com/blog/wp-content/uploads/2026/06/HAB-Cutter-User-Guide-rev5.pdf.

| Item | Figure | Label |
|---|---|---|
| Price | unknown | product summary and shop listing showed no price. The shop listing says “Read more” |
| Mass, no batteries | 55 g | [typical] product page and user guide |
| Mass, 2× L92 batteries | 15 g | [typical] user guide |
| Mass, with 2× L92 batteries | 70 g | [typical] product page |
| Mass, with batteries and foam enclosure | 85 g | [typical] product page |
| Operating temperature | −60 °C to 60 °C | [typical] user guide |
| Heater threshold default | −10 °C | [typical] user guide |
| Payload range the maker says it has flown | 1 kg to 200 kg | [typical] maker claim, not our test |
| Stock | product HTML included the class `instock` | a stock sentence was not in the product summary. Treat stock as unconfirmed |

The published operating floor is −60 °C. The design cold case is −80 °C. The published rating does not cover the design cold case.

The user guide has a section titled Redundant Rigging. The extracted text stops at “There are two different ways to”. The two methods are not restated here. One cutter with its own timer is not two independent payload cut-downs.

The cutter has BLE and LoRa radios. This study does not authorize transmitting on either radio. A wired UART command path exists. [typical] user guide. That path is not built in this repository.

### 3.3 SkyGuard

Sources: product page https://leemangeophysical.com/product/skyguard-balloon-payload-cutdown-system/, public documentation https://raw.githubusercontent.com/LeemanGeophysicalLLC/knowledgebase/main/docs/SkyGuard_Cutdown/skyguard_cutdown.md, part 10-0000201.

| Item | Figure | Label |
|---|---|---|
| Price | $379.99 | public product page |
| Stock | product page metadata said “In stock” | as shown. Recheck before any later buy |
| Mass, no battery | 275 g | [typical] public documentation |
| Mass, with 9 V battery | unknown | documentation says the unit runs on a 9 V battery and does not state the battery mass |
| Operating temperature | unknown | no temperature range was found on the product page or in the public documentation read for this study |
| Cold behaviour | unknown | lithium 9 V batteries are recommended for high altitude. [typical] documentation. No cold test result is published there |
| Remote command | unknown | the SkyGuard documentation describes DIP-switch time and pressure triggers and a serial status header. It does not mention a tracker, XBee, or remote cut-down command. The SkyGuard product page read for this study also does not state a remote command |
| Onboard triggers | 16 preset times and 16 preset pressures | [typical] documentation. Stock firmware does not, on the pages read, name a command cut from our flight computer |

Two SkyGuard units at 275 g each, without batteries, are 550 g [estimated sum of typical published masses]. That is far above the 95 g train bookkeeping. Battery mass stays unknown, so the flown pair mass is unknown.

### 3.4 Leeman Balloon Cutdown PCB

Source: https://leemangeophysical.com/product/balloon-cutdown/.

| Item | Figure | Label |
|---|---|---|
| Price | unknown | no selling price was stated. Twitter metadata lists Price `$0.00`, which is not a selling price |
| Mass, page metadata | 0.2 lb | page metadata schema.org weight, unit LBR. Not a weighed unit on this project |
| Flown PCB mass | unknown | the 0.2 lb metadata figure is not converted here into a chosen gram mass. Weigh a unit before using a flight mass |
| Operating temperature | unknown | the product page stated no temperature |
| Stock | Out of stock / Retired | as shown on 2026-12-26. Page metadata `product:availability` and twitter Availability say Out of stock. The breadcrumb category and schema category say Retired. This is not a later-buy confirmation |
| Cut method | hot nichrome wire, wire not included | [typical] product page |
| Triggers | time, pressure or altitude, and a remote command with the maker’s tracker and XBee radios | [typical] product page. The remote path is a transmit path. This study does not authorize it |

The product page says this cutdown can satisfy an alternate termination requirement. That is a maker statement, not a finding of this study.

### 3.5 Not a payload cut-down

The Rocketman parachute chute release deploys a parachute. It does not cut the payload from the balloon. Scientific Sales showed $140.00 and “Unavailable” on 2026-12-26: https://scientificsales.com/products/rocketman-weather-balloon-parachute-chute-release. A Kaymont or other balloon connector is not a cut-down.

### 3.6 The chosen pair: one HAB Bounder and a home-made second unit

**Decided 2026-12-27.** This pair is the plan, on three conditions: the home-made unit makes a full cut at −78 °C in test T2, on its flight cells at that temperature; the budget states what losing the Bounder would cost; and what is left of the budget is assigned by name. If the home-made unit fails T2, the plan goes back to two bought units.

Two HAB Bounders and a $25 reflector would put two flights near $3,212, over the $3,000 limit of that day (it is $5,000 since 2026-12-27). This compares one Bounder plus a home-made hot-wire cutter with its own battery and its own timer. Pages were read on 2026-12-26. No unit has been built or tested, and nothing is bought.

| Part of the second unit | Price | Page |
|---|---:|---|
| Arduino Pro Mini 3.3 V, runs only the timer | $11.25 | https://www.sparkfun.com/arduino-pro-mini-328-3-3v-8mhz.html |
| MOSFET driver board | $3.95 | https://www.adafruit.com/product/5648 |
| 30 gauge Nichrome 80 wire, 10 ft card | $4.25 | https://www.jacobs-online.biz/nichrome-80-wire.htm |
| Eight more L91 cells, four for each flight | $17.49 | same pack as in PARTS_LIST.md |
| **Total, without a programming cable, foam or connectors** | **$36.94** | |

| Two-flight budget | Amount |
|---|---:|
| Priced lines in PARTS_LIST.md before this choice | $2,264.89 |
| One Bounder at $315.00, the reflector at $25.00 and the second unit | $376.94 |
| L91 cells for the Bounder, two for each flight, sold as a pack of eight | $17.49 |
| Shipping and tax, 10% | $265.93 |
| **Total** | **$2,925.25** |
| Left under $3,000 for every other unpriced part | $74.75 |

This table stops at the cut-downs. `PARTS_LIST.md` has the current total.

- **It is tight.** The temperature probe, flight radio, modem adapter, regulators and FPGA power switch must fit in what is left. The total also counts on getting both cut-downs back after the first flight.
- **Evidence:** one hobby flight set a [hot-wire cutter](https://balloonnews.wordpress.com/feature/cut-down-mechanisms/) with 30 gauge wire and 4 AA cells for 20,000 m, and it cut at 20,082 m. That is one flight. It says nothing about −80 °C.
- **Why not a servo:** a [published servo design](https://github.com/PaulZC/Balloon_Cut-Down_Device) exists, but its archery release alone was listed at about $58 to $80, mostly sold out. One shop rates its servo only to −20 °C, and the design needs the servo modified for altitude.
- **Timer program:** `firmware/cutter/`, tested on a computer only. It starts when a pull pin comes out and carries on after a restart. The cut time has to be set for each flight.
- **Unknown:** the wire current, whether the driver board can carry it, the cut time in thin cold air, the mass, and whether the pair counts as independent under 14 CFR 101.35.

**How the home-made unit is tied (proposed 2026-12-27, OPEN until T9).** One cord runs through a ring under the balloon. The bought unit cuts one end of it, the home-made unit the other. Each unit hangs from the parachute on a line of its own, so neither leaves with the balloon.

```
   from the ring
        |
        |  cord
     [ guide ]          smooth hole, much wider than the cord
        |
   =====+=====          hot wire between two screws
        |  ))           soft spring, presses the cord on the wire
        |
      ( o )             post: the cord ends here, with its only knot
   [ plate, cells, timer ]
        o               second hole
        |
   own line to the parachute, never near the wire
```

- **The knot stays below.** The bought unit's guide ties the cord around the unit, so its knot has to run out through the ring. Here the cord crosses the wire first and is tied behind it. After the cut the knot stays on the post, and a bare end runs up through the guide and the ring.
- **The spring is for the time after the burst.** Then the cord is slack and would lift off the wire. It must press without help from the load.
- **The plate has to stand the heat**, for example bare glass-fibre board. No foam, tape or printed plastic within 10 mm of the wire (proposed). The wire's temperature is not known.
- **The unit's own line and its cells' wires run on the other side of the plate**, so that a loose hot wire cannot reach them.
- **Shared by both units:** the ring, the cord and the place at the parachute where both lines end. If a cut end jams in the ring, both fail (`FAILURE_MODES.md` S8).

T9 decides, with the cord slack and pulled, warm and cold. Look at the cut end each time: if it melts into a drop that is wider than the cord, measure the drop and compare it with the guide and the ring.

**How the bought unit is set (proposed 2026-12-28, OPEN until T9).** The names are from its guide, revision 8. No unit is here to try them.

- **It has two commands, and either one cuts.** Both arm only high up, so a long wait or a slip on the ground cannot make it cut there. If its pressure sensor fails it never arms, and the home-made unit has to do it.
- **Time:** arms below 500 hPa for 10 seconds, about 5.5 km. Cuts when its minutes are up.
- **Fall:** arms below 100 hPa for 10 seconds, about 16 km. Cuts when the pressure rises by more than 5 Pa per second for 10 seconds: the balloon has burst and the box falls. This is how a cut-down fires after the burst. By calculation the box falls that fast from about 32 km down. In the climb it would have to sink at 3 m/s or more for 10 seconds, which takes a downdraft of about 8 m/s [estimated]. The unit's pressure sensor is rated down to 8 hPa, about 33 km.
- **Its minutes include the wait on the ground.** Set them to the wait that is planned plus the longest flight. If the wait gets longer than planned, take a cell out before the release and start it again, or it cuts too early in the climb. Write down the time of the tune that means "GPS fix, ready".
- **Both hot wires are used,** one after the other.
- **Check the file on the unit itself:** switch it on once, take the cells out, and read the copy of the settings in its log.
- **After its first GPS fix it needs no GPS.** Pressure and its own clock decide, so a lost or false GPS signal in flight cannot make it cut. The guide also offers GPS height, climb speed and a map fence. We leave them out.
- **No radio reaches it, as far as its maker says.** The guide and the product page name none. The settings come in on a memory card. A wired input could take a signal from a radio, but it works only if the settings switch it on, and ours don't. Look at the real board when it is here.
- **The home-made unit gets a setting of its own,** worked out separately (`FAILURE_MODES.md` C6).

### 3.7 What is still open for the two cut-downs

- The pair in section 3.6 is chosen on paper. It has not been bought, built or tested.
- Flown mass of a chosen pair is unknown. The 35 g second-cut-down line is an estimate and is below several published unit masses.
- Cold behaviour of a chosen pair on this flight is unknown. The HAB Cutter published floor is −60 °C. SkyGuard and the Leeman PCB have no published temperature on the pages read. The HAB Bounder published floor is −80 °C, untested here.
- Price of two units is known only where a public page stated a unit price. Battery, line, tax, and shipping prices are unknown. HAB Cutter price is unknown. A two-Bounder total at $315.00 each would be $630.00 [estimated arithmetic from the stated unit price], before batteries, line, tax, and shipping. That arithmetic is not a quote and not a choice.
- Stock for a later buy is unconfirmed. The Leeman PCB page metadata said Out of stock, and the same page is filed under Retired. That reading is not a later-buy confirmation.
- Independence of a chosen rigging, including a shared swivel, is untested.

## 4. Envelope termination

14 CFR 101.35(a)(2) asks for at least two methods that function independently of each other for terminating the flight of the balloon envelope. The operator must be able to activate those devices when further flight becomes hazardous.

No pair of methods is chosen.

**What "independently" means.** The FAA explained it when it made the rule ([32 FR 5254](https://www.govinfo.gov/content/pkg/FR-1967-03-29/pdf/FR-1967-03-29.pdf), 29 March 1967). Each system, besides working separately, "should have separate power sources, activators or similar components to function in the event of a total failure of the corresponding unit". So the test question is: one unit is completely dead, does the other still finish the job? The choice of method is left to the operator. The reason given is that several balloons could not be ended as planned and drifted over large parts of the country.

- **For the two payload cut-downs:** cells, timer, wire and cut are separate. They share the ring, the cord and the place at the parachute, so T9 has to show that a dead unit does not hold the other's cord.
- **For the balloon itself:** that text says nothing about latex or about a burst. One [university course](https://eclipse.montana.edu/education/engineering-course/eng-lesson10new.html) counts the burst as one way. That is the group's own reading, not a ruling by the FAA. The question belongs in writing to the FAA office, before the notice is due.

| Candidate | What the public page says | Why it is not closed |
|---|---|---|
| Latex burst | Scientific Sales HAB-1500 page: burst 105,000–115,000 ft with a 4 lb payload. Material: natural latex. https://scientificsales.com/products/1500g-weather-balloon-natural-latex-8245 | [typical] retailer range, and our full load is heavier than 4 lb. The rule text does not name burst. Burst is not an action the operator activates. A slow leak or a floater can miss the planned burst. Whether burst counts as one method is unconfirmed |
| HAB Venter, bottom-mount | Maker says a terminate command fires primary and backup burn-wires, then opens the valve. User guide revision 5: operating temperature −60 °C to 60 °C. Bottom-mount mass without v-clamp, batteries, or insert: 190 g [typical]. Four L92 batteries: 30 g [typical]. V-clamp: 20 g [typical]. 3 cm insert: 45 g [typical]. After termination about 240 g [typical] stays on the parachute apex. https://loonatec.com/product/hab-venter/ and https://loonatec.com/blog/wp-content/uploads/2026/07/HAB-Venter-User-Guide-v5.pdf | Price unknown. Shop listing says “Read more”. Published cold floor −60 °C does not cover the −80 °C design case. The maker describes primary and backup on one housing. Whether that pair is two independent methods under the rule is unconfirmed. BLE and LoRa are present. This study does not authorize transmitting. After release, about 240 g [typical] would stay on the train. That mass is not in the 2.429 kg load |
| HAB Venter, top-mount | Maker says a dual-neck top mount can vent all lift gas, and that this mount cannot release the balloon. A separate cutter is required for release | Dual-neck balloon price and stock unknown. Top-mount mass without batteries: 130 g [typical] user guide. Not chosen |
| Payload cut-down alone | Separates the payload. The Bounder guide says the freed balloon then climbs until burst | This ends the payload’s attachment. It does not, by itself, show that the envelope flight has ended. It does not replace the second envelope method |

Two payload cut-downs can satisfy 101.35(a)(1) and still leave 101.35(a)(2) open. Envelope termination stays open until two independent methods are chosen, and until the operator can activate them.

## 5. Radar reflector

14 CFR 101.35(a)(3) asks that the balloon envelope be equipped with a radar reflective device or material that presents an echo to surface radar from 200 MHz to 2700 MHz.

The HAB-1500 page read on 2026-12-26 states natural latex and states no radar-reflective material. The page showed sale price $115.00 against $160.00, the sentence “In Stock Now: Ships Immediately”, and “Unavailable”. Stock is unknown, the same conflict pattern as the 6 ft parachute. Radar echo of the bare latex envelope is unknown.

Hobby pages describe a reflector hung on the flight line. The rule text says the balloon envelope is equipped. Whether a line-hung reflector meets that sentence is unconfirmed.

No reflector is bought or built. Section 5.1 holds the design adopted as the plan. The 2.429 kg design load does not include one.

| Candidate | Mass | Price | Stock | Radar claim |
|---|---|---|---|---|
| Aerostratospheric foam-core corner, xPrototypes | 87 g [typical], and a compact 84 g [typical] | not for sale | not for sale | Publisher says the units were designed around 200–2700 MHz. Specifications are preliminary. No measurement from this project. https://midwestsds.com/how-a-corner-reflector-helps-radar-see-a-balloon.html |
| Printables 254 mm printed frame | printed parts about 153 g [typical] slicer estimate. Ready to fly roughly 180–230 g [typical] | the listing is a free file, not a finished part. Filament and foil price unknown | not a finished-part stock | Publisher says the figures are theoretical, not measured, and not certified. The published table starts at 2.8 GHz. Return at 200 MHz is unknown. Listing: https://www.printables.com/model/1930892-octahedral-radar-reflector-for-hab-flight-lines-25 |
| Plastimo octahedral reflector, 3 m², part 27015 | 450 g [typical] | $24.90 on Nootica | Nootica page said “In stock” | Marine part. Page states a 3 m² reflection surface. It does not state an echo from 200 MHz to 2700 MHz on a balloon. Cold, wind, and hang on this train are unmeasured. https://www.nootica.com/radar-reflector-plastimo-octahedron-type.html |

A 450 g [typical] reflector would raise the design load from 2.429 kg to 2.879 kg [estimated arithmetic]. A 180–230 g [typical] reflector would raise it to about 2.609–2.659 kg [estimated arithmetic].

With full bays, `analysis/flight_budget.py` gives these results. All are [estimated].

| Train | Load | Helium | Burst | Chance of 30 km | Landing at 1,500 m |
|---|---:|---:|---:|---:|---:|
| As budgeted, no reflector | 2.43 kg | 182 cu ft | 31.8 km | 76% | 4.5 m/s |
| 115 g more for heavier cut-downs | 2.54 kg | 186 cu ft | 31.6 km | 74% | 4.6 m/s |
| The same, with a 200 g reflector | 2.74 kg | 195 cu ft | 31.3 km | 70% | 4.8 m/s |
| The same, with the 450 g reflector | 2.99 kg | 205 cu ft | 31.0 km | 65% | 5.02 m/s |

The 115 g allows 85 g for the Bounder and a guess of 100 g for the home-made unit, against 35 g each in the budget. **The 450 g reflector uses up the whole landing margin** (the limit is 5 m/s), so it is rejected. The parts list keeps $25.00 as an allowance for one of about 200 g or less.

### 5.1 The plan: a home-made reflector of about 170 g, OPEN

Adopted as the plan on 2026-12-27, on paper only. Not built, weighed, cooled, flown or seen by any radar. **The line stays OPEN until all three tests are done:**

| Test | Pass | State |
|---|---|---|
| Weigh it as built | 200 g or less | OUTSTANDING |
| Hang it in wind | It holds its shape, and a square still fits its three angles | OUTSTANDING |
| Leave it at −78 °C with the cold test | The glue and foil hold | OUTSTANDING |

The reflector is a supplement. It is never what makes the flight safe: that is the notices, the weather limits, the trackers and the two cut-downs. Both cut-downs fly whatever the legal reading below says.

**Is one required?** Only if Part 101 applies. The reflector rule, 101.35(a)(3), sits in Subpart D, and 101.1(a)(4) decides which free balloons that covers. On paper this flight falls outside all four tests, with the reflector on board:

| 101.1(a)(4) test | This flight, full bays |
|---|---|
| One package over 4 lb and over 3 oz per square inch | 4.77 lb, but 0.66 oz per square inch [estimated], so not met |
| One package over 6 lb | 4.77 lb; 5.15 lb if the reflector counts as part of it [estimated], so not met |
| Two or more packages over 12 lb together | 5.15 lb [estimated], so not met |
| A cord that needs more than 50 lb of force to separate | Not chosen yet. It must part below 50 lb |

So the reflector is **not legally required, provided** the weighed gondola stays inside these limits, the 0.66 figure is confirmed, and the cord parts below 50 lb. This is a reading of the rule, not a legal opinion. The proposal is to carry one anyway as good practice. If it is ever required, the "envelope is equipped" wording and the echo at 200 MHz below would both still be open.

**Design.** Three 18 in squares of dollar-store foam board, paper peeled off, kitchen foil glued flat on both faces, slotted together at right angles. That makes eight corners with 9 in edges. It hangs below the parachute. `analysis/reflector.py` gives these figures, all [estimated]:

| Square side | Mass | Landing at 1,500 m | Echo at 2.7 GHz, best direction / median | Echo at 1.3 GHz, best / median |
|---:|---:|---:|---:|---:|
| 12 in | 89 g | 4.71 m/s | 1.7 / 0.08 m² | 0.4 / 0.02 m² |
| 16 in | 139 g | 4.76 m/s | 5.2 / 0.25 m² | 1.2 / 0.06 m² |
| **18 in** | **170 g** | **4.78 m/s** | **8.4 / 0.40 m²** | **1.9 / 0.09 m²** |
| 20 in | 204 g | 4.81 m/s | 12.7 / 0.61 m² | 2.9 / 0.14 m² |

Landing includes the 115 g for heavier cut-downs. Mass uses a peeled foam strip weighed by a hobby site (3.65 g for 5 x 50 cm) and 0.00062 in foil [typical], plus a 25 g guess for glue, tape and cord. The materials are ordinary household ones; no price was checked, so the $25.00 allowance stays.

**Evidence that radar sees reflectors like this**

- *For.* The US Naval Research Laboratory flew four balloon-carried reflectors in 1948 and tracked them on 2.8 GHz radar (report R-3388, https://apps.dtic.mil/sti/pdfs/ADB201000.pdf). A corner reflector with 24 in edges, 2.19 lb, was useful to about 40 miles. A metal-coated mesh cover of 2¼ oz (64 g) over a 100 g balloon was useful to about 30 miles. So light reflectors on balloons do work on tracking radar.
- *For, on paper.* An ASR-9 airport radar is reported to detect 1 m² at 111 km (60 nautical miles) (https://en.wikipedia.org/wiki/AN/GPN-30). By the usual fourth-root rule, the 0.40 m² median here would be seen at about 48. As the reflector turns, its echo swings between nearly nothing and 8 m².
- *Against.* One hobby balloon team carried a home-made corner reflector, and radar operators said twice that they could not see it (https://hackaday.io/project/12759-high-altitude-weather-balloon/log/42807-radar-mk1-balloon). The page gives no size or mass.
- *Against.* The FAA's Aeronautical Information Manual, section 4-5-1, says moving-target processing removes stationary and slow-moving targets. A balloon drifting with the wind can be filtered from a controller's screen even when the echo is strong.
- *Against.* The 9 in edge is 2 wavelengths at 2.7 GHz, 1 at 1.3 GHz and 0.15 at 200 MHz. The formula is rough at 1.3 GHz and does not hold at 200 MHz, where little echo should be expected at any mass we can carry.

**What this means.** A reflector improves the odds of being seen. It must not be counted as the way aircraft or controllers know where the balloon is. That job stays with the notices, the weather limits and the trackers.

**Before it flies:** all three tests at the top of this section.

## 6. Later buy

A later buy of cut-downs, envelope-termination hardware, or a radar reflector stays blocked.

- Spend stays ZERO until funded. This study is not a purchase list.
- No envelope method has been chosen, and the reflector in section 5.1 is a paper design with three tests outstanding.
- HAB Cutter price, HAB Venter price, Leeman PCB price, battery prices, and line prices are unknown.
- Several stocks are unconfirmed, including the balloon page that showed both in-stock and unavailable.
- Cold behaviour is unmeasured. HAB Cutter and HAB Venter do not cover −80 °C. SkyGuard and the Leeman PCB have no published temperature, so they remain unknown rather than rated short of −80 °C.
- Part 101 applicability is unconfirmed.
- Pull requests 2 and 5 are merged onto main. The flight budget still carries estimated cut-down masses and no reflector mass.
- Radio command paths on some candidates are uncleared. Nothing in this study transmits.

## 7. Still unknown

- Which two payload cut-downs will fly, their weighed mass, and their cold cut at −80 °C.
- Whether a shared-swivel pair operates independently.
- Which two envelope-termination methods will fly, and whether latex burst is accepted as one of them.
- Whether the HAB-1500 envelope, or a chosen reflector, presents the required echo from 200 MHz to 2700 MHz.
- HAB Cutter price, HAB Venter price, Leeman cutdown PCB price, battery price, and rigging-line price.
- SkyGuard mass with its battery, SkyGuard operating temperature, and any SkyGuard remote command.
- Leeman PCB flown mass after a unit is weighed. The page metadata figure is 0.2 lb, not a flight mass.
- Flight-budget lift and landing after the chosen cut-down mass and any reflector mass are included.
