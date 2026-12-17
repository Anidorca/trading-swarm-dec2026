#!/usr/bin/env python3
"""Mine top GitHub finance/quant/agent repos via gh api and codify 10 legendary non-luck playbooks."""
import base64
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

BASE = Path("/Users/anid/.t3/projects/private/trading-swarm")

TARGET_REPOS = [
    {
        "repo": "TauricResearch/TradingAgents",
        "focus_path": "tradingagents/agents",
        "category": "Multi-Agent Adversarial Debate & Risk Committee",
        "mechanics_to_extract": "Specialized Analyst Teams (Fundamental, Sentiment, News, Technical) -> Bull vs Bear Researchers debating -> Trader -> Risk Management Team + Portfolio Judge gate.",
    },
    {
        "repo": "freqtrade/freqtrade",
        "focus_path": "freqtrade/strategy/interface.py",
        "category": "Time-Decaying ROI & ATR/Trailing Risk Control",
        "mechanics_to_extract": "minimal_roi time-decay table (take higher targets early, ratchet down threshold as trade ages toward expiry), stoploss, trailing_stop_positive_offset.",
    },
    {
        "repo": "microsoft/qlib",
        "focus_path": "qlib/contrib/data/handler.py",
        "category": "Alpha158 Short-Horizon Quant Factors",
        "mechanics_to_extract": "Cross-sectional volatility compression (STD5/STD20), candlestick efficiency (KBAR body/range), price-MA Z-scores, VWAP/volume-spike ratios, ROC5/ROC20 momentum.",
    },
    {
        "repo": "nautechsystems/nautilus_trader",
        "focus_path": "nautilus_trader/risk",
        "category": "Deterministic Pre-Trade Risk & Liquidation Guardrails",
        "mechanics_to_extract": "Strict pre-trade notional/margin checks, stop-loss placement strictly inside liquidation threshold, max-exposure caps per sleeve.",
    },
    {
        "repo": "HKUDS/AI-Trader",
        "focus_path": "README.md",
        "category": "Autonomous Agent-Native Execution Benchmarks",
        "mechanics_to_extract": "Live paper-trading loop separation between market-state ingestion, signal synthesis, deterministic order ticket sizing, and MTM evaluation.",
    },
    {
        "repo": "stefan-jansen/machine-learning-for-trading",
        "focus_path": "04_alpha_factor_research",
        "category": "Cross-Asset Alpha Factors & Regime Filtering",
        "mechanics_to_extract": "Combine cross-asset momentum + mean-reversion + volatility regime rather than single-indicator overfitting.",
    },
]

