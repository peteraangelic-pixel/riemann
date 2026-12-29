// r64_pipeline.sv - klasyczny 5-stopniowy potok IF/ID/EX/MEM/WB (Faza 1).
// Faza 2 (DESIGN.md): 10-wide dispatch, ROB 512, RS 256, LSQ 128/72, 8-wide retire.
// Ten szkielet pokazuje strukture przeplywu danych i hazardy (forwarding + stall).
`include "r64_pkg.sv"
import r64_pkg::*;

module r64_pipeline (
  input  logic         clk,
  input  logic         rst,
  // I-cache
  output logic [63:0]  ic_req_addr,
  input  logic [63:0]  ic_resp_data,
  input  logic         ic_resp_valid,
  // D-cache
  output logic         dc_req_valid,
  output logic [63:0]  dc_req_addr,
  output logic         dc_req_we,
  output logic [2:0]   dc_req_sz,
  output logic [63:0]  dc_req_wdata,
  input  logic         dc_resp_valid,
  input  logic [63:0]  dc_resp_rdata,
  output logic         halted
);
  // ---- IF ----
  logic [63:0] pc, next_pc;
  r64_fetch u_fetch (
    .clk(clk), .rst(rst),
    .redirect_valid(mispredict), .redirect_pc(ex_branch_target),
    .fetch_pc(pc), .fetch_data(ic_resp_data), .fetch_valid(ic_resp_valid),
    .next_pc(next_pc)
  );
  assign ic_req_addr = pc;

  // ---- IF/ID ----
  logic [63:0] ifid_pc; logic [63:0] ifid_instr; logic ifid_valid;
  always_ff @(posedge clk) begin
    if (rst) begin ifid_valid <= 1'b0; ifid_instr <= '0; ifid_pc <= '0; end
    else begin ifid_valid <= ic_resp_valid; ifid_instr <= ic_resp_data; ifid_pc <= pc; end
  end

  // ---- ID ----
  uop_t id_uop; logic id_valid; logic [63:0] id_bt; logic id_is_br;
  logic [63:0] rf_r1, rf_r2;
  r64_decode u_decode (.instr(ifid_instr), .pc(ifid_pc), .uop(id_uop),
                       .valid(id_valid), .branch_target(id_bt), .is_branch(id_is_br));
  r64_regfile u_rf (.clk(clk), .rst(rst),
                    .raddr1(id_uop.src1), .raddr2(id_uop.src2),
                    .rdata1(rf_r1), .rdata2(rf_r2),
                    .we(wb_we), .waddr(wb_dst), .wdata(wb_result));

  // ---- ID/EX ----
  uop_t ex_uop; logic ex_valid; logic [63:0] ex_a, ex_b, ex_pc; logic [63:0] ex_flags_in;
  always_ff @(posedge clk) begin
    if (rst) begin ex_valid <= 1'b0; end
    else begin
      ex_valid <= id_valid; ex_uop <= id_uop;
      ex_a <= rf_r1; ex_b <= rf_r2; ex_pc <= ifid_pc; ex_flags_in <= flags_q;
    end
  end

  // ---- EX ----
  logic [63:0] alu_result, alu_flags;
  r64_alu u_alu (.op(ex_uop.op), .a(ex_a), .b(ex_b), .imm(ex_uop.imm),
                 .has_imm(ex_uop.has_imm), .result(alu_result),
                 .flags(alu_flags), .old_flags(ex_flags_in));
  logic [63:0] flags_q;
  always_ff @(posedge clk) if (!rst) flags_q <= alu_flags;

  // forwarding EX->EX i MEM->EX (uproszczone)
  logic [63:0] ex_a_fwd, ex_b_fwd;
  assign ex_a_fwd = (ex_uop.src1 == mem_dst && mem_we) ? mem_result : ex_a;
  assign ex_b_fwd = (ex_uop.src2 == mem_dst && mem_we) ? mem_result : ex_b;

  logic mispredict; logic [63:0] ex_branch_target;
  always_comb begin
    mispredict = 1'b0; ex_branch_target = '0;
    if (ex_valid && ex_uop.branch) begin
      ex_branch_target = ex_uop.imm; // dla CALL/JMP rel
      mispredict = 1'b1;            // w Fazie 1 kazdy skok = flush (bez predykcji kierunku)
    end
  end

  // ---- EX/MEM ----
  uop_t mem_uop; logic mem_valid; logic [63:0] mem_result, mem_dst_v;
  logic [3:0] mem_dst; logic mem_we;
  always_ff @(posedge clk) begin
    if (rst) begin mem_valid <= 1'b0; mem_dst <= '0; mem_we <= 1'b0; end
    else begin
      mem_valid <= ex_valid; mem_uop <= ex_uop; mem_result <= alu_result;
      mem_dst <= ex_uop.dst; mem_we <= (ex_uop.op != OP_CMP && ex_uop.op != OP_TEST
                                       && ex_uop.op != OP_JMP && ex_uop.op != OP_JCC
                                       && ex_uop.op != OP_CALL && ex_uop.op != OP_RET);
    end
  end

  assign dc_req_valid = mem_valid && mem_uop.mem;
  assign dc_req_addr  = mem_result;
  assign dc_req_we    = mem_uop.op == OP_STORE;
  assign dc_req_sz    = mem_uop.mem_sz;
  assign dc_req_wdata = mem_uop.src2 == 4'd0 ? mem_result : '0;

  // ---- MEM/WB ----
  logic [63:0] wb_result; logic [3:0] wb_dst; logic wb_we;
  assign wb_result = dc_resp_valid ? dc_resp_rdata : mem_result;
  assign wb_dst = mem_dst; assign wb_we = mem_valid && mem_we;

  assign halted = 1'b0; // HLT w pelnej wersji -> zarzadzanie energia

endmodule
