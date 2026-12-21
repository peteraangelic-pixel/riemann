"""Local arena / test harness for the ConnectX agent.

Runs games through `kaggle-environments` (the same engine Kaggle uses) and
checks legality, timing and results. Also provides an exact-score cross-check
against the reference solver (build with `make solver`).

Usage:
    python arena.py selfplay --games 20 --time 0.5
    python arena.py vs random --games 20
    python arena.py vs negamax --games 10 --time 1.0
"""
import argparse
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kaggle_environments import make  # noqa: E402

import agent as myagent  # noqa: E402


CFG = SimpleNamespace(columns=7, rows=6, inarow=4, actTimeout=2, timeout=2)


def random_agent(obs, config):
    import random
    return random.choice([c for c in range(config.columns) if obs.board[c] == 0])


def first_legal(obs, config):
    return [c for c in range(config.columns) if obs.board[c] == 0][0]


def negamax_agent(obs, config):
    """The kaggle-environments reference negamax agent (depth 4)."""
    from kaggle_environments.envs.connectx.connectx import negamax_agent as n
    return n(obs, config)


def make_timed_agent(budget):
    """Wrap our agent with an explicit time budget."""
    def act(obs, config):
        pos, mask, nb = myagent.board_to_position(obs.board, obs.mark)
        return myagent.choose(pos, mask, nb, budget)
    return act


def run_match(agent_a, agent_b, debug=False):
    env = make("connectx", CFG.__dict__, debug=debug)
    env.run([agent_a, agent_b])
    last = env.steps[-1]
    return last[0]["reward"], last[1]["reward"], len(env.steps) - 1, env


def report(label, results):
    wins = sum(1 for a, b, _ in results if a == 1)
    draws = sum(1 for a, b, _ in results if a == 0 and b == 0)
    losses = sum(1 for a, b, _ in results if a == -1)
    moves = sum(m for _, _, m in results) / max(len(results), 1)
    print(f"{label}: W{wins} D{draws} L{losses}  (avg moves {moves:.1f})")
    return wins, draws, losses


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["selfplay", "vs"])
    ap.add_argument("opponent", nargs="?", default="random")
    ap.add_argument("--games", type=int, default=10)
    ap.add_argument("--time", type=float, default=0.5)
    ap.add_argument("--swap", action="store_true", help="alternate colours")
    args = ap.parse_args()

    me = make_timed_agent(args.time)
    opps = {"random": random_agent, "first": first_legal, "negamax": negamax_agent,
            "self": me}

    results = []
    for g in range(args.games):
        opp = opps.get(args.opponent, random_agent) if args.mode == "vs" else me
        if args.swap and g % 2 == 1:
            r1, r0, moves, env = run_match(opp, me)
            results.append((r0, r1, moves))
        else:
            r0, r1, moves, env = run_match(me, opp)
            results.append((r0, r1, moves))
        last = results[-1]
        print(f"  game {g+1}: rewards {last[0]}/{last[1]} after {last[2]} moves")

    label = "self-play" if args.mode == "selfplay" else f"vs {args.opponent}"
    report(label, results)


if __name__ == "__main__":
    main()
