#!/usr/bin/env python3
"""R64 — emulator funkcjonalny x86-64 (subset, Faza 1).

Bez zależności. Użycie:
    python3 r64emu.py program.bin --entry 0x1000 --max-steps 100000
    python3 r64emu.py --test   # szybki smoke test

Implementuje: 16 GPR, REX, ModR/M+SIB, flagi, MOV/ALU/Jcc/CALL/RET/PUSH/POP,
MUL/DIV/IMUL, przesunięcia, MOVZX/MOVSX, CPUID, SYSCALL (stub), INT3/INT/IRET.
"""
from __future__ import annotations
import argparse, struct, sys

MASK64 = (1 << 64) - 1

# RFLAGS bits
CF = 1 << 0; PF = 1 << 2; AF = 1 << 4; ZF = 1 << 6; SF = 1 << 7
TF = 1 << 8; IF_ = 1 << 9; DF = 1 << 10; OF = 1 << 11

REG_NAMES = ["RAX","RCX","RDX","RBX","RSP","RBP","RSI","RDI",
             "R8","R9","R10","R11","R12","R13","R14","R15"]

class CPUException(Exception):
    def __init__(self, vector: int, msg: str = ""):
        self.vector = vector
        super().__init__(f"#{vector} {msg}")

class Halt(Exception):
    pass

