// GPS PPS timestamp core: one source for the flight board and the ground twin.
// Only parameters may differ between boards.
//
// A free-running 48-bit tick counter is latched on every PPS rising edge. Each
// record leaves as one 20-byte UART packet (big endian):
//   0-1  A5 5A      2  version 01     3  flags
//   4-7  sequence   8-13 tick count   14-17 ticks since the previous PPS
//   18-19 CRC-16/CCITT-FALSE over bytes 0-17
// flags: 0 NO_PPS (timeout heartbeat), 1 interval invalid, 2 record(s) dropped
//        before this one, 3 interval saturated
// Records begin less than TIMEOUT_TICKS plus one packet apart, with or without PPS, so
// the stream is also the supervisor heartbeat (plan: one frame every 10 s).
// The sequence counts every record, also dropped ones, so losses are visible.
`timescale 1ns/1ps
module timestamp_core #(
    parameter integer CLKS_PER_BIT  = 104,        // 12 MHz / 115200
    // 1.501 s at 12 MHz. With 1.5 s, a PPS that comes back 3 s after the last one could
    // meet the second heartbeat and be lost.
    parameter [31:0]  TIMEOUT_TICKS = 32'd18_012_000
) (
    input  wire clk,
    input  wire rst,     // synchronous, active high
    input  wire pps,     // asynchronous
    output wire uart_tx
);
    // Two-stage synchroniser, then edge detect. Fixed latency plus 0-1 tick of
    // sampling uncertainty. It starts high: an input that is high when a reset ends
    // is no pulse, because nobody knows when it rose.
    (* ASYNC_REG = "TRUE" *) reg [1:0] sync = 2'b11;
    reg pps_q = 1'b1;
    wire edge_seen = sync[1] & ~pps_q;

    reg [47:0] ticks    = 48'd0;
    reg [47:0] last_pps = 48'd0;
    reg        have_pps = 1'b0;
    reg [31:0] quiet    = 32'd0;
    reg [31:0] seq      = 32'd0;
    reg        dropped  = 1'b0;

    wire timed_out = (quiet >= TIMEOUT_TICKS - 1) & ~edge_seen;
    wire event_now = edge_seen | timed_out;
    wire [47:0] gap = ticks - last_pps;
    wire gap_big    = |gap[47:32];
    wire usable     = edge_seen & have_pps;
    wire [31:0] interval = !usable ? 32'd0 : gap_big ? 32'hFFFF_FFFF : gap[31:0];
    wire [7:0]  flags = {4'b0000, usable & gap_big, dropped, ~usable, timed_out};

    reg [143:0] shift = 144'd0;
    reg [4:0]   left  = 5'd0;     // bytes still to hand to the UART
    reg [15:0]  crc   = 16'hFFFF;
    wire        busy;
    wire        idle  = (left == 5'd0) & ~busy;

    wire        send = (left != 5'd0) & ~busy;
    wire [7:0]  data = (left > 5'd2)  ? shift[143:136]
                     : (left == 5'd2) ? crc[15:8] : crc[7:0];

    function [15:0] crc_next(input [15:0] c, input [7:0] d);
        integer i;
        begin
            crc_next = c ^ {d, 8'h00};
            for (i = 0; i < 8; i = i + 1)
                crc_next = crc_next[15] ? (crc_next << 1) ^ 16'h1021 : (crc_next << 1);
        end
    endfunction

    always @(posedge clk) begin
        if (rst) begin
            sync <= 2'b11; pps_q <= 1'b1;
            ticks <= 48'd0; last_pps <= 48'd0; have_pps <= 1'b0;
            quiet <= 32'd0; seq <= 32'd0; dropped <= 1'b0;
            left <= 5'd0; crc <= 16'hFFFF;
        end else begin
            sync  <= {sync[0], pps};
            pps_q <= sync[1];
            ticks <= ticks + 48'd1;
            quiet <= event_now ? 32'd0 : quiet + 32'd1;
            if (edge_seen) begin
                last_pps <= ticks;
                have_pps <= 1'b1;
            end
            if (send) begin
                left <= left - 5'd1;
                if (left > 5'd2) begin
                    shift <= shift << 8;
                    crc   <= crc_next(crc, data);
                end
            end
            if (event_now) begin
                seq <= seq + 32'd1;
                if (idle) begin
                    shift   <= {16'hA55A, 8'h01, flags, seq, ticks, interval};
                    left    <= 5'd20;
                    crc     <= 16'hFFFF;
                    dropped <= 1'b0;
                end else
                    dropped <= 1'b1;
            end
        end
    end

    uart_tx #(.CLKS_PER_BIT(CLKS_PER_BIT)) tx (
        .clk(clk), .rst(rst), .start(send), .data(data), .busy(busy), .tx(uart_tx));
endmodule

module uart_tx #(parameter integer CLKS_PER_BIT = 104) (
    input  wire clk, input wire rst, input wire start, input wire [7:0] data,
    output wire busy, output wire tx
);
    reg [9:0]  frame = 10'h3FF;
    reg [3:0]  bits  = 4'd0;
    reg [15:0] div   = 16'd0;
    assign busy = (bits != 4'd0);
    assign tx   = busy ? frame[0] : 1'b1;
    always @(posedge clk) begin
        if (rst) begin
            bits <= 4'd0; div <= 16'd0;
        end else if (!busy) begin
            if (start) begin
                frame <= {1'b1, data, 1'b0}; bits <= 4'd10; div <= 16'd0;
            end
        end else if (div == CLKS_PER_BIT - 1) begin
            div <= 16'd0; frame <= {1'b1, frame[9:1]}; bits <= bits - 4'd1;
        end else
            div <= div + 16'd1;
    end
endmodule
