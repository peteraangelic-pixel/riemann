"""Tests for the ConnectX agent. Run: python -m pytest -q (or plain python)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import agent as A  # noqa: E402


class Obs:
    def __init__(self, board, mark):
        self.board = board
        self.mark = mark


class Cfg:
    columns = 7
    rows = 6
    inarow = 4
    actTimeout = 2


def empty_board():
    return [0] * 42


def drop(board, col, mark):
    for r in range(5, -1, -1):
        if board[r * 7 + col] == 0:
            board[r * 7 + col] = mark
            return r
    raise ValueError("column full")


def test_bitboard_orientation():
    """Kaggle's board[0] is the TOP-left cell; our bit 0 is the BOTTOM of col 0."""
    board = empty_board()
    drop(board, 0, 1)                       # one stone at the bottom of column 0
    pos, mask, nb = A.board_to_position(board, 1)
    assert nb == 1
    assert mask == A.BOT[0], hex(mask)
    assert pos == A.BOT[0]


def test_mark_two_is_recognised():
    board = empty_board()
    drop(board, 2, 1)
    drop(board, 3, 2)
    pos, mask, nb = A.board_to_position(board, 2)
    assert nb == 2
    assert pos == A.BOT[3]
    assert mask == A.BOT[2] | A.BOT[3]


def test_winning_spot_detection():
    # three in a row horizontally -> both ends complete it
    stones = A.BOT[1] | A.BOT[2] | A.BOT[3]
    spots = A.winning_spots(stones, stones)
    assert spots & A.BOT[0]
    assert spots & A.BOT[4]

    # vertical
    stones = A.BOT[2] | (1 << (2 * 7 + 1)) | (1 << (2 * 7 + 2))
    spots = A.winning_spots(stones, stones)
    assert spots == (1 << (2 * 7 + 3))

    # both diagonals
    diag = A.BOT[0] | (1 << (1 * 7 + 1)) | (1 << (2 * 7 + 2))
    assert A.winning_spots(diag, diag) & (1 << (3 * 7 + 3))
    anti = (1 << (3 * 7)) | (1 << (2 * 7 + 1)) | (1 << (1 * 7 + 2))
    assert A.winning_spots(anti, anti) & (1 << 3)


def test_takes_immediate_win():
    """X has 0,1,2 -> wins by playing column 3. O has 5,6 (legal counts)."""
    board = empty_board()
    for c in (0, 1, 2):
        drop(board, c, 1)
    for c in (6, 5):
        drop(board, c, 2)
    col = A.act(Obs(board, 1), Cfg)
    assert col == 3, col


def test_blocks_immediate_loss():
    board = empty_board()
    for c in range(3):
        drop(board, c, 2)
    drop(board, 6, 1)
    col = A.act(Obs(board, 1), Cfg)
    assert col == 3, col


def test_never_returns_full_column():
    board = empty_board()
    for r in range(6):
        board[r * 7 + 3] = 1 if r % 2 == 0 else 2
    obs = Obs(board, 1)
    col = A.act(obs, Cfg)
    assert board[col] == 0, col


def test_prefers_win_over_block():
    """When we can win now and also must block, winning comes first."""
    board = empty_board()
    for c in (0, 1, 2):
        drop(board, c, 1)   # we can win at 3
    for c in (4, 5, 6):
        drop(board, c, 2)   # opponent threatens 3 as well
    col = A.act(Obs(board, 1), Cfg)
    assert col == 3, col


def test_time_budget_respected():
    for stones in (0, 4, 10, 20):
        board = empty_board()
        mark = 1
        for i in range(stones):
            drop(board, [3, 4, 2, 5, 1, 6, 0][i % 7], mark)
            mark = 3 - mark
        t0 = time.time()
        col = A.act(Obs(board, mark), Cfg)
        dt = time.time() - t0
        assert 0 <= col < 7
        assert dt < 1.5, f"took {dt:.2f}s with {stones} stones"


def test_empty_board_is_legal_and_fast():
    t0 = time.time()
    col = A.act(Obs(empty_board(), 1), Cfg)
    assert 0 <= col < 7
    assert time.time() - t0 < 1.5


def test_full_board_does_not_crash():
    board = []
    for r in range(6):
        for c in range(7):
            board.append(1 if (r + c) % 2 == 0 else 2)
    col = A.act(Obs(board, 1), Cfg)
    assert 0 <= col < 7


def test_garbage_input_returns_legal_fallback():
    board = empty_board()
    obs = Obs(board, 1)
    # a configuration that lies about the board size must not raise
    class Bad:
        columns = 9
        actTimeout = 2
        inarow = 5
    col = A.act(obs, Bad)
    assert 0 <= col < 9


def replay(seq1):
    """1-based column sequence -> (pos, mask, nb) for the player to move."""
    board = empty_board()
    mark = 1
    for ch in seq1:
        drop(board, int(ch) - 1, mark)
        mark = 3 - mark
    return A.board_to_position(board, mark), mark


# Exact values cross-checked against an independent exhaustive negamax.
# The first two caught a floor-vs-truncation bug: Python's // floors, so
# -(x)//2 was one too negative for odd x (C++ truncates toward zero).
EXACT_CASES = {
    "611263441463274175361333646747727221": 2,
    "54325316156664614416524157212452": 4,
    "61341371465761775447211335652454576633": 0,
    "6732423567573214266654625473432715": -1,
}


def test_solve_exact_values():
    for seq, want in EXACT_CASES.items():
        (pos, mask, nb), _ = replay(seq)
        got = A.solve_exact(pos, mask, nb, 10.0)
        assert got == want, (seq, got, want)


def test_choose_returns_proven_optimal_endgame_move():
    """choose() must exploit solve_exact: the returned column attains the
    exact value of the position (child value == -root value)."""
    for seq in list(EXACT_CASES)[:2]:
        (pos, mask, nb), _ = replay(seq)
        root = A.solve_exact(pos, mask, nb, 10.0)
        optimal = {
            c for c in range(7)
            if A.can_play(mask, c)
            and A.solve_exact(pos ^ mask, mask | A.move_bit(mask, c), nb + 1, 10.0) == -root
        }
        assert optimal, seq
        t0 = time.time()
        col = A.choose(pos, mask, nb, 0.8)
        assert time.time() - t0 < 1.0
        assert col in optimal, (seq, col, optimal)


def test_choose_respects_budget_on_unprovable_position():
    (pos, mask, nb), _ = replay("442522227136456651542576")
    t0 = time.time()
    col = A.choose(pos, mask, nb, 0.5)
    dt = time.time() - t0
    assert 0 <= col < 7 and A.can_play(mask, col)
    assert dt < 0.8, dt


def test_beats_first_legal_in_both_colours():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        from kaggle_environments import make
    except ImportError:
        return                                    # engine optional for unit tests

    def first_legal(obs, config):
        return [c for c in range(config.columns) if obs.board[c] == 0][0]

    for me_first in (True, False):
        env = make("connectx", {"actTimeout": 2})
        if me_first:
            env.run([A.act, first_legal])
            assert env.steps[-1][0]["reward"] == 1
        else:
            env.run([first_legal, A.act])
            assert env.steps[-1][1]["reward"] == 1


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
            except AssertionError as e:
                failed += 1
                print(f"FAIL {name}: {e}")
    print("failed:", failed)
    sys.exit(1 if failed else 0)
