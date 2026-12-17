#!/usr/bin/env python3
"""Fetch live multi-asset snapshot across FX, Equities, Metals, Energy, Crypto, Perps, Memecoins, DeFi, Fear&Greed, and Polymarket."""
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

BASE = Path("/Users/anid/.t3/projects/private/trading-swarm")
SSL_CTX = ssl.create_default_context()
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}

YAHOO_TICKERS = [
    # Indices & Vol
    "^GSPC", "^NDX", "^RUT", "^VIX", "^SSMI", "^GDAXI", "^N225", "^HSI",
    # Rates & FX
    "^TNX", "^FVX", "DX-Y.NYB", "USDJPY=X", "EURUSD=X", "USDCHF=X", "EURCHF=X", "GBPUSD=X", "AUDJPY=X", "USDCAD=X",
    # Metals & Commodities
    "GC=F", "SI=F", "PL=F", "PA=F", "HG=F", "GLD", "SLV", "GDX", "URA", "CL=F", "BZ=F", "NG=F", "CC=F", "XLE",
    # Equities: AI/Semis, Crypto Proxies, Defense, Biotech, Rebalance & Leveraged ETPs
    "NVDA", "SMH", "AVGO", "MU", "AMD", "TSM", "TSLA", "PLTR", "MSTR", "COIN", "MARA",
    "LMT", "RTX", "NOC", "XBI", "TLT", "TQQQ", "SQQQ", "SOXL", "SOXS", "NUGT", "BOIL", "UVXY", "FXI", "EWJ",
]

BINANCE_MAJORS = [
    "BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT", "SUIUSDT",
    "AVAXUSDT", "LINKUSDT", "AAVEUSDT", "PEPEUSDT", "WIFUSDT", "BONKUSDT",
    "TAOUSDT", "RENDERUSDT", "FETUSDT", "ONDOUSDT", "ENAUSDT", "NEARUSDT",
    "ARBUSDT", "OPUSDT", "INJUSDT", "HBARUSDT", "LTCUSDT",
]


def fetch_json(url: str, timeout: int = 12):
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
            return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception as e:
        return {"_error": str(e), "_url": url}


def fetch_yahoo_one(symbol: str):
    enc = urllib.parse.quote(symbol, safe="")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{enc}?range=1mo&interval=1d"
    data = fetch_json(url, timeout=10)
    try:
        res = data["chart"]["result"][0]
        meta = res["meta"]
        q = res["indicators"]["quote"][0]
        closes = [c for c in (q.get("close") or []) if c is not None]
        highs = [h for h in (q.get("high") or []) if h is not None]
        lows = [l for l in (q.get("low") or []) if l is not None]
        price = meta.get("regularMarketPrice") or (closes[-1] if closes else None)
        prev = meta.get("chartPreviousClose") or (closes[-2] if len(closes) >= 2 else price)
        prev_day = closes[-2] if len(closes) >= 2 else prev
        chg_1d = ((price - prev_day) / prev_day * 100.0) if (price and prev_day) else None
        chg_5d = ((price - closes[-6]) / closes[-6] * 100.0) if (price and len(closes) >= 6 and closes[-6]) else None
        chg_1m = ((price - closes[0]) / closes[0] * 100.0) if (price and len(closes) >= 2 and closes[0]) else None
        return symbol, {
            "symbol": symbol,
            "price": round(float(price), 6) if price is not None else None,
            "currency": meta.get("currency"),
            "exchange": meta.get("exchangeName"),
            "chg_1d_pct": round(chg_1d, 3) if chg_1d is not None else None,
            "chg_5d_pct": round(chg_5d, 3) if chg_5d is not None else None,
            "chg_1m_pct": round(chg_1m, 3) if chg_1m is not None else None,
            "high_1m": round(max(highs), 6) if highs else None,
            "low_1m": round(min(lows), 6) if lows else None,
            "market_time": meta.get("regularMarketTime"),
        }
    except Exception:
        return symbol, {"symbol": symbol, "error": data.get("_error", "parse_failed")}


