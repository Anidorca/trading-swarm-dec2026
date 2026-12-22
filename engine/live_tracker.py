#!/usr/bin/env python3
"""Shared live market tracker, continuous trade-hunt orchestrator & equity-curve builder."""
import json
import math
import ssl
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from swarm_trader import (
    ASSET_BY_TICKER,
    BINANCE_TO_YAHOO,
    CLOSED_STATUSES,
    atomic_write_text,
    ensure_trade_book,
    is_scan_due,
    persist_trade_book,
    recompute_account_summary,
    run_trade_hunt,
)

ROOT = Path(__file__).resolve().parent.parent
SSL_CTX = ssl.create_default_context()
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}

BASE_WATCH_YAHOO = [
    "BZ=F", "NG=F", "USDCHF=X", "USDJPY=X", "EURUSD=X",
    "GC=F", "SI=F", "CL=F", "^GSPC", "^NDX", "^VIX", "NVDA", "SMH",
]
BASE_WATCH_BINANCE = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "TAOUSDT"]


def fetch_json(url: str, timeout: int = 10):
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
            return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception:
        return None


def _valid_px(val) -> Optional[float]:
    try:
        f = float(val)
        return f if (math.isfinite(f) and f > 0) else None
    except Exception:
        return None


def fetch_yahoo_intraday(sym: str, rng: str = "2d"):
    enc = urllib.parse.quote(sym, safe="")
    data = fetch_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{enc}?range={rng}&interval=5m", timeout=9)
    try:
        res = data["chart"]["result"][0]
        meta = res["meta"]
        px = _valid_px(meta.get("regularMarketPrice"))
        prev = _valid_px(meta.get("chartPreviousClose"))
        chg = ((px - prev) / prev * 100.0) if (px and prev) else None
        mkt_ts = int(float(meta.get("regularMarketTime") or 0))
        ts = res.get("timestamp") or []
        q = (res.get("indicators") or {}).get("quote", [{}])[0]
        bars = []
        opens = q.get("open") or []
        closes = q.get("close") or []
        highs = q.get("high") or []
        lows = q.get("low") or []
        for i, t in enumerate(ts):
            c = _valid_px(closes[i] if i < len(closes) else None)
            if c is None:
                continue
            o = _valid_px(opens[i] if i < len(opens) else None) or c
            h = _valid_px(highs[i] if i < len(highs) else None) or c
            l = _valid_px(lows[i] if i < len(lows) else None) or c
            bars.append({
                "ts": int(t),
                "open": o,
                "close": c,
                "high": max(h, c, o),
                "low": min(l, c, o),
            })
        if px is None and bars:
            px = bars[-1]["close"]
        if mkt_ts <= 0 and bars:
            mkt_ts = bars[-1]["ts"]
        return sym, px, round(chg, 3) if chg is not None else None, bars, mkt_ts
    except Exception:
        return sym, None, None, [], 0


def _fetch_binance_api(path_and_query: str, timeout: int = 8):
    """Try data-api.binance.vision (works on GitHub Actions US runners) first, then api.binance.com."""
    for base in ("https://data-api.binance.vision", "https://api.binance.com"):
        res = fetch_json(f"{base}{path_and_query}", timeout=timeout)
        if res is not None and not (isinstance(res, dict) and res.get("code") is not None and "msg" in res):
            return res
    return None


