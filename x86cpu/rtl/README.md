# RTL — szkielet rdzenia R64 (SystemVerilog)

Struktura katalogu (zgodna z `../README.md` i fazami z `../DESIGN.md`):

| Plik | Zawartość |
|---|---|
| `r64_pkg.sv` | Pakiet: szerokości, `uop_t`, flagi RFLAGS, kody warunków Jcc, `cond_true()` |
| `r64_top.sv` | Top: rdzeń + I-cache + D-cache + interfejs pamięci 64-bit |
| `r64_pipeline.sv` | 5-stopniowy potok IF/ID/EX/MEM/WB z forwardingiem i flushem na skokach |
| `r64_fetch.sv` | IF: PC + BTB 32 wpisy (Faza 1: predykcja statyczna, każdy skok = flush) |
| `r64_decode.sv` | ID: dekoder podzbioru x86-64 (REX, MOV/ALU/LEA/Jcc/CALL/RET) → `uop_t` |
| `r64_regfile.sv` | 16×64-bit GPR, 2R/1W (Faza 1 ARF; Faza 2 → PRF+ROB) |
| `r64_alu.sv` | ALU 64-bit + flagi (CF/PF/AF/ZF/SF/OF) |
| `r64_cache.sv` | L1 64 KiB direct-mapped, write-back (Faza 2/3: 8-way + L2/L3) |

## Zakres (Faza 1)

Szkielet pokazuje **strukturę przepływu danych i hazardów**, nie pełną implementację:
dekoder obsługuje podzbiór instrukcji zgodny z emulatorem (`../emu/r64emu.py`),
każdy skok = flush potoku (bez predykcji kierunku), pamięć = prosta liniowa.
Pełny dekoder CISC→RISC, OoO (ROB 512, 10-wide dispatch), TAGE, L2/L3 — **Faza 2**.

## Budowanie / symulacja

Wymagane jedno z narzędzi (poza sandboxem; tu ich nie ma):

```bash
# Verilator (zalecane) - lint + symulacja z testbenchem:
verilator --lint-only -Wall rtl/*.sv
# iverilog:
iverilog -g2012 -o rtl/sim.vvp rtl/*.sv tb/tb_top.sv && vvp rtl/sim.vvp
# synteza (Yosys, przykład dla FPGA):
yosys -p "read_verilog -sv rtl/*.sv; hierarchy -top r64_top; synth -top r64_top; stat"
```

Testbench `tb/tb_top.sv` (do dopisania w Fazie 1): podaje program
`mov rax,40; add rax,2; hlt` i sprawdza RAX=42 — zgodnie z `../emu/r64emu.py --test`.

## Uwagi projektowe

- RAX **nie** jest rejestrem zerowym (x86) — patrz komentarz w `r64_regfile.sv`.
- `0xC7 /0` z REX.W bierze imm32 sign-extended (błąd znaleziony w emulatorze,
  poprawiony — ten sam przypadek w dekoderze).
- Pipeline: forwarding EX/MEM→EX, stall tylko na load-use (do dopracowania w Fazie 2).
