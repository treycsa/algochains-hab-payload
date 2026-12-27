// Ground twin: Nexys A7-100T. The core runs at the flight board's 12 MHz with
// the flight board's parameters, so both count in the same nominal unit.
`timescale 1ns/1ps
module top_nexys (input wire CLK100MHZ, input wire CPU_RESETN, input wire PPS,
                  output wire UART_RXD_OUT, output wire LED0);
    wire fb, clk12_raw, clk12, locked;
    MMCME2_BASE #(.CLKIN1_PERIOD(10.0), .DIVCLK_DIVIDE(1),
                  .CLKFBOUT_MULT_F(9.0), .CLKOUT0_DIVIDE_F(75.0)) mmcm (  // 900 MHz / 75
        .CLKIN1(CLK100MHZ), .CLKFBIN(fb), .CLKFBOUT(fb), .CLKFBOUTB(),
        .CLKOUT0(clk12_raw), .CLKOUT0B(), .CLKOUT1(), .CLKOUT1B(), .CLKOUT2(), .CLKOUT2B(),
        .CLKOUT3(), .CLKOUT3B(), .CLKOUT4(), .CLKOUT5(), .CLKOUT6(),
        .LOCKED(locked), .PWRDWN(1'b0), .RST(1'b0));
    BUFG bufg (.I(clk12_raw), .O(clk12));

    wire ready = locked & CPU_RESETN;
    (* ASYNC_REG = "TRUE" *) reg [1:0] rst_sync = 2'b11;
    always @(posedge clk12 or negedge ready)
        if (!ready) rst_sync <= 2'b11; else rst_sync <= {rst_sync[0], 1'b0};

    timestamp_core #(.CLKS_PER_BIT(104), .TIMEOUT_TICKS(32'd18_000_000)) core (
        .clk(clk12), .rst(rst_sync[1]), .pps(PPS), .uart_tx(UART_RXD_OUT));
    assign LED0 = ~UART_RXD_OUT;
endmodule
