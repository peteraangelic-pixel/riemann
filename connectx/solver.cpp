// ConnectX / Connect-Four exact solver (bitboard, alpha-beta + transposition table).
//
// Board layout follows Pascal Pons' scheme: column c occupies bits
// [c*7, c*7+6), the bottom cell is bit c*7 and bit c*7+6 is a sentinel
// (always empty) that makes column overflow detection branch-free.
//
// Usage:
//   ./solver solve <col> <col> ...      exact score of the position after moves
//   ./solver book <plies> <out.bin>     build opening book (exact scores)
//   ./solver bench <plies> <seconds>    count solutions of the book positions
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <vector>
#include <string>
#include <chrono>
#include <set>
#include <array>
#include <algorithm>
#include <unordered_map>

namespace cx {

constexpr int W = 7;
constexpr int H = 6;
constexpr int STRIDE = H + 1;
constexpr int MIN_SCORE = -(W * H) / 2 + 3;   // -18
constexpr int MAX_SCORE = (W * H + 1) / 2 - 3; // 18
constexpr uint64_t BOTTOM = 0x40810204081ULL;
constexpr uint64_t BOARD = BOTTOM * ((1ULL << H) - 1);

using u64 = uint64_t;

inline int popcount(u64 x) { return __builtin_popcountll(x); }

// floor(x / 2) -- C++ truncates toward zero, which is wrong for negative scores
inline int fdiv2(int x) { return x >= 0 ? x / 2 : -((-x + 1) / 2); }

inline u64 bottom_mask_col(int c) { return 1ULL << (c * STRIDE); }
inline u64 column_mask(int c) { return ((1ULL << H) - 1) << (c * STRIDE); }
inline u64 top_mask_col(int c) { return 1ULL << (c * STRIDE + H - 1); }

struct Position {
  u64 pos = 0;   // stones of the player to move
  u64 mask = 0;  // all stones
  int nb = 0;    // stones on the board

  bool canPlay(int c) const { return (mask & top_mask_col(c)) == 0; }
  bool canWinNext() const { return winning_position() & possible(); }
  u64 possible() const { return (mask + BOTTOM) & BOARD; }
  u64 key() const { return pos + mask + BOTTOM; }

  u64 opponent_winning_position() const {
    return compute_winning_position(pos ^ mask, mask);
  }

  u64 winning_position() const { return compute_winning_position(pos, mask); }

  bool isWinningMove(int c) const {
    return (winning_position() & possible() & column_mask(c)) != 0;
  }

  static u64 compute_winning_position(u64 position, u64 mask) {
    // Line steps in this layout: vertical = 1, horizontal = STRIDE (= H+1),
    // diagonals = H+2 and H.  (Not STRIDE+-1: those hit the sentinel bit.)
    u64 r = (position << 1) & (position << 2) & (position << 3);
    // horizontal
    u64 p = (position << STRIDE) & (position << 2 * STRIDE);
    r |= p & (position << 3 * STRIDE);
    r |= p & (position >> STRIDE);
    p = (position >> STRIDE) & (position >> 2 * STRIDE);
    r |= p & (position << STRIDE);
    r |= p & (position >> 3 * STRIDE);
    // diagonal 1 (step H)
    p = (position << H) & (position << 2 * H);
    r |= p & (position << 3 * H);
    r |= p & (position >> H);
    p = (position >> H) & (position >> 2 * H);
    r |= p & (position << H);
    r |= p & (position >> 3 * H);
    // diagonal 2 (step H+2)
    p = (position << (H + 2)) & (position << 2 * (H + 2));
    r |= p & (position << 3 * (H + 2));
    r |= p & (position >> (H + 2));
    p = (position >> (H + 2)) & (position >> 2 * (H + 2));
    r |= p & (position << (H + 2));
    r |= p & (position >> 3 * (H + 2));
    return r & (BOARD ^ mask);
  }

  void play(int c) {
    u64 m = (mask + bottom_mask_col(c)) & column_mask(c);  // add a bit in the column
    pos ^= mask;
    mask |= m;
    nb++;
  }

  void playCol(int c) { play(c); }

  void playMove(u64 m) {
    pos ^= mask;
    mask |= m;
    nb++;
  }

  u64 possibleNonLosingMoves() const {
    u64 possible_mask = possible();
    u64 opponent_win = opponent_winning_position();
    u64 forced = possible_mask & opponent_win;
    if (forced) {
      if (forced & (forced - 1)) return 0;  // two threats: lost
      possible_mask = forced;
    }
    return possible_mask & ~(opponent_win >> 1);  // never play right below a threat
  }

