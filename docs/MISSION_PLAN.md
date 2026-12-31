# Rockoon FPGA Satellite — Full Mission + Budget Plan

**Project:** Balloon-launched (rockoon-concept) miniature FPGA satellite, YouTube-documented
**Total budget cap:** $5,000.00, raised from $3,000.00 on 2026-12-27 — hard cap, start to finish for Phase 1 + Phase 2 preparation
**Funding rule:** **ZERO spend until funded** by sponsors and/or paid payload slots. No purchases, no orders, no deposits before the funding gate in Phase 0 clears. The dollar figures come from PARTS_LIST.md, where each has its shop page or is marked as an estimate.
**As-of:** Dec 25, 2026 (plan v1)
**Status:** PLAN ONLY — nothing bought, nothing booked, no outreach sent under this plan.

> **Number labelling convention (used throughout):** every quantitative claim is tagged **[measured]** (instrumented value from a cited basis), **[typical]** (commonly observed value for this class of system / published characteristic), or **[estimated]** (planning estimate made for this plan, basis stated). Where a number is a *target we set*, it is labelled **TARGET**.

---

## 1. Honest scope statement — what $5,000 does and does not buy

Low Earth orbit is not primarily an altitude problem, it is a velocity problem. A stable LEO requires roughly **7.8 km/s [typical — standard orbital mechanics for ~200–400 km altitude]** of horizontal velocity, and roughly **9.0–10.0 km/s [typical — includes gravity and drag losses]** of total delta-v from the ground. No chemical rocket system, balloon-assisted or otherwise, delivers that for $5,000. Claiming otherwise would be dishonest to sponsors, viewers, and ourselves.

A rockoon (rocket + balloon) does help a real rocket: launching from **30–35 km [typical — high-altitude balloon float/burst altitude for latex weather balloons in this payload class]** puts the vehicle above ~99% of the atmosphere's mass **[typical]**, sharply cutting drag and aerodynamic (max-Q) stress. It does **not** materially cut the orbital velocity requirement.

**Therefore this plan is, by design:**

- **Phase 1 (funded by this budget):** A high-altitude balloon (HAB) flight to 30–35 km carrying a miniature FPGA satellite payload that proves — measurably — every satellite subsystem except orbital insertion: power, thermal survival, structure, sensing, onboard timestamping, recovery, and above all the **sky-to-ground communications link**.
- **Phase 2 (prepared by this budget, flown only with a partner):** A rockoon test in which rocket ignition at altitude is performed **only** with an established amateur/experimental rocket partner who already holds the required waivers, range access, and safety record. This plan does not budget, design, or authorise a DIY orbital attempt.
- **Phase 3 (not funded by this budget):** A written orbit-pathway assessment (rideshare / CubeSat deployer costs, licensing timelines) produced from Phase 1/2 evidence, to be used for a future, separately funded decision.

This framing is also the sponsor and YouTube proposition: *"We built a satellite, flew it to the edge of space on $5,000 of other people's money, and proved it could talk to the ground — here's the data."* It may be said only after a flight whose data show it. Nothing has been built or flown yet. A false LEO claim is none of those.

---

## 2. Mission objectives

| # | Objective | Why it matters |
|---|-----------|----------------|
| O1 | Fly a miniature FPGA payload to 30–35 km and recover it intact | Proves the satellite as a physical system, not a bench demo |
| O2 | **Prove the sky-to-ground connection** with measured link data (Section 3) | This is the mission's stated "z" — the deliverable everything else supports |
| O3 | Run the timing experiment: FPGA precision timestamping — GPS time vs. onboard clock drift at altitude/temperature | Produces a publishable dataset |
| O4 | Document the entire build, tests, flight, and recovery on video | YouTube series is a primary revenue and sponsorship asset |
| O5 | Spend nothing before funding: no purchase before gate G0 clears | The project funding rule; also the story's hook |
| O6 | Lose nothing irreplaceable: the Digilent Nexys A7-100T never flies | It is the ground twin / development board; the flown FPGA is a small, cheap, replaceable board carrying the ported logic |

### 2.1 Payload FPGA approach

- **Ground twin (never flown):** Digilent Nexys A7-100T — development, bitstream verification, and a ground-side duplicate running the *identical* logic during flight so ground and sky outputs can be compared packet-by-packet.
- **Flight board:** a small, low-power, low-cost FPGA board (iCE40 / ECP5 class) **[typical class choice for gram-scale HAB payloads]** carrying a port of the timestamp logic from the Nexys A7 build. Exact board selection belongs to the separate parts-list document.
- **Design rule:** the flight bitstream must be a *subset* of the ground bitstream (same timestamp core, same packet format), so any sky/ground divergence is attributable to environment, not to different code.

---

## 3. Measurable success criteria — the link proof

The link is "proved" only if the criteria below are met with logged data, not anecdotes. All thresholds are **TARGET** values set by this plan.

### 3.1 Primary link — LoRa 915 MHz

| Criterion | TARGET | How measured |
|-----------|--------|--------------|
| Telemetry packets received on the ground | ≥ 90% of packets transmitted during ascent, ≥ 80% across the whole flight | Transmit counter in each packet vs. ground-station receive log |
| Greatest slant range with a decoded packet | The greatest distance reached is measured, and the signal to spare there still covers 100 km when projected by free-space loss (from 60 km that takes 4.4 dB) **[estimated basis: most flights do not drift 100 km, REQUIREMENTS_TRACE.md; ruled 2026-12-27]** | GPS position in payload telemetry vs. logged ground-station position, per received packet; RSSI and SNR of the same packets |
| Packet content integrity | 100% of accepted packets pass CRC; 0 corrupted packets counted as valid | CRC field in packet format; ground logger rejects and counts failures separately |
| Link continuity at float/burst altitude | No gap > 5 minutes in received telemetry while payload is above 25 km, excluding the burst transient (≤ 2 min) | Timestamped ground receive log |
| Two-way proof (stretch, not on Flight 1; ruled 2026-12-27) | ≥ 1 uplink command sent from ground and acknowledged by payload (e.g., change beacon rate) | Command ID echoed in subsequent downlink packet |

