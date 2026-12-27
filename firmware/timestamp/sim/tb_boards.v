// Both board tops on one PPS line, at real clock and UART rates.
// S = sky (iCEBreaker) byte, T = twin (Nexys) byte, E = PPS edge in ns.
`timescale 1ns/1ps
module tb_boards;
    reg clk12 = 0, clk100 = 0, pps = 0;
    wire sky, twin;
    integer log, n;
    always #41.6666 clk12 = ~clk12;
    always #5 clk100 = ~clk100;
    top_icebreaker a (.CLK(clk12), .PPS(pps), .TX(), .DATA(sky), .LEDG_N());
    top_nexys b (.CLK100MHZ(clk100), .CPU_RESETN(1'b1), .PPS(pps), .UART_RXD_OUT(twin), .LED0());
    uart_probe #("S") pa (.rx(sky));
    uart_probe #("T") pb (.rx(twin));
    initial begin
        log = $fopen("boards.log", "w");
        #100000;
        for (n = 0; n < 4; n = n + 1) begin
            pps = 1; $fdisplay(log, "E %0d", $rtoi($realtime));
            #(50000 + 1000 * n) pps = 0;    // each one longer, so that a board that times the end of a pulse is found out
            #(2450000 + 1234 * n);
        end
        $fdisplay(log, "END"); $fclose(log); $finish;
    end
endmodule
module uart_probe #(parameter [7:0] NAME = "?") (input wire rx);
    localparam real BIT = 1.0e9 / 115200;
    reg [7:0] b; integer i;
    always begin
        @(negedge rx) #(BIT / 2);
        if (rx === 1'b0) begin        // as a real receiver: a glitch is no start bit
            #(BIT);
            for (i = 0; i < 8; i = i + 1) begin b[i] = rx; #(BIT); end
            $fdisplay(tb_boards.log, "%c %02x %b", NAME, b, rx);
        end
    end
endmodule
