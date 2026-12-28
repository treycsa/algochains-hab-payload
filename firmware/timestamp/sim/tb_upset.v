// Flips one register bit of the timestamp core per run, as radiation could. upset.py starts it and judges the result.
// One run: reset, a counter value as late in a flight, then six pulses. Only PERIOD clocks are simulated between two of
// them. Shortly before each pulse the counter moves on by the rest, so that it reads 12,000,000 ticks from pulse to pulse.
`timescale 1ns/1ps
module tb_upset;
    localparam CPB = 4, PERIOD = 3000, TIMEOUT = 4503, BITS = 360, LAST = 6 * PERIOD;
    reg clk = 0, rst = 1, pps = 0, flips;
    wire tx;
    integer log, times, cycle, bit_no, first, last, step, at, n, k, i;
    reg [47:0] start;
    timestamp_core #(.CLKS_PER_BIT(CPB), .TIMEOUT_TICKS(TIMEOUT)) dut (.clk(clk), .rst(rst), .pps(pps), .uart_tx(tx));
    always #5 clk = ~clk;

    task flip(input integer b);
        if      (b < 2)   dut.sync[b]           = ~dut.sync[b];
        else if (b < 3)   dut.pps_q             = ~dut.pps_q;
        else if (b < 51)  dut.ticks[b - 3]      = ~dut.ticks[b - 3];
        else if (b < 99)  dut.last_pps[b - 51]  = ~dut.last_pps[b - 51];
        else if (b < 100) dut.have_pps          = ~dut.have_pps;
        else if (b < 132) dut.quiet[b - 100]    = ~dut.quiet[b - 100];
        else if (b < 164) dut.seq[b - 132]      = ~dut.seq[b - 132];
        else if (b < 165) dut.dropped           = ~dut.dropped;
        else if (b < 309) dut.shift[b - 165]    = ~dut.shift[b - 165];
        else if (b < 314) dut.left[b - 309]     = ~dut.left[b - 309];
        else if (b < 330) dut.crc[b - 314]      = ~dut.crc[b - 314];
        else if (b < 340) dut.tx.frame[b - 330] = ~dut.tx.frame[b - 330];
        else if (b < 344) dut.tx.bits[b - 340]  = ~dut.tx.bits[b - 340];
        else              dut.tx.div[b - 344]   = ~dut.tx.div[b - 344];
    endtask

    // A receiver like the one in a serial port: it samples the middle of each bit.
    reg [7:0] b;
    integer wait_n, bit_n;
    always @(posedge clk) begin
        #1;
        if (rst) begin wait_n = -1; bit_n = 0; end
        else if (wait_n < 0) begin
            if (!tx) begin wait_n = CPB / 2; bit_n = 0; end
        end else if (wait_n > 1) wait_n = wait_n - 1;
        else begin
            wait_n = CPB;
            if (bit_n == 0) begin if (tx) wait_n = -1; end
            else if (bit_n < 9) b[bit_n - 1] = tx;
            else begin $fwrite(log, "%02x", b); wait_n = -1; end
            bit_n = bit_n + 1;
        end
    end

    initial begin
        log = $fopen("upset.log", "w");
        if (!$value$plusargs("step=%d", step)) step = 1;
        times = $fopen("times.txt", "r");
        while ($fscanf(times, "%d %h\n", at, start) == 2)
            for (bit_no = -1; bit_no < BITS; bit_no = bit_no < 0 ? 0 : bit_no + step) begin  // -1: nothing is flipped
                $fwrite(log, "\n%0d %0d ", at, bit_no);
                rst = 1; pps = 0;
                repeat (3) @(negedge clk);
                rst = 0;
                dut.ticks = start; dut.shift = 0; dut.tx.frame = 10'h3FF;
                for (cycle = 0; cycle < LAST; cycle = cycle + 1) begin
                    pps = cycle >= 100 && (cycle - 100) % PERIOD < 1000;  // high for longer than a packet, as on the board
                    if (cycle % PERIOD == 80) dut.ticks = dut.ticks + 12_000_000 - PERIOD;
                    if (cycle == at && bit_no >= 0) flip(bit_no);
                    // A bit that got too long lasts 65,536 clocks, 5.5 ms on the board. Here 60 are enough: longer than a byte.
                    if (cycle == at + 60 && dut.tx.div >= CPB) dut.tx.div = CPB - 1;
                    @(negedge clk);
                end
            end
        $fwrite(log, "\nEND\n");
        $fclose(log); $finish;
    end
endmodule