def main():
    snapshot = {
        "fetched_utc": datetime.now(timezone.utc).isoformat(),
        "fx_chf": {},
        "yahoo": {},
        "binance_spot": {"majors": {}, "top_gainers_24h": [], "top_losers_24h": []},
        "binance_futures": [],
        "coingecko": {},
        "dexscreener": {"top_boosted": [], "enriched_tokens": []},
        "defillama": {"top_chains": [], "top_protocols": []},
        "fear_and_greed": {},
        "polymarket_top": [],
        "hackernews_top": [],
    }

    # 1. Parallel Yahoo fetch
    with ThreadPoolExecutor(max_workers=10) as ex:
        futs = {ex.submit(fetch_yahoo_one, sym): sym for sym in YAHOO_TICKERS}
        for fut in as_completed(futs):
            sym, info = fut.result()
            snapshot["yahoo"][sym] = info

    # 2. Frankfurter CHF rates
    fx = fetch_json("https://api.frankfurter.dev/v1/latest?base=CHF&symbols=USD,EUR,GBP,JPY,AUD,CAD")
    snapshot["fx_chf"] = fx

    # 3. Binance Spot 24hr
    b24 = fetch_json("https://api.binance.com/api/v3/ticker/24hr", timeout=15)
    if isinstance(b24, list):
        by_sym = {x["symbol"]: x for x in b24 if "symbol" in x}
        for m in BINANCE_MAJORS:
            if m in by_sym:
                x = by_sym[m]
                snapshot["binance_spot"]["majors"][m] = {
                    "symbol": m,
                    "price": float(x["lastPrice"]),
                    "chg_24h_pct": float(x["priceChangePercent"]),
                    "high_24h": float(x["highPrice"]),
                    "low_24h": float(x["lowPrice"]),
                    "quote_vol_usd": round(float(x["quoteVolume"]), 2),
                }
        usdt = [
            {
                "symbol": x["symbol"],
                "price": float(x["lastPrice"]),
                "chg_24h_pct": float(x["priceChangePercent"]),
                "quote_vol_usd": round(float(x["quoteVolume"]), 2),
            }
            for x in b24
            if x.get("symbol", "").endswith("USDT")
            and not any(s in x["symbol"] for s in ["UPUSDT", "DOWNUSDT", "USDCUSDT", "FDUSDUSDT", "TUSDUSDT", "USDPUSDT", "USD1USDT", "EURUSDT"])
            and float(x.get("quoteVolume", 0)) > 20_000_000
        ]
        usdt_sorted = sorted(usdt, key=lambda r: r["chg_24h_pct"], reverse=True)
        snapshot["binance_spot"]["top_gainers_24h"] = usdt_sorted[:15]
        snapshot["binance_spot"]["top_losers_24h"] = list(reversed(usdt_sorted[-15:]))

    # 4. Binance Futures Funding & Open Interest
    prem = fetch_json("https://fapi.binance.com/fapi/v1/premiumIndex", timeout=15)
    if isinstance(prem, list):
        perp_focus = set(BINANCE_MAJORS + ["1000PEPEUSDT", "1000BONKUSDT", "FARTCOINUSDT", "TRUMPUSDT", "VIRTUALUSDT", "ZECUSDT", "HYPERUSDT", "LITUSDT"])
        perps = []
        for p in prem:
            sym = p.get("symbol", "")
            fr = float(p.get("lastFundingRate", 0))
            if sym in perp_focus or (sym.endswith("USDT") and abs(fr) > 0.00025):
                perps.append({
                    "symbol": sym,
                    "mark_price": float(p.get("markPrice", 0)),
                    "index_price": float(p.get("indexPrice", 0)),
                    "funding_rate_8h_pct": round(fr * 100.0, 5),
                    "funding_annualized_pct": round(fr * 3 * 365 * 100.0, 2),
                })
        perps.sort(key=lambda r: abs(r["funding_rate_8h_pct"]), reverse=True)
        # Fetch Open Interest for top 15 major/extreme perps
        top_oi_syms = [x["symbol"] for x in perps[:18] if x["symbol"] in perp_focus][:12]
        for bsym in ["BTCUSDT", "ETHUSDT", "SOLUSDT", "DOGEUSDT", "XRPUSDT", "SUIUSDT"]:
            if bsym not in top_oi_syms:
                top_oi_syms.append(bsym)

        def get_oi(s):
            return s, fetch_json(f"https://fapi.binance.com/fapi/v1/openInterest?symbol={s}", timeout=8)

        oi_map = {}
        with ThreadPoolExecutor(max_workers=8) as ex:
            for s, res in ex.map(get_oi, top_oi_syms):
                if isinstance(res, dict) and "openInterest" in res:
                    oi_map[s] = float(res["openInterest"])
        for row in perps:
            if row["symbol"] in oi_map:
                oi_qty = oi_map[row["symbol"]]
                row["open_interest_qty"] = oi_qty
                row["open_interest_usd"] = round(oi_qty * row["mark_price"], 2)
        snapshot["binance_futures"] = perps[:50]

    # 5. CoinGecko Trending & Global
    cg_t = fetch_json("https://api.coingecko.com/api/v3/search/trending")
    cg_g = fetch_json("https://api.coingecko.com/api/v3/global")
    if isinstance(cg_t, dict) and "coins" in cg_t:
        snapshot["coingecko"]["trending"] = [
            {
                "name": c["item"].get("name"),
                "symbol": c["item"].get("symbol"),
                "rank": c["item"].get("market_cap_rank"),
                "price_btc": c["item"].get("price_btc"),
                "score": c["item"].get("score"),
            }
            for c in cg_t["coins"][:12]
        ]
    if isinstance(cg_g, dict) and "data" in cg_g:
        d = cg_g["data"]
        snapshot["coingecko"]["global"] = {
            "total_mcap_usd": d.get("total_market_cap", {}).get("usd"),
            "total_vol_24h_usd": d.get("total_volume", {}).get("usd"),
            "btc_dominance_pct": round(d.get("market_cap_percentage", {}).get("btc", 0), 2),
            "eth_dominance_pct": round(d.get("market_cap_percentage", {}).get("eth", 0), 2),
            "mcap_change_24h_pct": round(d.get("market_cap_change_percentage_24h_usd", 0), 2),
        }

    # 6. DexScreener Top Boosts & Enrichment
    dx = fetch_json("https://api.dexscreener.com/token-boosts/top/v1")
    if isinstance(dx, list):
        snapshot["dexscreener"]["top_boosted"] = dx[:20]
        seen = []
        for item in dx:
            addr = item.get("tokenAddress")
            if addr and addr not in seen:
                seen.append(addr)
            if len(seen) >= 12:
                break
        if seen:
            enriched = []
            for addr in seen[:10]:
                td = fetch_json(f"https://api.dexscreener.com/latest/dex/tokens/{addr}", timeout=8)
                pairs = td.get("pairs") if isinstance(td, dict) else None
                if pairs:
                    p = sorted(pairs, key=lambda x: float((x.get("liquidity") or {}).get("usd") or 0), reverse=True)[0]
                    tx24 = (p.get("txns") or {}).get("h24") or {}
                    enriched.append({
                        "chain": p.get("chainId"),
                        "dex": p.get("dexId"),
                        "symbol": (p.get("baseToken") or {}).get("symbol"),
                        "name": (p.get("baseToken") or {}).get("name"),
                        "address": addr,
                        "price_usd": p.get("priceUsd"),
                        "chg_1h_pct": (p.get("priceChange") or {}).get("h1"),
                        "chg_24h_pct": (p.get("priceChange") or {}).get("h24"),
                        "vol_24h_usd": (p.get("volume") or {}).get("h24"),
                        "liquidity_usd": (p.get("liquidity") or {}).get("usd"),
                        "fdv_usd": p.get("fdv"),
                        "buys_24h": tx24.get("buys"),
                        "sells_24h": tx24.get("sells"),
                        "url": p.get("url"),
                    })
            snapshot["dexscreener"]["enriched_tokens"] = enriched

    # 7. DeFiLlama Chains & Protocols
    chains = fetch_json("https://api.llama.fi/v2/chains", timeout=12)
    if isinstance(chains, list):
        chains_s = sorted(chains, key=lambda x: float(x.get("tvl") or 0), reverse=True)
        snapshot["defillama"]["top_chains"] = [
            {"name": c.get("name"), "symbol": c.get("tokenSymbol"), "tvl_usd": round(float(c.get("tvl") or 0), 0)}
            for c in chains_s[:12]
        ]

    # 8. Fear & Greed (2000-day full series)
    fng = fetch_json("https://api.alternative.me/fng/?limit=2000", timeout=15)
    if isinstance(fng, dict) and "data" in fng:
        rows = fng["data"]
        snapshot["fear_and_greed"] = {
            "latest": rows[0] if rows else {},
            "last_14_days": rows[:14],
            "history_count": len(rows),
            "history": rows,
        }

    # 9. Polymarket Active Top 25
    pm = fetch_json("https://gamma-api.polymarket.com/markets?active=true&closed=false&limit=25&order=volume24hr&ascending=false", timeout=12)
    if isinstance(pm, list):
        snapshot["polymarket_top"] = [
            {
                "question": m.get("question"),
                "outcomes": m.get("outcomes"),
                "outcomePrices": m.get("outcomePrices"),
                "volume24hr": round(float(m.get("volume24hr") or 0), 2),
                "liquidity": round(float(m.get("liquidity") or 0), 2),
                "endDate": m.get("endDate"),
                "slug": m.get("slug"),
            }
            for m in pm
        ]

    # 10. HackerNews top 12 stories
    hn_ids = fetch_json("https://hacker-news.firebaseio.com/v0/topstories.json", timeout=8)
    if isinstance(hn_ids, list):
        def get_hn(i):
            return fetch_json(f"https://hacker-news.firebaseio.com/v0/item/{i}.json", timeout=6)
        with ThreadPoolExecutor(max_workers=6) as ex:
            items = list(ex.map(get_hn, hn_ids[:12]))
        snapshot["hackernews_top"] = [
            {"title": it.get("title"), "score": it.get("score"), "url": it.get("url")}
            for it in items if isinstance(it, dict) and it.get("title")
        ]

    out = BASE / "data" / "live_snapshot.json"
    out.write_text(json.dumps(snapshot, indent=2))

    y_ok = sum(1 for v in snapshot["yahoo"].values() if v.get("price") is not None)
    print(
        f"Live snapshot saved -> Yahoo OK: {y_ok}/{len(YAHOO_TICKERS)} | "
        f"CHF/USD: {snapshot['fx_chf'].get('rates', {}).get('USD')} | "
        f"BTC: {snapshot['binance_spot']['majors'].get('BTCUSDT', {}).get('price')} | "
        f"F&G: {snapshot['fear_and_greed'].get('latest', {}).get('value')} | "
        f"Polymarket: {len(snapshot['polymarket_top'])} | "
        f"DexScreener enriched: {len(snapshot['dexscreener']['enriched_tokens'])}"
    )


if __name__ == "__main__":
    main()
