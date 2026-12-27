# Bench test sheets

Written 2026-12-27. **None of these tests has been run, and nothing for them has been bought.** The tests are T1 to T10 of [MISSION_PLAN.md](MISSION_PLAN.md) section 8, plus the ones that [REQUIREMENTS_TRACE.md](REQUIREMENTS_TRACE.md) found missing.

**Limits marked "proposed" are not in the mission plan.** They wait for a decision. Everything else comes from the plan. Calculated figures are [estimated].

## Rules for every test

1. Write the limit down before the test starts. Do not change it afterwards.
2. Use the flight program and the flight FPGA file. Note the commit and the file's SHA-256, which `python check.py` prints.
3. Film the result, also when it fails.
4. A failed test is a result. Find the cause, fix it and start that test again from the beginning.
5. After any change to a board, wire or program, repeat one hour of T1. After a new FPGA file, repeat all of T1.
6. Start with an empty memory card, and copy its files before the next test.
7. Record: date, place, who, commit, part numbers, start and end time, result against each limit, and anything odd.

`python ground/bench.py B00000.BIN --heard NAME.bin` compares the card with what the ground station heard. It counts a beacon as lost if it is on the card and was not heard, also at the start and the end. The dashboard does not.

## Stop at once

| When | Do |
|---|---|
| Smoke, a hot smell, a swollen or leaking cell | Move away. Cells go outdoors into a metal container, once it is safe. Never use them again |
| Dizziness, headache or fast breathing near dry ice | Everybody out into fresh air. Do not go back for the equipment |
| The balloon train or a hot wire does something unexpected | Pin in, power off, then look |

**Dry ice:** 1 kg becomes about 0.55 m³ of gas that pushes out the air you breathe and collects low down. Work outdoors or with doors and windows open, never in a cellar or a closed car. Use insulated gloves and eye protection. **Never close the box airtight: it can burst.**

## Order

What costs least and can stop the project comes first. A line needs all the lines named with it.

| Step | Test | Needs |
|---:|---|---|
| 1 | W, weighing and cord | Parts only |
| 2 | B, board faults | Logger board |
| 3 | T8, GPS and clock | GPS and FPGA |
| 4 | T9, cut-downs at room temperature | Cut-downs |
| 5 | T1, 24 hours on the bench | B, T8 |
| 6 | T2, cold, with cut-downs, camera and tracker in the box | T1, T9 |
| 7 | T3, thin air | T1 |
| 8 | T4, drop | T1, W |
| 9 | T5, parachute | W |
| 10 | T7, satellite messages | T1, a paid airtime plan |
| 11 | T6 and A, outdoors with all radios | T1, **an approved radio** |
| 12 | T10, dress rehearsal | All of them |

**Until a radio is approved, nothing sends from an antenna.** T1 to T4 can then run with a cable and attenuators between the radio and the receiver.

---

## W. Weighing and cord (proposed)

- **Need:** a kitchen scale, a luggage scale, a tape measure, three samples of the cord with the knots that will fly.
- **Do:** weigh the closed gondola, then the whole train. Measure its smallest face. Pull each cord sample slowly until it parts, with nobody in line with it.

| Limit | Pass |
|---|---|
| Gondola | Under 6 lb (2,722 g). Expected 2,118 g |
| Whole train | Under 12 lb (5,443 g). Expected 2.67 kg |
| Weight in ounces divided by the smallest face in square inches | At most 3. Expected 0.64 |
| Cord, each of three samples (proposed) | Parts below 50 lb |

The scale must read past 50 lb. If the cord does not part by then, it fails: stop pulling.

## B. Faults to look for on the real logger board (proposed)

Another session reports the first five from a simulator that is still in review. **They are not confirmed on a board.** Run them once with the current program to see whether they are real, and again after the fix.

