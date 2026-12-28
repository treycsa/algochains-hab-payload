"""Is the logic read back from the ground twin's finished file the same as the Verilog source? Used by free_build.sh.

    python3 free_check.py build/back.v

For every input and for ever, from the second clock on: before the first clock the source does not say what the outputs are.
The PLL is cut out on both sides: its clock and its lock signal are free inputs, so its settings are compared as text.
Not seen: delays, the real PLL, and what happens between two clock edges."""
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
CORE = HERE / "../../timestamp/rtl/timestamp_core.v"
ZERO, ONE = "1'b0", "1'b1"
PLL = re.compile(r"(?:\(\*[^*]*\*\)\s*)?PLLE2_(?:ADV|BASE) #\((.*?)\)\s*\w+\s*\((.*?)\);\n", re.S)
LUT = re.compile(r"(?:\(\*[^*]*\*\)\s*)?LUT6_2 #\(\s*\.INIT\(64'h(\w+)\)\s*\) \w+ \((.*?)\);\n", re.S)
WANTED = {"DIVCLK_DIVIDE": "1", "CLKFBOUT_MULT": "9", "CLKOUT0_DIVIDE": "75"}  # 100 MHz * 9 / 75 = 12 MHz
WRAP = """module wrap (input CLK, input LOCKED, input CPU_RESETN, input PPS, output TX, output LED);
    wire tx, led; reg started = 0; always @(posedge CLK) started <= 1;
    top_nexys t (.CLK100MHZ(CLK), .CPU_RESETN(CPU_RESETN), .PPS(PPS), .locked_in(LOCKED), .UART_RXD_OUT(tx), .LED0(led));
    assign TX = tx & started, LED = led & started;
endmodule
(* blackbox *) module PULLUP (output O); endmodule
"""


def without_pll(text):
    m, = PLL.finditer(text)
    settings, pins = (dict(re.findall(r"\.(\w+)\s*\(([^()]*)\)", part)) for part in m.groups())
    assert {k: settings.get(k) for k in WANTED} == WANTED, f"the PLL has other settings: {settings}"
    assert pins["PWRDWN"] == pins["RST"] == ZERO and pins["CLKFBIN"] == pins["CLKFBOUT"], pins
    text = text[:m.start()] + f"assign {pins['CLKOUT0']} = CLK100MHZ;\nassign {pins['LOCKED']} = locked_in;\n" + text[m.end():]
    text, n = re.subn(r"module top_nexys\s*\(", "module top_nexys (input locked_in, ", text)
    assert n == 1
    return text


def one_lut(m):
    whole, pins, lines = int(m[1], 16), dict(re.findall(r"\.(\w+)\(([^)]*)\)", m[2])), []
    for out, count, table in ("O6", 6, whole), ("O5", 5, whole & 0xFFFFFFFF):
        if out not in pins:
            continue
        wires, rows = [pins[f"I{i}"] for i in range(count)], range(1 << count)
        for i, w in enumerate(wires):
            if w in (ZERO, ONE):
                table = sum((table >> (a & ~(1 << i) | int(w[-1]) << i) & 1) << a for a in rows)
        wires = [w if any((table >> a ^ table >> (a ^ 1 << i)) & 1 for a in rows) else ZERO for i, w in enumerate(wires)]
        lines.append(f"assign {pins[out]} = {1 << count}'h{table:x} >> {{{', '.join(reversed(wires))}}};\n")
    return "".join(lines)


def single_luts(text):
    """Give each output of a double LUT only the inputs that can change it. Otherwise yosys sees loops where there are none."""
    text, n = LUT.subn(one_lut, text)
    assert n and "LUT6_2" not in text
    return text


def gates(build, name, *files):
    script = (f"read_verilog +/xilinx/cells_sim.v {' '.join(map(str, files))} {build / 'wrap.v'}; hierarchy -top wrap; delete */t:PULLUP; proc; flatten; opt_clean;"
              " setundef -undriven -zero; setundef -init -zero; async2sync; dffunmap; techmap; simplemap; aigmap; opt_clean;"
              f" write_aiger -zinit -symbols {build / name}.aig")
    p = subprocess.run(["yosys", "-q", "-w", ".", "-l", build / f"{name}.log", "-p", script], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr[-500:]


def same(back, build):
    (build / "wrap.v").write_text(WRAP)
    (build / "chip.v").write_text(single_luts(without_pll(back)))
    (build / "source.v").write_text(without_pll((HERE / "top.v").read_text()))
    gates(build, "source", build / "source.v", CORE)
    gates(build, "chip", build / "chip.v")
    p = subprocess.run(["yosys-abc", "-c", f"dsec -T 200 {build / 'source.aig'} {build / 'chip.aig'}"], cwd=build, capture_output=True, text=True)
    return "Networks are equivalent" in p.stdout


if __name__ == "__main__":
    file = pathlib.Path(sys.argv[1]).resolve()
    text = file.read_text()
    assert len(re.findall(r"\bPULLUP #\(\s*\) \w+ \(\s*\.O\(PPS\)", text)) == 1, "the pull-up of the PPS input is not in the file"
    print("The PLL's settings and the pull-up are in the finished file. Comparing the logic, about a minute.")
    if not same(text, file.parent):
        sys.exit("NOT PROVED: the file may differ from the source")
    print("Networks are equivalent: the finished file does the same as the source")
