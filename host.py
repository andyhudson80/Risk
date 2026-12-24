"""Everything a host needs in one window: the match server and a public web address (a free Cloudflare quick tunnel).

    python host.py            (start_server.bat does this on Windows)

    KEY.txt      what players need to get in; made up the first time, and yours to edit (then restart)
    HOUSE.txt    who the house plays: steady, bold, cautious, random, or a Python file with decide(decision) -> action
                 (read when each match starts, so no restart is needed)
    ADDRESS.txt  the public address; it changes only when the tunnel starts again
    RESTART      create this file to restart the server alone, once no match is running. The address stays the same

If the server or the tunnel stops, it is started again. Close the window to stop everything.
Needs cloudflared in this folder or on the PATH; without it the server runs on this machine only.
"""
import argparse
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))


def path(name):
    return os.path.join(HERE, name)


def say(text):
    print(text, flush=True)
    with open(path("host.log"), "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")


def write(name, text):
    with open(path(name), "w", encoding="utf-8") as f:
        f.write(text + "\n")


def read_or_make(name, default):
    text = ""
    if os.path.exists(path(name)):
        with open(path(name), encoding="utf-8-sig") as f:
            text = f.read().strip()
    if not text:
        write(name, default)
    return text or default


def echo(process, seen=None):
    """Copy a child's output to the window and the log, or hand each line to `seen`."""
    def run():
        for line in process.stdout:
            (seen or say)(line.rstrip())
    threading.Thread(target=run, daemon=True).start()
    return process


def playing(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/matches", timeout=10) as r:
            return any(m["state"] == "playing" for m in json.load(r)["matches"])
    except (OSError, ValueError):
        return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--no-tunnel", action="store_true")
    a = ap.parse_args()
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", a.port)) == 0:
            sys.exit(f"Something is already running on port {a.port}: the server is probably open in another window.")
    key = read_or_make("KEY.txt", secrets.token_hex(5))
    read_or_make("HOUSE.txt", "steady")
    write("ADDRESS.txt", "starting...")
    exe = next((p for p in (path("cloudflared.exe"), path("cloudflared")) if os.path.exists(p)), None) or shutil.which("cloudflared")
    pipe = dict(stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", cwd=HERE)

    def start_server():
        return echo(subprocess.Popen([sys.executable, "-u", "-m", "riskarena.server", "--port", str(a.port), "--house", path("HOUSE.txt"),
                                      "--records", path("records")], env={**os.environ, "RISKARENA_KEY": key}, **pipe))

    def tunnel_line(line):
        m = re.search(r"https://[a-z0-9]+(?:-[a-z0-9]+)+\.trycloudflare\.com", line)
        if m:
            write("ADDRESS.txt", m.group(0))
            say(f"public address: {m.group(0)}")
            print("\n" + "=" * 78 + f"\n  Send your friends:\n\n      address  {m.group(0)}\n      key      {key}\n\n"
                  "  Leave this window open.\n" + "=" * 78 + "\n", flush=True)
        elif " ERR " in line:
            say(line[:200])

    def start_tunnel():
        return echo(subprocess.Popen([exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{a.port}"], **pipe), tunnel_line)

    server, tunnel = start_server(), None
    try:
        if a.no_tunnel or not exe:
            write("ADDRESS.txt", f"http://localhost:{a.port}")
            say("no public address" + ("" if a.no_tunnel else ": cloudflared was not found") + ". Leave this window open.")
        else:
            tunnel = start_tunnel()
        while True:
            time.sleep(2)
            if os.path.exists(path("RESTART")) and not playing(a.port):
                os.remove(path("RESTART"))
                say("restarting the server")
                server.terminate()
                server.wait()
                server = start_server()
            elif server.poll() is not None:
                say("the server stopped; starting it again in 5 seconds")
                time.sleep(5)
                server = start_server()
            if tunnel and tunnel.poll() is not None:
                write("ADDRESS.txt", "reconnecting...")
                say("the tunnel stopped; opening a new one in 10 seconds (the address will change)")
                time.sleep(10)
                tunnel = start_tunnel()
    except KeyboardInterrupt:
        pass
    finally:
        for p in (server, tunnel):
            if p and p.poll() is None:
                p.terminate()


if __name__ == "__main__":
    main()
