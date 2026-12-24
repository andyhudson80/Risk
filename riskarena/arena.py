"""Play pilots against each other on this machine, with no server, and check game records.

    python -m riskarena.arena steady bold cautious random --games 200
    python -m riskarena.arena examples/my_pilot.py steady steady --games 60
    python -m riskarena.arena --verify record.jsonl

A pilot is a built-in name or a Python file that defines decide(decision) -> action.
"""
import argparse
import importlib.util
import json
import secrets
import time

from .bots import BOTS
from .engine import Game, IllegalAction, Rules
from .schedule import game_seeds, rounded_up, seating, table


def load_pilot(name):
    if name in BOTS:
        return BOTS[name]
    spec = importlib.util.spec_from_file_location("pilot_" + str(abs(hash(name))), name)
    if spec is None:
        raise SystemExit(f"no built-in pilot or Python file called {name!r} (built in: {', '.join(BOTS)})")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.decide


def play(pilots, rules=None, deal_seed=0, play_seed=0):
    """One game; pilots in seat order. An illegal action raises, so that you find out about it."""
    g = Game(len(pilots), rules, deal_seed, play_seed)
    while not g.over:
        g.apply(pilots[g.seat](g.decision()))
    return g


def replay(record):
    """Play a server game record again from its seeds and actions, and return the finished game."""
    g = Game(record["players"], Rules(**record["rules"]), record["deal_seed"], record["play_seed"])
    for a in record["actions"]:
        g.apply(a)
    return g


def verify(path):
    """Check every game in a match file against the seed that was promised before the match began."""
    import hashlib
    with open(path) as f:
        head, *games = [json.loads(line) for line in f]
    n = len(head["players"])
    if hashlib.sha256(head["seed"].encode()).hexdigest() != head["seed_hash"]:
        raise SystemExit("the seed does not match the promised hash")
    for r in games:
        if [r["deal_seed"], r["play_seed"]] != list(game_seeds(head["seed"], r["game"], n)):
            raise SystemExit(f"game {r['game']}: seeds were not made from the match seed")
        if r["seating"] != seating(head["seed"], r["game"] // n, n)[r["game"] % n]:
            raise SystemExit(f"game {r['game']}: seating does not follow from the match seed")
        try:
            g = replay(r)
        except IllegalAction as e:
            raise SystemExit(f"game {r['game']}: illegal action in the record: {e}")
        if not g.over or g.scores != r["scores"]:
            raise SystemExit(f"game {r['game']}: the replay ends differently")
    return head, games


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pilots", nargs="*")
    ap.add_argument("--games", type=int, default=120)
    ap.add_argument("--seed", default=None)
    ap.add_argument("--rules", type=json.loads, default={}, help='for example \'{"cards": "fixed"}\'')
    ap.add_argument("--verify", metavar="FILE")
    args = ap.parse_args()
    if args.verify:
        head, games = verify(args.verify)
        print(f"{len(games)} games check out: same seeds, seating, moves and scores. Players: {', '.join(head['players'])}")
        return
    n = len(args.pilots)
    if not 2 <= n <= 4:
        ap.error("give 2 to 4 pilots")
    pilots, seed, results, capped, rounds, moves = [load_pilot(p) for p in args.pilots], args.seed or secrets.token_hex(8), {}, 0, 0, 0
    start = time.time()
    for i in range(rounded_up(args.games, n)):
        seats = seating(seed, i // n, n)[i % n]
        g = play([pilots[p] for p in seats], Rules(**args.rules), *game_seeds(seed, i, n))
        results[i] = {p: g.scores[s] for s, p in enumerate(seats)}
        capped += g.winner is None
        rounds += g.round
        moves += g.n_decisions
    took, k = time.time() - start, len(results)
    print(f"{k} games, seed {seed}. A fair share is {1 / n:.3f}.")
    for name, r in zip(args.pilots, table(results, n)):
        print(f"  {name:<24} {r['score']:.3f}" + (f" +/- {r['standard_error']:.3f}" if r["standard_error"] is not None else ""))
    print(f"{rounds / k:.1f} rounds and {moves / k:.0f} decisions a game; {capped / k:.1%} stopped by the round limit; {k / took:.1f} games a second")


if __name__ == "__main__":
    main()
