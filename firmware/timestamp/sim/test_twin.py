"""Do the flight board and the ground twin report the same pulses, as source and as yosys builds the twin for its chip?

The file for the twin's board and its proof need tools of 6 GB: boards/nexys/free_build.sh, not run here. No real board."""
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
BOARDS = HERE.parents[1] / "boards"
CORE = HERE.parent / "rtl" / "timestamp_core.v"
TWIN = BOARDS / "nexys" / "top.v"
sys.path.insert(0, str(BOARDS / "nexys"))
import free_check


def agree(folder, *twin, cells=None):
    """What check_boards.py says about the flight board's source and this twin on one pulse line."""
    made = folder / "boards"
    files = [HERE / "tb_boards.v", HERE / "pll_model.v", BOARDS / "icebreaker" / "top.v", CORE, *twin] + (["-DWITH_CELLS", cells] if cells else [])
    subprocess.run(["iverilog", "-g2012", "-s", "tb_boards", "-o", made, *files], check=True, capture_output=True, text=True)
    subprocess.run(["vvp", "-n", made], cwd=folder, check=True, capture_output=True, timeout=120)
    p = subprocess.run([sys.executable, HERE / "check_boards.py", folder / "boards.log"], capture_output=True, text=True)
    return p.returncode == 0 and "PASS: boards agree" in p.stdout


@unittest.skipUnless(shutil.which("iverilog"), "no iverilog")
class Twin(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.folder = pathlib.Path(t.name)

    def changed(self, old, new):
        text = TWIN.read_text()
        self.assertEqual(text.count(old), 1)
        (self.folder / "twin.v").write_text(text.replace(old, new))
        return self.folder / "twin.v"

    def test_the_sources_agree(self):
        self.assertTrue(agree(self.folder, TWIN))

    def test_a_wrong_clock_is_found(self):
        self.assertFalse(agree(self.folder, self.changed("CLKOUT0_DIVIDE(75)", "CLKOUT0_DIVIDE(74)")))

    @unittest.skipUnless(shutil.which("yosys"), "no yosys")
    def test_the_twin_as_built_for_its_chip_agrees(self):
        net = self.folder / "netlist.v"
        subprocess.run(["yosys", "-q", "-p", f"read_verilog {TWIN} {CORE}; synth_xilinx -flatten -abc9 -nobram -arch xc7 -top top_nexys; write_verilog -noattr {net}"],
                       check=True, capture_output=True)
        cells = pathlib.Path(shutil.which("yosys")).resolve().parents[1] / "share" / "yosys" / "xilinx" / "cells_sim.v"
        self.assertIn("FDRE", net.read_text())
        self.assertTrue(agree(self.folder, net, cells=cells))


class Check(unittest.TestCase):
    """The parts of the proof that need no big tools."""

    def test_the_plls_settings_are_compared(self):
        text = TWIN.read_text()
        self.assertIn("assign clk12_raw = CLK100MHZ;", free_check.without_pll(text))
        with self.assertRaises(AssertionError):
            free_check.without_pll(text.replace("CLKFBOUT_MULT(9)", "CLKFBOUT_MULT(10)"))

    def test_a_lut_keeps_only_the_inputs_that_matter(self):
        # O6 is I5 ? I0 : I3, O5 is I3. With I5 tied high, O6 does not need I3, here its own output.
        lut = "LUT6_2 #(\n.INIT(64'haaaaaaaaff00ff00)\n) x (\n.I0(a),\n.I1(b),\n.I2(1'b1),\n.I3(y),\n.I4(c),\n.I5(1'b1),\n.O5(z),\n.O6(y)\n);\n"
        o6, o5 = free_check.single_luts(lut).splitlines()
        self.assertEqual(o6, "assign y = 64'haaaaaaaaaaaaaaaa >> {1'b0, 1'b0, 1'b0, 1'b0, 1'b0, a};")
        self.assertEqual(o5, "assign z = 32'hff00ff00 >> {1'b0, y, 1'b0, 1'b0, 1'b0};")


if __name__ == "__main__":
    unittest.main()
