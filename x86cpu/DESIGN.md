# R64 „Wisła" — specyfikacja mikroarchitektury (x86-64)

Wersja: 0.1 (Faza 1). Język: polski. Status: projekt koncepcyjny + emulator + RTL skeleton.

---

## 1. Cele i pozycjonowanie

**R64** to 64-bitowy procesor x86-64 klasy desktopowej (konkurent Zen 4 / Raptor Cove),
celowo **bez** licencjonowanych rozszerzeń Intel (AVX-512, AMX, SGX, TDX) w Fazie 1 —
tylko baseline + SSE4.2 + AVX2 subset, co upraszcza walidację i unika patentów.

| Parametr | Cel (Faza 2, docelowy) | Faza 1 (emulator/RTL) |
|---|---|---|
| Rdzenie | 8× P-core, 1 wątek/r., SMT2 opcjonalnie | 1 rdzeń, 1 wątek |
| Proces | 5 nm (N5P), 8C ~ 120 mm² | — (model funkcjonalny) |
| Zegar | 3,0 GHz base / 5,0 GHz boost | — |
| TDP | 65 W (PL1), 95 W (PL2) | — |
| Pamięć | DDR5-6400 2×64-bit, ECC | płaski RAM 256 MB |
| I/O | PCIe 5.0 x16, 2× USB4, NVMe | — |
| ISA | x86-64 + SSE4.2 + AVX2 (subset) | baseline subset (patrz §3) |

**Nie-cele Faz 1–2:** AVX-512, AMX, SGX/TDX, CXL, HBM, GPU zintegrowane.

## 2. Architektura logiczna (widoczna dla programisty)

### 2.1 Rejestry

- 16× GPR 64-bit: `RAX RCX RDX RBX RSP RBP RSI RDI R8–R15`
  (podrejestry 32/16/8-bit, w tym `AH/CH/DH/BH` gdy brak REX).
- `RIP` 64-bit, `RFLAGS` (CF PF AF ZF SF TF IF DF OF + IOPL/NT/RF/VM/AC/VIF/VIP/ID).
- Rejestry segmentowe `CS DS ES FS GS SS` (w trybie 64-bit w większości ignorowane,
  `FS/GS` zachowane dla TLS), `GDTR/IDTR/LDTR/TR`.
- Rejestry sterujące `CR0–CR8`, debug `DR0–DR7`, `EFER` (LME/LMSLE/NXE/SCE/LMSLE…),
  `STAR/LSTAR/CSTAR/FMASK`, `KERNEL_GS_BASE`, `TSC`, `MSR` (LBR, PAT, MTRR, EFER…).
- Rejestry XMM/YMM/ZMM (128/256/512-bit, Faza 3: 512-bit; Faza 1: 128/256-bit),
  `MXCSR`, `x87` (80-bit, Faza 2), `MMX` (legacy).

### 2.2 Tryby pracy

| Tryb | Opis |
|---|---|
| Real (16-bit) | tylko dla BIOS/UEFI legacy, Faza 3 |
| Protected (32-bit) | Faza 3 (kompatybilność) |
| Long 64-bit | **główny** — `EFER.LME=1`, `CS.L=1` |
| Long Compatibility | 32/16-bit w long mode |
| SMM / VMX / SVM | Faza 3 (SMM minimalny, wirtualizacja KVM) |

### 2.3 Pamięć wirtualna

- **4-level paging** (48-bit VA → 48-bit PA, 4 KiB strony, PS 2M/1G),
  **5-level paging** (57-bit, LA57) opcjonalnie przez `CR4.LA57`.
- PCID (12-bit, `CR4.PCIDE`), INVPCID/INVLPGB, SMAP/SMEP/PKE, NX, PAT/MTRR.
- TLB: DTLB 64×4K + 32×2M/1G, STLB 2048×4K + 512×2M/1G, ASID.
- Page-walk cache (PWC) 4× 4-entry, spekulatywny walk.

### 2.4 Przerwania i wyjątki

IDT 256 wpisów, wektory 0–31 CPU (DE/DB/NMI/BP/OF/BR/UD/GP/PF/MF/AC/MC…),
APIC (x2APIC), MSI/MSI-X, IPI, TSC-deadline, MCE/CMCI.
`SYSCALL/SYSRET`, `INT/INTO/IRET`, `HLT`, `MONITOR/MWAIT` (Faza 3).

## 3. ISA — subset Faz 1 (emulator)