### 3.2 Guaranteed link — Iridium SBD (RockBLOCK-class modem)

| Criterion | TARGET | How measured |
|-----------|--------|--------------|
| Position reports delivered via satellite | ≥ 10 Iridium messages received by the ground inbox during flight, including ≥ 1 above 25 km | Iridium delivery timestamps vs. payload GPS log (reconciled after recovery) |
| End-to-end latency | Median delivery ≤ 5 minutes **[estimated basis: Iridium SBD delivery is typically tens of seconds to a few minutes [typical]]** | Message transmit timestamp (payload log) vs. inbox receipt timestamp |
| Independence | Iridium path demonstrated working with the LoRa ground station deliberately off for a 15-minute window. The window is declared before launch and lies in the fall below 25 km. | Flight ops log + Iridium inbox |

### 3.3 Timestamp experiment (O3)

| Criterion | TARGET | How measured |
|-----------|--------|--------------|
| Clock-drift dataset | Continuous paired samples (GPS PPS time vs. FPGA free-running counter) for ≥ 90% of flight duration | Onboard SD/flash log, post-flight analysis |
| Temperature correlation | Drift samples paired with onboard temperature over the full flight temperature range (design cold case −80 °C outside, see DESIGN_BLUEPRINTS section 8 item 11; earlier basis: **[typical — standard-atmosphere temperature near 30 km is ≈ −46 °C; HAB payload exteriors commonly see −50 to −60 °C]**) | Onboard temperature sensor logged with each sample |
| Publishable output | One drift-vs-temperature chart + raw CSV released with the flight video. If the board's clock part is the silicon clock it seems to be ([PART_LIMITS.md](PART_LIMITS.md)), it probably corrects itself, and the chart says that it shows what is left over | Post-flight analysis deliverable |

### 3.4 Mission-level success / failure definitions

- **Full success:** Flight 1 reaches ≥ 30 km, all of §3.1 (except stretch), §3.2, and §3.3 met, payload recovered with onboard log intact. The log is intact when the beacon file and the FPGA packet file can be read from launch to landing.
- **Partial success:** Payload recovered and at least one link (LoRa *or* Iridium) meets its criteria — link proof achieved on one path, the other path's failure is documented data.
- **Failure (must be published as such):** Payload lost, or no link meets criteria. The video series documents the failure and the diagnosis; sponsor deliverables are still owed an honest flight report. A second flight attempt uses the reserve named in §7 only if the funding gate (§5, Phase 0) is re-cleared for it.

---

## 4. System architecture

### 4.1 Flight segment (the "satellite")

- **Structure:** lightweight insulated gondola (foam/composite), single-point or bridle suspension under the balloon train: balloon → weak link → two independent cut-downs → parachute → gondola. One cut-down must also be able to fire after burst so torn latex does not stay on the landing train. The weak link is the only piece that parts below 50 lb (§6.1). It sits above the parachute and above both cut-downs, so whatever tears it, the payload keeps its parachute and no cut-down falls alone. Everything from the parachute down has to hold one that opens late, about 350 lb **[estimated — DESIGN_BLUEPRINTS section 1.3]**. **Proposed, OPEN until T9:** both cut-downs hang from the parachute on a line of their own, and one cord through a ring at the weak link holds the balloon, so both stay with the payload after every cut. In a plain chain one would leave with the balloon and fall without a parachute after the burst.
- **Compute:** flight FPGA board (§2.1) + a small microcontroller/supervisor for housekeeping, watchdog, and log management. FPGA owns the timestamp core and packet formatting — that is the experiment.
- **Sensors:** GPS receiver (position/altitude/PPS time), temperature (internal + external), barometric pressure, IMU (accel/gyro), battery voltage/current. **GPS altitude is primary.** The BME280 cannot measure pressure at balloon altitude; its pressure is usable only while it stays inside 300–1100 hPa.
  - *GPS note:* consumer GPS receivers commonly enforce COCOM-style limits (~1,000 knots / ~18 km) **[typical]**; the selected receiver must be a HAB-proven model/config that continues reporting above 18 km in balloon mode. This is a parts-list selection criterion, not an assumption.
- **Power:** primary lithium cells sized for cold (lithium primary cells are the **[typical]** HAB choice because Li-ion capacity collapses at −40 °C and below), plus insulation and, if mass allows, a small chemical/electrical heater for the battery pack. Full power budget (watts per subsystem, hours of endurance with ≥ 50% margin **TARGET**) is a Phase 0 design deliverable.
- **Comms (flight side):** LoRa 915 MHz transmitter (primary), Iridium SBD modem (guaranteed path), and an independent, self-contained backup GPS tracker (separate battery, separate antenna) whose only job is recovery.
- **Imaging:** at least one outward camera (curvature/horizon shots — the sponsor-logo and YouTube money shots) and, mass permitting, one downward camera.
- **Data storage:** onboard non-volatile log of *everything* transmitted plus the full-rate timestamp dataset — the ground link is the proof, the onboard log is the audit trail.
- **Mass target:** total flight train payload packages each < 6 lb and total payload < 12 lb — see §6.1 (FAA Part 101). The earlier gondola target was ≤ 4 lb. The design gondola is now 2,164 g ≈ 4.77 lb [estimated], over the 4 lb weight-to-size trigger and under the 6 lb package limit. The weight-to-size ratio is unconfirmed. See `FLIGHT_BUDGET.md`.
- **Bay limit for Flight 1 (INTERIM, until T5): at most 450 g in all bays together.** With full bays (900 g) the paper landing on a 35 °C day at 1,500 m is 5.03 m/s against the 5 m/s limit [estimated]. With 450 g it is 4.60 m/s [estimated]. Both count the inner box and the heater's own cells. Full bays come back without a new decision if T5 shows that the full 2.71 kg train would land at 4.5 m/s or less in that hot case. Ruled 2026-12-27.