  int moveScore(u64 move) const {
    return popcount(compute_winning_position(pos | move, mask));
  }
};

constexpr int ORDER[W] = {3, 2, 4, 1, 5, 0, 6};

struct MoveSorter {
  struct Entry { u64 move; int score; };
  Entry entries[W + 1];
  int size = 0;
  void add(u64 m, int s) {
    int i = size++;
    while (i && entries[i - 1].score < s) {
      entries[i] = entries[i - 1];
      i--;
    }
    entries[i] = {m, s};
  }
  u64 next() {
    if (!size) return 0;
    u64 m = entries[0].move;
    for (int i = 1; i < size; i++) entries[i - 1] = entries[i];
    size--;
    return m;
  }
};

// ---------------------------------------------------------------- transposition table
// 8-bit value: 0 = empty, 1+v = lower bound (v+SHIFT), 128+v = upper bound.
constexpr int TT_SHIFT = 21;  // exact scores live in [-21, 21]

struct TranspositionTable {
  std::vector<uint32_t> tags;
  std::vector<uint8_t> vals;
  uint64_t size;
  uint64_t mask;

  explicit TranspositionTable(int bits = 22) { resize(bits); }

  void resize(int bits) {
    size = 1ULL << bits;
    mask = size - 1;
    tags.assign(size, 0);
    vals.assign(size, 0);
  }
  void reset() {
    std::fill(tags.begin(), tags.end(), 0u);
    std::fill(vals.begin(), vals.end(), 0);
  }
  inline uint64_t index(u64 key) const {
    return (uint64_t)((key * 0x9E3779B97F4A7C15ULL) >> 24) & mask;
  }
  static inline uint32_t tagOf(u64 key) {
    return ((uint32_t)(key >> 31) | 1u);  // never 0
  }
  inline uint8_t get(u64 key) const {
    uint64_t i = index(key);
    return tags[i] == tagOf(key) ? vals[i] : 0;
  }
  inline void put(u64 key, int score, bool lower) {
    uint64_t i = index(key);
    tags[i] = tagOf(key);
    vals[i] = (uint8_t)((lower ? 1 : 128) + score + TT_SHIFT);
  }
};

struct Solver {
  TranspositionTable &tt;
  uint64_t nodes = 0;
  uint64_t limit = (uint64_t)-1;
  double deadline = 1e300;
  bool aborted = false;

  explicit Solver(TranspositionTable &t) : tt(t) {}

  inline bool timeUp() {
    auto now = std::chrono::steady_clock::now().time_since_epoch().count();
    if (now > deadline) aborted = true;
    return aborted;
  }

  int negamax(const Position &P, int alpha, int beta) {
    // Requires: P cannot win next move; the caller (solve/analyze) checks that.
    nodes++;
    if (nodes > limit) aborted = true;
    if (aborted) return 0;
    if ((nodes & 1023) == 0 && timeUp()) return 0;

    u64 possible = P.possibleNonLosingMoves();
    if (possible == 0)  // no non-losing move: opponent wins next move
      return -(W * H - P.nb) / 2;

    if (P.nb >= W * H - 2) return 0;  // draw

    int mn = -(W * H - 2 - P.nb) / 2;
    if (alpha < mn) {
      alpha = mn;
      if (alpha >= beta) return alpha;
    }
    int mx = (W * H - 1 - P.nb) / 2;
    if (beta > mx) {
      beta = mx;
      if (alpha >= beta) return beta;
    }

    const u64 key = P.key();
    if (uint8_t v = tt.get(key)) {
      if (v < 128) {  // lower bound
        mn = (int)v - 1 - TT_SHIFT;
        if (alpha < mn) {
          alpha = mn;
          if (alpha >= beta) return alpha;
        }
      } else {        // upper bound
        mx = (int)v - 128 - TT_SHIFT;
        if (beta > mx) {
          beta = mx;
          if (alpha >= beta) return beta;
        }
      }
    }

    MoveSorter moves;
    for (int i = W; i--;)
      if (u64 m = possible & column_mask(ORDER[i])) moves.add(m, P.moveScore(m));

    while (u64 m = moves.next()) {
      Position P2 = P;
      P2.playMove(m);
      int score = -negamax(P2, -beta, -alpha);
      if (aborted) return 0;
      if (score >= beta) {
        tt.put(key, score, true);
        return score;
      }
      if (score > alpha) alpha = score;
    }
    tt.put(key, alpha, false);
    return alpha;
  }

