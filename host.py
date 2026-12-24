"""Everything a host needs in one window: the match server and a public web address (a free Cloudflare quick tunnel).

    python host.py            (start_server.bat does this on Windows)

Needs cloudflared in this folder or on the PATH; without it the server runs on this machine only. The address is saved in
ADDRESS.txt and changes every time the tunnel starts. The key friends need is in KEY.txt: one is made up the first time, and
you can edit it. Close the window to stop everything.
"""
import argparse
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time

from riskarena import server

HERE = os.path.dirname(os.path.abspath(__file__))
path = lambda name: os.path.join(HERE, name)


def say(text):
    print(text, flush=True)
    with open(path("host.log"), "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")


def write(name, text):
    with open(path(name), "w", encoding="utf-8") as f:
        f.write(text + "\n")


def get_key():
    try:
        with open(path("KEY.txt"), encoding="utf-8") as f:
            key = f.read().strip()
    except FileNotFoundError:
        key = ""
    if not key:
        key = secrets.token_hex(5)
        write("KEY.txt", key)
    return key


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--no-tunnel", action="store_true")
    a = ap.parse_args()
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", a.port)) == 0:
            sys.exit(f"Something is already running on port {a.port}: the server is probably open in another window.")
    write("ADDRESS.txt", "starting...")
    key = get_key()
    s = server.serve(a.port, key=key, records=path("records"))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    say(f"server running on http://localhost:{a.port}")
    exe = next((p for p in (path("cloudflared.exe"), path("cloudflared")) if os.path.exists(p)), None) or shutil.which("cloudflared")
    tunnel = None
    try:
        if a.no_tunnel or not exe:
            write("ADDRESS.txt", f"http://localhost:{a.port}")
            say("no public address" + ("" if a.no_tunnel else ": cloudflared was not found") + ". Leave this window open.")
            while True:
                time.sleep(3600)
        while True:
            tunnel = subprocess.Popen([exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{a.port}"],
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
            for line in tunnel.stdout:
                m = re.search(r"https://[a-z0-9]+(?:-[a-z0-9]+)+\.trycloudflare\.com", line)
                if m:
                    write("ADDRESS.txt", m.group(0))
                    say(f"public address: {m.group(0)}")
                    print("\n" + "=" * 78 + f"\n  Send your friends:\n\n      address  {m.group(0)}\n      key      {key}\n\n"
                          "  The address changes every time this starts. Leave this window open.\n" + "=" * 78 + "\n", flush=True)
                elif " ERR " in line:
                    say(line.rstrip()[:200])
            write("ADDRESS.txt", "reconnecting...")
            say("the tunnel stopped; opening a new one in 10 seconds (the address will change)")
            time.sleep(10)
    except KeyboardInterrupt:
        pass
    finally:
        if tunnel:
            tunnel.terminate()


if __name__ == "__main__":
    main()
