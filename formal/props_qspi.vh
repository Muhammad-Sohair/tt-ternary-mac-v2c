// SPDX-License-Identifier: Apache-2.0
// Track B item 3: properties of qspi_fetch, included inside the module under `ifdef FORMAL only.

// Registers start arbitrary; checks begin one clk after the first reset (as in props_top.vh).
  reg fv_reset_seen = 1'b0;
  always @(posedge clk) if (rst) fv_reset_seen <= 1'b1;

`ifdef P_EBH
  // (5) An EBh command always sends mode bits M7-M0 = FFh: in the two mode clocks (bitn 2 and 1) all four
  //     IOs are driven and carry Fh. Also: the instruction goes out MSB first on IO0 alone (EBh: bitn
  //     16..9; 6Bh: bitn 32..25), and IO1..IO3 are never driven by a 6Bh command.
  // bit indices kept in range (an out-of-range select is x, which the proof tools reject)
  wire [5:0] fv_iq = bitn - 6'd9;
  wire [5:0] fv_i6 = bitn - 6'd25;
  always @* if (fv_reset_seen) begin
    if (state == S_CMD && ebh_q && (bitn == 6'd2 || bitn == 6'd1))
      assert (io_out == 4'hF && io_oe == 4'hF);
    if (state == S_CMD && ebh_q && bitn > 6'd8)
      assert (io_oe == 4'b0001 && io_out[0] == CMD_Q[fv_iq[2:0]]);
    if (state == S_CMD && !ebh_q && bitn > 6'd24)
      assert (io_oe == 4'b0001 && io_out[0] == CMD[fv_i6[2:0]]);
    if (!ebh_q)
      assert (io_oe[3:1] == 3'b000);
  end
  // Helper invariants (inductive strengthening; each is also a checked property): the command phase
  // drives IO0 with /CS low and counts bitn down from 16 (EBh) or 32 (6Bh) to 1; IO1..IO3 are driven
  // exactly in the EBh address/mode clocks; outside the command phase nothing is driven.
  always @* if (fv_reset_seen) begin
    if (state == S_CMD) begin
      assert (oe_q && !csn_q && bitn >= 6'd1);
      assert (bitn <= (ebh_q ? 6'd16 : 6'd32));
      assert (oeq_q == (ebh_q && bitn <= 6'd8));
    end else begin
      assert (!oe_q && !oeq_q);
    end
  end
`endif

`ifdef P_RESUME
  // (3) The flash resumes at the right byte: fv_next, built only from the module's interface (FSTART
  //     page, bytes handed to the array on `we`), is the address of the next byte to deliver. Every
  //     command - the first open and every re-open after a pause - must put exactly that address on the
  //     IO lines: 6Bh bit by bit on IO0 (bitn 24..1, MSB first), EBh nibble by nibble (bitn 8..3).
  reg [23:0] fv_next = 24'd0;
  always @(posedge clk) begin
    if (rst)                   fv_next <= 24'd0;
    else if (stop)             fv_next <= fv_next;
    else if (start)            fv_next <= {page, 8'h00};
    else if (we)               fv_next <= fv_next + 24'd1;
  end
  wire [5:0] fv_b  = bitn - 6'd1;              // 6Bh: address bit on IO0
  wire [5:0] fv_n  = bitn - 6'd3;              // EBh: address nibble 0..5
  wire [4:0] fv_nb = {fv_n[2:0], 2'b00};       // its lowest bit
  // (ptr has an asynchronous reset: it reads 0 in the cycle rst rises, the shadow one clk later, so the
  //  comparisons skip reset cycles)
  always @* if (fv_reset_seen && !rst && state == S_CMD) begin
    if (!ebh_q && bitn <= 6'd24) assert (io_oe[0] && io_out[0] == fv_next[fv_b[4:0]]);
    if (ebh_q && bitn <= 6'd8 && bitn >= 6'd3) assert (io_oe == 4'hF && io_out == fv_next[fv_nb +: 4]);
  end
  // helper: the shadow and the real pointer agree, and the command phase keeps bitn in range
  always @* if (fv_reset_seen && !rst) begin
    assert (fv_next == ptr);
    if (state == S_CMD) assert (bitn >= 6'd1 && bitn <= (ebh_q ? 6'd16 : 6'd32));
  end
`endif
