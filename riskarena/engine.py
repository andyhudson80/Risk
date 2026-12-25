"""The rules engine: a state machine with one pending decision at a time.

    g = Game(4, deal_seed="deal-1", play_seed="play-1")
    while not g.over:
        d = g.decision()          # what the player to act sees, as plain JSON-able data
        g.apply(my_pilot(d))      # raises IllegalAction, and changes nothing, if the answer is not legal
    print(g.scores)               # one share per seat, adding up to 1

There are no threads and no callbacks, so a game can be cloned at any decision (for search) and thousands can be interleaved
(for batched networks). docs/RULES.md has the rules; docs/PILOT_API.md has every message.
"""
import copy
import itertools
import random
from dataclasses import asdict, dataclass

from .board import CONTINENTS, N, N_CARDS, NEIGHBOURS, SYMBOL_OF

START_ARMIES = {2: 40, 3: 35, 4: 30}
ESCALATING = [4, 6, 8, 10, 12, 15]
FIXED = {(0, 0, 0): 4, (1, 1, 1): 6, (2, 2, 2): 8, (0, 1, 2): 10}
KINDS = ["claim", "setup", "trade", "reinforce", "attack", "defend", "advance", "fortify"]


class IllegalAction(ValueError):
    pass


@dataclass
class Rules:
    setup: str = "claim"             # "claim": players claim territories in turn (the rulebook); "dealt": dealt at random
    placement_batch: int = 1         # starting armies placed per player per go (the rulebook: one)
    cards: str = "escalating"        # "escalating": 4, 6, 8, 10, 12, 15, 20, 25, ...; "fixed": 4, 6, 8 or 10 by type of set
    fortify: str = "adjacent"        # "adjacent": to a neighbouring territory (the rulebook); "connected": anywhere through your own
    neutral: bool = False            # two players only: the rulebook's neutral third army (left out by default)
    max_rounds: int = 500            # a safety stop, not a rule: the point is then shared by territories held

    def __post_init__(self):
        ok = (self.setup in ("claim", "dealt") and self.cards in ("escalating", "fixed") and self.fortify in ("connected", "adjacent")
              and isinstance(self.neutral, bool) and _int(self.placement_batch) and 1 <= self.placement_batch <= 40 and _int(self.max_rounds) and 1 <= self.max_rounds <= 1000)
        if not ok:
            raise ValueError(f"bad rules: {asdict(self)}")


def _int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _roll_table():
    """For (attacker dice, defender dice): the attacker's losses for each of the equally likely rolls."""
    out = {}
    for a in (1, 2, 3):
        for d in (1, 2):
            rows = []
            for r in itertools.product(range(6), repeat=a + d):
                x, y = sorted(r[:a], reverse=True), sorted(r[a:], reverse=True)
                rows.append(sum(p <= q for p, q in zip(x, y)))        # the defender wins ties
            out[a, d] = rows
    return out


ROLLS = _roll_table()


def set_value(cards_rule, sets_traded, cards):
    if cards_rule == "escalating":
        return ESCALATING[sets_traded] if sets_traded < 6 else 15 + 5 * (sets_traded - 5)
    syms = sorted(SYMBOL_OF[c] for c in cards if SYMBOL_OF[c] != 3)
    fits = [v for k, v in FIXED.items() if all(syms.count(s) <= k.count(s) for s in syms)]
    return max(fits)


def is_set(cards):
    syms = [SYMBOL_OF[c] for c in cards]
    return 3 in syms or len(set(syms)) in (1, 3)


