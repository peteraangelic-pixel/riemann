// r64_pkg.sv - pakiet wspólnych definicji dla rdzenia R64 (patrz ../DESIGN.md)
// Faza 1: klasyczny 5-stopniowy potok (IF/ID/EX/MEM/WB), syntezowalny.
package r64_pkg;

  localparam int XLEN   = 64;
  localparam int GPR_N  = 16;

  // Szerokosci pol mikrooperacji (uproszczony bundle na Faze 1)
  localparam int UOP_W = 64;

  typedef enum logic [3:0] {
    OP_ADD, OP_SUB, OP_AND, OP_OR, OP_XOR, OP_CMP, OP_TEST,
    OP_MOV, OP_LEA, OP_NOP, OP_JMP, OP_JCC, OP_CALL, OP_RET,
    OP_LOAD, OP_STORE
  } op_e;

  typedef struct packed {
    logic [3:0]  op;        // op_e
    logic [3:0]  dst;       // GPR dest (15 = none)
    logic [3:0]  src1;
    logic [3:0]  src2;
    logic [63:0] imm;
    logic        has_imm;
    logic        mem;
    logic [2:0]  mem_sz;    // 1/2/4/8
    logic        branch;
  } uop_t;

  localparam int UOP_BITS = $bits(uop_t);

  // Flagi (zgodne z RFLAGS: CF=bit0, PF=2, AF=4, ZF=6, SF=7, OF=11)
  localparam logic [XLEN-1:0] CF_F = 64'h1;
  localparam logic [XLEN-1:0] PF_F = 64'h4;
  localparam logic [XLEN-1:0] AF_F = 64'h10;
  localparam logic [XLEN-1:0] ZF_F = 64'h40;
  localparam logic [XLEN-1:0] SF_F = 64'h80;
  localparam logic [XLEN-1:0] OF_F = 64'h800;

  // Kody warunkow Jcc (cc)
  typedef enum logic [3:0] {
    CC_O, CC_NO, CC_B, CC_AE, CC_E, CC_NE, CC_BE, CC_A,
    CC_S, CC_NS, CC_P, CC_NP, CC_L, CC_GE, CC_LE, CC_G
  } cc_e;

  function automatic logic cond_true(input logic [63:0] flags, input cc_e cc);
    unique case (cc)
      CC_O:  cond_true = flags[11];
      CC_NO: cond_true = ~flags[11];
      CC_B:  cond_true = flags[0];
      CC_AE: cond_true = ~flags[0];
      CC_E:  cond_true = flags[6];
      CC_NE: cond_true = ~flags[6];
      CC_BE: cond_true = flags[0] | flags[6];
      CC_A:  cond_true = ~flags[0] & ~flags[6];
      CC_S:  cond_true = flags[7];
      CC_NS: cond_true = ~flags[7];
      CC_P:  cond_true = flags[2];
      CC_NP: cond_true = ~flags[2];
      CC_L:  cond_true = flags[7] ^ flags[11];
      CC_GE: cond_true = ~(flags[7] ^ flags[11]);
      CC_LE: cond_true = flags[6] | (flags[7] ^ flags[11]);
      CC_G:  cond_true = ~flags[6] & ~(flags[7] ^ flags[11]);
    endcase
  endfunction

endpackage