def fetch_crypto_intraday_5m(sym: str, limit: int = 288):
    """Fetch 5m crypto bars stamped by bar OPEN time via binance.vision -> api.binance.com -> Yahoo *-USD."""
    data = _fetch_binance_api(f"/api/v3/klines?symbol={sym}&interval=5m&limit={limit}", timeout=9)
    if isinstance(data, list) and data:
        bars = []
        for k in data:
            c = _valid_px(k[4])
            if c is None:
                continue
            o = _valid_px(k[1]) or c
            h = _valid_px(k[2]) or c
            l = _valid_px(k[3]) or c
            # Stamp by OPEN time k[0] so bars started before entry never prematurely trigger stops!
            bars.append({
                "ts": int(k[0] // 1000),
                "open": o,
                "close": c,
                "high": max(h, c, o),
                "low": min(l, c, o),
            })
        if bars:
            return sym, bars[-1]["close"], bars, int(data[-1][6] // 1000)

    y_sym = BINANCE_TO_YAHOO.get(sym)
    if y_sym:
        _, px, _, y_bars, mkt_ts = fetch_yahoo_intraday(y_sym, "2d")
        if y_bars or px is not None:
            return sym, px, y_bars, mkt_ts
    return sym, None, [], 0


def _build_per_trade_intraday(book: dict, prices: dict, bars_by_sym: dict) -> dict:
    """Compute sparklines and intraday ranges keyed by trade_id (and ticker for backward compatibility)."""
    per_trade = {}
    for t in (book.get("trades") or []):
        sym = t["ticker"]
        tid = t["trade_id"]
        placed_dt = None
        try:
            placed_dt = datetime.fromisoformat(str(t.get("placed_at_utc", "")).replace("Z", "+00:00"))
        except Exception:
            placed_dt = None
        placed_ts = int(placed_dt.timestamp()) if placed_dt else 0

        raw_bars = [b for b in bars_by_sym.get(sym, []) if b["ts"] >= placed_ts]
        cur = _valid_px(prices.get(sym)) or float(t.get("live_price") or t["entry_price"])
        hi = max((b["high"] for b in raw_bars), default=cur)
        lo = min((b["low"] for b in raw_bars), default=cur)
        hi = max(hi, cur)
        lo = min(lo, cur)
        sl_hit = bool(lo <= float(t["stop_loss_price"])) if t["direction"] == "LONG" else bool(hi >= float(t["stop_loss_price"]))
        tp1_hit = bool(hi >= float(t["tp1_price"])) if t["direction"] == "LONG" else bool(lo <= float(t["tp1_price"]))
        spark_src = raw_bars[-36:] if len(raw_bars) > 36 else raw_bars
        entry_info = {
            "low_since_entry": round(lo, 5),
            "high_since_entry": round(hi, 5),
            "sl_hit": sl_hit,
            "tp1_hit": tp1_hit,
            "bars_count": len(raw_bars),
            "sparkline": [round(b["close"], 5) for b in spark_src] + [round(cur, 5)],
        }
        per_trade[tid] = entry_info
        if t.get("status") not in CLOSED_STATUSES or sym not in per_trade:
            per_trade[sym] = entry_info
    return per_trade


def _downsample_equity_history(hist: list[dict], max_points: int = 140) -> list[dict]:
    if len(hist) <= max_points:
        return list(hist)
    step = max(1, (len(hist) - 2) // (max_points - 2))
    return [hist[0]] + hist[1:-1:step] + [hist[-1]]


def compute_live_snapshot(
    source_label: str = "live_localhost_proxy",
    return_raw_bars: bool = False,
    book: Optional[dict] = None,
):
    if book is None:
        book = ensure_trade_book()
    trades = book.get("trades") or []
    open_trades = [t for t in trades if t.get("status") not in CLOSED_STATUSES]

    open_yahoo = {t["ticker"] for t in open_trades if t.get("source", ASSET_BY_TICKER.get(t["ticker"], {}).get("source", "yahoo")) == "yahoo"}
    open_binance = {t["ticker"] for t in open_trades if t.get("source", ASSET_BY_TICKER.get(t["ticker"], {}).get("source", "yahoo")) == "binance"}

    recent_rej_yahoo = {
        r["ticker"] for r in (book.get("recent_rejected") or [])[:12]
        if ASSET_BY_TICKER.get(r["ticker"], {}).get("source", "yahoo") == "yahoo"
    }
    recent_rej_binance = {
        r["ticker"] for r in (book.get("recent_rejected") or [])[:12]
        if ASSET_BY_TICKER.get(r["ticker"], {}).get("source") == "binance"
    }

    watch_yahoo = list(dict.fromkeys(BASE_WATCH_YAHOO + sorted(open_yahoo) + sorted(recent_rej_yahoo)))
    watch_binance = list(dict.fromkeys(BASE_WATCH_BINANCE + sorted(open_binance) + sorted(recent_rej_binance)))

    prices = {}
    changes_pct = {}
    bars_by_sym = {}
    quote_timestamps = {}

    with ThreadPoolExecutor(max_workers=10) as ex:
        y_res = list(ex.map(lambda s: fetch_yahoo_intraday(s, "7d" if s in open_yahoo else "2d"), watch_yahoo))
        fx_fut = ex.submit(fetch_json, "https://api.frankfurter.dev/v1/latest?base=CHF&symbols=USD,EUR,GBP,JPY,AUD,CAD", 8)
        b_path = "/api/v3/ticker/24hr?symbols=" + urllib.parse.quote(json.dumps(watch_binance).replace(" ", ""))
        bin_fut = ex.submit(_fetch_binance_api, b_path, 8)
        bin_5m_res = list(ex.map(fetch_crypto_intraday_5m, sorted(open_binance))) if open_binance else []

        for sym, px, chg, bars, mkt_ts in y_res:
            if px is not None:
                prices[sym] = px
            if chg is not None:
                changes_pct[sym] = chg
            if bars:
                bars_by_sym[sym] = bars
            if mkt_ts:
                quote_timestamps[sym] = mkt_ts

        fx_data = fx_fut.result() or {}
        fx_rates = fx_data.get("rates") or {}
        # NOTE (M8): Keep Frankfurter daily ECB rates in fx_chf for display only — NEVER feed daily reference
        # rates into prices["USDCHF=X"] / prices["USDJPY=X"] where they could falsely trigger intraday stops!

        b_data = bin_fut.result()
        if isinstance(b_data, list):
            for row in b_data:
                s = row.get("symbol")
                lp = _valid_px(row.get("lastPrice"))
                if s and lp is not None:
                    prices[s] = lp
                    changes_pct[s] = float(row.get("priceChangePercent") or 0)
                    ct = int(row.get("closeTime") or 0) // 1000
                    if ct > 0:
                        quote_timestamps[s] = ct

        for sym, c_px, b_bars, c_ts in bin_5m_res:
            if b_bars:
                bars_by_sym[sym] = b_bars
            if c_px is not None and sym not in prices:
                prices[sym] = c_px
            if c_ts:
                quote_timestamps[sym] = max(quote_timestamps.get(sym, 0), c_ts)

        # Fallback to Yahoo *-USD for any watched crypto ticker missing from Binance
        missing_crypto = [s for s in watch_binance if s not in prices and s in BINANCE_TO_YAHOO]
        if missing_crypto:
            y_crypto = list(ex.map(lambda s: (s, fetch_yahoo_intraday(BINANCE_TO_YAHOO[s], "2d")), missing_crypto))
            for orig_sym, (_, px, chg, bars, mkt_ts) in y_crypto:
                if px is not None:
                    prices[orig_sym] = px
                if chg is not None:
                    changes_pct[orig_sym] = chg
                if bars and orig_sym not in bars_by_sym:
                    bars_by_sym[orig_sym] = bars
                if mkt_ts:
                    quote_timestamps[orig_sym] = mkt_ts

    per_trade_intraday = _build_per_trade_intraday(book, prices, bars_by_sym)
    now_utc = datetime.now(timezone.utc)
    eq_hist = _downsample_equity_history(book.get("equity_history") or [])

    snap = {
        "updated_utc": now_utc.isoformat(),
        "source": source_label,
        "fx_chf": fx_rates,
        "prices": prices,
        "changes_pct": changes_pct,
        "quote_timestamps": quote_timestamps,
        "per_trade_intraday": per_trade_intraday,
        "equity_history": eq_hist,
    }
    if return_raw_bars:
        return snap, bars_by_sym
    return snap


def run_full_cycle(
    source_label: str = "github_actions_cron",
    force_scan: bool = False,
    persist: bool = True,
    allow_hunt: bool = True,
    now_utc: Optional[datetime] = None,
):
    """Run full atomic update: live prices -> SINGLE bar replay -> optional 3h trade hunt -> lightweight note sync -> atomic persist."""
    from trade_journal import persist_trade_journal, record_hunt_in_journal, update_trade_journal

    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    book = ensure_trade_book(now_utc=now)

    # 1. Fetch live prices & 5m bars for currently open trades + watchlist
    snap, raw_bars = compute_live_snapshot(source_label, return_raw_bars=True, book=book)

    # 2. Replay bars ONCE to settle stops, trailing stops, TP3, planned exits & realized P&L
    journal = update_trade_journal(snap, raw_bars=raw_bars, persist=False, now_utc=now, book=book)

    # 3. Run continuous 3-hour trade hunt ONLY if allow_hunt=True (server.py sets allow_hunt=False!)
    if allow_hunt:
        hunt_res = run_trade_hunt(book, now_utc=now, force=force_scan)
    else:
        hunt_res = {"ran": False, "reason": "Read-only preview mode (hunts disabled)", "opened": [], "rejected": []}

    # 4. If new trades opened, attach their sparkline bars & record hunt note WITHOUT replaying bars twice!
    if hunt_res.get("opened"):
        new_yahoo = [t["ticker"] for t in hunt_res["opened"] if t.get("source") == "yahoo" and t["ticker"] not in raw_bars]
        new_binance = [t["ticker"] for t in hunt_res["opened"] if t.get("source") == "binance" and t["ticker"] not in raw_bars]
        if new_yahoo or new_binance:
            with ThreadPoolExecutor(max_workers=6) as ex:
                for sym, px, chg, bars, mkt_ts in ex.map(lambda s: fetch_yahoo_intraday(s, "2d"), new_yahoo):
                    if px is not None:
                        snap["prices"][sym] = px
                    if chg is not None:
                        snap["changes_pct"][sym] = chg
                    if bars:
                        raw_bars[sym] = bars
                    if mkt_ts:
                        snap["quote_timestamps"][sym] = mkt_ts
                for sym, c_px, b_bars, c_ts in ex.map(fetch_crypto_intraday_5m, new_binance):
                    if b_bars:
                        raw_bars[sym] = b_bars
                    if c_px is not None:
                        snap["prices"].setdefault(sym, c_px)
                    if c_ts:
                        snap["quote_timestamps"][sym] = c_ts
        for t in hunt_res["opened"]:
            snap["prices"].setdefault(t["ticker"], t["entry_price"])
        snap["per_trade_intraday"] = _build_per_trade_intraday(book, snap["prices"], raw_bars)
        journal = record_hunt_in_journal(journal, book, snap, hunt_res, now_utc=now)
    else:
        recompute_account_summary(book, now)

    # 5. Synchronize snap equity_history & per_trade_intraday cleanly from authoritative trade_book
    snap["per_trade_intraday"] = _build_per_trade_intraday(book, snap["prices"], raw_bars)
    snap["equity_history"] = _downsample_equity_history(book.get("equity_history") or [])
    snap["account"] = book["account"]

    if persist:
        persist_trade_book(book, ROOT)
        json_str = json.dumps(snap, indent=2)
        js_str = "window.LIVE_PRICES_DATA = " + json.dumps(snap) + ";\n"
        for rel in ["dashboard/live_prices.json", "docs/live_prices.json"]:
            p = ROOT / rel
            if p.parent.exists():
                atomic_write_text(p, json_str)
        for rel in ["dashboard/live_prices.js", "docs/live_prices.js"]:
            p = ROOT / rel
            if p.parent.exists():
                atomic_write_text(p, js_str)
        persist_trade_journal(journal, ROOT)

    return book, snap, journal, hunt_res


if __name__ == "__main__":
    from trade_journal import is_current_half_hour_fresh

    if "--check-fresh" in sys.argv:
        fresh, slot_key = is_current_half_hour_fresh()
        book = ensure_trade_book()
        scan_due, scan_slot, scan_reason = is_scan_due(book)
        need_run = (not fresh) or scan_due
        print(
            f"FRESH={'true' if fresh else 'false'} SLOT={slot_key} "
            f"SCAN_DUE={'true' if scan_due else 'false'} SCAN_SLOT={scan_slot} REASON={scan_reason}"
        )
        raise SystemExit(0 if not need_run else 10)

    force_scan = "--force-scan" in sys.argv
    book, snap, journal, hunt_res = run_full_cycle(
        source_label="github_actions_cron",
        force_scan=force_scan,
        persist=True,
        allow_hunt=True,
    )
    acct = book["account"]
    print(
        f"Updated continuous swarm: equity={acct['total_equity_chf']} CHF "
        f"(realized={acct['realized_pnl_chf']:+.2f}, unrealized={acct['unrealized_pnl_chf']:+.2f}, "
        f"free_cash={acct['free_cash_chf']:.2f}) | open={acct['open_count']}/{book['max_open_trades']} "
        f"closed={acct['closed_count']} | round={book['round_counter']} | hunt={hunt_res['reason']}"
    )
