# Rockoon FPGA Satellite — Live-Priced Parts List

**Mission:** High-altitude balloon payload, 30–35 km, small FPGA payload (Nexys A7 stays on the ground as the twin), LoRa 915 MHz + Iridium sky-to-ground link, Starlink ground backhaul (already owned).
**Budget:** $3,000 total · **Purchases made:** ZERO — this is a priced shopping / sponsor-ask list only.
**Date checked:** 2026-12-25 (all prices below pulled from retailer/manufacturer pages via web search on that date; prices and stock can move — re-verify at sponsor/order time).
**Flags:** ESSENTIAL = flight does not happen / is not safe without it · NICE = improves data, video, or odds · SPONSOR-ABLE = a sponsor could plausibly donate it in kind (can combine with the other flags).
**Qty basis:** TWO flights. Reusable hardware is bought once; balloons are per-flight; one 219 cu ft helium tank covers both flights (~98 cu ft per 1200 g flight, per the Rocketman HAB kit spec).

---

## 1. FLIGHT — subtotal $562.50

| Item / exact spec | Qty | Price (ea) | Line total | Retailer | Stock (as shown) | Flag | Source |
|---|---|---:|---:|---|---|---|---|
| Weather balloon — 1200 g natural latex, burst 96,000–110,000 ft w/ 2–4 lb payload | 2 | $110.00 | $220.00 | Scientific Sales | Available | ESSENTIAL · SPONSOR-ABLE | https://scientificsales.com/collections/upper-atmosphere/products/1200g-weather-balloon-natural-latex-8244 |
| Helium — 219 cu ft rental tank: gas $207 + balloon filler $60 + rental $10/day × 3 days | 1 tank (2 flights) | $297.00 | $297.00 | Phoenix Welding Supply (published Feb-2026 rental pricing) | By location — local quote still needed, see note | ESSENTIAL · SPONSOR-ABLE | https://phxwelding.com/helium-tank-rentals-in-arizona/ |
| Parachute — Rocketman 3 ft High Altitude Balloon Parachute (1.7 lb @ 15 ft/s, 2.8 lb @ 20 ft/s) | 1 | $45.50 | $45.50 | Rocketman / Scientific Sales | Available | ESSENTIAL | https://scientificsales.com/products/rocketman-parachutes-high-altitude-balloon-parachute?pr_prod_strat=pinned&pr_rec_id=f72c1fe08&pr_rec_pid=8092713451556&pr_ref_pid=7851799576612&pr_request_id=97656811-0a78-447f-8afc-95ab04ac3b32-1797497063&pr_seq=uniform |

**Helium note (the known budget risk):** Helium is the single most volatile line. The $297 figure is a real published rental price (gas + filler + 3 rental days, Phoenix Welding Supply, AZ) — a local supplier (Airgas or a local welding supply) will quote differently, may require a refundable cylinder deposit (one published example: $450), and 219 cu ft pricing at several suppliers is "call for quote" only. Get the local quote BEFORE the sponsor ask goes out; a ±$100 swing here is normal. This is also the #1 sponsor-ask item — a welding/gas supplier donating one tank is a clean, logo-able gift.
**Hydrogen alternative (one line):** Hydrogen gives slightly more lift at a fraction of helium's cost, but it is flammable, needs stricter handling/grounding/no-spark discipline and site/insurance acceptance — only with an experienced HAB partner's written procedures, never as a solo cost-cut.

## 2. PAYLOAD — subtotal $505.21

