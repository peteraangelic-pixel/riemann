# R64 — 64-bitowy procesor x86-64 (projekt)

> **R64 „Wisła"** — kompletny, budowalny projekt procesora zgodnego z x86-64:
> specyfikacja mikroarchitektury, emulator funkcjonalny w Pythonie
> oraz szkielet RTL w SystemVerilog. Repo bazowe: `riemann`.

## Co tu jest

| Plik / katalog | Co to jest |
|---|---|
| `DESIGN.md` | Pełna specyfikacja: ISA, pipeline, cache, MMU, FPU/SIMD, zasilanie, proces technologiczny, plan walidacji |
| `emu/r64emu.py` | Działający emulator x86-64 (subset): 16 GPR, REX, ModR/M+SIB, flagi, CALL/RET/Jcc, MUL/DIV, PUSH/POP, SYSCALL — bez zależności |
| `emu/test_emu.py` | Testy jednostkowe emulatora (uruchom: `python3 emu/test_emu.py`) |
| `rtl/*.sv` | Szkielet RTL SystemVerilog: `top`, `fetch`, `decode`, `execute`, `alu`, `regfile`, `cache` |
| `rtl/README.md` | Jak budować RTL (Verilator / iverilog / Yosys) |

## Szybki start

```bash
# testy emulatora
python3 x86cpu/emu/test_emu.py

# uruchom program binarny (surowy kod x86-64, entry domyślnie 0x1000)
python3 x86cpu/emu/r64emu.py program.bin --entry 0x1000 --max-steps 100000
```

## Status / zakres

Pełny x86-64 (Intel SDM, ~3000 stron, 1000+ instrukcji, AVX-512, SGX, TDX…)
to projekt na lata i zespół kilkudziesięciu inżynierów. Ten projekt celowo
dzieli pracę na fazy:

- **Faza 1 (tu):** baseline x86-64 + SSE4.2/AVX2 subset — emulator + RTL skeleton + spec.
- **Faza 2:** superskalarny OoO (ROB, RS, LSQ), L1/L2/L3, TLB, 4-level paging.
- **Faza 3:** AVX-512, AMX, PCIe/CXL, DDR5, RAS, PTP, telemetria.

Emulator z Fazy 1 jest już wykonywalny i testowany. RTL z Fazy 1 to
syntezowalny szkielet (nie pełny OoO) — patrz `DESIGN.md §12` (plan walidacji).

## Uwaga o linku z X

Link `x.com/naumov_0/status/2137308001497186517` nie otwiera się z tego
środowiska (X blokuje scraping: HTTP 400/403, wymaga logowania i JS;
Nitter jest wyłączony od sierpnia/września 2026). Jeśli treść tweeta
i komentarzy ma wpłynąć na projekt, wklej tekst / zrzut ekranu — dopracuję
specyfikację pod te wymagania.
