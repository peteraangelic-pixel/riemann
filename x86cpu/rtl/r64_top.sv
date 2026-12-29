// r64_top.sv - modul najwyzszego poziomu: rdzen + I-cache + D-cache (Faza 1).
// Interfejs zewnetrzny zgodny z DESIGN.md: clk/rst, magistrala pamieci 64-bit.
`include "r64_pkg.sv"
import r64_pkg::*;

module r64_top (
  input  logic         clk,
  input  logic         rst,
  // zewnetrzna pamiec (RAM) - interfejs 64-bit
  output logic [63:0]  mem_addr,
  output logic         mem_req,
  output logic         mem_we,
  output logic [63:0]  mem_wdata,
  input  logic [63:0]  mem_rdata,
  input  logic         mem_ack,
  output logic         halted
);
  logic [63:0] ic_addr, ic_data;
  logic        ic_valid;
  logic        dc_valid, dc_we;
  logic [63:0] dc_addr, dc_wdata, dc_rdata;
  logic [2:0]  dc_sz;

  r64_cache #(.SIZE(64*1024)) u_icache (
    .clk(clk), .rst(rst),
    .req_valid(1'b1), .req_addr(ic_addr), .req_we(1'b0), .req_sz(3'b000),
    .req_wdata('0), .resp_valid(ic_valid), .resp_rdata(ic_data),
    .mem_addr(), .mem_req(), .mem_we(), .mem_wdata(), .mem_rdata(mem_rdata), .mem_ack(mem_ack)
  );

  r64_cache #(.SIZE(64*1024)) u_dcache (
    .clk(clk), .rst(rst),
    .req_valid(dc_valid), .req_addr(dc_addr), .req_we(dc_we), .req_sz(dc_sz),
    .req_wdata(dc_wdata), .resp_valid(), .resp_rdata(dc_rdata),
    .mem_addr(mem_addr), .mem_req(mem_req), .mem_we(mem_we),
    .mem_wdata(mem_wdata), .mem_rdata(mem_rdata), .mem_ack(mem_ack)
  );

  r64_pipeline u_core (
    .clk(clk), .rst(rst),
    .ic_req_addr(ic_addr), .ic_resp_data(ic_data), .ic_resp_valid(ic_valid),
    .dc_req_valid(dc_valid), .dc_req_addr(dc_addr), .dc_req_we(dc_we),
    .dc_req_sz(dc_sz), .dc_req_wdata(dc_wdata),
    .dc_resp_valid(mem_ack), .dc_resp_rdata(dc_rdata),
    .halted(halted)
  );

endmodule
