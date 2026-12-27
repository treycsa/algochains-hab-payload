#!/bin/sh
# Compile the flight program for the OpenLog Artemis. Needs arduino-cli with
# SparkFun:apollo3@2.2.1, SdFat@2.1.2 and "SparkFun BME280".
# With --satellite first, it can send paid messages through the satellite modem.
set -e
cd "$(dirname "$0")"
SATELLITE=0
if [ "$1" = --satellite ]; then SATELLITE=1; shift; fi
rm -f build/flight/*; mkdir -p build/flight
cp flight/flight.ino supervisor.c supervisor.h beacon.c beacon.h motion.c motion.h probe.c probe.h satellite.c satellite.h build/flight/
# The files can have Windows line ends. Then the end of the line is not right after the 0.
sed -i.bak "s/^#define SATELLITE 0[[:space:]]*$/#define SATELLITE $SATELLITE/" build/flight/flight.ino && rm build/flight/flight.ino.bak
grep -q "^#define SATELLITE $SATELLITE" build/flight/flight.ino || { echo "SATELLITE was not set to $SATELLITE"; exit 1; }
arduino-cli compile --fqbn SparkFun:apollo3:sfe_artemis_atp --warnings all --output-dir build "$@" build/flight
