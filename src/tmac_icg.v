/*
 * Copyright (c) 2026 Muhammad Sohair Khan
 * SPDX-License-Identifier: Apache-2.0
 *
 * Integrated clock gate (Track B item 2, opt/cg-coarse). gclk follows clk in the cycles whose enable was
 * high during the preceding low phase of clk; otherwise gclk stays low (no glitches: the enable is
 * captured while clk is low).
 *
 * Synthesis: the sky130 integrated clock-gate cell (latch + AND). Simulation (RTL only): the enable is
 * sampled on the falling edge, which equals the cell's latch output at the next rising edge because every
 * enable here comes from registers on clk (it changes only just after a rising edge). A negedge register
 * instead of a latch keeps the lint and RTL models latch-free.
 */

`default_nettype none

module tmac_icg (
    input  wire clk,
    input  wire en,
    output wire gclk
);
`ifdef SYNTHESIS
  sky130_fd_sc_hd__dlclkp_1 u_icg (.CLK(clk), .GATE(en), .GCLK(gclk));
`else
  reg en_q;
  always @(negedge clk) en_q <= en;
  assign gclk = clk & en_q;
`endif
endmodule

`default_nettype wire
