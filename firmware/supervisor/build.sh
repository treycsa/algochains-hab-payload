#!/bin/sh
# Compile the flight program for the OpenLog Artemis. Needs arduino-cli and python3.
# With --satellite first, it can send paid messages through the satellite modem.
set -e
cd "$(dirname "$0")"
SATELLITE=0 WITH=
if [ "$1" = --satellite ]; then SATELLITE=1 WITH=$1; shift; fi
# sim/ imitates these versions. Others may do something else, so the tests would say nothing about them.
have() { arduino-cli "$1" list | grep -q "^$2  *$3 " || { echo "needs $2 $3"; exit 1; }; }
have core SparkFun:apollo3 2.2.1
have lib SdFat 2.1.2
have lib "SparkFun BME280" 2.0.11
NUMBER=$(python3 number.py $WITH)
rm -f build/flight/*; mkdir -p build/flight
cp flight/flight.ino supervisor.c supervisor.h beacon.c beacon.h seal.c seal.h motion.c motion.h probe.c probe.h satellite.c satellite.h build/flight/
# The files can have Windows line ends. Then the end of the line is not right after the 0.
sed -i.bak -e "s/^#define SATELLITE 0[[:space:]]*$/#define SATELLITE $SATELLITE/" -e "s/^#define PROGRAM \"0*\"/#define PROGRAM \"$NUMBER\"/" \
  build/flight/flight.ino && rm build/flight/flight.ino.bak
grep -q "^#define SATELLITE $SATELLITE" build/flight/flight.ino || { echo "SATELLITE was not set to $SATELLITE"; exit 1; }
grep -q "^#define PROGRAM \"$NUMBER\"" build/flight/flight.ino || { echo "the program did not get its number"; exit 1; }
arduino-cli compile --fqbn SparkFun:apollo3:sfe_artemis_atp --warnings all --output-dir build "$@" build/flight
echo "Program $NUMBER"
