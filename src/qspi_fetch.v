/*
 * Copyright (c) 2026 Muhammad Sohair Khan
 * SPDX-License-Identifier: Apache-2.0
 *
 * Weight fetcher for a W25Q128JV QSPI flash (TT QSPI Pmod), Fast Read Quad
 * Output (6Bh): /CS low, 8-bit instruction and 24-bit address on IO0, 8 dummy
 * clocks, then one nibble per SCK on IO3..IO0, high nibble first. The flash
 * auto-increments the address, so one command streams a whole weight matrix;
 * SCK simply stops (low, SPI mode 0) whenever no chunk is wanted.
 * Timing source: notes/v2_02_flash_timing.md.
 *
 * O2 (opt/flash-ebh, notes/v2c_07): with quad_addr = 1 every (re)open uses Fast Read Quad I/O (EBh)
 * instead: instruction on IO0 (8 clocks), the 24-bit address on IO3..IO0 (6 clocks, A23..A20 first),
 * mode bits M7-0 = FFh on IO3..IO0 (2 clocks; M5-4 = 11b, never the continuous-read value 10b), then
 * 4 dummy clocks with all four IOs released, then data exactly as for 6Bh: 20 clocks to the first
 * nibble instead of 40 (W25Q128JV-DTR Rev C sec. 8.2.13 and Table 2, sec. 8.1.3). The chip drives IO1..IO3
 * only during the address and mode clocks and releases them at the SCK fall that ends the last mode
 * clock, 4 SCK periods before the flash may drive (the datasheet requires the IOs high-Z before the
 * fall of the last dummy clock). quad_addr is latched at each command start; reset value 0 (6Bh).
 *
 *   start    : (re)issue the command at {page, 8'h00} and fetch the first chunk
 *   next     : fetch the next chunk (CHUNK bytes) from the open stream; if the
 *              stream is paused, first re-issue the command at the byte pointer
 *   pause    : (TMAC2C) with a chunk held, raise /CS so another device can use
 *              the shared Pmod bus; the chunk stays delivered (ready stays 1)
 *   stop     : raise /CS
 *
 * TMAC2C change (owner's decision R1, notes/v2c_02): the address is a 24-bit
 * byte pointer that advances with every delivered byte, so a paused stream
 * resumes at the next byte. Without pause the module behaves exactly as A's.
 *
 * Each received byte is presented for one cycle on we/waddr/wbyte, with
 * waddr = 0..CHUNK-1 (combinational: the core registers its write port).
 * ready = a full chunk has been delivered and no fetch is in progress.
 *
 * SCK = clk / (2 * 2^div). The IO pins are sampled by a free-running input
 * register; a nibble launched by an SCK falling edge is taken from the
 * sample made (samp + 1) clk periods after the clock edge that drives SCK
 * low. The sample point can therefore be moved to match the pad/mux round
 * trip measured on silicon.
 */

