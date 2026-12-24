# The rules, exactly

This is the classic game of world conquest ("World Domination") as the engine plays it. It follows the 1993 Parker Brothers (US) rulebook ([a library copy is here](https://www.buffalolib.org/sites/default/files/gaming-unplugged/inst/Risk%20Instructions.pdf)) for 2 to 4 players, with **one deliberate difference: fortifying** (section 9). Section 12 lists that difference, a safety stop, and the few points the rulebook leaves open. Secret Mission Risk and the other variations in the rulebook are not played.

Everything here is what the code does. If the engine and this page ever disagree, that is a bug: please report it.

## 1. The board

42 territories in 6 continents, joined by 83 borders (sea routes included). Two territories are *adjacent* if they share a border below. Alaska and Kamchatka are adjacent. East Africa and the Middle East are adjacent, as on most editions of the board.

Each territory has an id, 0 to 41, which never changes. "Card" is the symbol on that territory's card (section 10).

**North America** (bonus 5)

| Id | Territory | Card | Borders |
|---:|---|---|---|
| 0 | Alaska | infantry | Northwest Territory (1), Alberta (3), Kamchatka (29) |
| 1 | Northwest Territory | cavalry | Alaska (0), Greenland (2), Alberta (3), Ontario (4) |
| 2 | Greenland | artillery | Northwest Territory (1), Ontario (4), Quebec (5), Iceland (13) |
| 3 | Alberta | infantry | Alaska (0), Northwest Territory (1), Ontario (4), Western United States (6) |
| 4 | Ontario | cavalry | Northwest Territory (1), Greenland (2), Alberta (3), Quebec (5), Western United States (6), Eastern United States (7) |
| 5 | Quebec | artillery | Greenland (2), Ontario (4), Eastern United States (7) |
| 6 | Western United States | infantry | Alberta (3), Ontario (4), Eastern United States (7), Central America (8) |
| 7 | Eastern United States | cavalry | Ontario (4), Quebec (5), Western United States (6), Central America (8) |
| 8 | Central America | artillery | Western United States (6), Eastern United States (7), Venezuela (9) |

**South America** (bonus 2)

| Id | Territory | Card | Borders |
|---:|---|---|---|
| 9 | Venezuela | infantry | Central America (8), Peru (10), Brazil (11) |
| 10 | Peru | cavalry | Venezuela (9), Brazil (11), Argentina (12) |
| 11 | Brazil | artillery | Venezuela (9), Peru (10), Argentina (12), North Africa (20) |
| 12 | Argentina | infantry | Peru (10), Brazil (11) |

**Europe** (bonus 5)

| Id | Territory | Card | Borders |
|---:|---|---|---|
| 13 | Iceland | cavalry | Greenland (2), Scandinavia (14), Great Britain (15) |
| 14 | Scandinavia | artillery | Iceland (13), Great Britain (15), Northern Europe (16), Ukraine (19) |
| 15 | Great Britain | infantry | Iceland (13), Scandinavia (14), Northern Europe (16), Western Europe (17) |
| 16 | Northern Europe | cavalry | Scandinavia (14), Great Britain (15), Western Europe (17), Southern Europe (18), Ukraine (19) |
| 17 | Western Europe | artillery | Great Britain (15), Northern Europe (16), Southern Europe (18), North Africa (20) |
| 18 | Southern Europe | infantry | Northern Europe (16), Western Europe (17), Ukraine (19), North Africa (20), Egypt (21), Middle East (35) |
| 19 | Ukraine | cavalry | Scandinavia (14), Northern Europe (16), Southern Europe (18), Ural (26), Afghanistan (33), Middle East (35) |

**Africa** (bonus 3)

| Id | Territory | Card | Borders |
|---:|---|---|---|
| 20 | North Africa | artillery | Brazil (11), Western Europe (17), Southern Europe (18), Egypt (21), East Africa (22), Congo (23) |
| 21 | Egypt | infantry | Southern Europe (18), North Africa (20), East Africa (22), Middle East (35) |
| 22 | East Africa | cavalry | North Africa (20), Egypt (21), Congo (23), South Africa (24), Madagascar (25), Middle East (35) |
| 23 | Congo | artillery | North Africa (20), East Africa (22), South Africa (24) |
| 24 | South Africa | infantry | East Africa (22), Congo (23), Madagascar (25) |
| 25 | Madagascar | cavalry | East Africa (22), South Africa (24) |

**Asia** (bonus 7)

| Id | Territory | Card | Borders |
|---:|---|---|---|
| 26 | Ural | artillery | Ukraine (19), Siberia (27), Afghanistan (33), China (34) |
| 27 | Siberia | infantry | Ural (26), Yakutsk (28), Irkutsk (30), Mongolia (31), China (34) |
| 28 | Yakutsk | cavalry | Siberia (27), Kamchatka (29), Irkutsk (30) |
| 29 | Kamchatka | artillery | Alaska (0), Yakutsk (28), Irkutsk (30), Mongolia (31), Japan (32) |
| 30 | Irkutsk | infantry | Siberia (27), Yakutsk (28), Kamchatka (29), Mongolia (31) |
| 31 | Mongolia | cavalry | Siberia (27), Kamchatka (29), Irkutsk (30), Japan (32), China (34) |
| 32 | Japan | artillery | Kamchatka (29), Mongolia (31) |
| 33 | Afghanistan | infantry | Ukraine (19), Ural (26), China (34), Middle East (35), India (36) |
| 34 | China | cavalry | Ural (26), Siberia (27), Mongolia (31), Afghanistan (33), India (36), Siam (37) |
| 35 | Middle East | artillery | Southern Europe (18), Ukraine (19), Egypt (21), East Africa (22), Afghanistan (33), India (36) |
| 36 | India | infantry | Afghanistan (33), China (34), Middle East (35), Siam (37) |
| 37 | Siam | cavalry | China (34), India (36), Indonesia (38) |

**Australia** (bonus 2)

| Id | Territory | Card | Borders |
|---:|---|---|---|
| 38 | Indonesia | artillery | Siam (37), New Guinea (39), Western Australia (40) |
| 39 | New Guinea | infantry | Indonesia (38), Western Australia (40), Eastern Australia (41) |
| 40 | Western Australia | cavalry | Indonesia (38), New Guinea (39), Eastern Australia (41) |
| 41 | Eastern Australia | artillery | New Guinea (39), Western Australia (40) |

## 2. The object

Be the last player with any territory. A player with no territories is out of the game. With two players there is also a neutral army (section 4), which does not have to be beaten.

## 3. Setting up: three or four players

1. Each player gets **35 armies** (three players) or **30 armies** (four players).
2. **Claiming.** Starting with the first player and going round in turn, each player puts one army on any unclaimed territory. This carries on until all 42 are claimed. With four players the first two players end up with 11 territories and the other two with 10.
3. **Placing the rest.** Carrying on in the same order, each player puts **one more army** on any territory they hold, one army a turn, until everybody has placed all their armies. Every territory always has at least one army.
4. The player who claimed first takes the first turn. Play goes round in the same order.

The rulebook settles who is first by a roll of a die. Here the seats are drawn at random for every game, and in a match every player sits in every seat equally often.

## 4. Setting up: two players

1. Each player gets **40 armies**. A third, **neutral** army also has 40.
2. The 42 territories are dealt at random: **14 to each player and 14 to the neutral army**, one army on each.
3. The players take turns. On each turn a player puts **2 armies** on territories of their own (both on one, or one on each of two) **and 1 neutral army** on any neutral territory. This carries on until all armies are placed: 13 turns each.
4. The first player then takes the first turn.

The neutral army for the rest of the game:

- It never takes a turn, never attacks, never gets more armies and never holds cards.
- Either player may attack it. **The other player chooses its dice** (section 7).
- You win by taking every territory **of the other player**. Neutral territories may still be standing.

## 5. A turn

In this order:

1. **Trade cards** for armies, if you hold a set (section 10). With five or more cards you must.
2. **Get and place new armies** (section 6).
3. **Attack**, as many times as you like, or not at all (sections 7 and 8).
4. **Fortify**: one move of armies, or none (section 9).
5. If you captured at least one territory this turn, **draw one card**. Never more than one.

## 6. New armies

At the start of your turn you get:

- **Territories:** the number you hold, divided by 3, rounded down. Never less than 3.
- **Continents:** the bonus for every continent of which you hold *every* territory: Asia 7, North America 5, Europe 5, Africa 3, South America 2, Australia 2.
- **Cards:** the value of any sets you trade (section 10).

*Example: you hold 14 territories, including all of Australia, and trade a set worth 6. You get 14 / 3 = 4, plus 2, plus 6 = 12 armies.*

You place all of them, on any territories you hold, in any split.

## 7. Attacking

You may attack from a territory you hold with **at least 2 armies** into an **adjacent** territory held by somebody else. One army must always stay behind.

Each roll of the dice:

1. **The attacker chooses to roll 1, 2 or 3 dice**, and must have at least one more army in the attacking territory than dice rolled.
2. **The defender chooses to roll 1 or 2 dice.** Two dice need at least 2 armies in the territory.
3. **Both choose before the roll, and neither knows the other's choice.** (On the server the attacker's number travels with the attack order and is not shown to the defender until the dice are down.)
4. The highest attacking die is compared with the highest defending die. If both sides rolled at least two dice, the second highest are compared as well.
5. In each comparison **the lower die loses one army. The defender wins ties.**

*Example: the attacker rolls 6, 3, 2 and the defender rolls 5, 3. The 6 beats the 5, so the defender loses one army. The 3 against the 3 is a tie, so the attacker loses one army.*

After any roll the attacker may carry on, attack somewhere else or stop. The chances for a single roll:

| Attacker rolls | Defender rolls | Defender loses all at stake | One each | Attacker loses all at stake |
|---:|---:|---:|---:|---:|
| 3 | 2 | 37.2% | 33.6% | 29.3% |
| 3 | 1 | 66.0% |  | 34.0% |
| 2 | 2 | 22.8% | 32.4% | 44.8% |
| 2 | 1 | 57.9% |  | 42.1% |
| 1 | 2 | 25.5% |  | 74.5% |
| 1 | 1 | 41.7% |  | 58.3% |

"All at stake" is two armies when both sides roll two or more dice, otherwise one.

## 8. Capturing and eliminating

- When the last defending army is beaten you **capture** the territory. You must move in **at least as many armies as the dice you rolled in that last roll**, and may move in more, as long as one army stays behind.
- When you take a player's last territory they are **eliminated**, and you take all their cards. If that leaves you with **six or more cards**, you must at once trade sets until you hold **four or fewer**, then stop. You place those armies immediately and carry on with your turn. With five or fewer cards after an elimination, you trade nothing until your next turn.

## 9. Fortifying

At the end of your turn you may make **one move**: any number of armies from one of your territories to another, leaving at least one behind. The two territories must be **connected through territories you hold**. Fortifying ends your turn.

> **This is the one deliberate difference from the rulebook**, which allows the move only between two *adjacent* territories. (The rulebook itself offers the freer version as an expert variation.) The strict rule is available as an option: section 13.

## 10. Cards

- The deck has **44 cards**: one for each territory, each showing infantry, cavalry or artillery (14 of each), and **2 wild cards**. With two players the wild cards take no part in the deal of territories but are in the deck for play.
- A **set** is three cards with the same symbol, or one of each symbol, or any two cards with a wild card.
- Sets are worth more as the game goes on, **counting every set traded by anybody**: the 1st is worth **4** armies, then **6, 8, 10, 12, 15**, and each one after that 5 more (20, 25, 30, ...).
- **Occupied-territory bonus:** if a card in the set shows a territory you hold, **2 extra armies** go straight onto that territory. At most one such bonus a turn. If more than one card qualifies, you choose which.
- **When you may trade:** at the start of your turn, before placing armies. You may trade more than one set. **With five or more cards you must trade** at least one set. The only other time is straight after eliminating a player (section 8).
- Traded cards go to a discard pile. Other players can see how many cards you hold, but not which.

## 11. Winning

The game ends the moment only one player has territories (with two players: the moment one of them has none). The winner scores 1 and everybody else 0.

## 12. Where this differs from the rulebook, and what the rulebook leaves open

| Point | Rulebook | Here |
|---|---|---|
| **Fortifying** | one move between adjacent territories | one move between any two territories connected through your own (section 9) |
| **Endless games** | no limit | a safety stop after 500 rounds: the point is then shared in proportion to territories held. It has never been reached in testing (the longest of 2,000 test games ran 58 rounds); it exists so that a server match cannot hang |
| **Who goes first** | highest roll of a die | seats drawn at random, and rotated through a match |
| **The deck runs out** | not covered | the discard pile is shuffled to make a new deck |
| **Symbols on the cards** | printed on the cards, not in the rulebook | our own allocation, shown in section 1: 14 of each, in id order |
| **Table talk and deals** | allowed | pilots cannot communicate |

Two things are conveniences, not rule changes. An attack order may cover many rolls ("keep rolling three dice until I win or have two armies left"), and a defender may give one answer for all the rolls of one attack. A pilot can always go roll by roll instead. See [PILOT_API.md](PILOT_API.md).

## 13. Options

A match can be started with other rules. The defaults are the rules above.

| Option | Default | Other choice |
|---|---|---|
| `fortify` | `"connected"` | `"adjacent"`: the rulebook's rule, one step only |
| `setup` | `"claim"` | `"dealt"`: territories dealt at random (two players are always dealt) |
| `placement_batch` | `1` | up to 40 starting armies placed per turn of set-up (ignored with two players) |
| `cards` | `"escalating"` | `"fixed"`: 4 for three infantry, 6 cavalry, 8 artillery, 10 for one of each |
| `max_rounds` | `500` | 1 to 1000 |
