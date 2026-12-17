#!/usr/bin/env python3
"""Generate comprehensive master TRADE_PLAN_DEC17_24_2026.md dossier with explicit decision attribution."""
import json
from pathlib import Path

base = Path("/Users/anid/.t3/projects/private/trading-swarm")
fp = json.loads((base / "data" / "final_portfolio.json").read_text())
agents = json.loads((base / "roster" / "agents.json").read_text())
council = json.loads((base / "roster" / "council.json").read_text())
gh_leg = json.loads((base / "data" / "github_and_legends.json").read_text())
quant = json.loads((base / "data" / "quant_signals.json").read_text())

lines = []
lines.append("# Apex Swarm 50 — Master 1–7 Day Trading Plan & Decision Dossier (Dec 17–24, 2026)")
lines.append("")
lines.append("> **VIRTUAL / PAPER TRADING SIMULATION NOTICE:** All positions, leverage levels, timestamps, and P&L projections below are virtual paper trades structured for research and live tracking. Leveraged markets carry significant risk of slippage and overnight gaps.")
lines.append("")
lines.append("## 1. Executive Summary & Hard 5,000.00 CHF Virtual Placements")
lines.append(f"- **Execution Timestamp:** `{fp['generated_cet']}` (`{fp['generated_utc']}`)")
lines.append(f"- **Live CHF/USD Spot:** `1 CHF = {fp['fx_chf_usd']} USD` (`5,000.00 CHF ≈ ${5000*fp['fx_chf_usd']:,.2f} USD`)")
lines.append(f"- **Total Budget Deployed:** `{fp['deployed_chf']:.2f} CHF` (`100.0%` across 4 strict Council-approved sleeves)")
lines.append(f"- **Total Leveraged Notional:** `{fp['total_notional_chf']:,.2f} CHF` (`{fp['effective_portfolio_leverage']}x` effective book leverage)")
lines.append(f"- **Worst-Case Portfolio Stop-Out Loss:** `{fp['total_max_loss_at_stops_chf']:.2f} CHF` (`{fp['total_max_loss_pct']}%` of capital; every stop sits `4.5x–16.5x` inside forced liquidation distance)")
lines.append("- **Live Dashboard Links:** Local Server `http://localhost:8765` | Public Live GitHub Pages `https://anidorca.github.io/trading-swarm-dec2026/`")
lines.append("")
lines.append("| ID | Asset | Side & Lev | Margin (CHF) | Notional (CHF) | Units | Entry Price & Time | Planned Take-Out & Exact Duration | Hard Stop (CHF Risk) | TP1 (40%) / TP2 (35%) / TP3 (25%) | Council |")
lines.append("|---|---|---|---:|---:|---:|---|---|---|---|---|---|")
for t in fp["active_virtual_trades"]:
    lines.append(
        f"| **{t['trade_id']}** | {t['display_name']} | **{t['direction']} {t['leverage']}x** | {t['allocation_chf']:.2f} | {t['notional_chf']:,.2f} | {t['units']} {t['unit_label']} | `{t['entry_price']}` ({t['placed_at_cet']}) | **{t['planned_exit_time_cet']}** · `{t['duration_label']}` | `{t['stop_loss_price']}` ({t['max_loss_chf']} CHF) | `{t['tp1_price']}` / `{t['tp2_price']}` / `{t['tp3_price']}` | **{t['approve_count']}/5** ({t['avg_council_score']}) |"
    )

lines.append("")
lines.append("### Who Made What Decision — Per-Trade Attribution & Rules")
for t in fp["active_virtual_trades"]:
    pitchers = ", ".join(f"**{a['id']} {a['name']}** (`{a['model']}`, conv {a['conviction']}/10)" for a in t["supporting_agents"])
    lines.append(f"#### {t['trade_id']} · {t['direction']} {t['display_name']} ({t['allocation_chf']:.0f} CHF @ {t['leverage']}x — {t['approve_count']}/5 Approved)")
    lines.append(f"- **Pitched By (Swarm):** {pitchers}")
    lines.append(f"- **WHY:** {t['why_thesis']}")
    lines.append(f"- **Legendary Playbook Applied:** {t['legendary_playbook']}")
    lines.append(f"- **Optional Out (TP1) vs Good Out (TP2–TP3):** TP1 `{t['tp1_price']}` (`+{t['tp1_profit_chf']} CHF`) | TP2 `{t['tp2_price']}` (`+{t['tp2_profit_chf']} CHF`) | TP3 `{t['tp3_price']}` (`+{t['tp3_profit_chf']} CHF`)")
    lines.append(f"- **Trailing & Time-Stop Rules:** {t['trailing_stop_rule']} | {t['time_stop_rule']}")
    lines.append(f"- **Liquidation Guardrail:** Hard stop `{t['stop_distance_pct']}%` vs approx liquidation `{t['approx_liquidation_pct']}%` (**`{t['liquidation_buffer_ratio']}x` safety buffer**).")
    lines.append("- **Exact 5-Head Council Votes:**")
    for v in t["council_votes"]:
        lines.append(f"  - **{v['council_id']} {v['name']}** (`{v['model']}`): **{v['vote']}** (Score `{v['score']}/10`, rec lev `{v['rec_leverage']}x`) — {v['critique']}")
    lines.append("")

