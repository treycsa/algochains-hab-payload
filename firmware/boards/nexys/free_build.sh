#!/bin/sh
# Builds the ground twin's file with free tools only, takes the finished file apart again, and proves that its logic does
# the same as the Verilog source. Does not touch a board. The maker's own way is build.tcl.
#   sh free_build.sh TOOLS_FOLDER
# Needs Linux on x86-64, yosys, curl, git and python3 with venv. The first run downloads about 0.6 GB into TOOLS_FOLDER and
# needs about 6 GB there. It never deletes anything in that folder. See docs/TWIN_BUILD.md.
set -e
[ -n "$1" ] || { echo "usage: free_build.sh TOOLS_FOLDER"; exit 2; }
mkdir -p "$1"
T=$(cd "$1" && pwd)
cd "$(dirname "$0")"
part=xc7a100tcsg324-1

get() {  # folder, address, sha256
    [ -e "$T/$1/done" ] && return
    mkdir -p "$T/$1"
    curl -fsSL --retry 3 -o "$T/$1.tar.bz2" "$2"
    echo "$3  $T/$1.tar.bz2" | sha256sum --check --quiet
    tar -xjf "$T/$1.tar.bz2" -C "$T/$1"
    touch "$T/$1/done"
}
source_of() {  # folder, address, commit
    [ -e "$T/$1/done" ] && return
    git init -q "$T/$1"
    git -C "$T/$1" fetch -q --depth 1 "$2" "$3"
    git -C "$T/$1" checkout -q FETCH_HEAD
    touch "$T/$1/done"
}
conda=https://conda.anaconda.org
get nextpnr $conda/litex-hub/linux-64/nextpnr-xilinx-v0.0_2841_gcd8b15db-20220221_020327_py37.tar.bz2 55b55a4171424a78705b6601c02897543c230fbb3b78e1c452f5840a5ab69112
get xray $conda/litex-hub/linux-64/prjxray-tools-0.1_3252_gc6f57643-20240223_100318.tar.bz2 17b2af19f16e845329261f34c4aedf213551c1b9be62c89653c8772d346721bf
get chip $conda/litex-hub/linux-64/prjxray-db-0.0_257_g0a0adde-20240223_100318.tar.bz2 ab3da4834b0c906f5cc4d5cb81c169063b201eb2ce2b01cc6d0b61d88119e797
get mamba $conda/conda-forge/linux-64/micromamba-2.9.0-0.tar.bz2 8761c382127e6363bd9e0a2451aa3ef90d071a79133f736e2f759a3bf13040dd
source_of prjxray https://github.com/f4pga/prjxray c9f02d8576042325425824647ab5555b1bc77833
source_of fasm2bels https://github.com/chipsalliance/f4pga-xc-fasm2bels bafbcd8727e0807d6a620d1cf5dd151111c4a322
source_of rr https://github.com/chipsalliance/f4pga-rr-graph b8f0ebb6fd9842ae8bb7ff51a0adc5f76a853802
source_of interchange https://github.com/chipsalliance/python-fpga-interchange 04a02101d1f7f03a2d33716192fb478e1e8605af
if [ ! -e "$T/old/done" ]; then  # the libraries of 2020 that nextpnr-xilinx was built with
    MAMBA_ROOT_PREFIX="$T/mamba/root" "$T/mamba/bin/micromamba" create -y -q -p "$T/old" --override-channels \
        -c https://repo.anaconda.com/pkgs/main python=3.7 libboost=1.73 py-boost=1.73
    touch "$T/old/done"
fi
if [ ! -e "$T/venv/done" ]; then
    python3 -m venv "$T/venv"
    "$T/venv/bin/pip" -q install fasm==0.0.2.post88 intervaltree==3.2.1 simplejson==4.3.0 pyjson5==2.1.0 PyYAML==6.0.5 numpy==2.5.5 \
        progressbar2==4.7.1 pycapnp==2.3.0 lxml==6.2.1 SQLAlchemy==2.1.10 python-sat==1.9.dev28 rapidyaml==0.15.2 setuptools==79.0.1
    touch "$T/venv/done"
fi
db=$T/chip/share/symbiflow/prjxray-db/artix7
python=$T/venv/bin/python
export PYTHONPATH="$T/prjxray:$T/fasm2bels:$T/rr:$T/interchange" PYTHONWARNINGS=ignore

mkdir -p build
rm -f build/twin.bit build/unproved.bit
yosys -q -l build/yosys.log -p "read_verilog top.v ../../timestamp/rtl/timestamp_core.v; synth_xilinx -flatten -abc9 -nobram -arch xc7 -top top_nexys; write_json build/top.json"
for seed in 3 2 1; do  # the file is made from seed 1
    LD_LIBRARY_PATH="$T/old/lib" PYTHONHOME="$T/old" "$T/nextpnr/bin/nextpnr-xilinx" --chipdb "$T/nextpnr/share/nextpnr-xilinx/$part.bin" \
        --xdc nexys.xdc --json build/top.json --fasm build/top.fasm --seed $seed > build/pnr$seed.log 2>&1 || { tail -3 build/pnr$seed.log; exit 1; }
    grep "Max frequency" build/pnr$seed.log | tail -1
done
"$python" "$T/prjxray/utils/fasm2frames.py" --part $part --db-root "$db" build/top.fasm > build/top.frames 2> build/frames.log
"$T/xray/bin/xc7frames2bit" --part_file "$db/$part/part.yaml" --part_name $part --frm_file build/top.frames --output_file build/unproved.bit

echo "Reading the finished file back. The first time this takes about two minutes more."
"$python" -m fasm2bels --connection_database "$T/connections.db" --db_root "$db" --part $part --bitread "$T/xray/bin/bitread" \
    --bit_file build/unproved.bit --fasm_file build/back.fasm --input_xdc nexys.xdc --verilog_file build/back.v --xdc_file build/back.xdc \
    --top top_nexys --iostandard LVCMOS33 --drive 12 --allow-non-dedicated-clk-routes > build/back.log 2>&1 || { tail -3 build/back.log; exit 1; }
python3 free_check.py build/back.v
mv build/unproved.bit build/twin.bit
echo "Written: build/twin.bit. It holds the date, so compare the frames that it was made from:"
sha256sum build/top.frames