Emulator `emu/r64emu.py` implementuje **baseline x86-64 subset**:

- Prefiksy: `0x66` (op-size), `0x67` (addr-size), REX `0x40–0x4F`, `0xF2/0xF3`,
  segmentowe (ignorowane poza FS/GS), `0x2E/0x36/0x3E/0x26/0x64/0x65`.
- `MOV` (0x88–0x8B, 0xC6/0xC7, 0xB8–0xBF, 0xA0–0xA3), `LEA` (0x8D),
  `XCHG` (0x86/0x87, 0x90–0x97), `CBW/CWDE/CDQE` (0x98), `CWD/CDQ/CQO` (0x99).
- ALU: `ADD/SUB/AND/OR/XOR/CMP/TEST` (0x01/0x03/0x05, 0x29/0x2B/0x2D,
  0x21/0x23/0x25, 0x31/0x33/0x35, 0x39/0x3B/0x3D, 0x84/0x85, 0xA8/0xA9),
  `INC/DEC/NEG/NOT` (0xFF/0xF7/0xF6), `IMUL` (0x69/0x6B, 0x0F 0xAF),
  `MUL/IMUL/DIV/IDIV` (0xF7/0xF6), przesunięcia `SHL/SHR/SAR/ROL/ROR/RCL/RCR`
  (0xD1/0xD3/0xC1), `MOVZX/MOVSX` (0x0F 0xB6/0xB7/0xBE/0xBF).
- Stos: `PUSH/POP` (0x50–0x5F, 0xFF /6, 0x8F /0), `CALL` (0xE8, 0xFF /2),
  `RET` (0xC3, 0xC2), `ENTER/LEAVE` (0xC8/0xC9).
- Skoki: `JMP` (0xE9/0xEB/0xFF /4), `Jcc` (0x70–0x7F, 0x0F 0x80–0x8F),
  `LOOP/LOOPE/LOOPNE/JCXZ` (0xE0–0xE3).
- Inne: `NOP` (0x90), `CPUID` (0x0F 0xA2), `SYSCALL` (0x0F 0x05),
  `SYSRET` (0x0F 0x07), `INT3` (0xCC), `INT` (0xCD), `IRET` (0xCF),
  `HLT` (0xF4), `CLI/STI/CLD/STD/CLC/STC/CMC` (0xFA/0xFB/0xFC/0xFD/0xF8/0xF9/0xF5).
- Flagi: CF PF AF ZF SF OF DF IF — pełna arytmetyka flag dla ADD/SUB/CMP/TEST,
  INC/DEC (bez CF), NEG, przesunięć, IMUL/MUL/DIV.

**Poza subsetem (Faza 2+):** SSE/AVX, x87, MMX, 3DNow!, FPU, stringi
(0xA4–0xAF), I/O (IN/OUT), LOCK/REP, segmentowe load, taski, VMX/SVM.

## 4. Mikroarchitektura (docelowa, Faza 2)

### 4.1 Pipeline (14 etapów)

```
Fetch (6-wide, 64B/cykl, DIB + L1I)
  → Decode (8-wide, µop cache 1536 entry, 6K µop)
    → Dispatch (10-wide, ROB 512, RS 256, LSQ 128/72)
      → Execute (4× ALU, 3× AGU, 2× FPU 256-bit, 1× BRU)
        → Retire (8-wide, in-order)
```

- **Fetch:** 2× 32B fetch buffer, BTB 8K entry (bimodal + gshare + perceptron),
  RAS 32 entry, DIB (Decoded Instruction Buffer) 64KB.
- **Decode:** x86 → µop (max 7 µop/instr), µop cache hit ~80%.
- **OoO:** ROB 512, RS 256 (wake-up/select 10-wide), LQ 128, SQ 72,
  regfile fizyczny 352 entry (rename, 16 arch + 336 fiz.), free list.
- **Execute:** 4× ALU (1-cykl, 64-bit), 3× AGU (LEA + load/store),
  2× FPU (256-bit, FMA), 1× BRU (2-cykl), 1× MOVU.
- **Retire:** 8-wide, 1× branch/cykl, store commit 2/cykl.

### 4.2 Cache i prefetch

| Poziom | Rozmiar | Asocjacja | Latencja | Przepustowość |
|---|---|---|---|---|
| L1I | 64 KB | 8-way | 4 cykle | 64 B/cykl |
| L1D | 64 KB | 12-way | 4 cykle | 2× load + 1× store |
| L2 | 1 MB/core | 8-way | 14 cykli | 64 B/cykl |
| L3 | 32 MB (współdzielony) | 16-way | 40 cykli | 64 B/cykl |
| LLC | — | — | — | — |

