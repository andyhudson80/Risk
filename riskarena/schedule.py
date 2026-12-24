"""Fair seating, and scores with honest error bars.

Games come in blocks, one game per seat. Within a block the starting territories are the same and the players shift round one
seat each game, so everybody plays every starting position once. Dice and cards are fresh in every game: if they repeated, a
pilot could remember them. The block is the unit for the error bars, because its games share a deal.
"""
import hashlib
import math
import random


def rounded_up(games, players):
    return max(1, -(-games // players)) * players


def seating(seed, block, players):
    """The block's games as lists: seat -> player number."""
    rng = random.Random(f"seats:{seed}:{block}")
    ring = list(range(players))
    rng.shuffle(ring)
    turns = [ring[k:] + ring[:k] for k in range(players)]
    rng.shuffle(turns)
    return turns


def game_seeds(seed, game, players):
    """(deal seed, play seed) for a game. Each is a one-way digest, so knowing one gives away nothing else."""
    h = lambda s: hashlib.sha256(f"{s}:{seed}".encode()).hexdigest()
    return h(f"deal:{game // players}"), h(f"play:{game}")


def table(results, players):
    """results: {game: {player: score}}. Average score per player, with a standard error from complete blocks."""
    out = []
    blocks = {}
    for g, r in results.items():
        blocks.setdefault(g // players, []).append(r)
    full = [b for b in blocks.values() if len(b) == players]
    for p in range(players):
        xs = [sum(r[p] for r in b) / players for b in full]
        se = None
        if len(xs) > 1:
            m = sum(xs) / len(xs)
            se = round(math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1) / len(xs)), 4)
        out.append({"score": round(sum(r[p] for r in results.values()) / len(results), 4) if results else None, "standard_error": se})
    return out
