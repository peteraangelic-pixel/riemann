// r64_decode.sv - stopien ID: dekoder podzbioru x86-64 (Faza 1) na uop_t.
// Dekoduje: REX + MOV/ALU grupy 0x00-0x3F, 0x80/81/83, MOV imm, LEA, Jcc/JMP/CALL/RET.
// Pelny dekoder x86 (CISC->RISC, 4-5 uop/instr) to Faza 2 - patrz DESIGN.md.
`include "r64_pkg.sv"
import r64_pkg::*;

module r64_decode (
  input  logic [63:0]  instr,      // 8 bajtow (uproszczone: dekodujemy z niskich bajtow)
  input  logic [63:0]  pc,
  output uop_t        uop,
  output logic        valid,
  output logic [63:0] branch_target,
  output logic        is_branch
);
  logic [7:0] op;
  logic rex_w, rex_r, rex_x, rex_b, rex_present;
  logic [7:0] modrm;
  logic [3:0] reg_f, rm_f;

  always_comb begin
    rex_present = (instr[55:48] >= 8'h40) && (instr[55:48] <= 8'h4F);
    rex_w   = rex_present && instr[51];
    rex_r   = rex_present && instr[50];
    rex_x   = rex_present && instr[49];
    rex_b   = rex_present && instr[48];
    op      = rex_present ? instr[47:40] : instr[7:0];
    modrm   = rex_present ? instr[39:32] : instr[15:8];
    reg_f   = {rex_r, modrm[5:3]};
    rm_f    = {rex_b, modrm[2:0]};

    uop = '0; valid = 1'b1; branch_target = '0; is_branch = 1'b0;

    case (op)
      8'h89: begin uop.op = OP_MOV;  uop.dst = rm_f; uop.src1 = reg_f; end // mov r/m, r
      8'h8B: begin uop.op = OP_MOV;  uop.dst = reg_f; uop.src1 = rm_f; end // mov r, r/m
      8'hC7: begin uop.op = OP_MOV;  uop.dst = rm_f; uop.imm = {{32{modrm[6]}}, instr[39:8]}; uop.has_imm = 1'b1; end
      8'h01: begin uop.op = OP_ADD;  uop.dst = rm_f; uop.src1 = rm_f; uop.src2 = reg_f; end
      8'h29: begin uop.op = OP_SUB;  uop.dst = rm_f; uop.src1 = rm_f; uop.src2 = reg_f; end
      8'h31: begin uop.op = OP_XOR;  uop.dst = rm_f; uop.src1 = rm_f; uop.src2 = reg_f; end
      8'h83: begin // ALU r/m, imm8 sign-ext (grupa /reg)
        case (reg_f[2:0])
          3'd0: uop.op = OP_ADD; 3'd1: uop.op = OP_OR;
          3'd4: uop.op = OP_AND; 3'd5: uop.op = OP_SUB;
          3'd6: uop.op = OP_XOR; 3'd7: uop.op = OP_CMP;
          default: uop.op = OP_NOP;
        endcase
        uop.dst = rm_f; uop.src1 = rm_f;
        uop.imm = {{56{modrm[7]}}, modrm[7:0]}; // uproszczone: imm8 z pola modrm (placeholder)
        uop.has_imm = 1'b1;
      end
      8'h8D: begin uop.op = OP_LEA; uop.dst = reg_f; uop.src1 = rm_f; end
      8'hE9, 8'hEB: begin
        uop.op = OP_JMP; is_branch = 1'b1;
        branch_target = pc + 64'd8 + {{56{op[7]}}, op}; // placeholder rel8/rel32
      end
      8'hE8: begin
        uop.op = OP_CALL; is_branch = 1'b1;
        branch_target = pc + 64'd8;
      end
      8'hC3: begin uop.op = OP_RET; is_branch = 1'b1; end
      8'h0F: begin // Jcc near (0F 8x)
        if (instr[47:40] >= 8'h80 && instr[47:40] <= 8'h8F) begin
          uop.op = OP_JCC; is_branch = 1'b1;
        end else begin
          valid = 1'b0; // reszta 0F-* w Fazie 2 (SSE/AVX)
        end
      end
      8'hF4: begin uop.op = OP_NOP; valid = 1'b1; end // HLT -> traktuj jako NOP w szkielecie
      default: valid = 1'b0;
    endcase
  end

endmodule
