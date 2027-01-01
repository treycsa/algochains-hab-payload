# Rockoon FPGA Satellite — Live-Priced Parts List

**Mission:** High-altitude balloon payload, 30–35 km, small FPGA payload (Nexys A7 stays on the ground as the twin), LoRa 915 MHz + Iridium sky-to-ground link, Starlink ground backhaul (already owned).
**Budget:** $5,000 total, raised from $3,000 on 2026-12-27 · **Purchases made:** ZERO — this is a priced shopping / sponsor-ask list only.
**Date checked:** 2026-12-25 for unchanged lines. Balloon, parachute and helium quantity revised 2026-12-26 against `FLIGHT_BUDGET.md`. The 1500 g balloon and 6 ft parachute prices were read from retailer pages on 2026-12-26. Prices and stock can move — re-verify at sponsor/order time. Nothing has been bought.
**Flags:** ESSENTIAL = flight does not happen / is not safe without it · NICE = improves data, video, or odds · SPONSOR-ABLE = a sponsor could plausibly donate it in kind (can combine with the other flags).
**Qty basis:** TWO flights. Reusable hardware is bought once; balloons are per-flight; one 219 cu ft helium tank covers **one** flight. The full-bay fill target is 182 cu ft [estimated]. Fill loss is unknown. **Purchase gate:** buy one tank when funded, and the second only after Flight 1 works. The balloon filler is bought once.
**Spend rule:** ZERO spend until funded. This remains a priced shopping list only.
**Status of the 1500 g / 6 ft / one-tank rewrite:** proposal on this pull request. Owner acceptance is not recorded on the public pull request. Blueprint section 8 records the 2026-12-27 balloon, parachute, and helium decisions.

**Rulings of 2026-12-26 that bind these lines:**
- **Drift:** launch only if the forecast's 90th-percentile drift is under 200 km from May to September, and under 400 km in every month.
- **Recovery:** Iridium is the long-range recovery system at every altitude. The SPOT Trace counts only below 6,500 m, which is its rated limit. LoRa is a telemetry link (`POWER_HEATING_BUDGET.md` section 8).
- **Cord:** a weak link must let the payload separate below 50 lb of force.

---

## 1. FLIGHT — subtotal $1,188.95

| Item / exact spec | Qty | Price (ea) | Line total | Retailer | Stock (as shown) | Flag | Source |
|---|---|---:|---:|---|---|---|---|
| Weather balloon — 1500 g natural latex, HAB-1500, shop burst 105,000–115,000 ft with a 4 lb payload | 2 | $115.00 | $230.00 | Scientific Sales | Stock unknown. Rechecked 2026-12-26: the page showed sale price $115 against $160, “In Stock Now: Ships Immediately,” and “Unavailable.” | ESSENTIAL · SPONSOR-ABLE | https://scientificsales.com/products/1500g-weather-balloon-natural-latex-8245 |
| Helium — first 219 cu ft rental tank: gas $207 + balloon filler $60 + rental $10/day × 3 days. The filler is bought once | 1 | $297.00 | $297.00 | Phoenix Welding Supply (published Feb-2026 rental pricing) | By location — local quote still needed, see note | ESSENTIAL · SPONSOR-ABLE | https://phxwelding.com/helium-tank-rentals-in-arizona/ |
| Helium — second 219 cu ft rental tank, after Flight 1: gas $207 + rental $10/day × 3 days. No second filler | 1 | $237.00 | $237.00 | Phoenix Welding Supply (published Feb-2026 rental pricing) | By location — local quote still needed, see note | ESSENTIAL · SPONSOR-ABLE | https://phxwelding.com/helium-tank-rentals-in-arizona/ |
| Parachute — Rocketman 6 ft High Altitude Balloon Parachute (6.5 lb @ 15 ft/s, 11.5 lb @ 20 ft/s, 6.0 oz) | 1 | $65.50 | $65.50 | Scientific Sales 6 ft variant; maker ratings from the Rocketman page | Stock unknown. Rechecked 2026-12-26: Scientific Sales SKU RMP-HABP-06 showed $65.50, “6 Ft is backordered,” and “Unavailable,” and the same page also said “In Stock, Ships Immediately.” The maker page showed 6 ft ratings and no 6 ft stock flag. | ESSENTIAL | https://scientificsales.com/products/rocketman-parachutes-high-altitude-balloon-parachute?variant=43141020876836 |
| Cut-down, first independent payload release — HAB Bounder | 1 | $315.00 | $315.00 | Loonatec | Marked in stock on the page | ESSENTIAL | https://loonatec.com/product/balloon-cut-down-system/ Decided 2026-12-27. Batteries and line are not included. |
| Cut-down, second independent payload release — home-made hot-wire cutter with its own timer and cells: Arduino Pro Mini 3.3 V $11.25, MOSFET driver board $3.95, 30 gauge Nichrome 80 $4.25 | 1 | $19.45 | $19.45 | SparkFun, Adafruit, Jacobs | See study | ESSENTIAL | `CUTDOWN_PART101_STUDY.md` section 3.6. Decided 2026-12-27, but it may not fly until it makes a full cut at −78 °C in test T2. 14 CFR 101.35 asks for two independent payload cut-downs. |
| Radar reflector — OPEN until weighed, wind-hung and cold-tested. Home-made plan: three 18 in foam squares faced with foil, about 170 g [estimated] | 1 | $25.00 | $25.00 | household materials, not chosen | n/a | GOOD PRACTICE; required only if Part 101 applies | The $25.00 is an allowance, not a price. The 450 g reflector found so far is rejected: it uses up the whole landing margin, and its echo on a balloon is unproven. `CUTDOWN_PART101_STUDY.md` sections 5 and 5.1. |

