# Public flight-software stack vetting, 2026-12-30

Study for the rocket seat (Tyler's request: what public tools from NASA and peer agencies actually help the legit rocket and space program). Five public, official open-source items were assessed for Rockoon (high-altitude balloon, 30–35 km) and its satellite follow-on. Pattern-only until vetted: nothing was installed on the build box, nothing was downloaded into the payload, and no private or leaked material was used. Sources are public project pages and repository metadata read on 2026-12-30.

Verdicts mean:
- **adopt-for-parts**: use selected modules, definitions or workflows in the satellite follow-on (after a prototype trial); no wholesale adoption.
- **reference-only**: useful as a design reference or test pattern; not flown or vendored now.
- **skip**: adds nothing this program needs now.

## Summary

| Item | License | Verdict | Short reason |
|---|---|---|---|
| NASA cFS (Core Flight System) | Apache-2.0 | reference-only | Proven flight-software architecture, but the open bundle is a demo framework for Linux/RTEMS, not a payload for our Arduino + FPGA balloon; revisit for a satellite processor |
| NASA NOS3 (NASA Operational Simulator for Space Systems) | NASA Open Source Agreement 1.3 | reference-only | Full spacecraft + hardware simulator tied to the cFS/42/Yamcs stack; useful pattern for satellite integration testing, not needed for the balloon |
| Basilisk (AVS Lab) | ISC | adopt-for-parts | 6-DOF astrodynamics, sensors and actuators for the satellite follow-on; our balloon tools are atmosphere-specific |
| NASA GMAT (General Mission Analysis Tool) | Apache-2.0 | adopt-for-parts | Mission design, orbit and trajectory optimisation for the satellite follow-on; we have no orbital mission-design tool |
| NASA CEA (Chemical Equilibrium with Applications) | Apache-2.0 | skip | Rocket/combustion thermodynamics; no propulsion on Rockoon or the current satellite plan; keep on the shelf for a future propulsion study |

## 1. NASA cFS (Core Flight System)

- **Official source:** https://github.com/nasa/cFS (project site: https://cfs.gsfc.nasa.gov)
- **License:** Apache License 2.0 (repository metadata and README, 2026-12-30).
- **What it would do that we do not have:** a modular flight-software architecture with a software bus, scheduler, telemetry/command services, housekeeping, limit checking, health-and-safety, stored commands and file management. Our balloon payload uses a single Arduino supervisor and an FPGA timestamp core; the satellite follow-on would otherwise need such a framework written from scratch.
- **Verdict: reference-only.**
- **Evidence line:** the README says this is the open-source demo bundle ("It should not be flown as is") and a flight distribution (Gov version) is separate; it builds with Make, CMake, GCC and Git on Linux/RTEMS targets, which our balloon computer does not run.

## 2. NASA NOS3 (NASA Operational Simulator for Space Systems)

- **Official source:** https://github.com/nasa/nos3
- **License:** NASA Open Source Agreement 1.3 (LICENSE, Government Agency Original Software Designation GSC-17737-1).
- **What it would do that we do not have:** a full spacecraft and hardware-in-the-loop simulator around cFS, 42, OpenC3 and Yamcs, for integration testing of flight software against simulated components. Our `firmware/supervisor/sim/fly.py` and `check.py` cover the balloon supervisor on a computer, not a spacecraft avionics bus.
- **Verdict: reference-only.**
- **Evidence line:** repository description is "NASA Operational Simulator for Space Systems"; its topics name cFS, 42, OpenC3, Yamcs and F Prime, and its LICENSE is NOSA 1.3 for GSC-17737-1. Worth revisiting when a satellite bus and its software exist.

## 3. Basilisk (AVS Lab, University of Colorado)

- **Official source:** https://github.com/AVSLab/basilisk (documentation: https://avslab.github.io/basilisk/)
- **License:** ISC License (repository metadata, 2026-12-30).
- **What it would do that we do not have:** spacecraft astrodynamics and attitude simulation (6-DOF dynamics, orbit, sensors, actuators, Python/C++ modules). Our current models are balloon-specific (heat balance, climb/burst/landing, wind drift) and do not give satellite attitude, sensor or actuator dynamics.
- **Verdict: adopt-for-parts.**
- **Evidence line:** repository description is "Astrodynamics simulation framework" (C/C++, Python bindings); the project's topic list names astrodynamics, control, dynamics, guidance, simulation and spacecraft. Use selected modules via a satellite-follow-on prototype, not for the balloon flight software.

## 4. NASA GMAT (General Mission Analysis Tool)

- **Official source:** https://github.com/nasa/GMAT (documentation: https://gmat.atlassian.net/wiki/spaces/GW/)
- **License:** Apache License 2.0 (repository metadata, 2026-12-30).
- **What it would do that we do not have:** orbital mission design, trajectory and manoeuvre optimisation, orbit determination and navigation, scriptable for repeatable studies. Our ground-side tools predict balloon drift and landing from wind; they have no orbital mechanics, ground-track planning or manoeuvre design.
- **Verdict: adopt-for-parts.**
- **Evidence line:** repository description calls GMAT an "open source software system for space mission design, optimization, and navigation" covering LEO to lunar and deep space; repository metadata lists Apache-2.0. Adopt as a satellite-follow-on study tool; the balloon does not use it.

## 5. NASA CEA (Chemical Equilibrium with Applications)

- **Official source:** https://github.com/nasa/cea (documentation: https://nasa.github.io/cea/)
- **License:** Apache License 2.0 (repository metadata, 2026-12-30). The earlier NASA software record is LEW-17687-1 (Chemical Equilibrium Applications) and the modern re-implementation is LEW-20586-1.
- **What it would do that we do not have:** equilibrium composition and thermodynamic/transport properties of mixtures (over 2,000 species in the database), theoretical rocket performance, detonation and shock-tube parameters. Rockoon is a zero-pressure latex balloon with no combustion or propulsion, and the current satellite plan has no propulsion either.
- **Verdict: skip.**
- **Evidence line:** the project documentation says CEA "enables the rapid solution of chemical equilibrium problems ... theoretical rocket performance, Chapman-Jouguet detonation characteristics, and shock-tube parameters"; our design has no engine or propellant to analyse. Keep it on the shelf only if a propulsion study starts.

## Sources read (2026-12-30)

- https://github.com/nasa/cFS and its README (https://raw.githubusercontent.com/nasa/cFS/main/README.md); GitHub repository metadata.
- https://github.com/nasa/nos3 and its LICENSE (https://raw.githubusercontent.com/nasa/nos3/main/LICENSE); GitHub repository metadata.
- https://github.com/AVSLab/basilisk and https://avslab.github.io/basilisk/; GitHub repository metadata.
- https://github.com/nasa/GMAT; GitHub repository metadata.
- https://github.com/nasa/cea and https://nasa.github.io/cea/; GitHub repository metadata; NASA software records LEW-17687-1 and LEW-20586-1.

Nothing was installed and no package was added to any machine for this study.
