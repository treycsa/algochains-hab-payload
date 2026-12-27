#!/bin/sh
# Compile the flight program for the OpenLog Artemis. Needs arduino-cli with
# SparkFun:apollo3@2.2.1, SdFat@2.1.2 and "SparkFun BME280".
set -e
cd "$(dirname "$0")"
rm -f build/flight/*; mkdir -p build/flight
cp flight/flight.ino supervisor.c supervisor.h beacon.c beacon.h build/flight/
arduino-cli compile --fqbn SparkFun:apollo3:sfe_artemis_atp --warnings all --output-dir build "$@" build/flight
