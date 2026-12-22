#!/usr/bin/env python3
"""Always-live HTTP server for the Continuous 5,000 CHF Trading Swarm Dashboard (port 8765)."""
import json
import os
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DASH_DIR = Path(__file__).resolve().parent
ROOT_DIR = DASH_DIR.parent
if str(ROOT_DIR / "engine") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "engine"))

from live_tracker import run_full_cycle

_LOCK = threading.Lock()
_CACHE = {"ts": 0.0, "book": None, "prices": None, "journal": None}


def _get_snapshot():
    """Return consistent (book, prices, journal) tuple; read-only (allow_hunt=False) and thread-safe!"""
    with _LOCK:
        now = time.time()
        if not _CACHE["prices"] or (now - _CACHE["ts"] >= 20.0):
            book, snap, journal, _ = run_full_cycle(
                source_label="live_localhost_proxy",
                force_scan=False,
                persist=False,
                allow_hunt=False,
            )
            _CACHE["ts"] = time.time()
            _CACHE["book"] = book
            _CACHE["prices"] = snap
            _CACHE["journal"] = journal
        return _CACHE["book"], _CACHE["prices"], _CACHE["journal"]


class SwarmHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DASH_DIR), **kwargs)

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        if self.path.startswith("/api/live-prices") or self.path.startswith("/api/trade-journal") or self.path.startswith("/api/trade-book"):
            book, prices, journal = _get_snapshot()
            if self.path.startswith("/api/trade-journal"):
                data_obj = journal
            elif self.path.startswith("/api/trade-book"):
                data_obj = book
            else:
                data_obj = prices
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
        return


def main():
    port = int(os.environ.get("PORT", "8765"))
    srv = ThreadingHTTPServer(("127.0.0.1", port), SwarmHandler)
    print(f"Always-live Continuous Swarm Dashboard running at http://127.0.0.1:{port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
