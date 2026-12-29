# What big space programs do, and what of it costs nothing

Written 2026-12-27. **Nothing has been bought, built or flown.** Large launch programs have habits that need no money, only time, free tools and a computer. This page lists them, says where to find ours, and what each one still lacks. A program that passed its tests is not a payload that has flown.

## Before the launch

| The habit | Ours | Still missing |
|---|---|---|
| **Fly exactly what was tested** | The logger writes the number of its program to the memory card at each start, and a test counts only with the right number ([BENCH_TESTS.md](BENCH_TESTS.md)). The FPGA build takes its finished file apart and proves that it has the logic of the source | No program has run on a board. Only [AS_BUILT.md](AS_BUILT.md) says which file the FPGA loads, the beacon does not |
| **Test after every change** | `check.py` runs every test that the computer can run and names the others, here before a change is published and on GitHub's free computers after it. `check.py --addresses` runs selected C tests again under AddressSanitizer, which catches some accesses outside their memory | No real part takes part in these tests |
| **Prove what tests cannot cover** | A solver shows that the timing core is right for every possible input, for ever: `firmware/timestamp/formal/` | Only this core is proved. A bit that radiation flips in the FPGA's configuration can still do anything |
| **Break it on purpose** | Mistakes are planted in our own programs, one at a time, and a test has to notice each. The flight program flies on a computer with every fault in a long list: `firmware/supervisor/sim/fly.py --all`. Radiation can flip a bit, so in simulation each of the 360 register bits of the FPGA's timing core was flipped at 24 moments: [RADIATION.md](RADIATION.md) | Only faults that somebody thought of. Nobody has pulled a real plug yet |
| **Test it as it will fly** | [BENCH_TESTS.md](BENCH_TESTS.md): whole payload in dry ice for as long as a flight, drops with the full load, both links over distance. A table there names every difference between our tests and the flight, and what it could hide | None of T1 to T10 has been run |
| **Match each requirement to a test** | [REQUIREMENTS_TRACE.md](REQUIREMENTS_TRACE.md) also counts those that have none | Every test with real parts |
| **List what can fail, before it does** | [FAILURE_MODES.md](FAILURE_MODES.md), with the parts that exist only once | Its first section names what to fix first |
| **Carry two of what must not fail** | Two cut-downs, two radio paths, and a tracker with a battery of its own | There is one logger, one main battery and one parachute. The two cut-downs share one ring, and only T9 can show that neither holds the other back. The long-range radio is planned, but the flight program cannot send with it yet |
| **Keep a margin, and write it down** | Lift, landing speed, power, heat, radio signal, rated limits of the parts: each has a page in `docs/` | All of it is calculated. Nothing is weighed or measured |
| **Have a replacement ready** | The FPGA's core also builds for a second board, with a proof that the finished file has the logic of the source: [UPDUINO_PORT.md](UPDUINO_PORT.md) | It has run on no board, and there is nothing on the shelf |
| **Let someone else look for the mistakes** | Someone who did not write it tries to break each larger program before it is published | No review by a person who has flown a balloon is recorded in this folder |
| **Know who is speaking** | As long as the payload has a whole key in its memory, each beacon with version 01 and a right checksum gets a seal. Every other beacon goes out without one. The key exists for one flight, and with it the ground tells our beacons from somebody else's: `ground/seal.py` | A beacon without a seal proves nothing, and a seal does not help against somebody who drowns our signal in noise |
| **Rehearse the whole day** | T10 in [BENCH_TESTS.md](BENCH_TESTS.md): real crew, real list, no balloon let go. `ground/simulate_flight.py` makes the files of a whole made-up flight for the ground programs | T10. A rehearsal of whole missions on one computer is in work |
| **Read what others learned** | Rules for people, wind, search and evidence come from public handbooks of NASA, the FAA, the Coast Guard, the Weather Service and the Park Service. Each page names its source, and says where a number is our own | Nobody of us has learned it at a launch |

## On the day

| The habit | Ours | Still missing |
|---|---|---|
| **A countdown that nobody overrules** | `ground/countdown.py` asks each item, measures what it can by itself, and has no way around a no-go | It was never used at a launch. Today it would say no-go, for the reason two lines below |
| **Anybody may stop it** | A stop list that is read aloud before the fill. Whoever sees something on it calls STOP, and nobody asks why until it is done | T10, where a helper calls it without warning |
| **Always a way to end the flight** | Two cut-downs, each with its own cells, wire and trigger | They free the payload, not the sky. The rule also asks for two ways to end the flight of the balloon itself, and none is chosen: [CUTDOWN_PART101_STUDY.md](CUTDOWN_PART101_STUDY.md) |
| **Respect the airspace** | The countdown asks for the notice to the FAA, clouds, sight, wind, daylight and the forecast drift | The open points of that study, and the permission for a radio |
| **One screen that says what is wrong** | `ground/dashboard.py` tells the crew in plain words what is wrong and what to do | It has never shown a real beacon |
| **A webcast that hides nothing** | A second page for the camera. When nothing is heard, it says so. It shows no places, only how far away the payload is and in which direction | It has never been filmed at a launch |
| **Know where it comes down** | `ground/predict.py` estimates the landing place from the wind that the balloon met on its way up, checked on real flights of another group | Our own balloon, box and parachute |
| **A flight recorder** | Every reading goes to the memory card, every packet to the log of the station that heard it. Each decision on the ground goes into a record that shows later changes | A real flight |

## After it

| The habit | Ours | Still missing |
|---|---|---|
| **Fix the marks before the flight** | Section 3 of [MISSION_PLAN.md](MISSION_PLAN.md) says what counts as success. `ground/score.py` judges by it, and calls "not measured" what was not measured | It has scored only made-up flights |
| **Publish the result, good or bad** | The plan promises it, with the data | A result |
| **Learn from every failure** | A repaired mistake leaves a test behind that fails without the repair. [AFTER_FLIGHT.md](AFTER_FLIGHT.md) does the same for a flight | A flight |
| **Compare what was calculated with what was measured** | Our figures for climb, burst and drift were compared with past flights of other groups. What we expect of our own is written down the evening before | The table in AFTER_FLIGHT.md is empty |
| **Write down what was really built** | [AS_BUILT.md](AS_BUILT.md) | The form is empty |
| **Fly it again** | Box, boards and parachute come back. AFTER_FLIGHT.md says what has to be done before they may fly again | T5 has to show first that it lands gently |

## What we do not copy

- **Learning by losing hardware.** A large program can lose a test vehicle and build the next one. Here one lost payload may be the end. So things break in this order: on the computer, then single parts on the bench, then the whole payload in dry ice, and never for the first time in the air.
- **Probabilities of failure.** They come from many flights. We have none, so the failure table says how much each guard has shown, and not how likely a failure is.
- **Pressure to launch.** No launch window closes on us. A no-go costs a weekend.

## What it runs on

A laptop, Python's standard library, a C compiler, [yosys](https://github.com/YosysHQ/yosys), [nextpnr](https://github.com/YosysHQ/nextpnr), [icestorm](https://github.com/YosysHQ/icestorm), arduino-cli and GitHub's free runner. No paid service. Only the simulation of the timing core needs AMD's Vivado, in its free edition.