  int solve(const Position &P, bool weak = false) {
    if (P.canWinNext()) return (W * H + 1 - P.nb) / 2;
    int mn = -(W * H - P.nb) / 2;
    int mx = (W * H + 1 - P.nb) / 2;
    if (weak) {
      mn = -1;
      mx = 1;
    }
    while (mn < mx) {
      int med = mn + (mx - mn) / 2;
      if (med <= 0 && mn / 2 < med) med = mn / 2;
      else if (med >= 0 && mx / 2 > med) med = mx / 2;
      int r = negamax(P, med, med + 1);
      if (aborted) return mn;
      if (r <= med) mx = r;
      else mn = r;
    }
    return mn;
  }
};

// ------------------------------------------------------------------ book build
inline u64 mirror(u64 b) {
  u64 r = 0;
  for (int c = 0; c < W; c++) {
    u64 col = (b >> (c * STRIDE)) & ((1ULL << H) - 1);
    r |= col << ((W - 1 - c) * STRIDE);
  }
  return r;
}

inline u64 canon_key(const Position &P) {
  // key for a position and its left-right mirror, whichever is smaller
  u64 k = P.key();
  u64 mpos = mirror(P.pos);
  u64 mmask = mirror(P.mask);
  u64 k2 = mpos + mmask + BOTTOM;
  return k < k2 ? k : k2;
}

int build_book(int plies, const char *out, double seconds) {
  TranspositionTable tt(26);
  Solver s(tt);
  s.deadline = std::chrono::steady_clock::now().time_since_epoch().count() +
               (long long)(seconds * 1e9);
  // BFS over positions by ply
  std::unordered_map<uint64_t, std::pair<u64, u64>> seen;  // canon key -> (pos, mask)
  seen.reserve(1 << 20);
  std::vector<std::pair<u64, u64>> frontier, nextf;
  Position root;
  seen[canon_key(root)] = {root.pos, root.mask};
  frontier.push_back({root.pos, root.mask});
  std::vector<std::pair<uint64_t, int>> book;  // canon key -> score (player to move)
  int resolved = 0, unresolved = 0;
  for (int ply = 0; ply <= plies; ply++) {
    nextf.clear();
    for (auto &pm : frontier) {
      Position P;
      P.pos = pm.first;
      P.mask = pm.second;
      P.nb = popcount(P.mask);
      int score = s.solve(P);
      if (!s.aborted) book.push_back({canon_key(P), score});
      if (s.aborted) unresolved++; else resolved++;
      if (s.aborted) break;
      if (ply < plies) {
        for (int c = 0; c < W; c++) {
          if (!P.canPlay(c)) continue;
          Position Q = P;
          Q.play(c);
          u64 ck = canon_key(Q);
          if (seen.find(ck) == seen.end()) {
            seen[ck] = {Q.pos, Q.mask};
            nextf.push_back({Q.pos, Q.mask});
          }
        }
      }
    }
    fprintf(stderr, "ply %2d: %zu positions, nodes so far %llu, %d resolved / %d unresolved\n",
            ply, frontier.size(), (unsigned long long)s.nodes, resolved, unresolved);
    if (s.aborted) break;
    frontier.swap(nextf);
  }
  std::sort(book.begin(), book.end());
  FILE *f = fopen(out, "wb");
  uint32_t n = (uint32_t)book.size();
  fwrite(&n, 4, 1, f);
  for (auto &e : book) {
    uint8_t b[8];
    for (int i = 0; i < 8; i++) b[i] = (uint8_t)(e.first >> (8 * i));
    fwrite(b, 1, 8, f);
    int8_t sc = (int8_t)e.second;
    fwrite(&sc, 1, 1, f);
  }
  fclose(f);
  fprintf(stderr, "wrote %u entries to %s\n", n, out);
  return 0;
}

}  // namespace cx

