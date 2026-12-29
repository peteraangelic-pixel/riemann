// r64_cache.sv - prosta pamiec podręczna I/D 64 KiB, direct-mapped, write-back
// (Faza 1). Faza 2/3: L1 64K 8-way + L2 1M + L3 32M (patrz DESIGN.md §Cache).
`include "r64_pkg.sv"
import r64_pkg::*;

module r64_cache #(
  parameter int SIZE  = 64 * 1024,
  parameter int LINE  = 64,
  parameter int WAYS  = 1
) (
  input  logic         clk,
  input  logic         rst,
  input  logic         req_valid,
  input  logic [63:0]  req_addr,
  input  logic         req_we,
  input  logic [2:0]   req_sz,      // 1/2/4/8 bajtow (3'b001..3'b000=8)
  input  logic [63:0]  req_wdata,
  output logic         resp_valid,
  output logic [63:0]  resp_rdata,
  // strona pamieci (w Faza 1 to cala przestrzen adresowa = RAM emulatora)
  output logic [63:0]  mem_addr,
  output logic         mem_req,
  output logic         mem_we,
  output logic [63:0]  mem_wdata,
  input  logic [63:0]  mem_rdata,
  input  logic         mem_ack
);
  localparam int LINES = SIZE / LINE;
  localparam int IDX_W = $clog2(LINES);
  localparam int LINE_W = $clog2(LINE);

  logic [63-LINE_W-1:0] tag [0:LINES-1];
  logic [LINE-1:0]      data [0:LINES-1];
  logic                 valid [0:LINES-1];

  logic [IDX_W-1:0] idx;
  logic [63:IDX_W+6] tag_addr;
  logic hit;

  assign idx = req_addr[IDX_W+5:6];
  assign tag_addr = req_addr[63:IDX_W+6];
  assign hit = req_valid && valid[idx] && (tag[idx] == tag_addr);

  always_comb begin
    resp_valid = 1'b0; resp_rdata = '0;
    mem_req = 1'b0; mem_addr = req_addr; mem_we = 1'b0; mem_wdata = req_wdata;
    if (req_valid) begin
      if (hit) begin
        resp_valid = 1'b1;
        resp_rdata = data[idx][req_addr[5:0] * 8 +: 8]; // uproszczony odczyt 8B
      end else begin
        mem_req = 1'b1;  // miss -> pobierz linię z RAM (bez czekania na ack w szkielecie)
      end
    end
  end

  always_ff @(posedge clk) begin
    if (rst) begin
      for (int i = 0; i < LINES; i++) valid[i] <= 1'b0;
    end else if (mem_req && mem_ack && !mem_we) begin
      data[idx]  <= {mem_rdata, data[idx][LINE-1:64]}; // przesuniecie linii (placeholder)
      tag[idx]   <= tag_addr;
      valid[idx] <= 1'b1;
    end else if (req_valid && req_we && hit) begin
      data[idx][req_addr[5:0] * 8 +: 8] <= req_wdata[7:0];
    end
  end

endmodule
