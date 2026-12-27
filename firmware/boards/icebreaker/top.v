// Flight board: iCEBreaker (iCE40UP5K), 12 MHz crystal.
`timescale 1ns/1ps
module top_icebreaker (input wire CLK, input wire PPS, output wire TX, output wire DATA, output wire LEDG_N);
    reg [7:0] por = 8'd0;             // registers power up at zero on iCE40
    wire rst = ~&por;
    always @(posedge CLK) if (rst) por <= por + 8'd1;
    timestamp_core #(.CLKS_PER_BIT(104), .TIMEOUT_TICKS(32'd18_012_000)) core (
        .clk(CLK), .rst(rst), .pps(PPS), .uart_tx(TX));
    assign DATA = TX;                 // TX goes to the board's USB chip, DATA to the logger
    assign LEDG_N = TX;               // blinks with every packet
endmodule
