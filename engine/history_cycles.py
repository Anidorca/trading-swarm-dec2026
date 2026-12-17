#!/usr/bin/env python3
"""Historical 5-year Dec 17-24 seasonality, BTC Extreme Fear backtest, Qlib/Turtle/Connors quant signals & legendary triggers."""
import json
import math
import ssl
import statistics
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

BASE = Path("/Users/anid/.t3/projects/private/trading-swarm")
SSL_CTX = ssl.create_default_context()
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}

CORE_YAHOO_5Y = [
    "^GSPC", "^NDX", "^RUT", "^VIX", "^SSMI", "^GDAXI", "^N225", "^TNX",
    "DX-Y.NYB", "USDJPY=X", "EURUSD=X", "USDCHF=X", "AUDJPY=X",
    "GC=F", "SI=F", "HG=F", "CL=F", "BZ=F", "NG=F",
    "NVDA", "SMH", "TSLA", "PLTR", "MSTR", "COIN", "LMT", "XBI", "TLT",
]

CORE_BINANCE_KLINES = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "DOGEUSDT", "XRPUSDT", "PEPEUSDT", "SUIUSDT", "AVAXUSDT", "TAOUSDT"]


def fetch_json(url: str, timeout: int = 15):
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
            return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception as e:
        return {"_error": str(e)}


def fetch_yahoo_5y(sym: str):
    enc = urllib.parse.quote(sym, safe="")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{enc}?range=5y&interval=1d"
    data = fetch_json(url)
    try:
        res = data["chart"]["result"][0]
        ts = res["timestamp"]
        q = res["indicators"]["quote"][0]
        rows = []
        for i, t in enumerate(ts):
            c = q["close"][i]
            h = q["high"][i]
            l = q["low"][i]
            o = q["open"][i]
            if c is None or h is None or l is None:
                continue
            dt = datetime.fromtimestamp(t, tz=timezone.utc).strftime("%Y-%m-%d")
            rows.append({"date": dt, "open": float(o or c), "high": float(h), "low": float(l), "close": float(c)})
        return sym, rows
    except Exception:
        return sym, []


