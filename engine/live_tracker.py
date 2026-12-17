#!/usr/bin/env python3
"""Shared live market & intraday equity-curve tracker for local server and GitHub Actions."""
import json
import ssl
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SSL_CTX = ssl.create_default_context()
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
CET = timezone(timedelta(hours=1))

ACTIVE_YAHOO = {"BZ=F", "NG=F", "USDCHF=X", "USDJPY=X"}
WATCH_YAHOO = [
    "BZ=F", "NG=F", "USDCHF=X", "USDJPY=X", "EURUSD=X",
    "GC=F", "SI=F", "CL=F", "^GSPC", "^NDX", "^VIX", "NVDA", "SMH",
]
WATCH_BINANCE = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "TAOUSDT"]


def fetch_json(url: str, timeout: int = 10):
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
            return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception:
        return None


def fetch_yahoo_intraday(sym: str, rng: str = "2d"):
    enc = urllib.parse.quote(sym, safe="")
    data = fetch_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{enc}?range={rng}&interval=5m", timeout=9)
    try:
        res = data["chart"]["result"][0]
        meta = res["meta"]
        px = meta.get("regularMarketPrice")
        prev = meta.get("chartPreviousClose")
        chg = ((px - prev) / prev * 100.0) if (px and prev) else None
        ts = res.get("timestamp") or []
        q = (res.get("indicators") or {}).get("quote", [{}])[0]
        bars = []
        closes = q.get("close") or []
        highs = q.get("high") or []
        lows = q.get("low") or []
        for i, t in enumerate(ts):
            c = closes[i] if i < len(closes) else None
            if c is None:
                continue
            bars.append({
                "ts": int(t),
                "close": float(c),
                "high": float(highs[i] if i < len(highs) and highs[i] is not None else c),
                "low": float(lows[i] if i < len(lows) and lows[i] is not None else c),
            })
        return sym, float(px) if px is not None else None, round(chg, 3) if chg is not None else None, bars
    except Exception:
        return sym, None, None, []


