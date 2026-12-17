#!/usr/bin/env python3
"""Create 10 compact division-specific intelligence slices (<14 KB each) for the 50 swarm agents."""
import json
from pathlib import Path

BASE = Path("/Users/anid/.t3/projects/private/trading-swarm")

EVENT_CALENDAR = [
    "2026-12-16/17: Hawkish FOMC (Chair Warsh) hiked +25bps to 4.00%-4.25%, 2027 dot plot 4.625%; triggered initial Gold/BTC/S&P washout & DXY>106.3 surge.",
    "2026-12-17 (Thu Super-Thursday): Bank of England (BoE) rate decision; ECB rate decision & Lagarde press conference; BoJ Day 1.",
    "2026-12-18 (Fri): Bank of Japan (BoJ) rate decision (consensus eyeing ~1.50% hike + USD/JPY >162 intervention watch); Q4 US Triple Witching (final 2026 equity/index options & futures expiration) + S&P 500 & Nasdaq-100 quarterly/annual rebalance close.",
    "2026-12-19..20 (Sat-Sun): Crypto-only 24/7 thin-liquidity weekend; post-BoJ/OpEx digestion.",
    "2026-12-21..24 (Mon-Thu): Post-Triple-Witching gamma unpinning, tax-loss selling rebound, pre-Christmas / early Santa Rally drift (hard take-out window ends 2026-12-24).",
]

DIV_TICKERS = {
    1: ["CL=F", "BZ=F", "LMT", "RTX", "NOC", "GC=F", "^VIX", "DX-Y.NYB", "USDCHF=X"],
    2: ["^GSPC", "^NDX", "^VIX", "^TNX", "^FVX", "TLT", "DX-Y.NYB", "USDJPY=X", "EURUSD=X", "UVXY"],
    3: ["DX-Y.NYB", "USDJPY=X", "EURUSD=X", "USDCHF=X", "EURCHF=X", "GBPUSD=X", "AUDJPY=X", "USDCAD=X"],
    4: ["GC=F", "SI=F", "PL=F", "PA=F", "HG=F", "GLD", "SLV", "GDX", "URA", "CL=F", "BZ=F", "NG=F", "CC=F", "NUGT", "BOIL"],
    5: ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "SUIUSDT", "AVAXUSDT", "TAOUSDT", "MSTR", "COIN"],
    6: ["BTCUSDT", "SOLUSDT", "DOGEUSDT", "PEPEUSDT", "WIFUSDT", "BONKUSDT", "TAOUSDT", "RENDERUSDT", "FETUSDT"],
    7: ["BTCUSDT", "SOLUSDT", "DOGEUSDT", "^GSPC", "^NDX", "NVDA", "TSLA", "PLTR", "MSTR", "GC=F"],
    8: ["^GSPC", "^NDX", "^RUT", "^VIX", "^SSMI", "^GDAXI", "^N225", "^HSI", "NVDA", "SMH", "AVGO", "MU", "AMD", "TSLA", "PLTR", "MSTR", "COIN", "XBI", "FXI", "EWJ"],
    9: ["^GSPC", "^NDX", "^VIX", "GC=F", "SI=F", "CL=F", "NG=F", "USDJPY=X", "EURUSD=X", "BTCUSDT", "ETHUSDT", "SOLUSDT", "NVDA", "SMH", "TSLA"],
    10: ["TQQQ", "SQQQ", "SOXL", "SOXS", "NUGT", "BOIL", "UVXY", "BTCUSDT", "SOLUSDT", "USDJPY=X", "GC=F", "SI=F", "MSTR"],
}


def trim_quant(q):
    if not q:
        return {}
    return {k: q.get(k) for k in [
        "price", "roc_5d_pct", "roc_20d_pct", "rsi2", "rsi14", "atr14_pct",
        "zscore_20d", "bb_pct_b", "dist_sma50_pct", "vol_compression_7v30",
        "seasonality_dec17_24", "legendary_triggers", "quant_opportunity_score"
    ] if q.get(k) is not None}


def main():
    live = json.loads((BASE / "data" / "live_snapshot.json").read_text())
    quant = json.loads((BASE / "data" / "quant_signals.json").read_text())
    gh_leg = json.loads((BASE / "data" / "github_and_legends.json").read_text())

    fx_rates = live.get("fx_chf", {})
    fng_latest = live.get("fear_and_greed", {}).get("latest", {})
    fng_14d = live.get("fear_and_greed", {}).get("last_14_days", [])[:7]
    yahoo_all = live.get("yahoo", {})
    bin_majors = live.get("binance_spot", {}).get("majors", {})
    q_assets = quant.get("assets", {})

    for div_id in range(1, 11):
        tickers = DIV_TICKERS[div_id]
        spot_subset = {}
        quant_subset = {}
        for t in tickers:
            if t in yahoo_all:
                spot_subset[t] = yahoo_all[t]
            elif t in bin_majors:
                spot_subset[t] = bin_majors[t]
            if t in q_assets:
                quant_subset[t] = trim_quant(q_assets[t])

        slice_obj = {
            "division_id": div_id,
            "current_time_cet": "2026-12-17 01:30 CET",
            "trading_horizon": "1-7 days (2026-12-17 to 2026-12-24 CET)",
            "budget_chf": 5000.0,
            "fx_chf": fx_rates,
            "event_calendar_dec17_24": EVENT_CALENDAR,
            "fear_and_greed_latest": fng_latest,
            "fear_and_greed_7d": fng_14d,
            "cross_asset_ratios": quant.get("cross_asset_ratios"),
            "spot_quotes": spot_subset,
            "quant_and_seasonality": quant_subset,
            "top_quant_ranked": quant.get("top_quant_ranked", [])[:8],
            "legendary_playbooks_summary": [
                {"id": x["id"], "legend": x["legend"], "rule": x["1_to_7_day_rule"]}
                for x in gh_leg.get("legendary_non_luck_playbooks", [])
            ],
            "github_adopted_mechanics": gh_leg.get("adopted_system_architecture"),
        }

        if div_id in (1, 2, 10):
            slice_obj["polymarket_top"] = live.get("polymarket_top", [])[:15]
        if div_id in (5, 6, 7, 10):
            slice_obj["binance_top_gainers_24h"] = live.get("binance_spot", {}).get("top_gainers_24h", [])[:8]
            slice_obj["binance_top_losers_24h"] = live.get("binance_spot", {}).get("top_losers_24h", [])[:8]
            slice_obj["funding_squeeze_targets"] = quant.get("funding_squeeze_targets")
            slice_obj["coingecko_trending"] = live.get("coingecko", {}).get("trending", [])[:8]
            slice_obj["coingecko_global"] = live.get("coingecko", {}).get("global", {})
            slice_obj["btc_extreme_fear_backtest"] = quant.get("btc_extreme_fear_backtest")
        if div_id in (6, 7):
            slice_obj["dexscreener_enriched_memecoins"] = live.get("dexscreener", {}).get("enriched_tokens", [])
            slice_obj["defillama_top_chains"] = live.get("defillama", {}).get("top_chains", [])[:8]
        if div_id in (7, 8):
            slice_obj["hackernews_top"] = live.get("hackernews_top", [])[:8]

        out_file = BASE / "data" / "slices" / f"div{div_id:02d}.json"
        out_file.write_text(json.dumps(slice_obj, indent=2))
        print(f"Wrote {out_file.name}: {out_file.stat().st_size} bytes")


if __name__ == "__main__":
    main()
