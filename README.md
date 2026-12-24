# risk-arena

A rules engine and match server for a **Risk-style multiplayer conquest game played by programs**. You write a *pilot* (hand-written rules, a neural network, a search, anything); the server plays it against 1 to 3 house players for as many games as you like and reports the score.

- **Engine**: the classic 42-territory map, plain Python, no dependencies, one pending decision at a time. About 35,000 decisions a second on one core.
- **Server**: your pilot runs on your own machine and talks to it over HTTP. It is always open, and several people can play at once.
- **Local arena**: test against the built-in players without a server.

| Read this | For |
|---|---|
| [docs/PILOT_API.md](docs/PILOT_API.md) | every call and message: all you need to write a pilot in any language |
| [docs/RULES.md](docs/RULES.md) | the exact rules, including where they differ from the board game |
| [docs/DESIGN.md](docs/DESIGN.md) | why it works this way, and ideas for training a pilot |

## Write a pilot in five minutes

Needs Python 3.9 or later. Nothing to install.

```
git clone https://github.com/andyhudson80/Risk
cd Risk
python -m riskarena.arena examples/my_pilot.py steady random --games 60
```

Copy `examples/my_pilot.py` and change `decide`. It gets one decision and returns one action:

```python
def decide(d):
    if d["kind"] == "attack":
        a, b = d["legal"]["attacks"][0]
        return {"from": a, "to": b}
    ...
```

The built-in players are `steady`, `bold`, `cautious` (the same simple rules with different nerve) and `random`.

## Challenge the house

The server is always open. You choose how many copies of the **house player** (1, 2 or 3) sit against you, and the match starts at once. Ask the host for the address and key.

```
python client.py --server https://ADDRESS --key KEY --name Sam --opponents 3 --games 100 --pilot my_pilot.py
```

For example, `--opponents 3 --games 100` plays 100 four-player games: you against three house players. The seats rotate, and your score at the end is the share of games you won. Matching the house means 25%.

`client.py` is a single file with no dependencies, so you can also copy it on its own. For a neural network, define `decide_batch(decisions)` in place of `decide` and answer everything waiting in one go. Several people can play at the same time, each in their own match. All scores are at `ADDRESS/matches`.

## Host it

On Windows, double-click `start_server.bat`. One window runs the server and a free [Cloudflare](https://github.com/cloudflare/cloudflared) tunnel (downloaded the first time) and restarts either if it stops. On Mac or Linux, install `cloudflared` and run `python host.py`. These files appear in the folder:

| File | What it is |
|---|---|
| `ADDRESS.txt` | the public address to send to players. It changes when the window is closed and opened again |
| `KEY.txt` | the key players need. Edit it if you like, then restart |
| `HOUSE.txt` | **who the house plays**: `steady`, `bold`, `cautious`, `random`, or a Python file such as `examples/my_pilot.py`. Read at the start of every match, so you can change it at any time |
| `RESTART` | create this (empty) to restart the server once nobody is playing, for example after updating the code. The address stays the same |
| `records/` | every finished match. Check one with `python -m riskarena.arena --verify records/THE_FILE.jsonl` |

A house player written in Python runs inside the server and answers one decision at a time, so a slow one slows everybody. If it fails or makes an illegal move, `steady` makes that decision.

Anyone with the address can see the scores, but only those with the key can play.

## Reading the scores

A win is worth 1 point, so with four players a **fair share is 0.25**, not 0.5. Each score comes with a standard error. With four evenly matched players:

| Games | Standard error | Smallest lead over a fair share worth believing (2 errors) |
|---:|---:|---:|
| 100 | about 0.043 | about 9 points |
| 400 | about 0.022 | about 4 points |
| 1,600 | about 0.011 | about 2 points |

A score depends on who you play. Beating three `steady` players says nothing certain about how you would do against two aggressive ones.

## Tests

```
pip install pytest
python -m pytest
```

## Status

Version 0.1, message protocol 1. New: expect rough edges, and please open an issue if the engine does something the rules do not allow (the match record and game number are enough to reproduce it).

This is an unofficial hobby project. RISK is a trademark of Hasbro, which has no connection with it. The code is under the [MIT licence](LICENSE).
