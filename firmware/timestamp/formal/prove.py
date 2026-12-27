"""Prove that the timestamp core does what properties.v says, for every input and for ever.   python3 prove.py [yosys]

Then show that the proof is worth something. A fixed run of pulses goes through a small-scale copy of the core, and every
kind of packet has to appear in it. After that the core is broken in many ways, one at a time, and each time the proof has
to fail, or the run if core and model make the same mistake. Needs yosys (0.72 was used) and about two minutes. Changes nothing in the repo."""
import itertools
import math
import pathlib
import re
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
YOSYS = sys.argv[1] if len(sys.argv) > 1 else "yosys"
CORE = (HERE.parent / "rtl" / "timestamp_core.v").read_text()
_, MODEL, CLAIMS, LINKS, ANY, UART = re.split(r"^// ==== .*\n", (HERE / "properties.v").read_text(), flags=re.M)

# The small scale: 3 clocks per bit, a time-out after 900 clocks, and an interval field that is full at 10 bits, not 32.
# A packet then takes 621 clocks.
SMALL = [("FITS   = 32", "FITS   = 10"), ("gap[47:32]", "gap[47:10]")]
PULSES = [(0, 10),        # high at power-up, so it is no pulse
          (1700, 1701), (2400, 2450), (2600, 2620), (2700, 2720), (3100, 3120), (4700, 4720),
          (5320, 5340),   # counts at the last clock of a packet: the longest silence follows
          (7120, 7140),   # counts at the clock of a time-out
          (7800, 8010),   # is still high when the reset ends
          (8100, 9999)]
CLOCKS, RESET = 9700, 8000
PPM = 100  # assumed
TRIAL = f"""
module trial(input wire clk);
    reg [15:0] t = 16'd0;
    always @(posedge clk) t <= t + 16'd1;
    wire uart_tx;
    timestamp_core #(.CLKS_PER_BIT(3), .TIMEOUT_TICKS(900)) core (.clk(clk), .rst(t == {RESET}), .uart_tx(uart_tx),
        .pps({" || ".join(f"t >= {a} && t < {b}" for a, b in PULSES)}));
endmodule
"""
END = "m_nth == 19 && m_slot == BYTE - 1 && m_text[119:112] == 8'h"
HAPPENS = {"a packet for a pulse, with its interval": END + "00", "a packet for the first pulse": END + "02",
           "a packet after a time-out": END + "03", "a packet that says that others were lost": END + "04",
           "a packet for an interval that does not fit": END + "08",
           "the longest silence that the proof allows": "m_begin && m_age == TIMEOUT_TICKS + PACKET - 1"}
