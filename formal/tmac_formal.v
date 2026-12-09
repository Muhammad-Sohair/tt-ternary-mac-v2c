// SPDX-License-Identifier: Apache-2.0
// Formal harness (Track B item 3): the chip with every input free (host SPI pins, the QSPI Pmod's IO,
// rst_n), ena = 1. The proof scripts (formal/run_formal.py) hold rst_n low for the first cycles and start
// checking after that; from then on any input sequence is allowed unless a property's own assumptions say
// otherwise.
`default_nettype none
module tmac_formal (
    input wire       clk,
    input wire       rst_n,
    input wire [7:0] ui_in,
    input wire [7:0] uio_in
);
  wire [7:0] uo_out, uio_out, uio_oe;
  tt_um_msohair_tmac2c dut (
      .ui_in(ui_in), .uo_out(uo_out), .uio_in(uio_in), .uio_out(uio_out), .uio_oe(uio_oe),
      .ena(1'b1), .clk(clk), .rst_n(rst_n)
  );
`ifdef SPI_SPEC
  // Host SPI within the chip's limit (spi_slave.v, docs/info.md): f_SCK <= f_clk / 16, i.e. SCK holds each
  // level for at least 8 clk. (ui_in[0] = SCK; CS_n and MOSI stay free.)
  reg       fv_sck_q = 1'b0;
  reg [3:0] fv_sck_age = 4'd15;              // clk since SCK last changed, saturating
  always @(posedge clk) begin
    fv_sck_q   <= ui_in[0];
    fv_sck_age <= (ui_in[0] != fv_sck_q) ? 4'd0 : (fv_sck_age == 4'd15) ? 4'd15 : fv_sck_age + 4'd1;
  end
  always @* if (ui_in[0] != fv_sck_q) assume (fv_sck_age >= 4'd7);
`endif
endmodule
`default_nettype wire
