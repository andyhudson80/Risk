import json
import random
from collections import Counter

import pytest

from riskarena import CONTINENTS, EDGES, NEIGHBOURS, TERRITORIES, Game, IllegalAction, Rules
from riskarena.board import N_CARDS, SYMBOL_OF
from riskarena.bots import BOTS, Steady, random_bot, win_chance
from riskarena.engine import ROLLS, is_set, set_value
from riskarena.schedule import seating, table

ID = {t: i for i, t in enumerate(TERRITORIES)}


def test_map():
    assert len(TERRITORIES) == len(set(TERRITORIES)) == 42
    assert len(EDGES) == 166                                 # the classic board's 83 borders, both ways
    assert [(len(c["territories"]), c["bonus"]) for c in CONTINENTS] == [(9, 5), (4, 2), (7, 5), (6, 3), (12, 7), (4, 2)]
    seen, todo = {0}, [0]
    while todo:
        for y in NEIGHBOURS[todo.pop()]:
            if y not in seen:
                seen.add(y)
                todo.append(y)
    assert len(seen) == 42
    assert Counter(SYMBOL_OF) == {0: 14, 1: 14, 2: 14, 3: 2}


def test_dice_match_the_known_odds():
    # Attacker's losses, out of 6^dice rolls: the published figures.
    assert Counter(ROLLS[3, 2]) == {0: 2890, 1: 2611, 2: 2275}
    assert Counter(ROLLS[2, 2]) == {0: 295, 1: 420, 2: 581}
    assert Counter(ROLLS[1, 2]) == {0: 55, 1: 161}
    assert Counter(ROLLS[3, 1]) == {0: 855, 1: 441}
    assert Counter(ROLLS[2, 1]) == {0: 125, 1: 91}
    assert Counter(ROLLS[1, 1]) == {0: 15, 1: 21}


def test_engine_battles_match_win_chance():
    wins = 0
    for i in range(4000):
        g = position({0: (0, 8), 1: (1, 5)}, play_seed=i)
        g.apply({"from": 0, "to": 1})
        if i % 2:
            g.apply({"dice": 2, "standing": True})
        while g.kind == "defend":
            g.apply({"dice": 2})
        wins += g.owner[1] == 0
    assert abs(wins / 4000 - win_chance(8, 5)) < 0.03


def test_set_values():
    assert [set_value("escalating", k, ()) for k in range(8)] == [4, 6, 8, 10, 12, 15, 20, 25]
    assert set_value("fixed", 9, [0, 3, 6]) == 4 and set_value("fixed", 0, [2, 5, 8]) == 8
    assert set_value("fixed", 0, [0, 1, 2]) == 10 and set_value("fixed", 0, [0, 3, 42]) == 4 and set_value("fixed", 0, [0, 1, 42]) == 10
    assert is_set([0, 1, 2]) and is_set([0, 3, 42]) and not is_set([0, 3, 1])


def position(special, players=3, rules=None, play_seed=0, rest=2, kind="attack"):
    """Seat 0 to act; territories not named belong to seat `rest` with one army."""
    g = Game(players, rules, 0, play_seed)
    g.owner, g.armies = [rest] * 42, [1] * 42
    for t, (o, a) in special.items():
        g.owner[t], g.armies[t] = o, a
    g.pool, g.round, g.seat, g.kind = [0] * g.seats, 1, 0, kind
    return g


def check(g):
    cards = sorted(sum(g.hands, []) + g.deck + g.discard)
    assert cards == list(range(N_CARDS))
    assert all(0 <= o < g.seats and g.alive[o] for o in g.owner) or g.kind == "claim"
    for t, a in enumerate(g.armies):
        assert a >= 1 or g.owner[t] == -1 or (g.kind == "advance" and t == g.battle[1])
    for s in range(g.seats):
        assert g.alive[s] == (s in g.owner) or g.kind == "claim"