class Game:
    def __init__(self, players, rules=None, deal_seed=0, play_seed=0):
        if players not in START_ARMIES:
            raise ValueError("2 to 4 players")
        self.n = players
        self.rules = rules or Rules()
        self.neutral = 2 if players == 2 and self.rules.neutral else None      # an optional third army that only defends
        seats = self.seats = players + (self.neutral is not None)
        deal = random.Random(f"deal:{deal_seed}")
        cards = random.Random(f"cards:{play_seed}")
        self._dice = random.Random(f"dice:{play_seed}")
        self._shuffle = cards
        self.owner = [-1] * N
        self.armies = [0] * N
        self.hands = [[] for _ in range(seats)]
        self.deck = list(range(N_CARDS))
        cards.shuffle(self.deck)
        self.discard = []
        self.sets_traded = 0
        self.alive = [True] * seats
        self.eliminated = []             # seats, first out first
        self.round = 0                   # 0 while setting up
        self.seat = 0
        self.kind = None
        self.pool = [START_ARMIES[players]] * seats      # armies still to place at set-up
        self.to_place = 0
        self.conquered = False           # has the player to act taken a territory this turn?
        self.bonus_used = False          # the +2 for a matching card, once a turn
        self.mid_attack = False          # trading and placing after an elimination, not at the start of the turn
        self.battle = None               # (from, to, least that may advance)
        self.assault = None              # the attack being fought, while the defender chooses dice
        self.over = False
        self.winner = None
        self.scores = None
        self.places = None
        self.events = []
        self.seen = [0] * seats        # how much of the event list each seat had seen when it last acted
        self.n_decisions = 0
        if self.rules.setup == "dealt" or self.neutral is not None:      # with a neutral army: 14 each are dealt, and 14 neutral
            order = list(range(N))
            deal.shuffle(order)
            for i, t in enumerate(order):
                self._claim(i % seats, t)
            self.kind = "setup"
        else:
            self.kind = "claim"

    # ------------------------------------------------------------------------------------------------- copies, for search
    def clone(self):
        g = copy.copy(self)
        for k in ("owner", "armies", "deck", "discard", "alive", "eliminated", "pool", "events", "seen"):
            setattr(g, k, list(getattr(self, k)))
        g.hands = [list(h) for h in self.hands]
        g.assault = self.assault and dict(self.assault)
        for k in ("_dice", "_shuffle"):
            r = random.Random()
            r.setstate(getattr(self, k).getstate())
            setattr(g, k, r)
        return g

    def determinise(self, seat, rng):
        """A copy in which everything `seat` cannot know (others' cards, the deck, future dice) is redrawn at random."""
        g = self.clone()
        hidden = [c for s in range(self.n) if s != seat for c in g.hands[s]] + g.deck
        rng.shuffle(hidden)
        for s in range(self.n):
            if s != seat:
                k = len(g.hands[s])
                g.hands[s], hidden = hidden[:k], hidden[k:]
        g.deck = hidden
        g._dice = random.Random(rng.getrandbits(64))
        g._shuffle = random.Random(rng.getrandbits(64))
        return g

    # ------------------------------------------------------------------------------------------------- what a player sees
    def income(self, seat):
        """Armies the seat would get at the start of a turn, before cards."""
        held = self.owner.count(seat)
        return max(3, held // 3) + sum(c["bonus"] for c in CONTINENTS if all(self.owner[t] == seat for t in c["territories"]))

    def view(self, seat):
        own, arm = self.owner, self.armies
        count, total = [0] * self.seats, [0] * self.seats
        for t in range(N):
            if own[t] >= 0:
                count[own[t]] += 1
                total[own[t]] += arm[t]
        return {
            "me": seat, "active": self.assault["attacker"] if self.assault else self.seat, "round": self.round, "max_rounds": self.rules.max_rounds,
            "owner": list(own), "armies": list(arm),
            "players": [{"seat": s, "alive": self.alive[s], "territories": count[s], "armies": total[s], "cards": len(self.hands[s]),
                         "income": self.income(s) if self.alive[s] and s != self.neutral else 0, "unplaced": self.pool[s],
                         "neutral": s == self.neutral} for s in range(self.seats)],
            "neutral": self.neutral,
            "cards": sorted(self.hands[seat]),
            "discard": sorted(self.discard), "deck_size": len(self.deck),
            "sets_traded": self.sets_traded,
            "next_set_value": set_value("escalating", self.sets_traded, ()) if self.rules.cards == "escalating" else None,
            "conquered_this_turn": self.conquered, "eliminated": list(self.eliminated),
        }

    def decision(self):
        """The pending decision as JSON-able data, or None when the game is over."""
        if self.over:
            return None
        s = self.seat
        return {"n": self.n_decisions, "kind": self.kind, "seat": s, "legal": self.legal(), "state": self.view(s), "events": self.events[self.seen[s]:]}

    def legal(self):
        s, k, own, arm = self.seat, self.kind, self.owner, self.armies
        if k == "claim":
            return {"territories": [t for t in range(N) if own[t] < 0]}
        if k == "reinforce":
            return {"armies": self.to_place, "territories": [t for t in range(N) if own[t] == s]}
        if k == "setup":
            out = {"armies": self._setup_armies(), "territories": [t for t in range(N) if own[t] == s]}
            if self.neutral is not None and self.pool[self.neutral]:
                out["neutral_armies"] = 1
                out["neutral_territories"] = [t for t in range(N) if own[t] == self.neutral]
            return out
        if k == "trade":
            return {"must": self._must_trade(),
                    "sets": [{"cards": list(c), "armies": set_value(self.rules.cards, self.sets_traded, c), "bonus": self._bonus(c)}
                             for c in itertools.combinations(sorted(self.hands[s]), 3) if is_set(c)]}
        if k == "attack":
            return {"attacks": [[a, b] for a in range(N) if own[a] == s and arm[a] > 1 for b in NEIGHBOURS[a] if own[b] != s]}
        if k == "defend":
            f = self.assault
            return {"attacker": f["attacker"], "from": f["from"], "to": f["to"], "defending": own[f["to"]], "dice": [1, 2]}
        if k == "advance":
            a, b, least = self.battle
            return {"from": a, "to": b, "min": least, "max": arm[a] - 1}
        groups = self._groups(s)
        if self.rules.fortify == "connected":
            return {"mode": "connected", "groups": groups}
        return {"mode": "adjacent", "groups": groups,
                "moves": [[a, b] for g in groups for a in g if arm[a] > 1 for b in NEIGHBOURS[a] if own[b] == s]}

    def _groups(self, s):
        """The seat's connected blocks of two or more territories that hold an army free to move."""
        out, done = [], set()
        for t in range(N):
            if self.owner[t] != s or t in done:
                continue
            block, todo = [], [t]
            done.add(t)
            while todo:
                x = todo.pop()
                block.append(x)
                for y in NEIGHBOURS[x]:
                    if self.owner[y] == s and y not in done:
                        done.add(y)
                        todo.append(y)
            if len(block) > 1 and any(self.armies[x] > 1 for x in block):
                out.append(sorted(block))
        return out

    def _bonus(self, cards):
        return [] if self.bonus_used else [c for c in cards if c < N and self.owner[c] == self.seat]

    def _must_trade(self):
        return len(self.hands[self.seat]) >= 5

    def _has_set(self):
        return any(is_set(c) for c in itertools.combinations(self.hands[self.seat], 3))

    def _can_attack(self):
        s, own = self.seat, self.owner
        return any(own[a] == s and self.armies[a] > 1 and any(own[b] != s for b in NEIGHBOURS[a]) for a in range(N))

    # ------------------------------------------------------------------------------------------------- acting
    def apply(self, action):
        """Carry out the pending decision. An illegal action raises IllegalAction and leaves the game as it was."""
        if self.over:
            raise IllegalAction("the game is over")
        if not isinstance(action, dict):
            raise IllegalAction("an action is a JSON object")
        mark, seat = len(self.events), self.seat
        getattr(self, "_do_" + self.kind)(action)            # each handler checks everything before it changes anything
        self.seen[seat] = mark
        self.n_decisions += 1

    def _territory(self, action, key):
        t = action.get(key)
        if not _int(t) or not 0 <= t < N:
            raise IllegalAction(f'"{key}" must be a territory id, 0 to {N - 1}')
        return t

    def _claim(self, seat, t):
        self.owner[t] = seat
        self.armies[t] = 1
        self.pool[seat] -= 1

    def _do_claim(self, action):
        t = self._territory(action, "territory")
        if self.owner[t] >= 0:
            raise IllegalAction("that territory is taken")
        self._claim(self.seat, t)
        self.events.append({"type": "claim", "seat": self.seat, "territory": t})
        self.seat = (self.seat + 1) % self.n
        if -1 not in self.owner:
            self.kind = "setup"                             # the same order of play simply carries on

    def _place(self, action, total):
        place = action.get("place")
        if not isinstance(place, dict):
            raise IllegalAction('"place" must be an object: {"territory id": armies}')
        clean = {}
        for t, k in place.items():
            try:
                t = int(t)
            except (TypeError, ValueError):
                raise IllegalAction(f"{t!r} is not a territory id") from None
            if not 0 <= t < N or self.owner[t] != self.seat:
                raise IllegalAction(f"territory {t} is not yours")
            if not _int(k) or k < 0:
                raise IllegalAction("army counts must be whole numbers, 0 or more")
            if k:
                clean[t] = clean.get(t, 0) + k
        if sum(clean.values()) != total:
            raise IllegalAction(f"place exactly {total} armies (you placed {sum(clean.values())})")
        for t, k in clean.items():
            self.armies[t] += k
        self.events.append({"type": "place", "seat": self.seat, "place": {str(t): k for t, k in clean.items()}})

    def _setup_armies(self):
        return min(2 if self.neutral is not None else self.rules.placement_batch, self.pool[self.seat])

    def _do_setup(self, action):
        s = self.seat
        k = self._setup_armies()
        nt = None
        if self.neutral is not None and self.pool[self.neutral]:
            nt = self._territory(action, "neutral")
            if self.owner[nt] != self.neutral:
                raise IllegalAction('"neutral" must be a neutral territory')
        self._place(action, k)
        self.pool[s] -= k
        if nt is not None:
            self.armies[nt] += 1
            self.pool[self.neutral] -= 1
            self.events.append({"type": "place", "seat": self.neutral, "place": {str(nt): 1}, "by": s})
        for i in range(1, self.n + 1):
            if self.pool[(s + i) % self.n]:
                self.seat = (s + i) % self.n
                return
        self.round = 1
        self._start_turn(0)

    def _start_turn(self, seat):
        self.seat = seat
        self.conquered = self.bonus_used = self.mid_attack = False
        self.to_place = self.income(seat)
        self.events.append({"type": "turn", "seat": seat, "round": self.round, "income": self.to_place})
        self.kind = "trade" if self._has_set() else "reinforce"

    def _do_trade(self, action):
        if action.get("pass") is True:
            if self._must_trade():
                raise IllegalAction("you hold five or more cards and must trade")
            self.kind = "reinforce"
            return
        cards = action.get("set")
        hand = self.hands[self.seat]
        if not isinstance(cards, list) or len(cards) != 3 or not all(_int(c) for c in cards) or len(set(cards)) != 3 or not all(c in hand for c in cards):
            raise IllegalAction('"set" must be three different cards from your hand')
        if not is_set(cards):
            raise IllegalAction("those three cards are not a set")
        could = self._bonus(cards)
        bonus = action.get("bonus")
        if bonus is None:
            bonus = could[0] if could else None
        elif not _int(bonus) or bonus not in could:
            raise IllegalAction(f'"bonus" must be one of {could}')
        value = set_value(self.rules.cards, self.sets_traded, cards)
        for c in cards:
            hand.remove(c)
        self.discard += cards
        self.sets_traded += 1
        self.to_place += value
        if bonus is not None:
            self.armies[bonus] += 2
            self.bonus_used = True
        self.events.append({"type": "trade", "seat": self.seat, "cards": sorted(cards), "armies": value, "bonus": bonus})
        more = self._must_trade() if self.mid_attack else self._has_set()     # after an elimination, trade only down to four
        self.kind = "trade" if more else "reinforce"

    def _do_reinforce(self, action):
        self._place(action, self.to_place)
        self.to_place = 0
        self._to_attack()

    def _to_attack(self):
        if self._can_attack():
            self.kind = "attack"
        else:
            self._to_fortify()

    def _do_attack(self, action):
        if action.get("pass") is True:
            self._to_fortify()
            return
        s = self.seat
        a, b = self._territory(action, "from"), self._territory(action, "to")
        if self.owner[a] != s or self.owner[b] == s or b not in NEIGHBOURS[a]:
            raise IllegalAction("attack from your own territory to a neighbouring one that is not yours")
        if self.armies[a] < 2:
            raise IllegalAction("you need at least two armies to attack")
        rolls, stop_at = action.get("rolls"), action.get("stop_at")
        if rolls is not None and (not _int(rolls) or rolls < 1):
            raise IllegalAction('"rolls" must be a whole number, 1 or more')
        if stop_at is not None and (not _int(stop_at) or not 1 <= stop_at < self.armies[a]):
            raise IllegalAction('"stop_at" must be at least 1 and less than the armies you attack from')
        ahead = action.get("advance")
        if ahead is not None and ahead not in ("min", "max") and (not _int(ahead) or ahead < 1):
            raise IllegalAction('"advance" must be "min", "max" or a whole number, 1 or more')
        want = action.get("dice", 3)
        if not _int(want) or not 1 <= want <= 3 or ("dice" in action and want >= self.armies[a]):
            raise IllegalAction('"dice" must be 1 to 3, and fewer than the armies you attack from')
        self.assault = {"from": a, "to": b, "attacker": s, "dice": want, "rolls": rolls, "stop_at": stop_at or 1, "advance": ahead, "standing": None}
        self.events.append({"type": "attack", "seat": s, "from": a, "to": b, "against": self.owner[b]})
        self._fight()

    def _attack_dice(self):
        return min(self.assault["dice"], self.armies[self.assault["from"]] - 1)

    def _fight(self):
        """Roll on until the attack is over or the defender has a choice of dice to make."""
        f = self.assault
        a, b = f["from"], f["to"]
        while self.armies[b] and self.armies[a] > f["stop_at"] and f["rolls"] != 0:
            if self.armies[b] == 1:
                self._roll(1)
            elif f["standing"]:
                self._roll(f["standing"])
            else:
                holder = self.owner[b]                      # the other player rolls for the neutral army
                self.kind, self.seat = "defend", 1 - f["attacker"] if holder == self.neutral else holder
                return
        self.assault, self.seat = None, f["attacker"]
        if self.armies[b]:
            self._to_attack()
        else:
            self._capture(a, b, f["last"], f["advance"])

    def _roll(self, defence):
        f = self.assault
        a, b, dice = f["from"], f["to"], self._attack_dice()
        table = ROLLS[dice, defence]
        lost = table[int(self._dice.random() * len(table))]
        killed = min(dice, defence) - lost
        self.armies[a] -= lost
        self.armies[b] -= killed
        f["last"] = dice
        if f["rolls"] is not None:
            f["rolls"] -= 1
        self.events.append({"type": "roll", "seat": f["attacker"], "from": a, "to": b, "against": self.owner[b],
                            "attack_dice": dice, "defence_dice": defence, "lost": lost, "killed": killed})

    def _do_defend(self, action):
        k, standing = action.get("dice"), action.get("standing", False)
        if not _int(k) or not 1 <= k <= 2:
            raise IllegalAction('"dice" must be 1 or 2')
        if not isinstance(standing, bool):
            raise IllegalAction('"standing" must be true or false')
        if standing:
            self.assault["standing"] = k
        self._roll(k)
        self._fight()

    def _capture(self, a, b, dice, ahead):
        s, other = self.seat, self.owner[b]
        self.events.append({"type": "captured", "seat": s, "from": a, "to": b, "against": other})
        self.owner[b] = s                                   # with no armies in it until some advance
        self.conquered = True
        if other not in self.owner:
            self._eliminate(other, s)
        self.battle = (a, b, dice)
        most = self.armies[a] - 1
        if self.over:                                       # nothing left to decide, but leave a legal board behind
            self.battle, self.armies[a], self.armies[b] = None, self.armies[a] - dice, dice
        elif ahead is not None:
            self._advance(max(dice, min(most, {"min": dice, "max": most}.get(ahead, ahead))))
        elif most > dice:
            self.kind = "advance"
        else:
            self._advance(dice)

    def _do_advance(self, action):
        a, _, least = self.battle
        k = action.get("armies")
        if not _int(k) or not least <= k <= self.armies[a] - 1:
            raise IllegalAction(f'"armies" must be from {least} to {self.armies[a] - 1}')
        self._advance(k)

    def _advance(self, k):
        a, b, _ = self.battle
        self.battle = None
        self.armies[a] -= k
        self.armies[b] = k
        self.events.append({"type": "advance", "seat": self.seat, "from": a, "to": b, "armies": k})
        if len(self.hands[self.seat]) >= 6:                 # only possible after taking an eliminated player's cards
            self.mid_attack = True
            self.kind = "trade"
        else:
            self._to_attack()

    def _eliminate(self, out, by):
        self.alive[out] = False
        if out != self.neutral:
            self.eliminated.append(out)
        self.events.append({"type": "eliminated", "seat": out, "by": by, "cards": len(self.hands[out])})
        self.hands[by] += self.hands[out]
        self.hands[out] = []
        if sum(self.alive[:self.n]) == 1:
            self._finish(by)

    def _to_fortify(self):
        if self._groups(self.seat):
            self.kind = "fortify"
        else:
            self._end_turn()

    def _do_fortify(self, action):
        if action.get("pass") is not True:
            a, b = self._territory(action, "from"), self._territory(action, "to")
            joined = b in NEIGHBOURS[a] if self.rules.fortify == "adjacent" else any(a in g and b in g for g in self._groups(self.seat))
            if a == b or self.owner[a] != self.seat or self.owner[b] != self.seat or not joined:
                raise IllegalAction("move between two of your own territories that are joined")
            k = action.get("armies")
            if not _int(k) or not 1 <= k < self.armies[a]:
                raise IllegalAction('"armies" must be at least 1 and leave one behind')
            self.armies[a] -= k
            self.armies[b] += k
            self.events.append({"type": "fortify", "seat": self.seat, "from": a, "to": b, "armies": k})
        self._end_turn()

    def _end_turn(self):
        s = self.seat
        if self.conquered:
            if not self.deck:
                self.deck, self.discard = self.discard, []
                self._shuffle.shuffle(self.deck)
                self.events.append({"type": "reshuffle"})
            if self.deck:
                self.hands[s].append(self.deck.pop())
                self.events.append({"type": "card", "seat": s})
        nxt = (s + 1) % self.n
        while not self.alive[nxt]:
            nxt = (nxt + 1) % self.n
        if nxt < s:
            self.round += 1
            if self.round > self.rules.max_rounds:
                self.round = self.rules.max_rounds
                self._finish(None)
                return
        self._start_turn(nxt)

    def _finish(self, winner):
        self.over, self.winner, self.kind = True, winner, None
        held = [self.owner.count(s) for s in range(self.n)]
        self.scores = [float(s == winner) for s in range(self.n)] if winner is not None else [h / sum(held) for h in held]
        strength = [(1, held[s], sum(a for a, o in zip(self.armies, self.owner) if o == s)) if self.alive[s]
                    else (0, self.eliminated.index(s), 0) for s in range(self.n)]
        self.places = [1 + sum(x > strength[s] for x in strength) for s in range(self.n)]
        self.events.append({"type": "game_over", "winner": winner})
