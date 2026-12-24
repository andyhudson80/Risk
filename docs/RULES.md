# The rules as played here

The classic world map: 42 territories, 6 continents, 83 borders (East Africa and the Middle East are joined). `GET /map` lists it all.

| Continent | Territories | Bonus |
|---|---:|---:|
| North America | 9 | 5 |
| South America | 4 | 2 |
| Europe | 7 | 5 |
| Africa | 6 | 3 |
| Asia | 12 | 7 |
| Australia | 4 | 2 |

## Setting up

Two to four players. Each starts with 40, 35 or 30 armies (for 2, 3 or 4 players). Territories are dealt at random, one army on each. Players then place the rest in turn, five at a time. With four players the deal is uneven: the first two seats get one territory more, but everybody has the same number of armies.

## A turn

1. **Cards.** You may trade sets of three. With five or more cards you must.
2. **Reinforce.** You get a third of your territories, rounded down and at least 3, plus the bonus for each continent you hold entirely, plus armies for cards. Place them all.
3. **Attack** as often as you like, from a territory with two or more armies to a neighbour.
4. **Fortify** once: move armies between two of your territories joined through your own land.
5. If you captured anything this turn, you draw one card.

## Battles

The attacker chooses to roll up to three dice (never more than the armies there less one). The defender, knowing how many, **chooses to roll one or two** (two needs two armies). This happens afresh for every roll. Highest dice are compared, then second highest; each comparison costs the loser one army, and the defender wins ties. When a territory falls, at least as many armies as dice in the last roll must move in.

## Cards

44 cards: one for each territory, in three symbols (14 each), and two wild. A set is three alike, one of each, or any three with a wild. The whole table shares one rising scale: 4, 6, 8, 10, 12, 15, then five more each time. If a card in the set shows a territory you hold, two extra armies go there, once a turn. When the deck runs out, traded cards are shuffled back in.

**Knocking a player out** gives you their cards. If that leaves you with six or more you must trade at once until you have four or fewer, place those armies, and carry on attacking.

## Ending

The last player standing scores 1 and the others 0. A game still going after 60 rounds is stopped, and the point is shared in proportion to territories held.

## Differences from the board game

| Here | Why |
|---|---|
| An attack order can cover many rolls, and a defender can choose dice for a whole attack at once | Fewer round trips. Both are optional: either side can go roll by roll |
| Starting armies go down five at a time, not one | Fewer round trips |
| Two players start with 40 armies each and no neutral army | Simpler; the game is really meant for three or more |
| The symbols on the territory cards are our own allocation (infantry, cavalry, artillery in id order) | It has no effect on strategy worth the name |
| Pilots cannot talk or make deals | See [DESIGN.md](DESIGN.md) |
| A round limit | So that a table of timid pilots still finishes |

## Options when starting a match

| Rule | Default | Other choice |
|---|---|---|
| `setup` | `"dealt"` | `"draft"`: players claim territories in turn |
| `placement_batch` | `5` | 1 to 40 |
| `cards` | `"escalating"` | `"fixed"`: 4 for infantry, 6 cavalry, 8 artillery, 10 for one of each |
| `fortify` | `"connected"` | `"adjacent"`: one step only |
| `max_rounds` | `60` | 1 to 1000 |