@pytest.mark.parametrize("players", [2, 3, 4])
@pytest.mark.parametrize("rules", [{}, {"setup": "dealt", "cards": "fixed", "fortify": "connected", "placement_batch": 5, "neutral": True}])
def test_random_and_house_games_keep_the_invariants(players, rules):
    kinds = set()
    for seed in range(6):
        rng = random.Random(seed)
        g = Game(players, Rules(max_rounds=25, **rules), seed, seed)
        pilots = [(lambda d: random_bot(d, rng)) if (s + seed) % 2 else BOTS["bold"] for s in range(players)]
        while not g.over:
            check(g)
            d = json.loads(json.dumps(g.decision()))         # must survive the wire
            kinds.add(d["kind"])
            assert any(d["legal"][k] for k in ("territories", "sets", "attacks", "dice", "max", "groups") if k in d["legal"])
            g.apply(pilots[d["seat"]](d))
        check(g)
        assert abs(sum(g.scores) - 1) < 1e-9 and sorted(g.places)[0] == 1
    assert {"setup", "reinforce", "attack", "defend", "advance", "fortify", "trade"} <= kinds and ("claim" in kinds) == (not rules)


BAD = [None, [], {}, {"pass": 1}, {"pass": "yes"}, {"territory": -1}, {"territory": True}, {"territory": 99}, {"place": {}}, {"place": {"0": 1000}},
       {"place": {"x": 1}}, {"place": {"0": -1}}, {"place": {"0": 1.5}}, {"place": [1]}, {"set": [0, 0, 0]}, {"set": [[1], 2, 3]}, {"set": "abc"},
       {"from": 0, "to": 0}, {"from": 0, "to": 41}, {"from": "0", "to": 1}, {"armies": 0}, {"armies": 10**9}, {"armies": True}, {"place": {"0": 1}, "neutral": 0}, {"place": {"0": 2}, "neutral": "x"}, {"dice": 0}, {"dice": 3}, {"dice": "2"}, {"dice": 1, "standing": 1}, {"from": 0, "to": 1, "dice": 4},
       {"from": 0, "to": 1, "rolls": 0}, {"from": 0, "to": 1, "stop_at": 0}, {"from": 0, "to": 1, "advance": 0}, {"from": 0, "to": 1, "advance": [1]}, {"from": 0, "to": 1, "armies": -3}]


def test_armies_come_only_from_placing_and_go_only_in_battle():
    placed = {"claim": lambda e: 1, "place": lambda e: sum(e["place"].values()), "trade": lambda e: 2 * (e["bonus"] is not None),
              "roll": lambda e: -e["lost"] - e["killed"]}
    for seed in range(12):
        rng = random.Random(seed)
        g = Game(4, Rules(max_rounds=20), seed, seed)
        want, done = 0, 0
        while not g.over:
            a = random_bot(g.decision(), rng)
            if g.kind == "attack" and "from" in a:
                a["advance"] = rng.choice(["min", "max", 2, 999, None])
            g.apply(a)
            want += sum(placed.get(e["type"], lambda e: 0)(e) for e in g.events[done:])
            done = len(g.events)
            assert sum(g.armies) == want


def test_advance_can_be_given_with_the_attack():
    def fight(seed, **more):
        g = position({0: (0, 20), 1: (1, 1), 41: (1, 1)}, play_seed=seed)
        g.apply({"from": 0, "to": 1, "rolls": 1, **more})
        return g
    seed = next(i for i in range(99) if fight(i).owner[1] == 0)       # a seed whose first roll captures
    for ahead, moved in (("min", 3), ("max", 19), (7, 7), (1, 3), (500, 19)):
        g = fight(seed, advance=ahead)
        assert (g.armies[0], g.armies[1]) == (20 - moved, moved), ahead
        assert g.kind == "attack" and g.owner[1] == 0


def snapshot(g):
    return repr({k: v for k, v in g.__dict__.items() if k not in ("_dice", "_shuffle")}), g._dice.getstate()


def test_illegal_actions_change_nothing():
    refused = 0
    for seed in range(2):
        rng = random.Random(seed)
        g = Game(3, Rules(max_rounds=4), seed, seed)
        while not g.over:
            for bad in BAD:
                before, trial = snapshot(g), g.clone()
                try:
                    trial.apply(bad)
                except IllegalAction:
                    refused += 1
                    assert snapshot(trial) == before
                assert snapshot(g) == before                 # and a clone never touches the original
            g.apply(random_bot(g.decision(), rng))
    assert refused > 3000


