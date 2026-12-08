// SPDX-License-Identifier: Apache-2.0
// Sizing model only (Track B item 7), not design RTL: a K-byte activation buffer, one write port (host
// side, registered) and one byte-wide read port (core side). LATCH=1 stores each byte in transparent-high
// latches enabled by a decoded write strobe (the usual latch-RAM style: data and address held in flops,
// one latch row open at a time); LATCH=0 stores it in enable flops for comparison.
// usage: tools/area/vbuf_size.sh (Yosys, sky130_fd_sc_hd tt)
`default_nettype none
module vbuf_size #(
    parameter K     = 512,
    parameter LATCH = 1
) (
    input  wire                  clk,
    input  wire                  we,
    input  wire [$clog2(K)-1:0]  waddr,
    input  wire [7:0]            wdata,
    input  wire [$clog2(K)-1:0]  raddr,
    output wire [7:0]            rdata
);
  reg                 we_q;
  reg [$clog2(K)-1:0] waddr_q;
  reg [7:0]           wdata_q;
  always @(posedge clk) begin
    we_q    <= we;
    waddr_q <= waddr;
    wdata_q <= wdata;
  end

  reg [7:0] mem [0:K-1];
  genvar i;
  generate
    for (i = 0; i < K; i = i + 1) begin : g_row
      if (LATCH) begin : g_lat
        always @* if (we_q && !clk && waddr_q == i) mem[i] = wdata_q;   // open in the low phase
      end else begin : g_ff
        always @(posedge clk) if (we_q && waddr_q == i) mem[i] <= wdata_q;
      end
    end
  endgenerate

  assign rdata = mem[raddr];
endmodule
`default_nettype wire
