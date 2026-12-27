# Radio link budget, 200–400 km

Paper study, 2026-12-26. No radio on this project has transmitted. The repo still has no radio code. Reproduce the arithmetic with `python analysis/radio_budget.py`.

This is geometry and free-space loss. It is not a measured link. Receive-only remains the rule until a legal transmit path is chosen. This study does not transmit.

## 1. What the budget is for

Gate G1 calls the flight off if predicted drift is over 400 km. The mission plan's decode target is 100 km. Winter flights already cited in the blueprints came down 221 km and 411 km from their start. The LoRa path therefore has to be looked at out to 200–400 km while the payload is still high.

Iridium SBD and SPOT Trace are satellite paths. Their in-flight delivery on this payload is unknown until those units are tested. They are the recovery path after landing.

## 2. Inputs

| Input | Value | Label |
|---|---|---|
| Frequency | 915 MHz | [typical] US 902–928 MHz ISM |
| TX power | +20 dBm | [typical] Adafruit RFM95W capability. Flight power setting is not chosen |
| TX antenna gain | 0 dBi stand-in | whip gain unknown. 0 dBi is a pessimistic paper stand-in [estimated] |
| RX antenna | 9 dBi Yagi | [typical] parts-list figure |
| Feed loss | 2.0 dB | [estimated] 16 ft RG58-class cable. Not measured |
| Sensitivity | −136 dBm | [typical] SX1276, SF12, 125 kHz, HF port, 25 °C. Flight spreading factor and bandwidth are not chosen |
| Payload altitude used | 30 km | [estimated] design burst is near 32 km |
| Ground mast | 3 m | [estimated] |

Polarisation, gondola swing, Yagi pointing error, cable connectors and implementation loss are unknown.

## 3. Horizon and free-space result

Radio horizon uses the 4/3-earth approximation, 4.12 × (√h_payload + √h_mast) km [typical formula, estimated heights].

| Height | Radio horizon | Label |
|---|---:|---|
| 30 km | 721 km | [estimated] |
| 1,500 m landing site | 167 km | [estimated] |

Free-space path loss: 20 log10(d_km) + 20 log10(f_MHz) + 32.44. Received power: TX + TX gain + RX gain − FSPL − feed loss.

| Ground range | Slant range | FSPL | RX power | Margin vs −136 dBm | Horizon at 30 km |
|---:|---:|---:|---:|---:|---|
| 200 km | 202.2 km | 137.8 dB | −110.8 dBm | 25.2 dB | inside |
| 300 km | 301.5 km | 141.3 dB | −114.3 dBm | 21.7 dB | inside |
| 400 km | 401.1 km | 143.7 dB | −116.7 dBm | 19.3 dB | inside |

All of those figures are [estimated] from the inputs above.

## 4. Verdict

On free-space paper, with the pessimistic 0 dBi whip stand-in, the margin is still positive at 200, 300 and 400 km **while the payload is near 30 km**. That is not a hardware claim. No packet has been sent or received.

After landing at 1,500 m, the radio horizon is about 167 km [estimated]. A 200–400 km landing is then beyond line of sight for LoRa. Recovery at that range depends on Iridium, SPOT, and a chase plan, not on the LoRa link.

Measured RSSI, packet rate, and decode at any range: unknown. Test T6 is the first ground check. It has not been run.

## 5. Still open

- Choose SF, bandwidth, TX power and packet length. Duty cycle and the legal path (Part 15 grant conditions, or Part 97) are not chosen here.
- Measure the whip and the Yagi on the bench and on a hill. Do not transmit until the legal path is recorded.
- Iridium and SPOT delivery from this gondola: unknown.