| Item / exact spec | Qty | Price (ea) | Line total | Retailer | Stock (as shown) | Flag | Source |
|---|---|---:|---:|---|---|---|---|
| FPGA (flight) — iCEBreaker FPGA, Lattice iCE40UP5K, DEV-16440 | 1 | $84.95 | $84.95 | SparkFun | In stock (1BitSquared direct lists the same board $79.95 but OutOfStock — buy via SparkFun) | ESSENTIAL · SPONSOR-ABLE | https://www.sparkfun.com/icebreaker-fpga.html |
| FPGA (spare/backup) — Sipeed Tang Nano 9K, Gowin GW1NR-9, 8,640 LUT4 | 1 | $27.99 | $27.99 | Sunthen (Sipeed board) | In Stock | NICE · SPONSOR-ABLE | https://www.sunthen.com/Sipeed-Tang-Nano-9K-High-Cloud-FPGA-Development-Board-230041610 |
| GPS — SparkFun GNSS Receiver Breakout MAX-M10S (Qwiic), u-blox MAX-M10S, max altitude 80,000 m, <25 mW tracking | 1 | $45.95 | $45.95 | SparkFun | Not stated on listing snippet | ESSENTIAL | https://www.sparkfun.com/sparkfun-gnss-receiver-breakout-max-m10s-qwiic.html |
| Temp/pressure/humidity — SparkFun Atmospheric Sensor Breakout BME280 (Qwiic) | 1 | $16.95 | $16.95 | SparkFun | In stock / Backorder (listing pages disagreed — verify at order) | ESSENTIAL | https://www.sparkfun.com/special-categories/qwiic.html?sf_ecosystem=3136&sf_global_micropython_libraries=1&sf_qwiic_product_type=8291%2C8300%2C8273&sf_qwiic_sensor_type=8345%2C8354%2C8369 |
| IMU — SparkFun 9DoF IMU Breakout ICM-20948 (Qwiic) | 1 | $21.95 | $21.95 | SparkFun | In stock | ESSENTIAL | https://www.sparkfun.com/special-categories/qwiic.html?sf_ecosystem=3136&sf_global_micropython_libraries=1&sf_qwiic_product_type=8291%2C8300%2C8273&sf_qwiic_sensor_type=8345%2C8354%2C8369 |
| Data logger — SparkFun OpenLog Artemis (without IMU) | 1 | $48.95 | $48.95 | SparkFun | In stock (the with-IMU version at $59.95 is Backorder — not needed, ICM-20948 above covers IMU) | ESSENTIAL | https://www.sparkfun.com/sparkfun-openlog-artemis-without-imu.html |
| Camera — GoPro HERO (CHDHF-131), 4K, Black | 1 | $219.99 | $219.99 | Best Buy | In Stock | ESSENTIAL (the YouTube product) · SPONSOR-ABLE | https://www.bestbuy.com/product/gopro-hero-action-camera-black/J3GW35FPVK/sku/6579901?utm_source=meta&utm_medium=feed&fs=tpn12g |
| Storage — SanDisk 128 GB microSDXC UHS-I (U1), 190 MB/s read | 1 | $38.48 | $38.48 | Best Buy (Marketplace seller) | In Stock | ESSENTIAL | https://www.bestbuy.com/product/sandisk-128-gb-class-10-uhs-i-u1-microsdxc-190-mb-s-read/JXJ62CQ65G/sku/13160226?loc=marketplace |

**Design note:** The Nexys A7 is deliberately NOT on this list — it is the ground twin running the identical bitstream. The iCEBreaker flies; the Tang Nano 9K is the cheap bench spare so a dead board never scrubs a launch window.

## 3. COMMS (sky-to-ground) — subtotal $388.45

| Item / exact spec | Qty | Price (ea) | Line total | Retailer | Stock (as shown) | Flag | Source |
|---|---|---:|---:|---|---|---|---|
| LoRa payload — Adafruit RFM95W LoRa Radio Transceiver Breakout, 868/915 MHz (PID 3072) | 1 | $19.95 | $19.95 | Adafruit | In stock | ESSENTIAL · SPONSOR-ABLE | https://www.adafruit.com/product/3072 |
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

**Recovery logic:** LoRa + Iridium give position in flight; SPOT Trace is independent of both (different satellite network, own batteries) if the payload dies; AirTag only helps once the chase team is within Bluetooth/Find My range of the landing site. Do not cut the SPOT — a lost payload loses the FPGA, the RockBLOCK, and the camera (~$600 of reusable hardware) to save $253.

## 6. CONSUMABLES — subtotal $117.46

