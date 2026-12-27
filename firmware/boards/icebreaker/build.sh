#!/bin/sh
# Builds the file for the iCEBreaker, or for the board named: build.sh upduino
# Needs yosys, nextpnr-ice40 and icestorm. Writes build/; does not touch a board.
# build/flight.bin exists only if every step went well.
set -e
board=${1:-icebreaker}
cd "$(dirname "$0")/../$board"
mkdir -p build
rm -f build/flight.bin build/top*.asc
yosys -q -l build/yosys.log -p "read_verilog top.v ../../timestamp/rtl/timestamp_core.v; synth_ice40 -dsp -top top_$board -json build/top.json; stat; write_verilog -noattr build/netlist.v"
pids=
for seed in ${SEEDS:-1 2 3}; do
    nextpnr-ice40 --up5k --package sg48 --seed "$seed" --freq 12 --json build/top.json \
        --pcf "$board.pcf" --asc "build/top$seed.asc" --log "build/pnr$seed.log" --quiet &
    pids="$pids $!"
done
for pid in $pids; do wait "$pid"; done
for seed in ${SEEDS:-1 2 3}; do
    grep "Max frequency" "build/pnr$seed.log" | tail -1
done
grep -A12 "Device utilisation" build/pnr1.log
CHIPDB=${CHIPDB:-$(find -L "$(dirname "$(command -v icetime)")/../share" -name chipdb-5k.txt 2>/dev/null | head -1)}
icetime -C "$CHIPDB" -d up5k -P sg48 -p "$board.pcf" -c 12 build/top1.asc > build/time.log || { tail -1 build/time.log; exit 1; }
grep -E "Total path|PASS" build/time.log
icepack build/top1.asc build/unproved.bin

# Take the finished file apart again and prove that its logic does the same as the Verilog source, for every input and for
# ever. All registers start at zero, as they do in this chip. This does not see delays (icetime checked them), the settings
# of the pins such as the pull-up, the clock buffers, or a wrong pin number in the .pcf file.
iceunpack build/unproved.bin build/flight.asc
sed -n 's/^set_io \(-pullup yes \)*/set_io /p' "$board.pcf" > build/pins.pcf
icebox_vlog -s -d sg48 -p build/pins.pcf build/flight.asc > build/flight.v
if grep "always @" build/flight.v | grep -v "@(posedge CLK)"; then echo "another clock"; exit 1; fi
gates() {
    yosys -q -w "undriven bit" -p "read_verilog $2; hierarchy -top $1; proc; flatten; opt_clean; setundef -init -zero; async2sync; dffunmap; techmap; simplemap; aigmap; opt_clean; write_aiger -zinit -symbols build/$1.aig"
}
gates "top_$board" "top.v ../../timestamp/rtl/timestamp_core.v"
gates chip build/flight.v
echo "Comparing the finished file with the source. This takes about 10 s if they are the same. If it takes much longer, they probably differ."
yosys-abc -c "dsec -T 120 build/top_$board.aig build/chip.aig" > build/equal.log
grep "Networks are equivalent" build/equal.log || { echo "NOT PROVED: the file may differ from the source. See build/equal.log"; exit 1; }
mv build/unproved.bin build/flight.bin