class CPU:
    def __init__(self, mem_size: int = 256 * 1024 * 1024):
        self.mem = bytearray(mem_size)
        self.regs = [0] * 16          # RAX..R15
        self.rip = 0
        self.rflags = 0x202           # IF=1, reserved bit1
        self.cr = [0] * 9
        self.dr = [0] * 8
        self.seg = {"CS":0,"DS":0,"ES":0,"FS":0,"GS":0,"SS":0}
        self.gdtr = self.idtr = 0
        self.efer = 0
        self.star = self.lstar = self.cstar = self.fmask = 0
        self.kernel_gs_base = 0
        self.tsc = 0
        self.halted = False
        self.steps = 0
        self.syscall_handler = None   # callable(cpu) -> None
        self.int_handlers = {}        # vector -> callable(cpu)

    # ---------- helpers ----------
    def _mask(self, size: int) -> int:
        return (1 << (size * 8)) - 1 if size < 8 else MASK64

    def _sign(self, val: int, size: int) -> int:
        bits = size * 8
        val &= self._mask(size)
        return val - (1 << bits) if val & (1 << (bits - 1)) else val

    def get_reg(self, idx: int, size: int, rex_present: bool = False) -> int:
        idx &= 15
        if size == 8:
            return self.regs[idx] & MASK64
        if size == 4:
            return self.regs[idx] & 0xFFFFFFFF
        if size == 2:
            return self.regs[idx] & 0xFFFF
        if size == 1:
            if idx >= 4 and not rex_present:
                # AH/CH/DH/BH = regs 4..7 high byte
                return (self.regs[idx] >> 8) & 0xFF
            return self.regs[idx] & 0xFF
        raise ValueError(size)

    def set_reg(self, idx: int, size: int, val: int, rex_present: bool = False):
        idx &= 15
        val &= self._mask(size)
        if size == 8:
            self.regs[idx] = val
        elif size == 4:
            self.regs[idx] = val  # zero-extends
        elif size == 2:
            self.regs[idx] = (self.regs[idx] & ~0xFFFF) | val
        elif size == 1:
            if idx >= 4 and not rex_present:
                self.regs[idx] = (self.regs[idx] & ~0xFF00) | (val << 8)
            else:
                self.regs[idx] = (self.regs[idx] & ~0xFF) | val
        else:
            raise ValueError(size)

    def read_mem(self, addr: int, size: int) -> int:
        addr &= MASK64
        if addr + size > len(self.mem):
            raise CPUException(14, f"read OOB {addr:#x}+{size}")
        return int.from_bytes(self.mem[addr:addr+size], "little")

    def write_mem(self, addr: int, size: int, val: int):
        addr &= MASK64
        if addr + size > len(self.mem):
            raise CPUException(14, f"write OOB {addr:#x}+{size}")
        self.mem[addr:addr+size] = (val & self._mask(size)).to_bytes(size, "little")

    def push(self, val: int, size: int = 8):
        self.regs[4] = (self.regs[4] - size) & MASK64
        self.write_mem(self.regs[4], size, val)

    def pop(self, size: int = 8) -> int:
        v = self.read_mem(self.regs[4], size)
        self.regs[4] = (self.regs[4] + size) & MASK64
        return v

    # ---------- flags ----------
    def _set_szpf(self, res: int, size: int):
        res &= self._mask(size)
        self.rflags &= ~(ZF | SF | PF)
        if res == 0: self.rflags |= ZF
        if res & (1 << (size*8 - 1)): self.rflags |= SF
        # PF: even parity of low byte
        if bin(res & 0xFF).count("1") % 2 == 0: self.rflags |= PF

    def _add_flags(self, a: int, b: int, size: int, carry: int = 0):
        m = self._mask(size)
        a &= m; b &= m
        full = a + b + carry
        res = full & m
        self.rflags &= ~(CF | OF | AF)
        if full > m: self.rflags |= CF
        # OF: sign(a)==sign(b) and sign(res)!=sign(a)
        sa = (a >> (size*8-1)) & 1; sb = (b >> (size*8-1)) & 1; sr = (res >> (size*8-1)) & 1
        if sa == sb and sr != sa: self.rflags |= OF
        if ((a ^ b ^ res) & 0x10): self.rflags |= AF
        self._set_szpf(res, size)
        return res

    def _sub_flags(self, a: int, b: int, size: int, borrow: int = 0):
        m = self._mask(size)
        a &= m; b &= m
        full = a - b - borrow
        res = full & m
        self.rflags &= ~(CF | OF | AF)
        if full < 0: self.rflags |= CF
        sa = (a >> (size*8-1)) & 1; sb = (b >> (size*8-1)) & 1; sr = (res >> (size*8-1)) & 1
        if sa != sb and sr != sa: self.rflags |= OF
        if ((a ^ b ^ res) & 0x10): self.rflags |= AF
        self._set_szpf(res, size)
        return res

    def _logic_flags(self, res: int, size: int):
        self.rflags &= ~(CF | OF | AF)
        self._set_szpf(res, size)
        return res & self._mask(size)

    def _inc_flags(self, a: int, size: int):
        cf = self.rflags & CF
        r = self._add_flags(a, 1, size)
        self.rflags = (self.rflags & ~CF) | cf
        return r

    def _dec_flags(self, a: int, size: int):
        cf = self.rflags & CF
        r = self._sub_flags(a, 1, size)
        self.rflags = (self.rflags & ~CF) | cf
        return r

    def _cond(self, cc: int) -> bool:
        cf = bool(self.rflags & CF); pf = bool(self.rflags & PF)
        zf = bool(self.rflags & ZF); sf = bool(self.rflags & SF)
        of = bool(self.rflags & OF)
        table = [
            of, not of, cf, not cf, zf, not zf, cf or zf, not (cf or zf),
            sf, not sf, pf, not pf, sf != of, sf == of,
            zf or (sf != of), (not zf) and (sf == of),
        ]
        return table[cc & 15]

    # ---------- decode ----------
    def _fetch(self, n: int) -> int:
        v = self.read_mem(self.rip, n)
        self.rip = (self.rip + n) & MASK64
        return v

    def step(self):
        if self.halted:
            raise Halt()
        start_rip = self.rip
        self.steps += 1
        self.tsc += 1
        try:
            self._decode_execute()
        except CPUException:
            # On exception, RIP points to faulting instruction (simplified)
            self.rip = start_rip
            raise

    def run(self, max_steps: int = 1_000_000):
        while not self.halted and self.steps < max_steps:
            self.step()
        return self.steps

    def _decode_execute(self):
        start_rip = self.rip
        # Prefixes
        op66 = False; addr67 = False
        rex = 0; rex_present = False
        rep = 0
        while True:
            b = self.read_mem(self.rip, 1)
            if b == 0x66: op66 = True; self.rip += 1
            elif b == 0x67: addr67 = True; self.rip += 1
            elif b in (0xF2, 0xF3): rep = b; self.rip += 1
            elif b in (0x2E,0x36,0x3E,0x26,0x64,0x65): self.rip += 1  # seg override (ignored)
            elif 0x40 <= b <= 0x4F:
                rex = b; rex_present = True; self.rip += 1
            else: break
        rex_w = bool(rex & 0x08); rex_r = bool(rex & 0x04)
        rex_x = bool(rex & 0x02); rex_b = bool(rex & 0x01)

        def opsize(default64=False):
            if rex_w: return 8
            if op66: return 2
            return 8 if default64 else 4

        opcode = self._fetch(1)
        # Two-byte opcodes
        if opcode == 0x0F:
            op2 = self._fetch(1)
            self._exec_0f(op2, rex_w, rex_r, rex_x, rex_b, rex_present, op66, addr67)
            return

        size = opsize()
        # Helper to parse ModR/M
        def parse_modrm():
            m = self._fetch(1)
            mod = (m >> 6) & 3; reg = ((m >> 3) & 7) | (8 if rex_r else 0)
            rm = (m & 7) | (8 if rex_b else 0)
            rm_raw = m & 7
            if mod == 3:
                return mod, reg, ("reg", rm)
            # memory
            base = None; index = None; scale = 1; disp = 0; rip_rel = False
            if rm_raw == 4:  # SIB
                sib = self._fetch(1)
                scale = 1 << ((sib >> 6) & 3)
                idx = ((sib >> 3) & 7) | (8 if rex_x else 0)
                bas = (sib & 7) | (8 if rex_b else 0)
                bas_raw = sib & 7
                if ((sib >> 3) & 7) != 4 or rex_x:
                    index = idx
                # RSP as index means no index (unless REX.X)
                if ((sib >> 3) & 7) == 4 and not rex_x:
                    index = None
                if mod == 0 and bas_raw == 5:
                    base = None
                    disp = self._sign(self._fetch(4), 4)
                else:
                    base = bas
                    if mod == 1: disp = self._sign(self._fetch(1), 1)
                    elif mod == 2: disp = self._sign(self._fetch(4), 4)
            elif mod == 0 and rm_raw == 5:
                rip_rel = True
                disp = self._sign(self._fetch(4), 4)
            else:
                base = rm
                if mod == 1: disp = self._sign(self._fetch(1), 1)
                elif mod == 2: disp = self._sign(self._fetch(4), 4)
            def addr():
                a = disp
                if rip_rel: a += self.rip
                if base is not None: a += self.regs[base]
                if index is not None: a += self.regs[index] * scale
                return a & MASK64
            return mod, reg, ("mem", addr)

        def read_rm(rm_info, sz):
            kind, v = rm_info
            if kind == "reg": return self.get_reg(v, sz, rex_present)
            return self.read_mem(v(), sz)

        def write_rm(rm_info, sz, val):
            kind, v = rm_info
            if kind == "reg": self.set_reg(v, sz, val, rex_present)
            else: self.write_mem(v(), sz, val)

        def read_imm(sz):
            return self._fetch(sz)

        # ---- MOV / ALU reg/mem ----
        # 0x88-0x8B MOV
        if opcode in (0x88, 0x89, 0x8A, 0x8B):
            sz = 1 if opcode in (0x88, 0x8A) else size
            mod, reg, rm = parse_modrm()
            if opcode in (0x88, 0x89):
                write_rm(rm, sz, self.get_reg(reg, sz, rex_present))
            else:
                write_rm(rm, sz, self.get_reg(reg, sz, rex_present)) if False else None
                val = read_rm(rm, sz)
                self.set_reg(reg, sz, val, rex_present)
            return
        # 0xC6/0xC7 MOV imm -> r/m
        if opcode in (0xC6, 0xC7):
            sz = 1 if opcode == 0xC6 else size
            mod, reg, rm = parse_modrm()
            if reg & 7 != 0: raise CPUException(6, "MOV /0 only")
            if opcode == 0xC7 and rex_w:
                imm = self._sign(self._fetch(4), 4) & MASK64  # imm32 sign-extended
            else:
                imm = read_imm(sz)
            write_rm(rm, sz, imm)
            return
        # 0xB0-0xB7 MOV r8, imm8
        if 0xB0 <= opcode <= 0xB7:
            r = (opcode - 0xB0) | (8 if rex_b else 0)
            self.set_reg(r, 1, self._fetch(1), rex_present)
            return
        # 0xB8-0xBF MOV reg, imm
        if 0xB8 <= opcode <= 0xBF:
            r = (opcode - 0xB8) | (8 if rex_b else 0)
            if rex_w:
                imm = self._fetch(8)
                self.set_reg(r, 8, imm, rex_present)
            else:
                sz = 2 if op66 else 4
                imm = self._fetch(sz)
                self.set_reg(r, sz, imm, rex_present)
            return
        # 0xA0-0xA3 MOV moffs
        if opcode in (0xA0, 0xA1, 0xA2, 0xA3):
            sz = 1 if opcode in (0xA0, 0xA2) else size
            addr = self._fetch(8 if not addr67 else 4)
            if opcode in (0xA0, 0xA1):
                self.set_reg(0, sz, self.read_mem(addr, sz), rex_present)
            else:
                self.write_mem(addr, sz, self.get_reg(0, sz, rex_present))
            return
        # ALU primary: 0x01/03/05 ADD, 0x29/2B/2D SUB, 0x21/23/25 AND,
        # 0x31/33/35 XOR, 0x39/3B/3D CMP, 0x09/0B/0D OR, 0x84/85 TEST (special)
        alu_map = {0x01:"ADD",0x03:"ADD",0x05:"ADD",
                   0x29:"SUB",0x2B:"SUB",0x2D:"SUB",
                   0x21:"AND",0x23:"AND",0x25:"AND",
                   0x31:"XOR",0x33:"XOR",0x35:"XOR",
                   0x09:"OR",0x0B:"OR",0x0D:"OR",
                   0x39:"CMP",0x3B:"CMP",0x3D:"CMP"}
        if opcode in alu_map:
            name = alu_map[opcode]
            if opcode in (0x05,0x2D,0x25,0x35,0x0D,0x3D):
                imm = read_imm(size)
                a = self.get_reg(0, size, rex_present)
                r = self._alu(name, a, imm, size)
                if name != "CMP": self.set_reg(0, size, r, rex_present)
            elif opcode in (0x01,0x29,0x21,0x31,0x09,0x39):
                mod, reg, rm = parse_modrm()
                a = read_rm(rm, size); b = self.get_reg(reg, size, rex_present)
                r = self._alu(name, a, b, size)
                if name != "CMP": write_rm(rm, size, r)
            else:  # 0x03 etc: reg = reg OP rm
                mod, reg, rm = parse_modrm()
                a = self.get_reg(reg, size, rex_present); b = read_rm(rm, size)
                r = self._alu(name, a, b, size)
                if name != "CMP": self.set_reg(reg, size, r, rex_present)
            return
        # ALU r/m, imm: 0x80 (imm8), 0x81 (imm sz), 0x83 (imm8 sign-ext)
        if opcode in (0x80, 0x81, 0x83):
            sz = 1 if opcode == 0x80 else size
            mod, reg, rm = parse_modrm()
            name = ["ADD","OR","ADC","SBB","AND","SUB","XOR","CMP"][reg & 7]
            if opcode == 0x81:
                imm = read_imm(size)
            else:
                imm = self._sign(read_imm(1), 1)
                if opcode == 0x80:
                    pass  # imm8 as-is for 8-bit ops
                else:
                    imm &= (1 << (sz * 8)) - 1  # sign-extended to operand size
            a = read_rm(rm, sz)
            r = self._alu(name, a, imm, sz)
            if name != "CMP": write_rm(rm, sz, r)
            return
        if opcode in (0x84, 0x85):
            sz = 1 if opcode == 0x84 else size
            mod, reg, rm = parse_modrm()
            self._alu("TEST", read_rm(rm, sz), self.get_reg(reg, sz, rex_present), sz)
            return
        if opcode in (0xA8, 0xA9):
            sz = 1 if opcode == 0xA8 else size
            imm = read_imm(sz)
            self._alu("TEST", self.get_reg(0, sz, rex_present), imm, sz)
            return
        # 0xFF group
        if opcode == 0xFF:
            mod, reg, rm = parse_modrm()
            ext = reg & 7
            if ext == 0: write_rm(rm, size, self._inc_flags(read_rm(rm, size), size))
            elif ext == 1: write_rm(rm, size, self._dec_flags(read_rm(rm, size), size))
            elif ext == 2:  # CALL near indirect
                target = read_rm(rm, 8)
                self.push(self.rip, 8)
                self.rip = target
            elif ext == 4:  # JMP indirect
                self.rip = read_rm(rm, 8)
            elif ext == 6:  # PUSH r/m
                self.push(read_rm(rm, size), size)
            else: raise CPUException(6, f"FF /{ext}")
            return
        if opcode == 0x8F:  # POP r/m
            mod, reg, rm = parse_modrm()
            if reg & 7 != 0: raise CPUException(6, "8F /0 only")
            v = self.pop(8)
            write_rm(rm, 8, v)
            return
        # 0xF7 / 0xF6 groups
        if opcode in (0xF6, 0xF7):
            sz = 1 if opcode == 0xF6 else size
            mod, reg, rm = parse_modrm()
            ext = reg & 7
            if ext == 0 or ext == 1:  # TEST imm
                imm = read_imm(sz)
                self._alu("TEST", read_rm(rm, sz), imm, sz)
            elif ext == 2:  # NOT
                write_rm(rm, sz, ~read_rm(rm, sz))
            elif ext == 3:  # NEG
                a = read_rm(rm, sz)
                r = self._sub_flags(0, a, sz)
                write_rm(rm, sz, r)
            elif ext == 4:  # MUL
                a = self.get_reg(0, sz, rex_present); b = read_rm(rm, sz)
                if sz == 1:
                    res = a * b
                    self.set_reg(0, 1, res & 0xFF, rex_present)
                    self.set_reg(4, 1, (res >> 8) & 0xFF, rex_present)
                    self.rflags &= ~(CF | OF)
                    if res >> 8: self.rflags |= CF | OF
                elif sz == 4:
                    res = a * b
                    self.set_reg(0, 4, res & 0xFFFFFFFF, rex_present)
                    self.set_reg(2, 4, (res >> 32) & 0xFFFFFFFF, rex_present)
                    self.rflags &= ~(CF | OF)
                    if res >> 32: self.rflags |= CF | OF
                else:
                    res = a * b
                    self.regs[0] = res & MASK64
                    self.regs[2] = (res >> 64) & MASK64
                    self.rflags &= ~(CF | OF)
                    if res >> 64: self.rflags |= CF | OF
            elif ext == 5:  # IMUL 1-operand
                a = self._sign(self.get_reg(0, sz, rex_present), sz)
                b = self._sign(read_rm(rm, sz), sz)
                res = a * b
                if sz == 1:
                    self.set_reg(0, 1, res & 0xFF, rex_present)
                    self.set_reg(4, 1, (res >> 8) & 0xFF, rex_present)
                elif sz == 4:
                    self.set_reg(0, 4, res & 0xFFFFFFFF, rex_present)
                    self.set_reg(2, 4, (res >> 32) & 0xFFFFFFFF, rex_present)
                else:
                    self.regs[0] = res & MASK64
                    self.regs[2] = (res >> 64) & MASK64
                # CF/OF if not sign-extension of low half
                low = res & self._mask(sz)
                sext = self._sign(low, sz)
                self.rflags &= ~(CF | OF)
                if sext != res: self.rflags |= CF | OF
            elif ext == 6:  # DIV
                b = read_rm(rm, sz)
                if b == 0: raise CPUException(0, "DIV by zero")
                if sz == 1:
                    dvd = (self.get_reg(4, 1, rex_present) << 8) | self.get_reg(0, 1, rex_present)
                    q, r = divmod(dvd, b)
                    if q > 0xFF: raise CPUException(0, "DIV overflow")
                    self.set_reg(0, 1, q, rex_present); self.set_reg(4, 1, r, rex_present)
                elif sz == 4:
                    dvd = (self.get_reg(2, 4, rex_present) << 32) | self.get_reg(0, 4, rex_present)
                    q, r = divmod(dvd, b)
                    if q > 0xFFFFFFFF: raise CPUException(0, "DIV overflow")
                    self.set_reg(0, 4, q, rex_present); self.set_reg(2, 4, r, rex_present)
                else:
                    dvd = (self.regs[2] << 64) | self.regs[0]
                    q, r = divmod(dvd, b)
                    if q > MASK64: raise CPUException(0, "DIV overflow")
                    self.regs[0] = q; self.regs[2] = r
            elif ext == 7:  # IDIV
                b = self._sign(read_rm(rm, sz), sz)
                if b == 0: raise CPUException(0, "IDIV by zero")
                if sz == 1:
                    dvd = self._sign((self.get_reg(4,1,rex_present)<<8)|self.get_reg(0,1,rex_present), 2)
                    q = int(dvd / b); r = dvd - q*b
                    if q < -128 or q > 127: raise CPUException(0, "IDIV overflow")
                    self.set_reg(0,1,q & 0xFF,rex_present); self.set_reg(4,1,r & 0xFF,rex_present)
                elif sz == 4:
                    dvd = self._sign((self.get_reg(2,4,rex_present)<<32)|self.get_reg(0,4,rex_present), 8)
                    q = int(dvd / b); r = dvd - q*b
                    if q < -(1<<31) or q > (1<<31)-1: raise CPUException(0, "IDIV overflow")
                    self.set_reg(0,4,q & 0xFFFFFFFF,rex_present); self.set_reg(2,4,r & 0xFFFFFFFF,rex_present)
                else:
                    dvd = self._sign((self.regs[2]<<64)|self.regs[0], 16)
                    q = int(dvd / b); r = dvd - q*b
                    if q < -(1<<63) or q > (1<<63)-1: raise CPUException(0, "IDIV overflow")
                    self.regs[0] = q & MASK64; self.regs[2] = r & MASK64
            return
        # Shifts: 0xD1, 0xD3, 0xC1
        if opcode in (0xD1, 0xD3, 0xC1):
            sz = size
            mod, reg, rm = parse_modrm()
            ext = reg & 7
            if opcode == 0xD1: count = 1
            elif opcode == 0xD3: count = self.get_reg(1, 1, rex_present) & 0x3F
            else: count = read_imm(1) & 0x3F
            val = read_rm(rm, sz)
            res = self._shift(ext, val, count, sz)
            write_rm(rm, sz, res)
            return
        # 0x69 / 0x6B IMUL reg, rm, imm
        if opcode in (0x69, 0x6B):
            mod, reg, rm = parse_modrm()
            imm = read_imm(size if opcode == 0x69 else 1)
            a = self._sign(read_rm(rm, size), size)
            b = self._sign(imm, size if opcode == 0x69 else 1)
            res = a * b
            self.set_reg(reg, size, res & self._mask(size), rex_present)
            low = res & self._mask(size)
            self.rflags &= ~(CF | OF)
            if self._sign(low, size) != res: self.rflags |= CF | OF
            self._set_szpf(low, size)
            return
        # PUSH/POP reg
        if 0x50 <= opcode <= 0x57:
            r = (opcode - 0x50) | (8 if rex_b else 0)
            self.push(self.get_reg(r, 8, rex_present), 8)
            return
        if 0x58 <= opcode <= 0x5F:
            r = (opcode - 0x58) | (8 if rex_b else 0)
            v = self.pop(8)
            self.set_reg(r, 8, v, rex_present)
            return
        # CALL/RET/JMP
        if opcode == 0xE8:
            rel = self._sign(self._fetch(4), 4)
            self.push(self.rip, 8)
            self.rip = (self.rip + rel) & MASK64
            return
        if opcode == 0xE9:
            rel = self._sign(self._fetch(4), 4)
            self.rip = (self.rip + rel) & MASK64
            return
        if opcode == 0xEB:
            rel = self._sign(self._fetch(1), 1)
            self.rip = (self.rip + rel) & MASK64
            return
        if 0x70 <= opcode <= 0x7F:
            rel = self._sign(self._fetch(1), 1)
            if self._cond(opcode & 15):
                self.rip = (self.rip + rel) & MASK64
            return
        if opcode == 0xC3:
            self.rip = self.pop(8)
            return
        if opcode == 0xC2:
            imm = self._fetch(2)
            self.rip = self.pop(8)
            self.regs[4] = (self.regs[4] + imm) & MASK64
            return
        if opcode == 0x8D:  # LEA
            mod, reg, rm = parse_modrm()
            kind, v = rm
            if kind != "mem": raise CPUException(6, "LEA needs mem")
            self.set_reg(reg, size, v(), rex_present)
            return
        if opcode == 0x90:  # NOP / XCHG RAX,reg
            if rex_b:
                r = 8
                a = self.get_reg(0, size, rex_present); b = self.get_reg(r, size, rex_present)
                self.set_reg(0, size, b, rex_present); self.set_reg(r, size, a, rex_present)
            return
        if 0x91 <= opcode <= 0x97:
            r = (opcode - 0x90) | (8 if rex_b else 0)
            a = self.get_reg(0, size, rex_present); b = self.get_reg(r, size, rex_present)
            self.set_reg(0, size, b, rex_present); self.set_reg(r, size, a, rex_present)
            return
        if opcode in (0x86, 0x87):
            sz = 1 if opcode == 0x86 else size
            mod, reg, rm = parse_modrm()
            a = self.get_reg(reg, sz, rex_present); b = read_rm(rm, sz)
            self.set_reg(reg, sz, b, rex_present); write_rm(rm, sz, a)
            return
        if opcode == 0x98:
            if rex_w: self.regs[0] = self._sign(self.regs[0] & 0xFFFFFFFF, 4) & MASK64
            elif op66: self.set_reg(0, 2, self._sign(self.regs[0] & 0xFF, 1) & 0xFFFF, rex_present)
            else: self.set_reg(0, 4, self._sign(self.regs[0] & 0xFFFF, 2) & 0xFFFFFFFF, rex_present)
            return
        if opcode == 0x99:
            if rex_w: self.regs[2] = MASK64 if (self.regs[0] >> 63) & 1 else 0
            elif op66: self.set_reg(2, 2, 0xFFFF if (self.regs[0] >> 15) & 1 else 0, rex_present)
            else: self.set_reg(2, 4, 0xFFFFFFFF if (self.regs[0] >> 31) & 1 else 0, rex_present)
            return
        # LOOP family
        if opcode in (0xE0, 0xE1, 0xE2, 0xE3):
            rel = self._sign(self._fetch(1), 1)
            if opcode == 0xE3:
                cx = self.regs[1] & (0xFFFF if addr67 else MASK64)
                if cx == 0: self.rip = (self.rip + rel) & MASK64
            else:
                self.regs[1] = (self.regs[1] - 1) & MASK64
                take = False
                if opcode == 0xE2: take = (self.regs[1] & MASK64) != 0
                elif opcode == 0xE1: take = (self.regs[1] & MASK64) != 0 and (self.rflags & ZF)
                elif opcode == 0xE0: take = (self.regs[1] & MASK64) != 0 and not (self.rflags & ZF)
                if take: self.rip = (self.rip + rel) & MASK64
            return
        if opcode == 0xC9:  # LEAVE
            self.regs[4] = self.regs[5]
            self.rip = self.pop(8)
            return
        if opcode == 0xC8:  # ENTER
            imm16 = self._fetch(2); imm8 = self._fetch(1)
            self.push(self.regs[5], 8)
            self.regs[5] = self.regs[4]
            self.regs[4] = (self.regs[4] - imm16) & MASK64
            if imm8 & 1:
                for _ in range(imm16 // 8):
                    self.push(0, 8)
            return
        if opcode == 0xF4: self.halted = True; return
        if opcode == 0xFA: self.rflags &= ~IF_; return
        if opcode == 0xFB: self.rflags |= IF_; return
        if opcode == 0xFC: self.rflags &= ~DF; return
        if opcode == 0xFD: self.rflags |= DF; return
        if opcode == 0xF8: self.rflags &= ~CF; return
        if opcode == 0xF9: self.rflags |= CF; return
        if opcode == 0xF5: self.rflags ^= CF; return
        if opcode == 0xCC: raise CPUException(3, "INT3")
        if opcode == 0xCD:
            vec = self._fetch(1)
            h = self.int_handlers.get(vec)
            if h: h(self)
            else: raise CPUException(vec, f"INT {vec:#x}")
            return
        if opcode == 0xCF:  # IRET (simplified: pop RIP/CS/RFLAGS)
            self.rip = self.pop(8); self.pop(8); self.rflags = self.pop(8)
            return
        raise CPUException(6, f"unsupported opcode {opcode:#04x} at {start_rip:#x}")

    def _alu(self, name, a, b, size):
        if name == "ADD": return self._add_flags(a, b, size)
        if name == "SUB" or name == "CMP": return self._sub_flags(a, b, size)
        if name == "AND" or name == "TEST": return self._logic_flags(a & b, size)
        if name == "OR": return self._logic_flags(a | b, size)
        if name == "XOR": return self._logic_flags(a ^ b, size)
        raise ValueError(name)

    def _shift(self, ext, val, count, size):
        m = self._mask(size); bits = size * 8
        val &= m
        if count == 0: return val
        count %= bits if bits else count
        if ext == 0:  # ROL
            res = ((val << count) | (val >> (bits - count))) & m
            self.rflags &= ~CF
            if res & 1: self.rflags |= CF
            return res
        if ext == 1:  # ROR
            res = ((val >> count) | (val << (bits - count))) & m
            self.rflags &= ~CF
            if res & (1 << (bits-1)): self.rflags |= CF
            return res
        if ext == 2:  # RCL
            cf = 1 if (self.rflags & CF) else 0
            res = val
            for _ in range(count):
                ncf = 1 if (res >> (bits-1)) & 1 else 0
                res = ((res << 1) | cf) & m; cf = ncf
            self.rflags &= ~CF
            if cf: self.rflags |= CF
            return res
        if ext == 3:  # RCR
            cf = 1 if (self.rflags & CF) else 0
            res = val
            for _ in range(count):
                ncf = res & 1
                res = (res >> 1) | (cf << (bits-1)); cf = ncf
            self.rflags &= ~CF
            if cf: self.rflags |= CF
            return res
        if ext == 4 or ext == 6:  # SHL
            res = (val << count) & m
            self.rflags &= ~CF
            if count <= bits and ((val >> (bits - count)) & 1 if count else 0): self.rflags |= CF
            if count == 1:
                self.rflags &= ~OF
                if ((res >> (bits-1)) & 1) != (1 if (self.rflags & CF) else 0): self.rflags |= OF
            self._set_szpf(res, size)
            return res
        if ext == 5:  # SHR
            res = val >> count
            self.rflags &= ~CF
            if count and ((val >> (count-1)) & 1): self.rflags |= CF
            if count == 1:
                self.rflags &= ~OF
                if (val >> (bits-1)) & 1: self.rflags |= OF
            self._set_szpf(res, size)
            return res
        if ext == 7:  # SAR
            sval = self._sign(val, size)
            res = (sval >> count) & m
            self.rflags &= ~CF
            if count and ((sval >> (count-1)) & 1): self.rflags |= CF
            self._set_szpf(res, size)
            return res
        raise CPUException(6, f"shift /{ext}")

    def _exec_0f(self, op2, rex_w, rex_r, rex_x, rex_b, rex_present, op66, addr67):
        size = 8 if rex_w else (2 if op66 else 4)
        # Need ModR/M parsing again (duplicate minimal logic)
        def parse_modrm():
            m = self._fetch(1)
            mod = (m >> 6) & 3; reg = ((m >> 3) & 7) | (8 if rex_r else 0)
            rm = (m & 7) | (8 if rex_b else 0); rm_raw = m & 7
            if mod == 3: return mod, reg, ("reg", rm)
            base = None; index = None; scale = 1; disp = 0; rip_rel = False
            if rm_raw == 4:
                sib = self._fetch(1)
                scale = 1 << ((sib >> 6) & 3)
                idx = ((sib >> 3) & 7) | (8 if rex_x else 0)
                bas = (sib & 7) | (8 if rex_b else 0); bas_raw = sib & 7
                if ((sib >> 3) & 7) != 4 or rex_x: index = idx
                if mod == 0 and bas_raw == 5:
                    disp = self._sign(self._fetch(4), 4)
                else:
                    base = bas
                    if mod == 1: disp = self._sign(self._fetch(1), 1)
                    elif mod == 2: disp = self._sign(self._fetch(4), 4)
            elif mod == 0 and rm_raw == 5:
                rip_rel = True; disp = self._sign(self._fetch(4), 4)
            else:
                base = rm
                if mod == 1: disp = self._sign(self._fetch(1), 1)
                elif mod == 2: disp = self._sign(self._fetch(4), 4)
            def addr():
                a = disp
                if rip_rel: a += self.rip
                if base is not None: a += self.regs[base]
                if index is not None: a += self.regs[index] * scale
                return a & MASK64
            return mod, reg, ("mem", addr)
        def read_rm(rm_info, sz):
            k, v = rm_info
            return self.get_reg(v, sz, rex_present) if k == "reg" else self.read_mem(v(), sz)
        def write_rm(rm_info, sz, val):
            k, v = rm_info
            if k == "reg": self.set_reg(v, sz, val, rex_present)
            else: self.write_mem(v(), sz, val)

        if 0x80 <= op2 <= 0x8F:  # Jcc near
            rel = self._sign(self._fetch(4), 4)
            if self._cond(op2 & 15): self.rip = (self.rip + rel) & MASK64
            return
        if op2 == 0x05:  # SYSCALL
            if self.syscall_handler: self.syscall_handler(self)
            else:
                # default stub: return 0 in RAX, advance
                self.regs[0] = 0
            return
        if op2 == 0x07:  # SYSRET (simplified)
            self.rip = self.regs[1]
            return
        if op2 == 0xA2:  # CPUID
            leaf = self.regs[0] & 0xFFFFFFFF
            if leaf == 0:
                self.regs[0] = 0x0000000D; self.regs[1] = 0x68747541
                self.regs[2] = 0x444D4163; self.regs[3] = 0x656E7469
            elif leaf == 1:
                self.regs[0] = 0x000506E3; self.regs[1] = 0x00000000
                self.regs[2] = 0x00000000; self.regs[3] = 0x7FFAFBFF
            elif leaf == 0x80000001:
                self.regs[0] = 0; self.regs[1] = 0; self.regs[2] = 0; self.regs[3] = 0x2C100000
            else:
                self.regs[0] = self.regs[1] = self.regs[2] = self.regs[3] = 0
            return
        if op2 == 0xAF:  # IMUL reg, rm
            mod, reg, rm = parse_modrm()
            a = self._sign(self.get_reg(reg, size, rex_present), size)
            b = self._sign(read_rm(rm, size), size)
            res = a * b
            self.set_reg(reg, size, res & self._mask(size), rex_present)
            self.rflags &= ~(CF | OF)
            if self._sign(res & self._mask(size), size) != res: self.rflags |= CF | OF
            self._set_szpf(res & self._mask(size), size)
            return
        if op2 in (0xB6, 0xB7, 0xBE, 0xBF):  # MOVZX/MOVSX
            mod, reg, rm = parse_modrm()
            src_sz = 1 if op2 in (0xB6, 0xBE) else 2
            v = read_rm(rm, src_sz)
            if op2 in (0xBE, 0xBF): v = self._sign(v, src_sz) & MASK64
            self.set_reg(reg, 8 if rex_w else 4, v, rex_present)
            return
        if op2 in (0xA3, 0xAB, 0xB3, 0xBB):  # BT/BTS/BTR/BTC reg, rm
            mod, reg, rm = parse_modrm()
            bit = self.get_reg(reg, size, rex_present) % (size*8)
            cur = read_rm(rm, size)
            old = (cur >> bit) & 1
            self.rflags &= ~CF
            if old: self.rflags |= CF
            if op2 == 0xA3: pass  # BT
            elif op2 == 0xAB: write_rm(rm, size, cur | (1 << bit))
            elif op2 == 0xB3: write_rm(rm, size, cur & ~(1 << bit))
            elif op2 == 0xBB: write_rm(rm, size, cur ^ (1 << bit))
            return
        if op2 == 0x1F:  # NOP Ev
            parse_modrm(); return
        raise CPUException(6, f"unsupported 0F {op2:#04x}")

    # ---------- debug ----------
    def dump(self):
        lines = [f"RIP={self.rip:#018x} RFLAGS={self.rflags:#06x} steps={self.steps}"]
        for i, n in enumerate(REG_NAMES):
            lines.append(f"  {n:4s} = {self.regs[i]:#018x}")
        return "\n".join(lines)

def load_program(cpu: CPU, data: bytes, entry: int):
    cpu.mem[entry:entry+len(data)] = data
    cpu.rip = entry
    cpu.regs[4] = (len(cpu.mem) - 0x1000) & MASK64  # stack top near end of RAM
    cpu.regs[5] = 0

def main():
    ap = argparse.ArgumentParser(description="R64 x86-64 emulator (subset)")
    ap.add_argument("program", nargs="?", help="binary file with raw x86-64 code")
    ap.add_argument("--entry", default="0x1000", help="entry address (default 0x1000)")
    ap.add_argument("--max-steps", type=int, default=1_000_000)
    ap.add_argument("--test", action="store_true", help="run smoke test")
    args = ap.parse_args()
    if args.test:
        cpu = CPU()
        # mov rax, 40; add rax, 2; hlt
        code = bytes.fromhex("48C7C0280000004883C002F4")
        load_program(cpu, code, 0x1000)
        cpu.run(100)
        print(f"RAX={cpu.regs[0]} (expected 42)")
        print(cpu.dump())
        return 0 if cpu.regs[0] == 42 else 1
    if not args.program:
        ap.print_help(); return 2
    entry = int(args.entry, 0)
    with open(args.program, "rb") as f:
        data = f.read()
    cpu = CPU()
    load_program(cpu, data, entry)
    try:
        cpu.run(args.max_steps)
    except CPUException as e:
        print(f"CPU exception: {e}", file=sys.stderr)
        print(cpu.dump(), file=sys.stderr)
        return 1
    except Halt:
        pass
    print(cpu.dump())
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
