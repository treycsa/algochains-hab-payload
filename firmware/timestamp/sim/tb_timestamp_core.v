// Writes what it did (E lines) and what came out of the UART pin (B lines).
// tools/check_sim.py is the judge.
`timescale 1ns/1ps
module tb_timestamp_core;
    localparam CPB = 4, TIMEOUT = 2000;
    reg clk = 0, rst = 1, pps = 1;
    wire tx;
    integer log, cycle = 0, i;
    timestamp_core #(.CLKS_PER_BIT(CPB), .TIMEOUT_TICKS(TIMEOUT)) dut (
        .clk(clk), .rst(rst), .pps(pps), .uart_tx(tx));
    always #5 clk = ~clk;
    always @(posedge clk) if (rst) cycle <= 0; else cycle <= cycle + 1;

    task pulse(input integer wait_cycles);
        begin
            repeat (wait_cycles - 20) @(negedge clk);
            pps = 1; $fdisplay(log, "E %0d", cycle);
            repeat (20) @(negedge clk);
            pps = 0;
        end
    endtask

    reg [7:0] b;
    always begin
        @(negedge tx);
        repeat (CPB / 2) @(posedge clk);
        #1;
        if (tx === 1'b0) begin
            for (i = 0; i < 8; i = i + 1) begin
                repeat (CPB) @(posedge clk);
                #1 b[i] = tx;
            end
            repeat (CPB) @(posedge clk);
            #1 $fdisplay(log, "B %02x %b", b, tx);
        end
    end

    initial begin
        log = $fopen("sim.log", "w");
        repeat (5) @(negedge clk);
        rst = 0;
        repeat (30) @(negedge clk);
        pps = 0;                                      // high since before the start: no pulse
        pulse(100);                                   // first PPS: no interval
        pulse(1000); pulse(1001); pulse(999); pulse(1003); // drifting clock
        pulse(300);  pulse(300);  pulse(1000);        // too fast: drops, then flag
        pulse(5500);                                  // PPS lost, then back
        pulse(1000);
        // Too long to simulate: move the counter on by 2^33 ticks instead.
        repeat (1000) @(negedge clk);
        dut.ticks = dut.ticks + 48'h2_0000_0000; $fdisplay(log, "J %0d 8589934592", cycle);
        pulse(500); pulse(1000);
        repeat (1500) @(negedge clk);
        $fdisplay(log, "END %0d", cycle);
        $fclose(log); $finish;
    end
endmodule
