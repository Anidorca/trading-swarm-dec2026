#!/usr/bin/env python3
"""Bundle all verified swarm, council, quant, GitHub, and live portfolio data into dashboard/portfolio_bundle.js."""
import json
from pathlib import Path

BASE = Path("/Users/anid/.t3/projects/private/trading-swarm")


def main():
    final_port = json.loads((BASE / "data" / "final_portfolio.json").read_text())
    agents_roster = json.loads((BASE / "roster" / "agents.json").read_text())
    council_roster = json.loads((BASE / "roster" / "council.json").read_text())
    gh_legends = json.loads((BASE / "data" / "github_and_legends.json").read_text())
    quant = json.loads((BASE / "data" / "quant_signals.json").read_text())
    live = json.loads((BASE / "data" / "live_snapshot.json").read_text())

    agent_reports = {}
    for i in range(1, 51):
        aid = f"A{i:02d}"
        agent_reports[aid] = json.loads((BASE / "reports" / "agents" / f"{aid}.json").read_text())

    council_reports = {}
    for i in range(1, 6):
        cid = f"C0{i}"
        council_reports[cid] = json.loads((BASE / "reports" / "council" / f"{cid}.json").read_text())

    # Compact live_snapshot (drop 2000-row F&G history array since quant already has backtest stats)
    live_compact = {
        "fetched_utc": live.get("fetched_utc"),
        "fx_chf": live.get("fx_chf"),
        "fear_and_greed_latest": live.get("fear_and_greed", {}).get("latest"),
        "fear_and_greed_14d": live.get("fear_and_greed", {}).get("last_14_days", [])[:14],
        "yahoo": {k: v for k, v in (live.get("yahoo") or {}).items() if v.get("price") is not None},
        "binance_majors": (live.get("binance_spot") or {}).get("majors", {}),
        "binance_futures": (live.get("binance_futures") or [])[:25],
        "dexscreener_enriched": (live.get("dexscreener") or {}).get("enriched_tokens", []),
        "polymarket_top": live.get("polymarket_top", []),
    }

    bundle = {
        "portfolio": final_port,
        "roster_agents": agents_roster,
        "roster_council": council_roster,
        "agent_reports": agent_reports,
        "council_reports": council_reports,
        "github_and_legends": gh_legends,
        "quant": quant,
        "live_snapshot": live_compact,
    }

    out_js = BASE / "dashboard" / "portfolio_bundle.js"
    out_js.write_text("window.SWARM_DATA = " + json.dumps(bundle) + ";\n")

    # Initial static live_prices.json for GitHub Pages (updated every 30 min via Actions + browser live CORS)
    init_prices = {
        "updated_utc": live.get("fetched_utc"),
        "source": "initial_bundle_snapshot",
        "fx_chf": live.get("fx_chf", {}).get("rates", {}),
        "prices": {
            "BZ=F": (live.get("yahoo", {}).get("BZ=F") or {}).get("price"),
            "NG=F": (live.get("yahoo", {}).get("NG=F") or {}).get("price"),
            "USDCHF=X": (live.get("yahoo", {}).get("USDCHF=X") or {}).get("price"),
            "USDJPY=X": (live.get("yahoo", {}).get("USDJPY=X") or {}).get("price"),
            "EURUSD=X": (live.get("yahoo", {}).get("EURUSD=X") or {}).get("price"),
            "GC=F": (live.get("yahoo", {}).get("GC=F") or {}).get("price"),
            "SI=F": (live.get("yahoo", {}).get("SI=F") or {}).get("price"),
            "CL=F": (live.get("yahoo", {}).get("CL=F") or {}).get("price"),
            "^GSPC": (live.get("yahoo", {}).get("^GSPC") or {}).get("price"),
            "^NDX": (live.get("yahoo", {}).get("^NDX") or {}).get("price"),
            "^VIX": (live.get("yahoo", {}).get("^VIX") or {}).get("price"),
            "BTCUSDT": (live.get("binance_spot", {}).get("majors", {}).get("BTCUSDT") or {}).get("price"),
            "ETHUSDT": (live.get("binance_spot", {}).get("majors", {}).get("ETHUSDT") or {}).get("price"),
            "SOLUSDT": (live.get("binance_spot", {}).get("majors", {}).get("SOLUSDT") or {}).get("price"),
        },
    }
    (BASE / "dashboard" / "live_prices.json").write_text(json.dumps(init_prices, indent=2))
    print(f"Built {out_js} ({out_js.stat().st_size // 1024} KB) and dashboard/live_prices.json")


if __name__ == "__main__":
    main()