int cli_main(int argc, char **argv) {
  using namespace cx;
  if (argc >= 2 && !strcmp(argv[1], "solve")) {
    // exact score of the position, evaluated move by move at the root so that
    // one huge sub-search can never starve the whole call.
    // Usage: solve [--seconds=N] <moves...>   (default budget 30 s)
    double seconds = 30.0;
    TranspositionTable tt(25);
    Position P;
    int first = 2;
    if (argc > 2 && !strncmp(argv[2], "--seconds=", 10)) {
      seconds = atof(argv[2] + 10);
      first = 3;
    }
    for (int i = first; i < argc; i++) {
      int c = atoi(argv[i]);
      if (c < 0 || c >= W || !P.canPlay(c)) { fprintf(stderr, "illegal move %d\n", c); return 1; }
      P.play(c);
    }
    if (P.canWinNext()) { printf("%d\n", (W * H + 1 - P.nb) / 2); return 0; }
    double t0 = std::chrono::duration<double>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
    int best = -99;
    bool complete = true;
    for (int c = 0; c < W; c++) {
      if (!P.canPlay(c)) continue;
      Position Q = P;
      Q.play(c);
      double now = std::chrono::duration<double>(
          std::chrono::steady_clock::now().time_since_epoch()).count();
      double left = seconds - (now - t0);
      Solver s(tt);
      s.limit = 4000000000ULL;
      s.deadline = std::chrono::steady_clock::now().time_since_epoch().count()
                   + (long long)(left * 1e9);
      int v = -s.solve(Q);
      if (s.aborted) { complete = false; break; }
      best = std::max(best, v);
    }
    if (!complete) {
      fprintf(stderr, "unresolved within the time budget\n");
      return 3;
    }
    printf("%d\n", best);
    return 0;
  }
  if (argc >= 4 && !strcmp(argv[1], "move")) {
    // best move for the side to play: ./solver move <seconds> <moves...>
    double seconds = atof(argv[2]);
    Position P;
    for (int i = 3; i < argc; i++) {
      int c = atoi(argv[i]);
      if (c < 0 || c >= W || !P.canPlay(c)) { fprintf(stderr, "illegal move %d\n", c); return 1; }
      P.play(c);
    }
    // instant win / block
    if (P.canWinNext()) {
      u64 w = P.winning_position() & P.possible();
      for (int c = 0; c < W; c++) if (w & column_mask(c)) { printf("%d\n", c); return 0; }
    }
    u64 danger = P.opponent_winning_position() & P.possible();
    if (danger && !(danger & (danger - 1))) {
      for (int c = 0; c < W; c++) if (danger & column_mask(c)) { printf("%d\n", c); return 0; }
    }
    TranspositionTable tt(25);
    // absolute deadline for the whole call, used as a hard guard
    double t_start = std::chrono::duration<double>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
    int best_c = -1, best_v = -1000;
    int moves_left = 0;
    for (int c = 0; c < W; c++) if (P.canPlay(c)) moves_left++;
    for (int oi = 0; oi < W; oi++) {
      int c = ORDER[oi];
      if (!P.canPlay(c)) continue;
      Position Q = P;
      Q.play(c);
      double now = std::chrono::duration<double>(
          std::chrono::steady_clock::now().time_since_epoch()).count();
      double left = seconds - (now - t_start);
      if (left < 0.01) break;
      Solver s(tt);
      s.limit = 2000000000ULL;
      // fair share of what is left; unused time rolls over to later moves
      s.deadline = std::chrono::steady_clock::now().time_since_epoch().count()
                   + (long long)((left / moves_left) * 1e9);
      moves_left--;
      int v = -s.solve(Q);
      if (s.aborted) continue;  // partial bound, not a proven value
      if (best_c < 0 || v > best_v) { best_v = v; best_c = c; }
    }
    if (best_c < 0) { for (int oi = 0; oi < W; oi++) if (P.canPlay(ORDER[oi])) { best_c = ORDER[oi]; break; } }
    printf("%d\n", best_c);
    return 0;
  }

  if (argc >= 2 && !strcmp(argv[1], "analyze")) {
    // per-column exact scores: "col score" for every legal column
    // Usage: analyze [--seconds=N] <moves...>
    double seconds = 30.0;
    int first = 2;
    if (argc > 2 && !strncmp(argv[2], "--seconds=", 10)) {
      seconds = atof(argv[2] + 10);
      first = 3;
    }
    TranspositionTable tt(25);
    Position P;
    for (int i = first; i < argc; i++) {
      int c = atoi(argv[i]);
      if (c < 0 || c >= W || !P.canPlay(c)) { fprintf(stderr, "illegal move %d\n", c); return 1; }
      P.play(c);
    }
    double t0 = std::chrono::duration<double>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
    uint64_t total_nodes = 0;
    for (int c = 0; c < W; c++) {
      if (!P.canPlay(c)) { printf("%d: illegal\n", c); continue; }
      if (P.winning_position() & P.possible() & column_mask(c)) {
        printf("%d: %d\n", c, (W * H + 1 - P.nb) / 2);
        continue;
      }
      Position Q = P;
      Q.play(c);
      double now = std::chrono::duration<double>(
          std::chrono::steady_clock::now().time_since_epoch()).count();
      double left = seconds - (now - t0);
      Solver s(tt);
      s.limit = 4000000000ULL;
      s.deadline = std::chrono::steady_clock::now().time_since_epoch().count()
                   + (long long)(left * 1e9);
      int sc = -s.solve(Q);
      total_nodes += s.nodes;
      if (s.aborted) { printf("%d: timeout\n", c); fflush(stdout); continue; }
      printf("%d: %d\n", c, sc);
      fflush(stdout);
    }
    fprintf(stderr, "nodes=%llu\n", (unsigned long long)total_nodes);
    return 0;
  }
  if (argc >= 4 && !strcmp(argv[1], "book")) {
    return build_book(atoi(argv[2]), argv[3], argc > 4 ? atof(argv[4]) : 1e9);
  }
  fprintf(stderr, "usage: %s solve [--seconds=N] <moves...> | analyze [--seconds=N] <moves...> | move <seconds> <moves...> | book <plies> <out> [seconds]\n", argv[0]);
  return 1;
}

#ifndef CX_NO_MAIN
int main(int argc, char **argv) { return cli_main(argc, argv); }
#endif
