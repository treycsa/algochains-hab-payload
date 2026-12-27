// What timestamp_core.v must do, written a second time and proved. Run it with: python3 prove.py
//
// MODEL is a second description of the core. It was written from the header comment of the core, and it uses only the
// pulse input, the reset and the clock. It says at which level the output line must be at every clock. The first of the
// CLAIMS says that the core does the same. It cannot see a mistake that core and model share, so the other claims test the
// model: its pulses, its time-out, the mark for lost events and the check sum. If both had the same mistake in the tick
// count, the interval, the other flags or the order of the bits, only the simulation in ../sim would show it. The solver in
// yosys proves all claims for every possible input, with a reset at any time, for ever, and with the settings of the real
// boards. LINKS tells the solver how the registers of the core belong to the model. The links are proved too, so nobody has
// to trust them.
//
// This is NOT proved:
// - The first two registers behind the pulse input. A real pulse can arrive just as the clock ticks, and the register then
//   needs a moment to settle. The proof treats every level at a clock tick as a clean 0 or 1.
// - The crystal, the wiring and the delays inside the chip.
// - The file top.v of each board. prove.py takes only the two settings from it. The simulation of both boards runs it.
// - The file that goes into the flight board. The last step of boards/icebreaker/build.sh proves that its logic is the same
//   as the source, and says what it does not see. Nobody has checked what is really loaded into a board.
// - Intervals of more than 2^48 clocks (271 days at 12 MHz) between two pulses: the counters of core and model both wrap.
//
// prove.py puts this text into a copy of the core, in front of the endmodule. Names with m_ belong to this file.

