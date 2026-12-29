# After the flight

Written 2026-12-27. **Nothing has flown yet, and nobody has tried this sheet.** Test T10 ends with a drive to a made-up landing place. Use it there for the first time.

The rules for people come first. They are in [MISSION_PLAN.md](MISSION_PLAN.md), sections 4.3 and 6.5: nobody chases during the flight, the helpers recover, a contact at home knows the route, and nobody enters private land without permission. No payload is worth an injury or a trespass.

**If somebody was hurt or something was damaged:** help first, then the emergency services, then the Flight Director. Leave everything as it lies, unless it endangers somebody. Then go on with section 4.

## 1. Before anyone drives

1. Leave the receiver, the satellite inbox and the screen running until the payload is found. A payload that has landed may still send, and the backup tracker may wake up late.
2. Write the last position, the estimated landing place with its circle, and the time on paper. All three are on the crew's screen.
3. The Flight Director reports the end of the flight to the FAA office that got the notice (section 6.1 of the plan).

**Before anybody leaves the car:** first-aid kit, lamp, whistle, a charged phone, and a map that works without a network. Tell the contact at home when you leave the car and when you are back. In great heat take a litre of water for each person and each hour on foot, and turn back when half of it is gone. On a hot summer day nobody walks between 10 am and 4 pm. The box can wait until the evening. (The advice for heat is what the National Park Service tells hikers.)

## 2. If nobody hears it any more

1. **Wait.** Listen for ten minutes after the estimated landing, or for twenty if it fell silent right after the burst. Some real flights came down that much later than estimated.
2. **Search at home first.** Read all logs again: every receiver, the satellite inbox, the backup tracker. What counts is the newest position, and above all its height. `ground/predict.py` makes the estimate again from the logs.
3. **The height decides whether it helps to walk.** The table is for one day with four people. Each walks for four hours at 1.75 km/h, 15% of it is lost, and everybody sees the box within a strip 100 m wide. **The width of the strip is a guess until T10 has measured it.** In high growth it is much narrower.

   | Last heard | Half of the real flights landed within | Chance that the day finds it |
   |---|---:|---:|
   | Right after a burst above 31 km | 7.0 km | under 1% |
   | 5 km above the ground | 1.6 km | 13% |
   | 1 km above the ground | 0.7 km | 39% |

4. Then in this order:
   - Drive the public roads with the receiver on. Stop at high points, listen, and look with binoculars. Begin with the line from the last position to the estimate.
   - Ask landowners, and leave them the address that is on the box.
   - Only then walk, side by side, with permission, from the middle outwards. Off maintained roads it takes at least two people (section 4.3 of the plan).
5. Mark on one map what was searched, when, by how many people and how far apart. A place that was searched in vain is less likely from then on, so the next day begins where the chance is best now.
6. Stop at the agreed time. Give up for now when one more day has less than one chance in ten (our own limit). A signal or a call opens the search again, and the label on the box goes on working without us.

*Where this comes from:* the Coast Guard's [Theory of Search](https://navcen.uscg.gov/sites/default/files/pdf/Theory_of_Search.pdf) (1996) and the Land Search and Rescue Addendum of the National Search and Rescue Committee (2011). The chance is half of 1 − e^(−searched area / area of the circle), because half of the flights landed outside the circle. The distances are those of `ground/predict.py`.

## 3. At the payload

Look before you touch. If it hangs in a power line, lies on a road or a railway, or smokes, stay away and call for help. If it hangs in a tree, use the throw line. Nobody climbs, and nobody throws anything near a power line. If the balloon is still on, or any line of the train is still tight, go no further in this table: stay clear of the lines and hold on to nothing. If only the wind is in the parachute, wait until everything lies still. If the balloon is still on, the flight has not ended as planned: the Flight Director reports it at once and decides how the payload is recovered.

| Step | Do |
|---:|---|
| 1 | Film and photograph it from far away and from all sides, before anyone touches it: how it lies, the parachute, the lines, what is left of the balloon, the antennas, the seals, any damage |
| 2 | Write down the time, the place from a phone, the ground and the weather, who is there, how each switch stands, which lights are on, and what still sends |
| 3 | **Still from a few steps away,** look for heat, smoke, a hot smell, hissing, a leak and any damaged cell. If there is any, move away and follow "Stop at once" in [BENCH_TESTS.md](BENCH_TESTS.md) |
| 4 | **Switch off both cut-downs before anybody takes hold of the parachute or a line.** They lie beyond the parachute, and their hot wires can still fire. The home-made one counts once its pin has been out for 10 seconds, and putting the pin back does not stop it. Only its switch does, and it remembers its time: switched on again, it goes on where it was. So take its cells out too. The bought one has no switch: it stops when one of its cells is taken out |
| 5 | Now pull the parachute together and weigh it down, so that no gust drags the box. If the box moves before step 4 is done, nobody holds it: stay clear of the lines and wait until it lies still |
| 6 | Stop the camera's recording, if its button can be reached. A film that was not ended may be lost |
| 7 | Switch off the heater, then the main switch. The logger needs no warning, because it saves every 10 seconds. **From now on nobody switches it on again before its card is copied.** It would add new files to the record |
| 8 | Leave the backup tracker on until the payload is in the car |
| 9 | Pick up all cord and every piece of the balloon |
| 10 | Tell the contact at home that it is found and that everybody is well |

Open the box at a table and on film, not at the landing place. Pictures and notes that show where it was stay private.

## 4. The data first

