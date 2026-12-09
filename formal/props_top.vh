// SPDX-License-Identifier: Apache-2.0
// Track B item 3: properties of the top level (tt_um_msohair_tmac2c), included inside the module under
// `ifdef FORMAL only (synthesis and simulation never see this file). One property group per define, so
// each proof carries only its own assertions.
//
// Every register starts with an arbitrary value. fv_reset_seen goes high one clk after the synchronised
// reset was first high, i.e. once every reset register holds its reset value; properties are checked from
// then on, with any input sequence (rst_n included) after that.
  reg fv_reset_seen = 1'b0;
  always @(posedge clk) if (rst) fv_reset_seen <= 1'b1;

`ifdef P_SELECT
  // (1) The flash and RAM A are never selected together; RAM B is never selected; the select lines and
  //     SCK are always driven; the unselected device's SCK is low; the two controllers never drive IO
  //     together.
  always @* if (fv_reset_seen) begin
    assert (f_csn || r_csn);
    assert (uio_out[7] && uio_oe[7]);
    assert (uio_oe[0] && uio_oe[6] && uio_oe[3]);
    if (!r_csn) assert (!f_sck);
    if (!f_csn) assert (!r_sck);
    assert ((f_io_oe & r_io_oe) == 4'd0);
  end
`endif

`ifdef P_TCEM
  // (2) RAM A's /CE is never low for more than CEM_CLK clk: tCEM = 8 us (APS6404L Table 10) is 400 clk
  //     at 50 MHz and 480 at 60 MHz, so 400 covers both.
`ifndef CEM_CLK
`define CEM_CLK 400
`endif
  reg [9:0] fv_cem = 10'd0;
  // (the counter restarts with reset: a /CE-low interval cannot span a reset, which raises /CE)
  always @(posedge clk) fv_cem <= (rst || r_csn) ? 10'd0 : (fv_cem == 10'h3FF) ? fv_cem : fv_cem + 10'd1;
  always @* if (fv_reset_seen) assert (fv_cem <= `CEM_CLK);
`endif

`ifdef P_LEMMA19
  // (6) Mutant #19's lemma (notes/v2c_05 sec. 2, steps 2-6): the arbiter never waits in X_ACQ while the
  //     flash is held open (S_HOLD: !f_busy && f_open) in the same cycle as a flash `next`. With it, the
  //     mutant (X_ACQ not waiting for !f_open) only ever starts the RAM after the flash has paused. Holds
  //     only for a host within the SPI limit: run with -DSPI_SPEC (tmac_formal.v assumptions).
  always @* if (fv_reset_seen) assert (!(x_state == X_ACQ && !f_busy && f_open && (fc_fire | x_next)));
`endif

`ifdef P_LEMMA19H
  // Owner's fallback (9 Dec, one attempt): the #19 lemma with the hand proof's key step as a helper invariant:
  // while the arbiter acquires the bus (X_ACQ), a pending LOAD_FC compute never coexists with a flash fetch in
  // flight (the request needs >= 6 SPI bytes after the fetch began, >= 768 clk at f_SCK <= f_clk/16, and a
  // fetch at /8 or faster ends within 392 clk). Run with -DSPI_SPEC.
  always @* if (fv_reset_seen) begin
    assert (!(x_state == X_ACQ && fc_pend && f_busy));
    assert (!(x_state == X_ACQ && !f_busy && f_open && (fc_fire | x_next)));
  end
`endif
