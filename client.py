"""Connect a pilot to a match server. One file, Python 3.8+, nothing to install.

    python client.py --server http://localhost:8770 --table friday --name Sam --open --players 4 --house steady bold --games 120
    python client.py --server http://localhost:8770 --table friday --name Alex --pilot my_pilot.py

--open creates the table first; everybody else just joins it by name. --pilot is a Python file that defines
decide(decision) -> action, or decide_batch(list of decisions) -> list of actions if you want to answer many at once.
Without --pilot, a random player plays. See docs/PILOT_API.md.
"""
import argparse
import gzip
import http.client
import importlib.util
import json
import random
import sys
import time
import traceback
import urllib.parse


def random_action(d):
    """A legal answer to any decision: a starting point, and a compact example of every kind."""
    k, g = d["kind"], d["legal"]
    if k == "claim":
        return {"territory": random.choice(g["territories"])}
    if k in ("setup", "reinforce"):
        return {"place": {str(random.choice(g["territories"])): g["armies"]}}
    if k == "trade":
        return {"set": random.choice(g["sets"])["cards"]}
    if k == "attack":
        if random.random() < 0.3:
            return {"pass": True}
        a, b = random.choice(g["attacks"])
        return {"from": a, "to": b}
    if k == "defend":
        return {"dice": random.choice(g["dice"])}
    if k == "advance":
        return {"armies": random.randint(g["min"], g["max"])}
    return {"pass": True}                                    # fortify


class Server:
    """Keeps one connection open and retries dropped calls."""

    def __init__(self, url):
        u = urllib.parse.urlsplit(url)
        if u.scheme not in ("http", "https") or not u.hostname:
            sys.exit("--server must look like https://something.example")
        self.make = lambda: (http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection)(u.hostname, u.port, timeout=60)
        self.base, self.conn = u.path.rstrip("/"), None

    def call(self, path, body, tries=8):
        for attempt in range(tries):
            if attempt:
                time.sleep(min(20, 2 ** attempt))
                if path == "/poll":
                    body = dict(body, resend=True)           # the lost reply may have held decisions: ask for them again
            try:
                if self.conn is None:
                    self.conn = self.make()
                self.conn.request("POST", self.base + path, gzip.compress(json.dumps(body).encode(), 1),
                                  {"Content-Type": "application/json", "Content-Encoding": "gzip", "Accept-Encoding": "gzip", "User-Agent": "risk-arena-client/1"})
                r = self.conn.getresponse()
                raw = r.read()
                if r.getheader("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                if r.status == 200:
                    return json.loads(raw)
                if r.status < 500:
                    sys.exit("server said: " + raw.decode(errors="replace"))
            except (OSError, http.client.HTTPException, ValueError) as e:
                print("connection trouble:", repr(e), flush=True)
            if self.conn:
                self.conn.close()
            self.conn = None
        sys.exit("could not reach the server")


def load(path):
    spec = importlib.util.spec_from_file_location("my_pilot", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    if hasattr(m, "decide_batch"):
        return m.decide_batch
    return lambda ds: [safely(m.decide, d) for d in ds]


def safely(decide, d):
    try:
        return decide(d)
    except Exception:                                        # null hands this one decision to the server's stand-in
        traceback.print_exc()
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--server", required=True)
    ap.add_argument("--table", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--key", help="the host's shared word, if there is one")
    ap.add_argument("--pilot", help="your Python file")
    o = ap.add_argument_group("opening a table")
    o.add_argument("--open", action="store_true")
    o.add_argument("--players", type=int, default=4, help="seats, house players included")
    o.add_argument("--house", nargs="*", default=[], help="built-in players to add: steady, bold, cautious, random")
    o.add_argument("--games", type=int, default=120)
    o.add_argument("--rules", type=json.loads, default={}, help='for example \'{"cards": "fixed"}\'')
    a = ap.parse_args()
    pilot = load(a.pilot) if a.pilot else lambda ds: [random_action(d) for d in ds]
    server = Server(a.server)
    who = {"table": a.table, "name": a.name, "key": a.key or ""}
    if a.open:
        server.call("/tables", dict(who, players=a.players, house=a.house, games=a.games, rules=a.rules))
    # Joining is not retried: if the reply were lost, the seat would already be taken under this name.
    me = server.call("/join", who, tries=1)
    print(f"joined {a.table} as player {me['player']}; {me['status']['state']}", flush=True)
    answers, shown = {}, 0
    while True:
        r = server.call("/poll", {"table": a.table, "token": me["token"], "answers": answers, "wait": 20})
        for x in r["rejected"]:
            print("rejected:", x, flush=True)
        ds, st = r["decisions"], r["status"]
        actions = pilot(ds) if ds else []
        if len(actions) != len(ds):
            sys.exit(f"decide_batch returned {len(actions)} actions for {len(ds)} decisions")
        answers = {d["id"]: x for d, x in zip(ds, actions)}
        done = st["state"] in ("finished", "abandoned")
        if done or st["played"] >= shown + 20:
            shown = st["played"]
            line = ", ".join(f"{p['name']} {p['score']}" + (f" (+/- {p['standard_error']})" if p["standard_error"] is not None else "") for p in st["players"])
            print(f"{st['played']} of {st['games']} games: {line}", flush=True)
        if done:
            print(f"match {st['state']} {st['note']}")
            return


if __name__ == "__main__":
    main()