**Helium note (the known budget risk):** Helium is the single most volatile line. The first tank is the published rental example: gas $207 + the balloon filler $60 + rental $10/day × 3 days = $297 (Phoenix Welding Supply, February 2026 prices, read 2026-12-31). That page says you own the balloon filler attachment, and the quantity basis buys the filler once, so the second tank is gas $207 + $30 of rental = $237. The two tanks are $534, not $594. This is not a local quote. A local supplier will quote differently, and 219 cu ft pricing at several suppliers is "call for quote" only. Phoenix Welding Supply's rental page lists no cylinder deposit. One published refundable-deposit example is ProCylinder's helium rental page: $450 at checkout (https://www.procylinder.com/home, read 2026-12-31). That shop lists 40–291 cu ft of balloon-grade helium (214 cu ft at $268.15 is the nearest size to 219), not the 219 cu ft tank, and the deposit is not in the priced total. Two tanks are listed because one tank does not cover two full-payload flights. Get the local quote BEFORE the sponsor ask goes out. This is also the #1 sponsor-ask item.
**Neck lift:** the full-bay fill target is 3.82 kg of neck lift [estimated]. The scale reading at filling is unknown until that fill. See `FLIGHT_BUDGET.md`.
**Landing:** the 6 ft chute lands the full design at 4.2 m/s at sea level and 4.5 m/s at 1,500 m [estimated], **only if the burst latex is cut away**. With 1.5 kg of latex still attached, landing is 5.8 m/s at 1,500 m [estimated], over the 5 m/s limit.
**Hydrogen alternative (one line):** Hydrogen gives slightly more lift at a fraction of helium's cost, but it is flammable, needs stricter handling/grounding/no-spark discipline and site/insurance acceptance — only with an experienced HAB partner's written procedures, never as a solo cost-cut.

## 2. PAYLOAD — subtotal $544.42

| Item / exact spec | Qty | Price (ea) | Line total | Retailer | Stock (as shown) | Flag | Source |
|---|---|---:|---:|---|---|---|---|
| FPGA (flight) — iCEBreaker FPGA, Lattice iCE40UP5K, DEV-16440 | 1 | $84.95 | $84.95 | SparkFun | **Not available.** Rechecked 2026-12-27: SparkFun has retired it, the maker is out of stock at $79.95, and Mouser expects the next ones on 20 August 2027. See `PART_LIMITS.md` | ESSENTIAL · SPONSOR-ABLE | https://www.sparkfun.com/icebreaker-fpga.html |
| GPS — SparkFun GNSS Receiver Breakout MAX-M10S (Qwiic), u-blox MAX-M10S, max altitude 80,000 m, <25 mW tracking | 1 | $45.95 | $45.95 | SparkFun | Not stated on listing snippet | ESSENTIAL | https://www.sparkfun.com/sparkfun-gnss-receiver-breakout-max-m10s-qwiic.html |
| Temp/pressure/humidity — SparkFun Atmospheric Sensor Breakout BME280 (Qwiic). Box temperature, and pressure only down to 300 hPa (about 9 km). It cannot measure pressure at balloon altitude. GPS altitude is primary. | 1 | $16.95 | $16.95 | SparkFun | In stock / Backorder (listing pages disagreed — verify at order) | ESSENTIAL | https://www.sparkfun.com/special-categories/qwiic.html?sf_ecosystem=3136&sf_global_micropython_libraries=1&sf_qwiic_product_type=8291%2C8300%2C8273&sf_qwiic_sensor_type=8345%2C8354%2C8369 |
| IMU — SparkFun 9DoF IMU Breakout ICM-20948 (Qwiic) | 1 | $21.95 | $21.95 | SparkFun | In stock | ESSENTIAL | https://www.sparkfun.com/special-categories/qwiic.html?sf_ecosystem=3136&sf_global_micropython_libraries=1&sf_qwiic_product_type=8291%2C8300%2C8273&sf_qwiic_sensor_type=8345%2C8354%2C8369 |
| Data logger — SparkFun OpenLog Artemis (without IMU) | 1 | $48.95 | $48.95 | SparkFun | In stock (the with-IMU version at $59.95 is Backorder — not needed, ICM-20948 above covers IMU) | ESSENTIAL | https://www.sparkfun.com/sparkfun-openlog-artemis-without-imu.html |
| Camera — GoPro HERO (CHDHF-131), 4K, Black | 1 | $219.99 | $219.99 | Best Buy | In Stock | ESSENTIAL (the YouTube product) · SPONSOR-ABLE | https://www.bestbuy.com/product/gopro-hero-action-camera-black/J3GW35FPVK/sku/6579901?utm_source=meta&utm_medium=feed&fs=tpn12g |
| Storage — SanDisk 128 GB microSDXC UHS-I (U1), 190 MB/s read. **Does not fit:** two cards are needed, one V30 for the camera and one rated to −40 °C for the logger (`PART_LIMITS.md`) | 1 | $38.48 | $38.48 | Best Buy (Marketplace seller) | In Stock | ESSENTIAL | https://www.bestbuy.com/product/sandisk-128-gb-class-10-uhs-i-u1-microsdxc-190-mb-s-read/JXJ62CQ65G/sku/13160226?loc=marketplace |
| Outside-air temperature probe, amplifier board — Adafruit MCP9601 thermocouple amplifier (PID 5165). It stays in the warm inner box | 1 | $14.95 | $14.95 | Adafruit | In stock | ESSENTIAL · OPEN | https://www.adafruit.com/product/5165 The BME280 stops at −40 °C, and two real flights met −76 and −77 °C. |
| Outside-air temperature probe, sensor wire — Adafruit type K thermocouple (PID 270) | 1 | $9.95 | $9.95 | Adafruit | In stock | ESSENTIAL · OPEN | https://www.adafruit.com/product/270 The amplifier's page rates type K down to −200 °C. This wire's own cold rating is not stated. |
| I2C-to-serial adapter for the Iridium modem — Sandbox Electronics SC16IS750 module | 1 | $16.50 | $16.50 | Sandbox Electronics | In stock | ESSENTIAL · OPEN | https://sandboxelectronics.com/?product=sc16is750-i2cspi-to-uart-bridge-module The logger's one serial port is taken by the FPGA. Check the board's clock crystal and address against the program. |
| 5 V step-down converters, up to 21 V in — Adafruit MPM3610 (PID 4739). One for the FPGA, one for the rest | 2 | $6.95 | $13.90 | Adafruit | In stock | ESSENTIAL · OPEN | https://www.adafruit.com/product/4739 Cold rating not checked. |
| Heater switch — Adafruit MOSFET driver (PID 5648) | 1 | $3.95 | $3.95 | Adafruit | In stock | ESSENTIAL · OPEN | https://www.adafruit.com/product/5648 |
| Heating pad, 10 × 5 cm — Adafruit (PID 1481) | 1 | $7.95 | $7.95 | Adafruit | In stock | ESSENTIAL · OPEN | https://www.adafruit.com/product/1481 **Does not fit the 12 V string:** by the maker's table it would draw about 16 W and pass 110 °C, and its fabric softens at 70 °C. Ruled 2026-12-27: it runs from four cells of its own, with a second pad (`POWER_HEATING_BUDGET.md` section 11). **Corrected 2026-12-30:** two pads on the heater's own four cells, each with its own switch and a thermostat in series, are the altitude heat case; test T2 proves the pads-only case against the −30 °C design floor. |

**Battery-voltage wire, unpriced:** two resistors, 100 kohm and 10 kohm (logger pin 11).
**Power path, OPEN:** 8 cells in series feed the step-down converters, `POWER_HEATING_BUDGET.md` section 7. A cold load test of the full string is still owed. The logger turns the FPGA off through its converter's enable pin, so it needs no part of its own. That pin may be pulled up to battery voltage, which would damage the logger's 3.3 V pin, so check the board first. The heater needs its own thermostat, because the logger has no spare pin. None has been found for −30 °C. Do not order any of this until the cold test.

**Design note:** The Nexys A7 is deliberately NOT on this list — it is the ground twin running the identical bitstream. The iCEBreaker stays the flight board. There is no spare flight board. A Tang Nano 9K ($27.99) was on the list and came off on 2026-12-27 to pay for the parts above. It goes back on if a sponsor covers something else. No board has been bought.

## 3. COMMS (sky-to-ground) — subtotal $398.35

| Item / exact spec | Qty | Price (ea) | Line total | Retailer | Stock (as shown) | Flag | Source |
|---|---|---:|---:|---|---|---|---|
| LoRa flight module — an FCC-certified Part 15 module, with its certification ID recorded at selection. It must use at least 500 kHz of bandwidth or hop between channels. Candidate: Seeed Wio-SX1262-1W, not cleared: it is the plan since 2026-12-28, but its test report and the finished payload's antenna still need checking (`LINK_BUDGET.md`). It needs a bridge to the logger, see below the total | 1 | $9.90 | $9.90 | Seeed | n/a | ESSENTIAL · OPEN | The RFM95W breakout below does not fly as it is. Amateur radio rules do not cover a sponsored flight. |
| LoRa bench radio, not for flight — Adafruit RFM95W LoRa Radio Transceiver Breakout, 868/915 MHz (PID 3072) | 1 | $19.95 | $19.95 | Adafruit | In stock | ESSENTIAL · SPONSOR-ABLE | https://www.adafruit.com/product/3072 |
| LoRa ground — Adafruit LoRa Radio Bonnet with OLED, RFM95W @ 915 MHz (PID 4074, for Raspberry Pi ground station) | 1 | $32.50 | $32.50 | Adafruit | In stock | ESSENTIAL · SPONSOR-ABLE | https://www.adafruit.com/product/4074 |
| Iridium modem — RockBLOCK 9603, Iridium SBD, integrated patch antenna (FP-RB-9603) | 1 | $302.00 | $302.00 | Ground Control Store | Listing showed "Sold out" on one variant at check time — confirm before sponsor money is committed; SparkFun lists the sibling 9603N at $299.95 | ESSENTIAL · SPONSOR-ABLE | https://store.groundcontrol.com/products/rockblock-9603 |
| Iridium airtime — RockBLOCK pay-as-you-go line rental $17.00/mo × 2 months (dev + flight month); message credits extra at 1 credit per 50 bytes sent/received | 1 | $34.00 | $34.00 | Ground Control | Service (no stock) | ESSENTIAL | https://www.groundcontrol.com/products/iridium/short-burst-data-range/short-burst-data-service-plans |

## 4. GROUND — subtotal $81.93

| Item / exact spec | Qty | Price (ea) | Line total | Retailer | Stock (as shown) | Flag | Source |
|---|---|---:|---:|---|---|---|---|
| SDR receiver — RTL-SDR Blog V4 (R828D, 1 ppm TCXO) with antenna set | 1 | $39.95 | $39.95 | RTL-SDR Blog | Limited edition / limited stock per manufacturer post (dongle-only is $29.95) | ESSENTIAL · SPONSOR-ABLE | https://www.rtl-sdr.com/tag/rtl-sdr-blog/ |
| Ground antenna — 915 MHz Yagi, 9 dBi, 824–960 MHz, incl. 16 ft RG58 cable + SMA adapter | 1 | $41.98 | $41.98 | SurfShelter | In Stock | ESSENTIAL · SPONSOR-ABLE | http://surfshelter.com/products/915mhz-lora-antenna-rak-helium-hotspot-miners-antenna-915mhz-yagi-antenna-with-rp-sma-adapter-and-16ft-rg58-50ohm-coaxial-cable/ |
| Internet backhaul — Starlink terminal (ALREADY OWNED — chase-vehicle ground backhaul / livestream uplink) | 1 | $0.00 | $0.00 | Already owned | n/a | ESSENTIAL | — (no purchase; $0 line per mission plan) |

## 5. RECOVERY — subtotal $282.34

| Item / exact spec | Qty | Price (ea) | Line total | Retailer | Stock (as shown) | Flag | Source |
|---|---|---:|---:|---|---|---|---|
| Satellite tracker (primary recovery) — SPOT Trace, Globalstar satellite GPS tracker | 1 | $79.99 | $79.99 | SPOT (findmespot.com, sale from $129.99) | Not stated | ESSENTIAL · SPONSOR-ABLE | https://www.findmespot.com/en-us/products-services/spot-trace |
| SPOT service — Basic tracking $11.95/mo × 12-mo term ($143.40) + activation fee $29.95. **Read this:** SPOT contract plans carry a 12-month term — the true first-year service cost is $173.35, not one month. | 1 | $173.35 | $173.35 | SPOT | Service | ESSENTIAL | https://www.findmespot.com/en-us/products-services/spot-trace |
| Bluetooth finder (last-100-meters) — Apple AirTag, 1-pack | 1 | $29.00 | $29.00 | Apple (price as listed in Dec-2026 tracker comparison citing Apple's store) | Not stated | NICE | https://telecom-digest.org/en/sravneniya/airtag-vs-tile-tracker/ |

**Recovery logic:** LoRa + Iridium give position in flight, but LoRa does not count for long-range recovery; SPOT Trace is independent of both (different satellite network, own batteries) if the payload dies; AirTag only helps once the chase team is within Bluetooth/Find My range of the landing site. Do not cut the SPOT — a lost payload loses the FPGA, the RockBLOCK, and the camera (~$600 of reusable hardware) to save $253.

## 6. CONSUMABLES — subtotal $152.44

| Item / exact spec | Qty | Price (ea) | Line total | Retailer | Stock (as shown) | Flag | Source |
|---|---|---:|---:|---|---|---|---|
| Flight batteries — Energizer Ultimate Lithium AA, 8-pack (L91, rated −40 °F to 140 °F — the HAB-standard cold-proof cell). Two packs for the payload, one for the hot-wire cutter, one for the Bounder. The two cut-downs need different lot numbers | 4 | $17.49 | $69.96 | Best Buy | Not stated | ESSENTIAL | https://www.bestbuy.com/product/energizer-ultimate-aa-lithium-battery-8-pack/J78676YG66/sku/6672977?utm_source=meta&utm_medium=feed&fs=tqabfm |
| Battery heaters — HotHands Hand Warmers, 10-pair value pack (up to 10 hrs). **Ground handling and cold part of climb only (corrected 2026-12-30):** air-activated warmers fade as oxygen falls (about 1% at 30 km) and are not credited to the −30 °C flight thermal floor; the altitude heat case is the electric pads on their own battery string | 1 | $7.48 | $7.48 | Walmart | Low stock (as shown) | ESSENTIAL | https://www.walmart.com/ip/HotHands-10-Hour-Hand-Warmer-10-Pair-Pack/17808715 |
| Gondola basket — foam board, 25 psi XPS (ASTM C578 Type IV), 3/4 inch, 2 × 8 ft or two sheets of 1,200 × 600 mm (proposed), braided cord, swivels, tape, zip ties, nitrile gloves, labels | 1 lot | $75.00 | $75.00 | ESTIMATE — hardware store basket | n/a | ESSENTIAL · SPONSOR-ABLE | **ESTIMATE:** no single SKU exists for this basket of commodity hardware items, so no single retailer page can verify it; $75 is a deliberately padded allowance, receipts to replace it at purchase time. |

---

## RECONCILIATION vs $5,000

| Group | Subtotal |
|---|---:|
| 1. Flight | $1,188.95 |
| 2. Payload | $544.42 |
| 3. Comms | $398.35 |
| 4. Ground | $81.93 |
| 5. Recovery | $282.34 |
| 6. Consumables | $152.44 |
| **Merchandise + services subtotal, priced lines only** | **$2,648.43** |
| Shipping + sales tax buffer (10% — covers multi-retailer shipping and sales tax) | $264.84 |
| **PRICED TOTAL** | **$2,913.27** |
| **Budget** | **$5,000.00** |
| **HEADROOM on priced lines** | **$2,086.73** |

**Status: priced lines UNDER budget by $2,086.73. Purchases: ZERO.** Lines marked OPEN are priced as candidates and are not chosen yet. These are not in the total yet:

- a fill scale that reads to 50 g or better: candidate $10.99, OPEN
- **a bridge between the logger and the radio module**, from I2C to SPI (`RADIO_CONNECTION.md`, way C). Candidate: the maker's test board for the NXP SC18IS606, $22.22, OPEN. The price of the chip alone was not looked up, and nobody has checked that the board fits the box.
- two power meters for T2, one for each string: Adafruit INA228 (PID 5832), $14.95 each, $29.90 together, OPEN. No meter is owned, so B rows 9 and 10 wait for them too. The ground station's Raspberry Pi, next line, reads them
- **a Raspberry Pi for the ground station. It was missing here:** the LoRa bonnet above works only on one, and none is owned or listed. Candidate Raspberry Pi 3 Model B, [$35.00](https://www.canakit.com/raspberry-pi-3-model-b.html), with its [power supply](https://www.pishop.us/product/raspberry-pi-12-5w-power-supply-us-white/), $8.80, together $43.80, OPEN. It also records both power meters (`ground/meter.py`), and the 128 GB card listed above, which suits neither flight job, can be its card. The cheaper Zero 2 W with header ($19.80 to $20.75) was sold out at two shops
- the heater's own cells, ruled 2026-12-27: one more 8-pack ($17.49), a second pad ($7.95) and a second switch ($3.95), together $29.39, OPEN
- three holders for four cells each, two for the main string and one for the heater: [Adafruit 3859](https://www.adafruit.com/products/3859), $2.95 each, $8.85 together, OPEN
- the cells that T2 empties: up to two more 8-packs, $34.98, OPEN. The payload packs above cover only the flights
- a converter for the experiment bays, $6.95, OPEN. Each bay keeps its 500 mA (`PART_LIMITS.md`)
- two memory cards in place of the one listed: V30 for the camera, rated to −40 °C for the logger, OPEN. Camera candidate: SanDisk Extreme 64 GB, A2 and V30, [$27.99 at B&H](https://www.bhphotovideo.com/c/buy/Memory-Cards/ci/1097/N/4093113320). It holds 2.8 hours of 4K, more than the battery lasts. The 128 GB one costs $42.99 and is not needed, since only part of flight 1 is filmed. Cold-rated candidate: Transcend TS8GUSDC10I, $12.99, on backorder (`PART_LIMITS.md`)
- a thermostat for the heater. None found
- a way to start the camera in the closed box, for example the maker's remote control (`PART_LIMITS.md`, point 5)
- a thermal cut-off for the heater: Sensata Airpax 67L045, candidate $10.95, with two more switch boards at $3.95 each, OPEN (`POWER_HEATING_BUDGET.md` section 11)
- two resistors, a stacking header for the Raspberry Pi, a programming cable, wire and connectors
- a piece of aluminium sheet, 40 × 40 × 0.5 mm, for the converter of the experiment bays, and 1.5 mm birch plywood for its holder, the camera's plate and the corner angles
- a low-pressure sensor, if pressure is wanted above 9 km

**Priced candidates together: $246.91.** With them the list comes to **$3,160.18**, which leaves **$1,839.82** of the $5,000. That is before their shipping and tax and before everything in the list that has no price. Nothing is ordered. The room is not a reason to buy more: each new line still needs its own reason. If money gets short, the outside-air probe and the safety lines may not be cut.

**The budget was $3,000 until 2026-12-27.** The project owner raised it to $5,000 that day. This answers the open question whether the list may go over $3,000. A part is ordered only when sponsor money that has really arrived covers it (gate G0 in `MISSION_PLAN.md`). None has arrived yet.

**Assumption:** both cut-downs come back from Flight 1. If the Bounder is lost, Flight 2 needs another $315 plus the buffer. That fits in the $5,000.

Suggested uses for the priced headroom, in priority order (none spent without owner approval / sponsor funding):
1. **The unpriced items above** — required for flight and for the neck-lift measurement.

A helium reserve (about $200) and a spare balloon ($115) are not in the list. They come after the parts without a price. Travel, film costs and a reserve are set aside in `MISSION_PLAN.md` section 7.

**If a sponsor funds only part of it, cut in this order:** AirTag ($29.00) → second month of Iridium line rental held until flight month ($17.00). Never cut: SPOT Trace + service, parachute, the two cut-downs, lithium batteries, or the RockBLOCK — those are the recovery, termination and link-proof core.

## Sponsor-ask summary (what to put in front of sponsors)

- **Cash-equivalent ask on priced lines: $2,913.27** for the two-flight program as priced above, with the cut-downs and the OPEN candidates included. The unpriced items above are extra. Nothing is bought until funded.
- **In-kind asks that map 1:1 to real lines:** one helium tank with the filler ($297) and a second tank ($237) · GoPro HERO (electronics retailer, $219.99) · RockBLOCK 9603 (Ground Control / satcom reseller, $302) · iCEBreaker + Adafruit/SparkFun boards (maker-electronics sponsor, ~$137) · 1500 g balloons ×2 (Scientific Sales, $230).
- **Every SPONSOR-ABLE line above is a logo-on-the-gondola / logo-in-frame-at-100,000-ft placement.**

## Verification notes

- Unchanged priced lines still carry the 2026-12-25 retailer prices. The 1500 g balloon ($115) and 6 ft parachute ($65.50) were read from retailer/maker pages on 2026-12-26. The 6 ft chute stock is unknown: Scientific Sales showed backordered, Unavailable, and an in-stock banner on the same page. The gondola basket remains an ESTIMATE. On 2026-12-26 the HAB-1500 page also showed both “In Stock Now: Ships Immediately” and “Unavailable”, and it stated no radar-reflective material. See `CUTDOWN_PART101_STUDY.md`.
- Lift, landing, neck lift and helium volume are the paper figures in `FLIGHT_BUDGET.md`. They are estimates. No fill, weighing or drop test has been done.
- Stock flags are "as shown" on the search-result listing at check time, not a live inventory guarantee. Two watch items: RockBLOCK 9603 (showed sold out on one variant) and RTL-SDR Blog V4 (limited-edition production) — confirm both before any sponsor money moves.
- Helium pricing is the Phoenix Welding Supply February 2026 rental example, read again 2026-12-31: gas $207, balloon filler $60, rental $10 a day. That page says you own the filler attachment, so the filler is on the first tank only and the second tank is $237. That page lists no cylinder deposit. The $450 refundable-deposit example is ProCylinder's rental page, read 2026-12-31 (https://www.procylinder.com/home). A local quote is still a pre-purchase gate, because Airgas and most welding suppliers are quote-only online.