BREAKS = [
    ("an input that is high at power-up is taken for a pulse", "sync = 2'b11", "sync = 2'b00"),
    ("an input that is high after a reset is taken for a pulse", "sync <= 2'b11", "sync <= 2'b00"),
    ("the time-out comes one clock late", "quiet >= TIMEOUT_TICKS - 1", "quiet >= TIMEOUT_TICKS"),
    ("a pulse at the clock of a time-out is taken for a time-out", "- 1) & ~edge_seen", "- 1)"),
    ("the end of a pulse is taken for its start", "sync[1] & ~pps_q", "~sync[1] & pps_q"),
    ("pulses are seen one clock early", "sync[1] & ~pps_q", "sync[0] & ~sync[1]"),
    ("intervals are one clock short", "last_pps <= ticks;", "last_pps <= ticks + 48'd1;"),
    ("the first pulse gets an interval", "edge_seen & have_pps", "edge_seen"),
    ("a long interval wraps", "gap_big ? 32'hFFFF_FFFF : gap[31:0]", "gap[31:0]"),
    ("a long interval is not marked", "usable & gap_big", "1'b0"),
    ("lost events are not counted", "seq <= seq + 32'd1", "if (idle) seq <= seq + 32'd1"),
    ("lost events are not marked", "dropped <= 1'b1", "dropped <= 1'b0"),
    ("the mark for lost events is cleared too early", "left <= left - 5'd1;", "left <= left - 5'd1; dropped <= 1'b0;"),
    ("a new event overwrites the packet on the line", "if (idle) begin", "if (1'b1) begin"),
    ("the bytes of the tick count are in the wrong order", "seq, ticks, interval}", "seq, ticks[7:0], ticks[47:8], interval}"),
    ("the check sum uses another polynomial", "16'h1021", "16'h8005"),
    ("the check sum starts at zero", "crc     <= 16'hFFFF", "crc     <= 16'h0000"),
    ("the check sum has its low byte first", "crc[15:8] : crc[7:0]", "crc[7:0] : crc[15:8]"),
    ("the highest bit of a byte comes first", "{1'b1, data, 1'b0}", "{1'b1, data[0], data[1], data[2], data[3], data[4], data[5], data[6], data[7], 1'b0}"),
    ("bits are one clock too long", "div == CLKS_PER_BIT - 1", "div == CLKS_PER_BIT"),
    ("the stop bit is missing", "bits <= 4'd10", "bits <= 4'd9"),
    ("a reset does not stop the packet on the line", "left <= 5'd0; crc", "crc"),
    ("a reset does not forget the last pulse", "last_pps <= 48'd0; have_pps <= 1'b0;", "last_pps <= 48'd0;"),
    ("a byte is waiting at power-up", "left  = 5'd0", "left  = 5'd1"),
]
BREAKS_BOTH = [  # the same mistake in core and model. Then the claim "line" sees nothing, and the claim that is named here has to
    ("an input that is high after a reset is taken for a pulse", "pulse",
     [("sync <= 2'b11", "sync <= 2'b00"), ("pps_q <= 1'b1", "pps_q <= 1'b0"), ("m_pin <= 7", "m_pin <= 0")]),
    ("no pulse is ever reported", "pulse", [("wire edge_seen = sync[1] & ~pps_q;", "wire edge_seen = 1'b0;"), ("m_pulse = m_pin[1] & ~m_pin[2];", "m_pulse = 1'b0;")]),
    ("the time-out comes one clock late", "heartbeat", [("quiet >= TIMEOUT_TICKS - 1", "quiet >= TIMEOUT_TICKS"), ("m_quiet == TIMEOUT_TICKS - 1", "m_quiet == TIMEOUT_TICKS")]),
    ("lost events are not marked", "numbers", [("dropped <= 1'b1", "dropped <= 1'b0"), ("m_long, m_lost != 0,", "m_long, 1'b0,")]),
    ("lost events are not counted", "numbers", [("seq <= seq + 32'd1", "if (idle) seq <= seq + 32'd1"), ("m_events + m_event", "m_events + m_begin")]),
    ("the check sum uses another polynomial", "checksum",
     [("16'h1021", "16'h8005"), ("{c[7:0], 8'd0} ^ {x[3:0], 12'd0} ^ {3'd0, x, 5'd0} ^ {8'd0, x}", "crc_next(c, d)")]),
]
BREAKS_ANY = [  # these work after a normal start, but not from any state, and the first one works with another number than that of top.v
    ("the setting of the time-out has too few bits", "timeout_ticks", "parameter [31:0]  TIMEOUT_TICKS", "parameter [23:0]  TIMEOUT_TICKS"),
    ("the time-out waits for one exact count", "no_hang", "quiet >= TIMEOUT_TICKS - 1", "quiet == TIMEOUT_TICKS - 1"),
    ("a reset does not clear the mark for lost events", "reset", "seq <= 32'd0; dropped <= 1'b0;", "seq <= 32'd0;"),
    ("the count of the bytes that are left can go up to 63", "bound", "reg [4:0]   left  = 5'd0", "reg [5:0]   left  = 6'd0"),
    ("after a wrong count a packet is empty", "whole", "left    <= 5'd20", "left    <= quiet >= TIMEOUT_TICKS ? 5'd0 : 5'd20"),
    ("after a wrong count a check sum is wrong", "whole", "crc     <= 16'hFFFF", "crc     <= quiet >= TIMEOUT_TICKS ? 16'd0 : 16'hFFFF"),
]


