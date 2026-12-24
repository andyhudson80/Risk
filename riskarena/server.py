"""The match server: always open, and anyone with the key can challenge 1 to 3 copies of the house player.

    python -m riskarena.server --port 8770 [--key SECRET] [--house HOUSE.txt]

Inside, a match is a "table". Several remote players can also share one (POST /tables, then /join), though that is not finished work.

docs/PILOT_API.md describes the calls. Everything is guarded by one lock: games are plain state machines that move only when an
answer arrives, so no thread ever belongs to a game.
"""
import argparse
import gzip
import hashlib
import io
import json
import os
import re
import secrets
import threading
import time
import traceback
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__
from .arena import load_pilot
from .board import map_json
from .bots import BOTS
from .engine import Game, IllegalAction, Rules
from .schedule import game_seeds, rounded_up, seating, table as score_table

PROTOCOL = 1
MAX_BODY = 8_000_000
MAX_GAMES, MAX_PARALLEL, MAX_OPEN_TABLES = 6000, 512, 20
ACTION_KEYS = ("pass", "territory", "place", "neutral", "set", "bonus", "from", "to", "dice", "standing", "rolls", "stop_at", "advance", "armies")
STAND_IN = BOTS["steady"]
LOCK = threading.Condition()
TABLES = {}
HELP = {
    "what": "Risk-style match server for program-controlled players", "protocol": PROTOCOL, "version": __version__,
    "calls": {"POST /challenge": "start a match against the house", "POST /poll": "hand in actions, collect decisions",
              "GET /map": "territories, borders, continents, cards", "GET /matches": "all matches and scores", "GET /matches/<name>": "one match",
              "GET /matches/<name>/record": "every game, once the match is over"},
}


class Refused(Exception):
    def __init__(self, why, code=400):
        super().__init__(why)
        self.code = code


def whole(body, key, default, lo, hi):
    v = body.get(key, default)
    if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
        raise Refused(f'"{key}" must be a whole number from {lo} to {hi}')
    return v


def good_name(v, what):
    if not isinstance(v, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,31}", v):
        raise Refused(f"{what} must be 1 to 32 letters, digits, spaces or _ . -, starting with a letter or digit")
    return v


HOUSE = {"file": None, "stamp": None, "label": "steady", "pilot": BOTS["steady"]}


def house_player():
    """(name, pilot) of whatever the host has put up. The file is looked at when a match starts, so no restart is needed to change it.

    It holds one line: a built-in name, or a Python file with decide(decision) -> action, relative to the file's own folder.
    """
    path = HOUSE["file"]
    if not path or not os.path.exists(path):
        return "steady", BOTS["steady"]
    with open(path, encoding="utf-8-sig") as f:
        want = f.read().strip() or "steady"
    if want in BOTS:
        return want, BOTS[want]
    try:
        code = os.path.join(os.path.dirname(os.path.abspath(path)), want)
        stamp = (code, os.path.getmtime(code))
        if HOUSE["stamp"] != stamp:
            HOUSE.update(pilot=load_pilot(code), label=os.path.splitext(os.path.basename(code))[0], stamp=stamp)
        return HOUSE["label"], HOUSE["pilot"]
    except (Exception, SystemExit) as e:
        print(f"house player {want!r} could not be loaded ({e!r}); using steady", flush=True)
        return "steady", BOTS["steady"]


class Player:
    def __init__(self, name, bot=None):
        self.name, self.bot = name, bot
        self.token = None if bot else secrets.token_urlsafe(16)
        self.waiting = {}                      # decision id -> [game number, when it was asked, message, sent yet?]
        self.results, self.rejected = [], []
        self.away = False                      # stopped answering: the stand-in plays until the next poll
        self.answered = self.invalid = self.left = self.stand_in = 0
        self.seconds = self.slowest = 0.0


