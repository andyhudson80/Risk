"""Built-in players. Each is a function: decision (the same dict a remote pilot gets) -> action. They see nothing a pilot does not."""
import random
from functools import lru_cache

from .board import CONTINENT_OF, CONTINENTS, N, NEIGHBOURS
from .engine import ROLLS

_ODDS = {k: [sum(x == lost for x in v) / len(v) for lost in range(min(k) + 1)] for k, v in ROLLS.items()}


@lru_cache(maxsize=None)
def _win(att, dfn):
    if not dfn:
        return 1.0
    if att < 2:
        return 0.0
    dice = (min(3, att - 1), min(2, dfn))
    n = min(dice)
    return sum(p * _win(att - lost, dfn - (n - lost)) for lost, p in enumerate(_ODDS[dice]))


def win_chance(att, dfn):
    """Chance that `att` armies in a territory (one must stay behind) capture a territory held by `dfn`, rolling to the end.

    Both sides roll as many dice as they can."""
    top = max(att, dfn)
    if top > 60:                                     # beyond this only the ratio matters much; keeps the table small
        att, dfn = max(1, round(att * 60 / top)), max(1, round(dfn * 60 / top))
    for i in range(1, att):                          # fill from below, so the recursion stays shallow
        _win(i, dfn)
    return _win(att, dfn)


def random_bot(d, rng=random):
    a = _random(d, rng)
    if d["legal"].get("neutral_armies"):
        a["neutral"] = rng.choice(d["legal"]["neutral_territories"])
    return a


def _random(d, rng):
    """Any legal action. Attacks two times in three, so that games move."""
    k, g = d["kind"], d["legal"]
    if k == "claim":
        return {"territory": rng.choice(g["territories"])}
    if k in ("setup", "reinforce"):
        place = {}
        for _ in range(g["armies"]):
            t = str(rng.choice(g["territories"]))
            place[t] = place.get(t, 0) + 1
        return {"place": place}
    if k == "trade":
        return {"set": rng.choice(g["sets"])["cards"]}
    if k == "attack":
        if rng.random() < 1 / 3:
            return {"pass": True}
        a, b = rng.choice(g["attacks"])
        return {"from": a, "to": b}
    if k == "defend":
        return {"dice": rng.choice(g["dice"])}
    if k == "advance":
        return {"armies": rng.randint(g["min"], g["max"])}
    group = rng.choice(g["groups"])
    arm = d["state"]["armies"]
    a = rng.choice([t for t in group if arm[t] > 1])
    near = [t for t in group if t != a and (g["mode"] == "connected" or t in NEIGHBOURS[a])]
    return {"from": a, "to": rng.choice(near), "armies": rng.randint(1, arm[a] - 1)}


