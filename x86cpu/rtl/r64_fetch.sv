// r64_fetch.sv - stopien IF: licznik programu + prosty predyktor (Faza 1: statyczny
// "nie skacz", z buforem BTB 32 wpisy; Faza 2: TAGE - patrz DESIGN.md §Predykcja).
`include "r64_pkg.sv"
import r64_pkg::*;

module r64_fetch #(
  parameter int BTB_WAYS = 2,
  parameter int BTB_ENTRIES = 32
) (
  input  logic         clk,
  input  logic         rst,
  // z EX: korekta skoku (mispredict)
  input  logic         redirect_valid,
  input  logic [63:0]  redirect_pc,
  // interfejs do I-cache (stub: pamiec liniowa 64 KiB)
  output logic [63:0]  fetch_pc,
  input  logic [63:0]  fetch_data,   // 8 bajtow kodu
  input  logic         fetch_valid,
  output logic [63:0]  next_pc
);
  localparam int IDX_W = $clog2(BTB_ENTRIES);

  logic [63:0] pc_q, pc_d;
  logic [63:0] btb_target [0:BTB_ENTRIES-1];
  logic        btb_valid  [0:BTB_ENTRIES-1];
  logic [IDX_W-1:0] btb_idx;

  assign btb_idx = pc_q[IDX_W+1:2];

  // Faza 1: predykcja "nie skacz"; jesli trafienie w BTB -> bierz target.
  logic btb_hit;
  assign btb_hit = btb_valid[btb_idx];

  always_comb begin
    pc_d = redirect_valid ? redirect_pc
         : btb_hit        ? btb_target[btb_idx]
         :                  pc_q + 64'd8;
  end

  always_ff @(posedge clk) begin
    if (rst) begin
      pc_q <= 64'h0000_0000_0000_1000;  // entry jak w emulatorze
      for (int i = 0; i < BTB_ENTRIES; i++) btb_valid[i] <= 1'b0;
    end else begin
      pc_q <= pc_d;
    end
  end

  assign fetch_pc = pc_q;
  assign next_pc  = pc_d;

endmodule
