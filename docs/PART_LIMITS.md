# Are the parts rated for this flight?

Paper check, 2026-12-27. Nothing has been bought or tested. It compares what each maker states with the flight: cold, height, voltage and current. Ratings are **[typical]**, the maker's words. Flight figures are **[estimated]**, from `python analysis/part_limits.py`. Prices and stock were read on 2026-12-27.

## What needs a decision

**Ruled on 2026-12-27, nothing ordered:** (1) The UPduino v3.1 is the fallback for the flight board. Write its pin file and build. The iCEBreaker line stays open. (2) Two memory cards, both open candidates. The search for a cheaper cold-rated one goes on. (3) The bays get a converter of their own, an open candidate, and keep 500 mA each. (4) Everything named goes in the inner box. The layout and the weight split need a new check, and T2 records the hottest air in the box.

The points as they were put:

1. **The flight board is hard to buy.** SparkFun, the shop on our list, has [retired it](https://www.sparkfun.com/products/16440). The maker is [out of stock](https://1bitsquared.com/collections/embedded-hardware/products/icebreaker). Mouser has [none, and expects 248 on 20 August 2027](https://www.mouser.com/en/ProductDetail/1BitSquared/ICEBREAKER-V1_1?qs=%2BXxaIXUDbq3OxJgd6252Ow%3D%3D). That is too late for a summer 2027 flight. More in "The flight board" below.
2. **One memory card is on the list, and two are needed**, for the logger and for the camera. The listed card suits neither:
   - The camera's [manual](https://www.manualslib.com/manual/3740586/Gopro-Hero.html) asks for class A2 V30, UHS-3 or higher. Ours is listed as U1.
   - The logger's card sits in the inner box, which may cool to −30 °C. SanDisk rates a similar card to −25 °C. Our exact card's page states no temperature. In the model the box is below −25 °C for about 2 hours in both cases.
   - **Proposed:** a V30 card for the camera, and a small card rated to −40 °C for the logger. It writes about 1 MB an hour, so the smallest size will do. [SanDisk](https://www.sandisk.com/products/memory-cards/microsd-cards/industrial-microsd?sku=SDSDQED-032G-XI) and [Transcend](https://us.transcend-info.com/embedded/product/embedded-memory-cards/usdc10i) make such cards. The one price found, [$97.02](https://www.digikey.com/en/products/detail/kingston-technology/SDCIT2-16GB/28521683) for a Kingston card, is too high.
   - **Cheaper candidate, OPEN, accepted 2026-12-27:** Transcend TS8GUSDC10I, 8 GB, rated −40 to 85 °C, [$12.99 at CDW](https://www.cdw.com/product/transcend-industrial-flash-memory-card-8-gb-microsdhc/3379010), on backorder with no date. That is a stored copy of the page, so the price may be old. Three shops ask $109 to $150 for the 16 GB one.
   - Setting the heater to −25 °C instead would take 9.1 Wh in place of 7.5 Wh, and still leave the card nothing to spare.
3. **One 5 V converter cannot feed our own parts and even one full experiment bay.** Each converter gives 1.2 A. The one that feeds everything but the FPGA would need 1.31 A at the worst moment: 0.81 A for our own parts, with the radio's real current, and 0.5 A for one bay. With both bays it is 1.81 A. So the bays need the converter of their own ($6.95) that was ruled on 2026-12-27.
4. **Everything electronic goes in the inner box.** The plans do not say where the converters, heater switch, serial adapter, box sensor and motion sensor sit. The chips with a rating are rated to −40 °C, and the deck outside the box may reach −70 °C.
5. **The camera's own battery does not last the flight. Ruled 2026-12-27: flight 1 films only part of it.** From the launch to the landing takes about 2.6 hours. The battery is built in and lasts [about 1 hour at the highest setting](https://www.bhphotovideo.com/c/product/1845689-REG/gopro_chdhf_131_af_hero.html), and [1 hour 40 minutes at 1080p by the maker's claim](https://actioncamlist.com/cameras/gopro-hero-2024). Both are shop or review pages, and both are for a warm camera.
   - The same shop page says that the camera runs on USB power while it films. At 1,255 mAh and about 3.85 V (assumed) it draws roughly 3 to 5 W, so 3.6 hours take 10 to 17 Wh [estimated]. That is more than the 7.2 Wh the main string needs for everything else, so it cannot simply join that string.
   - **What that shows, at 5 m/s [estimated]:** 60 minutes end at about 18 km, 100 minutes at about 30 km. The burst comes after about 108 minutes. So the burst, the descent and the landing are most likely not on film, and in the cold perhaps not even the view from the top. Nobody may promise them.
   - **Filming plan, to be finished with the time measured in T2:** 1080p instead of 4K. Start as late as possible, because every minute of waiting costs 300 m of height. First the launch and the climb, then the view from the top, then the burst if the time reaches it. The [manual](https://www.manualslib.com/manual/3740586/Gopro-Hero.html) names a remote control that is sold separately, and voice control. It names no timer and no time-lapse. How to start the camera in the closed box is OPEN.
   - A supply of its own (5 V, 1 A by the manual) stays out for now, because it adds weight that the landing speed has little room for. It becomes a candidate only if T2 shows that the camera's battery falls short of the filming plan, and if its real weight fits.
   - Its memory card: 4K is listed at 50 Mb/s, so 64 GB hold 2.8 hours and 128 GB hold 5.7.

## Cold

"Coldest there" is the cold case: −30 °C in the inner box, which is a ruling that T2 has to prove, −70 °C on the avionics deck from the heat model, and −80 °C outside.

<!-- table: python analysis/part_limits.py --write -->

| # | Part | Rated | Rating is for | Place | Coldest there | Result |
|---|---|---|---|---|---:|---|
| B1 | Energizer L91 cells | [−40 to 60 °C](https://batteryguy.com/media/files/technical-docs/tech-spec-sheets/l91-spec.pdf) | part | Inner box | −30 °C | covered, 10 °C to spare |
| B2 | 5 V converters (MPM3610 board) | [−40 to 125 °C](https://www.digikey.ca/en/products/detail/monolithic-power-systems-inc/MPM3610GQV-P/5299007) | chip | Inner box | −30 °C | covered, 10 °C to spare |
| B3 | Heater switch (AO3406 board) | [−55 to 150 °C](https://cdn-shop.adafruit.com/product-files/5648/5648_ds_AO3406.pdf) | chip | Inner box | −30 °C | covered, 25 °C to spare |
| F1 | FPGA on the iCEBreaker (iCE40UP5K-SG48I) | [−40 to 100 °C](https://pages.hmc.edu/brake/class/e155/fa23/assets/doc/FPGA-DS-02008-2-0-iCE40-UltraPlus-Family-Data-Sheet.pdf) | chip | Inner box | −30 °C | covered, 10 °C to spare |
| F2 | 12 MHz clock on the iCEBreaker (SiT2001 in the maker's first drawing) | [−40 to 85 °C](https://www.sitime.com/datasheet/SiT2001) | similar part | Inner box | −30 °C | covered, 10 °C to spare |
| L1 | Logger (chip of the OpenLog Artemis) | [−40 to 85 °C](https://contentportal.ambiq.com/documents/20123/388385/Apollo3-Blue-SoC-Product-Brief.pdf) | chip | Inner box | −30 °C | covered, 10 °C to spare |
| L2 | Memory card in the logger | [−25 to 85 °C](https://katalog.atcomp.cz/katalog/205002200717/Datasheet.pdf) | similar part | Inner box | −30 °C | short by 5 °C |
| G1 | GPS (MAX-M10S) | [−40 to 85 °C](https://content.u-blox.com/sites/default/files/MAX-M10S_DataSheet_UBX-20035208.pdf) | chip | Inner box | −30 °C | covered, 10 °C to spare |
| S1 | Box sensor (BME280) | −40 to 85 °C (DESIGN_BLUEPRINTS.md section 8 item 5) | chip | Inner box | −30 °C | covered, 10 °C to spare |
| S2 | Motion sensor (ICM-20948) | [−40 to 85 °C](https://www.digikey.com/en/products/detail/tdk-invensense/ICM-20948/6623535) | chip | Inner box | −30 °C | covered, 10 °C to spare |
| S3 | Outside probe board (MCP9601) | from −40 °C (POWER_HEATING_BUDGET.md section 11) | chip | Inner box | −30 °C | covered, 10 °C to spare |
| S4 | Outside probe wire (type K) | [−73 to 482 °C](https://datasheet.octopart.com/TT-K-40-SLE-100-Omega-Engineering-datasheet-180572161.pdf) | similar part | Outside | −80 °C | short by 7 °C |
| R1 | Satellite modem (RockBLOCK 9603) | [−40 to 85 °C](https://docs.groundcontrol.com/iot/rockblock/specification/physical-environmental-properties) | part | Inner box | −30 °C | covered, 10 °C to spare |
| R2 | Serial adapter (SC16IS750 board) | [−40 to 95 °C](https://www.nxp.com/docs/en/data-sheet/SC16IS740_750_760.pdf) | chip | Inner box | −30 °C | covered, 10 °C to spare |
| R3 | Radio candidate (Wio-SX1262-1W) | [−40 to 85 °C](https://files.seeedstudio.com/products/100013283/src/Wio-SX1262-1W%20Wireless%20Module%20Datasheet.pdf) | part | Inner box | −30 °C | covered, 10 °C to spare |
| T1 | SPOT Trace | [−30 to 60 °C](https://www.globalstar.com/getmedia/9fc49d30-721a-462c-849b-67ac4e9f7691/spot-trace_sales-sheet.pdf) | part | Avionics deck | −70 °C | short by 40 °C |
| T2 | AirTag | [−20 to 60 °C](https://support.apple.com/111847) | part | Avionics deck | −70 °C | short by 50 °C |
| E1 | Camera (GoPro HERO) | [−10 to 35 °C](https://www.manualslib.com/manual/3740586/Gopro-Hero.html) | part | Avionics deck | −70 °C | short by 60 °C |
| C1 | First cut-down (HAB Bounder) | −80 to 60 °C (CUTDOWN_PART101_STUDY.md section 3.1) | part | Outside | −80 °C | covered, nothing to spare |
| C2 | Cells of the second cut-down (L91) | [−40 to 60 °C](https://batteryguy.com/media/files/technical-docs/tech-spec-sheets/l91-spec.pdf) | part | Outside | −80 °C | short by 40 °C |

<!-- end of table -->

- **"Chip" is a weak basis.** The maker rates the main chip, not the board around it. SparkFun [says so itself](https://community.sparkfun.com/t/sparkfun-redboard-artemis-temperature-specification/39136) about boards with the logger's chip. Test T2 is the only proof for those.
- **The deck is the worst case for SPOT Trace, AirTag and camera.** The figure is for the deck, not for the part itself. Foam pockets and the camera's own heat would help, and neither is in it.
- **The second cut-down's cells** have no heater. The Bounder's rating ends exactly at the design case.
- **The clock's part** is the one that the experiment measures. See the next section: its rating is likely, not certain.
- **B3, the heater switch.** Adafruit's page for product 5648 states no board temperature. The MOSFET on it is an AO3406. Page 1 of the maker's sheet that Adafruit hosts (Rev 7, January 2011) rates junction and storage (TJ, TSTG) −55 to 150 °C. That is a chip rating. The board around it (JST PH plug, 1N4007 diode, passives) has no temperature on that page.
- **S4, the type K probe wire.** Adafruit's page for product 270, and page 1 of the [shop copy of that page](https://media.digikey.com/pdf/Data%20Sheets/Adafruit%20PDFs/270_Web.pdf), say only "Good up to 500 °C (900 °F)". No low temperature. The Technical Details list length, thickness and weight. DigiKey's own catalog line "0 ~ 500 °C" is a shop figure, not on Adafruit's sheet. IEC 60584-1 Type K class 3 covers the alloy to −200 °C; that is not a rating of this braid. Omega's GG glass-wrap and glass-braid Type K, the same construction, is −73 to 482 °C on page 1 of their [fine-wire duplex sheet](https://datasheet.octopart.com/TT-K-40-SLE-100-Omega-Engineering-datasheet-180572161.pdf). 482 °C is 900 °F, which Adafruit rounded to 500 °C. The outside design case is −80 °C, 7 °C below that similar-part low.

## The clock on the flight board

Read 2026-12-28 in the maker's own drawing files, [last state of the old repository](https://github.com/icebreaker-fpga/icebreaker/tree/7ac3d6c14d49333f3d588c4c2785ff4d2ee8614a/hardware). They have moved to [Codeberg](https://codeberg.org/icebreaker-fpga/icebreaker).

- **The part is U7**, five legs, 12 MHz, on 3.3 V. It clocks the FPGA (pin 35) and the USB chip.
- **It is most likely a SiTime SiT2001, a silicon clock and not a quartz crystal.** All drawings from V1.0a to V1.1a use the symbol of that part. Only the first one, V0.1a, gives a full order number: SIT2001BI-S2-33E-12.000000G. By the [data sheet](https://www.sitime.com/datasheet/SiT2001) that means −40 to 85 °C and at most ±25 ppm, with the error at the start, the first year and the supply in it.
- **What is not certain:** the later drawings say "Source: ANY", so another maker's part may be fitted. The cheaper grade of the SiT2001 stops at −20 °C, which the inner box can pass by 10 °C. No drawing of V1.1b, the version now sold, was found.
- **The mark on the part will not settle it.** By the data sheet it holds a letter for the place of manufacture and a lot number, not the grade. T2 has to show that the clock runs at −30 °C.
- **What it means for the experiment:** bare silicon changes by [about 31 ppm for each degree](https://www.cppsim.org/Publications/JNL/perrott_jssc13.pdf), so such clocks measure their own temperature and correct themselves. That is known from papers on this maker's other clocks. The data sheet of ours does not describe it. The flight then measures what the correction leaves over, not the smooth curve of a quartz crystal, and the chart must say so.

## Connectors

The makers' own sheets, read 2026-12-27. The inner box may reach −30 °C.

| Connector | Rated | Current | Wire | Latch | Result |
|---|---|---:|---|---|---|
| [JST XH](https://www.jst-mfg.com/product/pdf/eng/eXH.pdf) | −25 to 85 °C | 3 A | AWG 30 to 22 | none named | short by 5 °C, and too small for the 20 AWG main wire. Taken out |
| [JST GH](https://www.jst-mfg.com/product/pdf/eng/eGH.pdf) | −40 to 105 °C | 1 A | AWG 30 to 26 | yes | covered, for signals only |
| [Molex Micro-Fit 3.0](https://www.farnell.com/datasheets/2794787.pdf) | −40 to 105 °C (a 20-way header) | 5 A | AWG 24 to 20, [terminal 43030-0001](https://www.newark.com/molex/43030-0001/contact-socket-20awg-crimp/dp/56H9410) by a shop's page | yes | candidate for power. No price is known |

**Still owed for the Micro-Fit, before it is chosen:** the temperature range of the exact plug and contact, their current against the largest load on that plug, and proof that the latch holds in the parachute's opening shock.

## Height

Only two makers state a height. The GPS works to 80,000 m, and the flight goes to about 32,000 m. SPOT Trace is specified to 6,500 m, so it is for the landing. For all other parts **no rating for thin air was found**. That is not a pass: test T3 is the check.

## Voltage

| Part | Gets | Allowed | Result |
|---|---|---|---|
| 5 V converters | up to about 15 V, fresh string | [6 to 21 V](https://www.adafruit.com/product/4739) | fits |
| Satellite modem | 5 V | [3.0 to 5.4 V](https://docs.groundcontrol.com/iot/rockblock/electrical/power-supply) | fits, 0.4 V to spare. More can overcharge its capacitor, so measure the converter before connecting it |
| Logger, VIN pin | 5 V | [6.0 V at most](https://learn.sparkfun.com/tutorials/openlog-artemis-hookup-guide/hardware-overview) in the guide, 6.5 V on the product page | fits. **Never connect USB-C while VIN is powered:** the guide says there is no protection between them |
| Serial adapter chip | 3.3 V | [3.0 to 3.6 V](https://www.nxp.com/docs/en/data-sheet/SC16IS740_750_760.pdf) | fits, if the board takes 3.3 V. Its page does not say |
| Radio candidate | 3.3 or 5 V, not chosen | [3.3 to 5 V](https://files.seeedstudio.com/products/100013283/src/Wio-SX1262-1W%20Wireless%20Module%20Datasheet.pdf), damage above 5.5 V | fits |
| Heater switch | up to about 15 V | [30 V, 1.5 A](https://www.adafruit.com/product/5648) | fits for one pad |

## Current on the shared 5 V converter

| If all peaks meet | Amps | Against 1.2 A |
|---|---:|---|
| Our own parts | 0.81 | fits |
| With one bay at its cap | 1.31 | **too much** |
| With both bays at their cap | 1.81 | **too much** |
| No bays, radio at its full 1 W | 1.66 | **too much** |

The modem's 0.47 A is its maker's maximum. The other figures are guesses from [DESIGN_BLUEPRINTS.md](DESIGN_BLUEPRINTS.md) section 3.2, which also asks for a 1.5 A converter. The radio is planned at 17 dBm, about 1/20 of its full power. Its [data sheet](https://files.seeedstudio.com/products/100013283/src/Wio-SX1262-1W%20Wireless%20Module%20Datasheet.pdf) (figure 6) shows about 0.25 A at 5 V there. Until 2026-12-28 this table used 0.12 A, a guess for another module, and one bay still seemed to fit.

## The flight board

- **What was checked:** the four pages above and below only. Micro Center lists a V1.1a, but its page could not be read. A [marketplace seller](https://www.newegg.com/p/18M-075X-01JG1?item=9SIBZSWM283352) offers the older V1.0e for $150.84, against $84.95 on our list.
- **The current version is V1.1b.** The maker lists a USB-C plug, more memory and a new button as changes, and says nothing of the pins. Our pin file is from the V1.0 examples. Compared on 2026-12-28 with the maker's drawings V1.0b, V1.0e and V1.1a: all five pins we use (clock 35, USB data 9, packets 2, pulse 4, green light 37) are the same. No drawing of V1.1b was found, so check that one when it is published.
- **A fallback with the same FPGA** is the [UPduino v3.1](https://tinyvision.ai/products/fpga-development-board-upduino-v3-1), $36 to $41, also with a 12 MHz oscillator. It was sold out too, with orders paused until after 30 December 2026. Its pin file and build are ready: [UPDUINO_PORT.md](UPDUINO_PORT.md).
- **No board is bought or changed by this note.** The step that costs nothing is to look at the stock again each month.
