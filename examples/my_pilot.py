"""A small pilot to copy and improve. It needs nothing but the decision it is given.

    python -m riskarena.arena examples/my_pilot.py steady random --games 60
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from riskarena.board import NEIGHBOURS  # noqa: E402   (or fetch GET /map once and keep "neighbours")


def decide(d):
    legal, state = d["legal"], d["state"]
    me, owner, armies = state["me"], state["owner"], state["armies"]

    if d["kind"] in ("setup", "reinforce"):
        # Everything on the territory with the best ratio of my armies to a neighbouring enemy's.
        def edge(t):
            foes = [armies[x] for x in NEIGHBOURS[t] if owner[x] != me]
            return armies[t] / min(foes) if foes else 0
        action = {"place": {str(max(legal["territories"], key=edge)): legal["armies"]}}
        if legal.get("neutral_armies"):                      # two-player set-up: you also place one neutral army
            action["neutral"] = legal["neutral_territories"][0]
        return action

    if d["kind"] == "attack":
        a, b = max(legal["attacks"], key=lambda e: armies[e[0]] - armies[e[1]])
        if armies[a] - armies[b] < 2:
            return {"pass": True}
        return {"from": a, "to": b, "stop_at": 2} if armies[a] > 2 else {"from": a, "to": b}

    if d["kind"] == "defend":
        return {"dice": 2, "standing": True}                 # for every roll of this attack

    if d["kind"] == "advance":
        return {"armies": legal["max"]}

    if d["kind"] == "claim":
        return {"territory": legal["territories"][0]}
    if d["kind"] == "trade":
        return {"set": legal["sets"][0]["cards"]}
    return {"pass": True}                                    # fortify: stay put