class Table:
    def __init__(self, body):
        self.name = good_name(body.get("table"), '"table"')
        self.size = whole(body, "players", 4, 2, 4)
        self.games = rounded_up(whole(body, "games", 120, 1, MAX_GAMES), self.size)
        self.parallel = whole(body, "parallel", 256, 1, MAX_PARALLEL)
        self.timeout = whole(body, "timeout", 60, 5, 600)
        house = body.get("house", [])
        if not isinstance(house, list) or len(house) >= self.size or not all(isinstance(h, str) and h in BOTS for h in house):
            raise Refused(f'"house" must list fewer than {self.size} of: {", ".join(BOTS)}')
        try:
            self.rules = Rules(**(body.get("rules") or {}))
        except (TypeError, ValueError) as e:
            raise Refused(f'"rules": {e}') from None
        self.players = [Player(f"house-{h}-{i + 1}", BOTS[h]) for i, h in enumerate(house)]
        self.seed = secrets.token_hex(16)
        self.seed_hash = hashlib.sha256(self.seed.encode()).hexdigest()
        self.state, self.note = "waiting", ""
        self.live, self.results, self.records, self.next_game, self.counter = {}, {}, [], 0, 0
        self.capped = 0
        self.house = None                      # what the house plays, in a challenge
        self.scored = (0, [])
        self.touched = time.time()
        self.started = self.ended = None

    # ------------------------------------------------------------------------------------------------- running the games
    def join(self, name):
        if self.state != "waiting":
            raise Refused("this table is full")
        if any(p.name.lower() == name.lower() for p in self.players):
            raise Refused("that name is taken at this table")
        p = Player(name)
        self.players.append(p)
        self.touched = time.time()
        if len(self.players) == self.size:
            self.state, self.started = "playing", time.time()
            self.fill()
        return p

    def fill(self):
        while self.state == "playing" and len(self.live) < self.parallel and self.next_game < self.games:
            i = self.next_game
            self.next_game += 1
            deal, play = game_seeds(self.seed, i, self.size)
            seats = seating(self.seed, i // self.size, self.size)[i % self.size]
            self.live[i] = {"game": Game(self.size, self.rules, deal, play), "seats": seats, "actions": [], "seeds": (deal, play)}
            self.advance(i)

    def act(self, i, action):
        self.live[i]["game"].apply(action)
        self.live[i]["actions"].append({k: action[k] for k in ACTION_KEYS if k in action})

    def advance(self, i):
        """Move a game on until it needs a remote player or is over."""
        slot = self.live[i]
        g = slot["game"]
        while not g.over:
            p = self.players[slot["seats"][g.seat]]
            d = g.decision()
            if p.bot:
                try:
                    self.act(i, p.bot(d))
                    p.answered += 1
                except Exception as e:                      # a faulty house player must not spoil the match
                    if not p.invalid:
                        print(f"{self.name}: {p.name} failed on {d['kind']}: {e!r}; the stand-in decides", flush=True)
                    p.invalid += 1
                    self.act(i, STAND_IN(d))
            elif p.away:
                p.stand_in += 1
                self.act(i, STAND_IN(d))
            else:
                self.counter += 1
                d["id"], d["game"] = str(self.counter), i
                p.waiting[d["id"]] = [i, time.time(), d, False]
                return
        self.finish(i)

    def finish(self, i):
        slot = self.live.pop(i)
        g, seats = slot["game"], slot["seats"]
        self.results[i] = {p: g.scores[s] for s, p in enumerate(seats)}
        self.capped += g.winner is None
        self.records.append({"game": i, "players": self.size, "rules": asdict(self.rules), "deal_seed": slot["seeds"][0], "play_seed": slot["seeds"][1],
                             "seating": seats, "scores": g.scores, "places": g.places, "rounds": g.round, "actions": slot["actions"]})
        for s, p in enumerate(seats):
            if not self.players[p].bot:
                self.players[p].results.append({"game": i, "seat": s, "score": g.scores[s], "place": g.places[s], "rounds": g.round,
                                                "winner_seat": g.winner, "scores": g.scores, "events": g.events[g.seen[s]:]})
        if len(self.results) == self.games:
            self.state, self.ended = "finished", time.time()

    def answer(self, p, answers):
        moved = []
        for key, action in answers.items():
            w = p.waiting.pop(key, None)
            if w is None:
                p.rejected.append({"id": key, "why": "not waiting for this one: already answered, or too late"})
                continue
            i, asked, d, _ = w
            took = time.time() - asked
            p.seconds += took
            p.slowest = max(p.slowest, took)
            if action is None:
                p.left += 1
                self.act(i, STAND_IN(d))
            else:
                try:
                    self.act(i, action)
                    p.answered += 1
                except IllegalAction as e:
                    p.invalid += 1
                    p.rejected.append({"id": key, "game": i, "why": str(e)})
                    self.act(i, STAND_IN(d))
            moved.append(i)
        for i in moved:
            self.advance(i)
        self.fill()

    def tick(self, now):
        """The clock: a player who leaves a decision too long is replaced by the stand-in until it polls again."""
        for p in self.players:
            if not p.bot and any(now - w[1] > self.timeout for w in p.waiting.values()):
                p.away = True
                late, p.waiting = p.waiting, {}
                for i, _, d, _ in late.values():
                    p.stand_in += 1
                    self.act(i, STAND_IN(d))
                for i, _, _, _ in late.values():
                    self.advance(i)
                self.fill()
        # If everyone remote has gone there is nobody left to play for.
        if self.state == "playing" and all(p.bot or p.away for p in self.players):
            self.state, self.note, self.ended = "abandoned", "every remote player stopped answering", now

    def status(self):
        if self.scored[0] != len(self.results):                # worked out once per finished game, not once per poll
            self.scored = (len(self.results), score_table(self.results, self.size))
        scores = self.scored[1]
        out = {"table": self.name, "state": self.state, "note": self.note, "protocol": PROTOCOL, "seats": self.size, "games": self.games, "played": len(self.results), "house_plays": self.house,
               "round_limit_games": self.capped, "fair_share": round(1 / self.size, 4), "rules": asdict(self.rules), "timeout": self.timeout,
               "parallel": self.parallel, "seed_hash": self.seed_hash, "seconds": round((self.ended or time.time()) - self.started, 1) if self.started else 0,
               "players": [{"player": k, "name": p.name, "house": bool(p.bot), "score": scores[k]["score"] if k < len(scores) else None,
                            "standard_error": scores[k]["standard_error"] if k < len(scores) else None,
                            "answered": p.answered, "invalid": p.invalid, "left_to_stand_in": p.left, "played_by_stand_in": p.stand_in, "away": p.away,
                            "seconds_per_game": round(p.seconds / max(1, len(self.results)), 3), "slowest_seconds": round(p.slowest, 3)}
                           for k, p in enumerate(self.players)]}
        if self.state in ("finished", "abandoned"):
            out["seed"] = self.seed
        return out

    def record(self):
        if self.state not in ("finished", "abandoned"):
            raise Refused("records are published when the match is over", 403)
        head = {"table": self.name, "players": [p.name for p in self.players], "seed": self.seed, "seed_hash": self.seed_hash, "protocol": PROTOCOL}
        return "\n".join(json.dumps(x, separators=(",", ":")) for x in [head] + sorted(self.records, key=lambda r: r["game"])) + "\n"


# ----------------------------------------------------------------------------------------------------- the calls (LOCK is held)
def find(name):
    t = TABLES.get(name.lower()) if isinstance(name, str) else None
    if t is None:
        raise Refused("no such table", 404)
    return t


def open_table(body):
    t = Table(body)
    old = TABLES.get(t.name.lower())
    if old and old.state in ("waiting", "playing"):
        raise Refused("a table with that name is already open")
    if sum(x.state in ("waiting", "playing") for x in TABLES.values()) >= MAX_OPEN_TABLES:
        raise Refused("too many open tables")
    TABLES[t.name.lower()] = t
    return t.status()


def challenge(body):
    name = good_name(body.get("name"), '"name"')
    if name.lower().startswith("house"):
        raise Refused("choose a name that does not start with house")
    n = whole(body, "opponents", 3, 1, 3)
    if sum(t.state == "playing" for t in TABLES.values()) >= MAX_OPEN_TABLES:
        raise Refused("too many matches at once: try again in a few minutes", 503)
    k = 1 + max((int(x[6:]) for x in TABLES if re.fullmatch(r"match-[0-9]+", x)), default=0)
    setup = {x: body[x] for x in ("games", "rules", "timeout", "parallel") if x in body}
    t = Table({**setup, "table": f"match-{k}", "players": n + 1})
    label, pilot = house_player()
    t.house = label
    t.players = [Player(f"house-{i + 1}", pilot) for i in range(n)]
    p = t.join(name)
    TABLES[t.name] = t
    print(f"{t.name}: {name} v {n} x {label}, {t.games} games", flush=True)
    return {"token": p.token, "match": t.name, "player": n, "status": t.status()}


def join(body):
    t = find(body.get("table"))
    p = t.join(good_name(body.get("name"), '"name"'))
    LOCK.notify_all()
    return {"token": p.token, "table": t.name, "player": t.players.index(p), "status": t.status()}


def poll(body):
    token = body.get("token")
    tables = TABLES.values() if body.get("table") is None else [find(body["table"])]
    t, p = next(((t, p) for t in tables for p in t.players
                 if p.token and isinstance(token, str) and secrets.compare_digest(p.token.encode(), token.encode())), (None, None))
    if p is None:
        raise Refused("unknown token", 403)
    answers = body.get("answers") or {}
    if not isinstance(answers, dict):
        raise Refused('"answers" must be an object: {"decision id": action}')
    wait = body.get("wait", 20)
    if not isinstance(wait, (int, float)) or isinstance(wait, bool) or not 0 <= wait <= 25:
        raise Refused('"wait" must be from 0 to 25 seconds')
    t.touched = time.time()
    p.away = False
    if t.state == "playing" and answers:
        t.answer(p, answers)
        LOCK.notify_all()
    if body.get("resend"):
        for w in p.waiting.values():
            w[3] = False
    until = time.time() + wait
    while True:
        new = [w for w in p.waiting.values() if not w[3]] if t.state == "playing" else []
        left = until - time.time()
        if new or p.results or p.rejected or t.state in ("finished", "abandoned") or left <= 0:
            break
        LOCK.wait(left)
    for w in new:
        w[3] = True
    out = {"decisions": [w[2] for w in new], "results": p.results, "rejected": p.rejected, "status": t.status()}
    p.results, p.rejected = [], []
    return out


def clock(records):
    saved = set()
    while True:
        time.sleep(1)
        with LOCK:
            now = time.time()
            for key, t in list(TABLES.items()):
                try:
                    if t.state == "playing":
                        t.tick(now)
                except Exception:                       # one broken table must not stop the clock for the others
                    traceback.print_exc()
                    t.state, t.note, t.ended = "abandoned", "server error", now
                if t.state in ("finished", "abandoned") and id(t) not in saved:
                    saved.add(id(t))
                    os.makedirs(records, exist_ok=True)
                    path = os.path.join(records, time.strftime("%Y%m%d_%H%M%S_") + t.name.replace(" ", "_") + ".jsonl")
                    with open(path, "w") as f:
                        f.write(t.record())
                    print(f"{t.name}: {t.state}, {len(t.results)} games, saved as {path}", flush=True)
                if (t.ended and now - t.ended > 6 * 3600) or (t.state == "waiting" and now - t.touched > 24 * 3600):
                    del TABLES[key]
            LOCK.notify_all()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"                       # keeps connections open: a new one for each poll would halve the speed
    timeout = 120
    disable_nagle_algorithm = True                      # and these two save 40 ms a call: one write, sent at once
    wbufsize = -1
    key = None

    def log_message(self, *a):
        pass

    def reply(self, code, data, kind="application/json"):
        raw = data.encode() if isinstance(data, str) else json.dumps(data, separators=(",", ":")).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        if len(raw) > 1000 and "gzip" in self.headers.get("Accept-Encoding", ""):
            raw = gzip.compress(raw, 1)
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def run(self, work):
        try:
            self.reply(200, *work())
        except Refused as e:
            self.reply(e.code, {"error": str(e)})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            traceback.print_exc()
            self.reply(500, {"error": "server error"})

    def do_GET(self):
        path = self.path.split("?")[0].strip("/")
        parts = [p.replace("%20", " ") for p in path.split("/")]
        if parts[0] == "matches":
            parts[0] = "tables"

        def work():
            if path == "":
                return (HELP,)
            if path == "map":
                return (map_json(),)
            with LOCK:
                if parts == ["tables"]:
                    return ({path: [t.status() for t in TABLES.values()]},)
                if parts[0] == "tables" and len(parts) == 2:
                    return (find(parts[1]).status(),)
                if parts[0] == "tables" and len(parts) == 3 and parts[2] == "record":
                    return (find(parts[1]).record(), "application/x-ndjson")
            raise Refused("no such page", 404)
        self.run(work)

    def do_POST(self):
        def work():
            try:
                size = int(self.headers.get("Content-Length", ""))
            except ValueError:
                size = -1
            if not 0 <= size <= MAX_BODY:
                self.close_connection = True
                raise Refused("send a Content-Length of at most 8 MB", 413)
            raw = self.rfile.read(size)
            try:
                if self.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read(MAX_BODY + 1)
                    if len(raw) > MAX_BODY:
                        raise ValueError
                body = json.loads(raw)
                if not isinstance(body, dict):
                    raise ValueError
            except (ValueError, OSError, EOFError, RecursionError):
                raise Refused("the body must be a JSON object") from None
            path = self.path.split("?")[0].rstrip("/")
            if path in ("/challenge", "/tables", "/join") and self.key and not secrets.compare_digest(str(body.get("key", "")).encode(), self.key.encode()):
                raise Refused('this server needs its "key"', 403)
            call = {"/challenge": challenge, "/tables": open_table, "/join": join, "/poll": poll}.get(path)
            if call is None:
                raise Refused("no such call", 404)
            with LOCK:
                return (call(body),)
        self.run(work)


def serve(port, host="127.0.0.1", key=None, records="records", house=None):
    TABLES.clear()
    HOUSE["file"] = house
    threading.Thread(target=clock, args=(records,), daemon=True).start()
    ThreadingHTTPServer.daemon_threads = True
    handler = type("KeyedHandler", (Handler,), {"key": key})
    return ThreadingHTTPServer((host, port), handler)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--host", default="127.0.0.1", help="use 0.0.0.0 to accept players on your own network directly")
    ap.add_argument("--key", default=os.environ.get("RISKARENA_KEY"), help="shared word needed to play")
    ap.add_argument("--records", default="records", help="folder for finished matches")
    ap.add_argument("--house", default="HOUSE.txt", help="file naming the house player: a built-in name or a Python file")
    a = ap.parse_args()
    s = serve(a.port, a.host, a.key, a.records, a.house)
    print("the house plays:", house_player()[0], flush=True)
    print(f"listening on http://{a.host}:{a.port}" + (" (key needed)" if a.key else " (no key: anyone who can reach it may join)"), flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