LEGENDARY_PLAYBOOKS = [
    {
        "id": "L01",
        "legend": "George Soros & Stanley Druckenmiller",
        "era_and_proof": "1992 GBP Black Wednesday ($1B+ profit); Quantum Fund 30%+ CAGR over 30 years with zero down years.",
        "core_principle": "Reflexivity & Central-Bank Policy Breaks — hunt policy contradictions where central banks defend unsustainable levels or pivot aggressively, then press size only when price confirms.",
        "1_to_7_day_rule": "Identify peak policy divergence (Dec 17-18: hawkish Warsh Fed vs BoJ 1.50% hike & USD/JPY >162 MoF intervention threat + ECB/BoE Super-Thursday); trade the break or forced carry unwind with tight invalidation.",
        "formula_signal": "policy_divergence_score + breakout_confirmation",
    },
    {
        "id": "L02",
        "legend": "Jim Simons & Renaissance Medallion",
        "era_and_proof": "Medallion Fund ~66% gross / ~39% net annualized over 30+ years (~1-2 day avg holding period).",
        "core_principle": "Short-Horizon Statistical Arbitrage & Calendar/Micro-Mean-Reversion — trade repeatable micro-anomalies (51-58% win rate x high turnover/edge) and never marry a story.",
        "1_to_7_day_rule": "Exploit Dec 17-24 seasonal drift + 20d/50d Z-score extremes + cross-asset lead-lag ratios (Gold/Silver, BTC/Gold, NDX/SPX) with strict 2-7 day time stops.",
        "formula_signal": "abs(zscore_20d) >= 1.5 or seasonal_win_rate >= 75%",
    },
    {
        "id": "L03",
        "legend": "Ed Thorp",
        "era_and_proof": "Beat blackjack & founded Princeton/Newport Partners (19.1% net annualized, <1% max annual loss over 19 years).",
        "core_principle": "Fractional Kelly Criterion & Market Mispricing — maximize geometric growth f* = (b*p - q)/b scaled by 0.25x-0.40x so ruin probability approaches zero.",
        "1_to_7_day_rule": "Size every 5,000 CHF sleeve by verified probability-weighted payoff asymmetry and hedge/cap leverage so stop-loss executes safely before forced liquidation.",
        "formula_signal": "fractional_kelly_weight = 0.30 * ((b * p - (1 - p)) / b)",
    },
    {
        "id": "L04",
        "legend": "Paul Tudor Jones",
        "era_and_proof": "Predicted 1987 Black Monday (+62% in Oct 1987), compounded ~19%+ net over decades without losing money in crashes.",
        "core_principle": "5:1 Asymmetric Risk-Reward & Price Exhaustion — risk 1 unit to make 3-5+ units on parabolic exhaustion reversals or post-flush snaps; cut losers immediately.",
        "1_to_7_day_rule": "Demand >= 2.5:1 TP2/SL asymmetry; enter post-news washouts (e.g. post-FOMC Gold flush or BTC Extreme Fear = 8) right above swing lows with razor-tight stops.",
        "formula_signal": "reward_to_risk_tp2 >= 2.5 and rsi14_or_z_exhaustion",
    },
    {
        "id": "L05",
        "legend": "Richard Dennis & William Eckhardt (Turtle Traders)",
        "era_and_proof": "Turned novice trainees into $175M+ profit systematic trend traders (~80%+ annual returns in 1980s).",
        "core_principle": "Donchian 20d/55d Breakouts & ATR 'N' Volatility Sizing — standardize position volatility by 14/20-day ATR and place mechanical 2*N stops.",
        "1_to_7_day_rule": "Trade breaks above/below 20-day Donchian channels (e.g. USD/JPY breakdown or Silver/Oil breakout) with stops normalized to 1.5x-2.0x ATR(14).",
        "formula_signal": "close >= donchian_20_high or close <= donchian_20_low; stop = 1.5*ATR14",
    },
    {
        "id": "L06",
        "legend": "Jesse Livermore",
        "era_and_proof": "Made $3M in 1907 and $100M in 1929 crash (>$1.5B today) trading pivotal points and market leaders.",
        "core_principle": "Pivotal Points & Top-Decile Leader Relative Strength — buy the strongest sector leader breaking out or holding pivotal support while weak assets bleed.",
        "1_to_7_day_rule": "Rotate capital into the #1 relative-strength leaders (e.g., AI Semis / Defense / top-volume L1s) after Triple Witching OpEx clears rather than buying laggard trash.",
        "formula_signal": "roc_20d top quartile + holding 50d SMA during broad sell-off",
    },
    {
        "id": "L07",
        "legend": "Nassim Taleb & Mark Spitznagel (Universa)",
        "era_and_proof": "Empirica & Universa delivered +3,600% to +4,144% tail-event returns in 2008 & Mar 2020 while bounding downside.",
        "core_principle": "Convexity Barbell — never sit in fragile middle-ground leverage; pair safe/high-probability cores with small-loss-capped, high-X-multiple explosive sleeves.",
        "1_to_7_day_rule": "Use small CHF sleeves (5-12% of 5,000 CHF) on high-convexity 4x-12x triggers (Extreme Fear squeezes, BoJ shocks, liquid meme/AI beta, Polymarket mispricings) with hard stops.",
        "formula_signal": "max_loss_pct_of_portfolio <= 4% with upside_roas >= 2.5x",
    },
    {
        "id": "L08",
        "legend": "Larry Connors & Victor Niederhoffer",
        "era_and_proof": "Short-term RSI(2) mean-reversion documented >70-75% win rate across 20+ years of equity & ETF data.",
        "core_principle": "Extreme 2-Period Panic Snapback — when RSI(2) < 10 and sentiment hits Extreme Fear (F&G <= 10), panic sellers exhaust themselves within 2-5 trading days.",
        "1_to_7_day_rule": "Scan all 30+ core assets for RSI(2) < 12 & F&G <= 10 right after hawkish FOMC shock; hold 2-5 days into mean reversion to the 5-day/10-day MA.",
        "formula_signal": "rsi2 < 12 or crypto_fng <= 10",
    },
    {
        "id": "L09",
        "legend": "John Paulson & Michael Burry",
        "era_and_proof": "2007 subprime credit asymmetry ($15B+ for Paulson, +489% for Scion) via mispriced asymmetric insurance.",
        "core_principle": "Structural Mispricing & Probability Arbitrage — buy cheap convexity where consensus/market pricing ignores imminent structural catalysts.",
        "1_to_7_day_rule": "Compare Polymarket live odds & Binance negative funding against spot/options pricing to exploit unpriced BoJ, ECB, or Hormuz tail probabilities.",
        "formula_signal": "polymarket_implied_edge or extreme_negative_funding",
    },
    {
        "id": "L10",
        "legend": "Marc Rich & Andrew Hall (Phibro / Astenbeck)",
        "era_and_proof": "Andrew Hall earned $100M/year trading physical crude & energy imbalances; Marc Rich built the modern commodity arbitrage playbook.",
        "core_principle": "Physical Chokepoint & Inventory Dislocation — trade maritime chokepoints, winter weather gas draws, and physical metal squeeze differentials.",
        "1_to_7_day_rule": "Trade Strait of Hormuz tanker risk premia (WTI/Brent), winter NatGas storage anomalies, and COMEX Gold/Silver physical dips.",
        "formula_signal": "commodity_atr_expansion + geopolitical_or_weather_catalyst",
    },
]