Prefetch: L1 stride + stream, L2 SPP (signature path), L3 next-line.
Koherencja: MESI, directory, snoop filter, CCX (8 rdzeni, 2× CCX).

### 4.3 FPU / SIMD

- 2× 256-bit FPU (AVX2), FMA3, VEX 2/3-byte, 16× YMM arch (32× z AVX-512 w Fazie 3).
- x87 80-bit (Faza 2), MMX legacy.
- MXCSR, FTZ/DAZ, rounding, exception maski.

### 4.4 Zasilanie i zegar

- DVFS 8 stanów, P-states, C-states (C0–C10), PCU, PLL, LDO.
- Boost: 5,0 GHz (1 rdzeń), 4,6 GHz (8 rdzeni), TVB, XFR.
- TDP 65 W, telemetria (power/thermal), PROCHOT, throttling.

## 5. Interfejsy

- **DDR5-6400** 2× 64-bit + ECC, on-die ECC, refresh, RAS.
- **PCIe 5.0** x16 (GPU), x4 (NVMe), x1 (NIC), ACS/ATS/ARI, VF.
- **USB4 / Thunderbolt**, **SATA** (legacy), **SPI/I2C/UART** (debug).
- **Debug:** JTAG, DCI, trace (PT), performance counters (PMU, 4× 48-bit).

## 6. Bezpieczeństwo

- SMEP/SMAP/PKE, NX, CET (shadow stack + IBT), SMAP, STAC/CLAC.
- Speculative execution mitigations: IBRS/IBPB, STIBP, retpoline,
  microcode updates, BHI, SRSO, MDS, L1D flush.
- Platform: Secure Boot, TPM 2.0, measured boot, fuse.

## 7. Fizyczny projekt (Faza 3)

- 5 nm, 8C, ~120 mm², flip-chip BGA, 2× DDR5, PCIe PHY, USB PHY.
- DFT: scan, BIST (L1/L2/L3, PLL, PHY), boundary scan.
- Signoff: STA, IR-drop, EM, DRC/LVS, formal (Jasper/VC Formal).

## 8. Oprogramowanie

- BIOS/UEFI (EDK II), bootloader, Linux (KVM), Windows (HAL),
  kompilatory (GCC/Clang `-march=x86-64-v3`), testy (x86torture, lmbench, SPEC).

## 9. Ryzyka i otwarte pytania

1. **Patenty x86:** Intel/AMD IP — Faza 1 to model edukacyjny, nie produkt.
2. **µop cache vs decode:** trade-off mocy/area.
3. **AVX2 subset:** które instrukcje w Fazie 1 vs 2.
4. **SMT:** 2 wątki/r. — zysk ~15–25%, koszt mocy.
5. **5-level paging:** domyślnie on/off.

## 10. Plan walidacji

- Emulator: testy jednostkowe (`emu/test_emu.py`), fuzzing vs QEMU/Bochs.
- RTL: symulacja (Verilator), formal (sby/yosys), synteza (Yosys),
  STA (OpenSTA), testy random (riscv-dv analog: x86-dv).
- Krzem: A0/A1, bring-up, BIOS, Linux boot, SPEC CPU2017.

## 11. Co dalej (propozycje)

- [ ] Rozszerzyć emulator o SSE4.2 (MOVDQU, PCMP*, CRC32).
- [ ] Dodać 4-level paging + TLB do emulatora.
- [ ] Rozbudować RTL o ROB/RS/LSQ (OoO).
- [ ] Dodać testy: Fibonacci, memcpy, sortowanie, CRC32.
- [ ] Dodać CI: `python3 emu/test_emu.py` + Verilator lint.

## 12. Wnioski z posta naumov_0 (x.com/2137308001497186517, zebrane przez xfetch — patrz `xfetch/X_POST.md`)

Post porównuje modele projektujące 64-bitowy procesor "od zera" na benchmarku
xp0.dev `rv64-core-v1` (uwaga: benchmark to **RV64/RISC-V z referencją CVA6**,
nie x86 — nasz projekt x86-64 idzie dalej, ale wnioski metodologiczne są wspólne):

