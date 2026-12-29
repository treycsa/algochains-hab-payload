# Radio link budget, 200 to 400 km

As of Dec 27, 2026. This is a calculation, checked against another team's flight. Nothing of ours has transmitted.
Reproduce it with `python analysis/link_budget.py`, and the flight check with `--check`.

## 1. Result

- **200 km works on paper, with room to spare.** With the planned parts and the payload at 30 km, about 98% of beacons should arrive, or 85% in the cautious case.
- **400 km is not proven, and the planned set-up could fail there.** Leaving the ground out, about 82% of beacons arrive, or 44% in the cautious case. Over flat ground the planned 3 m mast sits in a dead spot, and that falls to 26%, or 5%. The mission plan asks for 80% over the flight.
- **Use SF12, 500 kHz and 17 dBm.** It is the simplest setting that meets the US rule and the chip's limits. Slower 125 kHz settings hear further, but need complicated channel hopping (section 2).
- **No single antenna height works everywhere.** At 1.6 m the 400 km dead spot becomes a strong spot, but a new one appears near 260 km. The spots also move with the payload's height, so the mast should slide.
- **This radio will not find a payload that lands far away.** At 400 km it drops behind the horizon while still 9 km up. The Iridium modem and the SPOT tracker have to cover the landing.

Payload at 30 km, height above the ground station. Each cell is the margin in dB, then the chance of one beacon arriving, expected / cautious.

| Ground distance | Angle above horizon | Ground reflection left out | Mast 1.6 m, flat ground | Mast 3 m, flat ground | Lost below |
|---:|---:|---:|---:|---:|---:|
| 10 km | 71.5° | 14.8, 100% / 97% | 15.0, 100% / 97% | 13.1, 100% / 94% | 0.0 km |
| 100 km | 16.3° | 15.7, 100% / 98% | 16.0, 100% / 98% | 14.7, 100% / 97% | 0.5 km |
| 200 km | 7.8° | 10.4, 98% / 85% | 12.9, 100% / 94% | 14.0, 100% / 96% | 2.2 km |
| 260 km | 5.7° | 8.2, 95% / 72% | **0.3, 52% / 16%** | 7.7, 94% / 69% | 3.8 km |
| 300 km | 4.7° | 7.0, 92% / 64% | 7.2, 93% / 65% | 11.5, 99% / 89% | 5.1 km |
| 350 km | 3.7° | 5.7, 87% / 53% | 9.7, 97% / 82% | 5.5, 86% / 52% | 6.9 km |
| 400 km | 2.9° | 4.5, 82% / 44% | 9.6, 97% / 81% | **-3.2, 26% / 5%** | 9.1 km |
| 500 km | 1.7° | 2.6, 70% / 30% | 6.1, 89% / 57% | 7.9, 94% / 70% | 14.3 km |

Every number is **[estimated]**. The horizon is a smooth earth with a 3 m mast. Hills make it worse.

## 2. Radio settings

A beacon is 50 bytes, 5 of them its seal, sent every 10 s. Two limits shape the choice:

