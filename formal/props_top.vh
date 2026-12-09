// SPDX-License-Identifier: Apache-2.0
// Track B item 3: properties of the top level (tt_um_msohair_tmac2c), included inside the module under
// `ifdef FORMAL only (synthesis and simulation never see this file). One property group per define, so
// each proof (formal/run_formal.py) carries only its own assertions.

`ifdef P_SELECT
  // (1) The flash and RAM A are never selected together; RAM B is never selected; the select lines and
  //     SCK are always driven; the unselected device's SCK is low; the two controllers never drive IO
  //     together.
  always @* begin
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
  reg [9:0] fv_cem;
  always @(posedge clk) fv_cem <= r_csn ? 10'd0 : (fv_cem == 10'h3FF) ? fv_cem : fv_cem + 10'd1;
  always @* assert (fv_cem <= `CEM_CLK);
`endif