def compute_live_snapshot(source_label: str = "live_localhost_proxy", return_raw_bars: bool = False):
    portfolio = json.loads((ROOT / "data" / "final_portfolio.json").read_text())
    trades = portfolio["active_virtual_trades"]
    placed_ts = int(datetime.fromisoformat(portfolio["generated_utc"]).timestamp())

    prices = {}
    changes_pct = {}
    bars_by_sym = {}

    with ThreadPoolExecutor(max_workers=10) as ex:
        y_res = list(ex.map(lambda s: fetch_yahoo_intraday(s, "7d" if s in ACTIVE_YAHOO else "2d"), WATCH_YAHOO))
        fx_fut = ex.submit(fetch_json, "https://api.frankfurter.dev/v1/latest?base=CHF&symbols=USD,EUR,GBP,JPY,AUD,CAD", 8)
        b_url = "https://api.binance.com/api/v3/ticker/24hr?symbols=" + urllib.parse.quote(json.dumps(WATCH_BINANCE).replace(" ", ""))
        bin_fut = ex.submit(fetch_json, b_url, 8)

        for sym, px, chg, bars in y_res:
            if px is not None:
                prices[sym] = px
            if chg is not None:
                changes_pct[sym] = chg
            if bars:
                bars_by_sym[sym] = bars

        fx_data = fx_fut.result() or {}
        fx_rates = fx_data.get("rates") or {}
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

    # Build per-trade intraday analytics & synchronized 5m equity curve since placement
    per_trade_intraday = {}
    all_ts = set()
    since_bars = {}

    for t in trades:
        sym = t["ticker"]
        raw_bars = [b for b in bars_by_sym.get(sym, []) if b["ts"] >= placed_ts]
        since_bars[sym] = raw_bars
        for b in raw_bars:
            # Bucket to 5-min grid (300s) so cross-asset clocks align cleanly
            all_ts.add((b["ts"] // 300) * 300)

        hi = max((b["high"] for b in raw_bars), default=prices.get(sym, t["entry_price"]))
        lo = min((b["low"] for b in raw_bars), default=prices.get(sym, t["entry_price"]))
        cur = prices.get(sym, t["entry_price"])
        hi = max(hi, cur)
        lo = min(lo, cur)
        sl_hit = bool(lo <= t["stop_loss_price"]) if t["direction"] == "LONG" else bool(hi >= t["stop_loss_price"])
        tp1_hit = bool(hi >= t["tp1_price"]) if t["direction"] == "LONG" else bool(lo <= t["tp1_price"])
        spark_src = raw_bars[-36:] if len(raw_bars) > 36 else raw_bars
        per_trade_intraday[sym] = {
            "low_since_entry": round(lo, 5),
            "high_since_entry": round(hi, 5),
            "sl_hit": sl_hit,
            "tp1_hit": tp1_hit,
            "bars_count": len(raw_bars),
            "sparkline": [round(b["close"], 5) for b in spark_src] + [round(cur, 5)],
        }

    # Build synchronized 5m equity history starting at exact placement 5000.00 CHF
    sorted_buckets = sorted(all_ts)
    last_px = {t["ticker"]: float(t["entry_price"]) for t in trades}
    bucket_maps = {}
    for t in trades:
        sym = t["ticker"]
        bm = {}
        for b in since_bars.get(sym, []):
            bm[(b["ts"] // 300) * 300] = b["close"]
        bucket_maps[sym] = bm

    placed_dt_utc = datetime.fromtimestamp(placed_ts, tz=timezone.utc)
    equity_history = [{
        "t_utc": placed_dt_utc.isoformat(),
        "t_cet": placed_dt_utc.astimezone(CET).strftime("%d %b %H:%M"),
        "equity_chf": 5000.0,
        "pnl_chf": 0.0,
    }]

    for b_ts in sorted_buckets:
        pnl_sum = 0.0
        for t in trades:
            sym = t["ticker"]
            if b_ts in bucket_maps[sym]:
                last_px[sym] = bucket_maps[sym][b_ts]
            sign = 1.0 if t["direction"] == "LONG" else -1.0
            roe = max(-99.5, ((last_px[sym] - t["entry_price"]) / t["entry_price"]) * 100.0 * sign * t["leverage"])
            pnl_sum += t["allocation_chf"] * roe / 100.0
        dt_utc = datetime.fromtimestamp(b_ts, tz=timezone.utc)
        equity_history.append({
            "t_utc": dt_utc.isoformat(),
            "t_cet": dt_utc.astimezone(CET).strftime("%d %b %H:%M"),
            "equity_chf": round(5000.0 + pnl_sum, 2),
            "pnl_chf": round(pnl_sum, 2),
        })

    # Append exact current live regularMarketPrice final point
    now_utc = datetime.now(timezone.utc)
    live_pnl = 0.0
    for t in trades:
        sym = t["ticker"]
        cur = float(prices.get(sym, last_px[sym]))
        sign = 1.0 if t["direction"] == "LONG" else -1.0
        roe = max(-99.5, ((cur - t["entry_price"]) / t["entry_price"]) * 100.0 * sign * t["leverage"])
        live_pnl += t["allocation_chf"] * roe / 100.0

    equity_history.append({
        "t_utc": now_utc.isoformat(),
        "t_cet": now_utc.astimezone(CET).strftime("%d %b %H:%M"),
        "equity_chf": round(5000.0 + live_pnl, 2),
        "pnl_chf": round(live_pnl, 2),
    })

    # Thin slightly if >120 points while keeping first and last exact
    if len(equity_history) > 120:
        step = max(1, len(equity_history) // 100)
        equity_history = [equity_history[0]] + equity_history[1:-1:step] + [equity_history[-1]]

    snap = {
        "updated_utc": now_utc.isoformat(),
        "source": source_label,
        "fx_chf": fx_rates,
        "prices": prices,
        "changes_pct": changes_pct,
        "per_trade_intraday": per_trade_intraday,
        "equity_history": equity_history,
    }
    if return_raw_bars:
        return snap, since_bars
    return snap


if __name__ == "__main__":
    from trade_journal import is_current_half_hour_fresh, update_trade_journal

    if "--check-fresh" in sys.argv:
        fresh, slot_key = is_current_half_hour_fresh()
        print(f"FRESH={'true' if fresh else 'false'} SLOT={slot_key}")
        raise SystemExit(0 if fresh else 10)

    snap, raw_bars = compute_live_snapshot("github_actions_cron", return_raw_bars=True)
    json_str = json.dumps(snap, indent=2)
    js_str = "window.LIVE_PRICES_DATA = " + json.dumps(snap) + ";\n"
    for rel in ["dashboard/live_prices.json", "docs/live_prices.json"]:
        p = ROOT / rel
        if p.parent.exists():
            p.write_text(json_str)
    for rel in ["dashboard/live_prices.js", "docs/live_prices.js"]:
        p = ROOT / rel
        if p.parent.exists():
            p.write_text(js_str)
    journal = update_trade_journal(snap, raw_bars=raw_bars, persist=True)
    print(f"Updated live_prices.json & live_prices.js: {len(snap['prices'])} tickers, {len(snap['equity_history'])} equity points, latest={snap['equity_history'][-1]}")
    print(f"Updated trade_journal: {len(journal['timeline_notes'])} notes, slot={journal['last_checkpoint_slot']}, eq={journal['live_equity_chf']} CHF")
