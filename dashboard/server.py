#!/usr/bin/env python3
"""Always-live HTTP server for the 5,000 CHF Trading Swarm Dashboard (port 8765)."""
import json
import os
import sys
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DASH_DIR = Path(__file__).resolve().parent
ROOT_DIR = DASH_DIR.parent
if str(ROOT_DIR / "engine") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "engine"))

from live_tracker import compute_live_snapshot

_CACHE = {"ts": 0.0, "payload": None}


def get_live_prices():
    now = time.time()
    if _CACHE["payload"] and (now - _CACHE["ts"] < 15.0):
        return _CACHE["payload"]
    payload = compute_live_snapshot("live_localhost_proxy")
    _CACHE["ts"] = now
    _CACHE["payload"] = payload
    return payload


class SwarmHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DASH_DIR), **kwargs)

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        if self.path.startswith("/api/live-prices"):
            data = json.dumps(get_live_prices()).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if self.path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def log_message(self, format, *args):
        pass


def main():
    port = int(os.environ.get("SWARM_PORT", "8765"))
    srv = ThreadingHTTPServer(("127.0.0.1", port), SwarmHandler)
    print(f"Swarm Live Dashboard listening on http://127.0.0.1:{port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