| # | Do this | Pass |
|---:|---|---|
| 1 | Let the logger switch the sensor wires off and on: unplug all sensors for 70 s, then plug them in | It keeps running, and all readings are back within 2 minutes |
| 2 | Take the power from the pressure sensor alone for 5 s and give it back | No old or wrong pressure is marked as fresh |
| 3 | Hold the sensor data wire to ground through 100 ohm for 2 minutes | The logger notices after 60 s and switches the wires off and on |
| 4 | With the satellite program and no airtime plan: restart the serial adapter alone | The logger sets it up again and talks to the modem |
| 5 | Start with 500 old sets of files on the card | It runs within 30 s (proposed) |
| 6 | Pull the card out for 2 minutes and put it back | Beacons go on, the card flag goes off and comes back |
| 7 | Take the FPGA's data wire off | Ten resets at most, then the FPGA stays on |
| 8 | Time the FPGA from power-on to its first packet | Well under 30 s |
| 9 | Measure the voltage on pins that the 12 V side could reach, before connecting the logger | At most 3.3 V |

## T8. GPS and clock

- **Need:** GPS with a view of the sky, FPGA, logger, 1 hour or more.
- **Do:** check the maker's document for balloon mode and its height limit. Run for an hour. Then take the GPS power for 2 minutes and give it back.

| Limit | Pass |
|---|---|
| Height limit in the maker's document, in balloon mode | Above 18 km. Note the page |
| Clock records in one hour | None dropped |
| After the power loss (proposed) | Balloon mode is confirmed again, and the pulse is back |

## T9. Cut-downs

- **Need:** both units, flight cells, flight cord, a weight equal to the load below it. Keep hands and faces away from the wire.
- **Do:** test each unit with the other one switched off.

| Limit | Pass |
|---|---|
| Plan | 3 cuts out of 3 |
| Each unit (proposed) | 3 out of 3, at least one of them with a slack cord, as after a burst |
| Each unit in T2 (proposed; for the home-made one the plan already asks for it) | 1 full cut at −78 °C, on cells at that temperature |
| Timer, home-made unit (proposed) | Cuts within 5% of the time set |

## T1. 24 hours on the bench

- **Need:** full payload, ground station, and a bench supply so that the flight cells stay fresh.
- **Do:** start the receiver first, then the payload. Leave them for 24 hours. Then run `bench.py`.
- **Watch the bill:** with the satellite program and airtime on, 24 hours sends about 130 paid messages. Leave the modem out and test it in T7.

| Limit | Pass |
|---|---|
| Beacons heard | At least 99%. That is at most 86 lost of 8,640 |
| Damaged beacons accepted | None |
| Restarts | None: `bench.py` shows 1 start |
| Heard, but not on the card (proposed) | None |

## T2. Cold

- **Need:** foam box with dry ice, the closed payload, thermometers rated for −80 °C on the cells, on the FPGA's crystal and in the outer box. A watt-hour meter in the battery wire: the logger measures no current. The meter is not on the parts list and its price is unknown.
- **Do:** cool in steps to −78 °C. Stay there for at least 2 hours. Then go on until the pack is empty, with the heater working.
- **Same box:** both cut-downs (T9), the camera and the backup tracker.
- **Hand warmers and heater:** one run with each, because this test decides which one leads.

| Limit | Pass |
|---|---|
| Time at the coldest point | At least 2 hours, beacons and clock records without a break |
| Restarts | None |
| Coldest cell (proposed) | Never below −30 °C |
| Hottest cell | Never above 60 °C, the maker's limit, also before cooling |
| Energy until empty, cells held at −30 °C (proposed) | At least 22.1 Wh. Below 14.7 Wh it cannot fly |
| Lowest pack voltage while a radio sends (proposed) | At least 5.9 V, on the meter. The logger misses short dips |
| Camera (proposed) | Films for at least 2.6 hours plus the wait before launch |
| Backup tracker (proposed) | Reports its place outdoors afterwards, once upright and once on its side |

Also write down the difference between the logger's own temperature and the crystal's. The clock result needs it.

## T3. Thin air

- **Need:** a vacuum chamber that is made for this, at a makerspace or college. Never use a glass jar that is not rated for vacuum: it can burst inwards.
- **Do:** pump down to about 1 kPa with the payload running. Stay 30 minutes (proposed). Let the air back in slowly.

