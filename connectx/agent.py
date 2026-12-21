"""
ConnectX agent — the file submitted to Kaggle.

One self-contained module, standard library only (Kaggle runs just this file).

Search pieces:
  * `search`        - iterative deepening alpha-beta with a threat-based
                      evaluation, transposition table, killer moves and
                      forced-move extension at the horizon.
  * `solve_exact`   - Pons-style exact alpha-beta (non-losing-move pruning,
                      binary search on the score) used for endgames; `choose`
                      returns a move that provably attains the exact value
                      whenever the proof fits in the budget.

Everything degrades gracefully: `act` always returns a legal column well
inside the 2 s budget.
"""

from time import time

# ------------------------------------------------------------------ bitboard
W, H = 7, 6
STRIDE = H + 1
BOTTOM = 0x40810204081
BOARD = BOTTOM * ((1 << H) - 1)
COL = [((1 << H) - 1) << (c * STRIDE) for c in range(W)]
TOP = [1 << (c * STRIDE + H - 1) for c in range(W)]
BOT = [1 << (c * STRIDE) for c in range(W)]
ORDER = (3, 4, 2, 5, 1, 6, 0)

INF = 1 << 28
WIN = 1 << 20
MIN_SCORE, MAX_SCORE = -18, 18


class TimeUp(Exception):
    pass


try:
    (0).bit_count

    def pc(x):
        return x.bit_count()
except AttributeError:                                    # Python < 3.10
    def pc(x):
        return bin(x).count("1")


def winning_spots(position, mask):
    """Empty cells that would complete a 4-in-a-row for `position`."""
    r = (position << 1) & (position << 2) & (position << 3)
    p = (position << STRIDE) & (position << (2 * STRIDE))
    r |= p & (position << (3 * STRIDE))
    r |= p & (position >> STRIDE)
    p = (position >> STRIDE) & (position >> (2 * STRIDE))
    r |= p & (position << STRIDE)
    r |= p & (position >> (3 * STRIDE))
    p = (position << H) & (position << (2 * H))
    r |= p & (position << (3 * H))
    r |= p & (position >> H)
    p = (position >> H) & (position >> (2 * H))
    r |= p & (position << H)
    r |= p & (position >> (3 * H))
    p = (position << (H + 2)) & (position << (2 * (H + 2)))
    r |= p & (position << (3 * (H + 2)))
    r |= p & (position >> (H + 2))
    p = (position >> (H + 2)) & (position >> (2 * (H + 2)))
    r |= p & (position << (H + 2))
    r |= p & (position >> (3 * (H + 2)))
    return r & (BOARD ^ mask)


def possible(mask):
    return (mask + BOTTOM) & BOARD


def move_bit(mask, c):
    return (mask + BOT[c]) & COL[c]


def can_play(mask, c):
    return not (mask & TOP[c])


def bit_to_col(bit):
    return (bit.bit_length() - 1) // STRIDE


# --------------------------------------------------------------- evaluation
def count_three(stones, mask):
    """Windows of four holding exactly three stones and one empty cell."""
    total = 0
    m = stones
    for step in (1, STRIDE, H, H + 2):
        s2, s3 = step * 2, step * 3
        total += pc((m << step) & (m << s2) & (m << s3))
        total += pc((m >> step) & (m << step) & (m << s2))
        total += pc((m >> s2) & (m >> step) & (m << step))
        total += pc((m >> s3) & (m >> s2) & (m >> step))
    return total


def evaluate(pos, mask):
    """Static score for the player to move."""
    opp = pos ^ mask
    pm = possible(mask)
    mine = winning_spots(pos, mask) & pm
    theirs = winning_spots(opp, mask) & pm
    nm, nt = pc(mine), pc(theirs)
    if nt >= 2:
        return -WIN // 4
    if nm >= 2:
        return WIN // 4
    score = 60 * (nm - nt)
    score += 8 * (count_three(pos, mask) - count_three(opp, mask))
    score += 2 * (pc(pos & COL[3]) - pc(opp & COL[3]))
    return score


