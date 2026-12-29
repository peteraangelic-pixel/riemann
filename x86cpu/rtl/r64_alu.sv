// r64_alu.sv - 64-bit ALU + logika flag (ADD/SUB/AND/OR/XOR/CMP/TEST + LEA)
`include "r64_pkg.sv"
import r64_pkg::*;

module r64_alu (
  input  logic [3:0]   op,       // op_e (bez LOAD/STORE)
  input  logic [63:0]  a, b,
  input  logic [63:0]  imm,
  input  logic         has_imm,
  output logic [63:0]  result,
  output logic [63:0]  flags,    // pelne RFLAGS (aktualizacja tylko wlasciwych bitow)
  input  logic [63:0]  old_flags
);
  logic [63:0] b_eff;
  logic [63:0] sum;
  logic        cf, of, af, zf, sf, pf;

  assign b_eff = has_imm ? imm : b;

  always_comb begin
    cf = 1'b0; of = 1'b0; af = 1'b0; zf = 1'b0; sf = 1'b0; pf = 1'b0;
    result = '0;
    case (op)
      OP_ADD, OP_MOV, OP_LEA: begin
        {cf, sum} = {1'b0, a} + {1'b0, b_eff};
        result = sum;
        of = (a[63] == b_eff[63]) && (sum[63] != a[63]);
        af = ((a ^ b_eff ^ sum) & 64'h10) != 0;
      end
      OP_SUB, OP_CMP: begin
        {cf, sum} = {1'b0, a} - {1'b0, b_eff};
        result = sum;
        of = (a[63] != b_eff[63]) && (sum[63] != a[63]);
        af = ((a ^ b_eff ^ sum) & 64'h10) != 0;
      end
      OP_AND, OP_TEST: begin result = a & b_eff; sum = result; end
      OP_OR:  begin result = a | b_eff; sum = result; end
      OP_XOR: begin result = a ^ b_eff; sum = result; end
      default: begin result = '0; sum = '0; end
    endcase
    zf = (sum == 64'h0);
    sf = sum[63];
    pf = (^sum[7:0]) == 1'b0;  // parzystosc parzysta
    flags = old_flags;
    case (op)
      OP_ADD, OP_LEA, OP_MOV: flags = (old_flags & ~(CF_F|OF_F|AF_F|ZF_F|SF_F|PF_F))
                                 | (cf ? CF_F : 0) | (of ? OF_F : 0) | (af ? AF_F : 0)
                                 | (zf ? ZF_F : 0) | (sf ? SF_F : 0) | (pf ? PF_F : 0);
      OP_SUB, OP_CMP:          flags = (old_flags & ~(CF_F|OF_F|AF_F|ZF_F|SF_F|PF_F))
                                 | (cf ? CF_F : 0) | (of ? OF_F : 0) | (af ? AF_F : 0)
                                 | (zf ? ZF_F : 0) | (sf ? SF_F : 0) | (pf ? PF_F : 0);
      OP_AND, OP_OR, OP_XOR, OP_TEST:
                               flags = (old_flags & ~(CF_F|OF_F|AF_F|ZF_F|SF_F|PF_F))
                                 | (zf ? ZF_F : 0) | (sf ? SF_F : 0) | (pf ? PF_F : 0);
      default: flags = old_flags;
    endcase
  end

endmodule