def test_everything_offered_is_accepted():
    rng = random.Random(5)
    g = Game(3, Rules(max_rounds=15), 5, 5)
    while not g.over:
        d = g.decision()
        legal = d["legal"]
        tries = []
        if d["kind"] == "attack":
            tries = [{"from": a, "to": b} for a, b in legal["attacks"]] + [{"pass": True}]
        elif d["kind"] == "trade":
            tries = [{"set": s["cards"], "bonus": b} for s in legal["sets"] for b in s["bonus"] or [None]] + ([] if legal["must"] else [{"pass": True}])
        elif d["kind"] == "defend":
            tries = [{"dice": k, "standing": w} for k in legal["dice"] for w in (True, False)]
        elif d["kind"] == "advance":
            tries = [{"armies": legal["min"]}, {"armies": legal["max"]}]
        elif d["kind"] == "fortify":
            tries = [{"from": a, "to": b, "armies": 1} for a, b in legal["moves"]]
            far = [(a, b) for grp in legal["groups"] for a in grp if g.armies[a] > 1 for b in grp if a != b and [a, b] not in legal["moves"]]
            for a, b in far[:3]:                             # joined, but not neighbours: not allowed by the rulebook
                with pytest.raises(IllegalAction):
                    g.clone().apply({"from": a, "to": b, "armies": 1})
        for a in tries:
            g.clone().apply(a)
        g.apply(random_bot(d, rng))


def test_elimination_takes_cards_and_forces_trades_down_to_four():
    g = position({0: (0, 60), 1: (1, 1)})
    g.hands = [[0, 3, 6, 9], [1, 4, 7], []]
    g.deck = [c for c in range(N_CARDS) if c not in g.hands[0] + g.hands[1]]
    g.apply({"from": 0, "to": 1})
    assert g.eliminated == [1] and not g.over and len(g.hands[0]) == 7 and g.kind == "advance"
    g.apply({"armies": 10})
    assert g.kind == "trade" and g.legal()["must"]
    with pytest.raises(IllegalAction):
        g.apply({"pass": True})
    g.apply({"set": [0, 3, 6]})
    assert g.kind == "reinforce" and len(g.hands[0]) == 4 and g.to_place == 4
    t = g.legal()["territories"][0]
    g.apply({"place": {str(t): 4}})
    assert g.kind == "attack" and g.seat == 0


def test_last_player_standing_wins_at_once():
    g = position({t: (0, 5) for t in range(41)} | {41: (1, 1)}, rest=1, players=2)
    g.armies[40] = 200
    g.apply({"from": 40, "to": 41})
    assert g.over and g.winner == 0 and g.scores == [1.0, 0.0] and g.places == [1, 2] and g.decision() is None
    fallen = sum(e["lost"] + e["killed"] for e in g.events if e["type"] == "roll")
    assert sum(g.armies) == 41 * 5 - 5 + 200 + 1 - fallen and min(g.armies) >= 1


def test_card_only_after_a_conquest():
    for take in (False, True):
        g = position({0: (0, 100), 1: (1, 1), 41: (1, 1)})
        if take:
            g.apply({"from": 0, "to": 1})
            g.apply({"armies": 5})
        g.apply({"pass": True})
        if g.kind == "fortify" and g.seat == 0:
            g.apply({"pass": True})
        assert len(g.hands[0]) == int(take) and g.seat == 1


def test_attack_options():
    g = position({0: (0, 50), 1: (1, 60)})
    g.apply({"from": 0, "to": 1, "rolls": 1})
    g.apply({"dice": 2, "standing": True})
    assert g.kind == "attack" and g.seat == 0
    assert g.armies[0] + g.armies[1] == 108
    g.apply({"from": 0, "to": 1, "stop_at": 30})
    assert g.kind == "defend"                                # a standing choice lasts for one attack only
    g.apply({"dice": 2, "standing": True})
    assert g.owner[1] == 0 or g.armies[0] in (29, 30)