`default_nettype none

module qspi_fetch #(
    parameter CHUNK    = 4,                // bytes per fetch = weight bytes per array load
    parameter CHUNK_LO = CHUNK             // opt/r8: the fetch length while chunk_lo = 1
) (
    input  wire        clk,
    input  wire        rst,
    input  wire        chunk_lo,           // opt/r8: 1 = CHUNK_LO bytes per fetch (FCFG R8 = 0)

    input  wire        start,
    input  wire        next,
    input  wire        stop,
    input  wire        pause,
    input  wire [15:0] page,               // address[23:8]; must not change while /CS is low
    input  wire [1:0]  div,                // SCK = clk/2, /4, /8, /16
    input  wire [1:0]  samp,               // sample 1..4 clk after the falling-edge clock
    input  wire        quad_addr,          // 1: open with EBh (quad address), 0: 6Bh

    output wire        we,
    output reg  [$clog2(CHUNK)-1:0] waddr,
    output wire [7:0]  wbyte,
    output wire        busy,
    output wire        ready,
    output wire        open_,              // /CS is low

    output wire        sck,
    output wire        csn,
    output wire [3:0]  io_out,             // {IO3, IO2, IO1, IO0}
    output wire [3:0]  io_oe,
    input  wire [3:0]  io_in               // {IO3, IO2, IO1, IO0}
);

  localparam [7:0] CMD = 8'h6B;
  localparam [7:0] CMD_Q = 8'hEB;          // Fast Read Quad I/O

  localparam [2:0] S_IDLE  = 3'd0,
                   S_GAP   = 3'd1,         // /CS high between commands (tSHSL1)
                   S_CMD   = 3'd2,         // instruction + address, 32 clocks
                   S_DUMMY = 3'd3,         // 8 dummy clocks
                   S_DATA  = 3'd4,         // SCK running, nibbles arriving
                   S_DRAIN = 3'd5,         // SCK stopped, waiting for the last nibble
                   S_HOLD  = 3'd6,         // chunk delivered, SCK stopped, /CS low
                   S_PAUSE = 3'd7;         // chunk delivered, /CS high, bus free

  reg [2:0]  state;
  reg        sck_q, csn_q, oe_q;
  reg        oeq_q;                        // IO1..IO3 driven (EBh address and mode clocks)
  reg        ebh_q;                        // this command is EBh
  reg [5:0]  bitn;                         // clocks left in S_CMD / S_DUMMY
  reg [2:0]  hcnt;                         // clk cycles left in this SCK phase
  localparam NIB_W = $clog2(2 * CHUNK + 1);
  reg [NIB_W-1:0] nib_out;                 // falling edges still to produce in S_DATA
  reg [NIB_W-1:0] nib_in;                  // nibbles still to capture
  wire [NIB_W-1:0] nib_len = chunk_lo ? 2 * CHUNK_LO : 2 * CHUNK;   // nibbles per fetch
  reg        hi_half;                      // next captured nibble is a high nibble
  reg [3:0]  hi_nib;
  reg [4:0]  evs;                          // evs[k]: a launching fall happened k clk ago
  reg [3:0]  in_q;                         // free-running input register
  reg [23:0] ptr;                          // byte address of the next byte to deliver

  wire [2:0] half = (3'd1 << div) - 3'd1;  // clk cycles per SCK phase, minus 1
  wire       tick = (hcnt == 3'd0);
  wire       fall_now = tick && sck_q;     // SCK goes low at this edge
  // evs[k] is set k clk after the launching edge; in_q then holds the pin
  // value sampled k clk after it. (evs[0] would sample before SCK fell.)
  wire       grab = evs[samp + 3'd1] && (nib_in != 4'd0);

  // A falling edge in S_DATA launches a nibble. The 8th dummy clock's fall
  // launches the first one, so the count starts there.
  wire launch = fall_now && ((state == S_DATA) || (state == S_DUMMY && bitn == 6'd1));

  // The command word is never copied: IO0 picks bit (bitn - 1) of it, and
  // bitn steps down on each SCK fall. ptr does not move while the command is
  // sent (no byte is delivered then).
  wire [31:0] cmd_word = {CMD, ptr};

  assign sck     = sck_q;
  assign csn     = csn_q;
  // EBh: bitn 16..9 instruction bits 7..0 on IO0; 8..3 address nibbles 5..0; 2..1 mode nibbles (F).
  reg  [3:0]  q_addr;                                             // address nibble at bitn 8..3
  always @* begin
    case (bitn[3:0])
      4'd8:    q_addr = ptr[23:20];
      4'd7:    q_addr = ptr[19:16];
      4'd6:    q_addr = ptr[15:12];
      4'd5:    q_addr = ptr[11:8];
      4'd4:    q_addr = ptr[7:4];
      default: q_addr = ptr[3:0];
    endcase
  end
  wire [3:0]  q_out   = (bitn > 6'd8) ? {3'b000, CMD_Q[bitn[2:0] - 3'd1]} :
                        (bitn > 6'd2) ? q_addr : 4'hF;
  assign io_out  = ebh_q ? q_out : {3'b000, cmd_word[bitn[4:0] - 5'd1]};
  assign io_oe   = {{3{oeq_q}}, oe_q};
  assign busy    = (state != S_IDLE) && (state != S_HOLD) && (state != S_PAUSE);
  assign ready   = (state == S_HOLD) || (state == S_PAUSE);
  assign open_   = ~csn_q;
  assign we      = grab && !hi_half;
  assign wbyte   = {hi_nib, in_q};

  always @(posedge clk) in_q <= io_in;

  // Byte pointer, in its own block with an asynchronous reset from the
  // (synchronised) rst: as a synchronous-reset register, synthesis merged its
  // reset into logic that reconverges on its own Q, and gate-level simulation
  // could not clear the power-on X (notes/v2c_05). Same behaviour: held by
  // stop, loaded with {page, 8'h00} by start, +1 per delivered byte.
  always @(posedge clk or posedge rst) begin
    if (rst)                    ptr <= 24'd0;
    else if (stop)              ptr <= ptr;
    else if (start)             ptr <= {page, 8'h00};
    else if (grab && !hi_half)  ptr <= ptr + 24'd1;
  end

  always @(posedge clk) begin
    evs <= {evs[3:0], launch};
    if (rst || stop) begin
      state   <= S_IDLE;
      sck_q   <= 1'b0;
      csn_q   <= 1'b1;
      oe_q    <= 1'b0;
      oeq_q   <= 1'b0;
      hcnt    <= 3'd0;
      evs     <= 5'd0;
      nib_out <= 4'd0;
      nib_in  <= 4'd0;
      hi_half <= 1'b1;
      waddr   <= 0;
      if (rst) begin bitn <= 6'd0; hi_nib <= 4'd0; ebh_q <= 1'b0; end
    end else if (start) begin
      // Restart: raise /CS for one SCK phase, then issue the new command.
      state   <= S_GAP;
      sck_q   <= 1'b0;
      csn_q   <= 1'b1;
      oe_q    <= 1'b0;
      oeq_q   <= 1'b0;
      hcnt    <= half;
      evs     <= 5'd0;
      nib_in  <= 4'd0;
      waddr   <= 0;
    end else begin
      if (hcnt != 3'd0) hcnt <= hcnt - 3'd1;

      // capture: one nibble per launching fall, (samp + 1) clk later
      if (grab) begin
        nib_in  <= nib_in - 4'd1;
        hi_half <= ~hi_half;
        if (hi_half) hi_nib <= in_q;
        else waddr <= (waddr == (chunk_lo ? CHUNK_LO - 1 : CHUNK - 1)) ? 0 : waddr + 1'b1;
      end

      case (state)
        S_GAP: if (tick) begin
          // /CS low with IO0 = first bit; the first rise comes one phase later (tSLCH)
          state <= S_CMD;
          csn_q <= 1'b0;
          oe_q  <= 1'b1;
          ebh_q <= quad_addr;
          bitn  <= quad_addr ? 6'd16 : 6'd32;
          hcnt  <= half;
        end
        S_CMD: if (tick) begin
          sck_q <= ~sck_q;
          hcnt  <= half;
          if (sck_q) begin                 // falling edge: next bit, or release IO0
            bitn <= bitn - 6'd1;
            if (ebh_q && bitn == 6'd9)
              oeq_q <= 1'b1;               // EBh: address and mode bits on all four IOs
            if (bitn == 6'd1) begin
              state <= S_DUMMY;
              oe_q  <= 1'b0;               // IOs high-Z well before the first data fall
              oeq_q <= 1'b0;
              bitn  <= ebh_q ? 6'd4 : 6'd8;
            end
          end
        end
        S_DUMMY: if (tick) begin
          sck_q <= ~sck_q;
          hcnt  <= half;
          if (sck_q) begin
            bitn <= bitn - 6'd1;
            if (bitn == 6'd1) begin        // this fall launched nibble 0
              state   <= S_DATA;
              nib_out <= nib_len - 1'b1;
              nib_in  <= nib_len;
              hi_half <= 1'b1;
            end
          end
        end
        S_DATA: if (tick) begin
          if (!sck_q && nib_out == 4'd0) begin
            state <= S_DRAIN;              // all launching falls produced; SCK stays low
          end else begin
            sck_q <= ~sck_q;
            hcnt  <= half;
            if (sck_q) nib_out <= nib_out - 4'd1;
          end
        end
        S_DRAIN: if (nib_in == 4'd0) state <= S_HOLD;
        S_HOLD: if (next) begin
          // Resume the stream. The flash still drives the last nibble; the
          // next rise/fall pair launches the next one.
          state   <= S_DATA;
          nib_out <= nib_len;
          nib_in  <= nib_len;
          hi_half <= 1'b1;
          hcnt    <= half;
        end else if (pause) begin
          state <= S_PAUSE;                // SCK is already low: /CS up is a clean end
          csn_q <= 1'b1;
        end
        S_PAUSE: if (next) begin
          // Re-open at the byte pointer: same path as start, without reloading it.
          // /CS has been high since the pause (>= tSHSL1 by the GAP phase too).
          state   <= S_GAP;
          hcnt    <= half;
          evs     <= 5'd0;
          nib_in  <= 4'd0;
          waddr   <= 0;
        end
        default: ;
      endcase
    end
  end

endmodule