class Steady:
    """A sensible, fixed-rule player: builds towards one continent, attacks when the odds are good, finishes off weak players."""

    def __init__(self, nerve=0.65, rng=random):
        self.rng = rng                               # used only when claiming, so that games do not all open alike
        self.nerve = nerve                           # least chance of success it wants for an ordinary attack

    def __call__(self, d):
        a = getattr(self, "_" + d["kind"])(d["legal"], d["state"])
        if d["legal"].get("neutral_armies"):
            a["neutral"] = self._neutral(d["legal"], d["state"])
        return a

    def _neutral(self, g, st):
        """Two players: thicken the neutral territory that most stands between the other player and me."""
        me, own, arm = st["me"], st["owner"], st["armies"]
        def wall(t):
            mine = sum(own[x] == me for x in NEIGHBOURS[t])
            theirs = sum(arm[x] for x in NEIGHBOURS[t] if own[x] not in (me, st["neutral"]))
            return (mine > 0) * theirs - arm[t], -t
        return max(g["neutral_territories"], key=wall)

    # how much it wants a territory it does not hold
    def _want(self, st):
        me, own, arm = st["me"], st["owner"], st["armies"]
        want = [0.0] * N
        for c in CONTINENTS:
            ts = c["territories"]
            mine = sum(own[t] == me for t in ts)
            enemy = sum(arm[t] for t in ts if own[t] != me)
            holders = {own[t] for t in ts}
            pull = c["bonus"] * (mine + 0.5) / len(ts) / (3 + enemy) * 10
            if mine == len(ts) - 1:
                pull += c["bonus"]                   # one short of the whole continent
            if len(holders) == 1 and me not in holders:
                pull += c["bonus"]                   # breaks somebody's bonus
            for t in ts:
                want[t] = pull
        for p in st["players"]:
            if p["seat"] != me and p["alive"] and p["territories"] and not p["neutral"]:
                near = (p["cards"] + 1) * 6 / (p["territories"] * p["armies"])      # nearly out, and worth something
                for t in range(N):
                    if own[t] == p["seat"]:
                        want[t] += near
        return want

    def _claim(self, g, st):
        me, own = st["me"], st["owner"]
        def score(t):
            ts = CONTINENTS[CONTINENT_OF[t]]["territories"]
            return (sum(own[x] == me for x in ts) + sum(own[x] < 0 for x in ts) / 2) / len(ts) + 0.1 * sum(own[x] == me for x in NEIGHBOURS[t]), -t
        return {"territory": max(g["territories"], key=lambda t: (score(t)[0] + 0.3 * self.rng.random(), -t))}

    def _setup(self, g, st):
        return self._reinforce(g, st)

    def _reinforce(self, g, st):
        me, own, arm, left = st["me"], st["owner"], st["armies"], g["armies"]
        want, best = self._want(st), None
        for t in g["territories"]:
            for x in NEIGHBOURS[t]:
                if own[x] != me and own[x] >= 0:
                    s = want[x] * (0.2 + win_chance(arm[t] + left, arm[x]))
                    if best is None or s > best[0]:
                        best = (s, t)
        place = {}
        for c in CONTINENTS:                         # first shore up the borders of continents already held
            if all(own[t] == me for t in c["territories"]):
                for t in c["territories"]:
                    threat = max((arm[x] for x in NEIGHBOURS[t] if own[x] != me), default=0)
                    k = min(left // 2, max(0, threat - arm[t]))
                    if k:
                        place[str(t)] = place.get(str(t), 0) + k
                        left -= k
        t = str(best[1] if best else g["territories"][0])
        if left:
            place[t] = place.get(t, 0) + left
        return {"place": place}

    def _trade(self, g, st):
        s = max(g["sets"], key=lambda s: (s["armies"], -sum(c >= N for c in s["cards"]), len(s["bonus"])))
        return {"set": s["cards"]}

    def _attack(self, g, st):
        arm, want, best = st["armies"], self._want(st), None
        need = self.nerve if st["conquered_this_turn"] else self.nerve - 0.1      # the first capture of a turn earns a card
        for a, b in g["attacks"]:
            p = win_chance(arm[a], arm[b])
            if p >= need and (best is None or p * want[b] > best[0]):
                best = (p * want[b], a, b)
        if best is None:
            return {"pass": True}
        return {"from": best[1], "to": best[2], "stop_at": min(2, arm[best[1]] - 1)}

    def _defend(self, g, st):
        return {"dice": 2, "standing": True}         # always the better choice for holding on: see docs/DESIGN.md

    def _advance(self, g, st):
        me, own = st["me"], st["owner"]
        a, b = g["from"], g["to"]
        enemy_a = [st["armies"][x] for x in NEIGHBOURS[a] if own[x] != me]
        enemy_b = [x for x in NEIGHBOURS[b] if own[x] != me]
        if not enemy_b:
            return {"armies": g["min"]}
        keep = 1 if not enemy_a else min(1 + max(enemy_a) // 2, 1 + (g["max"] - g["min"]) // 3)
        return {"armies": max(g["min"], g["max"] + 1 - keep)}

    def _fortify(self, g, st):
        me, own, arm = st["me"], st["owner"], st["armies"]
        threat = [sum(arm[x] for x in NEIGHBOURS[t] if own[x] != me) if own[t] == me else 0 for t in range(N)]
        far = {t: 0 for t in range(N) if threat[t]}          # steps from each of my territories to my nearest border
        todo = list(far)
        for t in todo:
            for x in NEIGHBOURS[t]:
                if own[x] == me and x not in far:
                    far[x] = far[t] + 1
                    todo.append(x)
        best = None
        for group in g["groups"]:
            for a in group:
                if arm[a] > 1 and not threat[a]:     # only moves armies that are doing nothing, towards the border
                    ends = [b for b in group if threat[b]] if g["mode"] == "connected" else [b for b in NEIGHBOURS[a] if own[b] == me and far[b] < far[a]]
                    for b in ends:
                        s = (arm[a], -far[b], threat[b] - arm[b])
                        if best is None or s > best[0]:
                            best = (s, a, b)
        return {"from": best[1], "to": best[2], "armies": arm[best[1]] - 1} if best else {"pass": True}


BOTS = {"steady": Steady(), "bold": Steady(0.5), "cautious": Steady(0.85), "random": random_bot}