def test_the_defender_chooses_dice():
    g = position({0: (0, 50), 1: (1, 20)})
    g.apply({"from": 0, "to": 1})
    d = g.decision()
    assert d["kind"] == "defend" and d["seat"] == d["state"]["me"] == 1 and d["state"]["active"] == 0
    assert d["legal"] == {"attacker": 0, "from": 0, "to": 1, "defending": 1, "dice": [1, 2]}
    assert d["state"]["cards"] == sorted(g.hands[1])         # the defender's view, not the attacker's
    for k, fall in ((1, 1), (2, 2), (1, 1)):                 # asked again for every roll
        before = g.armies[0] + g.armies[1]
        g.apply({"dice": k})
        assert g.kind == "defend" and before - g.armies[0] - g.armies[1] == fall and g.events[-1]["defence_dice"] == k
    left = g.clone()
    g.apply({"dice": 1, "standing": True})
    assert left.kind == "defend" and left.assault["standing"] is None
    rolls = [e for e in g.events if e["type"] == "roll"][4:]
    assert rolls and all(e["defence_dice"] == 1 for e in rolls) and g.seat == 0 and g.assault is None


def test_no_question_when_the_defender_has_one_army():
    g = position({0: (0, 50), 1: (1, 1), 41: (1, 1)})
    g.apply({"from": 0, "to": 1})
    assert g.kind == "advance" and g.seat == 0


def test_attacker_may_roll_fewer_dice_and_so_move_fewer_in():
    for k in (1, 2, 3):
        g = position({0: (0, 100), 1: (1, 1), 41: (1, 1)})
        g.apply({"from": 0, "to": 1, "dice": k})
        assert g.legal()["min"] == k and {e["attack_dice"] for e in g.events if e["type"] == "roll"} == {k}
    g = position({0: (0, 3), 1: (1, 9)})
    with pytest.raises(IllegalAction):
        g.apply({"from": 0, "to": 1, "dice": 3})


def test_set_up_by_the_rulebook():
    g = Game(4, None, 1, 1)
    turns = []
    while g.kind == "claim":
        turns.append(g.seat)
        g.apply({"territory": g.legal()["territories"][-1]})
    assert turns == [0, 1, 2, 3] * 10 + [0, 1] and g.kind == "setup" and g.seat == 2      # the turn order simply carries on
    while g.kind == "setup":
        assert g.legal()["armies"] == 1
        g.apply(BOTS["steady"](g.decision()))
    assert [sum(a for a, o in zip(g.armies, g.owner) if o == s) for s in range(4)] == [30] * 4
    assert g.round == 1 and g.seat == 0 and g.pool == [0] * 4


def test_two_players_and_a_neutral_army():
    g = Game(2, Rules(neutral=True), 3, 3)
    assert g.kind == "setup" and [g.owner.count(s) for s in range(3)] == [14, 14, 14] and g.neutral == 2
    d = g.decision()
    assert d["legal"]["armies"] == 2 and d["legal"]["neutral_armies"] == 1 and len(d["legal"]["neutral_territories"]) == 14
    assert [p["neutral"] for p in d["state"]["players"]] == [False, False, True] and d["state"]["neutral"] == 2
    mine, nt = d["legal"]["territories"][0], d["legal"]["neutral_territories"][0]
    for bad in ({"place": {str(mine): 2}}, {"place": {str(mine): 2}, "neutral": mine}, {"place": {str(mine): 1}, "neutral": nt}):
        with pytest.raises(IllegalAction):
            g.clone().apply(bad)
    turns = 0
    while g.kind == "setup":
        g.apply(BOTS["steady"](g.decision()))
        turns += 1
    assert turns == 26 and [sum(a for a, o in zip(g.armies, g.owner) if o == s) for s in range(3)] == [40, 40, 40]
    asked = set()
    while not g.over:
        d = g.decision()
        assert d["seat"] in (0, 1)                           # the neutral army never decides anything
        if d["kind"] == "defend" and d["legal"]["defending"] == 2:
            assert d["seat"] == 1 - d["legal"]["attacker"]   # the other player rolls for it
            asked.add(d["seat"])
        g.apply(BOTS["bold"](d))
    assert asked and g.winner in (0, 1) and len(g.scores) == 2 and sum(g.scores) == 1
    assert g.income(0) >= 3 and not any(g.hands[2]) and not any(e["seat"] == 2 for e in g.events if e["type"] in ("turn", "attack", "card"))