def put(text, changes):
    for old, new in changes:
        assert text.count(old) == 1, f"'{old}' is not in the text exactly once"
        text = text.replace(old, new)
    return text


def with_claims(core, claims):
    """The claims go into the first module of the file, the timestamp core. The second one is the serial port."""
    head, tail = core.split("endmodule", 1)
    return f"{head}{claims}endmodule{tail.replace('endmodule', UART + 'endmodule')}"


def yosys(verilog, script):
    with tempfile.TemporaryDirectory() as folder:
        pathlib.Path(folder, "top.v").write_text(verilog)
        p = subprocess.run([YOSYS, "-Q", "-T", "-p", "read_verilog -formal -sv top.v; " + script], cwd=folder, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


FOREVER = "", "sat -tempinduct -maxsteps 1"  # the claims hold at power-up, and if they hold at one clock, they hold at the next
FROM_ANY = "setattr -unset init w:*;", "sat -seq 2 -prove-skip 1"  # the claims hold one clock after any state at all


def prove(core, claims, settings, how, only=None):
    """True: proved. False: the solver found a way to break a claim. With `only` it looks at the claim of that name."""
    start, sat = how
    # The numbers of top.v have to arrive in the core as they are. A setting with too few bits would cut them off, for the claims as well.
    claims += "".join(f"    always @* {name.lower()}: assert ({name} == {value});\n" for name, value in re.findall(r"-chparam (\w+) (\d+)", settings))
    others = f"delete t:$assert */{only} %d;" if only else ""
    count = len(re.findall(r": +assert \(", claims))
    code, out = yosys(with_claims(core, claims), f"hierarchy -top timestamp_core {settings}; proc; {start} prep -flatten; check -assert; async2sync; dffunmap; opt_clean; "
                      f"select -assert-count {count} t:$assert; select -assert-none t:$assume; {others} {sat} -prove-asserts -verify")
    if code == 0 and "SUCCESS!" in out:
        return True
    assert "proof did fail" in out, out[-3000:]
    return False


def trial(changes=(), extra=""):
    """Run the pulses through a changed copy. Returns the clock at which each claim first failed."""
    code, out = yosys(put(with_claims(CORE, MODEL + CLAIMS + extra), [*SMALL, *changes]) + TRIAL,
                      f"prep -flatten -top trial; async2sync; dffunmap; opt_clean; sim -clock clk -n {CLOCKS}")
    clock, failed = 0, {}
    for step, name in re.findall(r"^Simulating cycle (\d+)|^Failed assertion core\.(\w+)", out, re.M):
        clock = int(step) // 2 if step else clock
        if name:
            failed.setdefault(name, clock)
    assert code == 0 and clock == CLOCKS, out[-3000:]
    return failed


def lost_after(timeout, packet):
    """The shortest GPS outage, in whole seconds, after which the pulse that returns can meet a packet of the time-out. It is lost then."""
    for s in itertools.count(2):
        early, late = 12 * s * (10**6 - PPM), 12 * s * (10**6 + PPM)     # clocks since the last pulse
        last = (late - 1) // timeout * timeout
        if last and last + packet > early:
            return s


def main():
    try:
        print(subprocess.run([YOSYS, "-V"], capture_output=True, text=True).stdout.strip())
    except OSError:
        sys.exit("yosys is not installed. See https://github.com/YosysHQ/oss-cad-suite-build")
    boards = {top.parent.name: re.findall(r"\.CLKS_PER_BIT\((\d+)\), \.TIMEOUT_TICKS\(32'd([\d_]+)\)", top.read_text()) for top in HERE.parents[1].glob("boards/*/top.v")}
    assert len(boards) == 3 and all(len(s) == 1 for s in boards.values()), boards
    bad, names = 0, []
    for bit, timeout in sorted({(int(s[0][0]), int(s[0][1])) for s in boards.values()}):
        users = " and ".join(sorted(b for b, s in boards.items() if (int(s[0][0]), int(s[0][1])) == (bit, timeout)))
        settings = f"-chparam CLKS_PER_BIT {bit} -chparam TIMEOUT_TICKS {timeout}"
        byte = 10 * bit + 1
        packet, stuck = 20 * byte + 1, timeout + 65536 + 33 * byte
        print(f"\nSettings of {users}: {bit} clocks per bit, time-out after {timeout:,} clocks.")
        for title, claims, rest, how in (("For every input, for ever, with a reset at any time", CLAIMS, MODEL + CLAIMS + LINKS, FOREVER),
                                         ("From any state of the registers", ANY, ANY, FROM_ANY)):
            start = time.monotonic()
            held = prove(CORE, rest, settings, how)
            bad += not held
            print(f"{title}: {'proved' if held else 'NOT PROVED, at least one of these is wrong'} ({time.monotonic() - start:.0f} s)")
            for words, name in re.findall(r"// (.*)\n\s*(?:if \(.*?\) )?(\w+): +assert", claims):
                names.append(name)
                print(f"    {name}: {words}")
        if bad:
            sys.exit("FAILED")
        print(f"At 12 MHz: a packet takes {packet:,} clocks ({packet / 12e3:.1f} ms), packets begin less than {math.ceil((timeout + packet) / 12e3) / 1e3} s "
              f"apart, and from any state the next one begins within {math.ceil(stuck / 12e3) / 1e3} s.")
        outage = lost_after(timeout, packet)
        bad += outage <= 600
        print(f"If the clock is right to {PPM} ppm, the pulse that returns a whole number of seconds after the last one is not lost after outages of up to {outage - 1} s"
              f"{', AND THAT IS NOT ENOUGH' if outage <= 600 else ''}. With a time-out of 1.5 s that would be {lost_after(18_000_000, packet) - 1} s.")
    unbroken = set(names) - {"line"} - {claim for _, claim, *_ in BREAKS_BOTH + BREAKS_ANY}
    assert not unbroken, f"no planted error for {unbroken}"

    print("\nTrials")
    seen = trial(extra="always @* begin " + " ".join(f"seen{i}: assert (!({what}));" for i, what in enumerate(HAPPENS.values())) + " end\n")
    for i, words in enumerate(HAPPENS):
        clock = seen.pop(f"seen{i}", None)
        bad += clock is None
        print(f"happens  {words}: at clock {clock}" if clock else f"MISSING  {words}")
    assert not seen, f"claims failed without a planted error: {seen}"
    for words, old, new in BREAKS:
        clock, held = trial([(old, new)]).get("line"), prove(put(CORE, [(old, new)]), MODEL + CLAIMS + LINKS, settings, FOREVER)
        bad += held or clock is None
        print(f"{'MISSED ' if held or clock is None else 'caught '}  {words}: line fails at clock {clock}, and the proof {'holds' if held else 'fails'}", flush=True)
    for words, claim, changes in BREAKS_BOTH:
        clock = trial(changes).get(claim)
        bad += clock is None
        print(f"{'MISSED ' if clock is None else 'caught '}  {words}, in core and model: {claim} fails at clock {clock}")
    for words, claim, old, new in BREAKS_ANY:
        held = prove(put(CORE, [(old, new)]), ANY, settings, FROM_ANY, claim)
        bad += held
        print(f"{'MISSED ' if held else 'caught '}  {words}: {claim} {'holds' if held else 'fails'} from some state")
    if bad:
        sys.exit(f"FAILED: {bad} of the lines above")
    print(f"PASS: {len(names)} claims proved, {len(HAPPENS)} cases seen, {len(BREAKS + BREAKS_BOTH + BREAKS_ANY)} planted errors caught")


if __name__ == "__main__":
    main()
