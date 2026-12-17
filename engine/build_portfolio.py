#!/usr/bin/env python3
"""Build final_portfolio.json enforcing the strict >=3/5 Council gate, exact 5,000 CHF allocation, liquidation safety, and Dec 17-24 ROAS scenarios."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path("/Users/anid/.t3/projects/private/trading-swarm")
CET = timezone(timedelta(hours=1))

# Council-approved portfolio allocations, leverage caps (within C01/C03/C04 approved bounds), and exit windows
PLACEMENT_SPECS = {
    "T04": {
        "allocation_chf": 1600.0,
        "leverage": 5.0,
        "planned_exit_iso": "2026-12-23T18:00:00+01:00",
        "planned_exit_label": "2026-12-23 18:00 CET",
        "entry_trigger_note": "Entered live at market; C01/C04 condition: trim 35% into Fri Dec 18 21:00 CET close to neutralize weekend Iran headline gap.",
        "trailing_stop_rule": "Freqtrade/PTJ Rule: Move SL to breakeven upon TP1 hit; trail 1.0x ATR(14) behind TP2; mandatory 35% pre-weekend trim Fri Dec 18 21:00 CET.",
        "why_thesis": "Unanimous 5/5 Council conviction. Brent Crude holds a perfect 100% (5/5) Dec 17-24 seasonal win rate (+4.28% avg), sits oversold at -1.59σ (BB %B 0.10), and carries physical Strait of Hormuz tanker-risk asymmetry lagging WTI's +3.5% bounce.",
        "legendary_playbook": "L10 Marc Rich & Andrew Hall (Physical Chokepoint) + L02 Jim Simons (100% Seasonal Win Rate)",
    },
    "T02": {
        "allocation_chf": 1400.0,
        "leverage": 10.0,
        "planned_exit_iso": "2026-12-23T17:00:00+01:00",
        "planned_exit_label": "2026-12-23 17:00 CET",
        "entry_trigger_note": "Entered live at market with post-ECB confirmation add-on window (14:50 CET Dec 17) above 0.8700.",
        "trailing_stop_rule": "Move SL to breakeven upon TP1 hit; tighten stop to TP1 after TP2; hard time-stop flat before Dec 23 NY close.",
        "why_thesis": "Unanimous 5/5 Council conviction. USD/CHF is stretched at Connors RSI(2)=94.83 and +1.89σ (BB %B 0.97) while DXY hits +2.34σ into its weakest Dec 17-24 window (80% pullbacks). Shorting USD/CHF captures CHF safe-haven flows from Dec 18 BoJ risk and Euro/French OAT stress directly in our home currency.",
        "legendary_playbook": "L08 Larry Connors (RSI2=94.83 Fade) + L03 Ed Thorp Fractional Kelly + L02 Dec 17-24 80% Seasonal Short",
    },
    "T01": {
        "allocation_chf": 1100.0,
        "leverage": 8.0,
        "planned_exit_iso": "2026-12-18T21:00:00+01:00",
        "planned_exit_label": "2026-12-18 21:00 CET",
        "entry_trigger_note": "Staged pre/post-BoJ (Dec 18 morning JST); hard pre-weekend close Fri Dec 18 21:00 CET.",
        "trailing_stop_rule": "Fast 43h event sprint: move SL to breakeven immediately on break below 160.90; exit 100% flat before Friday Dec 18 21:00 CET weekend gap.",
        "why_thesis": "4/5 Council Supermajority. USD/JPY sits at RSI(2)=95.57 (+1.71σ, 0.47 vol squeeze) right in the 162+ Japan MoF intervention zone ahead of tomorrow's Dec 18 BoJ decision (hawkish Ueda neutral-rate path or direct intervention historically snaps USD/JPY 2-4% lower in hours).",
        "legendary_playbook": "L01 George Soros & Stanley Druckenmiller (Central-Bank Break) + L04 Paul Tudor Jones Asymmetric Exhaustion",
    },
    "T14": {
        "allocation_chf": 900.0,
        "leverage": 3.0,
        "planned_exit_iso": "2026-12-21T18:00:00+01:00",
        "planned_exit_label": "2026-12-21 18:00 CET",
        "entry_trigger_note": "Entered live with 16:30 CET today EIA storage print confirmation (-43 to -50 Bcf draw watch); orthogonal weather-convexity sleeve.",
        "trailing_stop_rule": "Use wide 1.25x ATR stop at conservative 3x leverage to survive NatGas noise; scale out 40% at TP1 and trail 1.0x ATR through Mon Dec 21 18:00 CET.",
        "why_thesis": "4/5 Council Supermajority. Henry Hub Natural Gas carries the highest Dec 17-24 seasonal drift in our 37-asset universe (+5.38% avg, 80% win rate, +19.29% in 2024), decoupled upward despite USD strength on record ~20.5 Bcf/d US LNG feedgas and depleted <60% EU storage before Jan 1, 2027 Russian LNG bans.",
        "legendary_playbook": "L07 Nassim Taleb & Mark Spitznagel (Weather Tail Convexity) + L02 Simons Dec 17-24 Seasonal Alpha",
    },
}


def lookup_fresh_price(ticker: str, live: dict, fallback: float) -> float:
    y = live.get("yahoo", {}).get(ticker)
    if y and y.get("price"):
        return float(y["price"])
    b = live.get("binance_spot", {}).get("majors", {}).get(ticker)
    if b and b.get("price"):
        return float(b["price"])
    return float(fallback)


def round_px(val: float, ref: float) -> float:
    if ref < 10:
        return round(val, 4)
    return round(val, 2)


def main():
    live = json.loads((BASE / "data" / "live_snapshot.json").read_text())
    docket = json.loads((BASE / "data" / "candidate_docket.json").read_text())
    council_roster = {c["id"]: c for c in json.loads((BASE / "roster" / "council.json").read_text())}
    council_reports = {f"C0{i}": json.loads((BASE / "reports" / "council" / f"C0{i}.json").read_text()) for i in range(1, 6)}

    now_utc = datetime.now(timezone.utc).replace(microsecond=0)
    now_cet = now_utc.astimezone(CET)
    chf_usd = float((live.get("fx_chf", {}).get("rates") or {}).get("USD", 1.1478))

    all_evaluated = []
    approved_trades = []
    rejected_graveyard = []

    for cand in docket["candidates"]:
        tid = cand["trade_id"]
        votes = []
        approves = 0
        scores = []
        for cid in ["C01", "C02", "C03", "C04", "C05"]:
            rep = council_reports[cid]
            v = next((x for x in rep["votes"] if x["trade_id"] == tid), None)
            if v:
                is_app = v["vote"].upper() == "APPROVE"
                if is_app:
                    approves += 1
                scores.append(float(v.get("score_1_to_10", 5)))
                votes.append({
                    "council_id": cid,
                    "name": council_roster[cid]["name"],
                    "model": council_roster[cid]["model"],
                    "vote": v["vote"].upper(),
                    "score": v.get("score_1_to_10"),
                    "rec_leverage": v.get("recommended_leverage"),
                    "rec_weight_pct": v.get("recommended_weight_pct"),
                    "critique": v.get("critique", ""),
                    "condition": v.get("condition_or_exit_adjustment", ""),
                })

        passed = approves >= 3
        avg_score = round(sum(scores) / len(scores), 2) if scores else 0.0
        rec = {
            "trade_id": tid,
            "ticker": cand["canonical_ticker"],
            "direction": cand["direction"],
            "title": cand["title"],
            "asset_class": cand["asset_class"],
            "approve_count": approves,
            "reject_count": 5 - approves,
            "passed_gate": passed,
            "avg_council_score": avg_score,
            "proposed_leverage": cand["proposed_leverage"],
            "support_count": cand["support_count"],
            "supporting_agent_ids": [a["id"] for a in cand["supporting_agents"]],
            "council_votes": votes,
        }
        all_evaluated.append(rec)

        if not passed:
            rejected_graveyard.append({
                **rec,
                "entry_price_at_review": cand["entry_price"],
                "rr_tp2_to_sl": cand["rr_tp2_to_sl"],
                "rejection_summary": "; ".join(f"{v['council_id']} ({v['vote']}): {v['critique'][:120]}" for v in votes if v["vote"] == "REJECT"),
            })
            continue

        # Build live virtually placed ticket for approved trade
        spec = PLACEMENT_SPECS[tid]
        ct = cand["canonical_ticker"]
        entry_px = lookup_fresh_price(ct, live, cand["entry_price"])
        alloc_chf = float(spec["allocation_chf"])
        alloc_usd = round(alloc_chf * chf_usd, 2)
        lev = float(spec["leverage"])
        notional_chf = round(alloc_chf * lev, 2)
        notional_usd = round(alloc_usd * lev, 2)

        # Quote convention: USDCHF=X & USDJPY=X are quoted as CHF/JPY per 1 USD (so 1 USD notional = 1 USD; asset units = notional_usd)
        # BZ=F & NG=F are USD per barrel / MMBtu -> units = notional_usd / entry_px
        if ct.endswith("=X"):
            units = round(notional_usd, 2)
            unit_label = "USD Notional"
        else:
            units = round(notional_usd / entry_px, 4)
            unit_label = "bbls" if ct == "BZ=F" else ("MMBtu" if ct == "NG=F" else "units")

        sl_pct = float(cand["stop_distance_pct"])
        tp1_pct = float(cand["tp1_roe_pct"]) / float(cand["proposed_leverage"])
        tp2_pct = float(cand["tp2_roe_pct"]) / float(cand["proposed_leverage"])
        tp3_pct = float(cand["tp3_roe_pct"]) / float(cand["proposed_leverage"])

        # Adjust T01/T02/T04/T14 percentages cleanly using exact candidate distances
        approx_liq_pct = round(90.0 / lev, 2)
        assert sl_pct < (approx_liq_pct / 1.45), f"Liquidation buffer violated on {tid}: {sl_pct}% vs liq {approx_liq_pct}%"

        sign = 1.0 if cand["direction"] == "LONG" else -1.0
        sl_px = round_px(entry_px * (1.0 - sign * sl_pct / 100.0), entry_px)
        liq_px = round_px(entry_px * (1.0 - sign * approx_liq_pct / 100.0), entry_px)
        tp1_px = round_px(entry_px * (1.0 + sign * tp1_pct / 100.0), entry_px)
        tp2_px = round_px(entry_px * (1.0 + sign * tp2_pct / 100.0), entry_px)
        tp3_px = round_px(entry_px * (1.0 + sign * tp3_pct / 100.0), entry_px)

        exit_cet = datetime.fromisoformat(spec["planned_exit_iso"])
        exit_utc = exit_cet.astimezone(timezone.utc)
        dur_hours = round((exit_utc - now_utc).total_seconds() / 3600.0, 2)
        assert 24.0 <= dur_hours <= 168.0, f"Duration out of 1-7 day window for {tid}: {dur_hours}h"
        days_part = int(dur_hours // 24)
        hrs_part = int(round(dur_hours % 24))
        dur_label = f"{days_part}d {hrs_part}h ({dur_hours:.1f}h)"

        stop_roe = -round(sl_pct * lev, 2)
        tp1_roe = round(tp1_pct * lev, 2)
        tp2_roe = round(tp2_pct * lev, 2)
        tp3_roe = round(tp3_pct * lev, 2)

        max_loss_chf = round(alloc_chf * stop_roe / 100.0, 2)  # negative
        tp1_profit_chf = round(alloc_chf * tp1_roe / 100.0, 2)
        tp2_profit_chf = round(alloc_chf * tp2_roe / 100.0, 2)
        tp3_profit_chf = round(alloc_chf * tp3_roe / 100.0, 2)
        # Blended ladder target (40% TP1 + 35% TP2 + 25% TP3)
        blended_target_chf = round(0.40 * tp1_profit_chf + 0.35 * tp2_profit_chf + 0.25 * tp3_profit_chf, 2)
        blended_roas_if_hit = round(1.0 + blended_target_chf / alloc_chf, 3)
        tp3_roas_if_hit = round(1.0 + tp3_profit_chf / alloc_chf, 3)

        approved_trades.append({
            "trade_id": tid,
            "status": "ACTIVE_VIRTUAL",
            "ticker": ct,
            "display_name": {"BZ=F": "Brent Crude Oil (BZ=F)", "USDCHF=X": "USD / CHF Spot", "USDJPY=X": "USD / JPY Spot", "NG=F": "Henry Hub Natural Gas (NG=F)"}.get(ct, ct),
            "asset_class": cand["asset_class"],
            "direction": cand["direction"],
            "instrument": cand["instrument"],
            "title": cand["title"],
            "allocation_chf": alloc_chf,
            "weight_pct": round(alloc_chf / 5000.0 * 100.0, 1),
            "allocation_usd": alloc_usd,
            "leverage": lev,
            "notional_chf": notional_chf,
            "notional_usd": notional_usd,
            "units": units,
            "unit_label": unit_label,
            "placed_at_cet": now_cet.strftime("%Y-%m-%d %H:%M:%S CET"),
            "placed_at_utc": now_utc.isoformat(),
            "planned_exit_time_cet": spec["planned_exit_label"],
            "planned_exit_time_utc": exit_utc.isoformat(),
            "duration_hours": dur_hours,
            "duration_label": dur_label,
            "entry_price": entry_px,
            "live_price": entry_px,
            "stop_loss_price": sl_px,
            "liquidation_price": liq_px,
            "tp1_price": tp1_px,
            "tp2_price": tp2_px,
            "tp3_price": tp3_px,
            "stop_distance_pct": sl_pct,
            "approx_liquidation_pct": approx_liq_pct,
            "liquidation_buffer_ratio": round(approx_liq_pct / sl_pct, 2),
            "tp1_move_pct": round(tp1_pct, 2),
            "tp2_move_pct": round(tp2_pct, 2),
            "tp3_move_pct": round(tp3_pct, 2),
            "stop_roe_pct": stop_roe,
            "tp1_roe_pct": tp1_roe,
            "tp2_roe_pct": tp2_roe,
            "tp3_roe_pct": tp3_roe,
            "rr_tp2_to_sl": round(tp2_pct / sl_pct, 2),
            "max_loss_chf": max_loss_chf,
            "tp1_profit_chf": tp1_profit_chf,
            "tp2_profit_chf": tp2_profit_chf,
            "tp3_profit_chf": tp3_profit_chf,
            "blended_ladder_profit_chf": blended_target_chf,
            "target_blended_roas_if_hit": blended_roas_if_hit,
            "target_moonshot_roas_if_tp3": tp3_roas_if_hit,
            "why_thesis": spec["why_thesis"],
            "entry_trigger_note": spec["entry_trigger_note"],
            "trailing_stop_rule": spec["trailing_stop_rule"],
            "time_stop_rule": f"Hard time-stop flat at {spec['planned_exit_label']} ({dur_label}); never carry unapproved risk past Dec 24.",
            "legendary_playbook": spec["legendary_playbook"],
            "supporting_agents": cand["supporting_agents"],
            "quant_snapshot": cand["quant_snapshot"],
            "approve_count": approves,
            "avg_council_score": avg_score,
            "council_votes": votes,
        })

    # Verify exact 5,000.00 CHF budget sum
    total_alloc = round(sum(t["allocation_chf"] for t in approved_trades), 2)
    assert abs(total_alloc - 5000.0) < 0.01, f"Allocation sum {total_alloc} != 5000.00"
    total_notional = round(sum(t["notional_chf"] for t in approved_trades), 2)
    total_max_loss = round(sum(t["max_loss_chf"] for t in approved_trades), 2)

    # Honest Portfolio-Wide Scenario Matrix (separating Bear/Base/Bull/Moonshot clearly!)
    # Base Case: probabilistic blend (T04 & T02 hit TP1/TP2 ladder, T01 hits TP1, T14 hits stop -> realistic EV)
    # Bull Case: all 4 hit blended 40/35/25 TP1/TP2/TP3 ladder
    # Moonshot: all 4 hit 100% TP3 before Dec 24 take-out
    # Bear / Choppy: 3 stop-outs, 1 TP1 partial win
    # All-Stop Worst Case: all 4 hard stops hit simultaneously
    by_id = {t["trade_id"]: t for t in approved_trades}
    all_stop_pnl = round(sum(t["max_loss_chf"] for t in approved_trades), 2)
    bear_pnl = round(by_id["T04"]["tp1_profit_chf"] * 0.6 + by_id["T02"]["max_loss_chf"] + by_id["T01"]["max_loss_chf"] + by_id["T14"]["max_loss_chf"], 2)
    base_pnl = round(by_id["T04"]["blended_ladder_profit_chf"] * 0.85 + by_id["T02"]["blended_ladder_profit_chf"] * 0.80 + by_id["T01"]["tp1_profit_chf"] * 0.70 + by_id["T14"]["max_loss_chf"], 2)
    bull_pnl = round(sum(t["blended_ladder_profit_chf"] for t in approved_trades), 2)
    moonshot_pnl = round(sum(t["tp3_profit_chf"] for t in approved_trades), 2)

    def make_scen(name, desc, pnl):
        end_chf = round(5000.0 + pnl, 2)
        return {
            "scenario": name,
            "description": desc,
            "net_pnl_chf": pnl,
            "ending_equity_chf": end_chf,
            "roas_pct": round(pnl / 5000.0 * 100.0, 2),
            "x_multiple": round(end_chf / 5000.0, 3),
        }

    scenarios = [
        make_scen("All-Stop Worst Case", "All 4 positions hit hard stops simultaneously (bounded by SL < liq buffer).", all_stop_pnl),
        make_scen("Bear / Choppy Tape", "Only Brent hits partial TP1 while USD/CHF, USD/JPY & NatGas stop out.", bear_pnl),
        make_scen("Base Case (Probabilistic EV)", "Brent & USD/CHF reach TP1/TP2 ladder, USD/JPY hits TP1 post-BoJ, NatGas stops out on EIA.", base_pnl),
        make_scen("Bull Case (Blended Ladder)", "All 4 Council trades execute their 40% TP1 / 35% TP2 / 25% TP3 scale-out ladder.", bull_pnl),
        make_scen("Max-Convexity Moonshot", "All 4 trades run to full TP3 targets prior to Dec 24 take-out.", moonshot_pnl),
    ]

    # Build Dec 17..Dec 24 equity curve trajectories for charting
    dates = ["Dec 17", "Dec 18", "Dec 19", "Dec 20", "Dec 21", "Dec 22", "Dec 23", "Dec 24"]
    fracs = [0.0, 0.24, 0.34, 0.42, 0.62, 0.80, 0.96, 1.0]
    curves = {
        "dates": dates,
        "base": [round(5000.0 + base_pnl * f, 2) for f in fracs],
        "bull": [round(5000.0 + bull_pnl * f, 2) for f in fracs],
        "moonshot": [round(5000.0 + moonshot_pnl * f, 2) for f in fracs],
        "bear": [round(5000.0 + bear_pnl * f, 2) for f in fracs],
    }

    out = {
        "generated_utc": now_utc.isoformat(),
        "generated_cet": now_cet.strftime("%Y-%m-%d %H:%M:%S CET"),
        "mode": "VIRTUAL_PAPER_TRADING",
        "budget_chf": 5000.0,
        "deployed_chf": total_alloc,
        "cash_reserve_chf": round(5000.0 - total_alloc, 2),
        "total_notional_chf": total_notional,
        "effective_portfolio_leverage": round(total_notional / 5000.0, 2),
        "total_max_loss_at_stops_chf": total_max_loss,
        "total_max_loss_pct": round(total_max_loss / 5000.0 * 100.0, 2),
        "fx_chf_usd": chf_usd,
        "council_gate_rule": "Strict >= 3 of 5 Council Heads approval required; 4 of 22 candidates survived.",
        "council_opening_statements": [
            {
                "council_id": cid,
                "name": council_roster[cid]["name"],
                "title": council_roster[cid]["title"],
                "model": council_roster[cid]["model"],
                "approvals_cast": sum(1 for v in council_reports[cid]["votes"] if v["vote"] == "APPROVE"),
                "rejections_cast": sum(1 for v in council_reports[cid]["votes"] if v["vote"] == "REJECT"),
                "opening_statement": council_reports[cid].get("opening_statement", ""),
                "hardest_veto": council_reports[cid].get("hardest_veto", ""),
                "top_3_picks": council_reports[cid].get("top_3_picks", []),
            }
            for cid in ["C01", "C02", "C03", "C04", "C05"]
        ],
        "active_virtual_trades": approved_trades,
        "rejected_graveyard": rejected_graveyard,
        "all_22_evaluated": all_evaluated,
        "scenarios": scenarios,
        "equity_curves_dec17_24": curves,
    }

    out_path = BASE / "data" / "final_portfolio.json"
    out_path.write_text(json.dumps(out, indent=2))
    print(f"FINAL PORTFOLIO BUILT -> {len(approved_trades)} ACTIVE VIRTUAL TRADES | Deployed={total_alloc} CHF | Notional={total_notional} CHF ({out['effective_portfolio_leverage']}x) | Max Stop Risk={total_max_loss} CHF ({out['total_max_loss_pct']}%)")
    for t in approved_trades:
        print(f"  {t['trade_id']} {t['direction']:5s} {t['ticker']:9s} | {t['allocation_chf']:6.0f} CHF @ {t['leverage']:4.1f}x | Entry={t['entry_price']} ({t['placed_at_cet']}) -> Out={t['planned_exit_time_cet']} [{t['duration_label']}] | SL={t['stop_loss_price']} ({t['max_loss_chf']} CHF) | TP1/2/3={t['tp1_price']}/{t['tp2_price']}/{t['tp3_price']} | LiQBuf={t['liquidation_buffer_ratio']}x")
    print("SCENARIOS:")
    for s in scenarios:
        print(f"  {s['scenario']:28s} -> {s['ending_equity_chf']:8.2f} CHF ({s['net_pnl_chf']:+8.2f} CHF, {s['x_multiple']:.3f}x)")


if __name__ == "__main__":
    main()