def test_two_players_have_no_neutral_army_unless_asked_for():
    g = Game(2, None, 3, 3)
    assert g.neutral is None and g.seats == 2 and g.kind == "claim" and len(g.view(0)["players"]) == 2
    while not g.over:
        d = g.decision()
        assert "neutral_armies" not in d["legal"]
        g.apply(BOTS["steady"](d))
    assert sorted(set(g.owner)) == [g.winner]


def test_fortify_is_to_a_neighbour_only():
    g = position({0: (0, 9), 1: (0, 1), 2: (0, 1), 41: (1, 5)}, kind="fortify")
    assert g.legal() == {"mode": "adjacent", "groups": [[0, 1, 2]], "moves": [[0, 1]]}      # Alaska borders the Northwest Territory, not Greenland
    with pytest.raises(IllegalAction):
        g.clone().apply({"from": 0, "to": 2, "armies": 3})
    g.apply({"from": 0, "to": 1, "armies": 8})
    assert g.armies[:3] == [1, 9, 1] and g.seat == 1
    g = position({0: (0, 9), 1: (0, 1), 2: (0, 1), 41: (1, 5)}, kind="fortify", rules=Rules(fortify="connected"))
    g.apply({"from": 0, "to": 2, "armies": 3})
    assert g.armies[:3] == [6, 1, 4]


def test_winning_does_not_need_the_neutral_army_beaten():
    g = position({0: (0, 60), 1: (1, 1), 5: (2, 9)}, players=2, rules=Rules(neutral=True), rest=0)
    g.apply({"from": 0, "to": 1})
    assert g.over and g.winner == 0 and g.owner[5] == 2 and g.scores == [1.0, 0.0]


def test_the_defender_is_not_told_the_attackers_dice():
    seen = []
    for dice in (1, 2, 3):
        g = position({0: (0, 50), 1: (1, 20)})
        g.apply({"from": 0, "to": 1, "dice": dice})
        seen.append(json.dumps(g.decision()))
    assert seen[0] == seen[1] == seen[2]


def test_income():
    g = position({t: (0, 1) for t in CONTINENTS[5]["territories"]})
    assert g.income(0) == 3 + 2
    assert g.income(2) == 38 // 3 + 5 + 2 + 5 + 3 + 7


def test_round_limit_shares_the_point_by_territory():
    g = Game(3, Rules(max_rounds=2), 1, 1)
    while not g.over:
        k = g.kind
        first = g.legal().get("territories", [0])[0]
        g.apply({"territory": first} if k == "claim" else {"place": {str(first): g.legal()["armies"]}} if k in ("setup", "reinforce") else {"pass": True})
    assert g.winner is None and g.scores == [1 / 3] * 3


def test_hidden_information():
    rng = random.Random(0)
    g = Game(4, None, 3, 3)
    while g.round < 8:
        g.apply(BOTS["cautious"](g.decision()))
    s = g.seat
    h = g.determinise(s, rng)
    assert h.view(s) == g.view(s) and h.hands[s] == g.hands[s]
    assert [len(x) for x in h.hands] == [len(x) for x in g.hands] and h.deck != g.deck
    # Swapping what others hold must not change a single character of what this seat is sent.
    h.seen, h.events = g.seen, g.events
    assert json.dumps(h.decision()) == json.dumps(g.decision())


def test_same_seeds_same_game():
    def run():
        g, pilot = Game(4, None, "a", "b"), Steady(rng=random.Random(7))
        while not g.over:
            g.apply(pilot(g.decision()))
        return g.events
    assert run() == run()


def test_seating_is_balanced():
    for n in range(2, 5):
        for b in range(20):
            games = seating("s", b, n)
            assert all(sorted(col) == list(range(n)) for col in zip(*games)) and all(sorted(g) == list(range(n)) for g in games)
    assert table({0: {0: 1.0, 1: 0.0}, 1: {0: 1.0, 1: 0.0}}, 2)[0] == {"score": 1.0, "standard_error": None}