**Try this before the flight:** slide a spare card to LOCK in the same adapter and reader, and try to save a file on it. Some readers do not obey the slider. If the file is saved, find another reader.

1. Take the logger's memory card out with the power off. Put it into the adapter with the lock slid to LOCK. A computer writes hidden files to every card that it may write to.
2. Make a list of the card's files with the SHA-256 of each **before** anything is copied. Run the first line in the card's folder (macOS and Linux). Then copy the whole card to two devices. The card also holds `SEAL.KEY`, the key of this flight's seals. It is copied and checked like the other files, and it stays private: see point 7. Run the second line in the folder of each copy, and at the end once more in the card's. Every file has to say OK. If one does not, copy again.

   ```
   shasum -a 256 *.BIN SEAL.KEY > ~/card.sha256
   shasum -a 256 -c ~/card.sha256
   ```

3. Put the card into a labelled paper envelope, with a line on who carried it from the box to this table. Nobody uses it again until the report is published.
4. Copy the receive log of every station, the satellite log, the flight record and all films, from every computer, also to both devices.
5. **Score the flight the same day, before anybody argues about it.** Use a copy, never the card. The command is in the README. Give it the key file of this flight (`--key`), or nobody has looked at who sent the beacons. Then put all files that it read into one folder and make one list of them. Send the one number of the second line to the contact at home within the hour. A list that never left our own computer proves little.

   ```
   shasum -a 256 *.* > ~/files.sha256
   shasum -a 256 ~/files.sha256
   ```

6. The marks were fixed before the flight. Nobody changes them now. A mark that turns out to be wrong is changed for the next flight, with the reason.
7. The verdict is published with the data, whatever it is (section 3.4 of the plan). Before that, look through films and photos for faces, number plates, homes and signs. **Leave the key out:** `SEAL.KEY` from the card, the key file of the ground computers, and every picture that shows one. Whoever has it can make beacons that pass for ours of this flight.

## 5. What surprised us

Everybody who was there writes down alone what they saw, before talking about it. Then one table, with a line for each surprise. Good ones count too: a margin that nobody can explain is not a margin.

| No. | What was seen, and at which T+ | Log or film that shows it | Cause | How the cause was proved | Change | Test that fails without the change | Closed by, on |
|---:|---|---|---|---|---|---|---|
| | | | | | | | |

- **A cause counts when we can make it happen again:** on the bench, or in the simulator of the logger (`firmware/supervisor/sim/fly.py --fault NAME`). Until then the line says "not known".
- **If the cause is not obvious,** write at least four possible ones side by side, among them "two things at once" and "something that is not on our list". Go through the logs one by one: does this fit, speak against it, or say nothing? What fits all of them helps nobody. The cause with the least against it leads, and it is still "not known" until it has happened again.
- **The test comes before the change.** It has to fail with the program that flew, and the number on the memory card says which one that was. Then it has to pass with the change.
- A new way to fail gets a line in [FAILURE_MODES.md](FAILURE_MODES.md), and a fault in the simulator if it can be simulated.
- Whoever made the change does not close the line.

## 6. What was expected, and what was measured

Fill in the third column the evening before the launch, and sign it. Afterwards nobody remembers correctly what they expected. Change a calculation where it was off by more than its stated error.

| Figure | Calculated in | Expected | Measured | Difference |
|---|---|---|---|---|
| Climb rate | [FLIGHT_BUDGET.md](FLIGHT_BUDGET.md) | | | |
| Burst height | [FLIGHT_BUDGET.md](FLIGHT_BUDGET.md) | | | |
| Landing speed | [FLIGHT_BUDGET.md](FLIGHT_BUDGET.md) | | | |
| How far it landed from the evening's forecast | [DRIFT_STUDY.md](DRIFT_STUDY.md) | | | |
| How far it landed from the first estimate after the burst | [DRIFT_STUDY.md](DRIFT_STUDY.md) | | | |
| Greatest distance with a packet, and the signal to spare there | [LINK_BUDGET.md](LINK_BUDGET.md) | | | |
| Satellite messages that arrived | [MISSION_PLAN.md](MISSION_PLAN.md), section 3.2 | | | |
| Coldest board, and the battery's voltage at the landing | [POWER_HEATING_BUDGET.md](POWER_HEATING_BUDGET.md) | | | |
| Clock error against temperature | The scorer's chart | | | |

## 7. Before it flies again

| What | Rule |
|---|---|
| Every line of section 5 | Closed, or accepted in writing by the Flight Director |
| Cells of all strings, hand warmers, balloon, cord, weak link, hot wires | New ones. No cell flies twice |
| Parachute | Spread out, every seam and every line looked at. After any repair, T5 again |
| Foam boxes | No crack and no crushed corner, also where the bridle runs over the edges. Weighed and measured again (W) |
| Boards and plugs | Open and dry for a day, because the frost of the flight melts after the landing. Then every plug pulled and looked at |
| Cut-downs | T9 again, with new wire |
| Programs | The number on the card and the hash of the FPGA file are the tested ones. After any change, rule 5 of [BENCH_TESTS.md](BENCH_TESTS.md) |
| Memory card | An empty one. The flown one stays in its envelope |
| Seal key | A new one, made after the last rehearsal. No key flies twice |
| Labels | Still there and readable on the box, the parachute and each cut-down |
| [AS_BUILT.md](AS_BUILT.md) | A new copy for the new flight, with a line in its section 6 for each change since the last one |
| Limits of the countdown | Set from what the flight has shown, before the next flight and never after it |