lines.append("## 2. Portfolio-Wide ROAS & X-Multiple Scenario Matrix (Dec 17–24)")
lines.append("| Scenario | Description | Net P&L (CHF) | Ending Equity (CHF) | ROAS % | X-Multiple |")
lines.append("|---|---|---:|---:|---:|---:|")
for s in fp["scenarios"]:
    lines.append(f"| **{s['scenario']}** | {s['description']} | {s['net_pnl_chf']:+.2f} | {s['ending_equity_chf']:,.2f} | {s['roas_pct']:+.2f}% | **{s['x_multiple']:.3f}x** |")

lines.append("")
lines.append("## 3. The 5-Head Council Tribunal (Strict >= 3/5 Majority Gate)")
for c in council:
    st = next(x for x in fp["council_opening_statements"] if x["council_id"] == c["id"])
    lines.append(f"### {c['id']} · {c['name']} ({c['age']}, {c['city']} — `{c['provider']}/{c['model']}`)")
    lines.append(f"- **Title:** {c['title']}")
    lines.append(f"- **Family & Life:** {c['family']} {c['life_and_hobbies']}")
    lines.append(f"- **Career & History:** {c['day_job_and_history']}")
    lines.append(f"- **Tribunal Record:** Approved `{st['approvals_cast']}` / Rejected `{st['rejections_cast']}` · Hardest Veto: {st['hardest_veto']}")
    lines.append(f"- **Verdict:** {st['opening_statement']}")
    lines.append("")

lines.append("### Full 22-Candidate Voting Record (4 Approved vs 18 Rejected Graveyard)")
lines.append("| ID | Trade | Pitched By | Gate | Score | C01 Helena | C02 Marcus | C03 Kenji | C04 Sofia | C05 Viktor |")
lines.append("|---|---|---|---|---:|---|---|---|---|---|")
for r in fp["all_22_evaluated"]:
    vs = [f"{v['vote'][0]}({v['score']})" for v in r["council_votes"]]
    status = "PASS" if r["passed_gate"] else "VETO"
    pitch_ids = ", ".join(r.get("supporting_agent_ids", []))
    lines.append(f"| {r['trade_id']} | {r['direction']} {r['ticker']} | {pitch_ids} | **{status} ({r['approve_count']}/5)** | {r['avg_council_score']} | " + " | ".join(vs) + " |")

lines.append("")
lines.append("## 4. Mined GitHub Quant Repositories & 10 Legendary Non-Luck Playbooks")
lines.append("### Mined GitHub Repositories")
for g in gh_leg["github_repos_mined"]:
    lines.append(f"- **[{g['repo']}]({g['url']})** (`★ {g['stars']:,}`) — *{g['category']}*: {g['extracted_mechanics']}")
lines.append("")
lines.append("### The 10 Legendary Non-Luck Playbooks")
for l in gh_leg["legendary_non_luck_playbooks"]:
    lines.append(f"- **{l['id']} · {l['legend']}** (*{l['era_and_proof']}*): {l['1_to_7_day_rule']}")

lines.append("")
lines.append("## 5. Historical Cycle & Empirical Backtest Proof")
bt = quant.get("btc_extreme_fear_backtest", {}).get("fng_le_10", {}).get("7d_forward", {})
lines.append(f"- **BTC Extreme Fear (`F&G <= 10`, today `F&G = 8`) 1,000-Day Backtest:** `{bt.get('samples')} samples` -> 7-day win rate only **`{bt.get('win_rate_pct')}%`**, avg **`{bt.get('avg_pct')}%`**, median **`{bt.get('median_pct')}%`** (why the Council rejected blind BTC F&G dip longs!).")
lines.append("- **5-Year Dec 17–24 Seasonality Winners:** `NG=F` (`+5.38%` avg, `80%` win), `BZ=F` (`+4.28%` avg, **`100%` 5/5 win**), `CL=F` (`+4.21%` avg, **`100%` 5/5 win**), `USD/CHF` (`-0.49%` avg, `80%` short win).")
lines.append("")
lines.append("## 6. Complete 50-Agent Specialist Swarm Directory")
lines.append("| ID | Name (Age, City) | Model | Division & Role | Family & Life Summary | Decision / Pitch Made |")
lines.append("|---|---|---|---|---|---|")
for a in agents:
    rep = json.loads((base / "reports" / "agents" / f"{a['id']}.json").read_text())
    pt = rep.get("primary_trade_pitch", {})
    lines.append(f"| {a['id']} | **{a['name']}** ({a['age']}, {a['city']}) | `{a['model']}` | Div {a['division_id']}: {a['title']} | {a['family']} | {pt.get('direction')} `{pt.get('ticker_or_pair')}` @ `{pt.get('entry_price')}` ({pt.get('recommended_leverage')}x, Conv {pt.get('conviction_1_to_10')}/10) |")

lines.append("")
lines.append("---")
lines.append("*Social/channel compliance audit: Live X/Reddit/Telegram/Instagram/Polymarket intelligence was gathered via unblocked public search and public APIs without bypassing CAPTCHAs or auto-registering social accounts (`the-other-anid@agentmail.to` remains configured for reference).*")

(base / "TRADE_PLAN_DEC17_24_2026.md").write_text("\n".join(lines))
print("Wrote updated TRADE_PLAN_DEC17_24_2026.md -> lines:", len(lines))