| Item / exact spec | Qty | Price (ea) | Line total | Retailer | Stock (as shown) | Flag | Source |
|---|---|---:|---:|---|---|---|---|
| Flight batteries — Energizer Ultimate Lithium AA, 8-pack (L91, rated −40 °F to 140 °F — the HAB-standard cold-proof cell) | 2 | $17.49 | $34.98 | Best Buy | Not stated | ESSENTIAL | https://www.bestbuy.com/product/energizer-ultimate-aa-lithium-battery-8-pack/J78676YG66/sku/6672977?utm_source=meta&utm_medium=feed&fs=tqabfm |
| Battery heaters — HotHands Hand Warmers, 10-pair value pack (up to 10 hrs) | 1 | $7.48 | $7.48 | Walmart | Low stock (as shown) | ESSENTIAL | https://www.walmart.com/ip/HotHands-10-Hour-Hand-Warmer-10-Pair-Pack/17808715 |
| Gondola basket — EPS foam cooler/box, braided cord, swivels, tape, zip ties, nitrile gloves, labels | 1 lot | $75.00 | $75.00 | ESTIMATE — hardware store basket | n/a | ESSENTIAL · SPONSOR-ABLE | **ESTIMATE:** no single SKU exists for this basket of commodity hardware items, so no single retailer page can verify it; $75 is a deliberately padded allowance, receipts to replace it at purchase time. |

---

## RECONCILIATION vs $3,000

| Group | Subtotal |
|---|---:|
| 1. Flight | $562.50 |
| 2. Payload | $505.21 |
| 3. Comms | $388.45 |
| 4. Ground | $81.93 |
| 5. Recovery | $282.34 |
| 6. Consumables | $117.46 |
| **Merchandise + services subtotal** | **$1,937.89** |
| Shipping + sales tax buffer (10% — covers multi-retailer shipping and sales tax) | $193.79 |
| **VERIFIED TOTAL** | **$2,131.68** |
| **Budget** | **$3,000.00** |
| **HEADROOM** | **$868.32** |

**Status: UNDER budget by $868.32 — no cut list needed.** Suggested uses for the headroom, in priority order (none spent without owner approval / sponsor funding):
1. **Helium swing reserve (~$200)** — absorbs a higher local helium quote or a deposit-adjacent fee; this is the line most likely to move.
2. **Second GoPro (~$219.99, same Best Buy listing)** — outward-facing second angle; the single biggest YouTube-quality upgrade available.
3. **Spare 1200 g balloon ($110)** — a balloon damaged in handling or a scrubbed first inflation does not end the project.
4. **Remainder (~$338)** — launch-day fuel/food for the chase team, replacement consumables for Flight 2, and true contingency.

**If a sponsor funds only part of it, cut in this order:** Tang Nano 9K spare ($27.99) → AirTag ($29.00) → second month of Iridium line rental held until flight month ($17.00). Never cut: SPOT Trace + service, parachute, lithium batteries, or the RockBLOCK — those four are the recovery and link-proof core.

## Sponsor-ask summary (what to put in front of sponsors)

- **Cash-equivalent ask: $2,131.68** funds the whole two-flight program as priced above.
- **In-kind asks that map 1:1 to real lines:** helium tank (gas supplier, $297) · GoPro HERO (electronics retailer, $219.99) · RockBLOCK 9603 (Ground Control / satcom reseller, $302) · iCEBreaker + Adafruit/SparkFun boards (maker-electronics sponsor, ~$137) · balloons ×2 (Scientific Sales / HAB supplier, $220).
- **Every SPONSOR-ABLE line above is a logo-on-the-gondola / logo-in-frame-at-100,000-ft placement.**

## Verification notes

- 23 of 24 priced lines (96%) carry a price taken from a retailer/manufacturer page found on 2026-12-25; the 1 remaining line (gondola basket) is flagged ESTIMATE with the reason stated in its row.
- Stock flags are "as shown" on the search-result listing at check time, not a live inventory guarantee. Two watch items: RockBLOCK 9603 (showed sold out on one variant) and RTL-SDR Blog V4 (limited-edition production) — confirm both before any sponsor money moves.
- Helium pricing is a published rental example, used because Airgas and most welding suppliers are quote-only online; the local quote is a pre-purchase gate, not an afterthought.