### 4.2 Ground station

- LoRa receiver with directional/high-gain antenna on a mast, logging every packet with receive timestamp, RSSI/SNR, and CRC status.
- SDR receiver (for APRS/backup beacon monitoring and spectrum awareness) — receive only in this plan.
- Laptop running the ground dashboard: live map, altitude/range, link statistics vs. the §3 targets in real time (this screen is filmed — it is the video's proof shot).
- **Starlink terminal — ground only.** A Starlink terminal is the ground station's and chase vehicle's internet backhaul: it uploads the live dashboard / stream from a remote desert launch site. It is **not** flown: the terminal is far too large and power-hungry (~40–75 W **[typical — published Starlink terminal draw range]**) for a gram-budget balloon payload, its phased array must track satellites from a stable platform (a spinning, swinging gondola is the opposite), and its service is not rated for that altitude/velocity profile. Starlink's role in the story is explicit and honest: *"Starlink is our ground station's link to the world; LoRa + Iridium are the satellite's link to us."*

### 4.3 Chase / recovery segment

- Chase vehicle with: Starlink backhaul, LoRa mobile receiver, backup-tracker receiver (ham/APRS or cellular tracker app as applicable), recovery kit: gloves, cutting tools, first-aid kit, lamp, whistle, a map that works without a network, a throw line with a bean bag for a payload in a tree, land-access courtesy kit, and in great heat a litre of water for each person and hour on foot. Nobody climbs, and nobody throws anything near a power line.
- Pre-flight trajectory prediction (standard HAB predictors using forecast winds) run the morning of flight; chase positions pre-planned against the predicted landing ellipse. The surface wind that is forecast at the landing place counts too: over 10 mph (our own value) the launch waits, because the parachute can drag the box over open ground until somebody is there.
- **Osiris pre-flight check:** before launch, run Osiris (the tailnet-only OSINT globe on MBP-1) and record four things: the airspace picture around the launch and flight path, the satellite passes, the fire and weather scan around the launch area, and the sanctions screen for any new sponsor or supplier name. Any airspace conflict, fire or weather threat, or sanctions hit is a hold for the Flight Director: the launch waits until it is resolved. Osiris is an aid to the crew's own checks, the regulatory notice and the countdown item, never a substitute for ATC/FAA confirmation or for the checks in section 6.
- **Label for a finder** (proposed), weatherproof, on three sides of the box, on the parachute and on each cut-down: "Harmless science balloon. Please do not open it, there are battery cells inside, and do not touch the wires. AlgoChains, flight NUMBER, please write to ADDRESS." The number and the address do not stand in this public plan. No telephone number is printed. A reward is offered only if the owner agrees. Whoever packs the box checks that every label is there.
- **Crew rule: a Flight Director plus at least one hands-on helper on site, for every flight. Two helpers are preferred.** No helper, no flight.
  - The Flight Director runs the checklist, calls go/no-go, runs the ground station and tracks. The Flight Director does no hands-on work.
  - The helpers move the helium, tie, fill and release the balloon, and recover the payload. They read the checklist back before the fill.
  - With one helper, the surface wind limit is 5 mph with gusts under 8 mph. With two, it is 10 mph, and gusts may not go over 10 mph either [estimated starting limits, tested at T10]. The balloon is tied to a ground anchor before gas flows and is never held by hand only.
  - Recovery off maintained roads needs two helpers. If only one is there, leave the payload and come back.
  - No chase during the flight. Everyone stays with the ground station until landing, then drives to the last reported position.
  - A contact at home holds the route and raises the alarm if a check-in is missed.
- **Key for the seals:** each beacon carries a seal, as long as the payload has a whole key in its memory, so that the ground can tell our beacons from somebody else's. The key is made for one flight, after the last rehearsal: `python ground/seal.py new NAME.key`. One copy goes to the payload's card as `SEAL.KEY`, one stays on the ground station's computer. It is never filmed, sent or published, also not after the flight: with it anybody can make beacons that pass as ours. A rehearsal has a key of its own.
- **Low wind.** Light streamers on a pole, or a small balloon on a thread that is pulled in again, show before the fill where the wind near the ground will carry the balloon. If that is towards trees, wires or people, the launch point moves or the launch waits. No small balloon is let go for this.
- **Launch circle.** Before gas flows, a circle of 30 m (100 ft) around the balloon is marked. Only the crew goes inside, and nobody stands downwind. Spectators stand upwind, with one named person who has no other task. The size is our own cautious choice: NASA's ground safety plan for balloons scales the cleared area with the length of the train, and its balloons are many times larger.
- **Helium and filling.** Nobody fills before the balloon maker's sheet and the gas supplier's instructions are here, together with a regulator and a filling hose that are made for this gas and this cylinder. What they say leads. Our own rules come on top: the cylinder stands upright and tied, with its cap on until it is used, and whoever works at it wears safety glasses. Gloves on, a clean smooth sheet on the ground, fill slowly, and stop at half full to look for holes and listen for leaks.
- **Stop list**, read aloud before the fill, from paper. The emergency number and the place are written on that paper by hand, because they do not belong in this public plan. Anybody may call STOP at any time, and nobody asks why until it is done:
  - somebody in the circle of 30 m or downwind who does not belong there
  - a gust over the limit, thunder or lightning, an aircraft near
  - a line that is caught, a knot that slips, a hole in the balloon
  - a release that does not go as planned

  The balloon stays on its anchor or is tied there again. Then all leave the circle, upwind. With thunder or lightning: at once into a car with a metal roof. Nobody tries again in a hurry: a hold, a new T-0, and what got old is asked again. A balloon with a hole is not repaired and does not fly. Empty it by its neck, face away. If the balloon or its line hangs in a power line: nobody touches it, call its owner.
- **When the wait gets longer:** the minutes of the bought cut-down run on the ground too (`CUTDOWN_PART101_STUDY.md`, end of section 3.6). Write down when its launch tune played. Once the wait has used up the minutes that were planned for it, take a cell out, start it again and wait for the tune, all before the balloon is lifted.
- **What these rules lean on:** the ground safety plan of NASA's balloon facility (National Scientific Balloon Facility, part of RSM-93, sections 2.2.3, 3.4.2, 3.4.5, 3.5.2 and 3.7.1) and Manual 10-1402 of the National Weather Service (sections 3.6 and 4.5, appendices C and K). Both are written for other balloons, so where a number is ours, it says so.

---

## 5. Phase plan with gates

### Phase 0 — Design + Funding (no spend)
**Work:** this plan; priced parts list (separate document); sponsor package and payload-slot offer (separate documents); launch-site shortlist; partner outreach list for Phase 2 (drafted, not sent under this plan); full power/mass/link budgets; bitstream port started on the Nexys A7 (already owned — $0). The flight board stays the iCEBreaker. The port note is `docs/ICEBREAKER_PORT.md`. Paper power and heating are in `docs/POWER_HEATING_BUDGET.md`. The current 200–400 km radio result is `docs/LINK_BUDGET.md`: SF12, 500 kHz, 17 dBm; 200 km works on paper; 400 km is not proven. `docs/RADIO_LINK_BUDGET.md` points at that study and does not keep the older +20 dBm / 125 kHz margin. None of those papers is a hardware measurement.
**GATE G0 — Funding gate (hard):** buying follows the money that has really arrived. The owner's answer of 2026-12-27, as reported by the program's coordinator: "Buying starts at the list's real cost as sponsor money comes in." So a part may be ordered when all of this is true: its price is in the parts list, it fits under the cap in §7, and sponsor money received covers it together with everything ordered before. A promise is not money received. **$0 has been received, so nothing is bought.** Money that was asked for with the words that nothing is bought until the whole budget is in place waits until the whole list is funded, unless its giver agrees to something else. If the money stops, the options are (a) descope to a single flight within the received amount, re-approved by the owner, or (b) keep building the free parts (software, bitstream, ground dashboard). The owner decides; the plan does not silently spend.

### Phase 1 — Build, Test, Fly the Balloon Satellite
**Work:** procure parts (post-G0 only); bench build; environmental and range tests (§8); Flight 1; recovery; data analysis; video release.
**GATE G1 — Flight readiness (hard):** all §8 tests passed or formally waived in writing by the Flight Director with the risk noted; the two cut-downs shown in T9 to be independent of each other also in their rigging, so that no swivel, ring, tape or piece of cord can hold the balloon after either one has cut; no cut or torn link that leaves a cut-down on the balloon (proposed); the weak link measured in T4; an hour, shortly before, with somebody who did not write these documents, best a person who has flown a balloon: they name three ways to lose the payload before they read the failure table, and then all of us list the five things that must be true for a safe flight, how we know each, and what would show on the day that it is not (proposed); regulatory checklist (§6) complete including NOTAM filed; the hands-on helper confirmed and on site (§4.3); weather within limits on the day (surface winds within the ops checklist limits; predicted drift within the limit for the month, with a recovery plan for the predicted landing area: at most 200 km from May to September, and never over 400 km in any month. The predicted drift is the 90th percentile of an ensemble forecast made the evening before, not its average, and a late-burst, slow-fall case must meet the same limit. That case can only stop a launch, never allow one that the other limits forbid; [DRIFT_STUDY.md](DRIFT_STUDY.md) gives the basis); backup tracker independently verified live that morning.
**GATE G2 — Post-flight:** onboard log + ground log reconciled against §3 criteria; verdict (full / partial / failure per §3.4) published with the data, whatever it is.

### Phase 2 — Rockoon Test (partner-led rocket segment)
**Work:** partner selection (established amateur/experimental rocket organisation or rockoon group with existing FAA waiver/range history); joint flight design in which the *partner* owns the rocket motor, ignition system, and range safety; our side owns the same FPGA payload, flown again.
**GATE G3 — Partner gate (hard):** no rocket is bought, built, or ignited under this project except under the partner's waivers, insurance, and safety officer. If no qualified partner agrees, Phase 2 does not happen and its preparation allocation returns to contingency. Balloon-only flight remains the deliverable.

### Phase 3 — Orbit Pathway Assessment (paper only)
**Work:** written assessment of real orbital options (CubeSat rideshare/deployer pricing, licensing, timelines) grounded in Phase 1/2 measured data; sponsor-facing report closing the series.
**GATE G4:** none — paper deliverable. Any orbital spend is a new, separate owner decision with new funding.

---

## 6. Regulatory & safety

*This section is a planning checklist, not legal advice. Each item must be verified against the current regulation / with the relevant authority before flight.*

### 6.1 FAA — unmanned free balloons (14 CFR Part 101, Subpart D)

Key operating rules for unmanned free balloons (verify current text of §§101.33–101.39 before flight):

- **Payload weight limits:** no single payload package may exceed **6 lb**, and packages over 4 lb are subject to a weight-to-size (density) limit; total payload may not exceed **12 lb** **[measured — regulatory limits stated in 14 CFR 101.1(a)(4), read 2026-12-27]**. The cord must let the payload go at less than 50 lb of pull (same paragraph, (iv)); that is the weak link of §4.1. A free balloon inside all four limits is outside Part 101, except that it may never create a hazard (§101.7). This plan keeps inside them and follows Subpart D anyway. The design gondola is 2,164 g ≈ 4.77 lb [estimated], under 6 lb and over the 4 lb trigger. The weight-to-size ratio is unconfirmed.
- **No flight** over congested areas / open-air assemblies, within controlled airspace without required ATC authorisation/coordination, or in a manner creating a hazard to persons/property (§101.33 operating limitations).
- **NOTAM / notice:** advance notice to the FAA (via the nearest Flight Service / ATC facility) is required with launch time, location, expected trajectory, altitude, and duration — file 6 to 24 hours before launch, and correct the launch time if it moves by more than 30 minutes. Report the launch right after it, any cancellation, the position and the forecast one hour before the descent begins, and the end of the flight **[measured — text of 14 CFR 101.37 and 101.39, read 2026-12-27]**. Confirm applicability and file regardless as best practice.
- **The Flight Director owns every report to air traffic control** and notes each one with its time in the flight record:

  | When | What | Rule |
  |---|---|---|
  | 6 to 24 hours before the launch | The notice. Correct the launch time if it moves by more than 30 minutes | §101.37(a) |
  | At once, if the launch is called off | The cancellation | §101.37(c) |
  | Right after the release | The launch time | §101.37(d) |
  | At least every two hours in flight | Record the position, and send it if they ask | §101.39(a) |
  | One hour before the descent begins. In the planned flight that is about 45 minutes after the release | Position, altitude, the forecast time of passing 60,000 ft, the forecast path, and the time and place of the landing. If the descent begins early, report at once (our rule) | §101.39(b) |
  | At once, if no position was recorded for two hours, and again when it is found | The last position and the new forecast | §101.39(c) |
  | At once, if the flight does not end as planned: it floats, or a cut-down that was due did not cut | What the card below says | Our rule |
  | When it is over | The end of the flight | §101.39(d) |

- **The notice has eight points** (§101.37(a)). They are filled in before anybody calls, and read from this list:

  1. how the balloon is called
  2. date and time of the launch
  3. place of the launch
  4. height at which it will fly
  5. forecast path, and the time until it passes 60,000 ft
  6. length and diameter of the balloon, length of the suspension, weight of the payload, length of an antenna that hangs down
  7. how long the flight takes
  8. forecast time and place of the landing

  These can be two calls: the notice goes to the nearest air traffic control facility, and the NOTAM to Flight Service, which also asks for the caller's name, address and telephone number and takes nothing more than seven days ahead (FAA Order JO 7930.2U, section 6-1-5). Ask whether a NOTAM for the landing area is wanted too.
- **A card for a flight that does not end as planned** is filled in before the launch, because a controller will ask for just this (FAA Order JO 7210.3, section 19-5-2): the last position and the estimated one, how long it can stay up at most, what on board is dangerous (battery cells and two hot wires), its colours, that it has no lights, whether we can still cut it down, and the telephone number of the tracking station. The orders bind the controllers and not us. That we call at once is our own rule.
- **Weather and daylight:** no launch if clouds cover more than half of the sky or the horizontal visibility is under five miles (§101.33(b), (c)), and none that would still be below 60,000 ft after sunset, because the balloon carries no lights (§101.35(b)). Thin high cloud counts as cloud: when the rule was written, a request to leave it out was refused (29 FR 46, 1964). Our own rule: the planned landing is at least an hour before sunset, so that a late burst and the search still have light.
- **Thunderstorms and aircraft:** no fill and no release while the weather radar shows a thunderstorm within 10 nautical miles (19 km), or within 15 minutes of the last thunder or lightning. The release also waits while an aircraft is seen or heard near. The sources are those of §4.3.
- **GPS tests:** the government sometimes disturbs GPS for announced tests, and both of our position sources need GPS. The Coast Guard's Navigation Center lists the days, and pilot notices with the words "GPS TESTING" give the hours. If a test overlaps with our path and our hours, the launch waits.
- **Tracking & termination:** balloon must carry required position-reporting / be trackable per Part 101 and must have a reliable cut-down/termination capability; radar-reflective device requirements (§101.35) checked for our train configuration.
- **OPEN: ending the flight of the balloon itself (§101.35(a)(2)).** The rule asks for two independent ways, besides the two cut-downs for the payload. No pair is chosen (`CUTDOWN_PART101_STUDY.md` section 4), so this point is not covered and the checklist of this section is not complete.
- **Two independent tracking means** are carried regardless (§4.1 backup tracker) — regulatory compliance and recovery insurance in one.
- **What a registration is not.** An entry in SAM.gov and a CAGE code are identifiers for doing business with the government. They make nobody a government body, they permit no flight and no radio, and they change nothing about Part 101. Two offers for small companies are free: advice from the [APEX Accelerators](https://www.apexaccelerators.us/) and programs from the [NASA Software Catalog](https://software.nasa.gov/), some of which need a government contract.

### 6.2 FCC / amateur radio considerations

- **LoRa 915 MHz (902–928 MHz ISM band):** operation under FCC Part 15 unlicensed rules (power, duty, and antenna limits as applicable to the module's grant) *or* under an amateur (Part 97) allocation if operated by a licensed control operator — the two regimes have different power/telemetry/encryption rules and **must not be mixed up**. Plan decision (Phase 0): default to the module's Part 15 grant conditions; if higher power or APRS integration is wanted, a licensed amateur operator (Technician class or higher) is added to the crew and that link operates under Part 97, including station identification and the prohibition on encryption and on transmissions for pecuniary interest. **[Regulatory basis: FCC Parts 15 and 97 — verify module grant and current rules.]**
- **APRS (144.39 MHz, 2 m amateur band):** Part 97 only — requires a licensed amateur control operator, callsign identification, and no commercial use. APRS is a *backup/recovery* aid in this plan, never a sponsor-delivery channel.
- **Iridium SBD:** operates under the modem vendor's existing FCC authorisation and Iridium's network licensing — user obligation is to use a certified, unmodified modem and an active airtime plan. No separate licence for the operator. **[Typical for certified satellite IoT modems.]**
- **Starlink (ground):** standard consumer service terms; ground use only in this plan (§4.2).

### 6.3 Rocket segment — why a partner is non-negotiable

Rocket ignition at altitude from a balloon platform implicates: FAA commercial space / experimental permit or waiver regimes (14 CFR Parts 400-series) or, for amateur-class rockets, the Part 101 Subpart C model/amateur rocket rules and any required waivers; airspace authorisation for the launch column; range safety (flight termination, dispersion analysis, populated-area overflight); and explosives/motor handling rules for high-power motors. None of this is obtainable on this budget or timeline by a first-time team, and an unpermitted attempt risks lives, property, criminal/civil liability, and the project's sponsors. **Hence Gate G3 (§5): the rocket segment exists only inside a qualified partner's existing waivers, insurance, and safety organisation.** This plan contains no motor design, no propellant formulation, and no ignition-system design — deliberately.

### 6.4 Launch site criteria

Selection criteria (Phase 0 shortlist scored against these):

1. Open, flat, sparsely populated terrain downrange of the predicted trajectory for the full flight duration; predicted landing ellipse avoids towns, highways, water, and restricted airspace.
2. Outside controlled airspace requiring authorisation, or with a cooperative ATC facility; clear of MOAs / restricted areas on the flight path (large areas of open desert can be military airspace — chart check is mandatory).
3. Landowner / land-manager permission for launch and for recovery access (much of the candidate terrain is BLM land — confirm current permit/notification requirements for the specific district).
4. Vehicle access for chase on maintained roads within the predicted ellipse; cellular *or* Starlink coverage for the ground station (Starlink removes this as a constraint — a reason it is in the kit).
5. Candidate regions are not listed in this public copy. Each one must pass the chart, land and ATC checks above before selection.

### 6.5 Recovery & lithium battery safety

- **Lithium cells:** undamaged, manufacturer cells only; terminals taped/insulated in transport; carried in a fire-resistant (LiPo-safe) bag/box, never loose with tools; no charging unattended; any cell that is punctured, swollen, or was in a hard-impact landing is quarantined in a metal container outdoors and disposed of via a household-hazardous-waste / battery recycling programme — never in household trash, never re-flown.
- **Cold note:** cells are selected for low-temperature discharge (lithium primary) **[typical HAB practice]**; Li-ion, if used for any subsystem, is kept inside the insulated core with the heater budget (§4.1) and is load-tested cold in §8 before flight.
- **Recovery conduct:** landowner permission before entering private land; if the payload lands somewhere inaccessible or hazardous (water, cliff, private property without permission, military land), recovery is abandoned and authorities/landowner are contacted — **no payload is worth an injury or a trespass.** The backup tracker and Iridium last-position give us the best legal recovery chance; the onboard log is insured by the fact that the *link proof* (§3) is measured on the ground, live, not only from the recovered card.
- **Balloon train handling:** cut-down device tested on the ground; parachute sized for a descent rate target of ≤ 5 m/s at landing **[TARGET — set for payload survival and ground safety]**; no person positions themselves under the flight train during launch.

---

## 7. Budget: $5,000

**Rules:** the project owner raised the cap from $3,000 to $5,000 on 2026-12-27. Nothing is bought before gate G0. The prices are those of [PARTS_LIST.md](PARTS_LIST.md), which also names the shops. The cap moves only by the owner's word. Room under the cap is not a reason to buy more.

| | USD |
|---|---:|
| Flight: balloons, helium, parachutes, cut-downs, reflector | 1,188.95 |
| Payload | 544.42 |
| Radio and satellite link | 398.35 |
| Ground station | 81.93 |
| Tracking and recovery | 282.34 |
| Batteries, warmers, box | 152.44 |
| Shipping and sales tax on these, 10% | 264.84 |
| **Priced lines** | **2,913.27** |
| Open candidates: priced, not chosen for good, before their shipping and tax | 246.91 |
| **Priced lines and candidates** | **3,160.18** |
| **Left under the cap** | **1,839.82** |
| **Cap** | **5,000.00** |

**What still has to come out of the $1,839.82.** None of it has a price from a shop. After the three amounts below, $1,139.82 are left for the rest:

- the small parts that PARTS_LIST names without a price
- travel and fuel for test and flight days, and site fees: $150 set aside
- printing, storage and signs for the films: $50 set aside
- a reserve for a named failure or replacement: $500 set aside. It was $150 before, but a lost Bounder alone costs $315 plus shipping and tax. Its use needs the Flight Director's yes and is reported line by line after the flight
- power for the camera, only if test T2 shows that its own battery falls short of the filming plan, and only if the weight fits

**Not part of flight 1:** AI on board and custom boards are planned for later stages. They come into this table when each has a part, a weight and a power figure.

**Explicitly $0 / not in this budget:** Nexys A7-100T (owned), Starlink terminal (owned), team time, launch-vehicle/rocket hardware (partner's, Phase 2, Gate G3), any orbital hardware (Phase 3 is paper only).

---

## 8. Test plan — nothing flies untested

All tests are pass/fail against written criteria, logged, and filmed (test footage is series content). A failed test loops back to design; Gate G1 (§5) requires this table complete. How each test is done stands in [BENCH_TESTS.md](BENCH_TESTS.md). Four smaller sheets there belong to it: W (weighing, part of T4), V (shaking by hand, after T1), A (radios on, part of T6), and B (faults on the real logger board). What was expected and what was measured in flight goes into [AFTER_FLIGHT.md](AFTER_FLIGHT.md).

| # | Test | Method | Pass criterion |
|---|------|--------|----------------|
| T1 | Bench end-to-end link | Full payload + ground station on the bench, 24 h soak, packet counters running | ≥ 99% packets received, 0 CRC-accepted corruptions **TARGET**; no watchdog resets |
| T2 | Thermal (cold) | Payload (powered, transmitting) in a freezer / dry-ice cold box stepped down to −78 °C (DESIGN_BLUEPRINTS section 8 item 11), ≥ 2 h at the coldest achievable point, then on until both strings are empty with the heater cycling on its own cells. Cut-downs, camera and backup tracker in the same box. Before that, a ground hold: hand warmers active in the closed inner box at room temperature for the whole pre-launch wait | Continuous telemetry + timestamp logging throughout; battery voltage stays within operating spec; no resets; cells never below −30 °C; each string delivers its energy, **measured** at −30 °C on flight cells: main ≥ 11.4 Wh, heater ≥ 11.3 Wh (POWER_HEATING_BUDGET section 11); a heater forced on is stopped by its cut-off, and by its own cells when that is bridged; cells never above 60 °C in the ground hold, hottest box air written down; camera films ≥ 2.6 h plus the wait; tracker reports outdoors afterwards |
| T3 | Low-pressure ("vacuum-ish") | Payload in a vacuum chamber / bell jar pumped toward ~1 kPa **[typical — standard-atmosphere pressure at ~30 km is ≈ 1.2 kPa]** if a chamber is accessible (maker-space/university), otherwise a documented pressure-bag partial test + component rating review | No component failure, no outgassing damage, GPS/LoRa still function after re-pressurisation. *Note: HAB is low-pressure, not hard vacuum — the test matches the actual environment rather than over-testing.* |
| T4 | Weighing, cord, drop / shock | Weigh the closed gondola and the whole train, and pull three samples of the weak link with their knots until they part, one of them cold, and one bridle leg with its knots and its mount or sling to its share of 350 lb. Then: Gondola (mass-equivalent dummy electronics) dropped from ~3 m onto hard ground, 3 drops, orientations varied **[estimated test severity]** | Structure intact, no battery displacement/damage, electronics (real set, one drop at reduced height) still pass T1 spot-check; gondola < 6 lb, train < 12 lb, ≤ 3 oz per square inch; every sample of the weak link holds 25 lb and parts below 50 lb; the bridle leg, its knots and its mount or sling hold |
| T5 | Parachute descent | Full train mass under the flight parachute, dropped from a safe height / drone or tower if available | Descent rate ≤ 5 m/s **TARGET** (§6.5) for a landing at 1,500 m on a 35 °C day, which is ≤ 4.42 m/s at a sea-level test place (table in BENCH_TESTS.md), stable descent, no line tangles in 3/3 trials |
| T6 | LoRa range test (ground) | Payload transmitter on a hilltop/high point, ground station driven away; then a short-range *airborne* test if a legal platform (e.g., light HAB tether or small preliminary balloon flight within budget) is available | Successful decode at ≥ 10 km ground-to-ground with ≥ 20 dB to spare **TARGET [estimated basis: validates the link budget trend toward 100 km, §3.1]**; measured RSSI vs. distance logged and compared to the link budget; then one hour outdoors with every radio on: GPS in every beacon, no resets, ≥ 99% of beacons received, modem and tracker both report. Needs an approved radio |
| T7 | Iridium end-to-end | Modem activated, messages sent from indoors-with-sky-view and from the launch-site candidate area | Messages delivered to inbox, `ground/inbox.py` records every one, latency measured and consistent with §3.2 target |
| T8 | GPS high-altitude behaviour | Receiver configuration verified against manufacturer HAB/balloon-mode documentation; simulated or prior-flight data reviewed; PPS output verified against the FPGA counter on the bench | Receiver specified to report above 18 km in balloon mode; PPS-to-counter logging demonstrated on the bench for ≥ 1 h with zero dropped samples **TARGET** |
| T9 | Cut-down / termination | Ground test of **both** cut-down units in the rigging that will fly, 3 actuations each with the other unit off, at least one at −78 °C and one with a slack cord | 3/3 successful separations for each unit: the cord is cut and its end comes free |
| T10 | Full dress rehearsal | Complete flight train assembled, crew runs the real checklist and a simulated flight day (no balloon release), including a mock recovery drive | Checklist completes with no unresolved red items; the fill and release sequence is done three times by the helpers who will do it on the day, with a weight in place of the balloon's pull; home contact reached; comms check on every link |

---

## 9. Week-by-week timeline to Flight 1

Assumes Gate G0 (funding) is the pacing item; the clock below starts at **W1 = the week G0 clears**. Work that costs $0 (software, bitstream, sponsor materials) proceeds before G0 in parallel and is not on this clock.

| Week | Focus | Deliverables / gate |
|------|-------|---------------------|
| W1 | Procurement + design freeze | Parts ordered against the priced parts list (post-G0 only); mass & power budgets frozen v1 |
| W2 | Bench build | Flight payload and ground station assembled; T1 bench link test started |
| W3 | Software + timestamp core | Bitstream port verified against the Nexys A7 ground twin (identical packets); ground dashboard live; T8 GPS/PPS test |
| W4 | Environmental tests I | T2 thermal test; battery cold load test; fixes loop |
| W5 | Environmental tests II + structure | T3 low-pressure, T4 drop, T5 parachute, T9 cut-down |
| W6 | Field tests | T6 LoRa range test; T7 Iridium end-to-end at the candidate site; site survey finalised; trajectory-prediction workflow practised |
| W7 | Dress rehearsal + regulatory | T10 full rehearsal; NOTAM filed for the flight window; crew roles confirmed; sponsor logos fitted; **Gate G1 flight-readiness review** |
| W8 | **Flight 1 window** | Fly on the first day in the window meeting weather/trajectory criteria; recovery; same-day data reconciliation vs. §3 |
| W9 (buffer) | Analysis + release | If W8 weathered out, W9 is the backup flight week. Otherwise: §3 verdict published, timestamp dataset + chart released, flight episode published, sponsor report sent, Phase 2 partner decision taken with evidence in hand |

---

## 10. Risk register

Low, Medium and High are our judgment. Nobody has measured them. They set the order of the work, and never allow a launch.

| # | Risk | Likelihood / impact | Mitigation (in this plan) | Residual |
|---|------|--------------------|---------------------------|----------|
| R1 | **Payload lost / not recovered** (tracker failure, inaccessible landing) | Medium / High | Two independent trackers + Iridium last-position (§4.1); link proof is measured live on the ground, so the core deliverable survives even a lost payload (§6.5); landing-ellipse prediction and chase pre-positioning (§4.3); abandon-recovery rule prevents injury/trespass | Medium — loss possible, mission proof and story survive it |
| R2 | **Sponsor money does not come, or not enough of it** → project stalls at $0 | Medium / High | Gate G0 makes the stall explicit and costless ($0 spent); descope option (single flight) pre-defined; free work (software, bitstream, content) continues and is itself publishable | Low financial risk by design; schedule risk remains |
| R3 | **Helium costs more than planned, or cannot be had** | Medium / Medium | Two-flight consumables already the largest line; price confirmed in the parts-list document *before* G0 is declared clear; hydrogen switch only via written safety review (§7, Line 1) | Low–Medium |
| R4 | **Link fails at altitude** (antenna pattern null, cold-induced failure, GPS lock loss breaking position-tagged telemetry) | Medium / High | T2/T6/T8 tests target exactly these failure modes; dual independent links (LoRa + Iridium) with independent antennas/batteries where mass allows; antenna placement reviewed for gondola swing/rotation; onboard log preserves the data even if both links fail | Medium — this is the experiment; failure is measured, publishable data, not an invisible loss |
| R5 | Regulatory non-compliance (Part 101 notice/weight, Part 97 misuse, airspace) | Low / High | §6 checklist as a Gate G1 hard item; mass target holds margin under the 6 lb / 12 lb limits; APRS treated as licensed-amateur-only from the start; chart check for military airspace in site selection (§6.4) | Low if the gate is honoured |
| R6 | Phase 2 partner not found / partner withdraws | Medium / Medium | Gate G3: Phase 2 is optional to mission success — Phase 1 alone meets O1–O5; Phase 2 preparation has no money of its own in §7 | Low |
| R7 | Lithium incident (transport, storage, or post-crash damage) | Low / High | §6.5 handling rules; primary lithium cells (no in-field charging); quarantine procedure; LiPo-safe transport kit in Line 8 | Low |
| R8 | Weather scrubs eat the flight window | High / Low | Two-week window (W8 + W9 buffer); consumables budgeted for 2 flights; no sponsor deliverable is promised against a single named date — the series format absorbs slips | Low |
| R9 | Video/documentation gaps (the flight happens but the proof isn't on camera) | Medium / Medium | §11 checkpoints assign a camera/owner to every proof moment; ground dashboard screen is recorded continuously, not just filmed; onboard log is the backup evidence | Low |
| R10 | Scope creep toward a DIY orbital attempt | Low / Very High | §1 scope statement + Gate G3 + §6.3: no motor/propellant/ignition design exists in this project; any such proposal is a new plan requiring new funding, licensing, and the owner's explicit separate approval | Low if gates hold |

**Top 3 risks (summary):** R1 payload loss, R4 link failure at altitude, R2 funding shortfall — in that order of mission consequence. R2 is the only one that can stop the project at $0, which is precisely why it is gated first.

---

## 11. Video documentation checkpoints

Every checkpoint names the shot that *proves* something, not just content for content's sake. Minimum kit: outward payload camera, ground-station screen recording, one ground camera, one phone per crew lead.

| Phase / moment | Required documentation |
|----------------|------------------------|
| Phase 0 — funding | "The deal" episode: the $5,000 challenge, sponsor/payload-slot tally board updated on camera; the honest §1 scope statement delivered to camera (this is the credibility asset) |
| Build (W2–W3) | Time-lapse bench build; the moment the flight FPGA and the Nexys A7 ground twin exchange identical packets (O6/§2.1 proof shot) |
| Tests (W4–W6) | Every §8 test filmed with its pass/fail result stated on camera, including failures and fixes; freezer-test temperature readout in frame; range-test map graphic from logged data |
| Pre-flight (W7–W8) | Checklist run, NOTAM confirmation, trajectory prediction on screen, tracker live-check — filmed as the "no shortcuts" sequence |
| Launch | Multi-angle launch; ground dashboard in frame from T+0; a crew member calls altitude/link milestones aloud for the edit |
| Flight | Continuous ground-station screen recording (the §3 data being born); chase-cam with Starlink backhaul live — the "ground station in the desert" sequence |
| Burst / descent / landing | Payload camera footage as far as its battery lasts, most likely without the burst (`PART_LIMITS.md`, point 5); chase arrival; first-touch of the recovered gondola filmed before anything is opened |
| Post-flight | On-camera opening of the payload and reading of the onboard log; the §3 verdict — full / partial / failure — delivered with the charts on screen, whichever verdict it is; sponsor thank-you with their logo's flight footage |
| Phase 2 (if it proceeds) | Partner introduction and *their* safety organisation on camera; same proof-shot discipline as Flight 1 |

**Documentation rule:** if a §3 criterion is claimed met in a video, the underlying log/chart must be published (description link / community post) with that video. Claims without data are not published — that rule is itself part of the channel's brand.

---

## 12. What this plan deliberately does not do

- No purchases, orders, or deposits (Gate G0).
- No sponsor outreach, payload-slot sales, or partner contact — those are separate documents/actions requiring their own go-ahead.
- §7 only adds up the groups of the parts list. The prices and their sources live in PARTS_LIST.md.
- No rocket motor, propellant, or ignition-system design (§6.3).
- No orbital flight claim, to sponsors or viewers, at any point (§1).

---

*End of plan v1. Companion documents (separate): priced parts list; sponsor + payload-slot package; Phase 2 partner shortlist.*
