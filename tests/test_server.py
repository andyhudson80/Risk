import gzip
import json
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from riskarena import arena, server
from riskarena.bots import BOTS, random_bot

ROOT = Path(__file__).parent.parent


@pytest.fixture()
def url(tmp_path):
    s = server.serve(0, key="word", records=str(tmp_path))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()


def call(url, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    with urllib.request.urlopen(urllib.request.Request(url + path, data=data), timeout=40) as r:
        raw = r.read()
        return raw.decode() if path.endswith("record") else json.loads(raw)


def refused(url, path, body=None):
    with pytest.raises(urllib.error.HTTPError) as e:
        call(url, path, body)
    return e.value.code, json.loads(e.value.read())["error"]


def pilot(url, name, decide, out, table="t"):
    me = call(url, "/join", {"table": table, "name": name, "key": "word"})
    answers, log = {}, {"rejected": [], "results": [], "seen": []}
    out[name] = log
    while True:
        r = call(url, "/poll", {"table": table, "token": me["token"], "answers": answers, "wait": 5})
        log["rejected"] += r["rejected"]
        log["results"] += r["results"]
        log["seen"] += r["decisions"]
        answers = {d["id"]: decide(d) for d in r["decisions"]}
        if r["status"]["state"] in ("finished", "abandoned"):
            log["status"] = r["status"]
            return


def test_full_match_and_record(url, tmp_path):
    st = call(url, "/tables", {"table": "t", "players": 4, "games": 10, "house": ["steady"], "key": "word"})
    assert st["games"] == 12 and st["state"] == "waiting" and "seed" not in st
    out = {}
    pilots = {"bold": BOTS["bold"], "nulls": lambda d: None, "wrong": lambda d: {"armies": "lots"} if d["kind"] == "attack" else random_bot(d)}
    ts = [threading.Thread(target=pilot, args=(url, n, f, out)) for n, f in pilots.items()]
    [t.start() for t in ts]
    [t.join(120) for t in ts]
    st = out["bold"]["status"]
    assert st["state"] == "finished" and st["played"] == 12 and abs(sum(p["score"] for p in st["players"]) - 1) < 1e-3
    by = {p["name"]: p for p in st["players"]}
    assert by["bold"]["invalid"] == 0 and by["nulls"]["left_to_stand_in"] > 0 and by["wrong"]["invalid"] == len(out["wrong"]["rejected"]) > 0
    assert all(len(o["results"]) == 12 for o in out.values())
    for name, o in out.items():                              # nobody is told who sits where, or shown another hand
        assert not any(n in json.dumps(o["seen"]) for n in ("bold", "nulls", "wrong", "steady"))
    path = tmp_path / "match.jsonl"
    path.write_text(call(url, "/tables/t/record"))
    head, games = arena.verify(str(path))
    assert len(games) == 12 and head["seed_hash"] == st["seed_hash"]
    path.write_text(path.read_text().replace(head["seed"], "0" * 32))
    with pytest.raises(SystemExit):
        arena.verify(str(path))


def test_a_silent_player_does_not_stop_the_match(url):
    call(url, "/tables", {"table": "t", "players": 3, "games": 3, "house": ["bold"], "timeout": 5, "key": "word"})
    call(url, "/join", {"table": "t", "name": "silent", "key": "word"})
    out = {}
    pilot(url, "here", BOTS["steady"], out)
    st = out["here"]["status"]
    by = {p["name"]: p for p in st["players"]}
    assert st["state"] == "finished" and by["silent"]["away"] and by["silent"]["played_by_stand_in"] > 0 and by["here"]["played_by_stand_in"] == 0


def test_lost_replies_and_late_answers(url):
    call(url, "/tables", {"table": "t", "players": 2, "games": 2, "house": ["steady"], "key": "word"})
    tok = call(url, "/join", {"table": "t", "name": "me", "key": "word"})["token"]
    base = {"table": "t", "token": tok, "wait": 0}
    first = call(url, "/poll", base)["decisions"]
    assert first and not call(url, "/poll", base)["decisions"]
    assert [d["id"] for d in call(url, "/poll", dict(base, resend=True))["decisions"]] == [d["id"] for d in first]
    ans = {first[0]["id"]: BOTS["steady"](first[0])}
    assert not call(url, "/poll", dict(base, answers=ans))["rejected"]
    assert call(url, "/poll", dict(base, answers=ans))["rejected"][0]["id"] == first[0]["id"]
    assert refused(url, "/tables/t/record")[0] == 403


def test_refusals(url):
    ok = {"table": "x", "players": 3, "key": "word"}
    assert refused(url, "/tables", {"table": "x"})[0] == 403
    for bad in ({"players": 5}, {"players": True}, {"games": 0}, {"house": ["nobody"]}, {"house": ["steady"] * 3}, {"rules": {"cards": "none"}},
                {"rules": {"zzz": 1}}, {"rules": 5}, {"table": "<script>"}, {"timeout": 1}):
        assert refused(url, "/tables", {**ok, **bad})[0] == 400, bad
    call(url, "/tables", ok)
    assert "already open" in refused(url, "/tables", ok)[1]
    assert refused(url, "/join", {"table": "nope", "name": "a", "key": "word"})[0] == 404
    call(url, "/join", {"table": "x", "name": "a", "key": "word"})
    assert "taken" in refused(url, "/join", {"table": "x", "name": "A", "key": "word"})[1]
    assert refused(url, "/poll", {"table": "x", "token": "guess"})[0] == 403
    assert refused(url, "/poll", {"table": "x", "token": None})[0] == 403
    assert refused(url, "/poll", ["x"])[0] == 400
    assert refused(url, "/nothing")[0] == 404
    assert len(call(url, "/map")["edges"]) == 166 and call(url, "/")["protocol"] == 1
    bomb = urllib.request.Request(url + "/poll", data=gzip.compress(b" " * 30_000_000), headers={"Content-Encoding": "gzip"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(bomb)
    assert e.value.code == 400


def test_the_real_client(url):
    r = subprocess.run([sys.executable, str(ROOT / "client.py"), "--server", url, "--key", "word", "--name", "Sam", "--opponents", "2", "--games", "5",
                        "--pilot", str(ROOT / "examples/my_pilot.py")], capture_output=True, text=True, timeout=120)
    assert "Sam against 2 x steady, 6 games" in r.stdout and "match finished" in r.stdout and "rejected" not in r.stdout, r.stdout + r.stderr


def finish(url, me, decide):
    answers = {}
    while True:
        r = call(url, "/poll", {"token": me["token"], "answers": answers, "wait": 5})
        answers = {d["id"]: decide(d) for d in r["decisions"]}
        if r["status"]["state"] != "playing":
            return r["status"]


@pytest.mark.parametrize("n", [1, 2, 3])
def test_challenge(url, n):
    me = call(url, "/challenge", {"name": "Sam", "opponents": n, "games": 1, "key": "word"})
    assert me["status"]["state"] == "playing" and me["match"] == "match-1"
    other = call(url, "/challenge", {"name": "Sam", "opponents": n, "games": 1, "key": "word"})      # two at once, same name
    assert other["match"] == "match-2"
    st = finish(url, me, BOTS["bold"])
    assert st["state"] == "finished" and st["games"] == st["seats"] == n + 1 and st["house_plays"] == "steady"
    assert [p["name"] for p in st["players"]] == [f"house-{i + 1}" for i in range(n)] + ["Sam"]
    assert [m["table"] for m in call(url, "/matches")["matches"]] == ["match-1", "match-2"]
    assert call(url, "/matches/match-1/record").count("\n") == n + 2
    for bad in ({"opponents": 0}, {"opponents": 4}, {"opponents": "2"}, {"name": "house-1"}, {"name": ""}, {"games": 10**9}):
        assert refused(url, "/challenge", {"name": "Sam", "key": "word", **bad})[0] == 400, bad
    assert refused(url, "/challenge", {"name": "Sam"})[0] == 403


def test_the_house_player_can_be_changed_without_a_restart(url, tmp_path):
    f = tmp_path / "HOUSE.txt"
    server.HOUSE["file"] = str(f)
    def plays():
        me = call(url, "/challenge", {"name": "Sam", "opponents": 1, "games": 2, "key": "word"})
        return finish(url, me, BOTS["bold"])
    assert plays()["house_plays"] == "steady"
    f.write_text("cautious\r\n")
    assert plays()["house_plays"] == "cautious"
    (tmp_path / "mine.py").write_text("def decide(d):\n    if d['kind'] == 'attack':\n        raise RuntimeError('oops')\n    return {'pass': True}\n")
    f.write_text("mine.py")
    st = plays()                                             # wrong and crashing by turns: the match still finishes
    assert st["house_plays"] == "mine" and st["state"] == "finished" and st["players"][0]["invalid"] > 0
    f.write_text("missing.py")
    assert plays()["house_plays"] == "steady"
