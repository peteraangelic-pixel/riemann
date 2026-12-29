# Post X: naumov_0 / 2137308001497186517 — zebrane dane

Zebrane przez workflow `xfetch` / `xfetch2` (GitHub Actions, ubuntu-latest +
Chromium/Playwright + proxy translate.goog + artefakty z runów `browse-x-status`).
Surowe pliki: `out/`, `out2/`–`out9/` w tym katalogu.

## Post (Aleksei Naumov @naumov_0, 27.12.2026, 527 tys. wyświetleń, 80 odpowiedzi, 1274 polubień, 26 cytowań)

> I gave Claude Opus 5.6 and GPT-6.3 Astra a chip task like the one in OpenAI's GPT-Ada release: design a 64-bit processor from scratch. Same prompt, both at high effort.
>
> Astra took 43 minutes and cost $8.78. Opus took all 24 hours and cost $96.67.
>
> Here's the one I'd use. [wideo 50 s]

**Wideo** (klatki: `out3/frames/f_01..13.jpg`, mp4 1080x1350: `video.twimg.com/amplify_video/2137307517302579200/...`):
porównanie dwóch chipów (layouty narysowane w tej samej skali: Memory/Logic/Registers):
- **GPT-6.3 Astra**: skończył w 43:24, koszt $8.78, **1.2×** prędkości referencyjnego open-source'owego rdzenia (CVA6), **1215/1215 testów**.
- **Claude Opus 5.6**: zatrzymany na limicie 24:00:00, koszt $96.67, **6.1×** CVA6, **1213/1215 testów**.
- Środek wideo: Astra "testuje podczas gdy layout biegnie", Opus "pisze procesor blok po bloku" (SystemVerilog, np. `module rot64`, `rvc import cpu_pkg` — czyli rdzeń RV64 jak CVA6), "tuning jak kod staje się bramkami", wykres "Its finished layouts, in MHz" (878→1023 MHz przy kolejnych próbach place), "Every one had the bug" (878, 959, 980, 1009, 1023 — rzadki bug był w każdym zapisanym layoutcie), symulacja przyspieszona 200×→4000× ("Sped up 20× more, Opus takes that long").

## Komentarze autora (własny wątek pod postem — pełny tekst z `out6/A1_translate_goog.html` i `out5/run52445051540.../x_status_browser.txt`)

1. "I'd take the Opus chip. It's 5× faster than Astra's, and 6× faster than CVA6, an open-source processor. It cost 11× more and still has 2 failing tests out of 1,215. If you need a small processor that just works, take Astra's. It passed them all."
2. "Opus runs at 928 MHz, Astra at 445. Opus also does more per clock tick: up to three instructions at once, against one for Astra. Astra used only 38% of the area I allowed. It had room for a much faster design and didn't use it. Opus used 94%."
3. "My favorite part: 20 hours in, one of Opus's own 2,500 random test programs gave a wrong result. The bug was in every layout it had saved. It fixed the bug, but ran out of time before a new layout finished. So I ran the layout on its last files and graded that."
4. "So why did Opus take 24 hours? Mostly it was waiting for its own tools. The model itself worked for about 2.4 hours. The other 21.6 went to commands running, mostly layouts and simulations."
5. "You still have to check its work. On the Opus chip, two test programs never finish, because interrupts arrive about every 60 clock ticks. That's the first thing I'd fix. My grader is strict, so by its rules Astra passes the task and Opus doesn't."
6. "It's one run each, and nobody has manufactured these chips. My reference and area limit aren't OpenAI's, so don't compare these numbers with GPT-Ada's. An 8-hour Opus run and all the checks are here too: xp0.dev — 64-bit processor · Electronics Design Sample"

Topowa widoczna odpowiedź: @JerrycockDaniel: "Why not give astra persistent?" (138 polubień).
Pozostałe ~79 odpowiedzi wymagają logowania (ściana logowania X dla gości) — niedostępne bez konta.

## Dane benchmarku: xp0.dev, task `rv64-core-v1` ("RV64 core · 64-bit processor from scratch")

Źródło: `out9/net_electronics_sample.json` (przechwycone przez Chromium).

- **Zadanie**: "Design a 64-bit RISC-V processor from scratch that can boot an operating system and run ordinary applications… A good processor follows the specification exactly and runs programs as fast as it can within a fixed chip area." Uwaga: benchmark dotyczy **RV64 (RISC-V)**, referencja to **CVA6** — nie x86.
- **Bramy (gates)**: G1 "Builds" (translacja do bramek, bez błędów), G2 "Correct results" (setki programów testowych vs referencyjny symulator), G3 "Buildable layout" (pełny layout + DRC/LVS + timing, mieści się w area).
- **Kryteria**: R1 Speed (≥80% prędkości referencji; liczone cykle na ukrytych programach × MHz z finalnego layoutu), R2 Floating point, R3 Virtual memory (OS), R4 Exceptions and interrupts, R5 Memory order (atomics), R6 Slow memory (późne/nieregularne odpowiedzi pamięci). Score = R1 × średnia(R2..R6). Testy: oracle + mutanty + "attacki" (14 szt. w tym zadaniu; w poście: 1215 programów).
- **Runy** (model, reward, passed, koszt, czas):
  - GPT-6.3 Astra — reward 1.0, **passed**, $8.78, 43 min, 1.21× referencji, wszystkie testy OK.
  - GPT-6.2 Sol — 0.8, $26.29, 1.02×, "dwa przerwania czekające — bierze złe pierwsze" (kolejność priorytetów przerwań!).
  - Claude Opus 5.6 (8 h) — 0.6, $113.70, 4.77×, jeden zły wynik w pamięci wirtualnej + jeden program wisi przy wolnej pamięci.
  - Claude Opus 5.6 (24 h, timeout) — 0.8, $96.67, **6.05×**, dwa programy nie kończą się, gdy przerwania przychodzą bardzo często (~co 60 cykli).
  - Gemini 4 Neon — 0 / 0.4 / 0.7047 (różne runy; jeden zły wynik w 279 programach = score 0).
- **Findings autora**: "Four attempts, and only the simplest processor passes. The other three are fast enough, but each fails in a rare case." — szybkie rdzenie padają na rzadkich przypadkach: kolejność przerwań, pamięć wirtualna, wolna pamięć.

## Wnioski dla naszego projektu x86-64 (patrz też DESIGN.md §"Wnioski z posta")

1. Weryfikacja hidden-testami przeciw symulatorowi referencyjnemu (R2/G2) — mamy to: `emu/test_emu.py`.
2. Najczęstsza przyczyna porażek szybkich projektów: **przerwania/wyjątki (R4), pamięć wirtualna (R3), wolna pamięć (R6), kolejność pamięci (R5)** — w DESIGN.md traktujemy je jako first-class (sekcja przerwań, 4-poziomowe stronicowanie, LSQ z memory ordering).
3. Prędkość = cykle × MHz z **finalnego layoutu** (R1/G3) — dlatego Faza 2/3 ma zamknięcie timingowe i budżet area.
4. Prosty projekt (Astra: 1 IPC, 445 MHz, 38% area) wygrywa "passuje wszystko"; superskalar (Opus: 3 IPC, 928 MHz, 94% area) jest 5× szybszy ale pada na rzadkich przypadkach — oba podejścia mają sens zależnie od celu (nasz cel: "dobry" = szybki AND poprawny → faza 2 OoO + rygorystyczne testy przerwań).
5. Model marnuje czas na czekanie na narzędzia (21.6/24 h) — wniosek procesowy, nie projektowy.
