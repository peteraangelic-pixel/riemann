// r64_regfile.sv - plik rejestrow: 16 x 64-bit, 2 porty odczytu + 1 zapisu.
// Faza 1: fizyczny plik (ARF). Faza 2 (OoO): zastapiony PRF + ROB (patrz DESIGN.md).
`include "r64_pkg.sv"
import r64_pkg::*;

module r64_regfile (
  input  logic        clk,
  input  logic        rst,
  // odczyt (ID)
  input  logic [3:0]  raddr1, raddr2,
  output logic [63:0] rdata1, rdata2,
  // zapis (WB)
  input  logic        we,
  input  logic [3:0]  waddr,
  input  logic [63:0] wdata
);
  logic [63:0] rf [0:GPR_N-1];

  always_ff @(posedge clk) begin
    if (rst) begin
      for (int i = 0; i < GPR_N; i++) rf[i] <= '0;
    end else if (we && waddr != 4'd0) begin
      rf[waddr] <= wdata;   // x0 (RAX w naszym mapowaniu) NIE jest zerem w x86;
    end                     // rejestr 0 to RAX - zapis dozwolony (uwaga w README)
  end

  // x86 nie ma "hardwired zero" - RAX to normalny rejestr.
  assign rdata1 = rf[raddr1];
  assign rdata2 = rf[raddr2];

endmodule
