# Rockoon FPGA Satellite — Engineering Design + Blueprint Package

**Project:** Balloon-launched (rockoon-concept) miniature FPGA satellite — Phase 1 HAB flight to 30–35 km, Phase 2 partner-led rockoon test
**Companion documents (source of truth — this package uses ONLY their parts, prices, and limits):** MISSION_PLAN.md · PARTS_LIST.md ($2,913.27 priced total, purchases ZERO) · FLIGHT_BUDGET.md · POWER_HEATING_BUDGET.md · RADIO_LINK_BUDGET.md · LINK_BUDGET.md · DRIFT_STUDY.md
**As-of:** Dec 26, 2026 (design v1 — paper design; **zero spend until Gate G0 funding clears**, per MISSION_PLAN §5)
**Status:** DESIGN ONLY — nothing bought, nothing built, no outreach sent under this document.

> **Labelling convention:** every published number is **[measured]**, **[typical]**, or **[estimated]**. If it was not checked, the text says unknown. **[from-parts-list]** and **[target]** may still appear as source notes; they are not a substitute for those three labels. A design target is also marked TARGET or [estimated].
>
> **Regulatory frame (from MISSION_PLAN §6.1, 14 CFR Part 101 Subpart D):** no single payload package > **6 lb (2,722 g)** [typical of the cited rule text; confirm current eCFR before flight]; packages over **4 lb (1,814 g)** trigger the weight-to-size (density) limit; total payload < **12 lb (5,443 g)**. The design gondola is **2,164 g ≈ 4.77 lb [estimated]**, over the 4 lb trigger and under the 6 lb hard limit — see §2. The weight-to-size ratio is unconfirmed.

---

## 1. Gondola mechanical design

### 1.1 Form factor

| Parameter | Value | Label |
|---|---|---|
| External dimensions (W × D × H) | 300 × 300 × 250 mm | [target] |
| Wall material | Foam board, 20 mm thick, taped seams. Proposed: XPS of ASTM C578 Type IV, sold as "25 psi", in 3/4 inch (19 mm). It gives way at about 172 kPa and is hardly heavier than softer boards. At least 15 psi (EPS Type II or XPS Type X), never EPS Type I with its 10 psi (gondola basket lot) | [from-parts-list — Consumables §6, $75 estimate lot] |
| Internal clear volume | 260 × 260 × 210 mm | [estimated — external minus 2 × 20 mm walls] |
| Structure concept | Foam box with a second foam box inside it for cells and electronics (section 1.2), printed mounts (§6) | [estimated — design choice] |
| Suspension | 4-leg bridle to a single top swivel, converging 600 mm above the lid. It runs under the box as a sling (section 1.3) | [estimated — proposed 2026-12-27, before that 150 mm and four mounts] |
| Descent-rate design point | ≤ 5 m/s at landing under the Rocketman 6 ft chute, and only if the burst latex is cut away | [target — MISSION_PLAN §6.5; paper landing 4.2 m/s sea level / 4.5 m/s at 1,500 m with full bays, FLIGHT_BUDGET.md] |

**Why a box, why foam:** foam is simultaneously structure, insulation (§1.4), and crash absorption (test T4 drop). It is also the cheapest printable-adjacent structure in the parts list — the printed parts (§6) are mounts *inside* the foam shell, which is exactly the split the in-kind filament asks were written against.

### 1.2 Layout of both boxes

**Revised 2026-12-27 for the inner box.** On paper only, every place and weight is [estimated]. `python analysis/box_layout.py` prints these tables and checks that nothing overlaps, nothing sticks out, and the box hangs straight. The earlier layout with two printed decks is in this file's history.

Seen from above. North is up.

```
  OUTER BOX, upper half (z 100 to 210)        INNER BOX, upper layer (z 44 to 70)
  +------------260 mm------------+            +-----------180 mm-----------+
  |        [BACKUP TRACKER]      |            |[MODEM]  [ FLIGHT  ]   [GPS]|
  |  +------------------------+  |            |         [ BOARD   ]        |
  |  |  INNER BOX             |  |            |[RADIO]             [LOGGER]|
  |  |  220 x 170 x 110 mm    |  |            |     [SMALL BOARDS, WIRING] |
  |  |  outside, foam 20 mm   |  |            +----------------------------+
  |  +------------------------+  |
  |          [CAMERA]            |            INNER BOX, below (z 0 to 44)
  +------------------------------+            +----------------------------+
                                              |     hand warmer, on edge   |
  OUTER BOX, lower half (z 0 to 100)          |  +--------+ +--------+     |
  +------------------------------+            |  | CELLS  | | CELLS  |     |
  | [K3]                    [K4] |            |  | 1 to 4 | | 5 to 8 |     |
  |   +--------+    +--------+   |            |  +--------+ +--------+     |
  |   | BAY A  |    | BAY B  |   |            |  heater cells on top,      |
  |   +--------+    +--------+   |            |  2 warmers underneath      |
  | [FINDER TAG]                 |            |     hand warmer, on edge   |
  +------------------------------+            +----------------------------+
```

**In the inner box.** Millimetres from its inside south-west floor corner: east, north, up. Inside it is 180 × 130 × 70 mm, the size in the heat model.

| Part | Corner | Size | Weight g |
|---|---|---|---:|
| Hand warmer 1 | 1, 37, 0 | 89 × 55 × 7 | 29.7 |
| Hand warmer 2 | 90, 37, 0 | 89 × 55 × 7 | 29.7 |
| Hand warmer 3 | 1, 0, 0 | 89 × 7 × 55 | 29.7 |
| Hand warmer 4 | 90, 123, 0 | 89 × 7 × 55 | 29.7 |
| Main cells 1 to 4 | 27, 36, 7 | 63 × 57 × 16 | 73.4 |
| Main cells 5 to 8 | 90, 36, 7 | 63 × 57 × 16 | 73.4 |
| Heater cells | 58, 36, 23 | 63 × 57 × 16 | 73.4 |
| Flight board | 55, 56, 44 | 70 × 65 × 15 | 30 |
| Satellite modem | 0, 74, 44 | 45 × 45 × 16 | 40 |
| GPS | 140, 79, 44 | 40 × 40 × 10 | 12 |
| Logger | 149, 44, 44 | 31 × 31 × 10 | 20 |
| Radio | 0, 40, 44 | 30 × 30 × 10 | 15 |
| Small boards and wiring | 35, 8, 44 | 110 × 46 × 20 | 90 |

"Small boards" are the converters, both heater switches, the serial adapter, the probe board, the box sensor and the motion sensor. The two heater pads are thin and lie against the cells.

**In the outer box.** Millimetres from its inside south-west floor corner. The inner box stands at 20, 35, 100, on two foam strips beside the bays, with its lid against the outer lid. The strips are 130 mm long, centred under the inner box, 20 mm wide and 100 mm high, glued to the base. In foam of 25 psi strips of 220 mm would be too hard a cushion: they give way at about 255 times the inner box's weight, and these at about 151 [estimated]. They stand one from 55 to 75 mm north and one from 185 to 205 mm. So the south one stays clear of the antenna connector in the base.

| Part | Corner | Size | Weight g |
|---|---|---|---:|
| Camera | 102, 0, 135 | 57 × 30 × 48 | 100 |
| Backup tracker | 96, 207, 188 | 69 × 52 × 22 | 90 |
| Bay A | 25, 80, 0 | 100 × 100 × 50 | load |
| Bay B | 135, 80, 0 | 100 × 100 × 50 | load |
| Finder tag | 5, 5, 0 | 32 × 32 × 8 | 11 |

