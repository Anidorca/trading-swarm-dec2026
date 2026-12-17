#!/usr/bin/env python3
"""Always-live HTTP server for the 5,000 CHF Trading Swarm Dashboard (port 8765) with real-time Yahoo/Frankfurter/Binance API proxy."""
import json
import os
import ssl
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DASH_DIR = Path(__file__).resolve().parent
SSL_CTX = ssl.create_default_context()
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}

WATCH_YAHOO = ["BZ=F", "NG=F", "USDCHF=X", "USDJPY=X", "EURUSD=X", "GC=F", "SI=F", "CL=F", "^GSPC", "^NDX", "^VIX", "NVDA", "SMH"]
WATCH_BINANCE = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "TAOUSDT"]

_CACHE = {"ts": 0.0, "payload": None}


def fetch_json(url: str, timeout: int = 8):
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
            return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception:
        return None


def fetch_yahoo_spot(sym: str):
    enc = urllib.parse.quote(sym, safe="")
    data = fetch_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{enc}?range=2d&interval=5m", timeout=7)
    try:
        meta = data["chart"]["result"][0]["meta"]
        px = meta.get("regularMarketPrice")
        prev = meta.get("chartPreviousClose")
        chg = ((px - prev) / prev * 100.0) if (px and prev) else None
        return sym, float(px) if px is not None else None, round(chg, 3) if chg is not None else None
    except Exception:
        return sym, None, None


def get_live_prices():
    now = time.time()
    if _CACHE["payload"] and (now - _CACHE["ts"] < 15.0):
        return _CACHE["payload"]

    prices = {}
    changes_pct = {}

    with ThreadPoolExecutor(max_workers=8) as ex:
        y_res = list(ex.map(fetch_yahoo_spot, WATCH_YAHOO))
        fx_fut = ex.submit(fetch_json, "https://api.frankfurter.dev/v1/latest?base=CHF&symbols=USD,EUR,GBP,JPY,AUD,CAD", 7)
        bin_fut = ex.submit(fetch_json, "https://api.binance.com/api/v3/ticker/24hr?symbols=" + urllib.parse.quote(json.dumps(WATCH_BINANCE).replace(" ", "")), 7)

        for sym, px, chg in y_res:
            if px is not None:
                prices[sym] = px
            if chg is not None:
                changes_pct[sym] = chg

        fx_data = fx_fut.result() or {}
        fx_rates = fx_data.get("rates") or {}
        # Fallback cross calculation for CHF/JPY/USD if Yahoo lags on weekend/closed hours
        if fx_rates.get("USD") and "USDCHF=X" not in prices:
            prices["USDCHF=X"] = round(1.0 / float(fx_rates["USD"]), 5)
        if fx_rates.get("USD") and fx_rates.get("JPY") and "USDJPY=X" not in prices:
            prices["USDJPY=X"] = round(float(fx_rates["JPY"]) / float(fx_rates["USD"]), 3)

        b_data = bin_fut.result()
        if isinstance(b_data, list):
            for row in b_data:
                s = row.get("symbol")
                if s and row.get("lastPrice"):
                    prices[s] = float(row["lastPrice"])
                    changes_pct[s] = float(row.get("priceChangePercent") or 0)

    payload = {
        "updated_utc": datetime.now(timezone.utc).isoformat(),
        "source": "live_localhost_proxy",
        "fx_chf": fx_rates,
        "prices": prices,
        "changes_pct": changes_pct,
    }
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
