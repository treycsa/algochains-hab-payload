# One flipped bit: what it does to our clock data, and how often

Cosmic radiation can flip a bit in a chip. This asks three questions about the timestamp core. Which flips give a wrong number in a packet with a good checksum? Who would notice? How often does it happen on a balloon and in orbit?

**Status:** simulation and calculation. No chip was irradiated. The core is the one that flies. `firmware/timestamp/sim/upset.py` makes every number in sections 1 and 2, and `upset.py --rates` those in section 3. `config_upset.py` next to it makes the shares in section 6.

## In short

- On a balloon flight this is rare: about **one flight in 1,800** has a flip anywhere in the FPGA [estimated], or one in 180 with ten times as many particles. Most of those do no harm. Nothing has to change for flight 1.
- Nearly all of that is the FPGA's **configuration**, about 2,300 times as many bits as the core's registers. The proof does not cover a flip there. Section 6 tries them on the finished file: 88% do nothing, 1.6% give wrong numbers, and 10% are not known.
- A flip in a register spoils **at most one clock reading** in the simulation. That one can look real: up to 341 ppm wrong between two packets, and the ground programs believe anything up to 500 ppm.
- Checks 1 and 3 are built in the ground record summary; check 1 is also used by the flight scorer. Check 2, the comparison
  with neighboring seconds, is still proposed; its limit waits for bench test T2.
- In orbit, flips are a normal event to plan for.

## 1. What a flip does [simulated]

Each of the core's 360 register bits was flipped at 24 random moments, 8,640 flips in all: 12 moments between two packets and 12 while a packet was sent. The board sends for 0.17% of the time, so the first group is what would nearly always happen.

| Register | Bits | Flip between two packets | Flip while a packet is sent |
|---|---|---|---|
| `ticks`, the counter | 48 | One wrong interval. The count stays wrong until the next reset | The same |
| `last_pps`, count at the last pulse | 48 | One wrong interval | The same |
| `have_pps` | 1 | One packet says that it has no interval | The same |
| `seq`, packet number | 32 | Numbers stay wrong until the next reset | The same |
| `quiet`, time without a pulse | 32 | Nothing, or one extra heartbeat, marked as such | The same. The heartbeat can be dropped |
| `sync`, `pps_q`, pulse input | 3 | Nothing, or one false pulse and one short interval | One short interval, with the "dropped" mark |
| `dropped` | 1 | One false "dropped" mark | The same |
| `shift`, packet being sent | 144 | Nothing | **Wrong number in that packet, with a good checksum**, if the bit is not sent yet |
| `left`, `crc`, `frame`, `bits`, `div` | 51 | Nothing | Nothing, or that packet is lost |

The core works out the checksum while it sends. So the checksum guards the wire, not the packet while it waits inside the FPGA.

This agrees with the proof in `firmware/timestamp/formal`: the core went on by itself after every flip.

## 2. Who would notice

**The flight program:** nobody. It looks at the checksum and at silence. That is right for its job, because a reset would not bring the reading back.

**The ground programs** take an interval for a clock reading if it is within 500 ppm of a whole number of seconds. These flips pass:

| Bits | Error in the one reading | Check described in section 4 |
|---|---|---|
| `ticks` 0 to 3 | 0.08 to 0.67 ppm | **No.** Nobody would notice |
| `ticks` 4 to 12 | 1.3 to 341 ppm | Proposed check 2 |
| `ticks` 31 | About 240 ppm, and 179 s are added to the time | Proposed check 2 |
| `last_pps` 0 to 12 and 31 | 0.08 to 341 ppm | Yes, check 1 |
| The interval inside `shift`, same bits, while sending | 0.08 to 341 ppm | Yes, check 1 |
| `sync` and `pps_q` while sending | Up to 500 ppm short | Proposed check 2 |

That is 324 of 4,320 flips between two packets, or 7.5%. All other wrong intervals are far from whole seconds and are counted as odd.

**Two more that mislead:**

