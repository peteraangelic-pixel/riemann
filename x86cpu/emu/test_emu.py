#!/usr/bin/env python3
"""Testy emulatora R64. Uruchom: python3 emu/test_emu.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from r64emu import CPU, load_program, CPUException

def run(code_hex, entry=0x1000, max_steps=10000):
    cpu = CPU()
    load_program(cpu, bytes.fromhex(code_hex), entry)
    cpu.run(max_steps)
    return cpu

def check(name, cond, extra=""):
    status = "OK " if cond else "FAIL"
    print(f"[{status}] {name} {extra}")
    if not cond:
        raise SystemExit(f"test failed: {name} {extra}")

# 1. mov rax,40; add rax,2; hlt  (48 C7 C0 28.. ; 48 83 C0 02 ; F4)
cpu = run("48C7C0280000004883C002F4")
check("mov+add", cpu.regs[0] == 42, f"RAX={cpu.regs[0]}")

# 2. mov eax, 0xFFFFFFFF; add eax,1 -> ZF=1, CF=1 (32-bit)
cpu = run("B8FFFFFFFF0501000000F4")
check("add32 flags", cpu.regs[0] == 0 and (cpu.rflags & 0x40) and (cpu.rflags & 0x01),
      f"RAX={cpu.regs[0]:#x} RFLAGS={cpu.rflags:#x}")

# 3. push/pop: mov rax,0x1234; push rax; xor rax,rax; pop rcx; hlt
cpu = run("48C7C03412000050 4831C059F4".replace(" ", ""))
check("push/pop", cpu.regs[1] == 0x1234 and cpu.regs[0] == 0,
      f"RCX={cpu.regs[1]:#x}")

# 4. call/ret: call sub at 0x100A; hlt at 0x1005; sub: mov eax,42; ret
#    0x1000: E8 05000000 | 0x1005: F4 | 0x1006: 90x4 | 0x100A: B8 2A000000 C3
cpu = run("E805000000F490909090B82A000000C3")
check("call/ret", cpu.regs[0] == 42, f"RAX={cpu.regs[0]}")

# 5. loop: mov ecx,3; xor eax,eax; loop: inc eax; loop loop; hlt
#    B9 03000000 | 31 C0 | FF C0 | E2 FD | F4
cpu = run("B90300000031C0FFC0E2FCF4")
check("loop", cpu.regs[0] == 3 and cpu.regs[1] == 0, f"RAX={cpu.regs[0]} RCX={cpu.regs[1]}")

# 6. jcc: mov eax,1; cmp eax,1; je +3; mov eax,99; hlt  (je skips mov)
#    B8 01000000 | 83 F8 01 | 74 05 | B8 63000000 | F4
cpu = run("B80100000083F8017405B863000000F4")
check("je taken", cpu.regs[0] == 1, f"RAX={cpu.regs[0]}")

# 7. mul/div: mov eax,6; mov ecx,7; imul eax,ecx; hlt  (6*7=42)
#    B8 06000000 | B9 07000000 | 0F AF C1 | F4
cpu = run("B806000000B9070000000FAFC1F4")
check("imul", cpu.regs[0] == 42, f"RAX={cpu.regs[0]}")

# 8. div: mov eax,42; mov ecx,6; xor edx,edx; div ecx; hlt (42/6=7)
#    B8 2A000000 | B9 06000000 | 31 D2 | F7 F1 | F4
cpu = run("B82A000000B90600000031D2F7F1F4")
check("div", cpu.regs[0] == 7 and cpu.regs[2] == 0, f"RAX={cpu.regs[0]} RDX={cpu.regs[2]}")

# 9. memory: mov rax,[0x2000]; mov [0x2000],rax pattern via lea+mov
#    mov rax,0x1122334455667788; mov [0x2000],rax; xor rax,rax; mov rax,[0x2000]; hlt
#    48 B8 8877665544332211 | 48 89 04 25 00200000 | 48 31 C0 | 48 8B 04 25 00200000 | F4
cpu = run("48B8887766554433221148890425002000004831C0488B042500200000F4")
check("mem mov", cpu.regs[0] == 0x1122334455667788, f"RAX={cpu.regs[0]:#x}")

# 10. shl: mov eax,1; shl eax,4; hlt (1<<4=16)
#     B8 01000000 | C1 E0 04 | F4
cpu = run("B801000000C1E004F4")
check("shl", cpu.regs[0] == 16, f"RAX={cpu.regs[0]}")

# 11. REX.W mov r8: mov r8, 99; mov rax, r8; hlt
#     49 C7 C0 63000000 | 4C 89 C0 | F4
cpu = run("49C7C0630000004C89C0F4")
check("rex r8", cpu.regs[0] == 99 and cpu.regs[8] == 99, f"RAX={cpu.regs[0]} R8={cpu.regs[8]}")

# 12. DIV by zero -> #DE
try:
    cpu = run("B82A000000B90000000031D2F7F1F4")
    check("div0 raises", False, "no exception")
except CPUException as e:
    check("div0 raises", e.vector == 0, f"vec={e.vector}")

# 13. CPUID leaf 0 -> RBX contains 'Auth' (0x68747541)
cpu = run("B8000000000FA2F4")
check("cpuid", cpu.regs[1] == 0x68747541, f"RBX={cpu.regs[1]:#x}")

# 14. movzx: mov al,0xFF; movzx eax,al; hlt  (B0 FF | 0F B6 C0 | F4)
cpu = run("B0FF0FB6C0F4")
check("movzx", cpu.regs[0] == 0xFF, f"RAX={cpu.regs[0]:#x}")

# 15. lea: lea rax,[rbx+8] with rbx=0x1000 -> 0x1008
#     48 C7 C3 00100000 | 48 8D 43 08 | F4
cpu = run("48C7C300100000488D4308F4")
check("lea", cpu.regs[0] == 0x1008, f"RAX={cpu.regs[0]:#x}")

print("\nWszystkie testy OK (15/15)")