// ==== MODEL
    localparam BYTE   = 10 * CLKS_PER_BIT + 1;  // clocks for one byte: a start bit, 8 bits, a stop bit and one clock more
    localparam PACKET = 20 * BYTE + 1;          // clocks from an event to the first clock at which the line is free again
    localparam FITS   = 32;                     // an interval of more bits does not fit in its field

    reg  [2:0]   m_pin    = 3'd7;   // the pulse input at the last three clocks, the newest in bit 0. Before the end of a reset it counts as high
    reg  [2:0]   m_real;            // the same without that exception. At power-up it can be anything
    reg  [31:0]  m_quiet  = 32'd0;  // clocks since the last event
    reg  [31:0]  m_events = 32'd0;  // events since the reset
    reg  [47:0]  m_clocks = 48'd0;  // clocks since the reset
    reg  [47:0]  m_apart  = 48'd0;  // clocks since the last pulse
    reg          m_seen   = 1'b0;   // there has been a pulse since the reset
    reg  [4:0]   m_nth    = 5'd20;  // the byte that is on the line, 0 to 19, or 20 when the line is free
    reg  [15:0]  m_slot   = 16'd0;  // clocks since the turn of this byte began
    reg  [143:0] m_text   = 144'd0; // bytes 0 to 17 of the packet
    reg  [15:0]  m_sum    = 16'd0;  // the check sum of these bytes so far
    reg  [31:0]  m_lost   = 32'd0;  // events since the last packet began. They found the line taken and got no packet
    reg  [31:0]  m_age    = 32'd0;  // clocks since the last packet began, or since the reset
    reg          m_any    = 1'b0;   // a packet has begun since the reset

    // A pulse is a step from low to high after the reset. An input that is high when the reset ends is not one: nobody knows
    // when it rose. A pulse counts two clocks after the first clock that finds the input high. The core does not see a pulse
    // that is over before the next clock tick (83 ns at 12 MHz).
    // An event is a pulse, or a time-out when there was no event for TIMEOUT_TICKS clocks.
    wire         m_pulse = m_pin[1] & ~m_pin[2];
    wire         m_event = m_pulse | m_quiet == TIMEOUT_TICKS - 1;
    wire         m_free  = m_nth == 5'd20;
    wire         m_begin = m_event & m_free;

    // The interval is the number of clocks since the pulse before. It is 0 and marked invalid when there is none.
    wire         m_valid = m_pulse & m_seen;
    wire         m_long  = m_valid & |m_apart[47:FITS];
    wire [31:0]  m_interval = m_long ? 32'hFFFFFFFF : m_valid ? m_apart[31:0] : 32'd0;
    wire [7:0]   m_flags = {4'b0000, m_long, m_lost != 0, ~m_valid, ~m_pulse};

    // CRC-16/CCITT-FALSE, a byte at a time. The core works bit by bit.
    function [15:0] m_check(input [15:0] c, input [7:0] d);
        reg [7:0] x;
        begin
            x = c[15:8] ^ d;
            x = x ^ (x >> 4);
            m_check = {c[7:0], 8'd0} ^ {x[3:0], 12'd0} ^ {3'd0, x, 5'd0} ^ {8'd0, x};
        end
    endfunction

    // The byte that is on the line: 18 bytes of text, then the check sum with its high byte first.
    wire [7:0] m_byte = m_nth < 18 ? m_text[8 * (17 - m_nth) +: 8] : m_nth == 18 ? m_sum[15:8] : m_sum[7:0];

    always @(posedge clk) m_real <= {m_real[1:0], pps};
    always @(posedge clk)
        if (rst) begin
            m_pin <= 7; m_quiet <= 0; m_events <= 0; m_clocks <= 0; m_seen <= 0; m_nth <= 20; m_slot <= 0; m_lost <= 0; m_age <= 0; m_any <= 0;
        end else begin
            m_pin    <= {m_pin[1:0], pps};
            m_quiet  <= m_event ? 0 : m_quiet + 1;
            m_events <= m_events + m_event;
            m_clocks <= m_clocks + 1;
            m_apart  <= m_pulse ? 1 : m_apart + 1;
            m_seen   <= m_seen | m_pulse;
            m_age    <= m_begin ? 1 : m_age + 1;
            if (m_begin) begin
                m_text <= {24'hA55A01, m_flags, m_events, m_clocks, m_interval};
                m_sum <= 16'hFFFF; m_nth <= 0; m_slot <= 0; m_lost <= 0; m_any <= 1;
            end else if (!m_free) begin
                m_lost <= m_lost + m_event;
                m_slot <= m_slot == BYTE - 1 ? 0 : m_slot + 1;
                m_nth  <= m_nth + (m_slot == BYTE - 1);
                if (m_slot == 0 && m_nth < 18) m_sum <= m_check(m_sum, m_byte);
            end
        end

    // The level of the line: high for one clock, then low (start bit), then the byte with its lowest bit first, then high (stop bit).
    wire [9:0] m_frame = {1'b1, m_byte, 1'b0};
    reg        m_line;
    integer    m_i;
    always @* begin
        m_line = 1'b1;
        for (m_i = 0; m_i < 10; m_i = m_i + 1)
            if (!m_free && m_slot > m_i * CLKS_PER_BIT && m_slot <= (m_i + 1) * CLKS_PER_BIT) m_line = m_frame[m_i];
    end

// ==== CLAIMS
    always @* begin
        // The output line has the level that the model gives, at every clock.
        line: assert (uart_tx == m_line);
        // A pulse counts if the input really went from low to high, and only then. The first three clocks after a reset have none.
        pulse: assert (m_pulse ? m_real[2:1] == 2'b01 : m_clocks < 3 || m_real[2:1] != 2'b01);
        // Two packets begin less than TIMEOUT_TICKS + PACKET clocks apart, the first less than TIMEOUT_TICKS after a reset.
        heartbeat: assert (m_age < TIMEOUT_TICKS + (m_any ? PACKET : 0));
        // The flag "dropped" is set exactly when the number does not follow that of the packet before. A reset starts anew.
        if (m_begin) numbers: assert (m_flags[2] == (m_any && m_events != m_text[111:80] + 32'd1));
        // The check sum of the model gives the published value 29B1 for the text 123456789.
        checksum: assert (m_check(m_check(m_check(m_check(m_check(m_check(m_check(m_check(m_check(16'hFFFF,
            "1"), "2"), "3"), "4"), "5"), "6"), "7"), "8"), "9") == 16'h29B1);
    end

// ==== LINKS
    (* hierconn *) wire [3:0]  \tx.m_bits ;
    (* hierconn *) wire [15:0] \tx.m_div ;
    (* hierconn *) wire [9:0]  \tx.m_frame ;
    wire [47:0] m_gap   = ticks - last_pps;
    wire [19:0] m_shown = {10'h3FF, m_frame} >> (10 - \tx.m_bits );
    always @* begin
        r_pin:     assert ({pps_q, sync} == m_pin);
        r_real:    assert ((m_pin[0] || !m_real[0]) && (m_pin[1] || m_real[1:0] == m_pin[1:0]) && (m_pin[2] || m_real == m_pin));
        r_same:    assert ((m_clocks < 1 || m_real[0] == m_pin[0]) && (m_clocks < 2 || m_real[1:0] == m_pin[1:0]) && (m_clocks < 3 || m_real == m_pin));
        r_quiet:   assert (quiet == m_quiet && m_quiet < TIMEOUT_TICKS);
        r_count:   assert (seq == m_events && ticks == m_clocks && have_pps == m_seen);
        if (m_seen) r_apart: assert (m_gap == m_apart);
        r_dropped: assert (dropped == (m_lost != 0));
        r_turn:    assert (m_nth <= 20 && m_slot < BYTE && !(m_free && m_slot != 0));
        r_left:    assert (left == (m_free ? 0 : 20 - m_nth - (m_slot != 0)));
        r_busy:    assert (\tx.m_bits <= 10 && (\tx.m_bits != 0) == (m_slot != 0));
        if (left > 2)       r_shift: assert (shift == m_text << 8 * (20 - left));
        if (!m_free)        r_crc:   assert (crc == m_sum);
        if (\tx.m_bits != 0) r_div:   assert (\tx.m_div < CLKS_PER_BIT && m_slot == (10 - \tx.m_bits ) * CLKS_PER_BIT + \tx.m_div + 1);
        if (\tx.m_bits != 0) r_frame: assert (\tx.m_frame == m_shown[9:0]);
        // for the claims "heartbeat" and "numbers"
        if (!m_any)  r_first: assert (m_free && m_events == 0 && m_lost == 0 && m_age == m_quiet);
        if (m_any)   r_next:  assert (m_events == m_text[111:80] + 32'd1 + m_lost && m_lost < PACKET && m_lost < m_age && m_age <= PACKET + m_quiet);
        if (!m_free) r_age:   assert (m_any && m_age == 1 + m_nth * BYTE + m_slot);
    end

// ==== FROM ANY STATE
// These claims hold one clock after any content of the registers, also one that should never happen, such as a bit flipped
// by radiation. The numbers in the packets can be wrong after that. A flipped bit in the FPGA's own configuration is not covered.
    (* hierconn *) wire [3:0]  \tx.m_bits ;
    (* hierconn *) wire [15:0] \tx.m_div ;
    localparam BYTE = 10 * CLKS_PER_BIT + 1;
    wire        m_starts = event_now & idle & ~rst;
    wire [31:0] m_bit    = \tx.m_div < CLKS_PER_BIT ? CLKS_PER_BIT - \tx.m_div : 65536 - \tx.m_div + CLKS_PER_BIT;
    wire [31:0] m_taken  = left * BYTE + (busy ? (\tx.m_bits - 1) * CLKS_PER_BIT + m_bit : 0);
    wire [31:0] m_until  = idle ? (quiet >= TIMEOUT_TICKS - 1 ? 0 : TIMEOUT_TICKS - 1 - quiet) : m_taken + TIMEOUT_TICKS;
    reg         m_was_rst, m_started;
    reg  [31:0] m_was;
    always @(posedge clk) begin m_was_rst <= rst; m_started <= m_starts; m_was <= m_until; end
    always @* begin
        // One clock with reset puts every register that matters into its start state.
        if (m_was_rst) reset: assert ({sync, pps_q, ticks, last_pps, have_pps, quiet, seq, dropped, left, crc, busy, uart_tx}
                                      == {2'd3, 1'd1, 48'd0, 48'd0, 1'd0, 32'd0, 32'd0, 1'd0, 5'd0, 16'hFFFF, 1'd0, 1'd1});
        // Without a reset, the time that is left until the next packet begins gets shorter at every clock.
        if (!m_was_rst && !m_started) no_hang: assert (m_until < m_was);
        // That time is never more than TIMEOUT_TICKS + 65536 + 33 * BYTE clocks.
        bound: assert (m_until < TIMEOUT_TICKS + 65536 + 33 * BYTE);
        // A packet that begins from any state begins like every other one, and the proof above covers the rest of it.
        if (m_started) whole: assert ({left, busy, dropped, quiet, crc, shift[143:120]} == {5'd20, 1'b0, 1'b0, 32'd0, 16'hFFFF, 24'hA55A01});
    end

// ==== IN uart_tx
    wire [3:0] m_bits = bits;  wire [15:0] m_div = div;  wire [9:0] m_frame = frame;  // for the links
