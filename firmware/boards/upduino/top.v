// Fallback flight board: UPduino v3.1 (iCE40UP5K), 12 MHz oscillator. Close its OSC jumper, or the clock never arrives.
// Same chip, clock and core as ../icebreaker/top.v. No LED: this board's are on the chip's special LED pins.
`timescale 1ns/1ps
module top_upduino (input wire CLK, input wire PPS, output wire TX);
    reg [7:0] por = 8'd0;             // registers power up at zero on iCE40
    wire rst = ~&por;
    always @(posedge CLK) if (rst) por <= por + 8'd1;
    timestamp_core #(.CLKS_PER_BIT(104), .TIMEOUT_TICKS(32'd18_012_000)) core (
        .clk(CLK), .rst(rst), .pps(PPS), .uart_tx(TX));
endmodule