def fetch_binance_klines(sym: str):
    url = f"https://api.binance.com/api/v3/klines?symbol={sym}&interval=1d&limit=1000"
    data = fetch_json(url)
    if not isinstance(data, list):
        return sym, []
    rows = []
    for k in data:
        dt = datetime.fromtimestamp(k[0] / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")
        rows.append({
            "date": dt,
            "open": float(k[1]),
            "high": float(k[2]),
            "low": float(k[3]),
            "close": float(k[4]),
            "quote_vol": float(k[7]),
        })
    return sym, rows


def wilder_rsi(closes, period: int):
    if len(closes) < period + 2:
        return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    avg_g = sum(gains[:period]) / period
    avg_l = sum(losses[:period]) / period
    for i in range(period, len(gains)):
        avg_g = (avg_g * (period - 1) + gains[i]) / period
        avg_l = (avg_l * (period - 1) + losses[i]) / period
    if avg_l == 0:
        return 100.0
    rs = avg_g / avg_l
    return round(100.0 - (100.0 / (1.0 + rs)), 2)


def compute_indicators(rows):
    if len(rows) < 30:
        return {}
    closes = [r["close"] for r in rows]
    highs = [r["high"] for r in rows]
    lows = [r["low"] for r in rows]
    cur = closes[-1]

    # True Ranges & ATR(14)
    trs = []
    for i in range(1, len(rows)):
        tr = max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        trs.append(tr)
    atr14 = sum(trs[-14:]) / min(14, len(trs))
    atr_pct = (atr14 / cur * 100.0) if cur else 0.0

    # SMAs & Z-scores
    def sma(n):
        return sum(closes[-n:]) / n if len(closes) >= n else None

    sma20 = sma(20)
    sma50 = sma(50)
    sma200 = sma(200)
    std20 = statistics.pstdev(closes[-20:]) if len(closes) >= 20 else 1e-9
    z20 = ((cur - sma20) / std20) if (sma20 and std20 > 0) else 0.0
    bb_upper = (sma20 + 2 * std20) if sma20 else cur
    bb_lower = (sma20 - 2 * std20) if sma20 else cur
    bb_pct_b = ((cur - bb_lower) / (bb_upper - bb_lower)) if (bb_upper != bb_lower) else 0.5

    # Donchian 20d (excluding today for breakout test)
    dc20_hi = max(highs[-21:-1]) if len(highs) >= 21 else max(highs[:-1])
    dc20_lo = min(lows[-21:-1]) if len(lows) >= 21 else min(lows[:-1])

    # Daily log/pct returns for realized vol compression
    rets = [(closes[i] - closes[i - 1]) / closes[i - 1] for i in range(1, len(closes)) if closes[i - 1] > 0]
    vol7 = (statistics.pstdev(rets[-7:]) * math.sqrt(252) * 100.0) if len(rets) >= 7 else None
    vol30 = (statistics.pstdev(rets[-30:]) * math.sqrt(252) * 100.0) if len(rets) >= 30 else None
    vol_comp = (vol7 / vol30) if (vol7 is not None and vol30 and vol30 > 0) else None

    roc5 = ((cur - closes[-6]) / closes[-6] * 100.0) if len(closes) >= 6 and closes[-6] else None
    roc20 = ((cur - closes[-21]) / closes[-21] * 100.0) if len(closes) >= 21 and closes[-21] else None

    rsi2 = wilder_rsi(closes[-30:], 2)
    rsi14 = wilder_rsi(closes[-60:], 14)

    # Dec 17-24 Seasonality (2021-2025)
    yearly = []
    date_idx = {r["date"]: i for i, r in enumerate(rows)}
    for yr in [2021, 2022, 2023, 2024, 2025]:
        # find first row >= yr-12-17 and first row >= yr-12-24 (or closest <= yr-12-26)
        start_i = next((i for i, r in enumerate(rows) if r["date"] >= f"{yr}-12-17" and r["date"] <= f"{yr}-12-20"), None)
        end_i = next((i for i, r in enumerate(rows) if r["date"] >= f"{yr}-12-24" and r["date"] <= f"{yr}-12-27"), None)
        if start_i is not None and end_i is not None and end_i > start_i:
            ret = (rows[end_i]["close"] - rows[start_i]["close"]) / rows[start_i]["close"] * 100.0
            yearly.append({"year": yr, "start_date": rows[start_i]["date"], "end_date": rows[end_i]["date"], "ret_pct": round(ret, 2)})

    seasonal = {}
    if yearly:
        vals = [y["ret_pct"] for y in yearly]
        wins = sum(1 for v in vals if v > 0)
        seasonal = {
            "years": len(vals),
            "avg_ret_pct": round(sum(vals) / len(vals), 2),
            "median_ret_pct": round(statistics.median(vals), 2),
            "win_rate_pct": round(wins / len(vals) * 100.0, 1),
            "best_pct": round(max(vals), 2),
            "worst_pct": round(min(vals), 2),
            "yearly": yearly,
        }

    # Legendary Playbook Triggers
    triggers = []
    if rsi2 is not None and rsi2 < 15:
        triggers.append(f"L08 Connors RSI(2) Extreme Panic ({rsi2})")
    if rsi2 is not None and rsi2 > 88:
        triggers.append(f"L04/L08 Overbought Exhaustion (RSI2={rsi2})")
    if cur >= dc20_hi:
        triggers.append("L05 Turtle 20d Donchian LONG Breakout")
    elif cur <= dc20_lo:
        triggers.append("L05 Turtle 20d Donchian SHORT Breakdown")
    if abs(z20) >= 1.6:
        triggers.append(f"L02 Simons Stat-Arb Z-Score Stretch ({round(z20,2)}σ)")
    if vol_comp is not None and vol_comp < 0.72:
        triggers.append(f"L05/Qlib Volatility Squeeze (7d/30d={round(vol_comp,2)})")
    if seasonal and seasonal.get("years", 0) >= 3 and (seasonal["win_rate_pct"] >= 75 or seasonal["win_rate_pct"] <= 25):
        triggers.append(f"L02 Dec 17-24 Seasonality ({seasonal['win_rate_pct']}% win, avg {seasonal['avg_ret_pct']}%)")

    # Composite 1-7d Quant Score (directional edge intensity 0-100)
    score = 50.0
    if rsi2 is not None and rsi2 < 15:
        score += 18
    if abs(z20) >= 1.5:
        score += 12
    if cur >= dc20_hi or cur <= dc20_lo:
        score += 14
    if vol_comp is not None and vol_comp < 0.75:
        score += 10
    if seasonal and (seasonal.get("win_rate_pct", 50) >= 75 or seasonal.get("win_rate_pct", 50) <= 25):
        score += 10

    return {
        "last_date": rows[-1]["date"],
        "price": round(cur, 6),
        "roc_5d_pct": round(roc5, 2) if roc5 is not None else None,
        "roc_20d_pct": round(roc20, 2) if roc20 is not None else None,
        "rsi2": rsi2,
        "rsi14": rsi14,
        "atr14": round(atr14, 6),
        "atr14_pct": round(atr_pct, 2),
        "zscore_20d": round(z20, 2),
        "bb_pct_b": round(bb_pct_b, 2),
        "sma20": round(sma20, 6) if sma20 else None,
        "sma50": round(sma50, 6) if sma50 else None,
        "sma200": round(sma200, 6) if sma200 else None,
        "dist_sma50_pct": round((cur - sma50) / sma50 * 100.0, 2) if sma50 else None,
        "dist_sma200_pct": round((cur - sma200) / sma200 * 100.0, 2) if sma200 else None,
        "donchian_20_high": round(dc20_hi, 6),
        "donchian_20_low": round(dc20_lo, 6),
        "vol7_ann_pct": round(vol7, 1) if vol7 is not None else None,
        "vol30_ann_pct": round(vol30, 1) if vol30 is not None else None,
        "vol_compression_7v30": round(vol_comp, 2) if vol_comp is not None else None,
        "seasonality_dec17_24": seasonal,
        "legendary_triggers": triggers,
        "quant_opportunity_score": min(99, round(score, 1)),
    }


def backtest_btc_extreme_fear(btc_rows, fng_history):
    if not btc_rows or not fng_history:
        return {}
    btc_by_date = {r["date"]: r["close"] for r in btc_rows}
    dates_sorted = sorted(btc_by_date.keys())
    idx_map = {d: i for i, d in enumerate(dates_sorted)}

    res = {}
    for thresh in [10, 15, 20]:
        hits_1d, hits_3d, hits_7d = [], [], []
        seen_dates = set()
        for row in fng_history:
            try:
                val = int(row["value"])
                dt = datetime.fromtimestamp(int(row["timestamp"]), tz=timezone.utc).strftime("%Y-%m-%d")
            except Exception:
                continue
            if val <= thresh and dt in idx_map and dt not in seen_dates:
                seen_dates.add(dt)
                i = idx_map[dt]
                p0 = btc_by_date[dates_sorted[i]]
                if i + 1 < len(dates_sorted):
                    hits_1d.append((btc_by_date[dates_sorted[i + 1]] - p0) / p0 * 100.0)
                if i + 3 < len(dates_sorted):
                    hits_3d.append((btc_by_date[dates_sorted[i + 3]] - p0) / p0 * 100.0)
                if i + 7 < len(dates_sorted):
                    hits_7d.append((btc_by_date[dates_sorted[i + 7]] - p0) / p0 * 100.0)

        def summarize(arr):
            if not arr:
                return {}
            return {
                "samples": len(arr),
                "win_rate_pct": round(sum(1 for x in arr if x > 0) / len(arr) * 100.0, 1),
                "avg_pct": round(sum(arr) / len(arr), 2),
                "median_pct": round(statistics.median(arr), 2),
                "best_pct": round(max(arr), 2),
                "worst_pct": round(min(arr), 2),
            }

        res[f"fng_le_{thresh}"] = {
            "1d_forward": summarize(hits_1d),
            "3d_forward": summarize(hits_3d),
            "7d_forward": summarize(hits_7d),
        }
    return res


def main():
    live = json.loads((BASE / "data" / "live_snapshot.json").read_text())
    yahoo_hist = {}
    binance_hist = {}

    with ThreadPoolExecutor(max_workers=10) as ex:
        yfuts = {ex.submit(fetch_yahoo_5y, s): s for s in CORE_YAHOO_5Y}
        bfuts = {ex.submit(fetch_binance_klines, s): s for s in CORE_BINANCE_KLINES}
        for f in as_completed(yfuts):
            s, rows = f.result()
            yahoo_hist[s] = rows
        for f in as_completed(bfuts):
            s, rows = f.result()
            binance_hist[s] = rows

    assets = {}
    for sym, rows in yahoo_hist.items():
        if rows:
            assets[sym] = compute_indicators(rows)
    for sym, rows in binance_hist.items():
        if rows:
            assets[sym] = compute_indicators(rows)

    # BTC Extreme Fear Backtest
    fng_hist = live.get("fear_and_greed", {}).get("history", [])
    btc_fng_bt = backtest_btc_extreme_fear(binance_hist.get("BTCUSDT", []), fng_hist)

    # Cross-Asset Ratios
    def get_p(k):
        return (assets.get(k) or {}).get("price")

    gold = get_p("GC=F")
    silver = get_p("SI=F")
    btc = get_p("BTCUSDT")
    ndx = get_p("^NDX")
    spx = get_p("^GSPC")
    copper = get_p("HG=F")

    ratios = {
        "gold_silver_ratio": round(gold / silver, 2) if (gold and silver) else None,
        "btc_gold_ratio_oz": round(btc / gold, 2) if (btc and gold) else None,
        "ndx_spx_ratio": round(ndx / spx, 3) if (ndx and spx) else None,
        "copper_gold_x1000": round((copper / gold) * 1000, 3) if (copper and gold) else None,
    }

    # Perp Funding Squeeze Rankers
    perps = live.get("binance_futures", [])
    neg_funding = sorted([p for p in perps if p.get("funding_rate_8h_pct", 0) < 0], key=lambda x: x["funding_rate_8h_pct"])[:10]
    pos_funding = sorted([p for p in perps if p.get("funding_rate_8h_pct", 0) > 0], key=lambda x: x["funding_rate_8h_pct"], reverse=True)[:10]

    # Top ranked quant opportunities
    ranked = sorted(
        [{"symbol": k, **v} for k, v in assets.items() if v],
        key=lambda x: x.get("quant_opportunity_score", 0),
        reverse=True,
    )

    out = {
        "computed_utc": datetime.now(timezone.utc).isoformat(),
        "assets": assets,
        "top_quant_ranked": [{"symbol": r["symbol"], "score": r["quant_opportunity_score"], "rsi2": r["rsi2"], "z20": r["zscore_20d"], "triggers": r["legendary_triggers"], "seasonality": r["seasonality_dec17_24"]} for r in ranked[:15]],
        "btc_extreme_fear_backtest": btc_fng_bt,
        "cross_asset_ratios": ratios,
        "funding_squeeze_targets": {"most_negative_short_squeeze_fuel": neg_funding, "most_positive_overcrowded_longs": pos_funding},
    }

    out_path = BASE / "data" / "quant_signals.json"
    out_path.write_text(json.dumps(out, indent=2))
    print(f"Quant signals computed for {len(assets)} assets | BTC F&G<=10 7d avg: {btc_fng_bt.get('fng_le_10', {}).get('7d_forward')} | Gold/Silver={ratios['gold_silver_ratio']}")


if __name__ == "__main__":
    main()
