// SPDX-License-Identifier: Apache-2.0
// Track B item 3: properties of qspi_fetch, included inside the module under `ifdef FORMAL only.

`ifdef P_EBH
  // (5) An EBh command always sends mode bits M7-M0 = FFh: in the two mode clocks (bitn 2 and 1) all four
  //     IOs are driven and carry Fh. Also: the instruction goes out MSB first on IO0 alone (EBh: bitn
  //     16..9; 6Bh: bitn 32..25), and IO1..IO3 are never driven by a 6Bh command.
  always @* begin
    if (state == S_CMD && ebh_q && (bitn == 6'd2 || bitn == 6'd1))
      assert (io_out == 4'hF && io_oe == 4'hF);
    if (state == S_CMD && ebh_q && bitn > 6'd8)
      assert (io_oe == 4'b0001 && io_out[0] == CMD_Q[bitn - 6'd9]);
    if (state == S_CMD && !ebh_q && bitn > 6'd24)
      assert (io_oe == 4'b0001 && io_out[0] == CMD[bitn - 6'd25]);
    if (!ebh_q)
      assert (io_oe[3:1] == 3'b000);
  end
  // Helper invariants (inductive strengthening; each is also a checked property): the command phase
  // drives IO0 with /CS low and counts bitn down from 16 (EBh) or 32 (6Bh) to 1; IO1..IO3 are driven
  // exactly in the EBh address/mode clocks; outside the command phase nothing is driven.
  always @* begin
    if (state == S_CMD) begin
      assert (oe_q && !csn_q && bitn >= 6'd1);
      assert (bitn <= (ebh_q ? 6'd16 : 6'd32));
      assert (oeq_q == (ebh_q && bitn <= 6'd8));
    end else begin
      assert (!oe_q && !oeq_q);
    end
  end
`endif