- **A flip in `seq`** looks like lost packets. Before check 3 was built, a made-up flight of 13,320 packets in which bit 20 flips once made
  `ground/stats.py` report 1,048,576 lost and 1.3% delivered, although every packet arrived.
- **A wrong count inside `shift`** leaves the interval right. Check 1 now compares the two and finds all 288 cases in this
  simulation.

The effect on the marks of `ground/score.py` is covered by `ground/test_score.py`.

## 3. How often [estimated]

**No measured figure for this chip was found.** Web searches for a radiation test of an iCE40 turned up none. There may be one that they missed. The numbers below borrow from other chips.

| Input | Value | Basis |
|---|---|---|
| Chance for one bit | 1.26 × 10⁻¹⁴ cm² | Measured by AMD on its Virtex-6, 40 nm like ours but another design, [UG116](https://docs.amd.com/r/en-US/ug116/SEU-and-Soft-Error-Rate-Measurements). AMD's other families from 90 to 28 nm lie between 0.57 and 2.4 × 10⁻¹⁴. Used for registers too, for want of a figure |
| Neutrons above 10 MeV | 4 per cm² and second | At about 18 km, where they are most, [a thesis on avionics](https://scispace.com/pdf/atmospheric-radiation-effects-study-on-avionics-an-analysis-2ukgd5m30o.pdf). Used for the whole flight. Above that height neutrons get fewer, protons and heavier particles more |
| Allowance for those | 10 times | Our guess |
| Register bits | 360 | The source |
| Configuration bits | 832,720 | All bits of our 104,090-byte file for the flight FPGA. A little too many |
| Flight | 3.7 h | Simulated flight |

| Flip in | Expected in one flight | One flight in | With the allowance, one in |
|---|---|---|---|
| Registers | 2.4 × 10⁻⁷ | 4,100,000 | 410,000 |
| Configuration | 5.6 × 10⁻⁴ | 1,800 | 180 |

Most flips in the configuration do no harm, because the design uses few of those bits. AMD gives about 5% as typical for its chips. Section 6 looks at ours. One that does can do anything: stop the packets, or let them go on with wrong numbers. Stopped packets end in a power cut by the logger after 30 s, and the FPGA then loads a fresh copy from its flash chip. Packets with wrong numbers and good checksums get no reset.

**In orbit:** a [Sandia proton test](https://www.osti.gov/servlets/purl/1641040) of a Zynq UltraScale+ RFSoC calculated one flip in its 202 million configuration bits every 41.6 days, at 550 km and 45° with 2.5 mm of aluminium. Heavy ions do not seem to be in it. **One hour of our design on such a chip in that orbit would then see a flip somewhere in the chip about once in 1,000 tries**, and far fewer in the small part that our design fills. For our own satellite with an iCE40 there is no basis for a number yet, only for this: it runs for months, not hours, and its 40 nm cells were about 50 times easier to flip than 16 nm ones in AMD's neutron tests.

## 4. Ground checks

For the ground programs:

1. **Built: compare count and interval.** Between two packets with consecutive numbers, the first from a pulse and the second
   without flags, the counts must differ by exactly the second's interval. After a heartbeat the rule does not apply, because
   an interval runs from the last pulse. If not, use neither. `stats.doubted()` applies it to the ground record summary and
   `score.Flight.samples()` applies it to the flight scorer.
2. **Proposed: compare each reading with its neighbours.** One that is more than 1 ppm from both the second before and the
   second after is marked, not used. The limit is a guess until the crystal has been measured in the cold (T2).
3. **Built: do not count a jump in the numbers as loss** if the count shows that only one second went by. `stats.joined()`
   applies this to the ground record summary.

For a design that goes to orbit, not for flight 1:

4. Load the FPGA again at a fixed interval, since a flip in the configuration stays until then.
5. Take the checksum over the numbers when they are latched, or keep the counter three times and vote.

## 5. Limits

- A flip was made at a clock edge, one bit at a time. Real particles can flip neighbours together, or send a short pulse through the logic.
- The simulation shortens the second between two pulses to 3,000 clocks and moves the counter on by the rest. Moments in the last 3 ms before a pulse are left out: a heartbeat or a broken packet started then can cost that pulse its packet.
- Sections 1 and 2 use the source, not the finished file. The tools can store a register in another way.
- Latch-up, a short circuit inside the chip set off by a particle, is not looked at. Only a power cut ends it.
- The random moments are the same on every run. Others would shift the counts a little.

## 6. A flip in the configuration [simulated]

`firmware/timestamp/sim/config_upset.py` takes the finished file for the flight FPGA, flips one bit of it, turns the result back into logic with icestorm's description of the chip, and runs that logic through five pulses and one heartbeat.

**All shares here are of the 676,224 bits that set up the chip's tiles**, used by this design or not. The contents of the memory blocks, which the design does not use, are left out. The first step looks at every one of these bits:

| The bit | Bits | Share |
|---|---|---|
| Cannot reach the output wire to the logger | 577,994 | 85.5% |
| Changes the logic in front of it | 35,813 | 5.3% |
| **Not known:** the chip description does not say what the bit is for | 49,278 | 7.3% |
| **Not known:** connects a second output to a wire in use | 6,003 | 0.9% |
| **Not known:** clock buffers | 4,975 | 0.7% |
| **Not known:** pin and PLL settings | 2,064 | 0.3% |
| **Not known:** a setting that the chip description does not list | 97 | 0.01% |

Of the 35,813, a random sample of 8,000 was simulated:

| What comes out | Flips | Share of the 8,000 (95% range) |
|---|---|---|
| The same packets | 3,402 | 42.5% (41.4 to 43.6) |
| Wrong numbers, but no wrong clock reading that the ground programs would believe | 1,951 | 24.4% (23.5 to 25.3) |
| Wrong clock readings that look real, and check 1 finds them | 415 | 5.2% (4.7 to 5.7) |
| Wrong clock readings that look real, and check 1 misses them in this short run | 20 | 0.2% (0.2 to 0.4) |
| No packets at all, so the logger cuts the power | 756 | 9.4% (8.8 to 10.1) |
| Fewer packets, and no wrong number | 116 | 1.4% (1.2 to 1.7) |
| **Not known:** depends on a wire that nothing drives, another clock, or logic that never settles | 1,340 | 16.8% (15.9 to 17.6) |

Both steps together, with the rates of section 3:

| A flip in the configuration | Share of all bits | Expected once in |
|---|---|---|
| Does nothing to the packets | 87.7% | |
| Wrong numbers in packets with a good checksum | 1.6% | 140,000 flights |
| of which wrong clock readings that look real | 0.3% | 760,000 flights |
| No packets, until the logger cuts the power | 0.5% | 440,000 flights |
| Fewer packets | 0.1% | 2,900,000 flights |
| Not known | 10.1% | 22,000 flights |
| **At worst, if everything not known does harm** | **12.3%** | **18,000 flights** |

With ten times as many particles, the worst case is once in 1,800 flights. It does not count what the last paragraph leaves out. The rates are estimates borrowed from another chip. The shares do not depend on them.

**What it means:**

- For flight 1 nothing has to change.
- For orbit, silence is the smaller part. About three times as many flips let packets go on with wrong numbers as stop them, and the logger's reset sees only silence. That is the case for proposal 4, loading the FPGA again at a fixed interval.
- Unlike a flip in a register, the fault stays until the FPGA is loaded again.

**How it was checked:** without a flip, the simulated file gives the six right packets. 100 random flips, 40 that change the logic and 60 that should do nothing, were also run by a second route: icestorm's own `icebox_vlog` and the Verilog simulator iverilog. 99 gave identical packets. The other one switches a second pin on, and that route could not compile it.

**What it leaves out:** the flip is there from power-on, not from the middle of a flight. Five pulses do not try every state of the counters, so some of the flips that did nothing may do something later. Delays are not simulated: a longer path could be too slow. Unused logic cells are taken to give 0. A wire that nothing drives was tried as 0 and as 1, and is not known if that made a difference.
