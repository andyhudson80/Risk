# Pilot API (protocol 1)

Everything needed to connect a pilot, in any language. Your program calls the server; the server never calls you, so this works from behind a home router.

**In one paragraph.** The server owns the game. When it is your move it sends a **decision**: the position as you see it, plus what is legal. You reply with an **action**. Several hundred games run side by side, so you usually have many decisions waiting, each from a different game. You are only asked when there is a real choice. That is on your own turn, **and on other players' turns when they attack you**.

## Calls

Plain HTTP with JSON. Bodies may be gzip-compressed both ways. **Keep the connection open** between calls; it is much faster. Send a `User-Agent`.

| Call | Body | Reply |
|---|---|---|
| `POST /challenge` | `{"name", "key", "opponents", "games", "rules"}` | `{"token", "match", "player", "status"}` |
| `POST /poll` | `{"token", "answers", "wait", "resend"}` | `{"decisions", "results", "rejected", "status"}` |
| `GET /map` | | territories, neighbours, continents, edges, cards |
| `GET /matches` | | every match and its scores |
| `GET /matches/<match>` | | one match |
| `GET /matches/<match>/record` | | every game of it, when it is over |

Errors are HTTP 4xx (or 503 if the server is full) with `{"error": "what was wrong"}`.

**Starting a match.** `opponents` is 1, 2 or 3 copies of the house player (3 if left out), and play starts at once. `games` (120) is rounded up to a multiple of the number of players, so that everybody sits in every seat equally often. Optional: `rules`, listed in [RULES.md](RULES.md); `parallel` (256), the games in flight; `timeout` (60), in seconds. `status.house_plays` names the house player, which stays the same for the whole match.

**The loop.**

1. `challenge` once and keep the `token`.
2. `poll` over and over. Each call hands in answers and returns new decisions. If nothing is ready the server holds the call for up to `wait` seconds (25 at most).
3. Stop when `status.state` is `finished` or `abandoned`.

```
curl -X POST ADDRESS/challenge -d '{"name":"Sam","key":"KEY","opponents":2,"games":3}'
curl -X POST ADDRESS/poll      -d '{"token":"TOKEN","wait":5}'
curl -X POST ADDRESS/poll      -d '{"token":"TOKEN","answers":{"1":{"territory":17}},"wait":5}'
```

Each decision is sent once. If you lose a reply, poll with `"resend": true` to get everything unanswered again. Repeating an answer does no harm.

## A decision

```json
{"id": "1615", "game": 23, "n": 506, "kind": "attack", "seat": 3,
 "legal": {"attacks": [[6, 8], [7, 8], [9, 8]]},
 "state": {...},
 "events": [{"type": "advance", "seat": 3, "from": 6, "to": 7, "armies": 6}]}
```

Answer with `{"answers": {"1615": <action>}}`. `n` counts the decisions made in that game so far.

| `kind` | When | `legal` | Action |
|---|---|---|---|
| `claim` | set-up with 3 or 4 players: take an unclaimed territory | `territories` | `{"territory": 17}` |
| `setup` | set-up: place starting armies (one at a time) | `armies`, `territories` | `{"place": {"17": 1}}` |
| `trade` | you hold a set | `must`, `sets` | `{"set": [18, 19, 35], "bonus": 19}` or `{"pass": true}` |
| `reinforce` | after cards | `armies`, `territories` | `{"place": {"17": 11}}` |
| `attack` | after placing, and after each attack | `attacks`: `[from, to]` pairs | `{"from": 6, "to": 8}` or `{"pass": true}` |
| `defend` | someone attacks a territory of yours with two or more armies | `attacker`, `from`, `to`, `defending`, `dice` | `{"dice": 2}` or `{"dice": 2, "standing": true}` |
| `advance` | you captured a territory | `from`, `to`, `min`, `max` | `{"armies": 12}` |
| `fortify` | when you stop attacking | `moves`: `[from, to]` pairs | `{"from": 2, "to": 8, "armies": 4}` or `{"pass": true}` |

- **`place`** must add up to exactly `armies`. Keys are territory ids as strings.
- **`trade`**: each entry of `sets` has `cards`, `armies` (what it is worth) and `bonus` (your territories shown on it that could take the two extra armies; the first is used if you leave `bonus` out). If `must` is true you cannot pass. You are asked again while you still hold a set.
- **`attack`** rolls until the territory falls or you have one army left. Two optional fields stop it sooner: `"rolls": 1` for that many rolls, `"stop_at": 5` to stop once five or fewer armies are left. Either way you are asked again afterwards.
- **`attack` with `"dice"`**: 1 to 3, the most you want to roll. Left out, you roll as many as you can. Fewer dice also means fewer armies that have to move in.
- **`defend`** comes before every roll against you, on somebody else's turn: `seat` and `state.me` are yours, `state.active` is the attacker. **You are not told how many dice the attacker is rolling**, as both sides choose before the roll. `defending` is the seat that holds the territory: always your own, unless the neutral-army option is on. Add `"standing": true` to use the same number for the rest of that attack. **Do so unless you really mean to choose roll by roll: it saves everybody a lot of waiting.** With one army left there is no choice, so you are not asked.
- **`attack` with `"advance"`**: `"min"`, `"max"` or a number (trimmed to what is allowed) says in advance how many armies to move in if you win, and skips the `advance` decision. **Use it when you can: it saves up to a quarter of your round trips.**
- **`fortify`**: `moves` lists every legal pair: one of your territories with armies to spare, and a neighbouring one of yours. Move 1 or more armies, leaving at least one behind. It ends your turn. (`legal` also has `mode` and `groups`, your joined blocks, which matter only with the `"connected"` option.)