- Astra (43 min, $8.78): prosty rdzeń 1 IPC @ 445 MHz, 38% area, **1215/1215 testów** — wygrywa "passuje wszystko".
- Opus (24 h, $96.67): 3 IPC @ 928 MHz, 94% area, **6.1× CVA6**, ale 1213/1215 — dwa programy nie kończą się przy przerwaniach co ~60 cykli.
- Autor: "I'd take the Opus chip… If you need a small processor that just works, take Astra's"; grader rygorystyczny: **Astra zalicza, Opus nie**.
- Benchmark: gates G1 build / G2 wyniki vs symulator referencyjny / G3 layout+DRC+timing;
  kryteria R1 speed (cykle × MHz layoutu, ≥80% referencji), R2 FP, R3 VM, **R4 przerwania/wyjątki**, R5 kolejność pamięci, R6 wolna pamięć.
- "Only the simplest processor passes. The other three are fast enough, but each fails in a rare case."

**Co to zmienia w tym projekcie:**
1. R4 (przerwania/wyjątki), R3 (paging), R6 (wolna pamięć), R5 (memory ordering) traktujemy jako **first-class** — to one są przyczyną porażek szybkich projektów. W §2.3/§2.4 i LSQ Fazy 2 są już priorytetem.
2. Walidacja = hidden testy vs emulator referencyjny (§10: `test_emu.py` + fuzzing vs QEMU) — jak G2.
3. Prędkość liczymy jako cykle × MHz z finalnego layoutu — uzasadnia Fazę 3 (zamknięcie timingowe, budżet area).
4. Cel "dobry procesor" = szybki **i** poprawny → Faza 2 (OoO) musi iść w parze z testami przerwań/pagingu, nie tylko wydajnością.

## 13. Pozycjonowanie: co znaczy „lepszy niż obecny rynek”

**Uczciwa odpowiedź:** procesor lepszy od Intela/AMD w segmencie desktop/server
nie powstanie solo — nie chodzi o pomysł, tylko o skalę: ekosystem x86 (~40 lat
oprogramowania), patenty (krzyżowe licencje Intel↔AMD), weryfikacja (tysiące
inżynierów, miliardy dolarów), dostęp do fabu (maska 3 nm ~10–30 mln USD).
Nawet Apple/Google budowały własne chipy zespołami 1000+ osób.

**„Lepszy” ma sens w niszach, gdzie liczą się inne metryki niż surowy IPC:**

| Metryka | Dlaczego tu można wygrać |
|---|---|
| **perf/W i perf/mm² w konkretnym zadaniu** | incumbenty optymalizują średnią, nie niszę (DSP, krypto, edge AI) |
| **audytowalność / brak zamkniętego firmware** | Intel ME / AMD PSP są czarne skrzynki; w pełni otwarty RTL to realna przewaga (privacy, infrastruktura krytyczna) |
| **koszt licencji i IP** | RISC-V = zero opłat patentowych; x86 wymaga licencji od Intel/AMD |
| **edukacja i badania** | otwarty, udokumentowany projekt z emulatorem + RTL |
| **rozszerzenia domenowe** | custom instrukcje pod własny workload |

**Konkretny cel dla R64 (mierzalny, jak w benchmarku xp0):** poprawność 1215/1215
testów hidden (bramka G2) ORAZ prędkość ≥ 3–6× referencyjnego otwartego rdzenia
(CVA6) przy tym samym procesie i area ≤ 90% — to poziom, który osiągnął Opus
(928 MHz, 3 IPC) i który jest realistyczny dla małego OoO 3-wide (§4).
Przy 5 nm i ~900 MHz daje to ~2,7 mld instr./s na rdzeń.

**x86 czy RISC-V:** x86-64 zostaje w projekcie jako **model edukacyjny** (emulator
+ RTL — świetny do nauki), bo implementacja x86 wymaga licencji patentowych.
Jeśli celem byłby realny produkt „lepszy od rynku”, legalnie bezpieczna droga to
**RISC-V** (rosnący ekosystem: Linux, LLVM, toolchainy) — wtedy ten sam szkielet
(emulator, pipeline, cache, walidacja) przepisujemy na RV64. Decyzja do podjęcia
przed Fazą 2.

## 14. Uwagi o zakresie

Pełny x86-64 to nie „jeden plik". Intel SDM Vol. 1–4 to ~3000 stron.
Ten dokument + emulator + RTL to **Faza 1** — działający fundament,
na którym można budować Fazę 2 (OoO) i Fazę 3 (krzem).
