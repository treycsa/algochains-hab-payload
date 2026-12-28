// Stands in for the PLL of the ground twin and its clock buffer where the maker's own models are missing. Ideal: no jitter, and it locks after 1 us.
`timescale 1ns/1ps
module PLLE2_BASE #(parameter real CLKIN1_PERIOD = 0.0, parameter integer DIVCLK_DIVIDE = 1, CLKFBOUT_MULT = 5, CLKOUT0_DIVIDE = 1)
    (input wire CLKIN1, CLKFBIN, PWRDWN, RST, output reg CLKOUT0, output reg LOCKED,
     output wire CLKFBOUT, CLKOUT1, CLKOUT2, CLKOUT3, CLKOUT4, CLKOUT5);
    initial begin CLKOUT0 = 0; LOCKED = 0; #1000 LOCKED = 1; end
    always #(CLKIN1_PERIOD * DIVCLK_DIVIDE * CLKOUT0_DIVIDE / CLKFBOUT_MULT / 2) CLKOUT0 = ~CLKOUT0;
endmodule
`ifndef WITH_CELLS  // yosys' cells_sim.v has one too
module BUFG (input wire I, output wire O);
    assign O = I;
endmodule
`endif