# ------------------------------------------------------------- exact solver
def solve_exact(pos, mask, nb, budget):
    """Exact score for the player to move, or None when the budget runs out."""
    tt = {}
    deadline = time() + budget
    nodes = [0]

    def tick():
        nodes[0] += 1
        if not (nodes[0] & 1023) and time() > deadline:
            raise TimeUp

    def non_losing(p, m):
        pm = possible(m)
        opp = winning_spots(p ^ m, m)
        forced = pm & opp
        if forced:
            if forced & (forced - 1):
                return 0
            pm = forced
        return pm & ~(opp >> 1)

    def negamax(p, m, n, alpha, beta):
        tick()
        nxt = non_losing(p, m)
        if nxt == 0:
            return -((W * H - n) // 2)   # trunc toward zero, as in C++
        if n >= W * H - 2:
            return 0
        mn = -((W * H - 2 - n) // 2)
        if alpha < mn:
            alpha = mn
            if alpha >= beta:
                return alpha
        mx = (W * H - 1 - n) // 2
        if beta > mx:
            beta = mx
            if alpha >= beta:
                return beta
        key = p + m
        val = tt.get(key)
        if val:
            if val > MAX_SCORE - MIN_SCORE + 1:
                lo = val + 2 * MIN_SCORE - MAX_SCORE - 2
                if alpha < lo:
                    alpha = lo
                    if alpha >= beta:
                        return alpha
            else:
                hi = val + MIN_SCORE - 1
                if beta > hi:
                    beta = hi
                    if alpha >= beta:
                        return beta
        moves = []
        for c in ORDER:
            bit = nxt & COL[c]
            if bit:
                moves.append((pc(winning_spots(p | bit, m)), c))
        moves.sort(reverse=True)
        for _, c in moves:
            v = -negamax(p ^ m, m | move_bit(m, c), n + 1, -beta, -alpha)
            if v >= beta:
                tt[key] = v + MAX_SCORE - 2 * MIN_SCORE + 2
                return v
            if v > alpha:
                alpha = v
        tt[key] = alpha - MIN_SCORE + 1
        return alpha

    try:
        if winning_spots(pos, mask) & possible(mask):
            return (W * H + 1 - nb) // 2
        mn = -((W * H - nb) // 2)
        mx = (W * H + 1 - nb) // 2
        while mn < mx:
            med = mn + (mx - mn) // 2
            mn_half = -((-mn) // 2) if mn < 0 else mn // 2   # C++ mn/2 (trunc)
            if med <= 0 and mn_half < med:
                med = mn_half
            elif med >= 0 and mx // 2 > med:
                med = mx // 2
            r = negamax(pos, mask, nb, med, med + 1)
            if r <= med:
                mx = r
            else:
                mn = r
        return mn
    except TimeUp:
        return None


# --------------------------------------------------------------- deep search
def search(pos, mask, nb, budget, max_depth=10):
    """Iterative deepening negamax. Returns (column, value, reached_depth)."""
    deadline = time() + budget
    nodes = [0]
    tt = {}
    killers = {}

    def tick():
        nodes[0] += 1
        if not (nodes[0] & 255) and time() > deadline:
            raise TimeUp

    def negamax(p, m, n, depth, alpha, beta, ply):
        tick()
        pm = possible(m)
        if winning_spots(p, m) & pm:
            return WIN - ply
        if n >= W * H:
            return 0
        theirs = winning_spots(p ^ m, m) & pm
        if theirs:
            if theirs & (theirs - 1):
                return -WIN + ply + 2
            forced = pm & theirs
        else:
            forced = pm
        if not forced:
            return -WIN + ply + 2
        if depth <= 0 and forced == pm:
            # quiet position: static evaluation is meaningful here
            return evaluate(p, m)
        # (when forced, keep searching: forced replies are always extended)

        key = (p + m) * 34 + depth
        hit = tt.get(key)
        alpha0 = alpha
        if hit is not None:
            flag, val = hit
            if flag == 0:
                return val
            if flag == 1 and val > alpha:
                alpha = val
                alpha0 = alpha
            elif flag == 2 and val < beta:
                beta = val
            if alpha >= beta:
                return val

        cands = [c for c in ORDER if forced & COL[c]]
        if len(cands) > 1:
            k = killers.get(ply)
            if k in cands:
                cands.remove(k)
                cands.insert(0, k)
            scored = []
            for c in cands:
                m2 = move_bit(m, c)
                scored.append((pc(winning_spots(p | m2, m)), c))
            scored.sort(reverse=True)
            cands = [c for _, c in scored]

        best, best_c = -INF, cands[0]
        for c in cands:
            v = -negamax(p ^ m, m | move_bit(m, c), n + 1, depth - 1, -beta, -alpha, ply + 1)
            if v > best:
                best = v
                best_c = c
                if v > alpha:
                    alpha = v
                    if alpha >= beta:
                        killers[ply] = c
                        break
        if best <= alpha0:
            tt[key] = (2, best)
        elif best >= beta:
            tt[key] = (1, best)
        else:
            tt[key] = (0, best)
        return best

    legal = [c for c in ORDER if can_play(mask, c)]
    if not legal:
        return 0, 0, 0, {}
    win = winning_spots(pos, mask) & possible(mask)
    if win:
        for c in ORDER:
            if win & COL[c]:
                return c, WIN, 0, {c: WIN}
    theirs = winning_spots(pos ^ mask, mask) & possible(mask)
    if theirs and not (theirs & (theirs - 1)):
        for c in ORDER:
            if theirs & COL[c]:
                return c, 0, 0, {c: 0}
    if theirs:
        legal = [c for c in ORDER if theirs & COL[c]]

    best_c, best_v, best_d = legal[0], 0, 0
    root_scores = {c: 0 for c in legal}
    for d in range(2, max_depth + 1, 2):
        try:
            alpha = -INF
            local_best, local_v = best_c, -INF
            local_scores = {}
            for c in [best_c] + [x for x in legal if x != best_c]:
                v = -negamax(pos ^ mask, mask | move_bit(mask, c), nb + 1,
                             d - 1, -INF, -alpha, 1)
                local_scores[c] = v
                if v > local_v:
                    local_v, local_best = v, c
                    if v > alpha:
                        alpha = v
                if alpha >= WIN - 64:
                    break
        except TimeUp:
            break
        best_c, best_v, best_d = local_best, local_v, d
        root_scores.update(local_scores)
        if best_v >= WIN - 64 or best_v <= -WIN + 64:
            break
    return best_c, best_v, best_d, root_scores


# ----------------------------------------------------------------- choosing
def board_to_position(board, mark):
    pos = mask = 0
    nb = 0
    for idx, cell in enumerate(board):
        if not cell:
            continue
        r, c = divmod(idx, W)                    # Kaggle: row 0 is the top row
        bit = 1 << (c * STRIDE + (H - 1 - r))
        mask |= bit
        if cell == mark:
            pos |= bit
        nb += 1
    return pos, mask, nb


def _fallback(board, columns):
    for c in range(min(columns, len(board))):
        if board[c] == 0:
            return c
    return 0


def choose(pos, mask, nb, budget=1.0):
    legal = [c for c in ORDER if can_play(mask, c)]
    if not legal:
        return 0

    pm = possible(mask)
    win = winning_spots(pos, mask) & pm
    if win:
        for c in ORDER:
            if win & COL[c]:
                return c

    opp_threats = winning_spots(pos ^ mask, mask) & pm
    if opp_threats and not (opp_threats & (opp_threats - 1)):
        for c in ORDER:
            if opp_threats & COL[c]:
                return c

    # Two phases share the budget: a quick heuristic search gives a safe move,
    # then an exact endgame solve (when the board is small enough) can replace
    # it with a proven optimal one.
    search_budget = budget * (0.4 if nb >= 14 else 1.0)
    best_search, _, _, root_scores = search(pos, mask, nb, max(0.02, search_budget * 0.95))
    if nb < 14:
        return best_search

    # Endgame: prove the value of the position, then return the first move (in
    # search order) that provably attains it. Anything unproven falls back to
    # the heuristic search, so this phase can only help.
    remaining = max(0.01, budget - search_budget) * 0.95
    root_value = solve_exact(pos, mask, nb, remaining * 0.45)
    if root_value is None:
        return best_search
    ordering = sorted(legal, key=lambda c: -root_scores.get(c, -INF))
    # Partition a fixed child budget between the remaining moves (recomputed
    # from the clock each round): earlier moves finishing instantly donate
    # their share, but the phase can never overrun its slice of the budget.
    child_deadline = time() + remaining * 0.55
    for i, c in enumerate(ordering):
        left = child_deadline - time()
        if left <= 0.005:
            break
        slot = left / max(len(ordering) - i, 1)
        v = solve_exact(pos ^ mask, mask | move_bit(mask, c), nb + 1, slot)
        if v is None:
            break
        if v == -root_value:   # child value is from the opponent's perspective
            return c
    return best_search


# ------------------------------------------------------------------ Kaggle
def _simple_agent(board, mark, columns):
    """Safe generic fallback for non-standard boards (the search below is
    specialised for 7x6 with 4 in a row)."""
    def run(mark_, board_):
        rows = len(board_) // columns if columns else 0
        # win now / block now
        for m in (mark_, 3 - mark_):
            for c in range(columns):
                col = [board_[r * columns + c] for r in range(rows)]
                if col[0] != 0:
                    continue
                for r in range(rows - 1, -1, -1):
                    if board_[r * columns + c] == 0:
                        board_[r * columns + c] = m
                        won = _won(board_, rows, columns, r, c, m)
                        board_[r * columns + c] = 0
                        if won:
                            return c
                        break
        for c in range(columns):
            if board_[c] == 0:
                return c
        return 0

    def _won(b, rows, cols, r, c, m):
        for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
            k = 1
            for s in (1, -1):
                i = 1
                while True:
                    rr, cc = r + dr * i * s, c + dc * i * s
                    if 0 <= rr < rows and 0 <= cc < cols and b[rr * cols + cc] == m:
                        k += 1
                        i += 1
                    else:
                        break
            if k >= 4:
                return True
        return False

    return run(mark, list(board))


def act(observation, configuration):
    try:
        board = observation.board if not isinstance(observation, dict) else observation["board"]
        mark = observation.mark if not isinstance(observation, dict) else observation["mark"]
    except Exception:
        return 0

    # Kaggle default is actTimeout = 2 s; use a bit over half of it and cap at
    # 1.2 s so a slow shared runner can never time us out.
    columns, budget = W, 1.0
    try:
        columns = int(configuration.columns)
        budget = float(configuration.actTimeout) * 0.55
    except Exception:
        pass
    budget = max(0.05, min(budget, 1.2))

    # the optimised search assumes the standard 7x6 board with 4 in a row
    rows = len(board) // columns if columns else 0
    inarow = getattr(configuration, "inarow", 4) if configuration is not None else 4
    if columns != W or rows != H or inarow != 4:
        return _simple_agent(board, mark, columns)

    try:
        pos, mask, nb = board_to_position(board, mark)
        col = choose(pos, mask, nb, budget)
        if 0 <= col < columns and board[col] == 0:
            return col
        return _fallback(board, columns)
    except Exception:
        return _fallback(board, columns)