| Limit | Pass |
|---|---|
| Parts | None failed or damaged |
| Afterwards | GPS and radio still work |
| During it (proposed) | Beacons on the card without a break |
| Voltage converter (proposed) | Below its maker's temperature limit. Thin air cools less |

No chamber: write down that the test was not done. A paper review is not a pass, and the gate needs a written waiver.

## T4. Drop

- **Do:** drop the gondola with dummy weights from 3 m onto hard ground, three times: flat, on an edge, on a corner. That hits at 7.7 m/s. Then drop the real electronics once.

| Limit | Pass |
|---|---|
| Structure and batteries | Intact, nothing has moved |
| Height for the real electronics (proposed) | At least 1.3 m, which hits at 5 m/s |
| Afterwards | One hour of T1 passes, and the cut-down's pin wire is whole |

Check the cells for dents before touching anything else.

## T5. Parachute

- **Need:** the full weight of the train, a legal high place with nobody below, two marks 10 m apart near the ground, a phone on a tripod at 60 frames a second or more. No wind.
- **Do:** drop it three times from high enough that it falls steadily well before the first mark. Time it between the marks in the film.
- **Limit by height of the test place (proposed):**

| Test place | Fall at most, for a landing at 1,500 m on a 6 °C day | The same on a 35 °C day | Expected |
|---:|---:|---:|---:|
| Sea level | 4.65 m/s | 4.42 m/s | 4.41 m/s |
| 500 m | 4.76 m/s | 4.52 m/s | 4.52 m/s |
| 1,000 m | 4.88 m/s | 4.64 m/s | 4.63 m/s |
| 1,500 m | 5.00 m/s | 4.75 m/s | 4.74 m/s |

**On a hot day nothing is left over.** Warm air is thinner. With every bay full, the paper landing speed at 1,500 m is 4.74 m/s in the standard atmosphere (6 °C at that height), and 4.99 m/s at 35 °C. The limit is 5 m/s. Carrying less, or launching on a cool morning, buys margin. Agree before the test which column counts. The table assumes a test in standard air for its height.

Pass: 3 out of 3 at or below the limit, steady, no tangled lines. Each film frame is worth about 1% of the speed, so a result within 2% of the limit does not count as a pass.

## T7. Satellite messages

- **Need:** an airtime plan, a view of the sky, `ground/inbox.py` running.
- **Do:** send for at least one hour, about 12 messages. Switch the radio ground station off for 15 minutes in the middle.

| Limit | Pass |
|---|---|
| Messages | Every one that the modem reports as sent is in the inbox |
| Delay | Half of them within 5 minutes |
| With the radio station off (proposed, in addition to the flight) | Messages keep coming |

## T6. Radio range

- **Needs an approved radio first.**
- **Do:** payload on a high place, ground station 1, 3 and 10 km away with a clear view. Record signal strength and SNR at each. Then add attenuators in the receiver's cable until packets are lost: that measures what was left over.

| Limit | Pass |
|---|---|
| At 10 km | Packets are decoded |
| Left over at 10 km (proposed) | At least 20 dB, which is the step from 10 to 100 km. Expected about 37 dB without the ground's effect |

## A. All radios on, outdoors (proposed)

- **Needs approval for transmitters side by side.**
- **Do:** close the payload as for flight. Everything on for one hour under open sky: GPS, radio, satellite modem, backup tracker, camera.

| Limit | Pass |
|---|---|
| GPS position | In every beacon after the first fix |
| Restarts | None |
| Beacons heard | At least 99% |
| Satellite modem and tracker | Both report |

## T10. Dress rehearsal

- **Do:** the whole launch day with the real crew and `ground/countdown.py`, without releasing a balloon. Then drive to a made-up landing place.

| Limit | Pass |
|---|---|
| Checklist | No open red items |
| Fill and release steps | Three times by the helpers who will do it, with a weight in place of the balloon's pull |
| Contact at home | Reached |
| Every link | Checked |
| Figures on the screen (proposed) | Packets received and longest gap agree with a count by hand |