**When you do not answer properly**

| You send | What happens |
|---|---|
| `null` | the stand-in (the `steady` player) decides. Allowed: a new pilot can answer only the kinds it knows |
| something illegal | the stand-in decides, it is counted as `invalid`, and `rejected` in the next reply says why |
| nothing for `timeout` seconds | the match is abandoned |

If you go quiet in a match against the house, it is abandoned after `timeout` seconds, because there is nobody left to play for. The clock on a decision starts when it is made, not when you collect it.

## The state

```json
{"me": 3, "active": 3, "round": 13, "max_rounds": 500,
 "owner": [3, 3, 0, ...], "armies": [1, 1, 3, ...],
 "players": [{"seat": 0, "alive": true, "territories": 9, "armies": 21, "cards": 2, "income": 3, "unplaced": 0, "neutral": false}, ...],
 "neutral": null,
 "cards": [23, 31, 34], "discard": [0, 2, 3], "deck_size": 30,
 "sets_traded": 4, "next_set_value": 12, "conquered_this_turn": true, "eliminated": [2]}
```

- `owner` and `armies` are indexed by territory id, 0 to 41. An unclaimed territory has owner -1. While you are asked to `advance`, the captured territory is yours and shows 0 armies.
- `players` is in seat order, which is also turn order. `cards` there is how many they hold. `income` is what they would get at the start of a turn, before cards.
- `cards` is your own hand. Card ids 0 to 41 show that territory; 42 and 43 are wild. The symbol is `id % 3`: infantry, cavalry, artillery.
- `discard` is the traded cards now out of the deck.
- `next_set_value` is `null` with fixed card values.

**That is everything public, plus your own hand.** The only hidden things are which cards the others hold and the order of the deck.

## Events

`events` holds what has happened in that game since you last acted, starting with the outcome of your own action.

| `type` | Fields |
|---|---|
| `turn` | `seat`, `round`, `income` |
| `claim` | `seat`, `territory` |
| `place` | `seat`, `place` (and `by`, when a player places a neutral army) |
| `trade` | `seat`, `cards`, `armies`, `bonus` |
| `attack` | `seat`, `from`, `to`, `against`: an attack is declared |
| `roll` | the same, and `attack_dice`, `defence_dice`, `lost` (by the attacker), `killed` |
| `captured` | `seat`, `from`, `to`, `against`: the territory fell |
| `advance`, `fortify` | `seat`, `from`, `to`, `armies` |
| `eliminated` | `seat`, `by`, `cards` (how many passed over) |
| `card` | `seat` drew a card |
| `reshuffle` | the traded cards went back into the deck |
| `game_over` | `winner`: a seat, or `null` at the 500-round safety stop |

## Results and status

Each game that ends arrives once in `results`:

```json
{"game": 23, "seat": 3, "score": 1.0, "place": 1, "rounds": 14, "winner_seat": 3, "scores": [0.0, 0.0, 0.0, 1.0], "events": [...]}
```

You hear about a game when it finishes, even if you were knocked out long before.

`status` has the `state` (`playing`, `finished`, `abandoned`), `played` of `games`, `fair_share`, `round_limit_games`, and for each player `score`, `standard_error`, `answered`, `invalid`, `left_to_stand_in`, `played_by_stand_in`, `away`, `seconds_per_game` and `slowest_seconds`.

**Seats change from game to game.** The record shows all the seating afterwards.

## Fair play and checking

- `seed_hash` in the status is the SHA-256 of the match seed, fixed when the match starts. The seed is published at the end.
- The record holds the seating, seeds and every action. `python -m riskarena.arena --verify FILE` replays the lot and confirms that nothing was altered.
- This proves that the host did not change the dice afterwards. It does not stop a host from looking at the seed on their own machine while the match runs, so play with people you trust.

## Using the engine directly

For training you will want the engine in your own process:

```python
from riskarena import Game, Rules

g = Game(4, Rules(), deal_seed="d1", play_seed="p1")
while not g.over:
    g.apply(pilots[g.seat](g.decision()))
print(g.scores, g.places)
```

- `g.clone()` copies a game at any point, dice included.
- `g.determinise(seat, rng)` copies it with everything that seat cannot know redrawn at random: others' cards, the deck and future dice. Use this for search, or your pilot will learn from cards it cannot see.
- `riskarena.EDGES` lists all 166 `(from, to)` pairs in a fixed order, for a fixed-size attack output.
- `riskarena.bots.win_chance(attackers, defenders)` is the chance of capture, rolling to the end with as many dice as possible on both sides.

## The neutral-army option

Off by default. A two-player match started with `"rules": {"neutral": true}` plays the rulebook's two-player game ([RULES.md](RULES.md), section 13):

- `state.neutral` is 2, `players` has a third entry with `"neutral": true`, and territories whose `owner` is 2 are neutral.
- There is no `claim`. Each `setup` decision has `armies` 2, plus `neutral_armies` (1) and `neutral_territories`; answer `{"place": {"17": 2}, "neutral": 30}`.
- When the other player attacks a neutral territory, you get the `defend` decision, with `defending` 2.
