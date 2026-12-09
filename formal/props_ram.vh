// SPDX-License-Identifier: Apache-2.0
// Track B item 3, owner's fallback (9 Dec, one attempt): P_TCEM split into small counters, included inside
// psram_ctl under `ifdef FORMAL only. Composition (by hand, notes/v2c_09): while /CE is low, every SCK phase
// lasts at most 2^div clk (T2), there are at most 80 SCK edges (T3), so at most 81 phases; the divider is
// never /16 and does not change (T1), so 2^div <= 4; the drain lasts at most 8 clk (T4) and /CE rises on the
// clk after S_END is entered. /CE-low time <= 81 * 4 + 8 + 1 = 333 clk < 400 clk (tCEM 8 us at 50 MHz).
  reg fv_reset_seen = 1'b0;
  always @(posedge clk) if (rst) fv_reset_seen <= 1'b1;

`ifdef P_TCEM_SPLIT
  reg [1:0] fv_div_q = 2'd0;
  reg       fv_csn_q = 1'b1;
  reg       fv_sck_q = 1'b0;
  reg [6:0] fv_edges = 7'd0;
  reg [3:0] fv_drain = 4'd0;
  always @(posedge clk) begin
    fv_div_q <= div;
    fv_csn_q <= csn_q;
    fv_sck_q <= sck_q;
    fv_edges <= (rst || csn_q) ? 7'd0 : (fv_edges == 7'h7F) ? fv_edges : fv_edges + (sck_q != fv_sck_q);
    fv_drain <= (rst || state != S_DRAIN) ? 4'd0 : (fv_drain == 4'hF) ? fv_drain : fv_drain + 4'd1;
  end
  wire fv_running = (state == S_CMD) || (state == S_ADDR) || (state == S_WAIT) || (state == S_DATA);
  always @* if (fv_reset_seen && !rst) begin
    if (!csn_q) assert (div != 2'd3);                          // T1: never /16 while selected
    if (!csn_q && !fv_csn_q) assert (div == fv_div_q);         // T1: divider constant while selected
    if (fv_running) assert (hcnt <= half);                     // T2: a phase is at most half+1 = 2^div clk
    assert (fv_edges <= 7'd80);                                // T3: at most 80 SCK edges per /CE-low
    assert (fv_drain <= 4'd8);                                 // T4: drain bounded
    if (!csn_q) assert (fv_running || state == S_DRAIN || state == S_END);   // /CE low only in these states
    if (state == S_END) assert (cnt <= 5'd3);
  end
`endif
