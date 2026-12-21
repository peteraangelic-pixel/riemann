# Connect X (Kaggle) — agent

[Connect X](https://www.kaggle.com/competitions/connectx) is a "Simulations"
competition: you submit a Python file whose `act(observation, configuration)`
returns a column. Board 7×6, 4 in a row, 2 s per move.

## Files

| file | what it is |
|---|---|
| `agent.py` | the agent, single self-contained module (stdlib only) |
| `submission.py` | `agent.py` + Kaggle boilerplate — **this is what you upload** |
| `make_submission.py` | regenerates `submission.py` from `agent.py` |
| `test_agent.py` | unit tests (board orientation, wins, blocks, time budget, fallbacks) |
| `arena.py` | local matches via `kaggle-environments` |
| `solver.cpp` | independent C++ solver (Pons-style bitboard alpha-beta) used to *verify* and to benchmark |
| `submit.py` | pushes `submission.py` with the Kaggle API |

## How the agent thinks

Positions are bitboards in the classic Pons layout (column `c` = bits
`c*7..c*7+5`, bit `c*7+6` is a sentinel, so "is the column full" and "where
does the stone land" are single additions). Evaluation and win detection are
shift/and tricks over whole boards; nothing is done cell by cell.

1. **Immediate win** → take it. **Single opponent threat** → block it.
2. **Alpha-beta search** (iterative deepening, transposition table, killer
   moves, threat-count move ordering, forced-move extension so a forced block
   never ends the search at the horizon).
3. **Exact endgame** (`solve_exact`, Pons' non-losing-move pruning): when the
   board is small enough it proves the score of the position and returns a move
   that provably attains it. The heuristic search result is used as move
   ordering and as the fallback when the clock runs out.
4. Everything is inside a hard deadline (~55 % of `actTimeout`, capped at
   1.2 s) and `act` always returns a legal column, even for unexpected input.

## Measured locally

Against the reference `negamax` agent shipped with `kaggle-environments`
(same engine Kaggle uses, 2 s/move, both colours alternating), through the
actual submission entry point `submission.act`:

```
vs negamax: 10 wins, 0 draws, 0 losses   (5 games per colour)
vs random:   6 wins, 0 draws, 0 losses
```

The same agent via the arena harness (`choose` with a 1.0 s budget) also
went 10/10 against `negamax`.

Exactness cross-checks (all scores in the usual convention where the empty
7x6 board is a loss for the player to move):

* Python `solve_exact` vs an independent exhaustive alpha-beta negamax
  (no transposition table, no bounds, no binary search): **42/42** random
  legal positions with 24-36 stones.
* Python `solve_exact` vs the C++ solver (`solver.cpp`): **18/18** random
  legal positions with 20-30 stones, plus the known-value cases in
  `test_agent.py`.

Two real bugs were caught by these checks and fixed before submitting:
Python's `//` floors where the C++ reference truncates toward zero, which
made `solve_exact` one point too optimistic on odd-parity losses; and the
exact-endgame move test in `choose()` compared the child's value (opponent
to move) against the root value without negating it, so the proven-optimal
move was never actually returned.

## Run it yourself

```bash
pip install kaggle-environments
cd connectx
python test_agent.py                 # unit tests
python make_submission.py            # rebuild submission.py
python arena.py vs negamax --games 10 --swap --time 1.0
```

C++ reference solver:

```bash
make solver                          # builds ./solver_bin
./solver_bin solve --seconds=15 4 3 2 1 4 2 0 5 0 4 5 5 5 3 5 0 3 3 0 5 4 1 3 0 4 6 1 0 1 3 4 1
                                   # exact score of a 32-stone position (= 4); moves are 0-based columns
./solver_bin move 0.5 3 3            # best move with a 0.5 s budget
./solver_bin book 8 book.bin 300     # exact opening book, position-keyed (very slow; see below)
```

## Submitting

The agent submits itself through GitHub Actions, the same way as the
Pokemon/Gemma competition workflows in this account: the workflow writes
the repository secret to `~/.kaggle/access_token` (or `kaggle.json`) and
runs `submit.py`. It needs either secret, most simply
**`KAGGLE_API_TOKEN`** (kaggle.com -> Settings -> *Create New Token*;
add it under this repository's Settings -> Secrets and variables ->
Actions), with `KAGGLE_USERNAME` + `KAGGLE_KEY` as the legacy fallback.

Trigger a submission by pushing a change to `connectx/submission.py` or
`connectx/submit.trigger` (touch that file to re-submit the same agent),
or manually via Actions -> *connectx-submit* -> Run workflow. Without the
secrets the workflow still runs the tests and finishes green, noting that
the submission was skipped.

Locally, with credentials in the environment:

```bash
export KAGGLE_API_TOKEN=...
python submit.py --message "alpha-beta + exact endgame"
```

## Notes / next steps

* Opening book: `solver_bin book` computes exact scores for positions by
  ply (keyed by the full bitboard position, mirror-canonicalised); the empty
  7x6 board is the hardest known solve (~hours of CPU even for the reference
  solver), so no book is shipped. Early positions do not resolve within
  practical single-thread budgets - the tool reports them as unresolved
  instead of guessing.
* Further strength would come from a C-extension/ctypes build of
  `solver.cpp` inside the submission (Kaggle runs plain Python files, so it
  would have to embed and compile at import time — possible but fragile).