- **The US rule.** [47 CFR 15.247](https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-15/subpart-C/subject-group-ECFR2f2e5828339709e/section-15.247) lets a signal at least 500 kHz wide stay on one channel. A 125 kHz signal must hop over at least 50 channels and stay at most 0.4 s on each in any 20 s.
- **The chip.** The [SX1276 datasheet](https://cdn.sparkfun.com/assets/7/7/3/2/2/SX1276_Datasheet.pdf) (table 35) allows +20 dBm for only 1% of the time. Without that limit the maximum is +17 dBm.

| Setting | Time on air | Share of time | Weakest signal | What the US rule needs | Margin at 400 km |
|---|---:|---:|---:|---|---:|
| SF9, 125 kHz | 0.33 s | 3.3% | -129 dBm | Hop over 50 channels | 3.5 dB |
| SF10, 125 kHz | 0.62 s | 6.2% | -132 dBm | Hop in the middle of each packet | 6.5 dB |
| SF12, 125 kHz | 2.30 s | 23% | -136 dBm | Hop in the middle of each packet | 10.5 dB |
| SF11, 500 kHz | 0.29 s | 2.9% | -128 dBm | One fixed channel | 2.5 dB |
| **SF12, 500 kHz** | **0.53 s** | **5.3%** | **-130 dBm** | **One fixed channel** | **4.5 dB** |

SF12 at 500 kHz is the choice because the receiver can stay on one channel. The wide signal also tolerates more clock error in the cold.

The chip can also hop inside a packet, which would make SF10 to SF12 at 125 kHz possible and gain 2 to 6 dB. Both ends must then hop in step, and SF12's opening alone lasts almost exactly 0.4 s. Keep that as a later upgrade, after a bench test.

A budget that uses SF12, 125 kHz and +20 dBm shows about 9 dB more. On one fixed channel that breaks the US rule, and at one beacon every 10 s it breaks the chip's limit.

For whoever writes the radio code: the datasheet points to an errata note with extra register settings for 500 kHz. Without them the receiver may be less sensitive.

### The radio board has to change

The project's launch rules review found no FCC approval for the planned RFM95W board, so plan to replace the one that flies. [47 CFR 15.23](https://www.law.cornell.edu/cfr/text/47/15.23) exempts some home-built devices, but only for personal use, which a sponsored flight may not be.

The candidate is Seeed's Wio-SX1262-1W module, listed at [$9.90](https://www.seeedstudio.com/Wio-SX1262-1W-p-7007.html). It is not cleared for this flight yet. Nothing is ordered.

| Point | What the sources say |
|---|---|
| Approval | [FCC ID Z4T-WIO-SX1262-1W](https://files.seeedstudio.com/Seeed_Certificate/documents_certificate/100013283-FCC.pdf), granted November 9, 2026. The approval class for a fixed wide channel lists 902 to 928 MHz at up to 0.68 W conducted |
| Power | Keep the +17 dBm used in this budget. **That is the power out of the module, not the number that the program gives the chip.** By the [module's data sheet](https://files.seeedstudio.com/products/100013283/src/Wio-SX1262-1W%20Wireless%20Module%20Datasheet.pdf) (figure 7), chip setting -1 already gives about 17.4 dBm. The sheet recommends 12 at most, and above 15 it calls the risk of damage extremely high |
| Current | About 0.23 to 0.25 A at 5 V while it sends at 16.5 to 17.4 dBm, read off the sheet's figure 6. At 30 dBm it is 1.1 A, which our 5 V supply was not designed for |
| Range | At +17 dBm the results in section 1 do not change |
| Transmit time | We found no 1% limit in the parts of the [SX1262 datasheet](https://media.digikey.com/pdf/Data%20Sheets/Semtech%20PDFs/SX1261-62_v1.2_Jun2019.pdf) we read. The module adds its own amplifier, so check the module's datasheet too |
| Receiver | The ground board can stay, so the -130 dBm figure still applies |
| Radio code | For 500 kHz, the SX1262 datasheet (section 15.1) says to clear bit 2 of register 0x0889 before each packet. Otherwise receivers may hear it less well |
| Cold | Rated -40 to 85 °C, so it must stay inside the box |

**This module is the plan since 2026-12-28, and it is not cleared. To settle before it flies:**

- **Other transmitters.** The gondola also carries the Iridium modem and the SPOT tracker. The approval allows transmitters that operate at the same time only if they are evaluated with the FCC's multi-transmitter procedure. That has not been done.
- **The finished payload.** The approval makes whoever builds the module in responsible for checking that the whole product meets FCC rules. It also requires 20 cm between the antenna and people, and separate approval for a different antenna setup. Our whip has to be checked against the approved antennas.
- **Our setting.** The [public test report](https://fccid.io/Z4T-WIO-SX1262-1W/Test-Report/Test-Report-1-9797940.pdf) (Ti-EE26071015-602, October 23, 2026) does not name a spreading factor anywhere in its text, so SF12 is not shown. It tested 500 kHz at the module's high power only: 27.8 to 28.3 dBm, reading 6.6 to 7.1 dBm in any 3 kHz with a peak detector, against a limit of 8. Slower settings read higher. If the lab used SF7, SF12 would pass only up to about 14 dBm, and we would lose about 3 dB. If it used SF8, 17 dBm would just pass [estimated, with the arithmetic of [RADIO_CONNECTION.md](RADIO_CONNECTION.md), section 3]. Only the maker can say which.
- **The channel.** The report's 500 kHz channels do not include 915.0 MHz. The nearest one that was tested is 914.5 MHz. No frequency is chosen yet.
- **The connection.** The logger board has one free pin and no SPI header, so this module can't be wired to it directly. The plan is a bridge on the Qwiic wires ([RADIO_CONNECTION.md](RADIO_CONNECTION.md), way C).

The smaller [Wio-SX1262](https://fccid.io/Z4T-WIO-SX1262) was considered first and dropped. Its approval says it "must not be co-located or operating in conjunction with any other antenna or transmitter", which this gondola cannot meet.

## 3. The budget at 400 km

| Step | dB | Basis |
|---|---:|---|
| Transmit power | 17.0 dBm | Chip limit, section 2 |
| Cable to the whip | -0.5 | [estimated] 200 mm and connectors |
| Whip antenna | 0.0 | [estimated] 0 dBi at the horizon, ±2 |
| Spreading over 401 km | -143.8 | Free space, 915 MHz |
| Air | -0.5 | [estimated] |
| Yagi antenna | +9.0 | Seller's figure |
| Aiming error | -1.0 | [estimated] |
| 16 ft of RG58 and connectors | -2.7 | [Belden 8240](https://www.belden.com/products/cable/coax-triax-cable/50-ohm-coax-cable/8240): 13.7 dB per 100 ft at 900 MHz, plus 0.5 |
| **Arrives** | **-122.5 dBm** | |
| Radio noise at the site | 3.0 | [estimated] ±3. The weakest item here |
| Weakest signal it can decode | -130 dBm | Datasheet, typical |
| **Left over** | **4.5 dB** | |

- **Chance of one beacon:** signals are assumed to scatter by 5 dB from packet to packet. The strongest stations in the flight below scattered by about 4 to 6 dB.
- **Cautious case:** the ±2 dB antenna, ±3 dB site noise and ±2 dB receiver errors combine to ±4.1 dB. The cautious figure takes off 5.2 dB, so 9 in 10 cases should beat it.
- **Straight overhead:** a whip sends almost nothing off its tip. The blueprint says the downward whip "points at the customer", but its weakest direction is straight down. The short distance makes up for it.
- **Ground reflection:** worked out for smooth, flat, dry ground. Rough ground weakens both the strong and the dead spots, so real results should fall between the columns in section 1.

## 4. Does it match real flights?

On 11 June 2019 a French team flew small LoRa radios to 31 km and [published the packets that were received](https://github.com/FabienFerrero/HAB_Relay_STM32Contest). `analysis/lora_flight_2019.csv` is our summary of three of them. Volunteer ground stations heard them, some more than 600 km away.

| Distance | Radio-to-station links | Packets heard | Links with 20 or more | Loss beyond free space | Scatter | Share of logged packets, median / best |
|---|---:|---:|---:|---:|---:|---:|
| 200-300 km | 77 | 4,249 | 47 | +3.0 dB | 3.7 dB | 23% / 65% |
| 300-400 km | 113 | 4,868 | 49 | +4.1 dB | 4.1 dB | 17% / 48% |
| 400-500 km | 168 | 5,756 | 69 | +1.3 dB | 3.0 dB | 13% / 58% |
| 500-600 km | 50 | 877 | 12 | -0.1 dB | 1.9 dB | 9% / 47% |

**What it supports:** small LoRa radios on a balloon can be received at 300 to 600 km, thousands of times in one flight, at levels that fit free space.

**What it cannot test:** whether typical loss is higher than ours. Only decodable packets are in the data, so the most loss that could show up is roughly 8 dB at 350 km and 6 dB at 450 km. A close match was partly bound to happen.

**What it does not support:** our chance of each beacon arriving. Even the best station at 300 to 500 km heard only about half the packets. Those stations were shared, not aimed, and the published data does not give each packet's setting, so the shares cannot be compared directly with ours.

**Limits of the check:**
- The true loss and scatter are larger than shown, most of all far away.
- Shares count only packets that at least one station heard. Some log entries look like one packet split in two, a few have wrong times, and some stations report impossibly weak signals. An independent check found these move the 300-400 km loss by about 0.4 dB.
- The transmit power (14 dBm, the usual European setting) is our assumption. The stations' antennas are unknown and count inside the loss.
- It was 868 MHz in Europe. We use 915 MHz in the US, where the band may be noisier.

**Other flights:**
- A 14 dBm balloon was heard at [766 km](https://www.thethingsnetwork.org/article/lorawan-distance-world-record) in 2019, by a station on a 2,253 m mountain. From the published readings, the signal was 0.5 dB stronger than plain free space, antennas included.
- A [2026 flight](https://servet.ibercivis.es/en/2026/10/25/servet-xii-live-stratospheric-balloon-lora-ssdv-telegram/) at 17 dBm had only a few dB to spare at 53 km. Most telemetry got through, but about a third of the longer image packets were lost. Its receiver sat on a balcony between buildings, and the signal was at least 12 dB weaker than free space. That is more than the 6 dB lost by going from 200 to 400 km, so the ground station's position matters a great deal.

## 5. What to do

| Change | Gain at 400 km | Cost |
|---|---|---|
| Use SF12, 500 kHz, 17 dBm | Meets both limits on one channel | $0 |
| Make the mast slide from 1.5 to 3 m, and set it by signal strength | Up to about 13 dB over flat ground | Not priced. The mast is not in the parts list |
| Pick a site with a clear, low horizon toward the drift, away from buildings | 12 dB or more, going by the 2026 flight | $0 |
| Mount the Yagi upright, to match the whip | Avoids a large loss | $0 |
| Put the receiver at the antenna and drop the long cable | 1 dB at our assumed noise, up to 2.2 dB at a silent site | Needs a weather cover |
| Add an amplifier at the antenna | 2.4 dB at our assumed noise, up to 8.4 dB at a silent site | Not priced. Measure the site's noise first |

**A ground test that stands in for 400 km.** Test T6 asks for 10 km with margin, which says little about 400 km. Free-space loss is 91.7 dB at 1 km and 143.8 dB at 400 km. With a clear view over 1 km and 52 dB of attenuators in the receiver's cable, the radio sees a 400 km signal. This needs a legal way to transmit first.

## 6. Still open

- Measure the noise at the launch site at 902 to 928 MHz. This only needs a receiver.
- Measure the whip on the real gondola, with the batteries and boards in place.
- Clear the replacement radio: its use beside the Iridium modem and SPOT tracker, its antenna, and whether our setting was tested (section 2). Nothing transmits until then.
- Decide whether the mission plan's 80 to 90% packet target applies out to 400 km. This budget supports it to about 200 km. In the [wind drift study](DRIFT_STUDY.md), 3 of 600 simulated normal flights from May to September went past 200 km, and 77 of 840 in other months.
