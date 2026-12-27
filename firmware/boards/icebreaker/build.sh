#!/bin/sh
# Needs yosys, nextpnr-ice40 and icestorm. Writes build/; does not touch a board.
set -e
cd "$(dirname "$0")"
mkdir -p build
yosys -q -l build/yosys.log -p "read_verilog top.v ../../timestamp/rtl/timestamp_core.v; synth_ice40 -dsp -top top_icebreaker -json build/top.json; stat; write_verilog -noattr build/netlist.v"
for seed in ${SEEDS:-1 2 3}; do
    nextpnr-ice40 --up5k --package sg48 --seed "$seed" --freq 12 --json build/top.json \
        --pcf icebreaker.pcf --asc "build/top$seed.asc" --log "build/pnr$seed.log" --quiet &
done
wait
for seed in ${SEEDS:-1 2 3}; do
    grep "Max frequency" "build/pnr$seed.log" | tail -1
done
grep -A12 "Device utilisation" build/pnr1.log
CHIPDB=${CHIPDB:-$(find -L "$(dirname "$(command -v icetime)")/../share" -name chipdb-5k.txt 2>/dev/null | head -1)}
icetime -C "$CHIPDB" -d up5k -P sg48 -p icebreaker.pcf -c 12 build/top1.asc | grep -E "Total path|PASS|FAIL"
icepack build/top1.asc build/flight.bin
