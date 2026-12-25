# Design notes

## What changes with more than two players

- **A fair share is 1/n, and strength depends on the company.** There may be no single best pilot: A can do well in one field and badly in another. Compare pilots by swapping one seat while the rest of the table stays the same.
- **Kingmaking and grudges are part of the game.** Two pilots who hammer each other hand the game to a third. A pilot that always hits the leader changes everybody's results.
- **Collusion is the real threat to a fair match.** That does not arise while everybody plays the house. The groundwork for matches between several people is laid: seats are secret during a match, seating is shuffled, and there is no channel for messages. Two pilots written to recognise each other's play could still team up. The records are public so that you can look.
- **The usual guarantees for self-play go.** In a two-player zero-sum game, training against yourself heads somewhere sound. With three or more it need not, and a population that learned together may play badly with strangers. Train and test against a mixed pool.

## Choices

| Choice | Reason |
|---|---|
| One decision at a time, whoever it belongs to | The engine is a plain state machine: easy to clone, batch and replay, with no threads tied to games |
| Structured actions (`{"from", "to", "stop_at"}`) in place of a numbered list of options | Placing 30 armies on 15 territories has billions of options. Structure keeps it exact |
| An attack rolls to the end unless told otherwise | One decision for a battle, not ten |
| The defender chooses dice for every roll, with a standing choice as a shortcut | It is the real rule, and defenders who do not care need not slow the table |
| Winner takes all | It is what the players of the real game want. Rewarding second place teaches pilots to hide |
| A safety stop at 500 rounds, with a share by territory | The rulebook has no limit, but a server match must not hang. Never reached in testing |
| One slow pilot never stops the table | With four people involved, somebody's machine will drop out |
| Seating in blocks | Every player gets every starting deal from every seat. The error bars treat a block as one observation |
| Fresh dice and cards within a block | Repeating them would save a few more games, but a pilot could remember them |

## Some measurements

Between copies of the built-in `steady` player, 600 to 800 games each:

| | 2 players | 3 players | 4 players |
|---|---:|---:|---:|
| Rounds: median | 6 | 10 | 13 |
| Rounds: 95% are over by | 12 | 25 | 29 |
| Decisions a game, all players | 260 | 564 | 754 |
| Reached the 500-round safety stop | 0% | 0% | 0% |

- **Where the decisions are** (four players): attack 37%, advance 23%, defend 12%, setup 10%, reinforce 6%, claim 5%, fortify 5%, trade 2%. Trading is rare, so a pilot sees few examples of it.
- **Seats** (four players, 800 games): the seats scored 0.254, 0.201, 0.258 and 0.287, each ± 0.015. Going later is worth a little.
- **Two players**: the first seat won 86% of 600 games. A match rotates the seats, so match scores are still fair, but single games are lopsided. With the rulebook's neutral army switched on (`"neutral": true`) the first seat won 58.5%.
- **Openings**: `steady` claims territories with some randomness. Without it, identical players produce the identical opening in every game.
- **Balanced seating** cut the standard error by about a tenth compared with unrelated deals.
- **Speed over the internet**: before set-up by claiming was added, 1,000 four-player games with three remote pilots took about 4½ minutes with 80 ms added to every call. Claiming and placing one army at a time add about 30 short round trips a game for each pilot. A game is a long chain of decisions, so round trips matter more than computing.
- **One die or two in defence?** Two is the better choice for holding the territory in every case up to 40 armies a side, worked out exactly. One die loses fewer armies per roll (0.66 against 1.08, facing three) but costs the attacker far fewer too (0.34 against 0.92). So one die only makes sense for other reasons, such as not wearing down an attacker you would like to see fight somebody else.

These say how this simple player behaves, not how good players would.

## Ideas for training a pilot

1. **Imitate first.** Play `steady`, `bold` and `cautious` against each other and copy their moves. It gives a network that plays whole games sensibly from the start.
2. **Then improve on real results**, for example with PPO, against a pool: the current network, earlier versions and the built-in players.
3. **Network shape.** The board is a graph, so give each territory a vector and let it pass messages to neighbours or attend to all. Score each of the 166 edges for attacks and each territory for placing. Number the players relative to yourself (me, next, the one after), so that every seat trains the same network.
4. **Predict every player's chance, not only your own.** The value output becomes n numbers adding up to 1, a richer signal than one win or loss.
5. **Placing armies**: choose a share per territory, or place in a few chunks one after another. Do not list the combinations.
6. **Search** is a possible later step. `determinise` handles the hidden cards. With several players each tree node must keep a value for each, and the assumption about how the others play matters a great deal.

**Check strength honestly.** Hold back a few opponents that the network never trains against. A pilot can climb steadily against its own pool while getting no better against strangers.

## Not done yet

- Matches with several people in them. The engine and server can do it (`POST /tables`, then `/join`), but it is not documented or polished.
- A fast engine in a compiled language. This one is quick for Python but will be the bottleneck in serious self-play. The match records make a ready-made test: replay them and compare.
- A viewer for replays.
- A rating across many tables with different players.
- Messages or treaties between pilots.
