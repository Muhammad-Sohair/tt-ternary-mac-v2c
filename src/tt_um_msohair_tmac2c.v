/*
 * Copyright (c) 2026 Muhammad Sohair Khan
 * SPDX-License-Identifier: Apache-2.0
 *
 * TMAC2: the v1 ternary (1.58-bit) MAC array behind an SPI slave, plus a
 * QSPI master that streams packed weights from the TT QSPI Pmod's flash.
 * Every v1 command is unchanged. See docs/info.md for the command set and
 * pinout.
 *
 * TMAC2C (option C): TMAC2 plus an activation store in the Pmod's RAM A
 * (APS6404L): AINIT resets the RAM, AWRITE stores bytes, ARUN runs n chunks
 * with the activations read from RAM instead of SPI. A strict superset of
 * TMAC2: until one of the new opcodes is used, every pin and register
 * behaves exactly as in TMAC2 (notes/v2c_02_spec.md).
 */

`default_nettype none

module tt_um_msohair_tmac2c #(
    parameter ROWS  = 4,
    parameter COLS  = 5,
    parameter ACC_W = 24              // internal; exact for K <= 65,535 (|acc| <= 128*K)
) (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);

  // BEGIN GENERATED BIST CONSTANTS (test/tmac_model.py --write-rtl; do not edit)
  localparam        BIST_ITERS    = 32;
  localparam [15:0] BIST_SEED     = 16'hACE1;
  localparam [15:0] BIST_EXPECTED = 16'hA97E;
  // END GENERATED BIST CONSTANTS

  localparam NBYTES  = ROWS * COLS / 5;
  localparam RAW_B   = ACC_W / 8;            // bytes per accumulator on READ_RAW
  localparam NRAW_B  = ROWS * RAW_B;
  localparam NOUT_B  = ROWS * 2;             // READ_ACC: int16 per row
  localparam NTRIT   = ROWS * COLS;
  localparam NW_B    = (NTRIT + 3) / 4;      // READ_W: 4 codes per byte
  localparam WA_W    = $clog2(NBYTES);
  localparam AA_W    = $clog2(COLS);

  localparam [7:0] OP_STATUS  = 8'h00,
                   OP_LOAD_W  = 8'h10,
                   OP_LOAD_A  = 8'h20,
                   OP_LOAD_AC = 8'h21,   // load activations; after the last one, compute (accumulate)
                   OP_LOAD_FC = 8'h22,   // as LOAD_AC, but each compute waits for the next
                                         // weight chunk from flash, then prefetches the one after
                   OP_CMP     = 8'h30,   // acc += W.a
                   OP_CMP_CLR = 8'h31,   // acc  = W.a
                   OP_READ_A  = 8'h40,   // read sat16(acc >>> shift) per row, row 0 first, MSB first
                   OP_READ_R  = 8'h41,   // read raw ACC_W-bit accumulators, MSB first
                   OP_READ_W  = 8'h50,   // read stored weight codes, 4 per byte, LSB = lowest index
                   OP_BIST    = 8'h60,
                   OP_READ_S  = 8'h61,   // read BIST signature, MSB first
                   OP_CLEAR   = 8'h70,   // zero accumulators and sticky flags
                   OP_SHIFT   = 8'h80,   // one data byte: readout shift = byte[4:0]
                   OP_FCFG    = 8'h90,   // one data byte: [1:0] SCK divider, [3:2] sample delay, [4] EBh (O2)
                   OP_FSTART  = 8'h91,   // two data bytes: flash address[23:8]; opens the stream
                   OP_FSTOP   = 8'h92,   // close the stream (/CS high)
                   OP_FSTAT   = 8'h93,   // read fetch status, then the fetch config
                   OP_AWRITE  = 8'hA0,   // 3 bytes RAM address (MSB first), then data bytes
                   OP_ARUN    = 8'hA1,   // 3 bytes RAM address, 2 bytes chunk count (MSB first)
                   OP_AINIT   = 8'hA2,   // reset RAM A (66h, 99h); required once before use
                   OP_ASTAT   = 8'hA3;   // read RAM status

  // Reset synchroniser. rst_n reaches us through the TT mux, asynchronous
  // to clk, and as a raw input it fanned out to ~430 flops: the input-to-flop
  // paths failed 50 MHz at ss/100C by 3.4 ns (4 ns of input delay plus the
  // buffer tree). Two flops give the reset tree a full cycle from a register.
  // Reset is asserted and released 2 clocks after rst_n.
  reg [1:0] rst_sync;
  always @(posedge clk) rst_sync <= {rst_sync[0], ~rst_n};
  wire rst = rst_sync[1];

  // ---------------- SPI ----------------
  wire       miso, rx_valid, spi_start, spi_active;
  wire [7:0] rx_byte;
  reg  [7:0] tx_byte;

  spi_slave u_spi (
      .clk(clk), .rst(rst),
      .sck_in(ui_in[0]), .csn_in(ui_in[1]), .mosi_in(ui_in[2]),
      .miso(miso), .rx_byte(rx_byte), .rx_valid(rx_valid),
      .tx_byte(tx_byte), .start(spi_start), .active(spi_active)
  );

  // ---------------- command decoder ----------------
  reg        have_op;
  reg  [7:0] op;
  reg  [7:0] idx;           // data-byte index within the current command

  reg             s_w_we, s_a_we, s_cmp, s_clr, s_acc_rst, bist_go, s_ac_cmp;
  reg  [WA_W-1:0] s_w_addr, w_ptr;
  reg  [AA_W-1:0] s_a_addr, a_ptr;
  reg  [7:0]      s_data;
  reg  [4:0]      shift;     // readout requantisation shift, as in the FPGA OPMODE
  reg             s_fc_last, s_fstart, s_fstop;
  reg  [1:0]      f_div, f_samp;
  reg             f_ebh;     // O2: flash (re)opens with EBh (quad address) instead of 6Bh
  // TMAC2C RAM path
  reg             s_ainit, s_awr, s_arun, a_blocked;
  // One 24-bit argument register for all three address commands: FSTART loads
  // the flash page into [23:8] (read by qspi_fetch only at start); AWRITE and
  // ARUN load the RAM address. It is the RAM address of the current AWRITE
  // byte / the current ARUN visit, held stable while the RAM command runs
  // (it can only move mid-command in the OVERRUN error case).
  reg  [23:0]     m_ptr;
  wire            x_adv;     // the RAM path moves to the next ARUN visit (+10)
  wire [2:0]      x_vis_w;   // O5: chunks in the current ARUN visit
  wire [23:0]     m_next = m_ptr + (x_adv ? {19'd0, x_vis_w, 2'b00} + {21'd0, x_vis_w} : 24'd1);  // +5 x_vis or +1
  reg  [15:0]     ar_n;      // ARUN chunks still to compute (counted down by the RAM path)
  wire            x_busy;    // a RAM operation is in progress
  wire            x_dec;     // the RAM path computed one ARUN chunk

  wire bist_busy;

  // Activation index for LOAD_A/LOAD_AC/LOAD_FC: cleared when SPI is idle and
  // at every opcode, stepped per data byte, exactly as in TMAC2. It has its
  // own block with an asynchronous reset from the synchronised rst: in the
  // first C netlist the sync reset of a_ptr[0] was synthesised into logic that
  // reconverges on the flop's own output (D = 0 for Q = 0 and for Q = 1), so
  // gate-level simulation could never resolve the power-on X (notes/v2c_05).
  // A reset flop makes the reset dominant by construction.
  wire a_ptr_clr  = !spi_active || (rx_valid && !have_op);
  wire a_ptr_step = rx_valid && have_op && (op == OP_LOAD_A || op == OP_LOAD_AC || op == OP_LOAD_FC);
  always @(posedge clk or posedge rst) begin
    if (rst)             a_ptr <= 0;
    else if (a_ptr_clr)  a_ptr <= 0;
    else if (a_ptr_step) a_ptr <= (a_ptr == COLS - 1) ? 0 : a_ptr + 1'b1;
  end
  // While a RAM operation runs, opcodes that would change the array, the
  // flash stream or the RAM are refused (sticky BLOCKED); reads, STATUS,
  // SHIFT and FSTOP (which aborts) still work. With no RAM operation this
  // never applies, so TMAC2 behaviour is unchanged.
  wire op_blocked = x_busy && (rx_byte == OP_LOAD_W || rx_byte == OP_LOAD_A || rx_byte == OP_LOAD_AC ||
                               rx_byte == OP_LOAD_FC || rx_byte == OP_CMP || rx_byte == OP_CMP_CLR ||
                               rx_byte == OP_BIST || rx_byte == OP_CLEAR || rx_byte == OP_FCFG ||
                               rx_byte == OP_FSTART || rx_byte == OP_ARUN || rx_byte == OP_AINIT ||
                               rx_byte == OP_AWRITE);

  always @(posedge clk) begin
    s_w_we <= 1'b0; s_a_we <= 1'b0; s_clr <= 1'b0; s_ac_cmp <= 1'b0;
    s_acc_rst <= 1'b0; bist_go <= 1'b0;
    s_fc_last <= 1'b0; s_fstart <= 1'b0; s_fstop <= 1'b0;
    s_ainit <= 1'b0; s_awr <= 1'b0; s_arun <= 1'b0; a_blocked <= 1'b0;
    if (x_dec) ar_n <= ar_n - 16'd1;       // no ARUN argument byte can arrive while ARUN runs
    if (x_adv) m_ptr <= m_next;            // +10; no AWRITE/FSTART byte can arrive either (blocked)
    // LOAD_AC: compute in the cycle after the last activation of a vector is
    // written. Registered alongside the write, so it does not depend on CS_n.
    s_cmp <= s_ac_cmp;
    if (rst || !spi_active) begin
      have_op <= 1'b0;
      op      <= OP_STATUS;
      idx     <= 8'd0;
      w_ptr   <= 0;
      if (rst) begin
        s_w_addr <= 0; s_a_addr <= 0; s_data <= 8'd0; s_cmp <= 1'b0; shift <= 5'd0;
        // /4 (12.5 MHz SCK), sampled 2 clk (40 ns) after the falling edge:
        // safe for a ~26 ns pad/mux round trip (notes/v2_02_flash_timing.md)
        f_div <= 2'd1; f_samp <= 2'd1; f_ebh <= 1'b0;   // 6Bh after reset: A/v1 behaviour unchanged
        m_ptr <= 24'd0; ar_n <= 16'd0;
      end
    end else if (rx_valid && !have_op && op_blocked) begin
      have_op   <= 1'b1;
      op        <= 8'hFF;              // refused: data bytes ignored, MISO = STATUS
      idx       <= 8'd0;
      a_blocked <= 1'b1;
    end else if (rx_valid && !have_op) begin
      have_op <= 1'b1;
      op      <= rx_byte;
      idx     <= 8'd0;
      w_ptr   <= 0;
      case (rx_byte)
        OP_CMP:     s_cmp <= ~bist_busy;
        OP_CMP_CLR: begin s_cmp <= ~bist_busy; s_clr <= 1'b1; end
        OP_BIST:    bist_go <= ~bist_busy;
        OP_CLEAR:   s_acc_rst <= ~bist_busy;
        OP_FSTOP:   s_fstop <= 1'b1;
        OP_AINIT:   s_ainit <= ~bist_busy;
        default: ;
      endcase
    end else if (rx_valid) begin
      if (idx != 8'hFF) idx <= idx + 8'd1;
      s_data <= rx_byte;
      case (op)
        OP_LOAD_W: begin
          s_w_we   <= ~bist_busy;
          s_w_addr <= w_ptr;
          w_ptr    <= (w_ptr == NBYTES - 1) ? 0 : w_ptr + 1'b1;
        end
        OP_SHIFT: if (idx == 8'd0) shift <= rx_byte[4:0];
        OP_LOAD_A, OP_LOAD_AC, OP_LOAD_FC: begin
          s_a_we    <= ~bist_busy;
          s_a_addr  <= a_ptr;
          s_ac_cmp  <= ~bist_busy && (op == OP_LOAD_AC) && (a_ptr == COLS - 1);
          s_fc_last <= ~bist_busy && (op == OP_LOAD_FC) && (a_ptr == COLS - 1);
        end
        OP_FCFG: if (idx == 8'd0) begin f_div <= rx_byte[1:0]; f_samp <= rx_byte[3:2]; f_ebh <= rx_byte[4]; end
        OP_FSTART: begin
          if (idx == 8'd0) m_ptr[23:16] <= rx_byte;
          if (idx == 8'd1) begin m_ptr[15:8] <= rx_byte; s_fstart <= ~bist_busy; end
        end
        OP_AWRITE, OP_ARUN: begin
          if (idx == 8'd0) m_ptr[23:16] <= rx_byte;
          if (idx == 8'd1) m_ptr[15:8]  <= rx_byte;
          if (idx == 8'd2) m_ptr[7:0]   <= rx_byte;
          if (op == OP_AWRITE && idx >= 8'd3) begin  // byte in s_data, its address in m_ptr
            s_awr <= ~bist_busy;
            if (idx != 8'd3) m_ptr <= m_next;       // +1; advances even if the byte is refused
          end
          if (op == OP_ARUN && idx == 8'd3) ar_n[15:8] <= rx_byte;
          if (op == OP_ARUN && idx == 8'd4) begin ar_n[7:0] <= rx_byte; s_arun <= ~bist_busy; end
        end
        default: ;
      endcase
    end
  end

  // ---------------- BIST + mux onto the core ----------------
  wire             b_w_we, b_a_we, b_cmp, b_clr, bist_done, bist_pass;
  wire [WA_W-1:0]  b_w_addr;
  wire [AA_W-1:0]  b_a_addr;
  wire [7:0]       b_data;
  wire [15:0]      bist_sig;
  wire [ROWS*ACC_W-1:0] acc_flat;
  wire [ROWS-1:0]  sat_flags;
  wire             illegal_seen;
  wire [2*NTRIT-1:0] w_flat;

  // ui_in[3]: BIST start pin (rising edge, synchronised)
  reg [2:0] bist_pin_s;
  always @(posedge clk) bist_pin_s <= rst ? 3'b000 : {bist_pin_s[1:0], ui_in[3]};
  wire bist_pin_go = (bist_pin_s[2:1] == 2'b01);

  tmac_bist #(
      .ROWS(ROWS), .COLS(COLS), .ACC_W(ACC_W),
      .ITERS(BIST_ITERS), .SEED(BIST_SEED), .EXPECTED(BIST_EXPECTED)
  ) u_bist (
      .clk(clk), .rst(rst), .go(bist_go | bist_pin_go),
      .busy(bist_busy), .done(bist_done), .pass(bist_pass), .signature(bist_sig),
      .w_we(b_w_we), .w_addr(b_w_addr), .a_we(b_a_we), .a_addr(b_a_addr),
      .data(b_data), .compute(b_cmp), .clear(b_clr), .acc_flat(acc_flat)
  );

  // ---------------- flash weight stream ----------------
  // LOAD_FC: after each vector of COLS activations, compute as soon as the
  // weight chunk for it is in the array, then ask for the next chunk. The
  // compute strobe samples W in its own cycle and the next chunk's first byte
  // lands several cycles later, so the array needs no second weight buffer.
  // An activation write while a compute is still waiting for its weights
  // would corrupt that vector: it sets the sticky OVERRUN flag instead of
  // passing silently.
  wire             f_we, f_busy, f_ready, f_open;
  wire [WA_W-1:0]  f_waddr;
  wire [7:0]       f_wbyte;
  wire             f_sck, f_csn;
  wire [3:0]       f_io_out, f_io_oe;
  reg              fc_pend, f_overrun;

  wire fc_fire  = fc_pend && f_ready && !bist_busy;
  wire f_stop   = s_fstop | bist_go | bist_pin_go;
  wire x_next, x_pause;                    // RAM path: flash next/resume, flash pause

  qspi_fetch #(.CHUNK(NBYTES)) u_fetch (
      .clk(clk), .rst(rst),
      .start(s_fstart), .next(fc_fire | x_next), .stop(f_stop), .pause(x_pause),
      .page(m_ptr[23:8]), .div(f_div), .samp(f_samp), .quad_addr(f_ebh),
      .we(f_we), .waddr(f_waddr), .wbyte(f_wbyte),
      .busy(f_busy), .ready(f_ready), .open_(f_open),
      .sck(f_sck), .csn(f_csn), .io_out(f_io_out), .io_oe(f_io_oe),
      .io_in({uio_in[5], uio_in[4], uio_in[2], uio_in[1]})
  );

  always @(posedge clk) begin
    if (rst || s_acc_rst || s_fstart || f_stop) begin
      fc_pend   <= 1'b0;
      f_overrun <= 1'b0;
    end else begin
      if (s_fc_last)   fc_pend <= 1'b1;
      else if (fc_fire) fc_pend <= 1'b0;
      if (s_a_we && fc_pend && !fc_fire) f_overrun <= 1'b1;
    end
  end

  // ---------------- RAM A activation path (TMAC2C) ----------------
  // One arbiter owns the shared Pmod bus for RAM operations: it waits until
  // no flash fetch is in flight, pauses an open flash stream (/CS high, the
  // held weight chunk stays in the array), runs the RAM command, and leaves
  // the flash paused; the next flash request (LOAD_FC or ARUN) resumes it at
  // the next byte.
  //
  // O5 (opt/m4): one RAM visit per up to M chunks (M = 4 at /2 and /4; 2 at /8, where a 20-byte
  // burst would break tCEM, v2c_02 sec. 3). Bytes 0..9 of a burst go to the array as below; bytes
  // 10..5M-1 (chunks c+2..c+M-1) go to an activation buffer, copied into the array (X_LOADB, 5 clk,
  // while the flash fetches that chunk's weights) after each compute. With M_eff = 2 every visit
  // is exactly C's.
  //
  // C: ARUN, one RAM visit per two chunks (m = 2), with no activation buffer:
  // the visit starts with chunk c's weights already in the array. The RAM
  // burst's bytes go straight into the array's activation registers; after
  // byte 4 chunk c is computed (W and a are sampled in that cycle), and bytes
  // 5..9 then overwrite the registers with chunk c+1's activations. After the
  // burst the flash resumes and fetches chunk c+1; it is computed as soon as
  // it is in, together with the request for chunk c+2, exactly as LOAD_FC.
  localparam [3:0] X_IDLE = 4'd0, X_ACQ = 4'd1, X_GO = 4'd2, X_WAITR = 4'd3,
                   X_RCHK = 4'd4, X_RGO = 4'd5, X_BURST = 4'd6, X_NEXT = 4'd7,
                   X_WAITW = 4'd8, X_FIRE = 4'd9, X_LOADB = 4'd10;
  localparam integer M  = 4;               // O5: chunks per RAM visit at /2 and /4
  localparam integer XB = 5 * (M - 2);     // buffered activation bytes
  localparam [2:0]   M_VIS = M;
  localparam [1:0] XK_INIT = 2'd0, XK_WRITE = 2'd1;

  reg  [3:0]  x_state;
  reg  [1:0]  x_kind;
  reg         x_init, x_err_div, x_err_stream, x_overrun, x_noinit, x_abort, x_blocked;
  reg  [7:0]  x_wdata;
  reg  [2:0]  x_vis;                       // chunks in this visit (1..M)
  reg  [2:0]  x_left;                      // chunks of this visit not yet computed after the first
  reg  [1:0]  x_bj;                        // buffered chunk to load next (0 = chunk c+2)
  reg  [2:0]  x_lb;                        // byte being copied in X_LOADB
  wire [2:0]  x_meff  = (f_div == 2'd2) ? 3'd2 : M_VIS;   // /8: 10-byte bursts (tCEM)
  wire [2:0]  x_vis_n = (ar_n < {13'd0, x_meff}) ? ar_n[2:0] : x_meff;
  assign x_vis_w = x_vis;
  reg         x_cmp1;                      // compute the visit's first chunk (cycle after byte 4)

  wire        r_busy, r_rd_we, r_sck, r_csn;
  wire [4:0]  r_rd_idx;
  wire [3:0]  r_io_out, r_io_oe;
  wire [7:0]  r_rd_byte;
  // FSTOP or BIST ends an ARUN between RAM commands: the RAM command in flight
  // always completes (a /CE cut mid-instruction or mid-write would leave the
  // RAM with a partial command), then the run stops. ASTAT shows busy until then.
  wire        x_abort_now = (x_state != X_IDLE) && (s_fstop | bist_go | bist_pin_go);
  wire        x_div_bad = (f_div == 2'd3);           // clk/16: no useful burst fits in tCEM
  wire        x_fire = (x_state == X_FIRE) && f_ready && !f_busy && !bist_busy;

  assign x_busy  = (x_state != X_IDLE) || r_busy;
  assign x_pause = (x_state == X_ACQ || x_state == X_RCHK) && !f_busy && f_open;
  assign x_next  = (x_state == X_NEXT) | x_fire;
  assign x_dec   = x_cmp1 | x_fire;
  assign x_adv   = x_fire && (ar_n != 16'd1) && (x_left == 3'd1);   // last chunk of a visit

  psram_ctl #(.NB_W(5)) u_ram (
      .clk(clk), .rst(rst), .abort(1'b0),
      .div(f_div), .samp(f_samp),
      .do_reset(x_state == X_GO && x_kind == XK_INIT),
      .do_write(x_state == X_GO && x_kind == XK_WRITE),
      .do_read (x_state == X_RGO),
      .addr(m_ptr), .wdata(x_wdata), .nbytes({x_vis, 2'b00} + {2'b00, x_vis}),
      .busy(r_busy), .rd_we(r_rd_we), .rd_idx(r_rd_idx), .rd_byte(r_rd_byte),
      .sck(r_sck), .csn(r_csn), .io_out(r_io_out), .io_oe(r_io_oe),
      .io_in({uio_in[5], uio_in[4], uio_in[2], uio_in[1]})
  );

  always @(posedge clk) begin
    if (rst) begin
      x_state <= X_IDLE; x_kind <= XK_INIT;
      x_init <= 1'b0; x_err_div <= 1'b0; x_err_stream <= 1'b0; x_overrun <= 1'b0;
      x_noinit <= 1'b0; x_abort <= 1'b0; x_blocked <= 1'b0;
      x_wdata <= 8'd0; x_vis <= 3'd0; x_left <= 3'd0; x_bj <= 2'd0; x_lb <= 3'd0; x_cmp1 <= 1'b0;
    end else begin
      x_cmp1 <= (x_state == X_BURST) && r_rd_we && (r_rd_idx == 5'd4) && !x_abort_now;
      if (a_blocked) x_blocked <= 1'b1;
      if (x_abort_now) begin
        x_state <= X_IDLE;
        x_abort <= 1'b1;
      end else case (x_state)
        X_IDLE: if (!r_busy) begin
          if (s_ainit) begin
            // AINIT clears the sticky RAM flags and (re)initialises the RAM
            {x_err_div, x_err_stream, x_overrun, x_noinit, x_abort, x_blocked} <= 6'd0;
            x_init <= 1'b0;
            if (x_div_bad) x_err_div <= 1'b1;
            else begin x_kind <= XK_INIT; x_state <= X_ACQ; end
          end else if (s_awr) begin
            if (!x_init) x_noinit <= 1'b1;
            else if (x_div_bad) x_err_div <= 1'b1;
            else begin x_kind <= XK_WRITE; x_wdata <= s_data; x_state <= X_ACQ; end
          end else if (s_arun && ar_n != 16'd0) begin
            if (!x_init) x_noinit <= 1'b1;
            else if (x_div_bad) x_err_div <= 1'b1;
            else x_state <= X_RCHK;
          end
        end
        X_ACQ: if (!f_busy && !f_open) x_state <= X_GO;
        X_GO:  x_state <= X_WAITR;           // the RAM sequencer is busy from the next cycle
        X_WAITR: if (!r_busy) begin
          x_state <= X_IDLE;
          if (x_kind == XK_INIT) x_init <= 1'b1;
        end
        X_RCHK: if (!f_busy) begin
          if (!f_ready) begin x_err_stream <= 1'b1; x_state <= X_IDLE; end
          else if (!f_open) begin
            x_vis <= x_vis_n; x_left <= x_vis_n - 3'd1; x_bj <= 2'd0; x_state <= X_RGO;
          end
        end
        X_RGO:   x_state <= X_BURST;
        X_BURST: if (!r_busy) x_state <= X_NEXT;
        X_NEXT:  x_state <= (x_left != 3'd0) ? X_WAITW : X_IDLE;   // resume the flash: chunk c+1 (or the prefetch)
        X_WAITW: x_state <= X_FIRE;
        X_FIRE:  if (x_fire) begin
          x_left <= x_left - 3'd1;
          if (ar_n == 16'd1) x_state <= X_IDLE;     // done; the prefetch runs on, as after LOAD_FC
          else if (x_left == 3'd1) x_state <= X_RCHK;   // visit done: m_ptr += 5 x_vis (x_adv)
          else begin x_state <= X_LOADB; x_lb <= 3'd0; end   // copy the next buffered chunk
        end
        X_LOADB: begin                    // the flash fetches this chunk's weights meanwhile
          x_lb <= x_lb + 3'd1;
          if (x_lb == 3'd4) begin x_state <= X_FIRE; x_bj <= x_bj + 2'd1; end
        end
        default: x_state <= X_IDLE;
      endcase
      if (s_awr && x_busy) x_overrun <= 1'b1;   // byte arrived while the RAM was busy: dropped
    end
  end

  // activations from the RAM burst go straight into the array: byte i -> a[i mod 5]
  wire           x_a_we   = (x_state == X_BURST) && r_rd_we && (r_rd_idx < 5'd10);
  wire [4:0]     x_a_idx  = (r_rd_idx >= 5'd5) ? r_rd_idx - 5'd5 : r_rd_idx;
  // O5 activation buffer: burst bytes 10.. (chunks c+2..), asynchronous reset (no power-on X: the
  // post-reset scan reads every named net)
  reg  [7:0]     x_buf [0:XB-1];
  wire           x_buf_we = (x_state == X_BURST) && r_rd_we && (r_rd_idx >= 5'd10);
  wire [4:0]     x_buf_wi = r_rd_idx - 5'd10;
  wire           x_lb_we  = (x_state == X_LOADB);
  wire [7:0]     x_buf_rd = x_buf[{x_bj, 2'b00} + {1'b0, x_bj} + {2'b00, x_lb}];
  integer        xbi;
  always @(posedge clk or posedge rst) begin
    if (rst) begin
      for (xbi = 0; xbi < XB; xbi = xbi + 1) x_buf[xbi] <= 8'd0;
    end else if (x_buf_we) begin
      x_buf[x_buf_wi] <= r_rd_byte;
    end
  end

  wire c_w_we = bist_busy ? b_w_we : (f_we | s_w_we);

  tmac_core #(.ROWS(ROWS), .COLS(COLS), .ACC_W(ACC_W)) u_core (
      .clk(clk), .rst(rst),
      .w_we   (c_w_we),
      .w_addr (bist_busy ? b_w_addr : f_we ? f_waddr : s_w_addr),
      .w_byte (bist_busy ? b_data   : f_we ? f_wbyte : s_data),
      .a_we   (bist_busy ? b_a_we   : (s_a_we | x_a_we | x_lb_we)),
      .a_addr (bist_busy ? b_a_addr : x_a_we ? x_a_idx[AA_W-1:0] : x_lb_we ? x_lb[AA_W-1:0] : s_a_addr),
      .a_byte (bist_busy ? b_data   : x_a_we ? r_rd_byte : x_lb_we ? x_buf_rd : s_data),
      .compute(bist_busy ? b_cmp    : (s_cmp | fc_fire | x_cmp1 | x_fire)),
      .clear  (bist_busy ? b_clr    : s_clr),
      .acc_rst(s_acc_rst | bist_go | bist_pin_go),
      .acc_flat(acc_flat), .sat_flags(sat_flags),
      .illegal_seen(illegal_seen), .w_flat(w_flat)
  );

  // ---------------- requantised readout ----------------
  // One shared shifter on the readout path: the row selected by the byte
  // index is shifted and saturated, exactly as the FPGA's sat16_shift:
  // arithmetic shift (floor division for negatives), then clamp to int16.
  reg  [$clog2(ROWS)-1:0] rsel;
  reg  signed [ACC_W-1:0] racc;
  wire signed [ACC_W-1:0] rshift = racc >>> shift;
  wire rs_hi = (rshift >  $signed(32'sd32767));
  wire rs_lo = (rshift < -$signed(32'sd32768));
  wire [15:0] rsat16 = rs_hi ? 16'h7FFF : rs_lo ? 16'h8000 : rshift[15:0];

  // Sticky RSAT: set when a READ_ACC byte that came from a clamped value
  // has been sent; cleared by CLEAR and reset. (A live "would clamp" flag
  // needed a shifter per row: four 24-bit barrel shifters for one bit.)
  reg any_rsat;
  always @(posedge clk) begin
    if (rst || s_acc_rst || bist_go || bist_pin_go)
      any_rsat <= 1'b0;
    else if (spi_active && rx_valid && have_op && op == OP_READ_A && idx < NOUT_B && (rs_hi || rs_lo))
      any_rsat <= 1'b1;
  end

  // ---------------- MISO data ----------------
  wire [7:0] sat_byte = sat_flags;          // zero-extends (ROWS <= 8)
  wire [7:0] status = {1'b1, bist_busy, bist_done, bist_pass,
                       illegal_seen, |sat_flags, any_rsat, 1'b1};
  wire [7:0] fstat  = {f_open, f_busy, f_ready, fc_pend, f_overrun, 3'b010};
  wire [7:0] fcfg   = {3'b000, f_ebh, f_samp, f_div};
  // 0x00 after reset; TMAC2 answers 0xA3 with STATUS (bit 7 = 1): feature detect
  wire [7:0] astat  = {x_busy, x_init, x_err_div, x_err_stream, x_overrun, x_noinit, x_abort, x_blocked};

  // Next byte to send. While the opcode is being received the host gets
  // STATUS; afterwards byte idx of the selected stream.
  reg [7:0] raw_byte, w_byte_out;
  integer j;
  always @* begin
    rsel = idx[$clog2(ROWS):1];
    racc = acc_flat[rsel*ACC_W +: ACC_W];
    raw_byte = 8'd0;
    for (j = 0; j < NRAW_B; j = j + 1)
      if (idx == j)
        raw_byte = acc_flat[(j / RAW_B) * ACC_W + (RAW_B - 1 - (j % RAW_B)) * 8 +: 8];
    w_byte_out = 8'd0;
    for (j = 0; j < NW_B; j = j + 1)
      if (idx == j)
        w_byte_out = {(4*j+3 < NTRIT) ? w_flat[2*(4*j+3) +: 2] : 2'b00,
                      (4*j+2 < NTRIT) ? w_flat[2*(4*j+2) +: 2] : 2'b00,
                      (4*j+1 < NTRIT) ? w_flat[2*(4*j+1) +: 2] : 2'b00,
                                        w_flat[2*(4*j)   +: 2]};
  end

  always @* begin
    if (!have_op) tx_byte = status;
    else case (op)
      OP_STATUS: tx_byte = (idx == 8'd0) ? sat_byte : status;
      OP_READ_A: tx_byte = (idx >= NOUT_B) ? 8'd0 : idx[0] ? rsat16[7:0] : rsat16[15:8];
      OP_READ_R: tx_byte = raw_byte;
      OP_READ_W: tx_byte = w_byte_out;
      OP_READ_S: tx_byte = (idx == 8'd0) ? bist_sig[15:8] : (idx == 8'd1) ? bist_sig[7:0] : 8'd0;
      OP_FSTAT:  tx_byte = (idx == 8'd0) ? fstat : (idx == 8'd1) ? fcfg : 8'd0;
      OP_ASTAT:  tx_byte = (idx == 8'd0) ? astat : 8'd0;
      default:   tx_byte = status;
    endcase
  end

  // ---------------- pins ----------------
  // uio follows the TT QSPI Pmod: [0] flash /CS, [1] IO0, [2] IO1, [3] SCK,
  // [4] IO2, [5] IO3, [6] RAM A /CS, [7] RAM B /CS. RAM B is never selected.
  // The flash and RAM A share SCK and IO0..IO3; the arbiter guarantees that
  // at most one of them is selected and the other's SCK is low, so the OR is
  // safe. With the RAM idle (r_* low, r_csn high) every bit equals TMAC2's.
  // O2: the flash drives IO1..IO3 only during an EBh address/mode phase (f_io_oe[3:1]); it and the RAM
  // are never selected together, so their enables never overlap and the ORs below are safe. With
  // f_ebh = 0, f_io_oe[3:1] = 0 and every bit equals C's.
  assign uo_out  = {spi_active, bist_busy, |sat_flags, illegal_seen,
                    bist_pass, bist_done, f_ready, miso};
  wire [3:0] p_io_out = (r_io_oe & r_io_out) | (f_io_oe & f_io_out);
  assign uio_out = {1'b1, r_csn, p_io_out[3], p_io_out[2], f_sck | r_sck,
                    p_io_out[1], r_io_oe[0] ? r_io_out[0] : f_io_out[0], f_csn};
  assign uio_oe  = {1'b1, 1'b1, r_io_oe[3] | f_io_oe[3], r_io_oe[2] | f_io_oe[2], 1'b1,
                    r_io_oe[1] | f_io_oe[1], f_io_oe[0] | r_io_oe[0], 1'b1};

  wire _unused = &{ena, ui_in[7:4], uio_in[7:6], uio_in[3], uio_in[0], 1'b0};

endmodule
