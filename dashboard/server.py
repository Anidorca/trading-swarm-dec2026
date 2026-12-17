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
from trade_journal import update_trade_journal

_CACHE = {"ts": 0.0, "payload": None, "raw_bars": None, "journal": None}


def get_live_prices():
    now = time.time()
    if _CACHE["payload"] and (now - _CACHE["ts"] < 15.0):
        return _CACHE["payload"]
    payload, raw_bars = compute_live_snapshot("live_localhost_proxy", return_raw_bars=True)
    _CACHE["ts"] = now
    _CACHE["payload"] = payload
    _CACHE["raw_bars"] = raw_bars
    _CACHE["journal"] = None
    return payload


def get_trade_journal():
    prices = get_live_prices()
    if _CACHE["journal"] is None:
        _CACHE["journal"] = update_trade_journal(prices, raw_bars=_CACHE["raw_bars"], persist=False)
    return _CACHE["journal"]


class SwarmHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DASH_DIR), **kwargs)

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        if self.path.startswith("/api/live-prices") or self.path.startswith("/api/trade-journal"):
            data_obj = get_trade_journal() if self.path.startswith("/api/trade-journal") else get_live_prices()
            data = json.dumps(data_obj).encode("utf-8")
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