Sizes from makers or sellers: [modem](https://docs.groundcontrol.com/iot/rockblock/specification/dimensions), [logger](https://github.com/sparkfun/OpenLog_Artemis) (30.5 mm square in its board file), [backup tracker](https://www.globalstar.com/getmedia/9fc49d30-721a-462c-849b-67ac4e9f7691/spot-trace_sales-sheet.pdf), [camera](https://cliftoncameras.co.uk/uploads/downloads/Product%20Specifications/GoPro/GoPro%20Hero%20Full%20Spec.pdf), and a [holder for four cells](https://www.adafruit.com/products/3859) as an example. No maker's size was found for the iCEBreaker, so its 70 × 65 mm is a guess. The UPduino v3.1 fallback should fit easily: the v3.01 board file is 62 × 22 mm. The other sizes are guesses too.

**Balance.** The bridle's legs meet 600 mm above the lid (section 1.1). That holds only if all four are equally long: a leg that is 5 mm too long can add about 0.7°. The limit is 5°, ruled 2026-12-27. A layout that cannot meet it needs a new ruling.

| Load | Box | Centre of mass off the middle | Hangs crooked by |
|---|---:|---:|---:|
| All empty | 1,258 g | 26 mm | 2.1° |
| Flight 1, 225 g in each bay | 1,708 g | 19 mm | 1.5° |
| Flight 1, 250 g in one bay | 1,508 g | 24 mm | 1.9° |
| Flight 1, 250 g in bay B and both outside panels | 1,708 g | 32 mm | 2.5° |
| All full, 900 g | 2,158 g | 15 mm | 1.2° |

- **The camera's plate (S1) is made of foam, not printed.** It is counted out on its 250 mm arms, 270 mm south of the inside wall, at 55 g: 34 g for 400 × 150 mm of foam at 28 kg/m³, 11 g for two 6 mm wooden rods of 290 mm, and 10 g for printed film and glue [estimated]. The 38 g listed before was too low. The 3D model has 106 cm³ for a plate 1.2 mm thick with arms, which is about 113 g printed solid. That would hang the box up to 3.5° crooked and add 75 g. Foam and thin rods also break more easily if they hit something. The box's total stays the same: the 17 g more are about what the lid's window frames weighed, 16 g, and those are no longer needed. Weigh the plate before the balance check.
- **Put 225 g in each bay on flight 1**, or keep the bay on the side away from K2 the heavier one. No load in the table comes near the limit now that the bridle is longer.
- **The weight split is 1,026 g of parts from the mass table plus 238 g that the table leaves out** ([FLIGHT_BUDGET.md](FLIGHT_BUDGET.md) section 2).

**What holds the parts that sit high (proposed, from a check of the 3D model's shape, all [estimated])**

- **Camera:** a foam post under it, 57 × 20 × 135 mm. **Backup tracker:** a foam post, 69 × 40 × 188 mm. Each part is also strapped, because the post only holds it from below.
- **Rods of the plate S1:** 20 mm of foam alone cannot hold them. Even hanging still, each rod loads the foam to about its limit (0.066 N m against 0.060). So a 40 × 60 mm piece of 1.5 mm plywood is glued to each face of the wall around each rod, four pieces in all. They hold about 2.4 N m for each rod and pass panel K1 with 4 mm to spare. Use a glue that does not dissolve foam, and try it on a scrap first.
- **Four foam feet under the base,** 50 × 50 mm (the south one 64 × 38) and 40 mm high. The flat base alone hardly gives way on hard ground: the bays on it could feel about 920 times their weight for an instant in foam of 25 psi. By calculation the feet bring that to about 100 in a normal landing at 5 m/s, for about 10 g. Test T4 has to show it.
- **Bays:** they stand on the floor now, so the printed rails are gone. Foam offcuts hold each bay at its sides, and one strap goes over it.
- **Weight:** some of these parts are in no weight table yet. [FLIGHT_BUDGET.md](FLIGHT_BUDGET.md) section 2 has the list and what it costs.

**What this changes**

- **The large printed decks and the battery sled are gone**, ruled 2026-12-27. The inner box carries the cells and boards. A small printed plate of about 180 × 116 mm holds the upper layer. That saves about 105 g of printing, and the inner box's foam adds 59 g.
- **Both antennas look up through 40 mm of dry foam.** Foam lets these radio waves through, so no window is cut into the inner box. The modem and GPS are 138 mm apart, against the 100 mm rule in section 4.1.
- **The GPS breaks the 50 mm rule of section 4.1.** The cells lie beneath it, 21 mm away at the nearest point. They do not block the sky. The closed-box check in T8 decides. If it fails, the GPS moves.
- **The bays stay outside the inner box** and may get as cold as −70 °C. They stand side by side, so the rack on the east wall is gone. Each opens through the wall beside it, bay A to the west and bay B to the east, because the sling crosses the base.
- **The logger's memory card is behind two layers of foam.** Opening the box takes longer, so film it that way.
- **The box sensor no longer sits at the vent.** It reads the pressure of the inner box, which needs a small baffled hole of its own.
- The camera stays outside the inner box against its window, and is rated only to −10 °C (section 8 item 16).

### 1.3 Flight train (side view)

```
                 .- - -.
              .-`       `-.
             /  1500 g       \        BALLOON [from-parts-list]
            |   latex balloon  |
             \               /
              `-._       _.-`
                  |  neck |
                  +---+---+
                      |  1.0 m braided cord [estimated] with the WEAK LINK,
                      |               the only piece that parts below 50 lb
                      O               ring
                     / \              one cord through the ring, an end to
         [ CUTDOWN A ] [ CUTDOWN B ]  each unit (proposed, test T9);
                     \ /              one unit must also fire after burst
                      |  2 m line [typical — guide of the bought unit]
                   \  |  /
                    \ | /             PARACHUTE — Rocketman 6 ft HAB
                     \|/              [from-parts-list] apex
                  .-""""""-.
                 /  canopy  \         shroud lines ~1.8 m [estimated —
                /            \        6 ft chute class]
               +----------------+
                      |  1.5 m to the lid [estimated]
                   swivel             above the point where the legs meet: it keeps
                     /|\              line twist out of the train (parts-list basket)
                    / | \
                   /  |  \            4-leg bridle, as a sling under the box
                  /   |   \           (proposed)
                 +------------------------+
                 |        GONDOLA         |  300x300x250 mm
                 |   (§1.2 layout)        |
                 +------------------------+
                      LoRa whip points DOWN from base (§4)
```

Length from the balloon neck to the lid: **≈ 7.2 m** [estimated]: the segments above add up to 6.3 m with 6 ft shroud lines, and the closed parachute adds about 0.9 m. The box and the whip hang below that. Train order is balloon → weak link → cut-downs → parachute → gondola. The cut-downs sit *above* the parachute so a termination, including the cut after burst, drops the balloon or its latex away and the payload descends under the canopy.

**Weak link.** A piece of cord of its own between the balloon's neck and the upper cut-down. It has to part below 50 lb of pull (14 CFR 101.1(a)(4)(iv)) and to hold at least 25 lb (proposed), about twice the strongest pull of a normal flight. Knots and cold change the strength of a cord, so aim for 35 to 40 lb and pull one sample cold. Whatever tears the link, the payload keeps its parachute, because the link sits above the parachute. Below it a late opening could tear the link and drop the box. Above both cut-downs is best, because then they come down on the parachute too.

**How the cut-downs hang (proposed, OPEN until T9).** Both units hang from the parachute on a line of their own. The weak link ends in a smooth ring. One cord runs through the ring, with an end to each unit. At the bought unit it is tied around the body, across the hot wire. At the home-made one it crosses the wire and ends on a post behind it (`CUTDOWN_PART101_STUDY.md` section 3.6). Whichever unit cuts, its end runs out through the ring, and both units stay with the payload. In a plain chain the upper unit would leave with the balloon when the lower one cuts, and after the burst it would fall without a parachute. The [guide of the bought unit](https://loonatec.com/blog/wp-content/uploads/2023/10/HAB_Bounder_User_Guide_rev8.pdf) shows such a ring for two of its units. It asks for more than 2 m of line down to the parachute and names cord of 30 to 80 lb.

- Both units share the ring. It has to be much wider than the bought unit's knot, which runs out through it. That cord gets no other knot, tape or sleeve on the way.
- After the burst only torn latex pulls on the ring, or nothing does. So T9 is also done with a light weight on it. If the end catches even once, this way is rejected.

**Everything from the parachute down to the box holds 350 lb (proposed):** the parachute's lines, the swivel, the bridle with its knots, and its mounts. The hard case is a parachute that was tangled and comes free late. Coming down from thin air the box is faster than the steady speed of the height that it passes, so the worst height is 26 to 27 km. The table is for the full 2.71 kg load. Its ranges run from normal cloth and a box that falls flat to nearly airtight cloth and a box on its smallest side. The maker's cloth is of the second kind. All of it is [estimated], with the method of the [Navy's design manual](https://archive.org/details/DTIC_ADA247666). A second program, written separately, gave the same figures.

<!-- table: python analysis/train_loads.py --write -->

| Case | Pull, lb |
|---|---:|
| Climb: the weight below the link | 6 |
| Before the release: the filled balloon in a gust of 10 mph | 10 |
| Normal burst: the parachute hangs open | at most 11 |
| Tangled parachute opens late, 1,500 m up | 47 to 75 |
| The same, 10 km up | 82 to 132 |
| The same, 20 km up | 184 to 253 |
| The same at the worst height, 26 to 27 km up | 250 to 319 |
| The same after a burst at 36 km, 28 to 29 km up | 275 to 348 |

<!-- end of table -->

- **What to buy for: about 690 lb (proposed).** The Navy's [manual](https://archive.org/details/DTIC_ADA247666) (section 6.4.2) asks for a safety factor of 1.5 without people on board, 1.05 because the lines run at an angle, and a loss of a fifth in joints that nobody has tested: 350 × 1.5 × 1.05 ÷ 0.8. Our 350 lb hold the overshoot already, so a part rated between the two is not wrong, only without margin. Stronger cord and swivels cost little now. If the parachute's lines do not reach it, write that down as an accepted risk. The weak link stays below 50 lb.
- **The swivel holds everything.** NASA lost a [balloon payload](https://ntrs.nasa.gov/citations/20190002349) when the pin in its turning joint broke. The pin was too weak by design, and steel that turns brittle in the cold made it worse. So W pulls a cold swivel.
- **The 350 lb have no margin.** The drag of a tumbling box is a guess. With a coefficient of 0.8 instead of 1.05 a box that falls flat reaches 351 lb after the planned burst.
- **Two legs can carry everything.** Four legs of slightly different length do not share a pull evenly. If they met 150 mm above the lid, one of two opposite legs would carry 0.87 of the pull, or 303 lb. At 600 mm it is 0.53, or 186 lb, and the box hangs straighter. So section 1.1 has 600 mm. The legs are taken to pull at the corners of the lid.
- **The sling (proposed).** A mount in 20 mm foam may well fail at 186 lb. So two cords run under the box, and the foam is pressed and not torn. Each goes from the meeting point to a corner of the lid, down that edge, across the base to the opposite corner, and up again. That is about 2.2 m of cord each, without the knots.
  - **Nothing may slide.** Tie the cords together where they cross under the base, and hold them at all eight corners. If they can slide, the box can tip.
  - **The cord cuts into bare foam.** At 186 lb it presses on each lower corner with about 1,170 N. Foam that gives way near 100 kPa [typical of light foam, ours is not known] would need about 120 cm² there. So every corner gets a stiff angle that spreads the load. Its size waits for the foam and the pull test. Angles with 45 mm sides, as first drawn in the 3D model, would hold only about 16 lb in each leg. In foam of 25 psi about 68 cm² at each corner are enough, and four angles of 1.5 mm plywood weigh about 27 g. In foam of 15 psi it is about 113 cm² and 44 g. So thin a sheet may bend instead of spreading the load, and the pull test in T4 has to show it [estimated].
  - **Keep the base antenna, its plate and the port away from both diagonals.** On the walls the cords run along the edges, clear of the camera's window and the panels.
- **Inside the box** 350 lb are about 60 times the weight of each part for a moment. Cells, camera and bays must stay in place.
- **The maker gives no strength for the parachute's lines.** Ask before buying.
- One [wind tunnel study](https://doi.org/10.5028/jatm.v10.752) of a 2 ft parachute measured 1 to 20% more pull than the manual's method gives, with the greatest difference at low speed.
- No cord, swivel or mount is chosen, and nothing has been pulled.

### 1.4 Insulation and −80 °C thermal design

Design cold case: payload exterior −80 °C [estimated design case]. Two SondeHub flights already cited in section 8 item 11 measured −77 and −76 °C [measured by others]. Standard-atmosphere temperature near 30 km is about −46 °C [typical]. The heating paper study is `POWER_HEATING_BUDGET.md`. That study does not close. Design rules:

1. **The foam shell is the insulation.** 20 mm EPS/XPS walls [estimated thermal basis: this class of foam-box HAB gondola routinely holds internal temps 30–40 °C above ambient with modest internal heating — to be *proven*, not assumed, by test T2].
2. **Batteries are the cold-critical item, so they get the heat.** The flight heat case is electric: two resistive pads on the heater's own four-cell string, each with its own switch and a thermostat in series, an insulated inner foam core, and cell discharge heat [estimated; `POWER_HEATING_BUDGET.md` section 11]. HotHands chemical warmers are **not credited at float**: they are air-activated and at 30 km there is only about 1% of the sea-level oxygen. Their honest role is ground handling and the cold part of the climb while air remains, kept apart from the boards (they give off water). Energizer L91 cells are rated −40 °C to 60 °C [typical, L91 datasheet]. Test T2 at −78 °C must prove the pads-only case holds the coldest cell at or above the −30 °C design floor for at least 2 hours.
3. **Electronics self-heat serves only the deck that generates it.** iCEBreaker + regulators + OpenLog dissipate ≈ 0.5 W average (§3) inside a sealed foam box — a real contribution to the avionics deck's own temperature. It does **not** protect the batteries: the battery deck sits *below* the avionics deck, heat rises away from it, and at ~1 kPa stratospheric pressure there is almost no air to convect with anyway. That is why the electric pads and inner box (rule 2), not waste heat, carry the battery thermal load, and why each deck is treated as thermally near-independent (foam pads are insulators, so conduction between decks is minimal). Test T2 therefore measures both decks separately.
4. **GoPro is inside the core.** Its internal battery is the most cold-fragile cell on board (consumer Li-ion); inside the insulated box, lens through the window, is its only survivable position. A warmer pocket is reserved beside the camera mount [estimated].
5. **No component is mounted on an external wall** except antennas and the camera lens — everything else lives in the core.
6. **Pass criterion (already set):** T2 cold test runs at −78 °C [estimated, dry ice], the design cold case. Continuous telemetry and timestamp logging, battery voltage in spec, zero resets. The passing cold run for the thermal floor is the pads-only case: hand warmers absent or present but not credited, coldest cell never below −30 °C for at least 2 hours. This blueprint is not trusted until T2 is measured. Interior temperature in flight is unknown until then.

### 1.5 Venting

- One **6 mm vent hole** [estimated] in the east wall, 165 mm above the inside floor and 225 mm from the south wall, baffled with an internal foam labyrinth: the box must equalise pressure on ascent (trapped sea-level air at 1 kPa ambient will otherwise stress seams and pop tape) — but a straight hole is a cold-air jet, hence the labyrinth.
- The BME280 may sample box or vent air for pressure only down to 300 hPa, about 9 km. It cannot measure pressure at balloon altitude. Flight altitude comes from GPS and is labelled GPS altitude.
- That place is clear of the K2 panel, which covers the east wall from 54 to 156 mm above the inside floor.
- No other penetrations except: the two bay flaps, the GoPro window (camera body seals it), and the base antenna bulkhead (sealed with tape after torque check).

---

## 2. Mass budget

All masses **[estimated]** unless marked — hobby-component masses vary by breakout revision and cable dress; every item gets weighed at build (W2, MISSION_PLAN §9) and this table is re-issued with **[measured]** values before Gate G1. Prices are **[from-parts-list]** and shown only to prove no new parts have crept in.

### 2.1 Core payload (ours)

| # | Item | Mass (g) | Basis / note |
|---|---|---:|---|
| 1 | Foam shell + lid + tape (300×300×250 mm, 20 mm walls) | 220 | [estimated — EPS shell of this size class] |
| 2 | Printed decks + mounts + bay rack (§6 print list) | 85 | [estimated — §6 filament tally ≈ 280 g printed total incl. ground-station parts; flight share only counted here] |
| 3 | iCEBreaker FPGA (iCE40UP5K) | 30 | [estimated — dev-board class with headers] |
| 4 | OpenLog Artemis (supervisor/logger) + 128 GB microSD | 20 | [estimated] |
| 5 | GPS MAX-M10S breakout | 12 | [estimated] |
| 6 | BME280 breakout | 5 | [estimated] |
| 7 | ICM-20948 IMU breakout | 12 | [estimated] |
| 8 | LoRa module + SMA bulkhead + down-whip | 27 | [estimated] |
| 9 | RockBLOCK 9603 Iridium modem | 40 | [estimated — compact SBD modem class] |
| 10 | GoPro HERO + window frame + mount | 100 | [estimated — camera ≈ 86 g class + printed frame] |
| 11 | SPOT Trace (independent recovery tracker) | 90 | [estimated — tracker + its own cells] |
| 12 | Apple AirTag (last-100-m recovery aid) | 11 | [estimated — published AirTag mass class] |
| 13 | Batteries: 8× AA L91 in sled (8 in series, §3) + holder | 135 | [estimated — L91 ≈ 15 g/cell × 8 = 120 g + 15 g sled] |
| 14 | Regulators, fuse/watchdog board, wiring, connectors | 60 | [estimated — §3 wiring list] |
| 15 | HotHands warmers ×2 pairs (flight set) | 119 | [measured by others] 29.7 g each in the student report in section 8 item 8; four warmers |
| 16 | Rigging on gondola: bridle legs, swivel, carabiners | 60 | [estimated — parts-list basket items] |
| | **Core subtotal** | **1,026** | uncorrected rows still [estimated]; warmers 119 g [measured by others]. Design gondola adds the remaining flight-budget corrections; see §2.3 |

### 2.2 Payload bays (the 900 g)

**Flight 1 carries at most 450 g in all bays together** (interim, until T5; MISSION_PLAN section 4.1). The 900 g below is the full design.

Placement follows the internal slot spec (2 × 250 g + 4 × 100 g = **900 g**):

| Slot | Type / spec | Mass cap | Placement (fixed) |
|---|---|---:|---|
| EXP-A | Experiment — 100 × 100 × 50 mm bay, 5 V ≤ 500 mA + UART/I2C feed | 250 g | Outer box, under the inner box, west side (§1.2) |
| EXP-B | Experiment — identical bay | 250 g | Outer box, under the inner box, east side (§1.2) |
| K1 | Keepsake — exterior flat panel ≤ 4 × 6 in | 100 g | **South exterior face**, below the GoPro window, centre 72 mm above the inside floor and long side level. The arms of the boom plate pass beside it. The flight camera cannot see this face (§5) |
| K2 | Keepsake — exterior flat panel ≤ 4 × 6 in | 100 g | **East exterior face** (launch/recovery camera face) |
| K3 | Keepsake — internal keepsake ≤ 100 g | 100 g | Foam pocket on the floor, north-west corner (§1.2) |
| K4 | Keepsake — internal keepsake ≤ 100 g | 100 g | Foam pocket on the floor, north-east corner (§1.2) |
| | **Slots subtotal (at cap)** | **900 g** | |

### 2.3 Roll-up vs Part 101

| Package / total | Mass | Limit | Verdict |
|---|---:|---|---|
| **Gondola package, this table** (core 1,026 g + slots 900 g) | **1,926 g ≈ 4.25 lb** [estimated] | ≤ 6 lb (2,722 g) hard limit | Under 6 lb, over 4 lb |
| **Gondola package, design** (adds printed parts, the electronics bag, the inner box and the heater's string) | **2,164 g ≈ 4.77 lb** [estimated] | ≤ 6 lb | Under 6 lb, over 4 lb. See FLIGHT_BUDGET.md section 2 |
| Gondola vs 4 lb density trigger | 2,164 g vs 1,814 g trigger | Packages **over** 4 lb face the weight-to-size ratio test | Over the trigger. Ratio 0.66 against a limit of 3 is [estimated] and unconfirmed |
| Parachute + two cut-downs + train rigging | 265 g [estimated: 6 ft chute 170 g typical + two cut-downs 70 g estimated + cord/swivels 25 g] | ≤ 6 lb per package | Masses unweighed. Cut-down mass of a chosen part is unknown |
| **Total flight-train payload** | **≈ 2,429 g ≈ 5.36 lb** [estimated] | < 12 lb (5,443 g) total | Unweighed |

> **Density-trigger note:** the design gondola is over 4 lb, so the weight-to-size check applies. The paper ratio uses 76.3 oz and a 300 × 250 mm face and comes to 0.66 against a limit of 3 [estimated]. That is not a closed pass. The rule citation, the smallest face, the boom plate, and the 50 lb cord still need confirmation. Empty or partly filled bays can put the gondola under 4 lb; those masses are also unweighed.

**Mass verdict: design train ≈ 2.43 kg against a 5.44 kg regulatory ceiling. The gondola is over the 4 lb density trigger and under the 6 lb package limit. The binding flight constraints are lift, landing with latex cut away, and neck lift, all still unweighed. See FLIGHT_BUDGET.md.**

---

## 3. Electrical blueprint

### 3.1 Power tree

```
  BATTERY SLED — 8x Energizer L91 AA, 8 in series   [from-parts-list cells]
  12.0 V nominal (8x 1.5 V series), up to about 15 V fresh. Decided 2026-12-27
  about 3.5 Ah per cell at 21 °C [typical, L91GL1222]; 8 cells give 42.0 Wh nameplate [typical]. Cold delivered capacity unknown
        |
        +-- [FUSE 2 A] -- [REVERSE-POLARITY DIODE] -- MAIN SWITCH (pre-arm, taped)
        |
        +================ 12 V BUS (board in the inner box) =================
        |                          |                            |
   [BUCK 5.0 V / 1.5 A]      [BUCK 3.3 V / 1 A]          [DIRECT 12 V tap]
        |                          |                            |
   RockBLOCK 9603            iCEBreaker FPGA              Nothing. The heater has
   (TX bursts to ~450 mA     OpenLog Artemis              four cells of its own,
    [estimated])             GPS MAX-M10S                 with no wire to this bus
                             BME280 / ICM-20948           (below)
                             LoRa module
                             Experiment Bay A/B 5 V feed
                             comes off the 5 V rail via
                             its own 600 mA polyfuse per bay
```

**Heater string (ruled 2026-12-27):** 4x L91 in series, about 5 to 6 V → a fuse of its own right at the pack (proposed, sized when the pads are measured) → thermal cut-off (no part found yet, OPEN) → two pads side by side, each with its own switch, about 8 W together, set to −30 °C. No wire to the main bus, so a heater that sticks on cannot empty it. The listed pad would draw about 16 W on 12 V and pass 110 °C: it must never go on the main bus. See POWER_HEATING_BUDGET.md section 11.

**In the inner box (ruled 2026-12-27):** the converters, both heater switches, the serial adapter, the BME280 and the ICM-20948, with the batteries and flight electronics. They are rated to −40 °C at best and the deck may reach −70 °C. Section 1.2 has the layout and the balance.

**Independent power islands (deliberate — no wire to the main bus):** SPOT Trace (own cells — recovery if the bus dies), AirTag (own coin cell), GoPro HERO (own internal battery — charged pre-flight, §1.4 rule 4). Three systems must each be capable of "phoning home" or being found with the other two dead.

### 3.2 Load table — voltages, currents, energy

Currents **[estimated]** from component class/datasheet-typical behaviour unless marked; flight duration design point **6 h** [target — ≈ 1 h ground ops + ≈ 1.7 h ascent at ~5 m/s to 30 km + ≈ 0.81 h descent to a site at 1,500 m (0.91 h to sea level) + ≥ 2 h recovery beaconing].

| Load | Rail | Avg current | Peak current | Avg power | Duty / note |
|---|---|---:|---:|---:|---|
| iCEBreaker (iCE40UP5K timestamp core) | 3.3 V | 60 mA | 90 mA | 0.20 W | Continuous — the experiment never sleeps |
| OpenLog Artemis supervisor/logger | 3.3 V | 30 mA | 60 mA (SD write) | 0.10 W | Continuous logging |
| GPS MAX-M10S | 3.3 V | 12 mA (tracking at 3.0 V) | 25 mA (acquisition) | 0.03 W | < 25 mW tracking [from-parts-list published spec]. Tracking is Table 15, page 13, default set, 9.5 mA at VCC plus 2.3 mA at V_IO. The sheet gives no tracking current at 3.3 V. The power LED is not in the 12 mA. |
| BME280 | 3.3 V | 1 mA | 2 mA | < 0.01 W | Sampled 1 Hz |
| ICM-20948 IMU | 3.3 V | 3 mA | 5 mA | 0.01 W | Sampled 10 Hz, logged decimated |
| LoRa module (915 MHz) | 5.0 V | 13 mA avg (5.3% of the peak) | 250 mA | 0.07 W avg | The plan is a Wio-SX1262-1W behind a bridge, not bought and not cleared ([LINK_BUDGET.md](LINK_BUDGET.md)). Current paper setting: SF12, 500 kHz, 17 dBm. 400 km is not proven. TX burst 0.54 s per 10 s beacon [estimated LINK_BUDGET.md time on air]. The peak is read off a graph in the maker's data sheet, 0.23 to 0.25 A at 16.5 to 17.4 dBm; ours has not been measured. Packet cadence target remains MISSION_PLAN §3.1 |
| RockBLOCK 9603 (Iridium SBD) | 5.0 V | 30 mA avg | ~450 mA (TX burst) | 0.15 W avg | One SBD message / 5 min cruise, / 2 min above 25 km [target — sized to the §3.2 criterion of ≥ 10 messages] |
| Experiment bays A+B (customer, worst case both at cap) | 5.0 V | — | 500 mA each (contract cap) | ≤ 2.5 W each at cap | **Not budgeted as continuous load** — see §3.3 rule |
| **Core total (no customer load)** | — | — | **≈ 0.88 A bus peak** (Iridium TX + LoRa TX coincident) | **≈ 0.57 W avg** | |

### 3.3 Energy budget verdict

| Quantity | Value | Label |
|---|---:|---|
| Nameplate energy (8× L91 in series) | 42.0 Wh | [typical] 8 × 3.5 Ah × 1.5 V at 21 °C |
| Usable after a 55% derate | 23.1 Wh | [estimated] POWER_HEATING_BUDGET.md |
| Core mission energy (0.57 W × 6 h) | 3.42 Wh | [estimated] |
| Customer-bay allowance | ≤ 3 Wh reserved | [estimated] |
| Cold delivered capacity of this pack | unknown | not measured |
| **Margin** | Room-temperature nameplate is several times the core energy. Cold capacity is unknown. The 5 V rail is still open | **not a pass** |

**Experiment-bay power rule:** each bay is specified "5 V, ≤ 500 mA." Two bays at cap *continuously* would draw 5 W and eat the reserve — so the integration check includes a **duty/energy agreement**: each bay gets a 1.5 Wh flight energy budget, enforced by its polyfuse + the supervisor's per-bay energy counter, with graceful cutoff logged, never silent. This is the honest version of the 500 mA headline: 500 mA *peak*, 1.5 Wh *total*.

**Peak-current check:** worst-case coincident peak ≈ 0.88 A at the bus [estimated] against a 2 A fuse. Cold pulse capability of this sled is unknown until a cold load test. The Iridium burst is the design driver. The 5 V buck remains open; see section 8 item 9.

### 3.4 Wiring list (flight harness)

| Run | From → To | Wire / connector | Notes |
|---|---|---|---|
| W1 | Main cells → distro board | 20 AWG silicone, Molex Micro-Fit 3.0, 2 positions (candidate, OPEN) | Main feed; switch + fuse in-line (§3.1) |
| W2 | Distro → iCEBreaker | JST-GH 4-pin (3V3, GND, PPS-in, UART-TX) | PPS run kept < 100 mm, twisted with GND — the timestamp experiment's critical net |
| W3 | GPS → iCEBreaker + OpenLog | Qwiic (I2C) + separate PPS wire to FPGA | PPS does **not** ride I2C; it is its own wire to a dedicated FPGA pin |
| W4 | iCEBreaker → OpenLog | UART, JST-GH 3-pin, from PMOD1A pin 2 | Packet stream mirrored to SD — onboard log = audit trail (MISSION_PLAN §4.1) |
| W5 | OpenLog → LoRa module | Qwiic to an I2C-to-SPI bridge, then 4 SPI and 3 control wires to the module. **Ruled 2026-12-28, not tried** | The supervisor makes the beacons. The logger board has no SPI header, and its one free pin can only send. The bridge is one more part that can hold the Qwiic wires down, so it takes its power from the Qwiic plug alone: the logger frees the wires by switching that plug off. See [RADIO_CONNECTION.md](RADIO_CONNECTION.md) |
| W6 | Distro 5 V → RockBLOCK | 22 AWG, Micro-Fit 3.0 (candidate, OPEN) + local 470 µF low-ESR cap at the modem | The cap eats the TX burst so the buck never sees it raw |
| W7 | Distro 5 V → Bay A / Bay B | 2× 22 AWG, Micro-Fit 3.0 (candidate, OPEN) + UART/I2C stub per bay, each via 600 mA polyfuse | Customer interface — keyed, labelled, photographed at integration |
| W8 | BME280 + ICM-20948 → OpenLog | Qwiic daisy-chain | One bus, two addresses, no harness bulk |
| W9 | LoRa module → base SMA bulkhead | RG316 pigtail, 200 mm [estimated] | Only RF coax in the box; routed away from W2/W3 |
| W10 | Distro → service flap | USB-C breakout (OpenLog) + FPGA USB | Ground programming/debug access without opening the box |
| W11 | Heater cells → switches → pads | 20 AWG silicone, Micro-Fit 3.0 (candidate, OPEN), keyed differently from W1 | The heater's own string, with its own switch. Shares no plus wire with W1. The cut-off works a second switch for each pad ([POWER_HEATING_BUDGET.md](POWER_HEATING_BUDGET.md) section 11) |
| W12 | Outside probe → its board in the inner box | Type K wire, through both walls | Seal both holes against draught. Never lengthen it with copper wire |

**Connector doctrine:** everything keyed, everything locking (Micro-Fit 3.0 for power, JST-GH for signals), **no Dupont/breadboard jumpers fly** — vibration + cold + a 30 km fall is not a breadboard environment. All connectors get a tape witness mark after final mate; the dress rehearsal (T10) includes a pull-check.

**No JST-XH any more (2026-12-27).** Its maker allows 22 AWG wire at most and rates it to −25 °C, and the inner box may reach −30 °C. JST-GH stands −40 °C but carries only 1 A on 26 AWG, so it is for signals. `PART_LIMITS.md` has the sources. Micro-Fit is a candidate, not bought. Give each power run its own number of positions, so that no plug fits into the wrong place, and try that on samples.

### 3.5 Watchdog / reset design

Three layers, because a hung payload at 25 km cannot be power-cycled by hand:

1. **Supervisor watchdog (OpenLog Artemis):** expects a heartbeat UART frame from the FPGA every 10 s [target]; three missed heartbeats → supervisor switches the FPGA's own 5 V converter off for half a second through its enable pin, and logs the event. There is no separate load switch ([PARTS_LIST.md](PARTS_LIST.md), power path). That pin may carry battery voltage, so it is measured before it is connected. A payload that resets itself and keeps beaconing beats a payload that hangs perfectly.
2. **Independent beacon fallback:** if the supervisor itself hangs, the RockBLOCK's own scheduled check-in behaviour (configured pre-flight) still originates from the modem's rail, and SPOT Trace — fully independent (§3.1) — never stops. Recovery never depends on the experiment computer being alive.
3. **Brown-out discipline:** each rail has its own supervisor/reset monitor; a sagging 5 V rail during Iridium TX resets the *modem only*, never the FPGA/logger — the log must survive to record the fault (MISSION_PLAN R4 mitigation).

### 3.6 Ground twin — Nexys A7 interface (identical-logic guarantee)

From MISSION_PLAN §2.1/O6: the Nexys A7-100T **never flies**; it is the ground twin running the identical logic.

| Interface point | Flight (iCEBreaker) | Ground twin (Nexys A7) | Identity rule |
|---|---|---|---|
| Timestamp core RTL | Ported subset, same RTL source | Full build, same RTL source | One repo, one commit hash per flight; the flight bitstream is a *subset build* of the ground bitstream — same packet format, same counter width, same PPS discipline |
| PPS source | GPS MAX-M10S PPS (W3) | Same-model GPS on the ground station, or a GPSDO — either way a real PPS, never a simulated one | Drift comparison (O3) is only meaningful if both counters discipline against true PPS |
| Packet stream | LoRa downlink + onboard SD log | Twin emits the identical packet stream from the same sensor script on the bench during flight | Ground dashboard displays sky vs twin side-by-side; divergence = environment, attributable, publishable (MISSION_PLAN §11 proof shot) |
| Programming | USB (W10), pre-flight only | USB/JTAG, any time | Flight unit is sealed after T10; any post-seal bitstream change voids G1 and restarts T1 |

---

## 4. Antenna / RF layout

### 4.1 Flight side

| Antenna | Placement | Orientation / rule | Why |
|---|---|---|---|
| **GPS patch** (MAX-M10S) | Top layer of the inner box, through both lids | Faces **zenith**, unobstructed hemisphere; ≥ 50 mm from any battery/metal mass | GPS needs the sky; the lid foam is RF-transparent, so no window is cut |
| **Iridium patch** (RockBLOCK integrated) | Top layer of the inner box, through both lids | Faces **zenith**, **≥ 100 mm from GPS patch** [target separation] | Iridium satellites are overhead; two patches too close detune each other and couple TX noise into the GPS front end |
| **LoRa 915 MHz whip** | Base bulkhead (W9) | Points **down** (earth-facing), vertical when the gondola hangs plumb; ≥ 150 mm from GPS patch, on the opposite face of the box from both sky patches | The ground station is *below* the payload for the whole flight — the antenna points at the customer. Down-whip also keeps 915 MHz TX energy out of the GPS L-band front end |
| SPOT Trace antenna | Outer box, against the lid (§1.2) | Faces up, per its own design | Fully independent system — flown as-is, unmodified (its certification is part of its reliability) |

**Swing/rotation note [estimated basis — MISSION_PLAN R4]:** a balloon gondola rotates and pendulums; no antenna placement survives every attitude. The design answer is diversity, already in the parts list: LoRa points down (best in the nominal hang), Iridium points up (satellites everywhere, store-and-forward tolerant), SPOT is a third network entirely. A null in one link at one attitude is a data point, not a mission failure — and the onboard log (W4) holds everything for post-flight reconciliation.

### 4.2 Ground station site layout (ASCII)

```
                        N (launch field, desert site per MISSION_PLAN S6.4)
   LAUNCH POINT
        o  <- balloon release, crew, Flight Director
        |   30 m clear radius [target]
        |
   -----+-------------------------------------------------  access track
        |
   [CHASE VEHICLE]        [GROUND STATION TABLE]
    Starlink on tripod     +-- Laptop: live dashboard (only /video is filmed, S11)
    10-15 m from table     +-- LoRa ground: Adafruit Bonnet + Pi
    (clear sky view,       +-- RTL-SDR Blog V4 + laptop SDR display
     own power)            +-- Sponsor backdrop banner (S5) behind table
        |                  |
        |             [915 MHz YAGI on 3 m mast]  [SDR whip on 2 m pole]
        |              9 dBi, hand/rotor-tracked   APRS/spectrum watch
        |              toward predicted track      (receive only)
        |
   Starlink backhaul: table <-wifi/ethernet-> Starlink -> internet
   = live dashboard + stream uplink from a site with no cell service
```

| Element | Spec / position | Label |
|---|---|---|
| LoRa ground receiver | Adafruit LoRa Bonnet (RFM95W 915 MHz) on Raspberry Pi, at the table | [from-parts-list] |
| Laptop with `ground/dashboard.py` | Two pages. The crew's page shows the map, where to point the antenna and where the payload should land: keep it out of every picture. The page `/video` is the one to film (MISSION_PLAN §11). It never gets a position, but it shows distance and direction from the station, so nobody says where the station is until the payload is back | [written, has only seen made-up flights] |
| 915 MHz Yagi | 9 dBi, 16 ft RG58 feed, on a 3 m mast [estimated height]; a crew member tracks the predicted bearing — at 30 km altitude the geometry is forgiving, elevation matters more than azimuth precision | [from-parts-list antenna; mast estimated] |
| RTL-SDR Blog V4 | Table, whip on a 2 m pole, ≥ 2 m from the Yagi mast (keep the SDR's noise floor clean; it is receive-only in this plan — MISSION_PLAN §4.2) | [from-parts-list] |
| Starlink terminal | On its own tripod/ground mount 10–15 m from the table [estimated], clear sky, **ground only** — backhaul for the dashboard/stream (MISSION_PLAN §4.2 states the full why: too big, too power-hungry, not rated to fly) | [from-parts-list — $0, already owned] |
| Separation rules (ground) | Yagi mast ≥ 5 m from Starlink (avoid the dish's tracking motors/RF in the SDR picture); table electronics ≥ 2 m from vehicle ignition noise; all receive antennas as high and as far from generators/vehicles as the site allows | [target] |

---

## 5. External surfaces — visibility inventory

Gondola external faces: 300 × 250 mm per side = **750 cm² per face** [estimated from §1.1]. Flight camera = the south-face GoPro (§1.2). This section is the engineering inventory of usable external surfaces and which cameras actually see them; artwork allocation is managed outside this document.

| Surface | Dimensions / area | Seen by |
|---|---|---|
| **S1 — Boom plate** (foam plate with printed film on two 250 mm wooden rods below the GoPro window, angled into the lens's lower frame) | 400 × 150 mm = 600 cm² total plate | **Outward GoPro at altitude** — in frame for as long as the camera films, which is only part of the flight (`PART_LIMITS.md`, point 5); divided into cells (200 × 75 mm and 200 × 150 mm) |
| **S2 — South face** (GoPro face) | 750 cm² | Ground launch/recovery cameras; chase-cam; the K1 Keepsake panel lives here |
| **S3 — East face** | 750 cm² | Launch/recovery cameras; K2 Keepsake panel here |
| **S4 — North + West faces** | 750 cm² each | Recovery photos, build-episode B-roll, 360° walk-around |
| **S5 — Ground-station backdrop banner** | 2,000 × 1,000 mm [target] | Every ground-station shot, the livestream, the dashboard proof shots — the most *screen-time* of any surface |
| **S6 — Ground-station case / table cards** | Case lid ≈ 400 × 300 mm [estimated] | Dashboard close-ups in every episode |
| **S7 — Recovery banner** (photo backdrop at first-touch/recovery) | 1,500 × 1,000 mm [target] | The recovery photo set |

**How S1 sits, from the 3D model [estimated]:** both rods go through the south wall 73 mm above the inside floor, 100 mm either side of the middle. The plate leans back 19° with its top edge away from the box, its front 250 mm from the wall. Seen from the lens it then lies 4° to 34° below the horizon and reaches 41° to one side and 37° to the other.

**Whether the camera sees all of it is open.** GoPro gives only one angle for this camera, [165° in 16:9](https://community.gopro.com/s/article/HERO-2024-Capture-Modes?language=en_US), and does not say how much of it is up and down. So before the rods are glued, film the plate in place with the real camera, in the mode for the flight and with its image stabilisation set as in flight. All four corners have to be in the picture. If they are not, change the angle or the height of the rods. No logo is sold for this plate with a promise that it is in the picture until this check is passed.

**Visibility rule baked into the geometry:** artwork on a vertical gondola face is **not** reliably in an outward-facing camera's frame — that is exactly why surface S1 (the boom plate) exists. No placement is promised that the camera cannot see. If the GoPro fails in flight, placements are re-allocated to equivalent visible surfaces, logged the day it is decided — the geometry makes that a contingency, not the plan.

---

## 6. CAD / build notes

### 6.1 What gets modelled in CAD (Fusion 360 or FreeCAD — either, STEP export is the deliverable)

| Model | Purpose | Key dims driven by |
|---|---|---|
| Gondola shell (parametric) | Cut template + assembly reference; wall/vent/window features located | §1.1, §1.5 |
| Board plate for the inner box | Standoff pattern for iCEBreaker / OpenLog / GPS / RockBLOCK / LoRa, held above the cells | §1.2 coordinates |
| Cell holders | Bought, three for four cells each. Straps for T4 drop survival | §3.1 |
| Experiment bay cassette ×2 | 100 × 100 × 50 mm cassette, service-stub cutouts | Internal slot spec |
| GoPro window frame + boom plate (S1) | Window seal/retention; foam plate, its film printed with the cell grid (§5) | §1.2, §5 |
| Antenna bulkhead plate (base) | SMA pass-through + whip strain relief | §4.1 |
| Ground-station mast clamp + Yagi handle | Mast mount for the 9 dBi Yagi + tracking handle | §4.2 |
| Cutdown housing | Mechanical cutdown enclosure (partner-reviewed at T9) | §1.3 |

### 6.2 Printable parts list (the filament asks, itemised)

Filament: **ASA or PETG** — ASA preferred for UV/cold on external parts (window frame), PETG acceptable for internal decks. **No PLA flies** (brittle at −60 °C) [estimated — standard polymer cold behaviour; T2/T4 verify the printed set].

| Part | Qty | Filament est. | Print time est. |
|---|---:|---:|---:|
| Board plate for the inner box | 1 | 15 g | 1.0 h |
| Experiment cassettes | 2 | 30 g ea | 2.0 h ea |
| GoPro window frame | 1 | 12 g | 1.0 h |
| Base bulkhead plate | 1 | 10 g | 0.75 h |
| Mast clamp + Yagi handle (ground) | 1 set | 30 g | 2.0 h |
| **Total** | | **≈ 127 g, of which 97 g flies** | **≈ 9 h** |
| Spares/reprints allowance (×1.5 on small parts) | | ≈ 80 g | ≈ 6 h |

[All filament/time figures estimated — consumer FDM rates.] The mass table in §2 counts 85 g of it, and FLIGHT_BUDGET.md section 2 adds the rest of the parts that fly. Every part is weighed at W2.

### 6.3 Foam cut list

20 mm EPS/XPS sheet, **two** of 1,200 × 600 mm (proposed). The walls, the base, the lid, the inner box, the plate and the strips fill 87% of one sheet, and the two posts fit on that sheet. The second sheet also gives spare walls and corners for the pull tests [estimated].

The walls stand between the base and the lid, so they are 210 mm high: 210 + 20 + 20 = 250 mm outside.

| Panel | Size (mm) | Qty | Notes |
|---|---|---:|---|
| South wall (GoPro window cut) | 300 × 210 | 1 | Window 60 × 60 centred 159 mm above the inside floor. Two 6.2 mm holes for the rods of S1, 73 mm above it |
| North wall (plain) | 300 × 210 | 1 | |
| East wall (vent labyrinth + service flap for bay B cut) | 260 × 210 | 1 | Vent per §1.5 |
| West wall (service flap for bay A cut) | 260 × 210 | 1 | Bay A per §1.2 |
| Base (hole for the antenna's plate) | 300 × 300 | 1 | No downward port: flight 1 does not use one, and it has no place yet. It gets one before a base is cut with it |
| Lid (plain) | 300 × 300 | 1 | No windows: the antennas look through the foam (§1.2) |
| Inner box (§1.2): two 220 × 170, two 220 × 70, two 130 × 70 | about 0.12 m² | 1 set | Cut from the rest of the sheet |
| Plate for the camera (S1) | 400 × 150 | 1 | Two holes for the 6 mm rods |
| Strips under the inner box | 130 × 100 | 2 | On edge, §1.2 |
| Feet under the base, north, east and west (proposed) | 50 × 50 | 6 | Glued in pairs to 40 mm height, at the middle of each side |
| Foot under the base, south (proposed) | 64 × 38 | 2 | The same, narrower, so that it clears the antenna's 40 × 40 mm plate by 2 mm in the 3D model. Check again when the antenna is chosen |
| Post under the camera | 135 × 57 | 1 | |
| Post under the backup tracker | 188 × 69 | 2 | Glued together, 40 mm thick |
| Internal insulation baffles / keepsake pocket dividers | offcuts | — | Cut from sheet waste |

### 6.4 Build sequence (estimated hours — crew, post-G0 procurement)

| Step | Work | Est. hours |
|---|---|---:|
| B1 | CAD models + print run (§6.1/§6.2) | 8 (design) + 25 print (mostly unattended) |
| B2 | Foam cut + shell assembly + window/vent fitting | 3 |
| B3 | Harness build (W1–W10) + distro board | 4 |
| B4 | Inner box with cells and boards + foam stops and a strap for each bay | 3 |
| B5 | Antenna fitting + RF checks (continuity, SWR sanity on LoRa) | 2 |
| B6 | Full integration + weigh-in → mass table re-issued [measured] | 2 |
| B7 | T1 bench soak (24 h, unattended) + T8 PPS verification | 2 hands-on |
| B8 | T2 cold / T4 drop / T5 chute / T9 cutdown test days | 8 |
| B9 | Sponsor surface fitting (S1 cells, S2–S4 logos, S5/S7 banners) + Ep 6 filming | 3 |
| B10 | T10 dress rehearsal + G1 review pack | 4 |
| | **Total hands-on** | **≈ 39 h [estimated]** — inside the W2–W7 build/test window of MISSION_PLAN §9 |

---

## 7. Visual descriptions — ready-to-paste generation prompts (5)

Photoreal style block applies to all five: *shot on a full-frame camera, natural light, real-world physics, documentary realism, no CGI look, no text artifacts except the sponsor logos described, 16:9 unless noted.*

**Prompt 1 — The gondola at altitude (the money shot)**
> Photorealistic wide shot from a camera mounted on a small white foam-box satellite gondola at 100,000 feet: the curved horizon of the Earth below, deep blue fading to the black of space above, thin bright atmosphere line on the horizon. In the lower foreground, the edge of the gondola and a white sponsor logo plate angled into frame, logos softly sunlit. A latex weather balloon is visible far above on a taut line. Harsh unfiltered sunlight, deep shadows, slight lens vignetting, GoPro-style ultra-wide perspective, documentary realism, no people.

**Prompt 2 — Launch morning**
> Photorealistic dawn scene in a flat desert: a small crew silhouetted around a huge translucent weather balloon being filled with helium from a rental tank, the balloon half-inflated and glowing amber in low sunlight, a white foam gondola with colourful sponsor logos sitting on a ground tarp beneath it, a pickup truck and a Starlink dish on a tripod in the mid-ground, long shadows, dust in the air, mountains on the horizon, shot on a 35mm lens, documentary photojournalism style.

**Prompt 3 — The ground station**
> Photorealistic over-the-shoulder shot of a desert ground station: a folding table with a laptop showing a live map and rising altitude graph, a directional Yagi antenna on a tripod mast pointed at the sky, a Starlink dish angled up beside a chase vehicle, a printed sponsor banner behind the table, harsh midday desert light, heat shimmer on the horizon, the tiny white dot of a balloon barely visible in the deep blue sky above, documentary realism, shallow depth of field on the dashboard screen.

**Prompt 4 — Recovery**
> Photorealistic shot in open desert scrub at golden hour: a crumpled white foam gondola with sponsor logos resting in the dirt under a collapsed orange-and-white parachute, balloon remnants trailing in the brush, a chase vehicle parked on a dirt track behind it with its doors open, long warm shadows, dust on everything, the gondola intact and triumphant, shot low at ground level on a 50mm lens, documentary photojournalism style.

**Prompt 5 — The rockoon flight (Phase 2)**
> Photorealistic dramatic shot from a chase camera at dawn: a weather balloon at extreme altitude carrying a small white rocket beneath it on a launch rail, the rocket igniting with a bright orange flame and white smoke trail against the black-blue edge of space, the curved Earth far below, the balloon bursting into ribbons above the ascending rocket, an FPGA satellite payload in the rocket's nose cone, cinematic but physically realistic lighting, telephoto compression, no text.

*Usage note: these prompts are for the YouTube thumbnails, the sponsor one-sheet, and pre-flight visualisation only. Generated imagery is always labelled as concept art in sponsor/viewer materials until real flight footage exists — the project trust rule (claims backed by data) applies to pictures too.*

---

## 8. Open design items for Gate G1 (nothing here is hidden)

1. **Density-ratio confirmation** — calculated at 0.66 oz per sq in against a limit of 3 ([FLIGHT_BUDGET.md](FLIGHT_BUDGET.md) section 2). The Flight Director still has to confirm it and sign.
2. **T5 parachute verification** — the chute must first be resized (item 6); descent rate is *measured* at T5, not interpolated (§1.1).
3. **Experiment-bay energy agreement** wording (§3.3) must match the published bay terms before the first bay is flown.
4. **All [estimated] masses and currents** are replaced with [measured] values at B6/B7 and this package is re-issued as v2 before flight.
5. **Pressure sensor range** — Bosch specifies the BME280 for 300–1100 hPa and −40 to 85 °C. 300 hPa is only about 9 km up, so it cannot give valid pressure at 30–35 km, and outside air can be colder than its limit. Altitude must come from GPS. Choose a low-pressure sensor and a colder-rated outside temperature probe before ordering, or drop those two measurements above 9 km. Until then, pressure above 9 km is derived from GPS altitude and labelled derived.
6. **Parachute, paper-resized** — the 3 ft chute landed too fast. The parts list now carries the 6 ft chute. Paper landing with full bays is 4.5 m/s at 1,500 m **if the latex is cut away**. If 1.5 kg of latex stays attached, landing is 5.8 m/s at 1,500 m, over the limit. T5 still has to measure the real descent rate. **Decided 2026-12-27:** use the 6 ft parachute. The cutdown must also release the burst balloon, or the landing is still too fast (5.8 m/s). That goes on the flight checklist.
7. **Helium and balloon, paper-resized** — the 1200 g balloon and 98 cu ft fill did not lift the full payload. The parts list now carries a 1500 g balloon and one 219 cu ft tank per flight. Full-bay paper fill is 182 cu ft and neck lift 3.84 kg. Fill loss and the scale reading at filling are unknown. Cutdown hardware is not chosen. Two independent cut-downs are required, and at least one must fire after burst. **Decided 2026-12-27:** a 1500 g balloon and one 219 cu ft tank per flight. The earlier note of about 178 cu ft was the one-cutdown paper fill; the reviewed paper fill with two cut-downs is 180 cu ft. The second tank waits until the first flight has worked. Nothing is bought before funding arrives.
8. **Hand warmers fade at altitude, but they have worked on a real flight** — they need oxygen, and at 30 km there is only about 1% of the sea-level amount. In a [2023 student test](https://www.colorado.edu/center/spacegrant/sites/default/files/attached-files/B3_RRCC_BringingTheHeatTo100%2C000Feet.pdf), a warmer cooled 16 °C in 30 minutes in a vacuum chamber. On their flight to about 26 km, two warmers and foam walls still kept the inside at −19 °C or above while it was −40 °C outside, and the electronics kept running. Their warmers also gave off water that shorted the electronics on the ground, so ours must be kept apart from the boards, with the boards in a bag with a drying agent. Test T2 still has to prove our own box. **Corrected 2026-12-30 (public design review, Bruce Heuss):** at 100,000 ft there is about 1% of sea-level pressure, so air-activated chemical warmers fade at float and must not be credited to the flight thermal budget. Their honest role is ground handling and the cold part of the climb while air remains. The altitude heat case is the electric one: resistive pads off the battery string, own switches, thermostat in series, insulated core, plus cell discharge heat. Test T2 proves the pads-only case against the −30 °C design floor. The −80 °C case applies to exposed parts and to the design of the box. Parts inside must stay within their own ratings.
9. **The 5 V supply is tight** — a step-down converter needs an input above 5 V. By the [cell's datasheet](https://batteryguy.com/media/files/technical-docs/tech-spec-sheets/l91-spec.pdf), one cell holds 1.4 to 1.5 V for most of its life at 50 mA, close to our average load, and about 1.2 to 1.35 V at 1 A. Four in series then give 5.6 to 6.0 V on average and less in a transmit burst, before the protection diode takes its share. The datasheet has no discharge data below 0 °C. Use a converter that can also step up, or more cells in series. **Decided 2026-12-27:** wire the same 8 cells in one string ([POWER_HEATING_BUDGET.md](POWER_HEATING_BUDGET.md) section 7), with a step-down converter that accepts about 15 V. One failed cell or contact then stops the whole pack, so test the string before flight, and watch the battery voltage that the logger reports. A cold load test of the full string must replace the 55% capacity guess before flight.
10. **The logger board runs out of pins** — the OpenLog Artemis brings out one serial port plus pins 11 and 32. The FPGA packets use the serial port's receive pin, and the FPGA power switch uses pin 32. That leaves pins 11 and 12 for the LoRa radio, and nothing for the Iridium modem, which needs a serial port of its own. The harness in §3.4 has no data wire for the modem at all. **Decided 2026-12-27:** keep the logger board and add an I2C-to-serial adapter (SC16IS750 type). The harness table still needs the modem's data wires. **Still open:** the logger program now reads the battery voltage on pin 11, through a 100 kohm and 10 kohm divider. That leaves only pin 12 for a radio, so the radio needs another way in, or the battery reading has to move. **Ruled 2026-12-28:** the radio gets a bridge on the Qwiic wires (W5). If that fails on the bench, the fallback is a radio board that takes text commands on pin 12.
11. **It can be far colder than this design assumes** — two weather balloons over northern Germany on 26 December 2026 flew to 33 and 31 km ([SondeHub](https://sondehub.org) flights Y3333425 and Y3342446). They measured −77 and −76 °C at worst, and 69 and 107 minutes below −60 °C. Earlier text in this package assumed −50 to −60 °C. The design cold case is now −80 °C outside [estimated design case]. The BME280 stops at −40 °C, so it gave an outside temperature in only 23% and 34% of the beacons. The student flight in item 8 only met −40 °C. **Decided 2026-12-27:** test T2 runs at −78 °C (dry ice), and the design cold case is −80 °C outside. Outside temperature moves to a probe rated to about −85 °C, not chosen yet. The BME280 stays inside for box temperature, and for pressure up to about 9 km.
12. **Winter winds can carry it out of reach** — the same two balloons came down 221 and 411 km from where their records start. The second one fell very slowly, which made it worse. Both are far beyond the 100 km radio target in the mission plan. **Decided 2026-12-27:** Gate G1 calls the flight off if the predicted drift (90th percentile of the forecast) is over 200 km from May to September or over 400 km in any month, or if there is no recovery plan for the predicted landing area. The radio link at that range is worked out in [LINK_BUDGET.md](LINK_BUDGET.md): good on paper at 200 km, unproven at 400 km, and lost once the payload is below about 9 km at 400 km. [RADIO_LINK_BUDGET.md](RADIO_LINK_BUDGET.md) points at that study and does not keep the older +20 dBm / 125 kHz margin. No packet has been transmitted. The wind simulation is in [DRIFT_STUDY.md](DRIFT_STUDY.md).
13. **The radio cannot use +20 dBm at this beacon rate** — the radio chip allows that power for only 1% of the time, so the limit is +17 dBm. Section 3.2 now lists the current paper setting from [LINK_BUDGET.md](LINK_BUDGET.md): SF12, 500 kHz, 17 dBm. 400 km is not proven. The link budget also proposes a sliding antenna mast, because a fixed 3 m mast can sit in a dead spot at 400 km.
14. **Heating does not close on paper** — holding the batteries at −40 °C against −80 °C outside is a 33.6 W conduction estimate through 20 mm of foam. Warmer output is unknown. See [POWER_HEATING_BUDGET.md](POWER_HEATING_BUDGET.md). T2 is the check.
15. **Heating may close with an inner box** — a minute-by-minute model puts the batteries at −58 to −73 °C as drawn. An inner foam box with an electric heater holds −30 °C for 4 to 8 Wh, on paper and unvalidated. See [POWER_HEATING_BUDGET.md](POWER_HEATING_BUDGET.md) sections 5 to 10. **Decided 2026-12-27; corrected 2026-12-30:** build the inner box. Test T2 at −78 °C proves the pads-only electric case against the −30 °C floor (hand warmers are not credited at altitude; their role is ground handling and the cold part of the climb while air remains). The listed heater pad does not fit the 12 V bus, so the heater gets four cells and two pads of its own (section 3.1), each pad with its own switch and a thermostat in series. Its thermal cut-off is still OPEN.
16. **SPOT Trace and the camera are outside their ratings** — SPOT Trace is specified only up to 6,500 m, so it is a landing tracker and not a third link at altitude. The GoPro is rated to −10 °C.

*End of design v1, with the 2026-12-26 paper flight revision. Companion documents: MISSION_PLAN.md · PARTS_LIST.md (priced parts, $2,913.27, purchases ZERO).*