def gh_json(endpoint: str):
    try:
        out = subprocess.check_output(
            ["/opt/homebrew/bin/gh", "api", endpoint],
            stderr=subprocess.DEVNULL,
            timeout=12,
        )
        return json.loads(out.decode("utf-8"))
    except Exception:
        return None


def main():
    mined_repos = []
    for item in TARGET_REPOS:
        repo = item["repo"]
        meta = gh_json(f"repos/{repo}") or {}
        readme_obj = gh_json(f"repos/{repo}/readme") or {}
        focus_obj = gh_json(f"repos/{repo}/contents/{item['focus_path']}")
        readme_snippet = ""
        if readme_obj.get("content"):
            try:
                decoded = base64.b64decode(readme_obj["content"]).decode("utf-8", errors="ignore")
                lines = [ln.strip() for ln in decoded.splitlines() if ln.strip() and not ln.strip().startswith("![") and not ln.strip().startswith("<")]
                readme_snippet = " | ".join(lines[:6])[:500]
            except Exception:
                pass

        focus_items = []
        if isinstance(focus_obj, list):
            focus_items = [f.get("name") for f in focus_obj[:12] if f.get("name")]
        elif isinstance(focus_obj, dict) and focus_obj.get("name"):
            focus_items = [focus_obj.get("name")]

        mined_repos.append({
            "repo": repo,
            "url": meta.get("html_url", f"https://github.com/{repo}"),
            "stars": meta.get("stargazers_count"),
            "language": meta.get("language"),
            "pushed_at": meta.get("pushed_at"),
            "category": item["category"],
            "description": meta.get("description", ""),
            "focus_path": item["focus_path"],
            "focus_modules": focus_items,
            "extracted_mechanics": item["mechanics_to_extract"],
            "readme_excerpt": readme_snippet,
        })
        print(f"Mined {repo}: {meta.get('stargazers_count')} stars, modules={len(focus_items)}")

    payload = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "github_repos_mined": mined_repos,
        "adopted_system_architecture": {
            "swarm_to_council_pipeline": "Adapted from TauricResearch/TradingAgents: 50 specialized analysts across 10 divisions feed a 5-Head adversarial Council Tribunal (Macro, Derivatives/Leverage, Quant Cycles, Asymmetric ROAS, Contrarian Devil's Advocate).",
            "exit_and_roi_decay": "Adapted from freqtrade/freqtrade: tiered TP1 (40%) / TP2 (35%) / TP3 (25%) + time-decaying hard exit between 24h and 168h + breakeven trailing stop after TP1.",
            "alpha_factors": "Adapted from microsoft/qlib Alpha158: RSI(2), RSI(14), ATR(14), 7d/30d volatility compression, 20d/50d Z-score, Bollinger %B, Donchian 20d.",
            "liquidation_risk_engine": "Adapted from nautechsystems/nautilus_trader: pre-trade check forcing stop_loss_pct < (approx_liquidation_pct / 1.45) and strict max-position cap.",
        },
        "legendary_non_luck_playbooks": LEGENDARY_PLAYBOOKS,
    }

    out_path = BASE / "data" / "github_and_legends.json"
    out_path.write_text(json.dumps(payload, indent=2))
    print(f"Saved {out_path} ({len(mined_repos)} GitHub repos + {len(LEGENDARY_PLAYBOOKS)} legendary playbooks)")


if __name__ == "__main__":
    main()
